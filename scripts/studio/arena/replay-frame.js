/* Runs only in the read-only replay copy, never in a playable build. */
(() => {
  "use strict";
  let cursor = -1;
  window.addEventListener("message", event => {
    if (event.source !== window.parent || event.data?.kind !== "funatlas.seek") return;
    const {actions,seed,request}=event.data;
    if (!Array.isArray(actions)||actions.length>160||!actions.every(v=>typeof v==="string")) return;
    try {
      const api=window.gameQA;
      if (cursor<0 || cursor>actions.length) {api.reset(seed);cursor=0;}
      while (cursor<actions.length) {
        if (!api.act(actions[cursor])) throw Error("Rejected move");
        cursor++;
      }
      window.parent.postMessage({kind:"funatlas.state",request,cursor,state:JSON.stringify(api.state())},"*");
    }catch{
      window.parent.postMessage({kind:"funatlas.state",request,cursor:-1},"*");
    }
  });
})();
