import { $, esc } from "/decisions/ui.js";
import { n, period } from "./common.js";
import { attach } from "./link.js";
import { trial } from "./trial.js";

const deployed = r => [r.provider, r.product, r.model || "Unknown model (missing)"].join(" · ");
const workflow = r => r.workflow || "Unassigned (no workflow)";
const total = rows => rows.reduce((sum,r) => sum+r.amount,0);
const signed = (x,m) => x == null ? "Unmatched" : (x>0?"+":"")+m(x);
const change = (prior,r) => prior && Object.hasOwn(prior.matches,r.id) ? prior.matches[r.id] : null;
const split = (items, key, earlier) => {
  const map = new Map();
  for (const r of items) {
    const name = key(r);
    if (!map.has(name)) map.set(name,{name, rows:[], amount:0, delta:earlier?0:null});
    const g = map.get(name);
    g.rows.push(r);
    g.amount += r.amount;
    if (change(earlier,r) && g.delta != null) g.delta += change(earlier,r).delta;
    else g.delta = null;
  }
  return Array.from(map.values()).sort((a,b) => b.amount-a.amount || a.name.localeCompare(b.name));
};
const share = (amount, basis) => basis > 0 ?
  n(Number((BigInt(amount)*1000n+BigInt(basis)/2n)/BigInt(basis))/10)+"%" : "—";
function reason(r, a) {
  if (a && a.choice.percent) {
    const verb = {clean:"Skip duplicates", route:"Switch", both:"Combine"}[a.choice.action];
    return verb+" · "+a.choice.percent+"%";
  }
  if (a?.reason === "excluded") return "Protected";
  if (r.quality?.criticalCount) return "Critical miss";
  if (r.quality?.lost) return n(r.quality.lost)+(r.quality.lost===1?" new failure":" new failures");
  if (a?.reason === "quality") return "Check tests";
  if (r.assumptions) return a ? "Keep" : "Inspect";
  return "Needs evidence";
}

function summary(groups, best, c, complete) {
  const {m} = c;
  const known = groups.filter(g => g.rows[0].workflow);
  const largest = known.filter(g=>g.amount === known[0].amount && g.amount>0);
  const growth = known.filter(g=>g.delta>0).sort((a,b)=>b.delta-a.delta);
  const leading = growth.filter(g=>g.delta===growth[0].delta);
  const names = items => items.slice(0,2).map(g=>esc(g.name)).join(" and ") +
    (items.length>2?" and "+n(items.length-2)+" others":"");
  const sentences = [];
  if (largest.length) sentences.push(`<b>${names(largest)}</b> ${largest.length>1?"tied for the most":"cost the most"}${complete?"":" among identified workflows"} (`+
    m(largest[0].amount)+(largest.length>1?" each":"")+").");
  else sentences.push("These records don’t identify any paid workflow.");
  if (leading.length) sentences.push(`<b>${names(leading)}</b> rose most among matches (${signed(leading[0].delta,m)}${leading.length>1?" each":""}).`);
  const a = best && c.advice.get(best.id);
  if (c.limited) {
    sentences.push("Open a record to price it. There are too many contracts to rank together.");
  } else if (best) {
    const jump = `<button id="seeBest" class="link">${esc(best.workflow)} ↓</button>`;
    const item = a.choice;
    const verb = {clean:"Check duplicate removal in", route:"Review a model switch in", both:"Review both changes in"}[item.action];
    if (a.status === "keep") {
      sentences.push(a.reason === "met" ? "Keep the current setup. The bill already fits your target." :
        "Keep current models. No supported change here reduces the bill within your limits.");
      sentences.push(`See why in ${jump}.`);
    } else {
      const impact = a.status === "fit" ? "fits the target" : a.status === "partial" ?
        `leaves ${m(Math.max(item.gap, a.slow ? item.slowGap : item.gap))} over target` :
        `could cut ${m(a.slow ? Math.min(item.net,item.slowNet) : item.net)}`;
      sentences.push(`${verb} ${jump} · ${item.percent}% ${impact}${a.slow ? " allowing for slower adoption" : ""}.`);
    }
  } else sentences.push("Add workflow costs, pricing and evidence to compare changes.");
  return sentences.join(" ");
}

