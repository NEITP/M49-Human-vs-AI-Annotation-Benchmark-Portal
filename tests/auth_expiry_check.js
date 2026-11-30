// Kiểm tra phiên hết hạn khi ghi timing mà vẫn giữ trang Timer.
const vm=require('node:vm');const fs=require('node:fs');const assert=require('node:assert/strict');
// Dựng DOM tối thiểu và bộ đếm để nhận biết yêu cầu ghi bị chặn.
let calls=0;let posts=0;let notice=false;const initial='https://host.example/timer.html';
const context={URL,Headers,location:{href:initial,origin:'https://host.example'},localStorage:{getItem:()=>'{"fixture":"timer"}'},document:{querySelectorAll:()=>[],getElementById:()=>null,createElement:()=>({append(){}}),body:{prepend(node){if(node.id==='session-expired')notice=true;}}},confirm:()=>false};
// Giả lập xác thực thành công ban đầu rồi trả về trạng thái hết phiên.
context.window={fetch:async(url,options={})=>{if(options.method==='POST')posts++;calls++;return calls===1?{ok:true,json:async()=>({username:'alice',role:'A2',csrf:'initial',cvat_url:'https://host.example:8443'})}:{ok:false,status:401,json:async()=>({detail:'Sign in required'})};}};
// Nạp mã xác thực thật vào VM cô lập, không gọi mạng.
vm.runInNewContext(fs.readFileSync('src/annotabench/static/auth.js','utf8'),context);
// Xác nhận không gửi POST, không chuyển trang và có thông báo hết phiên.
(async()=>{await new Promise(setImmediate);const response=await context.window.fetch('/automation/timings',{method:'POST'});assert.equal(response.status,401);assert.equal(posts,0);assert.equal(context.location.href,initial);assert.equal(notice,true);console.log('expired write preserves timer page');})().catch(e=>{console.error(e);process.exitCode=1;});
