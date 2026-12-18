import { $, esc, close } from "/decisions/ui.js";
import { api, when, n, label, currency } from "./common.js";
import { detail, evidence } from "./policy.js";
import { owners, usage } from "./views.js";
import { guide } from "./guide.js";
import { study } from "./risk.js";
function fail() {
  const el = document.querySelector("dialog[open]") ? $("problem") : $("error");
  el.hidden = false;
  el.innerHTML =
    `Evidence unavailable or decision expired. Your source may have changed or your session ended. Reopen your file in Data or <a href="${location.pathname === "/demo" ? "/demo" : "/inbox"}">reload the inbox</a>.`;
  el.scrollIntoView({ block: "center" });
}
import { rollout } from "./rollout.js";
import { overview, workspace } from "./plan.js";
import { ref, useSource } from "./common.js";
import { bill } from "./bill.js";
import { finance } from "./report.js";
import { importer } from "./importer.js";
import { createDesk } from "./workspace.js";
async function inbox(v, root, r) {
  const m = currency(v.currency),
    eligible = v.rows.filter((w) => w.pick),
    chosen = new Map(ctx.plan?.items.map((a) => [a.id, a.net])),
    offset = Math.floor(v.rows.indexOf(r) / 15) * 15;
  root.innerHTML = `<div class="kicker">${when(v)}</div><h1>Workflow decisions</h1>
 <p class="lede">These standalone amounts compare actions at the supplied rollout limits. Compare it with the <a href="#opportunities">selected plan</a>. <a href="#usage">Return to Explore →</a></p>
 <div class="split"><div><div class="row caption"><h2>Opportunities</h2><span>${eligible.length} of ${n(v.rows.length)} supported</span></div>
 ${v.rows
   .slice(offset, offset + 15)
   .map(
     (w) =>
       `<button class="choice" data-row="${esc(w.id)}" aria-pressed="${w === r}"><span>${label(w)}<small>${esc(w.team || "Unassigned")} · ${m(w.amount)} spent</small></span><b>${w.pick ? m(w.pick.net) : "<small>Review</small>"}${w.pick ? `<small>${chosen.has(w.id) && chosen.get(w.id) !== w.pick.net ? "Plan · " + m(chosen.get(w.id)) : "standalone"}</small>` : ""}</b><i aria-hidden="true">→</i></button>`,
   )
   .join("")}
 <p class="inline">${offset ? `<a href="#opportunities?row=${ref(v, v.rows[offset - 15])}">Previous</a>` : ""}${v.rows.length > offset + 15 ? `<a href="#opportunities?row=${ref(v, v.rows[offset + 15])}">Next</a>` : ""}</p>
 <p class="muted">${v.currency} ${v.totals.unallocated} unallocated · ${v.totals.statement_delta === "0" ? "Statement matched" : "Review missing or disputed statement"} · estimates only</p></div>
 <article class="panel" id="detail" tabindex="-1" aria-label="Selected workflow">Checking local rules…</article></div>`;
  for (const b of root.querySelectorAll("[data-row]"))
    b.onclick = () => {
      if (b.dataset.row !== r.id)
        location.hash =
          "opportunities?row=" + ref(v, ctx.index.get(b.dataset.row));
      else $("detail").focus();
    };
  await detail(v, r, $("detail"), ctx.plan);
  if (root.isConnected && location.hash.includes("?row=")) {
    if (ctx.guide == null && matchMedia("(max-width:740px)").matches)
      $("detail").scrollIntoView();
    $("detail").focus({ preventScroll: true });
  }
}
let ctx;
const nav = async (focus) => {
  const source = ctx;
  ctx?.invoiceReview?.closeInvoice?.();
  if (ctx?.invoiceReview && $("invoiceProof") && document.querySelector(".billOriginal")) {
    ctx.invoiceReview.scroll = window.scrollY;
    ctx.invoiceReview.disclosed = ["outcomeWhy","invoiceProof","ownerPreview"].filter(id => $(id)?.open);
  }
  const revision = ++navigation;
  // Retire the old step before replacing the bill. Otherwise a keyboard
  // activation can race the receipt lookup and land on a detached button.
  const walkthrough = $("walkthrough");
  walkthrough.hidden = true;
  walkthrough.replaceChildren();
  await render(focus);
  if (source && source === ctx && revision === navigation)
    guide(source, location.hash.slice(1).split("?")[0], nav);
};
let navigation = 0;
const render = async (focus) => {
  if (ctx) $("brief").onclick = () => finance(ctx);
  const [page, params] = location.hash.slice(1).split("?");
  const key = !page || page === "main" ? "opportunities" : page;
  close();
  $("error").hidden = true;
  const root = document.createElement("div");
  $("main").replaceChildren(root);
  for (const a of document.querySelectorAll("nav a")) {
    a.removeAttribute("aria-current");
    if (a.hash === "#" + (["follow", "archive"].includes(key) ? "owners" : key))
      a.setAttribute("aria-current", "page");
  }
  $("brief").hidden = key === "study";
  if (key === "study") return study(root, api);
  if (!ctx) throw Error();
  const { v } = ctx,
    id = new URLSearchParams(params).get("row");
  const r = v.simulated
    ? ctx.index.get(id)
    : id
      ? v.rows[Number(id.split("-")[1])]
      : null;
  if (id !== null && (!r || ref(v, r) !== id)) {
    root.innerHTML =
      '<h1>Workflow unavailable</h1><p>This link does not match the current source. <a href="#usage">Find the workflow in Explore →</a></p>';
    return;
  }
  const record = r || v.rows[0];
  if (key === "usage") return usage(v, root, ctx.explore, ctx.plan);
  if (key === "archive") {
    $("brief").disabled = true;
    try {
      const snapshot = [v.fingerprint, v.current];
      const { saved } = await api({ op: "archive", snapshot });
      if (!root.isConnected) return;
      if (!saved) {
        root.innerHTML =
          '<h1>No past approval found</h1><p>Reopen the original file on the machine where you approved the plan. <a href="#owners">Back to reviews →</a></p>';
        return;
      }
      const original = {
        ...ctx,
        invoiceReview: undefined,
        settings: saved.constraints,
        plan: saved.plan,
        strategy: saved.strategy,
        follow: null,
        archive: saved,
        pendingBill: ctx.pendingBill,
        result: {
          status:
            saved.plan.headroom < 0 && saved.strategy === "fewest"
              ? "infeasible"
              : "archived",
          version: saved.pricing,
        },
        request: (_, payload) =>
          api({
            op: "archived-follow",
            ...payload,
            snapshot,
            digest: saved.digest,
          }),
      };
      ctx.pendingBill = null;
      const cached = ctx.invoiceReview;
      if (cached?.archive.digest === saved.digest && !original.pendingBill && cached.file) {
        original.pendingBill = cached.file;
        original.restoreInvoice = cached;
      }
      ctx.invoiceReview = original;
      $("brief").onclick = () => finance(original);
      return bill(original, root);
    } finally {
      $("brief").disabled = false;
    }
  }
  if (key === "follow") return bill(ctx, root);
  if (key === "owners") {
    const scope = new URLSearchParams(params).get("scope");
    if (scope) ctx.scope = Number(scope === "standalone");
    return owners(v, root, record, ctx);
  }
  if (id) return inbox(v, root, record);
  const pending = overview(ctx, root, nav);
  if (typeof focus === "string") $(focus)?.focus({ preventScroll: true });
  await pending;
};
const entry = location.pathname;
const configured = document.body.hasAttribute("data-configured");
const legacy = /^#(opportunities|owners|usage|study|follow|archive)(\?|$)/.test(location.hash)
  && !/row=[a-f0-9]{16}-/.test(location.hash);
