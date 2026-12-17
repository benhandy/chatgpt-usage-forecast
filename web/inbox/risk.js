// The study and case APIs return integer USD cents, except for per-origin means.
// Company indices follow lab.contracts.COMPANIES. Published JSON keys are sorted.
const companies = ['Northstar Support', 'Fieldwork Studio', 'Orchard Commerce',
  'Relay Systems', 'Cedar Research', 'Harbor Services']
const months = 'January February March April May June July August September October November December'.split(' ')
const actions = {hold:'Hold', clean:'Remove duplicates', route:'Route to Swift', both:'Remove + route'}
const usd = new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'})
const cash = n => Number.isFinite(n) ? usd.format(n/100) : '—'
const count = n => Number.isFinite(n) ? n.toLocaleString('en-US') : '—'
const pct = (n, total) => total ? (100*n/total).toFixed(1) + '%' : '—'
const action = key => Object.hasOwn(actions, key) ? actions[key] : 'Unavailable'

// All API values are appended as text. No evidence is interpreted as HTML.
function el(tag, cls, ...parts) {
  const result = document.createElement(tag)
  if (cls) result.className = cls
  result.append(...parts)
  return result
}

const box = (cls, ...parts) => el('div', cls, ...parts)
const note = (...parts) => el('p', 'muted', ...parts)
const strong = text => el('strong', '', text)
const detail = (label, ...parts) => el('details', '', el('summary', '', label), ...parts)
const stat = (label, value) => box('rs-stat', el('span','muted',label), strong(value))

function button(label, click) {
  const b = el('button', '', label)
  b.type = 'button'
  b.addEventListener('click', click)
  return b
}

function download(name, data) {
  const a = el('a')
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:'application/json'}))
  a.download = 'yawn-spend-' + name + '.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}

function table(title, labels, rows) {
  const head = el('tr', '', ...labels.map(label => el('th', '', label)))
  const body = el('tbody')
  for (const [label, ...values] of rows) {
    const key = el('th', '', label)
    key.scope = 'row'
    body.append(el('tr', '', key, ...values.map(v => el('td', '', v))))
  }
  const wrap = box('scroll', el('table','', el('thead', '', head), body))
  wrap.tabIndex = 0
  wrap.setAttribute('role', 'region')
  wrap.setAttribute('aria-label', title)
  return wrap
}

function comparison(data) {
  const entries = Object.entries(data.policies).sort((a,b) => a[1].exposure-b[1].exposure)
  const ledger = table('Observed monthly results', ['Policy','All excess','Misses / fits','Excess per fit',
    'P95 excess','Worst month','Fees','False warnings','Harmful','Uncovered'],
    entries.map(([name,p]) => [name === 'None' ? 'No action' : name, cash(p.exposure),
      p.fits ? count(p.misses)+' / '+count(p.fits) : '—', cash(p.missExposure/p.fits),
      cash(p.p95Exposure), cash(p.worstExposure), cash(p.fee), count(p.falseWarnings),
      count(p.harmful), count(p.uncovered)]))
  return detail('Compare all six policies', ledger,
    note('A fit is a request projected within budget. A miss closes over budget. A false warning is an early request when holding would still have fit. Harm means a higher cost than holding through settlement.'),
    table('Financial performance by policy',
      ['Policy','All-in cost','Per success','Worst quality','Mean regret','Mean 3-day delay','Abstentions'],
      entries.map(([name,p]) => [name === 'None' ? 'No action' : name, cash(p.cost),
        p.outcomes ? '$'+(p.cost/p.outcomes/100).toFixed(4) : '—',
        p.quality == null ? '—' : p.quality+'%', cash(p.regret), cash(p.delay3), count(p.abstentions)])),
    note('Quality uses the lowest routed-day score. Regret compares with the cheapest eligible same-day alternative. Delay and regret average covered cases, including holds, through settlement. Abstentions count missing decision dates.'))
}

