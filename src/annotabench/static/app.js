// Dashboard tổng hợp KPI của ba workflow, biểu đồ, lớp phủ nhãn và timer theo block.
const $ = id => document.getElementById(id);
const labels = {manual:'Manual',ai_prelabel:'AI-prelabel',ai_assisted:'AI-assisted'};
const names = ['car','truck','bus','pedestrian'];
let current = null;
let imageRequest = 0;
const number = (value, digits=3) => value === null || value === undefined || !Number.isFinite(Number(value)) ? 'N/A' : Number(value).toFixed(digits);
const minutes = value => value == null ? null : value / 60;
const workflowLabel = key => labels[key] ?? key ?? 'N/A';
// Xuất CSV có BOM UTF-8 và CRLF; escape dấu nháy để bảng tính đọc đúng tiếng Việt và giá trị nhiều dòng.
function buildSummaryCsv(runData, classFilter) {
  const header = 'run_id,data_kind,class_filter,workflow,precision,recall,f1,matched_iou,map_50_95,human_minutes,inference_seconds,human_seconds_per_image,human_seconds_per_box,cost';
  const escape = value => '"' + String(value ?? 'N/A').replaceAll('"', '""') + '"';
  const rows = Object.keys(labels).map(workflow => {
    const m = runData?.metrics?.[workflow] ?? {};
    const q = (classFilter === 'overall' ? m.overall : m.per_class?.[classFilter]) ?? {};
    const r = m.resources ?? {};
    return [runData?.run_id, runData?.data_kind, classFilter, workflow,
      q.precision, q.recall, q.f1, q.matched_iou, m.coco_ap?.map_50_95,
      minutes(r.human_active_seconds), r.inference_seconds, r.human_seconds_per_image,
      r.human_seconds_per_box, r.cost].map(escape).join(',');
  });
  return '\ufeff' + [header, ...rows].join('\r\n') + '\r\n';
}
// Lớp phủ TP/FP/FN ghép tham lam cùng lớp theo IoU giảm dần; chỉ phục vụ viewer, không thay evaluator.
function classifyBoxes(gtBoxes, predBoxes, threshold=0.5) {
  const iou = (a, b) => {
    const [ax, ay, aw, ah] = a.bbox;
    const [bx, by, bw, bh] = b.bbox;
    const intersection = Math.max(0, Math.min(ax + aw, bx + bw) - Math.max(ax, bx))
      * Math.max(0, Math.min(ay + ah, by + bh) - Math.max(ay, by));
    const union = Math.max(0, aw) * Math.max(0, ah) + Math.max(0, bw) * Math.max(0, bh) - intersection;
    return union > 0 ? intersection / union : 0;
  };
  const pairs = [];
  gtBoxes.forEach((gt, g) => predBoxes.forEach((pred, p) => {
    if (gt.category_id !== pred.category_id) return;
    const overlap = iou(gt, pred);
    if (overlap >= threshold) pairs.push({g, p, overlap});
  }));
  pairs.sort((a, b) => b.overlap - a.overlap || a.g - b.g || a.p - b.p);
  const matchedGt = new Set(), matchedPred = new Set();
  for (const {g, p} of pairs) {
    if (matchedGt.has(g) || matchedPred.has(p)) continue;
    matchedGt.add(g); matchedPred.add(p);
  }
  return {tp: predBoxes.filter((_, p) => matchedPred.has(p)),
    fp: predBoxes.filter((_, p) => !matchedPred.has(p)),
    fn: gtBoxes.filter((_, g) => !matchedGt.has(g))};
}
// Dựng thanh biểu đồ bằng node DOM, giới hạn chiều rộng hiển thị theo tỷ lệ hợp lệ.
function addBar(body, labelText, fraction, valueText) {
  const row = document.createElement('div'); row.className = 'bar-row';
  const label = document.createElement('span'); label.textContent = labelText;
  const track = document.createElement('div'); track.className = 'bar';
  const fill = document.createElement('span');
  fill.style.width = `${Number.isFinite(fraction) ? Math.max(0, Math.min(1, fraction)) * 100 : 0}%`;
  track.append(fill);
  const value = document.createElement('span'); value.textContent = valueText;
  row.append(label, track, value); body.append(row);
}
// Tách chỉ số seed CVAT khỏi AP ngưỡng thấp; hiển thị thời gian và các loại chỉnh sửa với mẫu số riêng.
function renderSummaryCharts() {
  const operating = current.ai_prelabel_operating?.overall;
  $('operating-summary').textContent = operating
    ? `Snapshot AI seed vào CVAT · cvat_seed_conf ${number(current.provenance?.config?.cvat_seed_conf)} · Precision ${number(operating.precision)} · Recall ${number(operating.recall)} · F1@.50 ${number(operating.f1)} · Matched IoU ${number(operating.matched_iou)}. metrics["ai_prelabel"] vẫn giữ AP đầy đủ ở ngưỡng thấp.`
    : 'Chế độ 1 ngưỡng (AI-prelabel dùng chung một snapshot cho AP và CVAT seed).';
  const times = ['manual', 'ai_assisted'].map(w => current.metrics?.[w]?.resources?.human_active_seconds);
  const timeBars = $('time-bars'); timeBars.replaceChildren();
  if (times.every(value => Number.isFinite(value) && value > 0)) {
    ['manual', 'ai_assisted'].forEach((w, i) => addBar(timeBars, labels[w], times[i] / Math.max(...times), `${number(minutes(times[i]))} phút`));
  } else timeBars.textContent = 'Chưa có dữ liệu thời gian đo để vẽ biểu đồ.';
  const correctionBars = $('correction-bars'); correctionBars.replaceChildren();
  const c = current.correction ?? {};
  if (c.initial_boxes > 0) {
    for (const [label, count, denominator] of [['Xóa', c.deleted, c.initial_boxes], ['Đổi lớp', c.class_changed, c.initial_boxes], ['Sửa hộp', c.geometry_changed, c.initial_boxes], ['Thêm', c.added, c.final_boxes]]) {
      const ratio = count == null || !(denominator > 0) ? null : count / denominator;
      addBar(correctionBars, label, ratio, ratio == null ? 'N/A' : `${number(ratio * 100, 1)}%`);
    }
  } else correctionBars.textContent = 'Không có hộp AI ban đầu để vẽ phân bố chỉnh sửa.';
}
// Tính F1 và matched IoU theo ảnh từ TP/FP/FN và tổng IoU đã ghi trong run.
function renderImageMetrics(id, workflow) {
  const q = current?.metrics?.[workflow]?.per_image?.find(item => String(item.image_id) === String(id));
  const denominator = q && q.tp != null && q.fp != null && q.fn != null ? 2 * q.tp + q.fp + q.fn : null;
  const f1 = denominator > 0 ? 2 * q.tp / denominator : null;
  const matchedIou = q?.tp > 0 && q.iou_sum != null ? q.iou_sum / q.tp : null;
  $('image-metrics').textContent = `TP ${number(q?.tp, 0)} · FP ${number(q?.fp, 0)} · FN ${number(q?.fn, 0)} · F1 ${number(f1)} · Matched IoU ${number(matchedIou)}`;
}
// Gán textContent cho từng ô để dữ liệu được hiển thị an toàn như văn bản.
function tableRow(body, values) {
  const row = document.createElement('tr');
  for (const value of values) {
    const cell = document.createElement('td');
    cell.textContent = value ?? 'N/A';
    row.append(cell);
  }
  body.append(row);
}
// Tạo hàng thông báo chiếm đủ cột khi bảng không có dữ liệu.
function emptyTable(body, columns, message) {
  const row = document.createElement('tr');
  const cell = document.createElement('td');
  cell.colSpan = columns;
  cell.textContent = message;
  row.append(cell);
  body.append(row);
}
// Speedup là active time Manual chia AI-assisted; giữ riêng active và wall time trong bảng chi tiết.
function renderTiming() {
  const manual = current.metrics?.manual?.resources ?? {};
  const assisted = current.metrics?.ai_assisted?.resources ?? {};
  if (manual.human_active_seconds > 0 && assisted.human_active_seconds > 0) {
    const delta = manual.human_seconds_per_image == null || assisted.human_seconds_per_image == null
      ? null : (manual.human_seconds_per_image - assisted.human_seconds_per_image) / 60;
    $('speed-summary').textContent = `Speedup Manual / AI-assisted: ${number(manual.human_active_seconds / assisted.human_active_seconds, 2)}× · Chênh lệch Manual − AI-assisted: ${number(delta)} phút/ảnh (công người).`;
  } else {
    $('speed-summary').textContent = 'Chưa đủ dữ liệu timing để tính speedup (N/A)';
  }
  const message = 'Chưa có dữ liệu phân rã thời gian theo annotator/block.';
  const annotators = $('annotator-timing-body');
  const blocks = $('block-timing-body');
  annotators.replaceChildren(); blocks.replaceChildren();
  for (const [annotator, workflows] of Object.entries(current.timing_breakdown?.by_annotator ?? {}).sort(([a], [b]) => a.localeCompare(b))) {
    for (const [workflow, item] of Object.entries(workflows ?? {}).sort(([a], [b]) => a.localeCompare(b))) {
      tableRow(annotators, [annotator, workflowLabel(workflow), number(minutes(item?.active_seconds)),
        number(minutes(item?.wall_seconds)), number(item?.sessions, 0), item?.blocks?.join(', ') ?? 'N/A']);
    }
  }
  for (const [block, item] of Object.entries(current.timing_breakdown?.by_block ?? {}).sort(([a], [b]) => a.localeCompare(b))) {
    tableRow(blocks, [block, item?.annotator, workflowLabel(item?.workflow), number(minutes(item?.active_seconds)),
      number(minutes(item?.wall_seconds)), number(item?.sessions, 0)]);
  }
  if (!annotators.children.length) emptyTable(annotators, 6, message);
  if (!blocks.children.length) emptyTable(blocks, 6, message);
}
// Hiển thị các nhóm điều kiện ánh sáng có trong run theo từng workflow.
function renderTimeofday() {
  const body = $('timeofday-body');
  body.replaceChildren();
  const buckets = [...new Set(Object.values(current.metrics ?? {}).flatMap(m => Object.keys(m.by_timeofday ?? {})))].sort();
  for (const bucket of buckets) {
    for (const workflow of Object.keys(labels)) {
      const q = current.metrics?.[workflow]?.by_timeofday?.[bucket] ?? {};
      tableRow(body, [bucket, labels[workflow], number(q.images, 0), number(q.precision),
        number(q.recall), number(q.f1), number(q.matched_iou)]);
    }
  }
  if (!buckets.length) emptyTable(body, 7, 'Không có phân nhóm timeofday.');
}
// Đọc JSON từ API; chuyển HTTP lỗi thành ngoại lệ để giao diện báo trạng thái.
async function json(url) { const r = await fetch(url); if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }
// Tải tệp từ Blob và thu hồi URL tạm sau khi bắt đầu tải.
function save(filename, text, type='application/json') {const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
// Cập nhật bảng KPI, F1, correction và biểu đồ theo run cùng bộ lọc lớp; dữ liệu thiếu giữ N/A.
function render() {
  if (!current) return;
  $('metrics').replaceChildren(); $('bars').replaceChildren();
  for (const [key,m] of Object.entries(current.metrics ?? {})) {
    const q = ($('class').value==='overall' ? m.overall : m.per_class?.[$('class').value]) ?? {};
    const r = m.resources ?? {};
    const values=[q.precision,q.recall,q.f1,q.matched_iou,m.coco_ap?.map_50_95,minutes(r.human_active_seconds),r.inference_seconds,r.cost,r.human_seconds_per_image,r.human_seconds_per_box];
    tableRow($('metrics'), [workflowLabel(key), ...values.map(v => number(v))]);
    const row=document.createElement('div');row.className='bar-row';const label=document.createElement('span');label.textContent=labels[key];const track=document.createElement('div');track.className='bar';const fill=document.createElement('span');fill.style.width=`${(q.f1??0)*100}%`;track.append(fill);const value=document.createElement('span');value.textContent=number(q.f1);row.append(label,track,value);$('bars').append(row);
  }
  const c=current.correction ?? {};
  $('correction').textContent=`Correction rate ${number(c.correction_rate)} trên ${number(c.initial_boxes, 0)} hộp AI ban đầu · Addition rate ${number(c.addition_rate)} trên ${number(c.final_boxes, 0)} hộp cuối · thêm ${number(c.added, 0)} · xóa ${number(c.deleted, 0)} · đổi lớp ${number(c.class_changed, 0)} · sửa hộp ${number(c.geometry_changed, 0)}. Các nhóm đổi lớp và sửa hộp có thể giao nhau.`;
  $('notes').textContent=`CI 95% của chênh lệch F1 assisted − manual ${current.paired_bootstrap?.percentile_95 == null ? 'N/A' : JSON.stringify(current.paired_bootstrap.percentile_95)}. Chi phí dùng đơn giá trong cấu hình. Human AP dùng score hằng và có độ nhạy thứ tự đồng điểm.`;
  renderTiming();
  renderTimeofday();
  renderSummaryCharts();
}
$('run').onchange=async()=>{try{if(!$('run').value)return;const id=$('run').value;current=await json(`/runs/${id}/metrics`);if(id!==$('run').value)return;render();$('status').textContent=current.data_kind==='synthetic_fixture'?'DỮ LIỆU KIỂM THỬ TỔNG HỢP · Chỉ dùng kiểm tra phần mềm':'Dữ liệu thực · Kiểm tra provenance và audit trước khi kết luận';const images=await json(`/runs/${id}/images`);$('image').replaceChildren();for(const im of images){const option=document.createElement('option');option.value=im.id;option.textContent=im.file_name;$('image').append(option);}draw();}catch(e){$('status').textContent=e.message;}};
$('class').onchange=render;$('download').onclick=()=>{if(current)save(`benchmark-${current.run_id}.json`,JSON.stringify(current,null,2));};
$('download-csv').onclick = () => {
  if (current) save('benchmark-' + current.run_id + '.csv', buildSummaryCsv(current, $('class').value), 'text/csv;charset=utf-8');
};
// Vẽ ảnh gốc cùng hộp, bỏ phản hồi cũ khi người dùng đổi ảnh nhanh.
async function draw() {
  const request = ++imageRequest;
  const run = $('run').value, id = $('image').value, workflow = $('workflow').value;
  renderImageMetrics(id, workflow);
  if (!current || !id) return;
  try {
    const data = await json(`/runs/${run}/images/${id}`);
    const img = new Image(); img.src = `/runs/${run}/images/${id}/file`;
    await img.decode();
    if (request !== imageRequest) return;
    const canvas = $('canvas'); canvas.width = data.image.width; canvas.height = data.image.height;
    const ctx = canvas.getContext('2d'); ctx.drawImage(img, 0, 0);
    ctx.lineWidth = Math.max(2, canvas.width / 450);
    ctx.font = `${Math.max(14, canvas.width / 70)}px Arial`;
    function paint(boxes, color, prefix='', dashed=false) {
      ctx.strokeStyle = color; ctx.fillStyle = color; ctx.setLineDash(dashed ? [6, 4] : []);
      for (const a of boxes) {
        ctx.strokeRect(...a.bbox);
        ctx.fillText(prefix + (names[a.category_id - 1] ?? 'N/A'), a.bbox[0], Math.max(18, a.bbox[1] - 5));
      }
      ctx.setLineDash([]);
    }
    const gtBoxes = data.annotations?.reference ?? [], predBoxes = data.annotations?.[workflow] ?? [];
    if ($('error-mode').checked) {
      const boxes = classifyBoxes(gtBoxes, predBoxes);
      paint(boxes.tp, '#16a34a', 'TP '); paint(boxes.fp, '#dc2626', 'FP ');
      paint(boxes.fn, '#d97706', 'FN ', true);
    } else {
      if ($('gt').checked) paint(gtBoxes, '#29dc83');
      paint(predBoxes, '#44aaff');
    }
    $('image-status').textContent = `${data.image.width} × ${data.image.height} px`;
  } catch (e) {
    if (request !== imageRequest) return;
    const canvas = $('canvas'); canvas.width = 640; canvas.height = 120;
    canvas.getContext('2d').clearRect(0, 0, 640, 120);
    $('image-status').textContent = 'Ảnh chưa có trên máy chủ. Cấu hình ANNOTABENCH_IMAGES để xem lớp phủ.';
  }
}
for(const id of ['image','workflow','gt','error-mode'])$(id).onchange=draw;
// Timer dashboard giữ phiên trong localStorage; finishedRecord cố định số liệu khi thử gửi lại.
let timer=null;
// Cập nhật đồng hồ và khóa các trường định danh của phiên đang lưu.
function timerView(){if(!timer)return;for(const [id,key] of [['annotator','annotator'],['timing-workflow','workflow'],['block','block']]){$(id).value=timer[key];$(id).disabled=true;}const active=timer.active+(timer.running?Date.now()-timer.last:0);$('clock').textContent=`${(active/60000).toFixed(1)} phút hoạt động`;$('pause').textContent=timer.running?'Tạm dừng':'Tiếp tục';localStorage.setItem('annotabench-timer',JSON.stringify(timer));}
$('start').onclick=()=>{timer={session_id:crypto.randomUUID(),annotator:$('annotator').value,workflow:$('timing-workflow').value,block:$('block').value,start:Date.now(),last:Date.now(),active:0,running:true};$('start').disabled=true;$('pause').disabled=false;$('finish').disabled=false;timerView();};
$('pause').onclick=()=>{if(timer.running){timer.active+=Date.now()-timer.last;timer.running=false;}else{timer.last=Date.now();timer.running=true;}timerView();};
$('finish').onclick=async()=>{if(!timer)return;const now=Date.now();if(!timer.finishedRecord){timer.active+=timer.running?now-timer.last:0;timer.running=false;timer.finishedRecord={session_id:timer.session_id,annotator:timer.annotator,workflow:timer.workflow,block:timer.block,active_seconds:timer.active/1000,wall_seconds:(now-timer.start)/1000};}timerView();$('pause').disabled=true;$('finish').disabled=true;const record=timer.finishedRecord;const clean=v=>'"'+String(v).replaceAll('"','""')+'"';const fields=['session_id','annotator','workflow','block','active_seconds','wall_seconds'];save(`timing-${timer.session_id}.csv`,fields.join(',')+'\n'+fields.map(k=>clean(record[k])).join(',')+'\n','text/csv');try{const response=await fetch('/automation/timings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(record)});if(!response.ok){const problem=await response.json();throw Error(problem.detail||response.status);}timer=null;localStorage.removeItem('annotabench-timer');for(const id of ['annotator','timing-workflow','block'])$(id).disabled=false;$('start').disabled=false;$('timer-status').textContent='Đã lưu session trên máy chủ, tự gộp CSV và tải bản sao. Có thể đóng tab này.';}catch(e){$('finish').disabled=false;$('timer-status').textContent='Đã tải CSV nhưng chưa lưu máy chủ: '+e.message+'. Phiên được giữ lại; bấm Hoàn tất để thử lại.';}};
// Phục hồi phiên ở trạng thái tạm dừng; không cộng thời gian từ lúc đóng trang.
const stored=localStorage.getItem('annotabench-timer');if(stored){try{timer=JSON.parse(stored);if(timer.running){timer.active+=Math.max(0,timer.lastSaved-timer.last)||0;}timer.running=false;timer.last=Date.now();$('start').disabled=true;$('pause').disabled=false;$('finish').disabled=false;$('timer-status').textContent='Đã khôi phục session ở trạng thái tạm dừng. Kiểm tra khoảng thời gian từ lần lưu cuối.';}catch{localStorage.removeItem('annotabench-timer');}}
if(!timer){const params=new URLSearchParams(location.search);for(const [key,id] of [['annotator','annotator'],['block','block']]){if(params.has(key))$(id).value=params.get(key);}if(['manual','ai_assisted'].includes(params.get('workflow')))$('timing-workflow').value=params.get('workflow');}
setInterval(()=>{if(timer){timer.lastSaved=Date.now();timerView();}},1000);
json('/runs').then(runs=>{for(const r of runs){const option=document.createElement('option');option.value=r.run_id;option.textContent=`${r.data_kind} · ${r.run_id.slice(0,12)}`;$('run').append(option);}$('status').textContent=runs.length?'Chọn run để xem kết quả.':'Chưa có benchmark. Chạy lệnh evaluate hoặc fixture kiểm thử theo README.';}).catch(e=>$('status').textContent=e.message);
