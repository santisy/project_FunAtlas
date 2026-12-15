/* A preview reads the actual hand. Only an explicit Restart can change the live game. */
(() => {
  "use strict";
  const automatic = document.currentScript.dataset.intro === "on";
  const board = document.querySelector("main");
  const opening = board.cloneNode(true);
  const first = window.gameQA.state();
  const spoon = Boolean(first.spoon);
  let tour, state, sample, step, chosen;
  const find = selector => tour.querySelector(selector);
  const cards = () => [...document.querySelectorAll("main button[data-action]")];
  const margin = 9;

  function lesson() {
    if (step === 1) return ["Two orders, five plays",
      spoon ? "Serve every item on both tickets to win. A green ✓ on a card shows which items it will check off."
        : "Fill every slot under both cats to win. Two eggs mean two servings. Each cat has room for one extra."];
    if (step === 2) return ["Pick one card",
      "Read both lines on the same card. They tell you what each cat will eat. Tap that card once to try it for free."];
    const card = state.cards[chosen];
    const pair = spoon ? card.serves : [state.names[card.miso],state.names[card.nori]];
    return ["If you tap card " + (chosen+1),
      "Miso gets " + pair[0].toLowerCase() + ". Nori gets " + pair[1].toLowerCase() + "."];
  }

  // Numbers stay in place. Only the food changes, just as it does on the board.
  function preview() {
    const table = find(".lesson-preview");
    table.replaceChildren();
    table.hidden = step !== 3 || state.plays === 1;
    const note = find(".lesson-note");
    note.hidden = step !== 3;
    note.textContent = "This is your last play.";
    if (table.hidden) return;
    const hand = cards(), next = (chosen+1) % hand.length;
    const positions = [String(chosen+1), spoon ? "Spoon" : String(next+1)];
    const foods = spoon ? [state.cards[chosen].food, state.spoon]
      : [state.names[state.row[chosen]], state.names[state.row[next]]];
    note.textContent = "Next turn, card " + positions[0] + " will show " + foods[1].toLowerCase() + ".";
    const images = [hand[chosen].querySelector(".art .food"),
      spoon ? document.querySelector("main .scoop .food") : hand[next].querySelector(".art .food")];
    for (const [turn,label] of ["Before","After"].entries()) {
      const row = table.insertRow();
      const heading = document.createElement("th");
      heading.scope = "row";
      heading.textContent = label;
      row.append(heading);
      positions.forEach((position,i) => {
        const item = turn === 0 ? i : 1-i;
        const cell = row.insertCell();
        const slot = document.createElement("b");
        slot.textContent = position;
        const name = document.createElement("span");
        name.textContent = foods[item];
        const icon = images[item].cloneNode(false);
        icon.setAttribute("aria-hidden","true");
        cell.append(slot,icon,name);
      });
    }
  }

  function bounds(...elements) {
    const boxes = elements.map(el => el.getBoundingClientRect());
    const x = Math.max(2, Math.min(...boxes.map(r=>r.left)) - 5);
    const y = Math.max(2, Math.min(...boxes.map(r=>r.top)) - 5);
    const right = Math.min(innerWidth-2, Math.max(...boxes.map(r=>r.right)) + 5);
    const bottom = Math.min(innerHeight-2, Math.max(...boxes.map(r=>r.bottom)) + 5);
    return {x,y,right,bottom,width:right-x,height:bottom-y};
  }

  function highlights() {
    if (step === 1) {
      if (spoon) return [...document.querySelectorAll("main .ticket")].map(el=>bounds(el));
      return [...document.querySelectorAll("main .order")].map(el=>bounds(el,el.querySelector(".tag")));
    }
    const hand = cards();
    if (step === 2) return hand.map(card => bounds(...card.querySelectorAll(".effects, .effect")));
    // Another lit card can look like a request for a second tap.
    return [bounds(hand[chosen])];
  }

  // Fit the note into free space on the real board, including small landscape screens.
  function place(panel, boxes) {
    const w = innerWidth, h = innerHeight;
    panel.style.maxHeight = "";
    panel.style.width = "";
    const preferred = panel.offsetWidth;
    const xs = [margin, ...boxes.map(b=>b.right+margin)];
    const ys = [margin, ...boxes.map(b=>b.bottom+margin)];
    const ends = [w-margin, ...boxes.map(b=>b.x-margin)];
    const bottoms = [h-margin, ...boxes.map(b=>b.y-margin)];
    let best;
    for (const x of xs) for (const y of ys) for (const end of ends) for (const bottom of bottoms) {
      const width = Math.min(preferred,end-x);
      if (width < Math.min(245,w-2*margin) || bottom-y < 80) continue;
      if (boxes.some(b=>b.right>x && b.x<end && b.bottom>y && b.y<bottom)) continue;
      panel.style.width = width + "px";
      const need = panel.offsetHeight;
      const height = Math.min(need,bottom-y);
      const left = x+(end-x-width)/2, top = y+(bottom-y-height)/2;
      const score = Math.min(1,height/need)*10000 + width - Math.abs(left+width/2-w/2)*.12;
      if (!best || score > best.score) best={width,height,left,top,score};
    }
    if (!best) best = {width:preferred,height:h-2*margin,left:(w-preferred)/2,top:margin};
    Object.assign(panel.style,{width:best.width+"px",left:best.left+"px",top:best.top+"px",
      maxHeight:best.height+"px"});
  }

  function layout() {
    if (!tour) return;
    const boxes = highlights(), layer = find(".lesson-spots");
    const holes = boxes.map(b=>`<rect x="${b.x}" y="${b.y}" width="${b.width}" height="${b.height}" rx="12"/>`).join("");
    layer.innerHTML = `<svg aria-hidden="true" class="lesson-mask">
      <defs><mask id="lesson-cutout"><rect width="100%" height="100%" fill="white"/><g fill="black">${holes}</g></mask></defs>
      <rect width="100%" height="100%" fill="#070e15" opacity=".64" mask="url(#lesson-cutout)"/></svg>`;
    const position = (el,b) => Object.assign(el.style,{left:b.x+"px",top:b.y+"px",width:b.width+"px",height:b.height+"px"});
    for (const box of boxes) {
      const ring = document.createElement("div");
      ring.className = "lesson-ring";
      position(ring,box);
      layer.append(ring);
    }
    if (step === 2) cards().forEach((card,i) => {
      const btn = document.createElement("button");
      btn.type="button";btn.className="lesson-target";
      btn.setAttribute("aria-label","Preview card "+(i+1)+". "+card.getAttribute("aria-label"));
      const r = card.getBoundingClientRect();
      position(btn,r);
      btn.addEventListener("click",()=>show(3,i));
      layer.append(btn);
    });
    place(find(".lesson-panel"),step===2 ? [bounds(...cards())] : boxes);
  }

  function show(n, choice=0) {
    step=n;chosen=choice;
    tour.dataset.step=String(step);
    const [title,copy]=lesson();
    find(".lesson-head strong").textContent=step===1 ? "How to play" : "Free preview";
    find(".lesson-heading").textContent=title;
    find(".lesson-text").textContent=copy;
    preview();
    find(".lesson-pill").hidden=step!==1;
    find(".lesson-back").hidden=step===1;
    find(".lesson-next").textContent=step===3 ? sample ? "Back to result" : state.turn===1 ? "Start playing" : "Resume" : step===2 ? "Preview card 1 →" : "Next →";
    find(".lesson-skip").textContent=step===3?"Close":"Skip";
    tour.querySelectorAll(".lesson-steps span").forEach((el,i)=>{
      if (i+1===step) el.setAttribute("aria-current","step"); else el.removeAttribute("aria-current");
    });
    layout();
    find(".lesson-panel").scrollTop=0;
  }

  function start() {
    if (tour) {show(1);return;}
    state=window.gameQA.state();
    if (state.phase!=="play") {
      sample=opening.cloneNode(true);
      board.replaceWith(sample);
      state=first;
    }
    (sample || board).inert=true;
    tour=document.createElement("div");
    tour.id="lesson";
    tour.setAttribute("role","region");
    tour.setAttribute("aria-label","How to play");
    tour.innerHTML=`<div class="lesson-spots"></div>
      <section class="lesson-panel">
        <div class="lesson-head"><div class="lesson-steps"><span>1</span><b></b><span>2</span><b></b><span>3</span></div>
          <strong>How to play</strong><button class="lesson-skip">Skip</button></div>
        <div aria-live="polite"><h2 class="lesson-heading"></h2><p class="lesson-text"></p>
          <p class="lesson-note" hidden></p>
          <table class="lesson-preview" aria-label="Menu before and after one tap" hidden></table></div>
        <div class="lesson-actions"><span class="lesson-pill"></span><button class="lesson-back">← Back</button><button class="lesson-next"></button></div>
      </section>`;
    document.body.append(tour);
    find(".lesson-pill").textContent=sample?"Opening example":"Free preview";
    find(".lesson-skip").addEventListener("click",close);
    find(".lesson-back").addEventListener("click",()=>show(step-1));
    find(".lesson-next").addEventListener("click",()=>step===3?close():show(step+1));
    show(1);
  }

  function close() {
    if(!tour)return;
    tour.remove();tour=null;
    if(sample){sample.replaceWith(board);sample=null;}
    board.inert=false;
    window.parent.postMessage({kind:"round.dismissed"},"*");
  }

  window.addEventListener("resize",layout);
  window.addEventListener("message",e=>{
    if (e.source!==window.parent) return;
    if (e.data?.kind==="round.help") start();
    if (e.data?.kind==="round.dismiss") close();
    if (e.data?.kind==="round.restart"){close();window.gameQA.reset(733);}
  });
  window.addEventListener("keydown",e=>{
    if (e.altKey||e.ctrlKey||e.metaKey)return;
    if(e.key==="?"){e.preventDefault();start();return;}
    if(!tour)return;
    e.stopImmediatePropagation();
    if(e.key==="Escape")close();
    if(e.key==="ArrowLeft"&&step>1)show(step-1);
    if(e.key==="ArrowRight"&&step<3)show(step+1);
    if(step===2 && /^[1-4]$/.test(e.key))show(3,Number(e.key)-1);
  },true);
  if (automatic) start();
})();