function checks(data) {
  const list = el('ul','rs-checks')
  for (const [name, passed] of Object.entries(data.gates)) {
    list.append(el('li','', strong(passed ? 'Pass' : 'Fail'), ' · '+name))
  }
  return detail('Review study checks', list,
    table('Monthly exposure by company', ['Company','Incumbent','Challenger','Change','Change in cost'],
      Object.entries(data.companies).map(([name,{Incumbent:a,Challenger:b}]) =>
        [name,cash(a.exposure),cash(b.exposure),cash(b.exposure-a.exposure),cash(b.cost-a.cost)])),
    table('Paired annual changes', ['Seed','Change in excess','Change in cost'],
      data.seeds.map(seed => [String(seed),cash(data.pairedDeltas[seed].exposure),cash(data.pairedDeltas[seed].cost)])),
    note('Each policy faces the same synthetic demand. Balances carry independently. The study assumes service outcomes are preserved. All amounts are USD.'),
    note('Reproduce with ', el('code','','python3 risk_study.py --verify'), '. Protocol ', el('code','',data.protocol)))
}

function overview(data) {
  const {Incumbent:a, Challenger:b} = data.policies
  const delta = a.exposure - b.exposure
  const original = data.original
  const rows = [
    ['Total excess',cash(a.exposure),cash(b.exposure)],
    ['Misses on the same '+count(a.fixedN)+' fits',count(a.fixedMisses),count(b.fixedMisses)],
    ['Excess on those fits',cash(a.fixedExposure),cash(b.fixedExposure)],
    ['Miss rate on own fits',pct(a.misses,a.fits),pct(b.misses,b.fits)],
    ['False warnings',count(a.falseWarnings),count(b.falseWarnings)],
    ['Setup fees',cash(a.fee),cash(b.fee)]]
  const heading = box('rs-row',box('',el('p','kicker','Research · 2025 simulation · USD'),
    el('h1','','Budget risk')), button('Export study JSON', () => download('study', data)))
  const bars = box('rs-bars')
  const deltas = data.seeds.map(seed => -data.pairedDeltas[seed].exposure)
  const max = Math.max(...deltas.map(Math.abs), 1)
  for (const d of deltas) {
    const bar = el('meter')
    bar.max = max
    bar.value = Math.abs(d)
    if (d < 0) bar.className = 'rs-loss'
    bars.append(bar)
  }
  bars.setAttribute('aria-hidden','true')
  const chart = el('figure','rs-chart', bars, el('figcaption','muted',
    count(deltas.filter(d=>d>0).length)+' of '+deltas.length+' paired years had lower excess. ',
    'Range of reductions '+cash(Math.min(...deltas))+' to '+cash(Math.max(...deltas))+'.'))
  return box('rs-intro',heading,
    note('Six fictional companies use the same demand under two policies. The incumbent is the default. The experimental challenger prioritizes the smallest worst-case overrun. Your workspace data stays separate.'),
    box('rs-top',box('rs-hero',el('p','rs-total',cash(Math.abs(delta))),
      el('h2','',delta>=0 ? 'less in monthly budget overruns' : 'more in monthly budget overruns'),
      note('Across '+count(data.n)+' company-months. The challenger triggered '+
        count(b.falseWarnings-a.falseWarnings)+' extra false warnings and added '+cash(b.fee-a.fee)+' in setup fees.'),
      chart),
      box('rs-compare',table('Incumbent and challenger', ['Measure','Incumbent','Challenger'], rows),
        note('The same '+count(a.fixedN)+' months were forecast to fit under the default policy. A miss means the final bill went over budget. The earlier study missed '+count(original.misses)+' of '+count(original.fits)+' projected fits and is excluded here.'))),
    note(strong(data.passed ? 'All preregistered checks passed. ' : 'Some checks failed. '),
      'Keep the incumbent as default. Every policy assumes unchanged service outcomes. These simulations cannot establish customer savings.'),
    comparison(data),checks(data))
}

