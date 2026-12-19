const data = JSON.parse(document.getElementById('records').textContent)
const root = document.getElementById('content')
const report = data.report
const $ = (selector, parent = document) => parent.querySelector(selector)
const all = (selector, parent = document) => [...parent.querySelectorAll(selector)]
const esc = value => String(value ?? '').replace(/[<>&"']/g, c => ({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'})[c])
const count = value => Number(value).toLocaleString('en-US')
const signed = n => (n>0?'+':n<0?'−':'')+Math.abs(n)
const pp = value => (value>0?'+':value<0?'−':'')+Math.abs(value*100).toFixed(1)+' pp'
const ci = values => values.map(pp).join(' to ')
const label = s => s.charAt(0).toUpperCase()+s.slice(1).replaceAll('_',' ')
const raw = (item,title='Inspect record') => `<details class="raw"><summary>${esc(title)}</summary><pre>${esc(JSON.stringify(item,null,2))}</pre></details>`
const item = (a,b) => `<div class="item"><span>${esc(a)}</span><strong>${esc(b)}</strong></div>`
const head = (eyebrow, title, subtitle) => `<div class="head"><span class="eyebrow">${eyebrow}</span><h1>${title}</h1><p>${subtitle}</p></div>`
const arrow = '<span aria-hidden="true">→</span>'
const more = (to, text, type='action') => `<a class="${type}" href="#${to}">${esc(text)} ${arrow}</a>`
const roles = {player:'Player account',developer:'Developer update',rule:'Wiki rule summary'}
const pills = (options, value, key) => `<div class="pills">${Object.entries(options).map(([id,s]) => `<button data-${key}="${esc(id)}" aria-pressed="${id===String(value)}">${esc(s)}</button>`).join('')}</div>`
function bind(key, fn) {
  all('[data-'+key+']',root).forEach(el => {
    el.onclick = () => fn(el.getAttribute('data-'+key),el)
  })
}
function provenance(r) {
  const url = r.link ? new URL(r.link) : null
  const link = url?.protocol==='https:'&&!url.username&&!url.password&&['store.steampowered.com','en.wikipedia.org','itch.io'].includes(url.host) ?
    `<a href="${esc(r.link)}" target="_blank" rel="noreferrer noopener">Open source ↗</a>` :
    '<span>Published paraphrase · No public review ID</span>'
  const span = r.original_span
  return `<div class="provenance">${link}<details><summary>Evidence receipt</summary>
    <p>Original UTF-8 bytes ${count(span.start)}–${count(span.end)} (exclusive end)</p>
    <p>Source key <code>${esc(r.source.key)}</code></p><p>Document SHA-256 <code>${esc(r.document)}</code></p>
    <p>Passage SHA-256 <code>${esc(span.sha256)}</code></p><p>Reading receipt <code>${esc(r.source.receipt)}</code></p>
    ${r.context?raw(r.context,'Supporting byte ranges'):''}
    </details></div>${r.attribution?`<p class="caption">${esc(r.attribution)}</p>`:''}`
}
function named(card) {
  const label = card.label.split('.')[0]
  return label.startsWith('Add ') ? label.slice(4).split(' for ')[0] : label
}
function focusControl(sel) {
  const button=$(sel, root)
  if (button) button.focus({preventScroll:true})
}
function outcomes(score) {
  return `<div class="segments" aria-label="${score.wins} wins, ${score.losses} losses and ${score.unresolved} unresolved">
    ${['wins','losses','unresolved'].map(k=>`<span class="${k}" style="width:${score[k]/score.slots*100}%">${score[k]}</span>`).join('')}
    </div><div class="legend"><span><i class="wins"></i>Win</span><span><i class="losses"></i>Loss</span><span><i class="unresolved"></i>Unresolved</span></div>`
}
