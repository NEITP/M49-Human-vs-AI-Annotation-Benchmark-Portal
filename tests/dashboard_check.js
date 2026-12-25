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
  setAttribute(key, value) { (this.attributes ??= {})[key] = String(value); }
  getAttribute(key) { return this.attributes?.[key] ?? null; }
  addEventListener(type, handler) { (this.listeners ??= {})[type] = handler; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this._text = ''; this.children = children; }
}
const nodes = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(match => [match[1], new Element('fixture')]));
for (const kind of ['tp', 'fp', 'fn']) nodes['filter-' + kind].checked = true;
nodes.class.value = 'overall'; nodes['stratum-filter'].value='all'; nodes['annotator-filter'].value='all'; nodes['action-mode'].checked=false; nodes['sim-scale'].value='50000'; nodes['sim-human-rate'].value='100000'; nodes['sim-machine-rate'].value='10000';
nodes['image-sort'].value = 'default';
// Cô lập mã dashboard với dữ liệu và API giả.
const context = vm.createContext({
  document: {getElementById: id => nodes[id], createElement: tag => new Element(tag), documentElement: new Element('html')},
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
  const classify = (gt, pred, pairs) => {
    Object.assign(context, {gtBoxes: gt, predBoxes: pred, pairs});
    return vm.runInContext('classifyBoxes(gtBoxes, predBoxes, pairs)', context);
  };
  const a = box(1), b = box(1), c = box(2);
  const result = classify([a,b,c], [a,b,c], [[0,1],[1,0]]);
  assert.deepEqual(Array.from(result.tp), [a,b]);
  assert.deepEqual(Array.from(result.fp), [c]);
  assert.deepEqual(Array.from(result.fn), [c]);
  assert.equal(classify([], [], []).tp.length, 0);
  assert.equal(classify([a], [a,b], [[0,1]]).tp[0], b);
  assert.throws(() => classify([a], [a]), /Missing evaluator matches/);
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
  const ctx = {drawImage() {}, clearRect() {}, measureText(text) {return {width: text.length * 8};}, fillRect(...args) {calls.push(['background', this.fillStyle, ...args]);}, strokeRect(...args) {calls.push([this.strokeStyle, ...args]);}, fillText(text) {assert.equal(this.fillStyle, '#ffffff'); calls.push(text);}, setLineDash(dash) {calls.push(Array.from(dash));}};
  nodes.canvas.getContext = () => ctx;
  nodes.run.value = 'run'; nodes.image.value = '7'; nodes.workflow.value = 'manual'; nodes.gt.checked = true;
  nodes['error-mode'].checked = true;
  const box = category_id => ({category_id, bbox: [0, 0, 10, 10]});
  context.fetch = async () => ({ok: true, json: async () => ({image: {width: 100, height: 80}, matches: {manual:[[0,0]]}, annotations: {reference: [box(1), box(3)], manual: [box(1), box(2)]}})});
  context.Image = class {async decode() {}};
  fixture.metrics.manual.per_image = [{image_id: 99, tp: 99}, {image_id: 7, tp: 4, fp: 2, fn: 2, iou_sum: 3}];
  render(fixture); await vm.runInContext('draw()', context);
  assert.equal(nodes['image-metrics'].textContent, 'TP 4 · FP 2 · FN 2 · F1 0.667 · Matched IoU 0.750');
  assert.ok(calls.some(call => Array.isArray(call) && call[0] === '#16a34a'));
  assert.ok(calls.some(call => Array.isArray(call) && call[0] === '#dc2626'));
  assert.ok(calls.some(call => Array.isArray(call) && call[0] === '#d97706'));
  assert.ok(calls.some(call => JSON.stringify(call) === '[6,4]'));
  assert.ok(calls.some(call => JSON.stringify(call) === '[10,4,2,4]'));
  assert.ok(calls.some(call => call[0] === 'background'));
  assert.equal(nodes.gt.disabled, true);
  assert.deepEqual(calls.at(-1), []);
  for (const prefix of ['TP car', 'FP heavy_vehicle', 'FN pedestrian']) assert.ok(calls.includes(prefix));
  calls.length = 0; nodes['error-mode'].checked = false; await nodes['error-mode'].onchange();
  assert.equal(nodes.gt.disabled, false);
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
} else if (scenario === 'kpis') {
  fixture.metrics.ai_assisted.overall.f1 = .789;
  fixture.provenance = {config: {currency: 'VND'}};
  fixture.metrics.manual.resources.cost = 60;
  fixture.metrics.ai_assisted.resources.cost = 40;
  render(fixture);
  assert.equal(nodes['kpi-cards'].children.length, 4);
  assert.match(nodes['kpi-cards'].textContent, /\+0\.015.*CI 95% -0\.100 … \+0\.100/);
  assert.match(nodes['kpi-cards'].textContent, /1\.50×.*0\.500 phút\/ảnh/);
  assert.match(nodes['kpi-cards'].textContent, /Manual 30\.000 VND.*AI-assisted 20\.000 VND/);
  assert.match(nodes['kpi-cards'].textContent, /0\.250 \/ 0\.200/);
  assert.equal(rows('metrics')[1][6], '—');
  assert.equal(rows('metrics')[0][8], '60.000 VND');
  assert.equal(nodes.metrics.children[2].children[3].className, 'num-col best-value');
  for (const row of nodes.metrics.children) assert.equal(row.children[1].className, 'num-col best-value');
  assert.equal(nodes.metrics.children[2].children[6].className, 'num-col best-value');
  assert.notEqual(nodes.metrics.children[1].children[6].className, 'num-col best-value');
  assert.ok(vm.runInContext('buildSummaryCsv(current,"overall")', context).includes('"ai_prelabel","0.8","0.75","0.774","0.9","0.6","0"'));
  fixture.metrics.ai_assisted.overall.f1 = .7; render(fixture);
  assert.match(nodes['kpi-cards'].textContent, /-0\.074/);
  render({}); assert.match(nodes['kpi-cards'].textContent, /N\/A/);
  fixture.metrics.manual.resources.currency = 'USD'; render(fixture);
  assert.equal(rows('metrics')[0][8], '60.000 USD');
  delete fixture.provenance; delete fixture.metrics.manual.resources.currency;
  render(fixture); assert.equal(rows('metrics')[0][8], '60.000');
} else if (scenario === 'navigation') {
  render(fixture);
  vm.runInContext('draw = async () => { navigationDraws++; }; var navigationDraws = 0;', context);
  context.imagesFixture = [{id: 1, file_name: 'one'}, {id: 2, file_name: 'two'}, {id: 3, file_name: 'missing'}, {id: 4, file_name: 'zero'}];
  fixture.metrics.manual.per_image = [{image_id:1,tp:2,fp:0,fn:0}, {image_id:2,tp:1,fp:2,fn:3}, {image_id:4,tp:0,fp:0,fn:0}];
  nodes.workflow.value = 'manual';
  vm.runInContext('runImages = imagesFixture; updateImageOptions()', context);
  assert.equal(nodes.image.value, '1'); assert.equal(nodes['image-counter'].textContent, '1 / 4');
  assert.equal(nodes['prev-image'].disabled, true);
  nodes['image-sort'].value = 'f1_asc'; await nodes['image-sort'].onchange();
  assert.deepEqual(nodes.image.children.map(o=>o.value), ['2','1','3','4']);
  assert.equal(nodes.image.value, '1');
  assert.match(nodes.image.children[0].textContent, /F1 0.286 · FN 3 · FP 2/);
  for (const mode of ['fn_desc','fp_desc']) {nodes['image-sort'].value=mode; await nodes['image-sort'].onchange(); assert.equal(nodes.image.children[0].value,'2');}
  nodes['image-sort'].value='default'; await nodes['image-sort'].onchange();
  await nodes['next-image'].onclick(); assert.equal(nodes.image.value,'2');
  const event = key => ({key,preventDefault(){}});
  for (const tagName of ['INPUT','TEXTAREA','SELECT']) {
    context.document.activeElement={tagName}; context.document.onkeydown(event('ArrowRight')); assert.equal(nodes.image.value,'2');
  }
  context.document.activeElement={tagName:'BUTTON'};
  context.document.onkeydown(event('ArrowLeft')); assert.equal(nodes.image.value,'1');
  context.document.onkeydown(event('ArrowLeft')); assert.equal(nodes.image.value,'1');
  nodes.workflow.value='ai_assisted'; await nodes.workflow.onchange(); assert.equal(nodes.image.children[0].textContent,'one');
  vm.runInContext('runImages=[]; updateImageOptions()',context); assert.equal(nodes['image-counter'].textContent,'0 / 0');
} else if (scenario === 'parallel') {
  const pending = {}, imageLoads = [], strokes = [], texts = [];
  nodes.canvas.getContext=()=>({drawImage(img){strokes.push(img.src);},clearRect(){},strokeRect(){},fillText(text){texts.push(text);},setLineDash(){},measureText(){return {width:20};},fillRect(){}});
  context.fetch = url => new Promise(resolve => {pending[url]=data=>resolve({ok:true,json:async()=>data});});
  context.Image = class {set src(value){this.url=value;imageLoads.push(value);} get src(){return this.url;} async decode(){}};
  nodes.run.value='r'; nodes.workflow.value='manual'; nodes.gt.checked=true;
  const load=nodes.run.onchange();
  assert.ok(pending['/runs/r/metrics']); assert.ok(pending['/runs/r/images']);
  pending['/runs/r/metrics'](fixture); pending['/runs/r/images']([{id:1,file_name:'a'},{id:2,file_name:'b'}]);
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(pending['/runs/r/images/1']); assert.ok(imageLoads.includes('/runs/r/images/1/file'));
  pending['/runs/r/images/1']({image:{width:320,height:240},categories:[{id:19,name:'custom'}],annotations:{manual:[{category_id:19,bbox:[0,0,10,10]}]}});
  await load;
  assert.ok(texts.includes('custom')); assert.equal(nodes.canvas.width,320);
  assert.ok(imageLoads.includes('/runs/r/images/2/file'));
  nodes.image.value='1'; const old=nodes.image.onchange();
  nodes.image.value='2'; const fresh=nodes.image.onchange();
  pending['/runs/r/images/2']({image:{width:1280,height:720},annotations:{}}); await fresh;
  const count=strokes.length;
  pending['/runs/r/images/1']({image:{width:1,height:1},annotations:{}}); await old;
  assert.equal(strokes.length,count); assert.equal(nodes.canvas.width,1280);
} else if (scenario === 'charts') {
  for (const m of Object.values(fixture.metrics))
    for (const name of ['heavy_vehicle', 'pedestrian', 'two_wheeler', 'traffic_light']) m.per_class[name] = {...quality};
  fixture.metrics.ai_assisted.overall.f1 = 0.824;
  for (const [interval, message] of [
    [[-.1, .1], 'chứa 0'], [[.01, .1], 'hoàn toàn trên 0'], [[-.2, -.1], 'hoàn toàn dưới 0'],
  ]) {
    fixture.paired_bootstrap.percentile_95 = interval;
    render(fixture);
    const chart = nodes['class-chart'].children[0];
    assert.equal(chart.tagName, 'svg');
    const bars = chart.children.filter(node => node.tagName === 'rect');
    assert.equal(bars.length, 15);
    assert.match(bars.at(-1).textContent, /traffic_light · AI-assisted · F1 0.774/);
    const ci = nodes['ci-chart'];
    assert.ok(ci.textContent.includes(message));
    const zero = ci.children[0].children.find(node => node.attributes['stroke-dasharray']);
    const dot = ci.children[0].children.find(node => node.tagName === 'circle');
    assert.ok(Number(dot.attributes.cx) > Number(zero.attributes.x1));
    assert.match(ci.textContent, /ΔF1 đo được: 0.050/);
  }
  render({});
  assert.equal(nodes['class-chart'].textContent, 'Chưa có dữ liệu theo lớp để vẽ biểu đồ.');
  assert.equal(nodes['ci-chart'].textContent, 'Chưa có khoảng tin cậy bootstrap.');
} else if (scenario === 'compare') {
  const paints = {}, frames = [];
  for (const id of ['canvas', 'canvas-compare']) {
    paints[id] = [];
    nodes[id].getContext = () => ({
      drawImage(img) { paints[id] = []; frames.push(img); },
      strokeRect() {}, setLineDash() {}, fillText(text) { paints[id].push(text); },
    });
  }
  let fetches = 0, decodes = 0;
  const box = category_id => ({category_id, bbox: [0, 0, 10, 10]});
  context.fetch = async () => {
    fetches++;
    return {ok: true, json: async () => ({image:{width: 60, height: 40},
      matches:{manual:[[0,0]], ai_assisted:[[1,0]], ai_prelabel:[]}, annotations:{reference:[box(1),box(3)], manual:[box(1),box(2)], ai_assisted:[box(3),box(4)]}})};
  };
  context.Image = class {async decode() { decodes++; }};
  nodes.workflow.value = 'manual';
  nodes.run.value = 'r';
  fixture.metrics.manual.per_image = [{image_id:1,tp:2,fp:1,fn:0},{image_id:2,tp:0,fp:3,fn:2}];
  fixture.metrics.ai_assisted.per_image = [{image_id:2,tp:1,fp:0,fn:0}];
  render(fixture);
  vm.runInContext("runImages=[{id:1,file_name:'a'},{id:2,file_name:'b'}]; updateImageOptions()", context);
  const list = nodes['image-list'];
  assert.equal(list.children[0].className, 'image-item active');
  nodes['image-sort'].value = 'fn_desc';
  await nodes['image-sort'].onchange();
  assert.deepEqual(list.children.map(item => item.value), ['2', '1']);
  assert.match(list.children[0].textContent, /bF1 0.000FN 2FP 3/);
  await list.children[0].onclick();
  assert.equal(nodes.image.value, '2');
  assert.equal(list.children[0].className, 'image-item active');
  assert.equal(nodes['compare-pane'].hidden, true);
  for (const kind of ['tp','fp','fn']) assert.equal(nodes['filter-' + kind].disabled, true);
  const before = [fetches, decodes];
  nodes['compare-mode'].checked = true;
  await nodes['compare-mode'].onchange();
  nodes['error-mode'].checked = true;
  await nodes['error-mode'].onchange();
  assert.equal(nodes['compare-pane'].hidden, false);
  assert.equal(nodes['canvas-grid'].className, 'canvas-grid comparing');
  assert.equal(frames.at(-1), frames.at(-2));
  assert.match(nodes['image-metrics-compare'].textContent, /TP 1 · FP 0/);
  assert.deepEqual(paints.canvas, ['TP car','FP heavy_vehicle','FN pedestrian']);
  assert.deepEqual(paints['canvas-compare'], ['TP pedestrian','FP two_wheeler','FN car']);
  for (const kind of ['tp','fp','fn']) {
    const control = nodes['filter-' + kind];
    assert.equal(control.disabled, false);
    control.checked = false;
    await control.onchange();
    for (const pane of Object.values(paints)) {
      assert.equal(pane.length, 2);
      assert.ok(pane.every(text => !text.startsWith(kind.toUpperCase())));
    }
    control.checked = true;
  }
  nodes.workflow.value = 'ai_assisted'; await nodes.workflow.onchange();
  assert.equal(nodes['compare-workflow'].value, 'manual');
  nodes['compare-workflow'].value = 'ai_prelabel'; await nodes['compare-workflow'].onchange();
  nodes.workflow.value = 'manual'; await nodes.workflow.onchange();
  assert.equal(nodes['compare-canvas-title'].textContent, 'AI-prelabel');
  assert.deepEqual([fetches, decodes], before);
} else if (scenario === 'unified') {
  const subnav = html.split('<nav class="subnav"')[1].split('</nav>')[0];
  for (const target of ['stratum-section', 'roi-section']) assert.ok(subnav.includes(`href="#${target}"`));
  for (const m of Object.values(fixture.metrics)) for(const name of ['heavy_vehicle','two_wheeler','traffic_light']) m.per_class[name]={...quality};
  fixture.anchoring_bias={index:0.042}; fixture.inter_annotator_agreement={status:'unmeasured'};
  for(const [wf,m] of Object.entries(fixture.metrics)){m.resources.human_seconds_per_image=wf==='manual'?90:60;m.resources.image_count=2;m.by_stratum={day_clear:{...quality,images:1},night_clear:{...quality,images:1},adverse_weather:{...quality,images:1},dense_occluded:{...quality,images:1}};}
  fixture.correction={actions:{accepted:5,resized:2,relabeled:1,added:2,deleted:1},by_stratum:{day_clear:{accepted:2,resized:1}}};
  render(fixture); assert.match(nodes['research-strip'].textContent,/Anchoring Bias Index.*\+0\.042/);assert.match(nodes['research-strip'].textContent,/Ch.a .o \(0 .nh chung\)/);
  fixture.inter_annotator_agreement={status:'measured',mean_iou:.887,overlap_images:12};render(fixture);assert.match(nodes['research-strip'].textContent,/0\.887 . 12 .nh ch.ng l.p/);
  assert.ok(nodes['stratum-chart'].children[0].tagName==='svg');assert.equal(rows('stratum-body').length,12);assert.equal(nodes['action-stacked-bars'].children.length,3);
  fixture.metrics.manual.resources.human_seconds_per_image=0;render(fixture);assert.equal(nodes['roi-status'].textContent,'Ch\u01b0a \u0111\u1ee7 d\u1eef li\u1ec7u th\u1eddi gian \u0111o th\u1ef1c t\u1ebf \u0111\u1ec3 ph\u00f3ng chi\u1ebfu chi ph\u00ed.');
  fixture.metrics.manual.resources.human_seconds_per_image=90;fixture.metrics.ai_prelabel.resources.inference_seconds=12;render(fixture);assert.ok(nodes['roi-chart'].children[0].tagName==='svg');
  assert.equal(nodes['sim-scale-val'].textContent,'50.000');nodes['sim-scale'].value='60000';nodes['sim-scale'].oninput();assert.equal(nodes['sim-scale-val'].textContent,'60.000');
  const assistedSummary = () => nodes['roi-summary'].children[2].textContent;
  assert.equal(assistedSummary(), 'AI-assisted101.000.000 VND · Tiết kiệm 49.000.000 VND · 500 giờ công');
  assert.doesNotMatch(nodes['roi-summary'].textContent, /VND\/giờ/);
  delete fixture.metrics.ai_prelabel.resources.inference_seconds;
  render(fixture);
  assert.equal(nodes['roi-summary'].children[1].textContent, 'AI-prelabelN/A');
  assert.equal(assistedSummary(), 'AI-assistedN/A');
  assert.equal(nodes['roi-chart'].children[0].children.filter(n => n.tagName === 'path').length, 1);
  fixture.metrics.ai_prelabel.resources.inference_seconds = 12;
  fixture.metrics.ai_assisted.resources.human_seconds_per_image = 120;
  render(fixture);
  assert.equal(assistedSummary(), 'AI-assisted201.000.000 VND · Tiết kiệm 0 VND · 0 giờ công');
  const strokes = [], backgrounds = [], captions = [];
  nodes.canvas.getContext = () => ({
    drawImage() {}, setLineDash() {}, measureText() { return {width: 20}; },
    strokeRect() { strokes.push(this.strokeStyle); },
    fillRect() { backgrounds.push(this.fillStyle); },
    fillText(text) { captions.push(text); },
  });
  nodes.gt.checked = false; nodes['error-mode'].checked = false; nodes['action-mode'].checked = true;
  context.actionData = {image:{width:100,height:80}, correction_actions:{1:'accepted',2:'resized',3:'relabeled',4:'added'}, annotations:{ai_assisted:[1,2,3,4,5].map(id=>({id,category_id:id,bbox:[0,0,10,10]}))}};
  vm.runInContext('paintWorkflow($("canvas"), "ai_assisted", actionData, {})', context);
  assert.deepEqual(strokes, ['#16a34a','#2563eb','#d97706','#7c3aed','#44aaff']);
  assert.deepEqual(backgrounds, strokes);
  assert.deepEqual(captions, ['[accepted] car','[resized] heavy_vehicle','[relabeled] pedestrian','[added] two_wheeler','traffic_light']);
  nodes['theme-toggle'].onclick();assert.equal(context.document.documentElement.getAttribute('data-theme'),'dusk');assert.equal(nodes['theme-toggle'].textContent,'Cobalt');
  nodes['stratum-filter'].value='night_clear';context.imagesFixture=[{id:1,file_name:'day',attributes:{stratum:'day_clear'}},{id:2,file_name:'night',attributes:{stratum:'night_clear'}}];vm.runInContext('runImages=imagesFixture;updateImageOptions()',context);assert.deepEqual(nodes.image.children.map(o=>o.value),['2']);
  assert.doesNotMatch(source,/\.innerHTML\b|\.insertAdjacentHTML\b/);
} else if (scenario === 'hallmark') {
  const links=['comparison','timeofday-section','timing-section','viewer','stratum-section','roi-section'].map(id=>{const a=new Element('a');a.setAttribute('href','#'+id);return a;});
  const tabs=['dashboard','inspector','cost'].map(key=>{const b=nodes['tab-btn-'+key];b.id='tab-btn-'+key;return b;});
  context.document.querySelectorAll=selector=>selector==='nav.subnav a'?links:tabs;
  const uiContext=vm.createContext({...context, document:context.document});
  vm.runInContext(source, uiContext);
  tabs[1].listeners.click();assert.equal(nodes.viewer.hidden,false);assert.equal(nodes.comparison.hidden,true);assert.equal(nodes['roi-section'].hidden,true);
  tabs[2].listeners.click();assert.equal(nodes['roi-section'].hidden,false);assert.equal(tabs[2].getAttribute('aria-selected'),'true');
  tabs[0].listeners.click();assert.equal(nodes.comparison.hidden,false);assert.equal(nodes.viewer.hidden,true);
  links[3].listeners.click({});assert.equal(nodes.viewer.hidden,false);
  links[4].listeners.click({});assert.equal(nodes.comparison.hidden,false);
  for (const m of Object.values(fixture.metrics)) m.by_stratum=Object.fromEntries(['day_clear','night_clear','adverse_weather','dense_occluded'].map(k=>[k,{...quality,images:1}]));
  for(const id of ['sim-human-rate','sim-machine-rate','sim-scale']){const input=nodes[id];const attrs=html.match(new RegExp('<input id="'+id+'"[^>]+>'))[0];input.min=attrs.match(/min="([^"]+)"/)[1];input.max=attrs.match(/max="([^"]+)"/)[1];}
  uiContext.fixture=fixture;vm.runInContext('current=fixture;render()',uiContext);
  const strataChart=nodes['stratum-chart'];assert.equal(strataChart.children[1].className,'legend-row');
  assert.equal(strataChart.children[0].children.filter(n=>n.tagName==='rect').length,12);
  for(const label of ['0%','25%','50%','75%','100%','Daytime Clear','Nighttime Glare','Adverse Weather','Dense Occluded'])assert.ok(strataChart.textContent.includes(label));
  assert.equal(strataChart.children[0].children.filter(n=>n.attributes?.class==='axis').length,2);
  const roi=nodes['roi-chart'];assert.equal(roi.children[1].className,'legend-row');assert.equal(roi.children[0].children.filter(n=>n.tagName==='path').length,3);
  assert.equal(roi.children[0].children.filter(n=>n.attributes?.class==='axis').length,2);
  for(const label of ['VND','1k','5k','15k','30k','50k','75k','100k'])assert.ok(roi.textContent.includes(label));
  assert.equal(roi.children[0].children.filter(n=>n.tagName==='circle').length,7);
  nodes['sim-scale'].value='100000';nodes['sim-scale'].oninput();assert.equal(nodes['sim-scale'].style['--range-pct'],'100%');
  nodes['sim-scale'].value='1000';nodes['sim-scale'].oninput();assert.equal(nodes['sim-scale'].style['--range-pct'],'0%');
} else if (scenario === 'autoload') {
  const requests=[];nodes.run.value='';
  const auto=vm.createContext({...context,fetch:async url=>{requests.push(url);return {ok:true,json:async()=>url==='/runs'?[{run_id:'first',data_kind:'measured'}]:url.endsWith('/metrics')?fixture:[]};}});
  vm.runInContext(source,auto);await new Promise(resolve=>setImmediate(resolve));await new Promise(resolve=>setImmediate(resolve));
  assert.equal(nodes.run.value,'first');assert.ok(requests.includes('/runs/first/metrics'));assert.ok(requests.includes('/runs/first/images'));assert.equal(nodes.metrics.children.length,3);
} else if (scenario === 'reference') {
  const referenceSource=fs.readFileSync('src/annotabench/static/reference.js','utf8');
  const refNodes=Object.fromEntries(['image','image-counter','prev-image','next-image','hash','canvas','status','split-label','upload-reference','upload-status','upload-button','reference-file','revision-notes'].map(id=>[id,new Element('div')]));
  const backgrounds=[], texts=[];
  refNodes.canvas.getContext=()=>({drawImage(){},strokeRect(){},measureText(){return {width:25};},fillRect(...args){backgrounds.push(args);},fillText(text){assert.equal(this.fillStyle,'#ffffff');texts.push(text);}});
  const ref={images:[{id:1,file_name:'a',width:320,height:240},{id:2,file_name:'b',width:1280,height:720}],categories:[{id:9,name:'custom'}],annotations:[{image_id:1,category_id:9,bbox:[0,0,10,10]}]};
  const doc={getElementById:id=>refNodes[id],createElement:tag=>new Element(tag)};
  const refContext=vm.createContext({document:doc,location:{search:'?split=final'},URLSearchParams,Image:class {async decode(){}},fetch:async()=>({ok:true,json:async()=>({reference:ref,reference_sha256:'hash'})})});
  vm.runInContext(referenceSource,refContext); await new Promise(resolve=>setImmediate(resolve));
  assert.equal(refNodes['image-counter'].textContent,'1 / 2'); assert.ok(backgrounds.length); assert.ok(texts.includes('custom'));
  await refNodes['next-image'].onclick(); assert.equal(refNodes['image-counter'].textContent,'2 / 2'); assert.equal(refNodes['next-image'].disabled,true);
  for(const tagName of ['INPUT','TEXTAREA','SELECT']) {doc.activeElement={tagName};doc.onkeydown({key:'ArrowLeft',preventDefault(){}});assert.equal(refNodes.image.value,'2');}
  doc.activeElement={tagName:'BODY'}; doc.onkeydown({key:'ArrowLeft',preventDefault(){}}); assert.equal(refNodes.image.value,'1');
  assert.doesNotMatch(referenceSource,/\.innerHTML\b|\.insertAdjacentHTML\b/);
  let uploaded;
  refNodes['reference-file'].files=[{size:100,text:async()=>JSON.stringify(ref)}];
  refNodes['revision-notes'].value='Source verified';
  refContext.fetch=async(url,opts)=>{
    if(opts?.method==='POST') { uploaded=JSON.parse(opts.body); return {ok:true,json:async()=>({images:2,annotations:1,audit_current:false})}; }
    return {ok:true,json:async()=>({reference:ref,reference_sha256:'new-hash'})};
  };
  await refNodes['upload-reference'].onsubmit({preventDefault(){}});
  assert.equal(uploaded.reference_sha256,'hash'); assert.equal(uploaded.notes,'Source verified');
  assert.equal(uploaded.reference.images.length,2); assert.match(refNodes['upload-status'].textContent,/Đã lưu/);
  refNodes['reference-file'].files=[{size:10,text:async()=>'{bad json'}]; uploaded=null;
  await refNodes['upload-reference'].onsubmit({preventDefault(){}});
  assert.equal(uploaded,null); assert.match(refNodes['upload-status'].textContent,/Chưa lưu/);
} else if (scenario === 'annotator') {
  render(fixture);
  let drawCalls = 0;
  nodes.canvas.getContext = () => ({
    drawImage() { drawCalls++; }, clearRect() {}, strokeRect() {},
    setLineDash() {}, measureText() { return {width: 20}; }, fillRect() {}, fillText() {},
  });
  context.Image = class { async decode() {} };
  const sampleImages = [
    {id: 1, file_name: 'img1.jpg', width: 100, height: 80, attributes: {stratum: 'day_clear', annotators: {manual: 'A1', ai_assisted: 'A2'}}},
    {id: 2, file_name: 'img2.jpg', width: 100, height: 80, attributes: {stratum: 'night_clear', annotators: {manual: 'A2', ai_assisted: 'A1'}}},
    {id: 3, file_name: 'img3.jpg', width: 100, height: 80, attributes: {stratum: 'day_clear', annotators: {manual: 'A1', ai_assisted: 'A1'}}},
  ];
  context.fetch = async url => {
    const id = Number(url.split('/').pop());
    const found = sampleImages.find(im => im.id === id) || sampleImages[0];
    return {ok: true, json: async () => ({image: found, annotations: {}})};
  };
  nodes.run.value = 'r';
  nodes.workflow.value = 'manual';
  context.imagesFixture = sampleImages;
  vm.runInContext('runImages = imagesFixture; updateImageOptions();', context);
  assert.equal(nodes['annotator-filter'].disabled, false);
  assert.deepEqual(nodes['annotator-filter'].children.map(o => [o.value, o.textContent]), [
    ['all', 'Tất cả thành viên'], ['A1', 'A1 · 2 ảnh'], ['A2', 'A2 · 1 ảnh'],
  ]);
  nodes['annotator-filter'].value = 'A1';
  await nodes['annotator-filter'].onchange();
  assert.deepEqual(nodes.image.children.map(o => o.value), ['1', '3']);
  assert.ok(nodes['image-list'].children[0].textContent.includes('A1'));
  assert.equal(nodes['image-status'].textContent, '100 × 80 px · Manual: A1 · AI-assisted: A2');

  nodes.workflow.value = 'ai_assisted';
  await nodes.workflow.onchange();
  assert.deepEqual(nodes['annotator-filter'].children.map(o => [o.value, o.textContent]), [
    ['all', 'Tất cả thành viên'], ['A1', 'A1 · 2 ảnh'], ['A2', 'A2 · 1 ảnh'],
  ]);
  assert.deepEqual(nodes.image.children.map(o => o.value), ['2', '3']);

  nodes.workflow.value = 'ai_prelabel';
  await nodes.workflow.onchange();
  assert.deepEqual(nodes.image.children.map(o => o.value), ['1', '2', '3']);

  nodes.workflow.value = 'manual';
  nodes['annotator-filter'].value = 'A2';
  nodes['stratum-filter'].value = 'day_clear';
  await nodes['stratum-filter'].onchange();
  assert.equal(nodes['image-counter'].textContent, '0 / 0');
  assert.equal(nodes['image-status'].textContent, 'Không có ảnh khớp bộ lọc.');

  nodes['stratum-filter'].value = 'all';
  context.legacyFixture = [{id: 10, file_name: 'legacy.jpg', width: 100, height: 80, attributes: {stratum: 'day_clear'}}];
  vm.runInContext('runImages = legacyFixture; updateImageOptions();', context);
  assert.equal(nodes['annotator-filter'].disabled, true);
  assert.equal(nodes['annotator-filter'].value, 'all');
  assert.deepEqual(nodes.image.children.map(o => o.value), ['10']);
  assert.ok(drawCalls > 0);
} else { throw Error(`Unknown scenario: ${scenario}`); }
console.log(`dashboard ${scenario} passed`);
}
check().catch(error => { console.error(error); process.exitCode = 1; });
