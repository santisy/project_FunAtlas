"use strict";
const $ = id => document.getElementById(id);
const nf = new Intl.NumberFormat("en-US");
const count = n => nf.format(n);
const kinds = {lead:"Store description",change:"Developer change",report:"Player report",reaction:"Player reaction",attribution:"Player explanation"};
const stages = {proposal:"Design proposal",explanation:"Explanation",clarify:"Clarification",insufficient:"Insufficient evidence"};
const el = (tag,cls,text) => {
  const out = document.createElement(tag);
  if (cls) out.className=cls;
  if (text!==undefined) out.textContent=text;
  return out;
};
function button(cls,label,fn) {
  const b=el("button",cls,label); b.type="button"; b.addEventListener("click",fn); return b;
}
function link(href,label) {
  const a=el("a","",label+" ↗");
  if (new URL(href).protocol==="https:") a.href=href;
  a.target="_blank";a.rel="noopener noreferrer";return a;
}
function fold(label,contents,open=false) {
  const node=el("details","fold");node.open=open;
  node.append(el("summary","",label),contents);return node;
}
function pairs(data) {
  const dl=el("dl");
  for(const [name,v] of Object.entries(data)) {
    if (v===undefined||v===null||v==="") continue;
    dl.append(el("dt","",name),el("dd","",String(v)));
  }
  return dl;
}
function read(name,fallback) {
  try {return JSON.parse(sessionStorage.getItem(name))??fallback;}catch{return fallback;}
}
function save(name,value) {
  try {sessionStorage.setItem(name,JSON.stringify(value));} catch {warn("Tab storage is unavailable. Keep this page open to retain your thread.");}
}
function warn(message="") {
  $("alert").textContent=message;$("alert").hidden=!message;
  if(message) $("alert").scrollIntoView({block:"nearest"});
}
async function api(path,body={}) {
  const response=await fetch("/api/"+path,{method:"POST",headers:{"X-FunAtlas":"studio","Content-Type":"application/json"},
    mode:"same-origin",referrerPolicy:"same-origin",credentials:"omit",redirect:"error",cache:"no-store",body:JSON.stringify(body)});
  const data=await response.json().catch(()=>null);
  if(!response.ok) throw Error(data?.error||"The private studio could not process the request.");
  return data;
}
let overview, pending=false;
const handoff=read("funatlas.playtestDraft",null);
const activePair=handoff?.pair||read("funatlas.activeReport","");
const stateKey=activePair?"funatlas.report."+activePair:"funatlas.design";
const state=read(stateKey,{thread:[],pins:[],brief:"",note:"",draft:""});
function remember(){
  state.brief=$("brief").value;state.note=$("note").value;state.draft=$("question").value;
  save(stateKey,state);
}
function context(){
  const list=$("pins");list.replaceChildren();
  $("pinHint").hidden=state.pins.length>0;
  $("pinCount").textContent=state.pins.length+" / 3";
  for(const row of state.pins) {
    const b=button("",row.game+" · "+kinds[row.kind]+"  ×",()=>toggle(row)); b.title=row.statement;list.append(b);
  }
  const tags=$("included");tags.replaceChildren();
  if($("brief").value.trim())tags.append(el("span","","Game context"));
  if($("note").value.trim())tags.append(el("span","","Playtest note"));
  if(state.pins.length)tags.append(el("span","",state.pins.length+" pinned"));
  $("new").hidden=!(state.thread.length||state.pins.length||$("note").value||$("brief").value||$("question").value);
  $("new").disabled=pending;
  $("remaining").textContent=$("question").value.length>1900?2200-$("question").value.length+" left":"";
  $("send").disabled=pending||!overview?.available||$("question").value.trim().length<2||state.thread.length>=40;
  for(const b of document.querySelectorAll("[data-pin]")){
    const pinned=state.pins.some(row=>row.key===b.dataset.pin);
    b.textContent=pinned?"✓ Pinned · Remove":"+ Pin to chat";
    b.disabled=!pinned&&state.pins.length===3;
  }
}
function toggle(row){
  if(state.pins.some(r=>r.key===row.key)) state.pins=state.pins.filter(r=>r.key!==row.key);
  else if(state.pins.length<3) state.pins.push({key:row.key,game:row.game,kind:row.kind,statement:row.statement});
  remember();context();
}
function show(tab) {
  warn();
  for(const b of document.querySelectorAll("nav button")){
    const on=b.dataset.tab===tab;$(b.dataset.tab).hidden=!on;
    if(on)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
  }
  if(tab==="data"&&!$("list").children.length)void browse();
  window.scrollTo({top:0});
}
function showNote(row) {
  const a=el("article","note"),bar=el("div","line-heading");
  const pin=button("pin","",()=>toggle(row));pin.dataset.pin=row.key;
  bar.append(el("span","badge "+row.kind,kinds[row.kind]),pin);
  a.append(bar,el("p","",row.statement),el("p","limit",row.limit));
  const info=pairs({
    "Evidence ID":row.key,"Channel":row.source+" · "+row.language,"Build":row.version,
    "Recorded":row.recorded,"Edited":row.edited,"Captured":row.retrieved,
    "Topics":row.topics.map(t=>overview.topics[t]||t).join(", "),
    "Normalized source":row.normalization,"Source span":JSON.stringify(row.span),"SHA-256":row.digest
  });
  if(row.relation)info.append(el("pre","",JSON.stringify(row.relation,null,2)));
  info.append(link(row.url,"Open source"));
  a.append(fold("Source & version",info));return a;
}
let mode="titles",offset=0,nextOffset=null,seq=0,detailSeq=0;
function setMode(value){
  mode=value;
  const evidence=value==="passages";
  $("titles").setAttribute("aria-pressed",String(!evidence));
  $("passages").setAttribute("aria-pressed",String(evidence));
  $("depth").hidden=evidence;$("kind").hidden=!evidence;
  $("query").placeholder=evidence?"Search for a decision or mechanic…":"Search games by title…";
  $("query").setAttribute("aria-label",evidence?"Search evidence":"Search titles");
  $("query").maxLength=evidence?600:140;
  $("query").value="";
  if(evidence) $("query").focus();
  void browse();
}
async function choose(row,control,scroll=true) {
  const token=++detailSeq;
  for(const b of $("list").children)b.setAttribute("aria-pressed",String(b===control));
  const target=$("detail");
  target.replaceChildren(el("p","overline",row.key?kinds[row.kind]:"Steam · "+row.app),el("h2","",row.game||row.title));
  if(row.tags?.length)target.append(el("p","fine",row.tags.join(" · ")));
  if(row.store)target.append(link(row.store,"Store listing"));
  if(scroll&&matchMedia("(max-width:780px)").matches)target.scrollIntoView({block:"start"});
  try{
    const records=row.key?[row]:(await api("evidence",{app:row.app})).records;
    if(token!==detailSeq)return;
    if(!records.length)target.append(el("p","intro","Catalog entry only. No verified source note is available for this title."));
    for(const record of records)target.append(showNote(record));
    context();
  }catch(e){if(token===detailSeq)warn(e.message)}
}
async function browse(start=0) {
  const token=++seq;detailSeq++;offset=start;warn();
  const list=$("list"),q=$("query").value.trim(),topic=$("topic").value||null;
  list.replaceChildren();$("detail").replaceChildren();$("pager").hidden=true;
  const searching=mode==="passages";
  if(searching&&q.length<2) {
    $("matches").textContent="Search the passages";
    for (const phrase of ["Opening hand and energy","Undo and card targeting","Risk on the map","Reward choices"]) {
      list.append(button("result",phrase,()=>{$("query").value=phrase;void browse()}));
    }
    $("detail").append(el("h2","","Search by mechanic"),el("p","intro","Use your own words, or choose a suggestion. Results are ranked against the selected edition without calling a chat model."));
    return;
  }
  $("matches").textContent="Searching…";
  try {
    const result=searching?await api("search",{query:q,kind:$("kind").value||null,topic,limit:12}):
        await api("titles",{title:q||null,depth:$("depth").value,topic,limit:10,offset:start});
    if(token!==seq)return;
    const rows=searching?result:result.games;
    $("matches").textContent=searching?rows.length+" ranked notes":count(result.total)+" games";
    if(!rows.length){$("detail").append(el("h2","","No matches"),el("p","intro","Try a shorter search or clear a filter."));return;}
    if(!searching){
      nextOffset=result.next_offset;
      $("pager").hidden=false;$("prev").disabled=!start;$("next").disabled=nextOffset===null;
      $("range").textContent=`${start+1}–${start+rows.length} of ${count(result.total)}`;
    }
    for(const row of rows){
      const b=button("result","",()=>void choose(row,b));
      const desc=row.key?kinds[row.kind]+" · "+row.statement.slice(0,82)+(row.statement.length>82?"…":""):
        [row.anchors?row.anchors+" reviewed":"",row.leads?row.leads+" store":" "].map(s=>s.trim()).filter(Boolean).join(" · ")||"Catalog only";
      b.append(el("b","",row.game||row.title),el("span","fine",desc));list.append(b);
    }
    list.scrollTop=0;await choose(rows[0],list.firstChild,false);
  }catch(e){if(token===seq){warn(e.message);$("matches").textContent="Search stopped";}}
}
function panel(cls,heading,text) {
  const p=el("div",cls);p.append(el("b","",heading),document.createTextNode(text));return p;
}
function inspect(row) {
  mode="passages"; show("data");seq++;detailSeq++;
  $("query").value="";$("topic").value="";$("kind").value="";
  for(const name of ["titles","passages"])$(name).setAttribute("aria-pressed",String(name===mode));
  $("kind").hidden=false;$("depth").hidden=true;$("pager").hidden=true;
  $("query").placeholder="Search for a decision or mechanic…";$("query").maxLength=600;
  $("matches").textContent="From your conversation";$("list").replaceChildren();
  const b=button("result",row.game,()=>void choose(row,b));$("list").append(b);
  api("evidence",{keys:[row.key]}).then(d=>{if(b.isConnected)void choose(d.records[0],b)}).catch(e=>warn(e.message));
}
function appendTurn(entry){
  const {question,reply:r}=entry;
  const card=el("article","turn");
  card.append(el("p","overline",(entry.automated?"Automated playtest":"You")+" · "+r.turn),
    entry.automated?fold("Original review task",el("p","prose",question)):el("p","ask-text",question));
  if(entry.brief||entry.observation||entry.pins?.length)card.append(fold("Context sent with this turn",pairs({"Game":entry.brief,"Observation":entry.observation,"Pinned":entry.pins?.join(", ")})));
  const header=el("div","step-head");
  header.append(el("span","badge "+r.status,stages[r.status]),el("span","","FunAtlas · DeepSeek Flash"));
  card.append(header,el("p","prose",r.answer));
  if(r.revision) card.append(panel("revision","What changed",r.revision));
  if(r.source_correction)card.append(panel("revision","Draft corrected during source review",r.source_correction));
  if(r.calculation){
    const c=r.calculation;
    card.append(panel("measure",`${c.payable_hands} of ${c.equally_likely_hands} hands · ${(100*c.playable).toFixed(1)}%`,
      `Uniform draw of ${c.spec.hand} from ${c.spec.deck}. One card of each kind costs ${c.spec.cost_a+c.spec.cost_b} of ${c.spec.energy} starting energy. This check excludes order, earlier spending and valid targets.`));
    if(r.payment){
      const {after_a:a,after_b:b,first_blocking_spend:block}=r.payment;
      const trace=a===null?"The first card already costs too much.":b===null?
        "After the first card, "+a+" energy remains. The second card costs "+c.spec.cost_b+".":
        "Energy after each payment follows "+c.spec.energy+" → "+a+" → "+b+".";
      const risk=block===null?"Both cards are free.":block===0?"The pair already exceeds the budget.":
        "Spending "+block+" energy elsewhere first would block the pair.";
      card.append(panel("measure","If both cards are in hand",trace+" "+risk+" This assumes fixed costs and no refunds."));
    }
    card.append(fold("Calculation inputs",el("pre","",JSON.stringify(c,null,2))));
  }
  const m=r.mechanism;
  if(m)card.append(fold("How the rule might affect play",pairs({"Rule":m.rule,"Observable behavior":m.behavior,"Possible experience":m.experience,"Alternative explanation":m.alternative}),true));
  const ex=r.experiment;
  if(ex)card.append(fold("What would change this advice?",pairs({"Compare":ex.change,"Observe":ex.observe,"Reconsider if":ex.reconsider}),true));
  const refs=el("div");
  for(const [i,cite] of r.references.entries()){
    const row=r.sources[i];
    refs.append(button("source",row.game+" · "+kinds[row.kind]+" ↗",()=>inspect(row)));
    if(r.transfer_questions){
      refs.append(el("span","quote",row.statement),el("p","fine",row.limit),
        panel("transfer","Test the analogy",cite.connection));
    }else{
      refs.append(el("span","quote",cite.excerpt),el("p","",cite.connection),el("p","fine",row.limit));
    }
  }
  if(r.references.length)card.append(fold("Source connections · "+r.sources.length,refs,true));
  else card.append(el("p","fine","No source note was cited for this turn. Treat design advice as a hypothesis."));
  const technical=pairs({"Current understanding":r.memory,"Searches":r.searches.join("  ·  "),"Supplied evidence":r.retrieved.join(", ")||"None","Edition":r.edition});
  technical.append(el("pre","",JSON.stringify(r.receipts,null,2)));
  card.append(fold("Retrieval & model receipts",technical));
  if(r.question)card.append(button("follow",r.question+" ↘",()=>$("question").focus()));
  $("thread").append(card);return card;
}
function threadView(){
  const empty=!state.thread.length;
  $("ideas").hidden=!empty;$("intro").hidden=!empty;
  $("question").placeholder=empty?"What are you building, and where does play break down?":"Challenge the answer or add a new constraint…";
  $("designTitle").textContent=activePair?"Playtest discussion":empty?"What does the player decide?":"Design conversation";
}
function getHistory(){
  return state.thread.map(({question,reply})=>({question,answer:reply.answer,memory:reply.memory}));
}
async function submit(event){
  event.preventDefault();
  if(pending||$("send").disabled)return;
  const entry={question:$("question").value.trim(),brief:$("brief").value.trim(),observation:$("note").value.trim(),pins:state.pins.map(p=>p.key)};
  pending=true;warn();context();$("question").readOnly=true;
  $("waiting").textContent="Retrieving sources and drafting advice…";$("waiting").hidden=false;
  $("waiting").scrollIntoView({block:"nearest"});
  try{
    const reply=await api("consult",{...entry,history:getHistory()});
    const completed={...entry,reply};state.thread.push(completed);
    $("question").value="";if($("note").value.trim()===entry.observation)$("note").value="";
    remember();threadView();
    const result=appendTurn(completed);
    if(!$("engine").hidden)result.scrollIntoView({block:"start"});
    if(state.thread.length>=40)warn("This thread reached its 40-turn limit. Start a new thread to continue.");
  } catch(e){warn(e.message);}
  finally{pending=false;$("waiting").hidden=true;$("question").readOnly=false;context();}
}
function start(){
  if(handoff){
    save("funatlas.activeReport",activePair);
    if(handoff.review&&!state.thread.length){
      state.thread.push(handoff.review);
      state.brief=handoff.review.brief;
    }
    state.note=handoff.note;state.draft=handoff.question;
    try {sessionStorage.removeItem("funatlas.playtestDraft");}catch{}
  }
  if(activePair){
    $("engine").querySelector(".main-column").prepend(button("quiet","← Return to my design thread",()=>{
      if(pending)return;
      save("funatlas.activeReport","");location.reload();
    }));
  }
  $("brief").value=state.brief;$("note").value=state.note;$("question").value=state.draft;
  state.thread.forEach(appendTurn);threadView();remember();context();
  for(const b of document.querySelectorAll("nav button"))b.addEventListener("click",()=>show(b.dataset.tab));
  for(const id of ["brief","note","question"])$(id).addEventListener("input",()=>{remember();context()});
  for(const b of document.querySelectorAll(".starter"))b.addEventListener("click",()=>{
    if(pending)return;$("question").value=b.querySelector("span").textContent;$("question").focus();remember();context();
  });
  $("question").addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)&&!e.isComposing){e.preventDefault();$("ask").requestSubmit();}});
  $("ask").addEventListener("submit",submit);
  $("new").addEventListener("click",()=>{
    if(pending||!confirm("Clear this thread, notes and pins in this tab?"))return;
    state.thread=[];state.pins=[];$("thread").replaceChildren();
    for(const id of ["brief","note","question"])$(id).value="";
    remember();context();threadView();warn();$("question").focus();
  });
  $("attach").addEventListener("click",()=>{show("data");setMode("passages")});
  $("browse").addEventListener("click",()=>show("data"));
  $("toEngine").addEventListener("click",()=>{show("engine");$("question").focus()});
  for(const id of ["titles","passages"])$(id).addEventListener("click",()=>setMode(id));
  $("find").addEventListener("submit",e=>{e.preventDefault();void browse()});
  for(const id of ["depth","topic","kind"])$(id).addEventListener("change",()=>void browse());
  $("prev").addEventListener("click",()=>void browse(Math.max(offset-10,0)));
  $("next").addEventListener("click",()=>{if(nextOffset!==null)void browse(nextOffset)});
  if(handoff)$("question").focus();
}
async function boot(){
  overview=await api("overview");
  const n=overview.coverage;
  for(const [number,title] of [[n.catalog,"Catalog titles"],[n.with_evidence,"Games with evidence"],[n.screened_units,"Store descriptions"],[n.anchors,"Reviewed notes"]]){
    const box=el("div");box.append(el("b","",count(number)),el("span","",title));$("scope").append(box);
  }
  $("coverage").textContent=`${count(n.catalog)} titles · ${n.with_evidence} with source notes · ${n.focus} focus games. ${n.changes} patch changes and ${n.player_notes} player notes reviewed.`;
  $("edition").textContent=`${overview.encoder?"Full text + vectors":"Full text"} · ${overview.edition.slice(0,10)}`;
  $("editionFull").textContent="Edition "+overview.edition;
  for(const [key,name] of Object.entries(overview.topics))$("topic").add(new Option(name,key));
  if(!overview.available)$("terms").textContent="Live consultation is off. You can browse and search the dataset without a model.";
  start();
}
boot().catch(e=>warn("Studio startup failed. "+e.message));