function movement(v, earlier, m) {
  if (!earlier) return "";
  const groups = split(v.rows, workflow, earlier);
  const parts = groups.flatMap(g=>{
    if (g.delta != null) return [g];
    const both = g.rows.filter(r=>change(earlier,r));
    return both.length ? [{name:g.name+" (matched only)", delta:both.reduce((a,r)=>a+change(earlier,r).delta,0)}] : [];
  }).filter(g=>g.delta).sort((a,b)=>b.delta-a.delta);
  const highlight = [...new Set([parts[0],parts.at(-1)])].filter(Boolean);
  const excerpt = highlight.map(g=>esc(g.name)+" "+signed(g.delta,m)).join(" · ");
  return `<details class="movement"><summary>${signed(earlier.delta,m)} vs ${m(earlier.total)} · ${excerpt || "Check matched records"}${earlier.unmatched?" · Matched records only for workflow changes":""}</summary>
    <p>${period(earlier.start,earlier.end)} to ${period(v.start,v.end)} · ${earlier.statements?"Both statements match":"Recorded amounts only"}. Whole bill.</p>
    <div class="movements">${parts.map(g=>`<div>${esc(g.name)} <b>${signed(g.delta,m)}</b></div>`).join("")}
    ${earlier.unmatched ? `<div>Current only <b>+${m(earlier.added)}</b></div><div>Earlier only <b>−${m(earlier.removed)}</b></div>` : ""}
    <div>Net movement <b>${signed(earlier.delta,m)}</b></div></div>
    <p>${n(earlier.unmatched)} unmatched records. A changed name or missing row does not establish growth. Detail covers periods, not posting dates.</p>
    </details>`;
}

// Decompose only matched records with one comparable deployed model and
// native unit. Keep integer millionths, assigning rounding to the residual.
function composition(g, earlier, m) {
  const first = g.rows[0];
  if (g.rows.length<2 || g.delta==null || !first.model ||
      !g.rows.every(r => deployed(r)===deployed(first) && r.unit===first.unit &&
        change(earlier,r)?.volume != null)) return "";
  let old=0n, units=0n, within=0n;
  for (const r of g.rows) {
    const prior=change(earlier,r);
    old+=BigInt(prior.units);
    units+=BigInt(r.units);
    within+=BigInt(prior.volume);
  }
  const volume=(units-old)*BigInt(g.amount-g.delta)/old;
  return `<p>Group movement ${signed(g.delta,m)}. At earlier average prices, volume contributed ${signed(volume,m)} and the shift between records contributed ${signed(within-volume,m)}. Blended rates, nonlinear effects and rounding account for ${signed(BigInt(g.delta)-within,m)}.</p>`;
}

function bridge(p, r, m) {
  if (!p) return "";
  const line = `${m(r.amount-p.delta)} → ${m(r.amount)} (${signed(p.delta,m)})`;
  if (p.volume==null) return line+". Comparable unit rates unavailable.";
  return `${line}. ${n(p.units)} → ${n(r.units)} ${esc(r.unit)}. Volume at the earlier average rate ${signed(p.volume,m)}. Remaining rate and mix effect ${signed(p.rate,m)}, including contract thresholds and sub-millionth rounding. This describes the change without assigning a cause.`;
}

