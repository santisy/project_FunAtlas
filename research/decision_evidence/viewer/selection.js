// Fixed paired outcomes only. Review labels are available after the experiment.
function filterPanel(){
  return `<section class="sheet" id="admission">
    <span class="eyebrow">03 &nbsp; / &nbsp; Reuse the saved proposals</span>
    <h2>Would a stricter filter help?</h2>
    <p>Keep the advice when the reference passes your filter. Otherwise, return the maker’s original unaided answer. Every assigned brief stays in the count. No new advice is generated.</p>
    <div class="duo">
      <label class="filter-label">Which references to keep
        <select id="filter-rule">
          <optgroup label="Available when choosing a source">
            <option value="selected">All reader selections</option>
            <option value="first_equal">Same record as first hit</option>
            <option value="rewrite_equal" selected>Same record after rewrite</option>
            <option value="rewrite_game">Same game after rewrite</option>
            <option value="player">Player accounts only</option>
          </optgroup>
          <optgroup label="After evaluation only">
            <option value="direct">Rated direct twice</option>
            <option value="other">All other selections</option>
            <option value="faithful">Rated faithful</option>
            <option value="material">Rated as material</option>
          </optgroup>
        </select>
      </label>
      <label class="filter-label">Which briefs to count
        <select id="filter-population">
          <option value="all">All 216 assignments</option>
          <option value="less">104 outside early reviews</option>
        </select>
      </label>
    </div>
    <div id="filter-result" aria-live="polite" aria-atomic="true"></div>
    <div id="filter-backup"></div>
  </section>`
}

function filterResults(){
  const key=$('#filter-rule').value, panel=$('#filter-population').value
  const block=data.filtering[panel]
  const base=block.policies.selected
  const record=block.policies[key]||block.diagnostics[key]
  const message={
    selected:'Keep every result the shortlist reader selected. The reader can decline an entire shortlist.',
    first_equal:'Keep a reference if the reader picked the first hybrid search result from the shuffled shortlist.',
    rewrite_equal:'The original and rewritten searches had to lead the reader to the exact same record. Both use the same model.',
    rewrite_game:'The two selections can point to different records from the same game.',
    player:'Keep a player account even if the reader of the rewritten search made a different choice.',
    direct:'Both relevance readings had to find a direct match.',
    other:'At least one relevance reading did not establish a direct match.',
    faithful:'A separate reader judged that the proposal respected the source.',
    material:'A separate reader judged that the proposal made material use of the source.'
  }[key]
  const {wins,losses,unresolved,flags,direct,sources,games,precision,removed_wins,removed_losses}=record
  const diagnostic=Object.hasOwn(block.diagnostics,key)
  $('#filter-result').innerHTML=`<p class="note ${diagnostic?'warning':'open'}">${diagnostic?'<b>Hindsight only.</b> ':''}${message}${panel==='less'?' This subset comes from the same study.':''}</p>
    <div class="readings">
      ${item('References kept',sources+' / '+base.sources)}
      ${item('Direct among kept',direct+' / '+sources)}
      ${item('Games',games)}
    </div>
    <div class="readings">
      ${item('Advice wins',wins)}${item('Losses',losses)}${item('Unresolved',unresolved)}
    </div>
    <p><b>${pp(record.net)} net preference</b> across ${block.n} briefs versus unaided work. The filter removed ${removed_wins} wins and ${removed_losses} losses. The judge flagged ${flags} ${flags===1?'proposal':'proposals'} for rule violations in both orders (originally ${base.flags}).</p>
    <p class="caption">${(100*precision).toFixed(1)}% of the retained references were rated direct. Net preference uses all ${block.n} briefs, including ${block.abstain} abstentions and ${block.missing} missing briefs. The 95% interval by writing batch spans ${ci(record.by_batch)}.</p>`
  $('#filter-backup').innerHTML=`${raw({group:panel,method:key,slots:block.n,neededForTenPoints:block.needed,...record},'Inspect the count and interval')}`
}

function setupFilter(){
  for(const el of ['#filter-rule','#filter-population'])$(el).onchange=filterResults
  filterResults()
}
