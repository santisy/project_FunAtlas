"use strict";
const $ = id => document.getElementById(id);
const nf = new Intl.NumberFormat("en-US");
const count = n => nf.format(n);
const quantity = (n,singular,plural=singular+"s")=>count(n)+" "+(n===1?singular:plural);
const kinds = {rule:"Gameplay rule",lead:"Store description",change:"Developer change",report:"Player report",reaction:"Player reaction",attribution:"Player explanation"};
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
const stateKey=activePair?"funatlas.report."+activePair:"funatlas.design."+document.querySelector("#home sup").textContent;
const state=read(stateKey,{thread:[],pins:[],brief:"",note:"",draft:""});
function remember(){
  state.brief=$("brief").value;state.note=$("note").value;state.draft=$("question").value;
  state.genre=$("referenceGenre").value;state.origin=$("origin").value;save(stateKey,state);
}
function context(){
  const list=$("pins");list.replaceChildren();
  $("pinHint").hidden=state.pins.length>0;
  $("pinCount").textContent=state.pins.length+" / 3";
  for(const row of state.pins) {
    const b=button("",row.game+" · "+kinds[row.kind]+"  ×",()=>toggle(row)); b.title=row.statement;list.append(b);
  }
  const tags=$("included");tags.replaceChildren();
  if($("referenceGenre").value)tags.append(el("span","",overview.genres[$("referenceGenre").value]));
  if($("origin").value)tags.append(el("span","",$("origin").selectedOptions[0].textContent));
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
const buildLabel={
  demo_or_prototype:"Demo or prototype",unverified:"Build unverified",early_access:"Early access"
};
function channelText(row){
  if(row.discussion)return row.discussion.site==="itch"?"itch.io":"Lemmy";
  if(row.source==="discussion")return row.platform==="itch"?"itch.io discussion":"Lemmy discussion";
  return ({wiki:"Wikipedia",review:"Steam review",announcement:"Developer update",store:"Store"})[row.source]||row.source;
}
function attribution(row){
  const w=row.wiki,box=el("div","attribution");
  box.append(el("p","fine",w.credit),el("p","fine",w.changes),
    link(w.url,"Article revision"),link(w.history,"Contributors"),
    link(w.license_url,"CC BY-SA 4.0"));
  return box;
}

function challengeForm(row){
  const form=el("form","feedback"),kind=el("select"),build=el("input"),text=el("textarea");
  kind.setAttribute("aria-label","Reason for feedback");
  for(const [k,name] of [["scope","Does not fit this game"],["conflict","Conflicting evidence"],
      ["source","Source problem"],["outdated","Changed in a later version"],["playtest","Our build behaved differently"]]){
    kind.add(new Option(name,k));
  }
  build.placeholder="Build ID, e.g. skyline-04";build.setAttribute("aria-label","Build ID");
  build.pattern="[a-z][a-z0-9\\-]{0,59}";build.hidden=true;
  kind.addEventListener("change",()=>{build.hidden=kind.value!=="playtest";build.required=!build.hidden;});
  text.placeholder="What did you observe? Include the condition or exception.";
  text.setAttribute("aria-label","Observation for local review");text.rows=3;
  text.minLength=8;text.maxLength=500;text.required=true;
  const queue=el("button","outline","Submit for local review"),message=el("p","fine");
  message.setAttribute("role","status");queue.type="submit";
  form.append(el("p","fine","Saves to this private project. The operator must review it before it can affect advice. Omit personal or confidential details."),kind,build,text,queue,message);
  form.addEventListener("submit",async e=>{
    e.preventDefault();
    if(queue.disabled)return;
    queue.disabled=true;message.textContent="Saving…";
    try{
      const receipt=await api("feedback",{category:kind.value,evidence:row.key,observation:text.value.trim(),build:build.hidden?null:build.value});
      message.textContent="Project feedback · "+receipt.status+" · "+receipt.id;
      form.replaceChildren(message);
    }catch(error){message.textContent=error.message;queue.disabled=false;}
  });
  return fold("Challenge this note",form);
}

function showNote(row) {
  const a=el("article","note"),bar=el("div","line-heading");
  a.dataset.source=row.source;
  const pin=button("pin","",()=>toggle(row));pin.dataset.pin=row.key;
  bar.append(el("span","badge "+row.kind,kinds[row.kind]),pin);
  a.append(bar);
  if(overview.coverage.structured_experiences){
    const build=row.version||buildLabel[row.discussion?.build]||(row.early_access?"Early access":"");
    const meta=[channelText(row),build,row.recorded?.slice(0,10),row.experience?.stance].filter(Boolean);
    a.append(el("p","record-source",meta.join(" · ")));
  }
  a.append(el("p","",row.statement),el("p","limit",row.limit));
  if(row.wiki)a.append(attribution(row));
  const info=el("div");
  info.append(pairs({
    "Evidence ID":row.key,"Genre":overview.genres?.[row.genre],"Channel":channelText(row)+" · "+row.language,
    "Build":row.version||buildLabel[row.discussion?.build]||(row.early_access?"Early access":""),
    "Overall Steam review":row.recommended==null?"":row.recommended?"Recommended":"Not recommended",
    "Recorded":row.recorded,"Edited":row.edited,"Captured":row.retrieved,
    "Topics":row.topics.map(t=>overview.topics[t]||t).join(", "),
    "Normalized source":row.normalization,"Source span":JSON.stringify(row.span),"SHA-256":row.digest
  }));
  if(row.experience)info.append(pairs({
    "Mechanic":row.experience.mechanic,"Condition":row.experience.condition,
    "One reported response":row.experience.response,"Reaction to this mechanic":row.experience.stance,
    "Record check":row.experience.review
  }));
  if(row.experience?.condition||row.experience?.response)
    info.append(el("p","fine","Condition and response are search cues. Check the full statement for timing, goals and outcomes."));
  if(row.screening){
    const check=row.screening;
    if(check.appraisal_disputed||check.appraisal_unsupported){
      a.append(el("p","fine",check.appraisal_disputed
        ?"Two readings disagreed about the response to this rule. The reaction is left open."
        :"The passage did not support a specific appraisal. The reaction is left open."));
    }
    info.append(pairs({
      "Collection sample":check.sample,
      "Final review request":check.final_request_sha256,
      "Additional assistant checks":check.assistant_checks.join(", ")||"Model checks only"
    }));
  }
  if(row.relation)info.append(el("pre","",JSON.stringify(row.relation,null,2)));
  if(row.wiki)info.append(pairs({"Section":row.wiki.section,"Revision":row.wiki.revision}),link(row.wiki.identity.url,"Game identity"));
  else info.append(link(row.url,"Open source"));
  a.append(fold("Source & version",info));
  if(overview.feedback)a.append(challengeForm(row));
  return a;
}
let mode="titles",offset=0,nextOffset=null,seq=0,detailSeq=0;
const dataModes=["titles","passages","views","timeline"];
function restrictRoles(){
  const field=$("kind"),channel=$("channel").value;
  const details=$("depth").querySelector('[value="condition_and_response"]');
  if(details){
    details.disabled=Boolean(channel&&!["players","review","discussion"].includes(channel));
    if(details.disabled&&details.selected)$("depth").value="any";
  }
  for(const option of field.options){
    const expected=option.value==="rule"?"wiki":option.value==="lead"?"store":option.value==="change"?"announcement":"players";
    const selected=["review","discussion"].includes(channel)?"players":channel;
    option.disabled=Boolean(channel&&option.value&&expected!==selected);
    option.hidden=option.disabled;
  }
  if(field.selectedOptions[0]?.disabled)field.value="";
}
function setMode(value){
  mode=value;
  const evidence=value==="passages";
  const comparing=value==="views"||value==="timeline";
  for(const id of dataModes)$(id).setAttribute("aria-pressed",String(id===value));
  $("timing").hidden=value!=="timeline";
  $("depth").hidden=value!=="titles";$("kind").hidden=!evidence;
  $("channel").hidden=comparing||!overview.coverage.structured_experiences;restrictRoles();
  $("query").placeholder=comparing?"Game or mechanic keywords…":evidence?"Search a decision or mechanic…":"Search games by title…";
  $("query").setAttribute("aria-label","Search "+$(value).textContent.toLowerCase());
  $("query").maxLength=evidence?600:140;
  $("query").value="";
  if(evidence) $("query").focus();
  void browse();
}
function comparePlayers(item,target){
  const entries=[item.positive,item.negative];
  target.append(el("h3","comparisonTitle",item.mechanic));
  const shell=el("div","comparison");
  for(const entry of entries){
    const article=showNote(entry);
    const positive=entry.experience.stance==="positive";
    article.prepend(el("h3",positive?"up":"down",positive?"One player’s benefit":"Another player’s concern"));
    shell.append(article);
  }
  target.append(shell,el("p","fine","Two selected accounts. Builds and circumstances may differ. This comparison gives no estimate of popularity or causal effect."));
  pinPair(entries,target,"players");
}
function changeContext(item,target){
  const first=item.review_timing==="earlier";
  const entries=first?[item.review,item.change]:[item.change,item.review];
  const relation=item.relation==="same_operation"?"Same action":"Related obstacle";
  target.append(el("h3","comparisonTitle",item.mechanic),el("p","fine",relation+" · Publication order"));
  const shell=el("div","comparison");
  for(const [i,entry] of entries.entries()){
    const article=showNote(entry);
    const caption=el("h3","stamp",(i+1)+" · "+(entry===item.review?"Player review":"Developer announcement"));
    const time=el("time","",entry.recorded.slice(0,16).replace("T"," ")+" UTC");
    time.dateTime=entry.recorded;
    caption.append(time);article.prepend(caption);shell.append(article);
  }
  target.append(shell,el("p","fine","Publication dates cannot establish which build the player tried, what prompted a change or whether it helped."));
  pinPair(entries,target,"");
}
function pinPair(entries,target,origin){
  target.append(button("outline pairPin","Use both in chat →",()=>{
    const fresh=entries.filter(r=>!state.pins.some(pin=>pin.key===r.key));
    if(state.pins.length+fresh.length>3){
      warn("Remove a pinned note before adding this pair. Chat accepts up to three notes.");return;
    }
    for(const entry of fresh)toggle(entry);
    if($("referenceGenre").value!==entries[0].genre)$("referenceGenre").value="";
    $("origin").value=origin;remember();context();show("engine");$("question").focus();
  }));
}
function showGame(target,records,keys){
  if(!records.length){
    target.append(el("p","intro","Catalog entry only. No checked source note is available for this title."));
    return;
  }
  const matching=new Set(keys);
  const matches=records.filter(r=>matching.has(r.key));
  const pack=el("div","records"),bar=el("div","record-filters");
  const select=el("select");
  select.setAttribute("aria-label","Filter this game's evidence");
  const channels=[["","All records"],["review","Steam reviews"],["discussion","Public discussions"],["announcement","Changes"],["wiki","Wikipedia rules"],["store","Store"]];
  for(const [source,label] of channels){
    const n=matches.filter(row=>!source||row.source===source).length;
    if(n)select.add(new Option(label+" ("+n+")",source));
  }
  const stance=el("select");stance.setAttribute("aria-label","Reaction to this mechanic");
  for(const [value,label] of [["","All reactions"],["positive","Positive"],["negative","Negative"],["mixed","Mixed"],["neutral","Neutral"],["unassessed","Unassessed"]])stance.add(new Option(label,value));
  const more=button("outline","Show more",()=>display(false));
  let start=0;
  function display(reset){
    if(reset){start=0;pack.replaceChildren();}
    const filtered=matches.filter(r=>(!select.value||r.source===select.value)&&(!stance.value||r.experience?.stance===stance.value));
    const batch=filtered.slice(start,start+8);
    for(const row of batch)pack.append(showNote(row));
    start+=batch.length;
    if(!filtered.length)pack.append(el("p","intro","No record has this combination of source and reaction. Try clearing one filter."));
    more.hidden=start>=filtered.length;
    more.textContent="Show "+Math.min(8,filtered.length-start)+" more · "+(filtered.length-start)+" remaining";
    context();
  }
  select.addEventListener("change",()=>{
    stance.value="";
    stance.hidden=["store","announcement","wiki"].includes(select.value);
    display(true);
  });
  stance.addEventListener("change",()=>display(true));
  bar.append(select);
  if(matches.some(r=>r.experience))bar.append(stance);
  if(matches.length>1||records.length!==matches.length)target.append(bar);
  target.append(pack,more);display(true);
}
async function choose(row,control,scroll=true) {
  const token=++detailSeq;
  for(const b of $("list").children)b.setAttribute("aria-pressed",String(b===control));
  const target=$("detail");
  target.replaceChildren(el("p","overline",row.key?kinds[row.kind]:"Steam · "+row.app),el("h2","",row.game||row.title));
  if(row.genre)target.append(el("p","fine",overview.genres[row.genre]));
  if(row.tags?.length)target.append(el("p","fine",row.tags.join(" · ")));
  if(row.store)target.append(link(row.store,"Store listing"));
  if(scroll&&matchMedia("(max-width:780px)").matches)target.scrollIntoView({block:"start"});
  try{
    if(row.review&&row.change){changeContext(row,target);context();return;}
    if(row.positive){comparePlayers(row,target);context();return;}
    const records=row.key?[row]:(await api("evidence",{app:row.app})).records;
    if(token!==detailSeq)return;
    if(row.key)target.append(showNote(row));else showGame(target,records,row.matched_keys);
    context();
  }catch(e){if(token===detailSeq)warn(e.message)}
}
function sourceSummary(row) {
  const labels = {review:"review",discussion:"forum post",announcement:"change",wiki:"rule",store:"store lead"};
  const counts = row.matched_sources;
  if (!counts) {
    return [row.anchors ? quantity(row.anchors,"note") : "",row.leads ? quantity(row.leads,"store lead") : ""]
      .filter(Boolean).join(" · ") || "Catalog only";
  }
  return Object.entries(labels).filter(([key]) => counts[key])
    .map(([key, label]) => quantity(counts[key],label)).join(" · ") || "Catalog only";
}
async function browse(start=0) {
  const token=++seq,genre=$("genre").value||null;detailSeq++;offset=start;warn();
  const list=$("list"),q=$("query").value.trim(),topic=$("topic").value||null;
  list.replaceChildren();$("detail").replaceChildren();$("pager").hidden=true;
  const searching=mode==="passages", timeline=mode==="timeline", comparing=mode==="views"||timeline;
  if(searching&&q.length<2) {
    $("matches").textContent="Search the passages";
    for (const phrase of (overview.coverage.genres>1?["Undo and hints","Waiting for offline rewards","Failed customer orders","Timing windows","Opening hand and energy"]:["Opening hand and energy","Undo and card targeting","Risk on the map","Reward choices"])) {
      list.append(button("result",phrase,()=>{$("query").value=phrase;void browse()}));
    }
    $("detail").append(el("h2","","Search by mechanic"),el("p","intro","Use your own words, or choose a suggestion. Results are ranked against the selected edition without calling a chat model."));
    return;
  }
  $("matches").textContent="Searching…";
  try {
    const depth=$("depth").value;
    const coverage=depth==="condition_and_response"?{player_detail:depth}:{depth};
    const result=comparing?await api(timeline?"timeline":"perspectives",{
          genre,query:q||null,topic,limit:6,offset:start,
          ...(timeline?{review_timing:$("timing").value||null}:{})
        }):
        searching?await api("search",{genre,across_genres:!genre&&overview.coverage.genres>1,query:q,kind:$("kind").value||null,channel:$("channel").value||null,topic,limit:12}):
        await api("titles",{genre,title:q||null,channel:$("channel").value||null,...coverage,topic,limit:10,offset:start});
    if(token!==seq)return;
    const rows=timeline?result.links:comparing?result.comparisons:searching?result:result.games;
    $("matches").textContent=searching?quantity(rows.length,"ranked note"):
      quantity(result.total,timeline?"linked change":comparing?"player contrast":"game");
    if(!rows.length){$("detail").append(el("h2","","No matches"),el("p","intro","Try a shorter search or clear a filter."));return;}
    if(!searching){
      nextOffset=result.next_offset;
      $("pager").hidden=false;$("prev").disabled=!start;$("next").disabled=nextOffset===null;
      $("range").textContent=`${start+1}–${start+rows.length} of ${count(result.total)}`;
    }
    for(const row of rows){
      const b=button("result","",()=>void choose(row,b));
      const desc=comparing?row.mechanic:row.key?channelText(row)+" · "+kinds[row.kind]+" · "+row.statement.slice(0,82)+(row.statement.length>82?"…":""):
        sourceSummary(row);
      b.append(el("b","",row.game||row.title),el("span","fine",(row.genre?overview.genres[row.genre]+" · ":"")+desc));list.append(b);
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
  for(const name of dataModes)$(name).setAttribute("aria-pressed",String(name===mode));
  $("timing").hidden=true;$("query").setAttribute("aria-label","Search evidence");
  $("kind").hidden=false;$("depth").hidden=true;$("channel").hidden=!overview.coverage.structured_experiences;$("channel").value="";restrictRoles();$("pager").hidden=true;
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
  if(entry.brief||entry.observation||entry.pins?.length||entry.channel)card.append(fold("Context sent with this turn",pairs({"Game":entry.brief,"Observation":entry.observation,"Pinned":entry.pins?.join(", "),"Source filter":entry.channel})));
  const header=el("div","step-head");
  header.append(el("span","badge "+r.status,stages[r.status]),el("span","","FunAtlas · DeepSeek Flash"));
  card.append(header,el("p","prose",r.answer));
  if(r.revision) card.append(panel("revision","What changed",r.revision));
  const checks=(r.receipts||[]).filter(item=>item.stage==="feasibility");
  const issues=checks.filter(item=>item.discarded).map(item=>item.discarded.problem);
  if(issues.length){
    const label=checks.at(-1).discarded?"A constraint still needs clarification":"Why the draft changed";
    card.append(panel("revision",label,issues.join(" ")));
  }
  if(r.source_correction)card.append(panel("revision","Draft corrected during source review",r.source_correction));
  if(r.source_review){
    const status = {
      new_citation:"A second search found a new source for this answer.",
      partial:"A second search found a related account. The requested fact is still unverified.",
      no_search:"A different search would not settle this question.",
      no_new_records:"A second search returned no new records.",
      still_missing:"A second search could not confirm the missing fact.",
      unavailable:"The additional check did not produce a valid result. This answer uses the first search."
    };
    card.append(panel("revision","Source check",status[r.source_review.outcome]));
  }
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
  const contrast=r.contrast;
  if(contrast)card.append(fold("What would distinguish the explanations?",pairs({
    "Assumption":contrast.assumption,"Hold fixed":contrast.hold_fixed,
    "If the first explanation holds":contrast.prediction,"If the alternative holds":contrast.rival_prediction
  }),true));
  const ex=r.experiment;
  if(ex)card.append(fold("What would change this advice?",pairs({"Compare":ex.change,"Observe":ex.observe,"Reconsider if":ex.reconsider}),true));
  if(r.replay){
    const measured=el("div");
    for(const run of r.replay.paths){
      measured.append(panel("revision","Last choice that could still win · Move "+run.latest_move,run.observation),
        el("p","fine","Project receipt "+run.receipt+" · Linked to "+run.evidence));
    }
    measured.append(el("p","fine","This boundary applies only to the recorded path, build and rules. Other runs may differ."));
    card.append(fold(r.replay.issue?"Advice limited to the replay":"Checked against the replay",measured,true));
  }
  const refs=el("div");
  for(const [i,cite] of r.references.entries()){
    const row=r.sources[i];
    refs.append(button("source",row.game+" · "+kinds[row.kind]+" ↗",()=>inspect(row)));
    const origin=r.grounding?.origins[i];
    if(origin)refs.append(el("p","fine",[overview.genres?.[origin.genre],channelText(origin),row.version||buildLabel[origin.build],origin.recorded?.slice(0,10),
      origin.experience?.stance&&"Reported reaction · "+origin.experience.stance,
      r.grounding.scope.revisited?.includes(cite.key)&&"Reopened from the previous answer"].filter(Boolean).join(" · ")));
    if(origin?.wiki)refs.append(attribution(origin));
    for(const note of r.grounding?.project?.notes?.[cite.key]||[]){
      if(r.replay?.paths.some(p=>p.receipt===note.id))continue;
      refs.append(panel("revision","Reviewed observation from this project",note.text));
    }
    if(r.transfer_questions){
      refs.append(el("span","quote",row.statement),el("p","fine",row.limit),
        panel("transfer","Test the analogy",cite.connection));
    }else{
      refs.append(el("span","quote",cite.excerpt),el("p","",cite.connection),el("p","fine",row.limit));
    }
  }
  const scope=r.grounding?.scope;
  if(scope?.conflict)card.append(panel("revision","Check the requested scope",scope.conflict));
  if(scope?.catalog_only?.length)card.append(panel("revision","Listed without evidence",scope.catalog_only.join(", ")));
  if(scope?.excluded_pins.length)card.append(panel("revision","Pinned notes outside this search",scope.excluded_pins.join(", ")));
  if(scope?.unresolved.length)card.append(panel("revision","Check the game title or specify its Steam AppID",scope.unresolved.join(", ")));
  if(r.references.length)card.append(fold("Source connections · "+r.sources.length,refs,true));
  else if(r.grounding?.status==="rules_only")card.append(el("p","fine","This turn used your stated rules. No reference games were consulted."));
  else card.append(el("p","fine",r.grounding?.status==="no_candidates"
    ?"No evidence was available under this search scope. Broaden the source or game filter to compare alternatives."
    :"No source note was cited for this turn. Treat design advice as a hypothesis."));
  const technical=el("div");
  technical.append(pairs({"Current understanding":r.memory,"Searches":r.searches.join("  ·  "),"Supplied evidence":r.retrieved.join(", ")||"None","Edition":r.edition}));
  if(r.source_review){
    const review=r.source_review;
    technical.append(pairs({
      "First search":review.original_searches.join(" · "),
      "First source filters":review.original_scope.channels.join(", ")||"All",
      "First records":review.original_keys.join(", ")||"None",
      "Second search":review.query,
      "Second source filters":review.next_scope&&(review.next_scope.channels.join(", ")||"All"),
      "Second records":review.query&&(review.next_keys.join(", ")||"None")
    }));
  }
  if(r.grounding){
    const {supplied}=r.grounding;
    technical.append(pairs({
      "Reference genres":scope.genres?.map(k=>overview.genres?.[k]||k).join(", ")||"Any",
      "Compare across genres":scope.balanced?"Yes":"No",
      "Candidates by genre":Object.entries(r.grounding.by_genre||{}).map(([k,n])=>(overview.genres?.[k]||k)+" × "+n).join(", "),
      "Project revision":r.grounding.project?.revision,
      "Excluded in this project":r.grounding.project?.excluded_count,
      "Source channels":scope.channels.join(", ")||"All","Game IDs":scope.apps.join(", ")||(scope.unresolved.length?"Unresolved":"Any"),
      "Unresolved titles":scope.unresolved.join(", "),"Out-of-scope pins":scope.excluded_pins.join(", "),
      "Reopened from the previous answer":scope.revisited?.join(", "),
      "Candidates by source":Object.entries(supplied).map(([k,n])=>k+" × "+n).join(", ")||"None"
    }));
  }
  if(r.context?.length)technical.append(fold("Designer lines retained for follow-up",
    el("p","prose",r.context.map(p=>p.turn+" · "+p.field+" · "+p.text).join("\n"))));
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
  return state.thread.map(({question,reply})=>({
    question,answer:reply.answer,memory:reply.memory,context:reply.context??[],
    genres:reply.grounding?.scope?.genres??[],review_revision:reply.grounding?.project?.revision??null,
    cited:reply.grounding?reply.sources.map(s=>s.key):[]
  }));
}
async function submit(event){
  event.preventDefault();
  if(pending||$("send").disabled)return;
  const entry={question:$("question").value.trim(),brief:$("brief").value.trim(),observation:$("note").value.trim(),pins:state.pins.map(p=>p.key)};
  if($("referenceGenre").value)entry.genre=$("referenceGenre").value;
  if($("origin").value)entry.channel=$("origin").value;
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
  $("referenceGenre").value=state.genre||"";
  $("referenceGenre").addEventListener("change",()=>{remember();context()});
  $("origin").value=state.origin||"";
  $("origin").addEventListener("change",()=>{remember();context()});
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
    for(const id of ["brief","note","question","origin","referenceGenre"])$(id).value="";
    remember();context();threadView();warn();$("question").focus();
  });
  $("attach").addEventListener("click",()=>{show("data");setMode("passages")});
  $("browse").addEventListener("click",()=>show("data"));
  $("toEngine").addEventListener("click",()=>{show("engine");$("question").focus()});
  for(const id of dataModes)$(id).addEventListener("click",()=>setMode(id));
  $("find").addEventListener("submit",e=>{e.preventDefault();void browse()});
  $("channel").addEventListener("change",restrictRoles);
  for(const id of ["depth","topic","kind","channel","genre","timing"])$(id).addEventListener("change",()=>void browse());
  $("prev").addEventListener("click",()=>void browse(Math.max(offset-(mode==="titles"?10:6),0)));
  $("next").addEventListener("click",()=>{if(nextOffset!==null)void browse(nextOffset)});
  if(handoff)$("question").focus();
}
function addCoverage(n){
  if(!Object.keys(overview.genres||{}).length)return;
  $("genre").hidden=false;
  $("breakdown").hidden=false;
  const metric=$("cohortMetric");
  for(const [genre,name] of Object.entries(overview.genres)){
    for(const id of ["genre","referenceGenre"])$(id).add(new Option(name,genre));
    const info=overview.by_genre[genre],tr=el("tr"),title=el("th","",name);
    title.scope="row";tr.append(title);
    for(const option of metric.options)tr.append(el("td","",count(info[option.value])));
    $("cohorts").append(tr);
  }
  function selectColumn(){
    for(const row of $("breakdown").querySelectorAll("thead tr:last-child,tbody tr")){
      row.querySelectorAll("td,th:not([scope])").forEach((cell,index)=>
        cell.classList.toggle("metric-value",index===metric.selectedIndex));
    }
  }
  metric.addEventListener("change",selectColumn);
  selectColumn();
  $("dataTitle").textContent="Game design evidence";
  document.querySelector(".scope h3").textContent=count(n.genres)+" game "+(n.genres===1?"genre":"genres");
  if(n.wiki_rules){
    for(const id of ["origin","channel"])$(id).add(new Option("Wikipedia rules","wiki"));
    $("kind").add(new Option("Gameplay rule","rule"));
    $("methodField").textContent+=" Wikipedia rules are paraphrases at the linked article revision. Each carries its contributor credit and CC BY-SA 4.0 license.";
  }
}

async function boot(){
  overview=await api("overview");
  const n=overview.coverage;
  const expanded=Boolean(n.structured_experiences);
  const measures=expanded?[[n.steam_reviews,"Steam review notes"],[n.discussion_notes,"Forum notes"],[n.changes,"Dated changes"],[n.wiki_rules||0,"Wikipedia rules"]]:
    [[n.catalog,"Catalog titles"],[n.with_evidence,"Games with evidence"],[n.screened_units,"Store descriptions"],[n.anchors,"Reviewed notes"]];
  for(const [number,title] of measures){
    const box=el("div");box.append(el("b","",count(number)),el("span","",title));$("scope").append(box);
  }
  $("coverage").textContent=`${count(n.catalog)} titles · ${n.with_evidence} with source notes · ${n.focus} focus games. ${n.changes} patch changes and ${n.player_notes} player notes reviewed.`;
  if(expanded){
    addCoverage(n);
    $("channel").hidden=false;
    $("channel").add(new Option("All player accounts","players"),1);
    for(const name of ["breadth","methodField","consultScope"])$(name).hidden=false;
    $("views").hidden=!n.paired_views;
    $("timeline").hidden=!n.change_links;
    $("depth").add(new Option("Games with notes","observed"),2);
    const detailed=Object.values(overview.by_genre).reduce((sum,g)=>sum+g.accounts_with_condition_and_response,0);
    if(detailed){
      $("depth").add(new Option("Condition and response","condition_and_response"),3);
      $("methodField").textContent+=" "+count(detailed)+" accounts have both a condition and a reported response. These fields describe the same account and cannot establish cause.";
    }
    $("depth").querySelector('[value="focus"]').textContent="Players + changes";
    $("coverage").textContent=count(n.player_notes)+" player notes, "+count(n.changes)+" developer changes and "+count(n.wiki_rules||0)+" Wikipedia rules. "+count(n.focus)+" games include both player and developer notes.";
    if (n.historical_reviews) {
      $("coverage").textContent+=" This search includes "+count(n.historical_reviews)+" additional Steam reviews. The game comparisons used the original edition.";
    }
    $("breadth").textContent=[quantity(n.catalog,"game"),count(n.titles_with_notes)+" with notes",
      quantity(n.paired_views,"player contrast"),quantity(n.change_links||0,"linked change"),quantity(n.screened_units,"store description")].join(" · ");
    if(n.change_links)$("methodField").textContent+=" Linked changes place an unedited review and an announcement about the same action or obstacle in publication order. The dates cannot prove what prompted the change or whether it helped.";
  }
  $("edition").textContent=`${overview.encoder?"Full text + vectors":"Full text"} · ${overview.edition.slice(0,10)}`;
  $("editionFull").textContent="Edition "+overview.edition;
  if (expanded) $("editionFull").textContent+=" · Dataset "+overview.revision;
  for(const [key,name] of Object.entries(overview.topics))$("topic").add(new Option(name,key));
  if(!overview.available)$("terms").textContent=({
    daily_limit:"The daily Flash limit has been reached. Local search still works. Refresh after 00:00 UTC.",
    meter_error:"The Flash usage meter could not be read. Local search still works."
  })[overview.consultation]||"Live consultation is off. You can browse and search the dataset without a model.";
  start();
}
boot().catch(e=>warn("Studio startup failed. "+e.message));
