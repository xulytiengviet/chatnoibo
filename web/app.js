"use strict";
const $=id=>document.getElementById(id); let state, timer, lastId=0, busy=false, loaded=false; const sources=new Map();
const showError=e=>{$("error").textContent=e.message||String(e)};
async function api(path,data,headers={}){
 const o={method:data===undefined?"GET":"POST",headers:{"X-Chat-Request":"1",...headers}};
 if(data!==undefined){if(data instanceof Blob)o.body=data;else{o.headers["Content-Type"]="application/json";o.body=JSON.stringify(data)}}
 const r=await fetch(path,o), d=await r.json(); if(!r.ok)throw Error(d.error||r.status); return d;
}
function bind(id,fn){$(id).onclick=()=>Promise.resolve().then(fn).catch(showError)}
function options(el,peers,room=false){const old=el.value;el.replaceChildren();for(const p of (room?["*",...peers]:peers)){const o=document.createElement("option");o.value=p;o.textContent=p==="*"?"Phòng LAN chung":p;el.append(o)}if([...el.options].some(o=>o.value===old))el.value=old;}
function button(name,fn){const b=document.createElement("button");b.textContent=name;b.onclick=()=>Promise.resolve().then(fn).catch(showError);return b}
function history(){const h=$("history"),p=$("peer").value;h.replaceChildren();for(const m of state.messages.filter(m=>p==="*"?m.recipient==="*":m.sender===p||m.recipient===p)){const line=document.createElement("p");line.textContent=new Date(m.ts*1000).toLocaleString()+" · "+m.sender+": "+m.body;h.append(line)}h.scrollTop=h.scrollHeight}
async function refresh(){
 if(busy)return; busy=true;
 try{state=await api("/api/state");$("login").hidden=true;$("app").hidden=false;$("status").textContent=state.user+" · LAN hub";$("lanSwitch").checked=state.lan;
 options($("peer"),state.peers,true); options($("filePeer"),state.peers);history();
 const max=Math.max(0,...state.messages.map(m=>m.id));
 if(loaded&&max>lastId&&state.messages.some(m=>m.id>lastId&&m.sender!==state.user)&&"Notification" in window&&Notification.permission==="granted")new Notification("Chat Nội Bộ",{body:"Có tin nhắn mới"});
 lastId=Math.max(lastId,max);loaded=true;
 $("blocked").replaceChildren(...state.blocks.map(p=>button("Bỏ chặn "+p,async()=>{await api("/api/block",{peer:p,block:false});await refresh()})));
 const list=$("transfers"); list.replaceChildren(); for(const t of state.transfers){const row=document.createElement("div");const label=document.createElement("span"); label.textContent=t.name+" · "+t.sender+" → "+t.recipient+" · "+t.state+" · "+t.offset+"/"+t.size+" byte"+(t.sha?" · SHA-256 "+t.sha:"");row.append(label);
 if(t.recipient===state.user&&t.state==="offered"){for(const action of ["accept","reject"])row.append(button(action==="accept"?"Nhận":"Từ chối",async()=>{await api("/api/transfer/"+t.id+"/"+action,{});await refresh()}))}
 if(t.sender===state.user&&t.state==="accepted"){row.append(button("Tiếp tục",async()=>{let f=sources.get(t.id);if(!f){f=await selectFile();if(!f)return;}await upload(t,f)}))}
 if(t.recipient===state.user&&t.state==="complete"){const a=document.createElement("a");a.textContent="Tải file";a.href="/api/transfer/"+t.id+"/download";row.append(a)}
 list.append(row)}
 }finally{busy=false}
}
function selectFile(){return new Promise(resolve=>{const x=document.createElement("input");x.type="file";x.onchange=()=>resolve(x.files[0]);x.oncancel=()=>resolve(null);x.click()})}
const uploading=new Set();
async function upload(t,f){if(uploading.has(t.id))return;if(f.size!==t.size||f.name!==t.name.split("/").pop())throw Error("Chọn đúng file nguồn, cùng tên và kích thước");if(t.offset>0&&!sources.has(t.id)&&!confirm("Xác nhận file nguồn không bị sửa từ lần gửi trước. Nếu không chắc, tạo yêu cầu mới."))return;uploading.add(t.id);try{let off=t.offset;while(off<f.size){const b=f.slice(off,off+4*1024*1024);const sha=[...new Uint8Array(await crypto.subtle.digest("SHA-256",await b.arrayBuffer()))].map(x=>x.toString(16).padStart(2,"0")).join("");off=(await api("/api/transfer/"+t.id+"/chunk",b,{"X-Offset":String(off),"X-SHA256":sha})).offset;}await api("/api/transfer/"+t.id+"/finish",{});sources.delete(t.id);}finally{uploading.delete(t.id);await refresh()}}
async function offer(files,recipient){if(!recipient||recipient==="*")throw Error("Chọn người nhận riêng");for(const f of files){const t=await api("/api/offer",{recipient,name:f.webkitRelativePath||f.name,size:f.size});sources.set(t.id,f)}await refresh()}
async function config(){if(!state.admin){$("configInfo").textContent="Chỉ quản trị viên có quyền chỉnh sửa";return}const c=await api("/api/config");$("adminFields").hidden=false;$("cidrs").value=c.cidrs.join("\n");$("aiUrl").value=c.ai_url;$("aiModel").value=c.ai_model;$("keyState").textContent=c.key_set?"API key đã cấu hình trên máy chủ":"Không có API key; hỗ trợ AI local không cần key";}
for(const b of document.querySelectorAll("[data-tab]"))b.onclick=()=>{for(const a of document.querySelectorAll("article"))a.hidden=a.id!==b.dataset.tab;if(b.dataset.tab==="config")config().catch(showError)};
bind("sign",async()=>{await api("/api/login",{user:$("user").value,token:$("token").value});$("token").value="";await refresh();clearInterval(timer);timer=setInterval(()=>refresh().catch(()=>{}),2500)});
bind("logout",async()=>{await api("/api/logout",{});location.reload()});
$("lanSwitch").onchange=()=>api("/api/prefs",{lan:$("lanSwitch").checked}).then(refresh).catch(showError);
$("peer").onchange=history;
bind("send",async()=>{await api("/api/chat",{recipient:$("peer").value,body:$("message").value});$("message").value="";await refresh()});
bind("block",async()=>{await api("/api/block",{peer:$("peer").value});await refresh()});
bind("notify",async()=>{if("Notification" in window)await Notification.requestPermission()});
bind("chatOffer",()=>offer($("chatFile").files,$("peer").value));
bind("offer",()=>offer([...$("file").files,...$("folder").files],$("filePeer").value));
bind("ask",async()=>{$("answer").textContent="Đang xử lý";try{$("answer").textContent=(await api("/api/ai",{prompt:$("prompt").value})).answer}catch(e){$("answer").textContent="";throw e}});
bind("save",async()=>{await api("/api/config",{cidrs:$("cidrs").value.split(/\n/).filter(x=>x.trim()),ai_url:$("aiUrl").value,ai_model:$("aiModel").value});$("configInfo").textContent="Đã lưu";await config()});
refresh().then(()=>{timer=setInterval(()=>refresh().catch(()=>{}),2500)}).catch(()=>{});
