const $ = id => document.getElementById(id);
const labels = {manual:'Manual',ai_prelabel:'AI-prelabel',ai_assisted:'AI-assisted'};
const names = ['car','truck','bus','pedestrian'];
let current = null;
let imageRequest = 0;
const number = (value, digits=3) => value === null || value === undefined || !Number.isFinite(Number(value)) ? 'N/A' : Number(value).toFixed(digits);
const minutes = value => value == null ? null : value / 60;
const workflowLabel = key => labels[key] ?? key ?? 'N/A';
function tableRow(body, values) {
  const row = document.createElement('tr');
  for (const value of values) {
    const cell = document.createElement('td');
    cell.textContent = value ?? 'N/A';
    row.append(cell);
  }
  body.append(row);
}
function emptyTable(body, columns, message) {
  const row = document.createElement('tr');
  const cell = document.createElement('td');
  cell.colSpan = columns;
  cell.textContent = message;
  row.append(cell);
  body.append(row);
}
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
async function json(url) { const r = await fetch(url); if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }
function save(filename, text, type='application/json') {const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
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
}
$('run').onchange=async()=>{try{if(!$('run').value)return;const id=$('run').value;current=await json(`/runs/${id}/metrics`);if(id!==$('run').value)return;render();$('status').textContent=current.data_kind==='synthetic_fixture'?'DỮ LIỆU KIỂM THỬ TỔNG HỢP · Chỉ dùng kiểm tra phần mềm':'Dữ liệu thực · Kiểm tra provenance và audit trước khi kết luận';const images=await json(`/runs/${id}/images`);$('image').replaceChildren();for(const im of images){const option=document.createElement('option');option.value=im.id;option.textContent=im.file_name;$('image').append(option);}draw();}catch(e){$('status').textContent=e.message;}};
$('class').onchange=render;$('download').onclick=()=>{if(current)save(`benchmark-${current.run_id}.json`,JSON.stringify(current,null,2));};
async function draw(){if(!current||!$('image').value)return;const request=++imageRequest;const run=$('run').value;const id=$('image').value;try{const data=await json(`/runs/${run}/images/${id}`);const img=new Image();img.src=`/runs/${run}/images/${id}/file`;await img.decode();if(request!==imageRequest)return;const canvas=$('canvas');canvas.width=data.image.width;canvas.height=data.image.height;const ctx=canvas.getContext('2d');ctx.drawImage(img,0,0);const sets=$('gt').checked?['reference',$('workflow').value]:[$('workflow').value];for(const name of sets){ctx.strokeStyle=name==='reference'?'#29dc83':'#44aaff';ctx.fillStyle=ctx.strokeStyle;ctx.lineWidth=Math.max(2,canvas.width/450);ctx.font=`${Math.max(14,canvas.width/70)}px Arial`;for(const a of data.annotations[name]){ctx.strokeRect(...a.bbox);ctx.fillText(names[a.category_id-1],a.bbox[0],Math.max(18,a.bbox[1]-5));}}$('image-status').textContent=`${data.image.width} × ${data.image.height} px`; }catch(e){if(request!==imageRequest)return;const canvas=$('canvas');canvas.width=640;canvas.height=120;canvas.getContext('2d').clearRect(0,0,640,120);$('image-status').textContent='Ảnh chưa có trên máy chủ. Cấu hình ANNOTABENCH_IMAGES để xem lớp phủ.';}}
for(const id of ['image','workflow','gt'])$(id).onchange=draw;
let timer=null;
function timerView(){if(!timer)return;for(const [id,key] of [['annotator','annotator'],['timing-workflow','workflow'],['block','block']]){$(id).value=timer[key];$(id).disabled=true;}const active=timer.active+(timer.running?Date.now()-timer.last:0);$('clock').textContent=`${(active/60000).toFixed(1)} phút hoạt động`;$('pause').textContent=timer.running?'Tạm dừng':'Tiếp tục';localStorage.setItem('annotabench-timer',JSON.stringify(timer));}
$('start').onclick=()=>{timer={session_id:crypto.randomUUID(),annotator:$('annotator').value,workflow:$('timing-workflow').value,block:$('block').value,start:Date.now(),last:Date.now(),active:0,running:true};$('start').disabled=true;$('pause').disabled=false;$('finish').disabled=false;timerView();};
$('pause').onclick=()=>{if(timer.running){timer.active+=Date.now()-timer.last;timer.running=false;}else{timer.last=Date.now();timer.running=true;}timerView();};
$('finish').onclick=async()=>{if(!timer)return;const now=Date.now();if(!timer.finishedRecord){timer.active+=timer.running?now-timer.last:0;timer.running=false;timer.finishedRecord={session_id:timer.session_id,annotator:timer.annotator,workflow:timer.workflow,block:timer.block,active_seconds:timer.active/1000,wall_seconds:(now-timer.start)/1000};}timerView();$('pause').disabled=true;$('finish').disabled=true;const record=timer.finishedRecord;const clean=v=>'"'+String(v).replaceAll('"','""')+'"';const fields=['session_id','annotator','workflow','block','active_seconds','wall_seconds'];save(`timing-${timer.session_id}.csv`,fields.join(',')+'\n'+fields.map(k=>clean(record[k])).join(',')+'\n','text/csv');try{const response=await fetch('/automation/timings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(record)});if(!response.ok){const problem=await response.json();throw Error(problem.detail||response.status);}timer=null;localStorage.removeItem('annotabench-timer');for(const id of ['annotator','timing-workflow','block'])$(id).disabled=false;$('start').disabled=false;$('timer-status').textContent='Đã lưu session trên máy chủ, tự gộp CSV và tải bản sao. Có thể đóng tab này.';}catch(e){$('finish').disabled=false;$('timer-status').textContent='Đã tải CSV nhưng chưa lưu máy chủ: '+e.message+'. Phiên được giữ lại; bấm Hoàn tất để thử lại.';}};
const stored=localStorage.getItem('annotabench-timer');if(stored){try{timer=JSON.parse(stored);if(timer.running){timer.active+=Math.max(0,timer.lastSaved-timer.last)||0;}timer.running=false;timer.last=Date.now();$('start').disabled=true;$('pause').disabled=false;$('finish').disabled=false;$('timer-status').textContent='Đã khôi phục session ở trạng thái tạm dừng. Kiểm tra khoảng thời gian từ lần lưu cuối.';}catch{localStorage.removeItem('annotabench-timer');}}
if(!timer){const params=new URLSearchParams(location.search);for(const [key,id] of [['annotator','annotator'],['block','block']]){if(params.has(key))$(id).value=params.get(key);}if(['manual','ai_assisted'].includes(params.get('workflow')))$('timing-workflow').value=params.get('workflow');}
setInterval(()=>{if(timer){timer.lastSaved=Date.now();timerView();}},1000);
json('/runs').then(runs=>{for(const r of runs){const option=document.createElement('option');option.value=r.run_id;option.textContent=`${r.data_kind} · ${r.run_id.slice(0,12)}`;$('run').append(option);}$('status').textContent=runs.length?'Chọn run để xem kết quả.':'Chưa có benchmark. Chạy lệnh evaluate hoặc fixture kiểm thử theo README.';}).catch(e=>$('status').textContent=e.message);
