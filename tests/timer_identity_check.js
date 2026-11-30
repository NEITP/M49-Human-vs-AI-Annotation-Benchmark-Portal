// Kiểm tra ràng buộc danh tính Timer bằng API và DOM giả trong Node VM.
const vm=require('node:vm');const fs=require('node:fs');const assert=require('node:assert/strict');
// Nạp bộ bảo vệ danh tính để chạy độc lập với trình duyệt thật.
const source=fs.readFileSync('src/annotabench/static/timer-identity.js','utf8');
// Phiên sạch nhận đúng vai và block; phiên của vai khác phải bị xóa và khóa.
async function check(stored){const nodes={};for(const key of ['start','pause','finish','annotator','block','timing-workflow','timer-status'])nodes[key]={disabled:false,value:key==='annotator'?'A1':'',textContent:''};let recorded=null;nodes.start.onclick=()=>{recorded=nodes.annotator.value;};const context={timer:stored,identityReady:Promise.resolve({role:'A2'}),document:{getElementById:id=>nodes[id]},fetch:async()=>({ok:true,json:async()=>({pilot:{tasks:[{annotator:'A2',block:'pilot_A2_manual',workflow:'manual'}]}})})};vm.runInNewContext(source,context);await new Promise(setImmediate);if(stored){assert.equal(context.timer,null);assert.equal(nodes.start.disabled,true);assert.equal(nodes.finish.disabled,true);}else{assert.equal(nodes.annotator.value,'A2');assert.equal(nodes.annotator.disabled,true);assert.equal(nodes.block.value,'pilot_A2_manual');assert.equal(nodes.start.disabled,false);nodes.start.onclick();assert.equal(recorded,'A2');}}
// Đối chiếu cả phiên sạch lẫn phiên cũ sai vai trước khi báo thành công.
(async()=>{await check(null);await check({annotator:'A1',running:false});console.log('timer identity scenarios passed');})().catch(e=>{console.error(e);process.exitCode=1;});
