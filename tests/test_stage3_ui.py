"""Tests for Stage 3 portal UX: provenance badge, multi-run comparison, diagnostics, zoom, and Markdown export."""
from html.parser import HTMLParser
from pathlib import Path
import subprocess

from fastapi.testclient import TestClient

import annotabench.api as api

ROOT = Path(__file__).resolve().parents[1]


def test_stage3_html_contracts_and_no_unsafe_html_sinks(monkeypatch):
    monkeypatch.setattr(api, "identity_for_request", lambda request: dict(role="A5", id=5, username="fixture_A5"))
    response = TestClient(api.app).get("/")
    assert response.status_code == 200
    html = response.text

    required_ids = (
        "integrity-badge",
        "run-compare-panel",
        "compare-run",
        "run-compare-warning",
        "run-compare-summary",
        "run-compare-body",
        "diagnostics-section",
        "diag-workflow",
        "confusion-matrix",
        "top-confusions",
        "scale-chart",
        "hardest-frames",
        "download-md",
        "zoom-out",
        "zoom-level",
        "zoom-in",
        "zoom-reset",
        "download-png",
    )

    class Page(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = []
            self.stack = []
            self.parents = {}

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if "id" in attrs:
                self.ids.append(attrs["id"])
                if attrs["id"] in ("comparison", "viewer", "roi-section"):
                    self.parents[attrs["id"]] = self.stack[-1] if self.stack else None
            if tag not in ("input", "meta", "link", "br", "hr", "img"):
                self.stack.append(tag)

        def handle_endtag(self, tag):
            if tag in ("input", "meta", "link", "br", "hr", "img"):
                return
            assert self.stack and self.stack[-1] == tag, (tag, self.stack)
            self.stack.pop()

    page = Page()
    page.feed(html)
    assert not page.stack
    assert set(required_ids) <= set(page.ids)
    assert len(page.ids) == len(set(page.ids))
    assert page.parents == {"comparison": "main", "viewer": "main", "roi-section": "main"}
    assert html.count('id="sim-') == 6

    for js_file in (ROOT / "src/annotabench/static").glob("*.js"):
        source = js_file.read_text(encoding="utf-8")
        assert ".innerHTML" not in source, js_file.name
        assert ".insertAdjacentHTML" not in source, js_file.name


def test_stage3_vm_interactions():
    script = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync('src/annotabench/static/app.js', 'utf8');
const html = fs.readFileSync('src/annotabench/static/index.html', 'utf8');

class Element {
  constructor(tag) { this.tagName = tag; this.children = []; this.style = {}; this.value = ''; this._text = ''; this.attributes = {}; }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  set innerHTML(v) { throw Error('Unsafe HTML sink'); }
  insertAdjacentHTML() { throw Error('Unsafe HTML sink'); }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return this.attributes[k] ?? null; }
  addEventListener(t, h) { (this.listeners ??= {})[t] = h; }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this._text = ''; this.children = kids; }
}
const nodes = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m => [m[1], new Element('el')]));
for (const kind of ['tp', 'fp', 'fn']) nodes['filter-' + kind].checked = true;
nodes.class.value = 'overall';
nodes['stratum-filter'].value = 'all';
nodes['annotator-filter'].value = 'all';
nodes['diag-workflow'].value = 'ai_assisted';
nodes['image-sort'].value = 'default';
nodes['sim-scale'].value = '50000';
nodes['sim-human-rate'].value = '100000';
nodes['sim-machine-rate'].value = '10000';

let fetchedUrls = [];
let savedFile = null;
const ctx = vm.createContext({
  document: { getElementById: id => nodes[id], createElement: tag => new Element(tag), documentElement: new Element('html') },
  fetch: async (url) => {
    fetchedUrls.push(url);
    if (url.endsWith('/report.md')) return { ok: true, text: async () => '# Report\nOK' };
    return { ok: true, json: async () => [] };
  },
  localStorage: { getItem: () => null },
  location: { search: '' },
  URLSearchParams,
  setInterval: () => {},
});
vm.runInContext(source, ctx);
ctx.save = (...args) => { savedFile = args; };
vm.runInContext('save = (...args) => { globalThis.__saved = args; }', ctx);

