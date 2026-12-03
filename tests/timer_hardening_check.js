// Kiểm tra Timer khi khôi phục phiên, tranh chấp tab và gửi lại timing.
const vm = require('node:vm');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const source = fs.readFileSync('src/annotabench/static/timer.js', 'utf8');
const identity = fs.readFileSync('src/annotabench/static/timer-identity.js', 'utf8');
// Tạo phiên tổng hợp để tái hiện các trạng thái đã lưu.
function session(extra={}) {
  return {session_id:'old',annotator:'A2',workflow:'manual',block:'pilot_A2_manual',start:1000,last:1000,lastSaved:2000,active:1000,running:false,...extra};
}
// Giả lập DOM, đồng hồ và storage; các tab có thể dùng chung kho.
function browser({stored=null, search='', storage=new Map(), tabId='tab-one'}={}) {
  if (stored) storage.set('annotabench-timer', JSON.stringify(stored));
  const nodes = Object.fromEntries(['start','pause','finish','annotator','block','timing-workflow','timer-status','clock','timer-badge'].map(id=>[id,{disabled:true,value:'',textContent:''}]));
  nodes.annotator.value='A2';nodes.block.value='pilot_A2_manual';nodes['timing-workflow'].value='manual';
  let downloads=0;let now=3000;const intervals=[];const events={};
  const context={document:{getElementById:id=>nodes[id],createElement:()=>({click(){downloads++;}})},
    localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)},
    location:{search},URLSearchParams,URL:{createObjectURL:()=>'',revokeObjectURL(){}},Blob:class {},
    crypto:{randomUUID:()=>tabId},Date:class extends Date {constructor(...args){super(...(args.length?args:[now]));}static now(){return now;}},
    setTimeout(){},setInterval:fn=>intervals.push(fn),window:{addEventListener:(name,fn)=>events[name]=fn},
    fetch:async()=>({ok:true,json:async()=>({pilot:{tasks:[{annotator:'A2',block:'pilot_A2_manual',workflow:'manual'}]}})}),
    identityReady:Promise.resolve({role:'A2'})};
  vm.createContext(context);vm.runInContext(source,context);
  return {nodes,storage,events,context,get downloads(){return downloads;},run:code=>vm.runInContext(code,context),tick(value){now=value;intervals.forEach(fn=>fn());}};
}
const cases = {
  async displayAndSave() {
    const b=browser();assert.equal(b.context.document.title,'M49 Timer');
    assert.equal(b.nodes['timer-badge'].textContent,'CHƯA CHẠY');
    b.nodes.start.onclick();b.tick(68000);
    assert.equal(b.nodes.clock.textContent,'01:05');
    assert.match(b.context.document.title,/⏱ 01:05/);
    b.nodes.pause.onclick();assert.equal(b.nodes['timer-badge'].textContent,'TẠM DỪNG');
    assert.match(b.context.document.title,/⏸/);
    await b.nodes.finish.onclick();assert.equal(b.downloads,0);
    assert.equal(b.storage.has('annotabench-timer'),false);
    assert.equal(b.context.document.title,'M49 Timer');
  },
  async fallbackStatuses() {
    for(const status of [401,403,409,422,500]){
      const b=browser();b.context.fetch=async()=>({ok:false,status,json:async()=>({detail:'HTTP '+status})});
      b.nodes.start.onclick();b.tick(5000);await b.nodes.finish.onclick();
      assert.equal(b.downloads,1);assert(b.storage.has('annotabench-timer'));
      assert.equal(b.nodes['timer-badge'].textContent,'CHỜ LƯU LẠI');
      assert.match(b.nodes['timer-status'].textContent,/Hoàn tất/);
      const record=b.run('JSON.stringify(timer.finishedRecord)');
      b.context.fetch=async()=>({ok:true});await b.nodes.finish.onclick();
      assert.equal(b.downloads,1);assert.equal(b.storage.has('annotabench-timer'),false);
    }
  },
// Phiên hoàn tất phải khóa thao tác pause và giữ bản ghi nguyên vẹn.
  finished() {
    const b=browser({stored:session({finishedRecord:{active_seconds:1}})});
    assert.equal(b.nodes.pause.disabled,true);
    const before=b.run('JSON.stringify(timer)');b.nodes.pause.onclick();
    assert.equal(b.run('JSON.stringify(timer)'),before);
    assert.match(b.nodes['timer-status'].textContent,/Hoàn tất/);
  },
// Khôi phục block đã lưu và thông báo nếu URL chỉ sang block khác.
  mismatch() {
    const b=browser({stored:session(),search:'?block=pilot_A2_ai_assisted&workflow=ai_assisted'});
    assert.equal(b.run('timer.block'),'pilot_A2_manual');
    assert.match(b.nodes['timer-status'].textContent,/pilot_A2_manual/);
    assert.match(b.nodes['timer-status'].textContent,/pilot_A2_ai_assisted/);
  },
// Tab thứ hai không được ghi đè phiên mà tab đầu đang giữ.
  tabs() {
    const storage=new Map();const first=browser({storage});first.nodes.start.onclick();
    const before=storage.get('annotabench-timer');
    const second=browser({storage,tabId:'tab-two'});
    assert.equal(second.nodes.start.disabled,true);second.nodes.start.onclick();second.tick(4000);
    assert.equal(storage.get('annotabench-timer'),before);
    assert.match(second.nodes['timer-status'].textContent,/tab/i);
    first.events.pagehide();second.nodes.pause.onclick();
    assert.equal(second.run('timer.running'),true);
  },
// Mất quyền sở hữu storage phải khóa thao tác và ngừng cập nhật phiên.
  storageLoss() {
    const b=browser();b.nodes.start.onclick();const before=b.storage.get('annotabench-timer');
    b.storage.set('annotabench-timer-tab',JSON.stringify({tabId:'other',heartbeat:3000}));
    b.events.storage({key:'annotabench-timer-tab'});b.tick(5000);
    assert.equal(b.nodes.pause.disabled,true);b.nodes.pause.onclick();
    assert.equal(b.storage.get('annotabench-timer'),before);
  },
// Gửi lỗi rồi khôi phục phải giữ nguyên bản ghi đã chốt để gửi lại.
  async retry() {
    const b=browser();b.context.fetch=async()=>({ok:false,json:async()=>({detail:'offline'})});
    b.nodes.start.onclick();b.tick(5000);await b.nodes.finish.onclick();
    const record=b.run('JSON.stringify(timer.finishedRecord)');b.nodes.pause.onclick();b.tick(9000);
    assert.equal(b.run('JSON.stringify(timer.finishedRecord)'),record);
    assert.equal(b.run('timer.running'),false);assert.equal(b.nodes.pause.disabled,true);
    const restored=browser({stored:JSON.parse(b.storage.get('annotabench-timer'))});
    assert.equal(restored.nodes.pause.disabled,true);
    assert.match(restored.nodes['timer-status'].textContent,/Hoàn tất/);
  },
// Phân biệt giãn nhịp nền với khoảng ngủ dài cần tạm dừng.
  sleep() {
    const b=browser();b.nodes.start.onclick();b.tick(4000);b.tick(64000);
    assert.equal(b.run('timer.running'),true,'background throttling must not pause');
    b.tick(400001);
    assert.equal(b.run('timer.running'),false);
    assert.equal(b.run('timer.active'),61000);
    assert.match(b.nodes['timer-status'].textContent,/tạm dừng/);
    assert.ok(b.run('timer.incident'));
  },
// Danh tính annotator phải được khóa đúng vai khi kết thúc timing.
  async worker() {
    const b=browser();vm.runInContext(identity,b.context);await new Promise(setImmediate);
    b.nodes.start.onclick();b.tick(5000);await b.nodes.finish.onclick();
    assert.equal(b.nodes.annotator.disabled,true);assert.equal(b.nodes.annotator.value,'A2');
  },
};
// Chạy mọi kịch bản và báo lỗi bằng mã thoát nếu có trường hợp thất bại.
(async()=>{let failed=0;for(const [name,test] of Object.entries(cases)){try{await test();console.log('PASS '+name);}catch(e){failed++;console.error('FAIL '+name+': '+e.message);}}if(failed)process.exitCode=1;})()