// Keep UI preferences in the current source context. No label or identifier
// belongs in the location bar, a storage key or an application log.
export function work(c, root) {
  const {v, m, linked} = c;
  const providers = split(v.rows,r=>r.provider);
  const state = c.ledger ??= {by:"workflow", order:"amount", page:0,
    provider:providers.find(g=>g.name===linked?.provider)?.name || ""};
  const filtered = () => state.provider ? v.rows.filter(r=>r.provider===state.provider) : v.rows;
  function render(focus) {
    if (!root.isConnected) return;
    const rows = filtered(), amount = total(rows), earlier = c.earlier;
    const works = split(rows,workflow,earlier);
    // Decisions arrive in server rank order. A filter changes only the
    // records in view, never the denominator of the whole-bill comparison.
    const scoped = new Set(rows.map(r => r.id));
    const ranked = [...c.advice.values()].filter(a => scoped.has(a.id));
    const best = c.limited ? undefined : c.index.get(ranked[0]?.id);
    const groups = state.by==="workflow" ? works : split(rows,deployed,earlier);
    root.classList.toggle("partial",!!earlier?.unmatched);
    if (state.order==="delta" && earlier)
      groups.sort((a,b)=> (b.delta??-Infinity)-(a.delta??-Infinity));
    const unassigned = total(rows.filter(r=>!r.workflow));
    const unknown = total(rows.filter(r=>!r.model));
    const index = state.selected===undefined ? groups.findIndex(g=>g.rows.includes(best)) :
      groups.findIndex(g=>g.rows.some(r=>r.id===state.selected));
    const picked = index<0 ? null : groups[index].rows.find(r=>r.id===(state.selected ?? best?.id));
    if (index>=0) state.page = Math.floor(index/10);
    const offset = 10*state.page;
    const controls = `<div class="sources">
      ${c.upload ? '<button id="replaceWork" class="link">Update evidence</button>' : ""}
      ${linked ? `<button id="detachWork" class="link">Remove details &amp; return to bill</button>` : ""}
      ${c.upload ? `<button id="earlierWork" class="link">${earlier?"Replace earlier details":"Compare earlier workflows"}</button>` : ""}
      ${earlier ? '<button id="removeEarlier" class="link">Remove comparison</button>' : ""}</div>`;
    const options = providers.map(g=>`<option ${state.provider===g.name?"selected":""} value="${esc(g.name)}">${esc(g.name)} · ${m(g.amount)}</option>`);
    const scope = state.provider ? esc(state.provider) : "all providers";
    root.innerHTML = `${controls}
      ${linked && !earlier ? `<small>Details explain charges already counted. ${linked.bill.earlier?"Add earlier details to compare workflows.":""}</small>` : ""}
      ${movement(v,earlier,m)}
      <div class="workHead">
        <h2>Where the money went</h2>
        <label>Provider <select id="scopeWork"><option value="">All providers</option>${options.join("")}</select></label>
      </div>
      <p class="insight" aria-live="polite">${summary(works,best,c,!unassigned)}</p>
      <p class="coverage">${m(amount)} across ${scope} · ${m(unassigned)} without a workflow · ${m(unknown)} without a model</p>
      <div class="workTools">
        <div role="group" aria-label="Group charges by">
          <button id="byWork" aria-pressed="${state.by==="workflow"}">Workflows</button>
          <button id="byModel" aria-pressed="${state.by==="model"}">Models</button>
        </div>
        ${earlier?`<label>Rank by <select id="workRank"><option value="amount">Spend</option><option value="delta" ${state.order==="delta"?"selected":""}>Increase</option></select></label>`:""}
      </div>
      <div class="workCols workLabels"><span>${state.by==="workflow"?"Workflow":"Deployed model"}</span><span>Spend</span><span>${earlier?(earlier.unmatched?"Matched change":"Change"):"Share"}</span><span>Next step</span></div>
      ${groups.slice(offset,offset+10).map((g,i)=>{
        const isOpen = index===i+offset;
        const first = g.rows[0];
        const sub = g.rows.length===1 ? (state.by==="workflow"? deployed(first):workflow(first)) : n(g.rows.length)+" records";
        const action = g.rows.length===1 ? reason(first,c.advice.get(first.id)) : "Inspect records";
        return `<button id="w${i}" class="workCols workLine" aria-expanded="${isOpen}">
          <span><b>${esc(g.name)}</b><small>${esc(sub)}</small></span>
          <b>${m(g.amount)}</b><span>${earlier?signed(g.delta,m):share(g.amount,amount)}</span>
          <span>${action} <i aria-hidden="true">${isOpen?"−":"+"}</i></span></button>
          ${isOpen?`<section class="workDetail" aria-label="${esc(g.name)} details">
            ${g.rows.length>1 ? `<label>Record <select id="partWork">${g.rows.map((r,k)=>`<option value="${k}" ${r===picked?"selected":""}>${esc(workflow(r)+" · "+deployed(r))} · ${esc(r.id)} · ${m(r.amount)}</option>`).join("")}</select></label>` : ""}
            <small>${share(g.amount,amount)} of ${m(amount)} · ${scope}${picked.owner?" · Owner "+esc(picked.owner):""}</small>
            ${earlier?`<details class="recordBridge"><summary>How this record changed</summary>${composition(g,earlier,m)}${bridge(change(earlier,picked),picked,m)||"No matching record in the earlier period."}</details>`:""}
            <div class="trial"></div><button id="closeWork" class="link">Close details ↑</button></section>`:""}`;
      }).join("")}
      <div class="sources">${offset?'<button id="prevWork" class="link">Previous</button>':""}
        ${groups.length>offset+10?'<button id="nextWork" class="link">Next ten</button>':""}</div>
      <p class="coverage">Contract estimates hold other work fixed. No traffic changes. Quality checks use a stricter review for new failures. <a href="#usage">Explore all records →</a></p>`;
    const on = (id, fn) => { if ($(id)) $(id).onclick=fn; };
    const reset = (id) => { c.preview=null; state.page=0; state.selected=undefined; render(id); };
    $("scopeWork").onchange = e=>{ state.provider=e.target.value; reset("scopeWork"); };
    if ($("workRank")) $("workRank").onchange=e=>{
      state.order=e.target.value; state.page=0; state.selected=null; render("workRank");
    };
    for (const [id,key] of [["byWork","workflow"],["byModel","model"]])
      on(id,()=>{state.by=key; state.page=0; render(id);});
    for (const [id,step] of [["nextWork",1],["prevWork",-1]]) on(id,()=>{
      state.page+=step; state.selected=null; render("w0");
    });
    on("seeBest",()=>{
      c.preview=null;
      state.selected=best.id;
      render();
      const chosen=root.querySelector(".workLine[aria-expanded=true]");
      chosen.focus({preventScroll:true});
      chosen.scrollIntoView({block:"start"});
    });
    on("detachWork",c.detach);
    on("replaceWork",()=>attach(linked?.bill, null, c.update, c.upload));
    on("earlierWork",()=>attach(linked?.bill.earlier,c.upload,async result=>{
      c.earlier=result;
      render("earlierWork");
    }));
    on("removeEarlier",()=>{ c.earlier=null;state.order="amount";render("earlierWork"); });
    const close = () => { state.selected=null; render("w"+(index-offset)); };
    on("closeWork",close);
    groups.slice(offset,offset+10).forEach((g,i)=>on("w"+i,()=>{
      if (offset+i===index) return close();
      state.selected=(g.rows.includes(best)?best:g.rows[0]).id;
      render("w"+i);
      const target = $("w"+i);
      if (target.getBoundingClientRect().bottom > innerHeight * .6 || target.getBoundingClientRect().top < 0)
        target.scrollIntoView({block:"start"});
    }));
    if (picked) {
      const detail = root.querySelector(".workDetail");
      if ($("partWork")) $("partWork").onchange=e=>{
        state.selected=groups[index].rows[e.target.value].id; render("partWork");
      };
      detail.onkeydown=e=>{ if(e.key==="Escape" && !e.defaultPrevented) close(); };
      c.rethink = async (pref, button) => {
        const id = button.id;
        // A pending change retires every old preview, including a click in flight.
        detail.setAttribute("aria-busy", "true");
        detail.querySelector(".trial").inert = true;
        detail.querySelector("[data-select]").disabled = true;
        // Keep the current record even if the new objective changes the leader.
        const valid = () => button.isConnected && root.isConnected;
        try {
          if (!(await c.changeGoal(pref, valid))) {
            // A superseding budget edit may itself be cancelled before applying.
            if (valid()) render(id);
            return;
          }
          state.selected = picked.id;
          c.preview = null;
          render(id);
        } catch {
          if (valid()) {
            render(id);
            const error = document.createElement("p");
            error.setAttribute("role", "alert");
            error.textContent = "Couldn’t update this estimate. Your previous goal still applies.";
            root.querySelector(".workDetail").prepend(error);
          }
        }
      };
      const body = detail.querySelector(".trial");
      Promise.resolve(trial(c,picked,body)).then(() => {
        if (body.isConnected && focus && body.contains($(focus))) $(focus).focus({preventScroll:true});
      });
    }
    if (focus) $(focus)?.focus({preventScroll:!/^w[0-9]/.test(focus)});
  }
  render();
}
