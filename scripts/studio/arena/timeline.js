"use strict";
/* Each build owns its timeline. No event on one side fills or labels the other. */
function renderReview({root,report,vote,labels,side,art,resultData,evidence,saveVote,replay}) {
  const make=(tag,cls,text)=>{
    const node=document.createElement(tag);
    if(cls)node.className=cls;
    if(text!==undefined)node.textContent=text;
    return node;
  };
  const div=cls=>make("div",cls);
  const para=(text,cls="")=>make("p",cls,text);
  const heading=text=>make("h3","",text);
  const code=text=>make("code","sequence",text);
  const raw=data=>make("pre","raw",JSON.stringify(data,null,2));
  function button(text,fn,cls="quiet"){
    const b=make("button",cls,text);b.type="button";b.addEventListener("click",fn);return b;
  }
  function fold(title,...body){
    const x=make("details","fold");x.append(make("summary","",title),...body);return x;
  }
  function line(target,label,text){
    if(!text)return;
    const p=para("");p.append(make("b","",label+" "),document.createTextNode(text));target.append(p);
  }
  function question(entry){
    const a=entry.arguments,d=entry.reply?.structuredContent;
    if(entry.tool==="consult_design")return typeof a.question==="string"?a.question:a.question?.query;
    if(entry.tool==="inspect_evidence")return `Read the original evidence for ${a.keys?.length} source notes`;
    if(entry.tool==="find_examples"){
      const f=a.filters||{};
      return [f.query?"Search for “"+f.query+"”":"Filter game examples",f.phase,f.operator,f.kind].filter(Boolean).join(" · ");
    }
    if(entry.tool==="playtest_report")return "What happened when FunAtlas played the draft?";
    if(entry.tool==="browse_games")return "Browse the game library";
    if(entry.tool==="trace_turn")return "Check a turn"+(a.turn?.observed?.length?" · "+a.turn.observed.join(" → "):"");
    if(entry.tool==="compare_openings")return "Compare opening hands"+(d?.changed_fields?.length?" · "+d.changed_fields.join(", "):"");
    if(entry.tool==="analyze_refresh")return "Check a shop refresh";
    return entry.tool.replaceAll("_"," ");
  }
  function advice(target,d){
    target.append(para(d.answer,"answer"));
    line(target,"Revision.",d.revision);
    line(target,"Draft correction.",d.source_correction);
    if(d.calculation){
      const c=d.calculation;
      line(target,"Uniform draw.",`${c.payable_hands} of ${c.equally_likely_hands} hands can pay immediately. This excludes sequencing and earlier spending.`);
    }
    if(d.mechanism){
      const h=div("hypothesis");
      for(const [key,label] of [["rule","Rule"],["behavior","Behavior"],["experience","Hypothesis"],["alternative","Alternative"]])line(h,label+".",d.mechanism[key]);
      target.append(fold("Mechanism and rival explanation",h));
    }
    if(d.experiment){
      const e=div("experiment");
      line(e,"Change.",d.experiment.change);line(e,"Observe.",d.experiment.observe);line(e,"Reconsider.",d.experiment.reconsider);
      target.append(fold("Proposed test",e));
    }
    if(d.references?.length){
      const list=div("references");
      for(const [i,r] of d.references.entries()){
        const source=d.sources.find(s=>s.key===r.key)??d.sources[i];
        list.append(heading(source.game+" · "+source.kind),para(r.excerpt,"quote"),para(r.connection),para(source.limit,"muted"),code(source.key));
      }
      target.append(fold(`${d.references.length} source connections`,list));
    } else target.append(para("No source note cited for this response.","muted"));
    if(d.question)line(target,"Follow-up.",d.question);
  }
  function exchange(entry,n){
    const wrap=div("exchange");
    const d=entry.reply?.structuredContent||{};
    const bar=div("exchange-head");
    bar.append(make("span","tag",`Call ${n} · ${entry.tool}`),
      make("span",entry.success?"ok":"failed",entry.success?"Completed":entry.retry?"Failed · recovered on call "+entry.retry:"Failed"));
    wrap.append(bar,heading(question(entry)),para("FunAtlas · "+entry.duration_ms+" ms","kicker"));
    if(!entry.success){
      const reason=entry.reply?.content?.[0]?.text||"Request failed.";
      const missing=entry.tool==="find_examples"&&entry.arguments.filters?.query===""&&reason.includes("filters.query");
      if(entry.recovery)wrap.append(para(entry.recovery,"warning"));
      else wrap.append(para(missing?"The search submitted an empty query. This tool required two or more characters. No search ran.":reason.split("\n")[0],"warning"));
    }else if(d.answer){
      advice(wrap,d);
    }else if(entry.tool==="playtest_report"){
      wrap.append(para(`The maker received ${d.clicks} verified clicks, the alternative action and feedback. The Runs tab contains the replay.`));
      if(d.feedback?.answer)wrap.append(para(d.feedback.answer,"quote"));
    }else if(d.plan){
      if(entry.samePlanAs)wrap.append(para("This pilot reused the plan from call "+entry.samePlanAs+". The follow-up did not change the proposed test.","warning"));
      line(wrap,"Hypothesis.",d.plan.hypothesis);line(wrap,"Alternative.",d.plan.rival);line(wrap,"Suggested check.",d.plan.next_check);
    }else if(d.records){
      wrap.append(para(d.records.map(r=>r.game).join(" · ")));
      const box=div("references");
      for(const row of d.records){
        box.append(heading(row.game),para(row.statement),para(row.limit,"muted"),code(row.key));
        if(row.url && /^https:\/\/(?:store\.steampowered\.com|steamcommunity\.com)\//.test(row.url)){
          const link=make("a","source-link","Source on Steam ↗");
          link.href=row.url;link.target="_blank";link.rel="noreferrer noopener";box.append(link);
        }
      }
      wrap.append(fold("Read the source notes",box));
    }else if(Array.isArray(d.results)){
      const hits=d.results.length, similar=d.status==="neighbors";
      wrap.append(para(hits?hits+(similar?" ranked analogies":" matching source notes"):"No direct evidence under these filters."));
      if(d.guidance&&(!hits||similar))wrap.append(para(d.guidance,"muted"));
      for(const item of d.related||[]){
        const c=item.citation;
        wrap.append(fold("Related · "+c.game,para(item.differs.join(" · "),"warning"),para(c.statement),code(c.key)));
      }
      for(const row of d.results){
        const title=row.game+" · "+row.kind+(row.version?" · "+row.version:"");
        wrap.append(fold(title,para(row.statement),para(row.limit,"muted"),code(row.key)));
      }
    }else if(d.before?.payable_hands&&d.after?.payable_hands){
      const chance=r=>`${r.payable_hands} / ${r.equally_likely_hands} (${(100*r.playable).toFixed(1)}%)`;
      const pairs=d.changed_fields.map(name=>name+" · "+JSON.stringify(d.before.spec[name])+" → "+JSON.stringify(d.after.spec[name]));
      if(pairs.length)wrap.append(para(pairs.join(", "),"muted"));
      wrap.append(para("Immediately payable hands"),code(chance(d.before)+" → "+chance(d.after)));
    }else if(d.first_invalid){
      const bad=d.first_invalid;
      wrap.append(para(`At step ${bad.step}, ${bad.card} is short ${bad.shortfall} energy.`));
      if(d.first_lost_opportunity)line(wrap,"First lost opportunity.","Step "+d.first_lost_opportunity);
    }else if(entry.tool==="trace_turn"){
      line(wrap,"Observed sequence.",d.observation);
      if(d.shortest_example?.length){
        line(wrap,"Shortest legal route.",d.shortest_example.map(row=>row.card).join(" → "));
        wrap.append(fold("Energy after each action",...d.shortest_example.map(s=>para(s.card+" · "+s.before+" → "+s.after))));
      }else if(!d.possible)wrap.append(para("No legal route reached that goal."));
    }else if(d.games){
      wrap.append(para(d.games.map(row=>row.title).join(" · ")));
    }else if(d.examples||d.hits){
      wrap.append(para("Search results returned. Open the response for matching notes."));
    }else{
      const preview=JSON.stringify(d,null,2);
      wrap.append(make("pre","raw",preview.slice(0,550)+(preview.length>550?"…":"")));
    }
    wrap.append(fold("Original request & verified response",
      make("h4","","Request"),code("SHA-256 "+entry.args_sha256),raw(entry.arguments),
      make("h4","","Response"),code("SHA-256 "+entry.reply_sha256),raw(entry.reply)));
    return wrap;
  }
  function brief(data){
    const content=div("materials");
    content.append(heading("Original assignment"),para(report.prompt.split("\n")[0]),
      fold("Read full prompt",make("pre","raw prompt",report.prompt),code("Prompt SHA-256 "+report.promptHash),code("Task message SHA-256 "+data.messageHash)));
    const row=div("images");
    for(const [path,hash] of Object.entries(report.assets)){
      const img=make("img");img.src=art[path];img.alt=path.split("/").pop();img.loading="lazy";
      const figure=make("figure");figure.append(img,make("figcaption","",img.alt));row.append(figure);
      figure.title=hash;
    }
    content.append(row,fold("Input files & hashes",para(report.model),para("The builder chose how to frame and animate the three shared images."),raw(report.assets),code("Combined SHA-256 "+report.inputHash)));
    return content;
  }
  function previews(entry,data,n){
    const view=div("preview"),a=entry.arguments;
    view.append(heading(`Preview ${n} · ${a.width} × ${a.height}`),
      para(`${entry.status==="completed"?"Rendered":"Failed"} · Seed ${a.seed??733}`,"muted"));
    if(a.actions?.length)view.append(code(a.actions.join(" → ")));
    else view.append(para("Opening screen"));
    if(data.checkpoint?.preview?.time===entry.time)view.append(para(data.checkpoint.outcome,"highlight"));
    view.append(fold("Preview request",raw(a)));
    return view;
  }
  function checks(data,id){
    const container=div("checks"),s=data.walks;
    container.append(heading("Independent browser checks"),
      para(`${data.routes.length} end-to-end routes · ${s.seeds} seeds · ${s.transitions.toLocaleString("en-US")} transitions`),
      para("These checks test inputs and rule execution. They give no enjoyment score.","muted"));
    if(data.nonzeroCommands)container.append(para(data.nonzeroCommands+" development commands returned a nonzero status before delivery. Command bodies are private. These events are separate from the recorded service calls and final tests.","muted"));
    const op=data.opening;
    if(data.witnesses){
      const w=data.witnesses;
      container.append(para(`An independent search found a winning route on ${w.seeds.wins} seeds. In the shared opening, all ${w.openings.wins} first actions have a path to a win. Each route was replayed in Chromium.`),
        para("Both games use the same display fixes for narrow screens. The game scripts are unchanged.","muted"),
        fold("See opening choices and winning routes",raw(data.options)),
        fold("Counter and control checks",raw(data.controls),code(report.displayCSS)));
    }
    if(op&&op.frontier){
      const table=div("outcomes");
      table.append(para(`${op.sequences} legal sequences · ${op.outcomePairs} outcomes`));
      for(const r of op.frontier){
        table.append(para(`${r.steps} steps · ${r.light} Light`),code(r.example.join(" → ")));
      }
      container.append(fold("Opening routes · Seed "+op.seed,table));
    }
    container.append(fold("Check records & game hash",raw(data.routes),raw(s),code(resultData.builds[id].sha256)));
    return container;
  }
  function reportCard(run,id,draft=false){
    const stage=report.diner?"Shift":"Gate";
    const card=div("play-report");
    card.append(heading(draft?"Draft · sent to the maker":report.diner?"Final · independent check":"FunAtlas played this build"),para(`${run.model} · seed ${run.seed} · ${run.input}`,"muted"),
      para(`${({won:"Won",lost:"Lost",action_limit:"Stopped at the action limit"})[run.outcome]} · ${stage} ${run.stage} · ${run.clicks} clicks`,"highlight"),
      para(`${run.replayed} of ${run.clicks} state transitions matched in a fresh browser. One automated run cannot establish what players enjoy.`));
    card.append(button(report.diner?(draft?"▶ Replay the draft":"▶ Replay the final game"):"▶ Watch the recorded run",()=>replay(id,draft),"quiet watch"));
    if(run.branch){
      const b=run.branch;
      card.append(heading(`One different click · Step ${b.step}`),para("Both clicks began at the same verified state. Only the original route continued to the end."));
      const table=div("branches");
      table.append(para(b.screen,"muted"));
      for(const [key,label] of [["observed","Played"],["alternative","Tried in replay"]]){
        const v=b[key];line(table,label+".",v.label);table.append(para(v.screen,"screen"));
      }
      card.append(fold("Compare before and after",table));
    }
    const alt=!draft&&side(id).alternative;
    if(alt){
      card.append(heading("Last chance to recover · Step "+alt.step),
        para("A separate search after the trial tested "+alt.checked.toLocaleString("en-US")+" moves. Every continuation after the recorded choice lost. This winning route changes one earlier decision and then plays on."),
        para("The maker and the original reviewer did not see this analysis.","muted"));
      line(card,"Played",run.moves[alt.step-1].label);
      line(card,"Instead",alt.moves[alt.step-1].label);
      card.append(button("▶ Replay the winning alternative",()=>replay(id,false,true),"quiet alternative"),
        fold("Inspect the search and replay",raw(alt.rows),raw(alt.moves)));
    }
    card.append(heading("Feedback for the maker"));
    if(run.reviewQuestion)card.append(fold("What the reviewer was given",para(run.reviewQuestion),para(run.reviewInput,"screen")));
    advice(card,run.critique);
    const trace=div("trace");
    for(const s of run.moves){
      const move=div("trace-move");
      move.append(para(`${s.step} · ${stage} ${s.stage} · Turn ${s.turn} · ${s.legal} legal`,"kicker"),
        para(s.label),para("Intent · "+s.goal,"muted"),code(`${s.before.slice(0,10)} → ${s.after.slice(0,10)} · ${s.result.phase}`));
      trace.append(move);
    }
    card.append(fold(`Follow all ${run.clicks} clicks`,trace),fold("Verified run data",raw(run)));
    return card;
  }
  const chosen=div("chosen"),status=make("span","delivery");
  status.id="delivery";status.setAttribute("role","status");
  chosen.append(make("b","","Your choice · "+labels[vote.choice]),status);
  if(vote.notes)chosen.append(fold("My note",para(vote.notes)));
  const panels=div("panels"),toolbar=div("review-tools");
  panels.id="mapping";
  const mobile=div("mobile-chooser");
  const mobileButtons=[];
  const jump=(list,item)=>{
    list.scrollTop=item.offsetTop-6;
    item.focus({preventScroll:true});
  };
  for(const id of ["A","B"]){
    const data=side(id),calls=data.calls,connected=resultData.builds[id].funatlas;
    const pane=make("section","pane pane-"+id);pane.dataset.side=id;pane.setAttribute("aria-label","Test "+id+" build timeline");
    const header=div("pane-title"),top=div("identity");
    top.append(make("b","letter",id),make("h2","",data.name),
      make("span","access",connected?"With FunAtlas":"Without FunAtlas"));
    const ok=calls.filter(c=>c.success).length;
    const answered=calls.filter(c=>c.success&&c.tool==="consult_design").length;
    const tally=calls.length?ok+" of "+calls.length+" calls succeeded":"No FunAtlas calls";
    const used=report.diner&&connected?answered+" DeepSeek answers · "+tally:tally;
    header.append(top,para(`${used} · ${data.previews.length} previews · ${data.commandCount??0} commands`,"facts"));
    const nav=div("quick"),list=div("stream");
    list.tabIndex=0;list.setAttribute("aria-label","Test "+id+" steps");list.id="stream-"+id;
    const intro=div("design");
    intro.append(heading(report.diner?"The choice you played":"What the builder made"),para(data.mechanic),para(data.deck));
    if(data.decision){
      const change=data.decision;
      intro.append(heading("What moved the decision"),para(change.basis,"highlight"),
        heading("What changed in the second pass"));
      line(intro,"Before",change.before);
      line(intro,"After",change.after);
      intro.append(para(change.limit,"muted"));
      if(data.probe)intro.append(fold("Reproduce the change · seed 733",para(data.probe.description),raw(data.probe)));
      if(data.correction)intro.append(para(data.correction,"warning"));
      intro.append(fold("Maker’s first report",para(data.draftSummary,"authored")));
    }
    if(data.authorSummary)intro.append(fold("Builder’s final summary",para(data.authorSummary,"authored")));
    if(connected){
      const discussions=calls.filter(c=>c.tool==="consult_design"&&c.success).length;
      intro.append(para(discussions?discussions+" answered design questions. Other calls below are lookups or rule checks.":"The builder used local FunAtlas tools. It received no design answer from the chat model during authoring.","muted"));
    }
    if(data.completion==="interrupted")intro.append(para("The original authoring session ended before its final message. This description comes from the saved build.","muted"));
    list.append(intro);
    const starts=new Map();
    let order=0;
    function event(type,time,node,extra=""){
      const article=make("article","event "+type);
      article.tabIndex=-1;article.dataset.step=String(++order);
      const line=div("event-top");
      line.append(make("span","counter",id+" · "+String(order).padStart(2,"0")),make("span","when",time?time.slice(11,19)+" UTC":extra));
      article.append(line,node);list.append(article);
      if(!starts.has(type))starts.set(type,article);
    }
    event("brief",data.started,brief(data));
    const addRevision=()=>{
      if(data.draftRun)event("run",null,reportCard(data.draftRun,id,true),"Before revision");
      const second=div("review-input");
      second.append(heading("The second assignment"),para(report.reviewPrompt.split("\n")[0]),
        fold("Read revision prompt",make("pre","raw prompt",report.reviewPrompt),code("Prompt SHA-256 "+report.reviewHash),
          code("Task message SHA-256 "+data.reviewMessageHash)));
      event("brief",data.revisionAt,second);
    };
    const stages=[
      ...calls.map((entry,i)=>({type:"call",entry,index:i+1})),
      ...(data.discovery||[]).map(entry=>({type:"discovery",entry})),
      ...data.previews.map((entry,i)=>({type:"preview",entry,index:i+1}))
    ].sort((a,b)=>a.entry.time.localeCompare(b.entry.time));
    let revisionAdded=false;
    for(const {entry,type,index} of stages){
      if(data.revisionAt&&!revisionAdded&&entry.time>=data.revisionAt){addRevision();revisionAdded=true;}
      if(type==="call")event(report.diner&&entry.tool==="consult_design"?"advice":type,entry.time,exchange(entry,index));
      if(type==="preview")event(type,entry.time,previews(entry,data,index));
      if(type==="discovery"){
        const x=div("discovery");
        x.append(heading(entry.tool==="list_mcp_resources"?"Check available resources":"Check resource templates"),
          para("Tool discovery · "+entry.status,"muted"),code(entry.tool));
        event(type,entry.time,x);
      }
    }
    if(data.revisionAt&&!revisionAdded)addRevision();
    if(data.checkpoint&&!data.checkpoint.preview){
      const x=div("observations");x.append(heading("Observed sequence"),para(data.checkpoint.outcome));event("inspection",null,x,"Build review");
    }
    event("checks",null,checks(data,id),"After the build");
    if(data.playthrough)event("run",null,reportCard(data.playthrough,id),"After the build");
    if(report.diner){
      const groups=[["design","Decision"],["advice","Advice"],["run","Runs"],["brief","Prompts"],["all","Full log"],["checks","QA"]];
      const choose=(type)=>{
        for(const item of list.children)item.hidden=type!=="all"&&!item.classList.contains(type);
        for(const b of nav.children)b.setAttribute("aria-pressed",String(b.dataset.tab===type));
        list.scrollTop=0;
      };
      for(const [type,label] of groups){
        if(!["design","all"].includes(type)&&!starts.has(type))continue;
        const b=button(label,()=>choose(type),"jump");b.dataset.tab=type;nav.append(b);
      }
      choose("design");
    }else for(const [type,label] of [["brief","Prompt"],["call","Calls"],["discovery","Discovery"],["preview","Previews"],["checks","QA"],["run","Run report"]]){
      if(starts.has(type))nav.append(button(label,()=>jump(list,starts.get(type)),type==="run"?"jump run-link":"jump"));
    }
    header.append(nav);pane.append(header,list);panels.append(pane);
    const mb=button("Test "+id,()=>{panels.scrollLeft=pane.offsetLeft-panels.offsetLeft;});
    mb.setAttribute("aria-pressed",String(id==="A"));
    mobileButtons.push(mb);mobile.append(mb);
  }
  panels.addEventListener("scroll",()=>{
    mobileButtons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===(panels.scrollLeft>panels.clientWidth/2?1:0))));
  });
  const files=button("Download log",evidence);files.id="evidence-download";saveVote.textContent="Download vote";saveVote.className="quiet";
  if(report.studio){
    const discuss=button("Discuss in studio ↗",()=>{
      const run=report.sides.find(s=>s.playthrough)?.playthrough;
      const observation=`One personal preference for ${labels[vote.choice]}. ${vote.notes}`;
      const letters=["A","B"];
      const linked=letters.find(letter=>side(letter).playthrough);
      const recovery=linked&&side(linked).alternative;
      const comparison=report.diner?letters.map(letter=>"Test "+letter+" · "+side(letter).mechanic).join("\n"):"";
      const scope=report.diner?"The automated run only played Test "+linked+". "+
        (recovery?"A later search found a winning route that diverges at move "+recovery.step+". It was separate from the original trial.":""):"";
      const question=report.diner?[comparison,scope,
        "What might explain my preference or lack of preference? Separate what I reported from what the automated run established. Suggest one change and a test that could disprove your explanation."].join("\n"):
        run?"Does this player's observation support the interpretation of the automated run? What should we test next?":
        "Which explanations could account for this preference? What should we change in the next playtest?";
      try {
        const review=run?.reviewQuestion?{question:run.reviewQuestion,brief:run.reviewInput,reply:run.critique,automated:true}:null;
        sessionStorage.setItem("funatlas.playtestDraft",JSON.stringify({note:observation,question,review,pair:resultData.pair}));
        location.href="/studio";
      } catch{discuss.textContent="Tab storage unavailable";}
    },"quiet discuss");
    discuss.title="Prepare a private draft. Review it before sending to DeepSeek.";
    toolbar.append(discuss);
  }
  toolbar.append(files,saveVote);
  const meta=div("review-meta");meta.append(chosen,toolbar);
  const caveat=para(report.diner?
    "Both makers received the same two prompts and three images. One had to use FunAtlas. Compare decisions here or open each maker’s full log. A single pair cannot establish an advantage.":
    report.revision?
    "Same brief and three images. A was remade later, B is the original build. Each column scrolls independently. These are recorded actions, not synchronized steps.":
    "Same brief and three images. Each column scrolls independently. Steps reflect recorded actions and may differ in number or timing.","boundary");
  root.replaceChildren(meta,caveat,mobile,panels);
}
