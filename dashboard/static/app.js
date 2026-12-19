const API = "http://127.0.0.1:8000";
const $ = id => document.getElementById(id);
function toast(msg){const t=$("toast");t.textContent=msg;t.classList.add("show");setTimeout(()=>t.classList.remove("show"),2800)}
async function request(path, options={}){const r=await fetch(API+path,{...options,headers:{"Content-Type":"application/json",...(options.headers||{})}});const data=await r.json().catch(()=>({error:"Invalid response"}));if(!r.ok)throw new Error(data.error||`HTTP ${r.status}`);return data}
function setStatus(text,kind="neutral"){$("status").textContent=text;$("status").className="pill "+kind}
async function refresh(){
  try{
    const [health,topo,intents,flows]=await Promise.all([request("/health"),request("/topology"),request("/intents"),request("/flows")]);
    $("connection").textContent="Backend connected";$("connection").className="pill ok";
    $("switchCount").textContent=health.switches??topo.live_switches??"—";$("hostCount").textContent=health.hosts??topo.live_hosts??"—";
    $("intentCount").textContent=intents.length;$("flowCount").textContent=flows.total_flows??"—";
    $("topoSwitches").textContent=topo.live_switches??topo.switches?.length??"—";$("topoHosts").textContent=topo.live_hosts??Object.keys(topo.hosts||{}).length??"—";
    $("linkCount").textContent=topo.links?.length??"—";$("capacity").textContent=(topo.link_capacity_mbps??"—")+" Mbps";
    renderIntents(intents);
  }catch(e){$("connection").textContent="Backend offline";$("connection").className="pill bad";toast("Backend not ready: "+e.message)}
}
function renderIntents(items){
  const root=$("intentsList");
  if(!items.length){root.className="list-empty";root.textContent="No active intents.";return}
  root.className="";
  root.innerHTML=items.map(x=>{const i=x.intent||{};const id=i.id??"—";return `<div class="intent-row"><div><b>#${id} · ${escapeHtml(x.command||i.type||"Intent")}</b><small>${escapeHtml(i.type||"")}</small></div><button class="rollback" data-id="${id}">Rollback</button></div>`}).join("");
  root.querySelectorAll("[data-id]").forEach(b=>b.addEventListener("click",()=>rollback(b.dataset.id)));
}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
async function submit(){
  const text=$("command").value.trim();if(!text){toast("Write a network intent first.");return}
  $("sendBtn").disabled=true;setStatus("Processing…");$("emptyResult").classList.add("hidden");$("result").classList.remove("hidden");
  $("resultCommand").textContent=text;$("intentJson").textContent="Translating…";$("validationJson").textContent="Waiting…";$("verificationJson").textContent="Waiting…";$("clarification").classList.add("hidden");
  try{
    const data=await request("/command",{method:"POST",body:JSON.stringify({text})});
    $("intentJson").textContent=JSON.stringify(data.intent??{},null,2);
    $("validationJson").textContent=JSON.stringify(data.validation??{},null,2);
    $("verificationJson").textContent=JSON.stringify({execution:data.execution,verification:data.verification,final_status:data.final_status},null,2);
    if(data.clarification_question||data.explanation){$("clarification").textContent=data.clarification_question||data.explanation;$("clarification").classList.remove("hidden")}
    const good=data.final_status==="VERIFIED"||data.final_status==="EXPLAINED";
    setStatus(data.final_status||"Completed",good?"ok":"bad");toast(data.final_status||"Request completed");await refresh();
  }catch(e){setStatus("Request failed","bad");$("verificationJson").textContent=e.message;toast(e.message)}
  finally{$("sendBtn").disabled=false}
}
async function rollback(id){if(!confirm("Rollback intent #"+id+"?"))return;try{const d=await request("/intents/"+id,{method:"DELETE"});toast(d.status||"Rollback complete");await refresh()}catch(e){toast("Rollback failed: "+e.message)}}
$("sendBtn").addEventListener("click",submit);$("refreshBtn").addEventListener("click",refresh);$("intentsRefresh").addEventListener("click",refresh);
document.querySelectorAll(".example").forEach(b=>b.addEventListener("click",()=>{$("command").value=b.dataset.command;$("command").focus()}));
refresh();setInterval(refresh,15000);
