// Kiểm tra dashboard bằng DOM giả và các kịch bản Node VM.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync('src/annotabench/static/app.js', 'utf8');
const html = fs.readFileSync('src/annotabench/static/index.html', 'utf8');

// Only DOM operations are supported. Any HTML sink fails immediately.
// DOM giả từ chối các điểm chèn HTML để phát hiện render không an toàn.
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
// Cô lập mã dashboard với dữ liệu và API giả.
const context = vm.createContext({
  document: {getElementById: id => nodes[id], createElement: tag => new Element(tag)},
  fetch: async () => ({ok: true, json: async () => []}),
  localStorage: {getItem: () => null}, location: {search: ''}, URLSearchParams,
  setInterval: () => {},
});
vm.runInContext(source, context);
function render(run) { context.fixture = run; vm.runInContext('current = fixture; render();', context); }
const quality = {precision: .8, recall: .75, f1: .774, matched_iou: .9, images: 2};
// Tạo chỉ số tổng hợp để đối chiếu tốc độ, thời gian và chi phí.
function metric(seconds) { return {
  overall: {...quality}, per_class: {car: {...quality}}, coco_ap: {map_50_95: .6},
  by_timeofday: {night: {...quality, images: 1}, daytime: {...quality}},
  resources: {human_active_seconds: seconds, inference_seconds: 12, image_count: 2,
    submitted_boxes: 4, human_seconds_per_image: seconds / 2, human_seconds_per_box: seconds / 4, cost: 0},
}; }
// Dữ liệu ba workflow có phân rã timing theo người và block.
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
async function check() {
// Đủ dữ liệu: kiểm tra bảng chỉ số, biểu đồ và bộ lọc lớp.
if (scenario === 'full') {
  render(fixture);
  assert.deepEqual(rows('metrics')[0].slice(-2), ['90.000', '45.000']);
  assert.deepEqual(rows('metrics')[2].slice(-2), ['60.000', '30.000']);
  assert.match(nodes['speed-summary'].textContent, /1\.50×/);
  assert.match(nodes['speed-summary'].textContent, /0\.500 phút\/ảnh/);
  assert.match(nodes.correction.textContent, /Correction rate 0\.250 trên 8 hộp AI ban đầu · Addition rate 0\.200 trên 10 hộp cuối/);
  assert.equal(rows('timeofday-body').length, 6);
  assert.match(nodes['time-bars'].textContent, /Manual3.000 phútAI-assisted2.000 phút/);
  assert.match(nodes['correction-bars'].textContent, /Xóa12.5%.*Đổi lớp0.0%.*Sửa hộp12.5%.*Thêm20.0%/);
  assert.equal(nodes['time-bars'].children[0].children[1].children[0].style.width, '100%');
  assert.equal(nodes['correction-bars'].children[3].children[1].children[0].style.width, '20%');
  assert.deepEqual(rows('timeofday-body')[0], ['daytime', 'Manual', '2', '0.800', '0.750', '0.774', '0.900']);
  assert.deepEqual(rows('annotator-timing-body')[0], ['A1', 'Manual', '3.000', '4.000', '1', 'b1']);
  assert.deepEqual(rows('block-timing-body')[1], ['b2', 'A2', 'AI-assisted', '2.000', '3.000', '2']);
  nodes.class.value = 'car'; render(fixture);
  assert.equal(rows('timeofday-body').length, 6);
// Run cũ thiếu trường phải hiển thị N/A và xóa hàng của run trước.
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
  assert.equal(nodes['time-bars'].textContent, 'Chưa có dữ liệu thời gian đo để vẽ biểu đồ.');
  assert.equal(nodes['correction-bars'].textContent, 'Không có hộp AI ban đầu để vẽ phân bố chỉnh sửa.');
  fixture.correction = {initial_boxes: 8, final_boxes: 0, added: 0, deleted: null}; render(fixture);
  assert.match(nodes['correction-bars'].textContent, /XóaN\/A.*ThêmN\/A/);
  fixture.correction = null; render(fixture);
// Chuỗi giống HTML chỉ được hiển thị dưới dạng văn bản.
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
// CSV phải escape dấu nháy, xuống dòng và giữ BOM khi tải.
} else if (scenario === 'csv') {
  context.fixture = {...fixture, run_id: 'run,"vi"\r\nnext', data_kind: null};
  const csv = vm.runInContext('buildSummaryCsv(fixture, "car")', context);
  assert.ok(csv.startsWith('\ufeffrun_id,data_kind,class_filter,workflow,precision,recall,f1,matched_iou,map_50_95,human_minutes,inference_seconds,human_seconds_per_image,human_seconds_per_box,cost\r\n'));
  assert.ok(csv.includes('"run,""vi""\r\nnext","N/A","car","manual","0.8"'));
  for (const workflow of ['manual', 'ai_prelabel', 'ai_assisted']) assert.ok(csv.includes(`,"${workflow}",`));
  assert.equal(vm.runInContext('buildSummaryCsv({}, "missing")', context).split('\r\n').length, 5);
  assert.ok(vm.runInContext('buildSummaryCsv({metrics: {manual: {overall: {precision: null}}}}, "overall")', context).includes('"manual","N/A"'));
  context.saved = null;
  vm.runInContext('save = (...args) => { saved = args; }; current = fixture;', context);
  nodes['download-csv'].onclick();
  assert.equal(context.saved[0], 'benchmark-' + context.fixture.run_id + '.csv');
  assert.equal(context.saved[2], 'text/csv;charset=utf-8');
  assert.ok(context.saved[1].startsWith('\ufeff'));
  context.saved = null; vm.runInContext('current = null;', context);
  nodes['download-csv'].onclick(); assert.equal(context.saved, null);
// Phân loại TP/FP/FN theo lớp, IoU và ghép một đối một.
} else if (scenario === 'boxes') {
  const box = (category_id, bbox = [0, 0, 10, 10]) => ({category_id, bbox});
  const classify = (gt, pred) => { context.gtBoxes = gt; context.predBoxes = pred; return vm.runInContext('classifyBoxes(gtBoxes, predBoxes)', context); };
  let result = classify([box(1)], [box(1, [0, 0, 5, 10])]);
  assert.equal(result.tp.length, 1); assert.equal(result.fp.length, 0); assert.equal(result.fn.length, 0);
  result = classify([box(1)], [box(2)]);
  assert.equal(result.tp.length, 0); assert.equal(result.fp.length, 1); assert.equal(result.fn.length, 1);
  result = classify([box(1)], [box(1), box(1)]);
  assert.equal(result.tp.length, 1); assert.equal(result.fp.length, 1);
  result = classify([], []);
  assert.equal(result.tp.length + result.fp.length + result.fn.length, 0);
  result = classify([box(1)], [box(1, [0, 0, 4.9, 10])]);
  assert.equal(result.tp.length, 0);
  const best = box(1); result = classify([box(1)], [box(1, [0, 0, 6, 10]), best]);
  assert.equal(result.tp[0], best);
  result = classify([], [box(1)]); assert.equal(result.fp.length, 1);
  result = classify([box(1)], []); assert.equal(result.fn.length, 1);
  context.gtBoxes = [box(1)]; context.predBoxes = [box(1, [0, 0, 6, 10])];
  assert.equal(vm.runInContext('classifyBoxes(gtBoxes, predBoxes, 0.7).tp.length', context), 0);
// Hiển thị riêng ngưỡng seed và hỗ trợ run dùng một ngưỡng.
} else if (scenario === 'operating') {
  fixture.ai_prelabel_operating = {overall: {...quality, precision: .95}};
  fixture.provenance = {config: {cvat_seed_conf: .4}};
  render(fixture);
  assert.match(nodes['operating-summary'].textContent, /0.4.*Precision 0.950.*Recall 0.750.*F1@.50 0.774.*Matched IoU 0.900/);
  assert.match(nodes['operating-summary'].textContent, /AP.*ngưỡng thấp/);
  fixture.ai_prelabel_operating = {overall: {precision: null}}; delete fixture.provenance;
  render(fixture); assert.match(nodes['operating-summary'].textContent, /cvat_seed_conf N\/A · Precision N\/A/);
  fixture.ai_prelabel_operating = null; render(fixture);
  assert.equal(nodes['operating-summary'].textContent, 'Chế độ 1 ngưỡng (AI-prelabel dùng chung một snapshot cho AP và CVAT seed).');
  delete fixture.ai_prelabel_operating; render(fixture);
  assert.match(nodes['operating-summary'].textContent, /Chế độ 1 ngưỡng/);
// Ghi nhận lệnh canvas để kiểm tra màu lỗi và chỉ số theo ảnh.
} else if (scenario === 'viewer') {
  const calls = [];
  const ctx = {drawImage() {}, clearRect() {}, strokeRect(...args) {calls.push([this.strokeStyle, ...args]);}, fillText(text) {calls.push(text);}, setLineDash(dash) {calls.push(Array.from(dash));}};
  nodes.canvas.getContext = () => ctx;
  nodes.run.value = 'run'; nodes.image.value = '7'; nodes.workflow.value = 'manual'; nodes.gt.checked = true;
  nodes['error-mode'].checked = true;
  const box = category_id => ({category_id, bbox: [0, 0, 10, 10]});
  context.fetch = async () => ({ok: true, json: async () => ({image: {width: 100, height: 80}, annotations: {reference: [box(1), box(3)], manual: [box(1), box(2)]}})});
  context.Image = class {async decode() {}};
  fixture.metrics.manual.per_image = [{image_id: 99, tp: 99}, {image_id: 7, tp: 4, fp: 2, fn: 2, iou_sum: 3}];
  render(fixture); await vm.runInContext('draw()', context);
  assert.equal(nodes['image-metrics'].textContent, 'TP 4 · FP 2 · FN 2 · F1 0.667 · Matched IoU 0.750');
  assert.ok(calls.some(call => Array.isArray(call) && call[0] === '#16a34a'));
  assert.ok(calls.some(call => Array.isArray(call) && call[0] === '#dc2626'));
  assert.ok(calls.some(call => Array.isArray(call) && call[0] === '#d97706'));
  assert.ok(calls.some(call => JSON.stringify(call) === '[6,4]'));
  assert.deepEqual(calls.at(-1), []);
  for (const prefix of ['TP car', 'FP truck', 'FN bus']) assert.ok(calls.includes(prefix));
  calls.length = 0; nodes['error-mode'].checked = false; await nodes['error-mode'].onchange();
  for (const color of ['#29dc83', '#44aaff']) assert.ok(calls.some(call => Array.isArray(call) && call[0] === color));
  delete fixture.metrics.manual.per_image; await vm.runInContext('draw()', context);
  assert.equal(nodes['image-metrics'].textContent, 'TP N/A · FP N/A · FN N/A · F1 N/A · Matched IoU N/A');
  fixture.metrics.manual.per_image = [{image_id: 7, tp: 0, fp: 0, fn: 0, iou_sum: 0}];
  await vm.runInContext('draw()', context);
  assert.match(nodes['image-metrics'].textContent, /F1 N\/A · Matched IoU N\/A/);
  fixture.metrics.manual.per_image = [{image_id: 7, tp: 0, fp: 2, fn: 1, iou_sum: 0}];
  await vm.runInContext('draw()', context);
  assert.match(nodes['image-metrics'].textContent, /F1 0.000 · Matched IoU N\/A/);
  nodes.workflow.value = 'ai_assisted'; await nodes.workflow.onchange();
  assert.match(nodes['image-metrics'].textContent, /TP N\/A/);
  nodes.workflow.value = 'manual'; nodes.image.value = '99'; await nodes.image.onchange();
  assert.match(nodes['image-metrics'].textContent, /TP N\/A/);
} else { throw Error(`Unknown scenario: ${scenario}`); }
console.log(`dashboard ${scenario} passed`);
}
check().catch(error => { console.error(error); process.exitCode = 1; });
