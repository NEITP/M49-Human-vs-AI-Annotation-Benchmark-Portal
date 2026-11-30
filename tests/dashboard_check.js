const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync('src/annotabench/static/app.js', 'utf8');
const html = fs.readFileSync('src/annotabench/static/index.html', 'utf8');

// Only DOM operations are supported. Any HTML sink fails immediately.
class Element {
  constructor(tag) { this.tagName = tag; this.children = []; this.style = {}; this.value = ''; this._text = ''; }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  set innerHTML(value) { throw Error('Unsafe HTML sink'); }
  insertAdjacentHTML() { throw Error('Unsafe HTML sink'); }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this._text = ''; this.children = children; }
}
const nodes = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(match => [match[1], new Element('fixture')]));
nodes.class.value = 'overall';
const context = vm.createContext({
  document: {getElementById: id => nodes[id], createElement: tag => new Element(tag)},
  fetch: async () => ({ok: true, json: async () => []}),
  localStorage: {getItem: () => null}, location: {search: ''}, URLSearchParams,
  setInterval: () => {},
});
vm.runInContext(source, context);
function render(run) { context.fixture = run; vm.runInContext('current = fixture; render();', context); }
const quality = {precision: .8, recall: .75, f1: .774, matched_iou: .9, images: 2};
function metric(seconds) { return {
  overall: {...quality}, per_class: {car: {...quality}}, coco_ap: {map_50_95: .6},
  by_timeofday: {night: {...quality, images: 1}, daytime: {...quality}},
  resources: {human_active_seconds: seconds, inference_seconds: 12, image_count: 2,
    submitted_boxes: 4, human_seconds_per_image: seconds / 2, human_seconds_per_box: seconds / 4, cost: 0},
}; }
const fixture = {
  metrics: {manual: metric(180), ai_prelabel: metric(0), ai_assisted: metric(120)},
  correction: {correction_rate: .25, addition_rate: .2, initial_boxes: 8, final_boxes: 10,
    added: 2, deleted: 1, class_changed: 0, geometry_changed: 1},
  paired_bootstrap: {percentile_95: [-.1, .1]},
  timing_breakdown: {
    by_annotator: {A2: {ai_assisted: {active_seconds: 120, wall_seconds: 180, sessions: 2, blocks: ['b2']}},
      A1: {manual: {active_seconds: 180, wall_seconds: 240, sessions: 1, blocks: ['b1']}}},
    by_block: {b2: {annotator: 'A2', workflow: 'ai_assisted', active_seconds: 120, wall_seconds: 180, sessions: 2},
      b1: {annotator: 'A1', workflow: 'manual', active_seconds: 180, wall_seconds: 240, sessions: 1}},
  },
};
const rows = id => nodes[id].children.map(row => row.children.map(cell => cell.textContent));
const scenario = process.argv[2];
if (scenario === 'full') {
  render(fixture);
  assert.deepEqual(rows('metrics')[0].slice(-2), ['90.000', '45.000']);
  assert.deepEqual(rows('metrics')[2].slice(-2), ['60.000', '30.000']);
  assert.match(nodes['speed-summary'].textContent, /1\.50×/);
  assert.match(nodes['speed-summary'].textContent, /0\.500 phút\/ảnh/);
  assert.match(nodes.correction.textContent, /Correction rate 0\.250 trên 8 hộp AI ban đầu · Addition rate 0\.200 trên 10 hộp cuối/);
  assert.equal(rows('timeofday-body').length, 6);
  assert.deepEqual(rows('timeofday-body')[0], ['daytime', 'Manual', '2', '0.800', '0.750', '0.774', '0.900']);
  assert.deepEqual(rows('annotator-timing-body')[0], ['A1', 'Manual', '3.000', '4.000', '1', 'b1']);
  assert.deepEqual(rows('block-timing-body')[1], ['b2', 'A2', 'AI-assisted', '2.000', '3.000', '2']);
  nodes.class.value = 'car'; render(fixture);
  assert.equal(rows('timeofday-body').length, 6);
} else if (scenario === 'legacy') {
  render(fixture); // Switching runs must clear old rows.
  for (const m of Object.values(fixture.metrics)) {
    delete m.by_timeofday;
    delete m.resources.human_seconds_per_image;
    delete m.resources.human_seconds_per_box;
    delete m.resources.human_active_seconds;
    m.resources.submitted_boxes = 0;
  }
  fixture.timing_breakdown = null;
  fixture.correction = {initial_boxes: 0, final_boxes: 0, correction_rate: null, addition_rate: null};
  render(fixture);
  for (const row of rows('metrics')) assert.deepEqual(row.slice(-2), ['N/A', 'N/A']);
  assert.equal(nodes['speed-summary'].textContent, 'Chưa đủ dữ liệu timing để tính speedup (N/A)');
  assert.equal(nodes['timeofday-body'].textContent, 'Không có phân nhóm timeofday.');
  for (const id of ['annotator-timing-body', 'block-timing-body']) {
    assert.equal(nodes[id].textContent, 'Chưa có dữ liệu phân rã thời gian theo annotator/block.');
  }
  assert.match(nodes.correction.textContent, /Correction rate N\/A trên 0 hộp AI ban đầu · Addition rate N\/A trên 0 hộp cuối/);
  fixture.timing_breakdown = {}; render(fixture);
  delete fixture.timing_breakdown; render(fixture);
  fixture.metrics.manual.resources = {}; render(fixture);
  fixture.metrics.manual.resources.human_active_seconds = 0; render(fixture);
  assert.match(nodes['speed-summary'].textContent, /N\/A/);
} else if (scenario === 'xss') {
  const payload = '<img src=x onerror=alert(1)>';
  fixture.metrics.manual.by_timeofday = {[payload]: {...quality}};
  fixture.timing_breakdown.by_block = {[payload]: {annotator: payload, workflow: 'manual'}};
  fixture.timing_breakdown.by_annotator.A1.manual.blocks = [payload];
  render(fixture);
  for (const id of ['timeofday-body', 'block-timing-body', 'annotator-timing-body']) {
    assert.ok(nodes[id].textContent.includes(payload));
    const walk = node => { assert.notEqual(node.tagName, 'img'); node.children.forEach(walk); };
    walk(nodes[id]);
  }
  assert.doesNotMatch(source, /\.innerHTML\b|\.insertAdjacentHTML\b/);
} else { throw Error(`Unknown scenario: ${scenario}`); }
console.log(`dashboard ${scenario} passed`);
