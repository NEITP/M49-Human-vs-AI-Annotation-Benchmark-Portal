// Theo dõi Pilot/Final với liên kết task, timer, form audit và form khóa cấu hình.
const names = {manual:'Manual', ai_assisted:'AI-assisted'};
const states = {not_started:'Chưa bắt đầu', waiting_for_pilot_lock:'Chờ duyệt pilot và khóa cấu hình', cvat_tasks_ready:'Đã chuẩn bị task', waiting_for_human_submissions:'Đang chờ bài gán nhãn', waiting_for_reference_audit:'Chờ audit tham chiếu', waiting_for_measured_timings:'Chờ CSV thời gian', evaluated:'Đã đánh giá', inference_ready:'Đã chạy AI'};
let previous = '';
const drafts = new Map();
// Tạo node bằng textContent để các giá trị được hiển thị an toàn như văn bản.
function element(tag, text) {const node=document.createElement(tag);if(text)node.textContent=text;return node;}
// Form audit gắn hash reference; form khóa Final xác nhận quyết định pilot, giữ bản nháp theo endpoint và hash.
function confirmation(section, endpoint, audit, referenceHash) {
  const draftKey=endpoint+':'+(referenceHash||'');const draft=drafts.get(draftKey)||{};
  const form=element('form');
  form.append(element('h3',audit?'Xác nhận audit tham chiếu':'Duyệt pilot và khóa cấu hình final'));
  form.append(element('p',audit?'Người phụ trách chỉ xác nhận sau khi đã thực sự kiểm tra nhãn nguồn trên ảnh. Ghi phạm vi audit, số ảnh đã xem và các quyết định sửa nhãn.':'Xem kết quả pilot, kiểm tra cấu hình dưới đây rồi xác nhận sử dụng cho final. Thay đổi cấu hình trong configs/automation.json trước khi khóa nếu cần.'));
  const reviewer=element('input');reviewer.required=true;reviewer.placeholder='Tên người phụ trách';reviewer.maxLength=100;form.append(reviewer);
  const notes=element('textarea');notes.required=audit;notes.placeholder=audit?'Phạm vi và ghi chú audit':'Ghi chú duyệt pilot, quyết định model/ngưỡng/guideline (tùy chọn)';notes.rows=4;notes.style.width='100%';notes.style.marginTop='16px';form.append(notes);
  const checkbox=element('input');checkbox.type='checkbox';checkbox.required=true;
  const label=element('label');label.append(checkbox,document.createTextNode(audit?'Tôi đã thực hiện audit được mô tả ở trên.':'Tôi đã xem pilot và đồng ý khóa cấu hình final.'));form.append(label);
  const submit=element('button',audit?'Ghi nhận audit':'Khóa final');submit.type='submit';form.append(submit);const status=element('p');status.role='status';form.append(status);
  reviewer.value=draft.reviewer||'';notes.value=draft.notes||'';checkbox.checked=draft.confirmed||false;form.oninput=()=>drafts.set(draftKey,{reviewer:reviewer.value,notes:notes.value,confirmed:checkbox.checked});
  form.onsubmit=async event=>{event.preventDefault();submit.disabled=true;try{const response=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({reviewer:reviewer.value,notes:notes.value,confirmed:checkbox.checked,reference_sha256:referenceHash})});const result=await response.json();if(!response.ok)throw Error(result.detail||response.status);status.textContent='Đã ghi nhận. Pipeline sẽ tự tiếp tục ở lượt kiểm tra kế tiếp.';}catch(e){status.textContent=e.message;submit.disabled=false;}};
  section.append(form);
}
// Chỉ dựng lại khi trạng thái đổi; hiển thị sức khỏe watcher, block thiếu timing và cổng xác nhận.
async function load() {
  try {
    const response=await fetch('/automation/status');if(!response.ok)throw Error(response.status);
    const data=await response.json();const serialized=JSON.stringify(data);if(serialized===previous)return;previous=serialized;
    const root=document.getElementById('content');root.replaceChildren();
    for(const [split,group] of Object.entries(data)) {
      const section=element('section');section.append(element('h2',split==='pilot'?'Pilot · 12 ảnh':'Final · 48 ảnh'),element('p',states[group.status.status]||group.status.status));
      if(group.watcher&&group.watcher.health!=='ok'&&group.status.status!=='evaluated') {
        const warning=element('p',`Cảnh báo watcher: ${group.watcher.health}${group.watcher.last_check?' · Lần kiểm tra cuối: '+group.watcher.last_check:''}`);warning.role='alert';section.append(warning);
      }
      if(group.tasks.some(task=>task.step))section.append(element('p','Làm đúng thứ tự Bước 1 trước, hoàn thành rồi mới mở Bước 2.'));
      if(group.status.status==='waiting_for_measured_timings'&&group.status.missing_blocks?.length)section.append(element('p','Các block còn thiếu timing: '+group.status.missing_blocks.join(', ')));
      if(!group.tasks.length)section.append(element('p',split==='final'?'Final được mở sau khi đánh giá pilot và khóa cấu hình.':'Task đang được chuẩn bị.'));
      for(const task of group.tasks) {
        const row=element('article');row.style.marginBottom='12px';row.append(element('p',`${task.step?'Bước '+task.step+' · ':''}${task.annotator} · ${names[task.workflow]} · Block: ${task.block}`));
        const timer=element('a','Mở timer');timer.href='/timer.html?'+new URLSearchParams({annotator:task.annotator,workflow:task.workflow,block:task.block})+'#timer';timer.target='_blank';timer.rel='noopener';
        const link=element('a','Mở CVAT');link.href=task.url;link.target='_blank';link.rel='noopener';link.style.marginLeft='24px';row.append(timer,link);section.append(row);
      }
      if(group.reference_sha256){const viewer=element('a','Xem reference (A5)');viewer.href='/reference.html?split='+split;viewer.target='_blank';viewer.rel='noopener';section.append(viewer);}
      if(group.reference_sha256&&!group.audit_current)confirmation(section,'/automation/audit/'+split,true,group.reference_sha256);
      if(split==='pilot'&&group.status.status==='evaluated'&&group.audit_current) {
        section.append(element('pre',JSON.stringify(group.inference_config,null,2)));
        if(data.final.status.status==='waiting_for_pilot_lock'||data.final.status.status==='not_started')confirmation(section,'/automation/final-lock',false);
      }
      root.append(section);
    }
  } catch(e){document.getElementById('content').textContent='Không tải được trạng thái: '+e.message;}
}
// Tải ngay rồi polling mỗi 30 giây để theo dõi tiến trình.
load();setInterval(load,30000);