(async () => {
  // 1. Provenance badge VERIFIED and MISMATCH
  ctx.vOk = { verdict: 'VERIFIED', layers: { files_present: true, artifact_hashes_match: true, run_id_matches: true }, mismatches: [] };
  vm.runInContext('renderIntegrity(vOk)', ctx);
  assert.match(nodes['integrity-badge'].textContent, /hợp lệ/);
  assert.match(nodes['integrity-badge'].className, /integrity-ok/);

  ctx.vBad = { verdict: 'MISMATCH', layers: { files_present: true, artifact_hashes_match: false, run_id_matches: false }, mismatches: ['hash_mismatch:manual.json'] };
  vm.runInContext('renderIntegrity(vBad)', ctx);
  assert.match(nodes['integrity-badge'].textContent, /sai lệch.*\(1\)/);
  assert.match(nodes['integrity-badge'].className, /integrity-bad/);

  // 2. Multi-run comparison + warning when same_reference is false
  ctx.cmpData = {
    baseline_run_id: 'a'.repeat(64),
    candidate_run_id: 'b'.repeat(64),
    provenance_diff: { same_reference: false, changed_config: { cvat_seed_conf: {} }, warnings: ['Khác reference SHA-256'] },
    speedup: { baseline: 1.5, candidate: 1.8, delta: 0.3 },
    correction: { correction_rate_delta: -0.05 },
    anchoring_bias: { delta: -0.01 },
    workflows: {
      manual: { delta: { precision: 0, recall: 0, f1: 0, map_50_95: 0, human_seconds_per_image: 0, cost: 0 } },
      ai_prelabel: { delta: { precision: 0.02, recall: 0.01, f1: 0.015, map_50_95: 0.01, human_seconds_per_image: 0, cost: 0 } },
      ai_assisted: { delta: { precision: 0.03, recall: 0.02, f1: 0.025, map_50_95: 0.02, human_seconds_per_image: -5, cost: -100 } },
    },
  };
  vm.runInContext('renderRunComparison(cmpData)', ctx);
  assert.equal(nodes['run-compare-warning'].hidden, false);
  assert.match(nodes['run-compare-warning'].textContent, /Khác reference/);
  assert.equal(nodes['run-compare-body'].children.length, 3);
  assert.match(nodes['run-compare-summary'].textContent, /\+0\.025/);

  // 3. Diagnostics: 5x5 confusion matrix, scale SVG, hardest-frame jump
  const classes = ['car', 'heavy_vehicle', 'pedestrian', 'two_wheeler', 'traffic_light'];
  const matrix = Array.from({ length: 5 }, (_, i) => Array.from({ length: 5 }, (__, j) => (i === j ? 3 : i === 1 && j === 0 ? 2 : 0)));
  ctx.diagData = {
    classes,
    confusion_matrix: { ai_assisted: { classes, matrix, missed: [1, 0, 0, 0, 0], extra: [0, 0, 1, 0, 0] } },
    top_confusions: { ai_assisted: [{ true_class: 'heavy_vehicle', predicted_class: 'car', count: 2 }] },
    by_scale: {
      manual: { small: { f1: 0.4 }, medium: { f1: 0.7 }, large: { f1: 0.9 } },
      ai_prelabel: { small: { f1: 0.5 }, medium: { f1: 0.75 }, large: { f1: 0.85 } },
      ai_assisted: { small: { f1: 0.6 }, medium: { f1: 0.8 }, large: { f1: 0.92 } },
    },
    hardest_images: {
      ai_assisted: [{ image_id: 7, file_name: 'hard7.png', stratum: 'night_clear', f1: 0.25, fn: 3, fp: 1 }],
    },
  };
  vm.runInContext('runImages = [{id: 7, file_name: "hard7.png", attributes: {stratum: "night_clear"}}]; currentDiagnostics = diagData; renderDiagnostics();', ctx);
  const cmTable = nodes['confusion-matrix'].children[0];
  assert.equal(cmTable.tagName, 'table');
  assert.equal(cmTable.children[1].children.length, 5);
  assert.match(nodes['top-confusions'].textContent, /heavy_vehicle → car \(2\)/);
  assert.equal(nodes['scale-chart'].children[0].tagName, 'svg');
  assert.equal(nodes['hardest-frames'].children.length, 1);

  // Clicking hardest frame jumps to inspector and selects image 7
  vm.runInContext('draw = async () => {}', ctx);
  nodes['stratum-filter'].value = 'day_clear';
  nodes['hardest-frames'].children[0].onclick();
  assert.equal(nodes.viewer.hidden, false);
  assert.equal(nodes.comparison.hidden, true);
  assert.equal(nodes['stratum-filter'].value, 'all');
  assert.equal(nodes.image.value, '7');

  // 4. Zoom controls
  nodes['zoom-in'].onclick();
  assert.equal(nodes['zoom-level'].textContent, '125%');
  assert.equal(nodes.canvas.style.width, '125%');
  nodes['zoom-out'].onclick();
  nodes['zoom-out'].onclick();
  assert.equal(nodes['zoom-level'].textContent, '75%');
  nodes['zoom-reset'].onclick();
  assert.equal(nodes['zoom-level'].textContent, '100%');
  assert.equal(nodes.canvas.style.maxWidth, '100%');

  // 5. Markdown export fetches /report.md and invokes save
  vm.runInContext('current = { run_id: "' + 'c'.repeat(64) + '" };', ctx);
  await nodes['download-md'].onclick();
  assert.ok(fetchedUrls.some(u => u.endsWith('/runs/' + 'c'.repeat(64) + '/report.md')));
  assert.equal(ctx.__saved[0], 'benchmark-' + 'c'.repeat(12) + '.md');
  assert.equal(ctx.__saved[2], 'text/markdown;charset=utf-8');
  assert.match(ctx.__saved[1], /# Report/);

  console.log('stage3 vm checks passed');
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
    res = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0, res.stdout + res.stderr