const original = entry === "/demo" || (entry === "/inbox" && (configured || legacy));
const desk = createDesk({
  init,
  hasBill: () => !!ctx,
  restore: () => nav(),
  release() {
    const old = ctx?.upload;
    ctx = undefined;
    useSource(null);
    $("brief").onclick = null;
    if (old) api({ op: "forget", upload: old }).catch(() => {});
  },
});

async function init(upload = null, present = () => true, deadline, options = {}) {
  const { linked, selection, previous, settings, earlier, ledger } = options;
  const valid = () => present() && (!upload || Date.now() < deadline);
  const v = await api({ op: "list", selection, ...(upload ? { upload } : {}) });
  if (!valid()) throw Error();
  const next = workspace(v);
  next.upload = upload || undefined;
  if (settings && previous) {
    next.pref = previous.pref;
    next.preview = previous.preview;
  }
  next.ref = (r) => ref(v, r);
  next.evidence = (r) => evidence(v, r, next.plan, rollout(next));
  next.explore = previous?.explore || {};
  Object.assign(next, {linked, earlier, ledger, deadline});
  next.detach = () => desk.detach(linked);
  next.update = (token, valid, limit, identical) => init(token, () => valid() && ctx === next,
    Math.min(limit, deadline), {linked, earlier:identical ? next.earlier : null,
      previous:identical ? next : null, ledger:identical ? next.ledger : undefined});
  next.reopen = async (valid = () => true, edit = false) => {
    await init(upload, valid, deadline, {
      linked, previous:next, settings:options.originalSettings, earlier:next.earlier, ledger:next.ledger,
    });
    if (edit) ctx.editBudget();
  };
  next.select = async (intent, valid) => {
    const source = next.settings, preference = next.pref, sequence = next.sequence;
    const {proof} = next.advice.get(intent.id);
    const selection = {...intent, basis:{constraints:source, preference, proof}};
    await init(upload, () => valid() && next === ctx && source === next.settings && preference === next.pref && sequence === next.sequence, deadline, {
      linked, selection, previous:next, settings:source, originalSettings:source, earlier:next.earlier, ledger:next.ledger,
    });
    if (ctx?.v.selection) {
      if ($("planPreview")) $("planPreview").click();
      else $("backReview")?.focus();
    }
  };
  await Promise.all([
    next.load(settings, selection ? "largest" : undefined),
    !v.simulated && !selection && import("./work.js").then(({work}) => { next.work = work; }),
  ]);
  if (!valid()) throw Error();
  desk.openBill(!!upload, deadline);
  const old = ctx?.upload;
  ctx = next;
  useSource(upload, selection);
  // Retiring an old session must never invalidate the replacement. Unused tokens expire.
  if (old && old !== upload)
    api({ op: "forget", upload: old }).catch(() => {});
  $("brief").disabled = false;
  $("brief").onclick = () => finance(ctx);
  if (upload || old) history.replaceState(null, "", upload ? "/workspace#analysis" : entry);
  if (upload && options.archive) {
    ctx.pendingBill = options.invoice;
    history.replaceState(null, "", "/workspace#archive");
  }
  await openLocation();
  if (upload && !options.archive && !selection && ctx === next) {
    const title = document.querySelector(".recorded h1");
    if (title) {
      title.tabIndex = -1;
      window.scrollTo(0, 0);
      title.focus({preventScroll:true});
    }
  }
}
async function openLocation() {
  const current = ctx;
  await nav();
  if (ctx === current && current.v.simulated && location.hash === "#allowance") {
    const button = $("includedCost");
    button?.focus();
    button?.click();
    if ($("seeTerms")) {
      $("title").textContent = "Fictional example · Why switching models costs more";
      const back = document.createElement("p");
      back.className = "inline";
      back.innerHTML = '<button id="billBack">See the full bill</button><a href="/workspace">Start your own analysis →</a>';
      $("body").append(back);
      $("billBack").onclick = () => { close(); window.scrollTo(0, 0); $("main").focus(); };
    }
  }
}
window.addEventListener("unhandledrejection", (e) => {
  e.preventDefault();
  if (!$("analysisHeader").hidden) fail();
});
$("close").onclick = close;
document.querySelector("dialog").addEventListener("close", (e) => {
  if (!e.target.open) $("body").replaceChildren();
});
$("brief").disabled = true;
$("import").onclick = () => importer(ctx, init, desk.setup, desk.clear, original);
document.querySelector(".skip").onclick = (e) => {
  e.preventDefault();
  $("main").focus();
};
window.addEventListener("popstate", () => {
  if (ctx && !ctx.upload && location.pathname !== entry)
    history.replaceState(null, "", entry);
  else desk.alignHistory(ctx?.upload);
});
window.addEventListener("hashchange", () => {
  if (!ctx || $("analysisHeader").hidden) return;
  // Open a new invoice at its verdict. Explore and workflow links restore
  // their own row position and focus.
  if (["#follow", "#archive"].includes(location.hash)) window.scrollTo(0, 0);
  openLocation();
});
if (original) {
  desk.openBill(false);
  try {
    await init();
  } catch {
    $("main").innerHTML =
      "<h1>Cannot load the local spending file.</h1><p>No decision can be made from this source. Open Data to check a replacement file or reload the original source.</p>";
    fail();
  }
} else {
  desk.setup(location.hash ? "Your analysis is no longer open. Reopen your source to continue." : "");
}
// Original source ownership is settled before replacements can begin,
// including when a configured file was unreadable.
$("import").disabled = false;
