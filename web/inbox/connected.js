// The operator grants access outside Workspace. Only an explicit Open action
// can promote a preview to the current analysis. No grant survives navigation.
import { $, esc } from "/decisions/ui.js";

const cases = {
  april: "April · Shared allowance",
  missing: "April · Missing usage",
  bridge: "April · Linked invoice",
  conflict: "April · Conflicting invoice",
  may: "May · Updated usage",
};
const dates = new Intl.DateTimeFormat("en-US", {
  month: "short", day: "numeric", year: "numeric", timeZone: "UTC",
});
const kind = {credits: "Daily credits", bill: "Invoice", spend: "Reported costs"};
const status = {
  checked: "Statement checked", reported: "Reported", estimate: "Credit forecast",
  partial: "Incomplete records", needs_evidence: "Evidence needed", disputed: "Disputed",
};
const cancel = '<button class="quiet" id="cancelAgent">Cancel</button>';
const example = selected => `<label class="examplePicker">Fictional example
  <select id="agentCase">${Object.entries(cases).map(([id, label]) =>
    `<option value="${id}"${id === selected ? " selected" : ""}>${label}</option>`).join("")}</select></label>`;
const commands = [
  ["Try the local client from the project folder.", "python3 -m connected demo"],
  ["Have your operator register sources in a private policy. Set your trusted agent host to run this command over standard input and output, using the policy’s actual path.",
    "python3 -m connected mcp --policy POLICY"],
  ["To open a review here, launch Workspace with the same policy.",
    "python3 dashboard.py --demo --reviews POLICY"],
  ["Give the review ID to this command on standard input. Use the resulting one-time code only in that Workspace.",
    "python3 -m connected pair --policy POLICY"],
];

function setup() {
  return `<details id="agentSetup"><summary>Set up a local agent</summary>
    <p>Use a trusted host. An external host can forward summaries to its model. Never put a pairing code, file or key in chat.</p>
    ${commands.map(([hint, cmd]) => `<p>${hint}</p><div><code>${cmd}</code><button class="quiet">Copy</button></div>`).join("")}
    <span role="status"></span></details>`;
}

// Group decimal strings without narrowing them to binary floating point.
function figure(text) {
  const match = /^([A-Z]{3}|credits|credits\/day|USD\/credit) (-?)(\d+)(\.\d+)?$/.exec(text);
  if (!match) return esc(text);
  const [, unit, sign, digits, fraction] = match;
  const number = BigInt(digits).toLocaleString("en-US") + (fraction || "");
  const amount = unit === "USD" ? "$" + number : unit === "USD/credit" ? "$" + number + " per credit"
    : unit.startsWith("credits") ? number + " " + unit : unit + " " + number;
  return (sign ? "−" : "") + amount;
}

const ledger = rows => `<dl>${rows.map(({label, value}) =>
  `<div><dt>${esc(label)}</dt><dd>${figure(value)}</dd></div>`).join("")}</dl>`;

function evidence(v, demo) {
  const metrics = Object.entries(v.metrics);
  const {extra, rate, overage} = v.metrics;
  const math = extra && rate && overage
    ? `<p><b>${figure("credits " + extra.value)} × ${figure("USD/credit " + rate.value)} ≈ ${figure("USD " + overage.value)}</b></p>` : "";
  const names = {
    used: "Used", pace: "Daily pace", rate: "Price", extra: "Above allowance", target: "Daily target",
    included: "Included", projected: "Projected", overage: "Overage", due: "Amount due",
  };
  return `<button class="quiet" id="readAgent" aria-expanded="false" aria-controls="agentProof">How we read this</button>
    <section id="agentProof" aria-label="Review evidence" hidden>
      <h2>${esc(kind[v.kind])} · ${esc(v.period)}</h2>
      ${math}
      <p>Source ${esc(v.source)} · Revision ${esc(v.revision)}. Coverage through ${dates.format(new Date(v.through))} as supplied by the operator.</p>
      ${demo ? "<p>The local example client found approved sources, prepared this review and retrieved it again. All records are fictional.</p>" : ""}
      ${v.facts.map(fact => `<p>${esc(fact)}</p>`).join("")}
      ${metrics.length ? `<h2>Where the figures came from</h2>${ledger(metrics.map(([name, m]) =>
        ({label: (names[name] || name.replaceAll("_", " ")) + " · " + m.authority, value: m.unit + " " + m.value})))}` : ""}
    </section>`;
}

