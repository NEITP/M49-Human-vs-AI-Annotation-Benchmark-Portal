// Khóa điều khiển timer trước khi xác định vai trò và block; API là nơi kiểm tra quyền cuối cùng.
// Shared by manager timer and participant-only timer. API remains authoritative.
// Vô hiệu hóa các nút trước khi danh tính được kiểm tra.
for(const id of ['start','pause','finish'])document.getElementById(id).disabled=true;
if(typeof identityAllowed!=='undefined')identityAllowed=false;
// Người phụ trách dùng điều khiển quản lý; annotator phải khớp vai trò phiên đã lưu và block/workflow được giao.
identityReady.then(async user=>{
  if(typeof timerRole!=='undefined')timerRole=user.role;
  if(user.role==='A5'){
    if(typeof identityAllowed!=='undefined')identityAllowed=true;
    document.getElementById('start').disabled=Boolean(timer);
    document.getElementById('pause').disabled=!timer||Boolean(timer.finishedRecord);
    document.getElementById('finish').disabled=!timer;
    if(typeof timerControls==='function')timerControls();
    return;
  }
  if(timer&&timer.annotator!==user.role){timer=null;if(typeof identityAllowed!=='undefined')identityAllowed=false;document.getElementById('timer-status').textContent='Phiên đang lưu thuộc tài khoản khác. Hãy đăng xuất và dùng lại đúng tài khoản hoặc profile trình duyệt riêng.';return;}
  const response=await fetch('/automation/status');if(!response.ok)throw Error('Không tải được assignment');
  const data=await response.json();const tasks=Object.values(data).flatMap(s=>s.tasks);
  const selected=tasks.find(t=>t.block===document.getElementById('block').value)||tasks[0];
  if(!selected)throw Error('Chưa có block được giao');
  document.getElementById('annotator').value=user.role;document.getElementById('annotator').disabled=true;
  if(!timer){document.getElementById('block').value=selected.block;document.getElementById('timing-workflow').value=selected.workflow;}
  const start=document.getElementById('start');const original=start.onclick;
  start.onclick=()=>{if(!tasks.some(t=>t.block===document.getElementById('block').value&&t.workflow===document.getElementById('timing-workflow').value)){document.getElementById('timer-status').textContent='Chọn block được giao từ trang workflow.';return;}document.getElementById('annotator').value=user.role;original();};
  start.disabled=Boolean(timer);document.getElementById('pause').disabled=!timer||Boolean(timer.finishedRecord);document.getElementById('finish').disabled=!timer;
  if(typeof identityAllowed!=='undefined')identityAllowed=true;
  if(typeof timerControls==='function')timerControls();
}).catch(e=>document.getElementById('timer-status').textContent=e.message);
