"use strict";
const $ = id => document.getElementById(id);
let csv = null, report = null, token = null, selection = 0;
const MAX_BYTES = 2 * 1024 * 1024;
function error(message) {
  $("error").textContent = message;
  $("error").hidden = !message;
}
async function request(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json", "X-Local-Token": token},
    body: JSON.stringify(body)
  });
  if (!response.ok && !response.headers.get("content-type")?.includes("json")) throw new Error("Local server error");
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}
const session = request("/api/session").then(data => {token=data.token; $("version").textContent="v"+data.version;})
  .catch(err => error(err.message));
function resetReport() {
  report=null; $("report").hidden=true; $("empty").hidden=false; $("download").disabled=true;
}
function options(el, columns, blank) {
  el.replaceChildren();
  if (blank !== undefined) el.add(new Option(blank,""));
  columns.forEach(col => el.add(new Option(col,col)));
  el.disabled=false;
}
async function loadCsv(text, filename, sample, attempt) {
  if (attempt !== selection) return;
  csv=null; $("run").disabled=true; resetReport(); error("");
  await session;
  try {
    if (new TextEncoder().encode(text).length > MAX_BYTES) throw new Error("File exceeds 2 MiB");
    const data=await request("/api/columns",{csv:text});
    if (attempt !== selection) return;
    options($("timestamp"),data.columns,"Choose timestamp");
    options($("numeric"),data.columns);
    options($("group"),data.columns,"No grouping");
    const match=data.columns.find(c=>/^(timestamp|decision_utc|time|datetime|ts)$/i.test(c));
    $("timestamp").value=match||"";
    $("expected").disabled=true; $("expected").value="";
    $("filename").textContent=filename;
    if(sample){
      $("group").value="source"; $("expected").disabled=false; $("expected").value="sensor-a, sensor-b";
      Array.from($("numeric").options).forEach(o=>o.selected=o.value==="value");
      $("asof").value="2026-01-01T00:01:00Z"; $("age").value="20";
    } else {$("asof").value=""; $("age").value="";}
    csv=text; $("run").disabled=false;
  } catch(err){if(attempt===selection){error(err.message);$("filename").textContent="Unable to load file";}}
}
$("file").addEventListener("change",async e=>{
  const attempt=++selection;
  csv=null; resetReport(); $("run").disabled=true;
  const f=e.target.files[0]; if(!f){$("filename").textContent="No file selected";return;}
  if(f.size>MAX_BYTES){error("File exceeds 2 MiB");return;}
  try{await loadCsv(new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer()),f.name,false,attempt);}
  catch(err){if(attempt===selection) error(err.message);}
});
$("sample").addEventListener("click",async()=>{
  const attempt=++selection; csv=null; resetReport(); $("run").disabled=true; $("file").value="";
  try{const r=await fetch("/example.csv");if(!r.ok)throw new Error("Example unavailable");await loadCsv(await r.text(),"Example · synthetic sensor data",true,attempt);}
  catch(err){if(attempt===selection)error(err.message);}
});
$("group").addEventListener("change",()=>{$("expected").disabled=!$("group").value; if($("expected").disabled)$("expected").value="";});
$("form").addEventListener("submit",async e=>{
  e.preventDefault();if(csv===null)return;
  error("");resetReport();const attempt=selection;$("run").disabled=true;
  try{
    const payload={csv,timestamp:$("timestamp").value,numeric:Array.from($("numeric").selectedOptions,o=>o.value),
      group_by:$("group").value,expected_groups:$("expected").value.split(",").map(v=>v.trim()).filter(Boolean),
      max_gap:Number($("gap").value),input_order:$("order").value,as_of:$("asof").value.trim()||null,
      max_age:$("age").value===""?null:Number($("age").value)};
    const result=await request("/api/audit",payload);
    if(attempt===selection){report=result; render(result);}
  }catch(err){if(attempt===selection)error(err.message);}
  finally {if(attempt===selection)$("run").disabled=false;}
});
const total=(groups,key)=>groups.reduce((n,g)=>n+(g[key]||0),0);
const numericErrors=g=>Object.values(g.invalid_numeric||{}).reduce((a,b)=>a+b,0);
function render(data){
  const groups=data.groups||[{group:"All records",...data}];
  $("report").hidden=false;$("empty").hidden=true;$("download").disabled=false;
  $("status").textContent=data.status==="PASS"?"PASS · No configured checks failed":"WARN · Investigate the flagged checks";
  $("status").className="status"+(data.status==="WARN"?" warn":"");
  const metrics=[["Rows audited",data.rows],["Streams",groups.length],["Gap alerts",total(groups,"gaps_over_limit")],["Timestamp errors",total(groups,"invalid_timestamps")],["Duplicates",total(groups,"duplicate_timestamps")],["Ordering errors",total(groups,"out_of_order")]];
  $("metrics").replaceChildren();
  for(const [label,value] of metrics){const item=document.createElement("div");item.className="metric";const span=document.createElement("span");span.textContent=label;const strong=document.createElement("strong");strong.textContent=value;item.append(span,strong);$("metrics").append(item);}
  $("rows").replaceChildren();
  for(const g of groups){
    const tr=document.createElement("tr");
    const values=[g.group,g.status,g.rows,g.invalid_timestamps,g.duplicate_timestamps,g.out_of_order,g.gaps_over_limit,numericErrors(g),g.freshness||"Not checked"];
    for(let i=0;i<values.length;i++){const td=document.createElement("td");if(i===1){const b=document.createElement("span");b.className="pill"+(g.status==="WARN"?" warn":"");b.textContent=values[i];td.append(b);}else{td.textContent=values[i];}tr.append(td);}
    $("rows").append(tr);
  }
  $("report-note").textContent=(data.missing_group_rows?data.missing_group_rows+" rows had missing or invalid group identifiers. ":"")+"JSON includes detailed thresholds, ages and timestamp summaries. Review sensitive identifiers before sharing.";
}
$("download").addEventListener("click",()=>{
  if(!report)return;const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)+"\n"],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="data-health-report.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