export function agentReview({page, active, valid, commit, exit, clear, change, deadline}) {
  let timer, pending, token, checkExpiry;
  document.addEventListener("visibilitychange", () => checkExpiry?.());

  function leave() {
    pending?.abort();
    clearTimeout(timer);
    token = pending = checkExpiry = null;
    if ($("pairCode")) $("pairCode").value = "";
  }

  function bind() {
    if ($("cancelAgent")) $("cancelAgent").onclick = exit;
    const desk = document.querySelector(".desk");
    desk.onkeydown = e => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      if ($("agentSetup")?.open) {
        $("agentSetup").open = false;
        $("agentSetup").querySelector("summary").focus();
      } else if ($("agentProof") && !$("agentProof").hidden) {
        $("readAgent").click();
        $("readAgent").focus();
      } else if ($("cancelAgent")) exit();
    };
    const title = desk.querySelector("h1");
    if ($("agentReview")) {
      desk.querySelector(".caption").id = "agentContext";
      title.setAttribute("aria-describedby", "agentContext");
    }
    title.tabIndex = -1;
    title.focus({preventScroll: true});
  }

  function start(error = "", selected = "april") {
    const pairing = document.body.hasAttribute("data-pairing");
    const form = pairing ? `<div class="agentPair">
      <label>One-time code from your operator<input id="pairCode" type="password" autocomplete="off" spellcheck="false"></label>
      <button class="primary" id="pairAgent">Review imported bill →</button></div>` : "";
    page("Use an agent.", `<div id="agentStart">
      ${error ? `<p class="missing" role="alert">${esc(error)}</p>` : ""}
      ${form}${example(selected)}
      <div class="tools"><button class="${pairing ? "quiet" : "primary"}" id="runAgent">Run local example →</button>${cancel}</div>
      <small>This example uses fictional records. It never contacts a provider or a model.</small>
      ${setup()}</div>`, "Workspace", true, {
      lead: `<p>An agent can check approved bills and usage, estimate overage and flag a mismatch for you to review.</p>
        <small>${pairing ? "This session accepts one-time codes." : "Agent access is off in this session. Try a local example."}</small>`,
      foot: '<p class="privacy">Your operator chooses which sources, months and figures the agent can read. The agent gets summaries only. It can’t approve a bill, pay it or schedule checks. An external host can share results with its model.</p>',
    });
    bind();
    $("runAgent").onclick = () => request({op:"example", source:$("agentCase").value});
    if (pairing) {
      $("pairAgent").onclick = () => {
        const input = $("pairCode"), code = input.value.trim();
        input.value = "";
        if (!/^[a-f0-9]{32}$/.test(code)) {
          start("Enter the 32-character code from your operator.");
          return $("pairCode").focus();
        }
        request({op:"pair", code});
      };
      $("pairCode").onkeydown = e => { if (e.key === "Enter") $("pairAgent").click(); };
    }
    for (const button of $("agentSetup").querySelectorAll("button")) button.onclick = async () => {
      const notice = $("agentSetup").querySelector("[role=status]");
      try {
        await navigator.clipboard.writeText(button.previousElementSibling.textContent);
        notice.textContent = "Command copied.";
        button.textContent = "Copied";
      } catch {
        notice.textContent = "Select and copy the command manually.";
      }
    };
  }

  // Sending consumes the local grant immediately. Even a failed acceptance
  // requires a fresh preview. Do not let a late response replace another view.
  async function request(data, expected) {
    const demo = data.op === "example" || expected?.example;
    const source = data.source || expected?.review.source;
    page(expected ? "Checking again…" : "Checking records…",
      `<div id="agentBusy" role="status">${expected ? "Rechecking the source and review." : "Preparing a read-only preview."}</div>${cancel}`,
      demo ? "Fictional example" : "Operator review", true, {lead:""});
    bind();
    const controller = pending = new AbortController();
    try {
      const response = fetch("/connected", {
        method: "POST", headers: {"Content-Type":"application/json"},
        body: JSON.stringify(data), signal: controller.signal,
        cache: "no-store", credentials: "omit", redirect: "error",
      });
      data = null;
      const result = await response;
      if (!result.ok) throw Error();
      const reply = await result.json();
      if (pending !== controller || !valid()) return;
      const {review, example} = reply;
      if (example !== !!demo || (demo && review.source !== source) ||
          !Number.isSafeInteger(review.expires) || review.expires * 1000 <= Date.now()) throw Error();
      if (expected) {
        if (JSON.stringify(review) !== JSON.stringify(expected.review)) throw Error();
        const state = {review, example, expanded:expected.expanded};
        commit(() => display(state, true), review.expires * 1000);
      } else {
        if (!reply.token) throw Error();
        display({review, example}, false);
        token = reply.token;
      }
    } catch {
      if (pending === controller && valid()) start(demo
        ? "The example is unavailable. Run it again or check the local server."
        : "Review unavailable or expired. Check the source and request a new code.", demo ? source : undefined);
    }
  }

  function display(state, opened) {
    const {review:v, example:demo} = state;
    const scope = demo ? (v.kind === "credits" ? "North + South" : "North") : esc(v.source);
    const sum = figure(v.headline);
    const width = !/\d/.test(sum) ? " agentWords" : sum.length > 18 ? " long" : sum.length > 9 ? " wide" : "";
    const title = `<span class="amount${width}">${sum}</span> <span class="unit">${esc(v.caption)}</span>`;
    const expires = Math.min(deadline(), v.expires * 1000);
    const controls = opened
      ? '<button class="quiet" id="change">Change source</button><button class="quiet" id="clear">Clear session</button>'
      : `<button class="primary" id="acceptAgent">Open analysis →</button>${cancel}`;
    const note = !opened && active() ? "<small>Opening replaces this tab’s current analysis.</small>" : "";
    const period = dates.format(new Date(v.through));
    // Extra credits, price and daily target appear with their authority in the proof.
    const rows = v.status === "estimate" ? v.rows.filter(row =>
      !["USD per extra credit", "Daily limit to stay included", "Above allowance"].includes(row.label)) : v.rows || [];
    const text = opened ? "Analysis" : "Preview";
    const context = demo ? "Fictional example" : "Operator review";
    page(title, `<section id="agentReview" aria-label="Review">
        <div class="legend"><h2>${esc(status[v.status])}</h2><span>${scope}</span></div>
        ${rows.length ? ledger(rows) : ""}
        <p class="agentAction">${esc(v.action)}</p>${note}
        <div class="tools">${controls}</div>
      </section>`, `${text} · ${context} · Through ${period}`, true, {
      lead: `<p>${esc(v.detail)}</p>
        ${v.status === "estimate" ? "<small>Before tax. The base subscription is excluded.</small>" : ""}
        ${evidence(v, demo)}`,
      foot: `<p class="privacy">Read-only · Revision ${esc(v.revision)}. ${opened ? "No bill was approved." : "Opening checks the review again."}
        Closes on reload or by ${new Date(expires).toLocaleTimeString("en-US", {hour:"numeric",minute:"2-digit",timeZoneName:"short"})}.</p>
        ${demo ? example(v.source) : ""}`,
    });
    bind();
    const toggle = $("readAgent"), proof = $("agentProof");
    toggle.onclick = () => {
      state.expanded = proof.hidden;
      proof.hidden = !state.expanded;
      toggle.setAttribute("aria-expanded", String(state.expanded));
    };
    if (state.expanded) toggle.click();
    if (demo) $("agentCase").onchange = e => request({op:"example", source:e.target.value});
    if (opened) {
      $("change").onclick = change;
      $("clear").onclick = clear;
    } else {
      checkExpiry = () => {
        if (Date.now() < expires) return false;
        start(demo ? "Preview expired. Run the example again." : "Preview expired. Request a new code.",
          demo ? v.source : undefined);
        return true;
      };
      $("acceptAgent").onclick = () => {
        if (!checkExpiry()) request({op:"accept", token}, state);
      };
      timer = setTimeout(checkExpiry, expires - Date.now());
    }
  }

  return {start, leave};
}