const scenarios = {
  Central:'Seven-day pace and announced rates', Demand:'10% more demand',
  Price:'15% higher tariff multiplier', Adoption:'75% of planned rollout',
  Delay:'One extra day to activate', Retries:'Twice the necessary retries',
  'Quality pause':'Pause routing for the first quarter of active days',
  'Late rollout':'Lower adoption and one extra day to activate'
}
const meanings = {
  robust:'The selected plan fits every scenario tested.',
  fragile:'A central plan fits, but no plan withstands every scenario.',
  infeasible:'No eligible plan fits even the central estimate.',
  unsupported:'The decision lacked sufficient evidence.'
}

function diagnostic(policy) {
  const d = policy.diagnostic
  const message = box('rs-explain',el('h3','','Budget fit · '+d.status),
    note(meanings[d.status] || 'Unknown diagnostic.'))
  if (!d.pick) return message
  const distinct = new Set(Object.values(d.scenarios)).size
  message.append(box('rs-facts',stat('Budget left at expected demand',cash(d.headroom)),
    stat('Worst tested bill',cash(d.worst)),stat('Smallest worst-case overrun',cash(d.minimumResidual))),
    note('On day '+policy.cutoff+', the incumbent would choose “'+action(d.incumbent)+
      '” and the challenger would choose “'+action(d.pick)+'” with the same opening balance. ',
      distinct === 1 ? 'All scenarios tie.' : 'Highest tested cost under “'+d.driver+'”.',
      ' The challenger minimizes the worst excess, then applies the incumbent’s ranking.'),
    detail('Inspect the eight scenarios',
      table('Challenger stress scenarios',['Scenario','Remaining days','Projected cost','Over budget'],
        Object.entries(d.scenarios).map(([name,cost]) =>
          [name,scenarios[name] || '—',cash(cost),cash(Math.max(0,cost-d.target))])),
      note('These tests change only future days. Each plan is scored by its largest overrun across all eight tests. The range carries no probability estimate.')))
  return message
}

function result(row, policyName) {
  const {Incumbent:a, Challenger:b} = row.policies
  const selected = row.policies[policyName]
  const delta = b.cost - a.cost
  const outcome = delta ? 'The challenger cost '+cash(Math.abs(delta))+(delta > 0 ? ' more.' : ' less.')
    : 'Both policies closed at the same cost.'
  const view = box('rs-result',el('h3','',months[row.month-1]+' · '+companies[row.company]),
    note('Budget ',strong(cash(row.target)),'. ',outcome),
    box('rs-wide',table('Monthly settlement', ['Policy','Decision','Day','Projected','Settled','Over budget','3-day delay'],
      [['Incumbent',a],['Challenger',b]].map(([name,p]) =>
        [name,action(p.key),p.day ?? '—',cash(p.projected),cash(p.cost),cash(p.exposure),cash(p.delay3)]))),
    box('rs-narrow',table('Monthly settlement', ['Measure','Incumbent','Challenger'],
      [['Action',action(a.key),action(b.key)],['Day',a.day ?? '—',b.day ?? '—'],
        ['Projected',cash(a.projected),cash(b.projected)],['Settled',cash(a.cost),cash(b.cost)],
        ['Excess',cash(a.exposure),cash(b.exposure)],['3-day delay',cash(a.delay3),cash(b.delay3)]])))
  // On quarterly contracts regret includes the rest of the quarter. It cannot
  // be subtracted from this month's cost to infer a monthly alternative.
  if (a.exposure && a.regret != null && row.company !== 4) {
    const cheapest = a.cost-a.regret
    view.append(note('With hindsight, the cheapest eligible option on day '+a.cutoff+
      ' would have cost ',strong(cash(cheapest)),cheapest>row.target ?
        ', still '+cash(cheapest-row.target)+' over budget.' : ', within budget.'))
  }
  if (b.diagnostic.status === 'robust' && b.exposure && b.key === b.diagnostic.pick) {
    view.append(note(strong('Even the robust plan missed. '),
      'The actual close exceeded the tested range by '+cash(b.cost-b.diagnostic.worst)+'.'))
  }
  view.append(diagnostic(selected),
    note('A dash in Projected indicates no request. Delay compares acting three days later through settlement, including the remaining quarter for Cedar Research.'))
  return view
}

