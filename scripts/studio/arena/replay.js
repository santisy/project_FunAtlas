"use strict";
/* View a verified click trace in a third, non-interactive sandbox. */
function watchRun(build,art,driver,report,draft=false,other=false) {
  const modal=document.createElement("dialog");
  modal.className="movie";
  modal.setAttribute("aria-label","Replay the FunAtlas run");
  const title=document.createElement("div"),actions=document.createElement("div");
  title.className="movie-title";actions.className="movie-controls";
  const make=(tag,text,cls="")=>{
    const el=document.createElement(tag);el.textContent=text;el.className=cls;return el;
  };
  const close=make("button","Close ×");
  title.append(make("strong",other?"Winning alternative":draft?"Draft replay":"Final replay"),make("span","Seed "+report.seed),close);
  const frame=make("iframe","");
  frame.title=other?"Replay of the winning alternative":draft?"Replay of the draft":"Replay of the final build";
  frame.sandbox="allow-scripts";frame.inert=true;
  frame.setAttribute("referrerpolicy","no-referrer");
  const status=make("div","","movie-line");
  const label=make("span","Loading the recorded game…"),verified=make("span","","verified");
  status.append(label,verified);
  const prev=make("button","←"),play=make("button","Play","advance"),next=make("button","→");
  prev.setAttribute("aria-label","Previous move");next.setAttribute("aria-label","Next move");
  const range=make("input","");
  range.type="range";range.min="0";range.step="1";range.max=String(report.moves.length);
  range.value="0";range.setAttribute("aria-label","Seek to a move");
  const counter=make("span","0 / "+report.moves.length);
  actions.append(prev,play,next,range,counter);modal.append(title,frame,status,actions);
  document.body.append(modal);modal.showModal();
  let index=0,playing=false,serial=0,timer=0,waiting=false;
  function pause(){clearTimeout(timer);play.textContent="Play";playing=false;}
  function fail(){
    pause();waiting=false;verified.textContent="Replay stopped";
    label.textContent="This state could not be verified. See the recorded click log.";
    for(const b of [prev,play,next,range])b.disabled=true;
  }
  function seek(position) {
    if(!modal.open)return;
    clearTimeout(timer);
    index=Math.min(report.moves.length,Math.max(position,0));
    const selected=report.moves.slice(0,index);
    const msg={kind:"funatlas.seek",actions:selected.map(s=>s.action),seed:report.seed,request:++serial};
    prev.disabled=index===0;next.disabled=index===report.moves.length;
    counter.textContent=index+" / "+report.moves.length;range.value=String(index);
    label.textContent=index?`${index} · ${selected.at(-1).label}`:"Starting hand";
    verified.textContent="Checking…";waiting=true;
    frame.contentWindow.postMessage(msg,"*");
    timer=setTimeout(fail,6000);
  }
  async function read(event){
    if(event.source!==frame.contentWindow||event.data?.kind!=="funatlas.state"||event.data.request!==serial||!waiting)return;
    const {cursor,state,request}=event.data;
    if(cursor!==index||typeof state!=="string"||state.length>262144)return fail();
    const target=index?report.moves[index-1].after:report.moves[0].before;
    try {
      const result=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(state));
      const hash=Array.from(new Uint8Array(result),b=>b.toString(16).padStart(2,"0")).join("");
      if(request!==serial||!modal.open)return;
      if(hash!==target)return fail();
    }catch{return fail();}
    clearTimeout(timer);waiting=false;verified.textContent="✓ State matched";
    if(index===report.moves.length)pause();
    if(playing)timer=setTimeout(()=>seek(index+1),1600);
  }
  window.addEventListener("message",read);
  modal.addEventListener("close",()=>{
    pause();window.removeEventListener("message",read);frame.remove();modal.remove();
  },{once:true});
  close.addEventListener("click",()=>modal.close());
  range.addEventListener("input",()=>{pause();seek(Number(range.value));});
  prev.addEventListener("click",()=>{pause();seek(index-1);});
  next.addEventListener("click",()=>{pause();seek(index+1);});
  play.addEventListener("click",()=>{
    if(playing){pause();return;}
    playing=true;play.textContent="Pause";
    if(!waiting)seek(index===report.moves.length?0:index+1);
  });
  for(const b of [prev,play,next,range])b.disabled=true;
  frame.addEventListener("load",()=>{play.disabled=false;range.disabled=false;seek(0);},{once:true});
  const html=build.html.replace(/assets\/(?:cards|scene|hero)\.png/g,name=>art[name]);
  frame.srcdoc=html+"\n<script>"+driver+"<\/script>";
}