function picker(label, key, options) {
  const select = el('select')
  select.id = 'risk-'+key
  for (const [value, name] of options) select.add(new Option(name, value))
  return el('label','',label,select)
}

// Bookmarks are addresses in the published dataset. Gain and loss use
// challenger minus incumbent all-in monthly cost across the fresh cohort.
const examples = [
  ['Fieldwork miss',73102,1,9],
  ['Largest gain',814512,2,10],
  ['Largest loss',814520,1,3]
]

async function explore(root, data, api) {
  const seeds = [...data.seeds.map(n => [n, n+' · fresh']),
    ...Array.from({length:20}, (_,i) => [73101+i, (73101+i)+' · original'])]
  const selectors = box('rs-fields',
    picker('Company','company', companies.map((name,i) => [i,name])),
    picker('Month','month', months.map((name,i) => [i+1,name])),
    picker('Annual seed','seed', seeds),
    picker('Diagnostic at','policy',[['Challenger','Challenger cutoff'],['Incumbent','Incumbent cutoff']]))
  const [company,month,seed,policy] = selectors.querySelectorAll('select')
  const choices = examples.map(([name,s,c,m]) => button(name, () => load(s,c,m)))
  let generation = 0, row
  const save = button('Export case JSON', () => {
    if (row) download('case-'+[row.seed,row.company,row.month].join('-'),
      {protocol:data.protocol, currency:'USD cents', simulated:true, row})
  })
  const region = box('rs-live')
  region.setAttribute('aria-live','polite')
  const announcement = note()
  const panel = el('section','panel rs-case',
    box('rs-row', el('h2','','Replay a month'), save),
    box('rs-row rs-choices', ...choices),
    note('Gain and loss mark the largest monthly changes in all-in cost versus the incumbent across fresh seeds.'),
    selectors, announcement, region)
  root.append(panel)

  async function load(s,c,m) {
    const request = ++generation
    row = undefined
    save.disabled = true
    seed.value = s
    company.value = c
    month.value = m
    examples.forEach(([,ss,cc,mm],i) =>
      choices[i].setAttribute('aria-pressed', String(ss === s && cc === c && mm === m)))
    announcement.textContent = data.seeds.includes(s) ? 'Included in the new study' :
      'Original study · excluded from the fresh comparison'
    region.replaceChildren(note('Replaying the synthetic year…'))
    try {
      const response = await api({op:'risk', seed:s, company:c, month:m})
      if (request !== generation) return
      if (response.seed !== s || response.company !== c || response.month !== m) throw Error()
      region.replaceChildren(result(response,policy.value))
      row = response
      save.disabled = false
    } catch {
      if (request !== generation) return
      region.replaceChildren(note('This replay is unavailable. Check the local service and study version.'),
        button('Retry replay', () => load(s,c,m)))
    }
  }
  for (const control of [company,month,seed]) {
    control.addEventListener('change', () => load(+seed.value,+company.value,+month.value))
  }
  policy.addEventListener('change', () => {
    if (row) region.replaceChildren(result(row,policy.value))
  })
  await load(...examples[0].slice(1))
}

export async function study(root,api) {
  const page = box('risk-study', note('Reading the local study…'))
  root.replaceChildren(page)
  try {
    const data = await api({op:'study'})
    page.replaceChildren(overview(data))
    await explore(page, data, api)
  } catch {
    page.replaceChildren(el('h1','','Budget risk'),
      note('The local study could not be verified. Check that the data and application versions match.'),
      button('Retry study', () => study(root,api)))
  }
}
