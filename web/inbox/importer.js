import { $, esc, modal, close } from "/decisions/ui.js";
import { api, rows, currency, when, n } from "./common.js";

// Preflight is the only request with public, field-safe rejection guidance.
// Other HTTP failures, browser exceptions and filenames stay out of the page.
export async function check(file, detectInvoice = false) {
  if (!file.size)
    return {
      hint: "The file is empty. Choose a complete spend-1 JSON document.",
    };
  if (file.size > 16000000)
    return { hint: "The file exceeds 16 MB. Use at most 16,000,000 bytes." };
  const bytes = await file.arrayBuffer();
  let raw;
  try {
    raw = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return {
      hint: "The text encoding is invalid. Save the JSON file as UTF-8.",
    };
  }
  // A hint for navigation only. The server validates the file with its receipt.
  if (detectInvoice) {
    try {
      if (["follow-1","follow-2"].includes(JSON.parse(raw)?.schema)) return {invoice:file};
    } catch { /* Let the normal preflight provide the failure message. */ }
  }
  // The server's one-hour clock starts at preflight, never at confirmation.
  const deadline = Date.now() + 3600_000;
  const response = await fetch("/opportunities", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ op: "preflight", raw }),
  });
  if (response.status === 413)
    return {
      hint: "The encoded upload is too large. Remove extra whitespace and try again.",
    };
  if (response.status === 400) {
    const { hint } = await response.json();
    return {
      hint:
        hint ||
        "Check the file format against the spend-1 or opportunity scenario template.",
    };
  }
  if (!response.ok) throw Error();
  return { ...(await response.json()), deadline };
}

export function preview(pre) {
  const m = currency(pre.currency),
    delta = pre.totals.statement_delta,
    notes = [];
  if (pre.stale)
    notes.push(
      "Stale evidence. Recommendations need a period closed and recorded within seven days of today.",
    );
  if (delta == null)
    notes.push(
      "No statement supplied. Include its service total to verify charges.",
    );
  else if (delta !== "0")
    notes.push(
      "Charges differ from the statement. Reconcile the difference before modeling changes.",
    );
  if (pre.currency !== "USD")
    notes.push(
      "Only USD contracts support price comparisons. You can still inspect charges.",
    );
  if (pre.coverage.represented < pre.coverage.days)
    notes.push(
      "Some days have no records. Check for missing exports before interpreting totals.",
    );
  if (!pre.eligible && !notes.length)
    notes.push(
      "No supported reduction at the supplied rollout limits. Check other percentages in the analysis.",
    );
  const h = pre.highlights;
  const finding = h?.largest.length && !notes.length ?
    `<p><b>${h.largest.map(esc).join(" and ")}${h.tied>2?" and "+n(h.tied-2)+" others":""}</b>
    ${h.tied>1?"tied for the largest workflow":"led workflow costs"} at ${m(h.amount)}${h.tied>1?" each":""}.
    ${pre.budget == null ? "Compare ways to lower the first bill." :
      pre.amount > pre.budget ? `You’re ${m(pre.amount - pre.budget)} over budget. See which changes could close the gap.` :
      "The recorded bill fits your budget."}</p>` : "";
  return `<h3 tabindex="-1">Preview · ${m(pre.amount)} recorded</h3>
    ${finding}
    <p>${esc(pre.currency)} · Recorded ${esc(pre.recorded)} · Revision ${n(pre.revision)}</p>
    ${notes.length ? `<div class="notice"><strong>${pre.eligible ? "Check the evidence" : "Exploration only"}</strong>${notes.map((note) => `<p>${note}</p>`).join("")}</div>` : ""}
    ${rows({
      "Period (end exclusive)": pre.start + " to " + pre.end,
      Budget: pre.budget == null ? "Not supplied" : m(pre.budget),
      "Statement less charges":
        delta == null ? "No statement" : pre.currency + " " + delta,
      "Lower cost at supplied limits": n(pre.eligible) + " / " + n(pre.records),
    })}
    <details><summary>Coverage and ownership</summary>
    ${rows({
      Coverage: pre.coverage.represented + " / " + pre.coverage.days + " days",
      "Charges with an owner": m(pre.owned),
      "Records without an owner": n(pre.missing_owner),
      "Unallocated charges": pre.currency + " " + pre.totals.unallocated,
    })}</details>
    <button id="useFile" class="primary">View spending analysis</button>`;
}

export function importer(c, init, change, clear, originalSource) {
  const v = c?.v;
  modal(
    "Source evidence",
    `<div id="sourceGuide">${v ? `<div class="kicker">${when(v)}</div><p>${esc(v.source)} · revision ${v.revision} · recorded ${v.recorded}</p>` : ""}
    <p id="fileGuide">Choose de-identified spend-1 JSON or an opportunity scenario up to 16 MB. Exclude messages, emails, keys and headers.</p>
    <p>Checks run locally. Your plan and comparisons stay in place until you open a new source.</p></div>
    <input hidden type="file" id="baseFile" accept=".json,application/json">
    <button id="pickFile" aria-describedby="fileGuide">Choose local evidence</button>
    <div id="preflight" aria-live="polite"></div>
    <p><button id="replaceSource">Use a CSV or enter totals</button>
    ${c?.upload ? '<button id="clearSource">Clear session</button>' : '<a href="/workspace">Empty Workspace</a>'}</p>
    ${c?.upload && originalSource ? '<button id="original">Close file and return to original source</button>' : ""}
    ${v && !v.simulated ? '<p><a href="/demo" target="_blank" rel="noopener">Try the fictional example in a new tab ↗</a></p>' : ""}
    <p class="muted">Reopen your file after an hour or a page reload. Local approvals and reviews persist. For an invoice, use Check the next bill.</p>`,
  );
  const file = $("baseFile"),
    pick = $("pickFile"),
    guide = $("sourceGuide"),
    original = $("original"),
    container = $("preflight"),
    dialog = document.querySelector("dialog");
  $("replaceSource").onclick = change;
  if ($("clearSource")) $("clearSource").onclick = clear;
  let token, timer;
  const discard = () => {
    clearTimeout(timer);
    if (token) api({ op: "forget", upload: token }).catch(() => {});
    token = null;
  };
  const busy = (value) => {
    pick.disabled = value;
    if (original) original.disabled = value;
  };
  const fail = (title, hint) => {
    guide.hidden = false;
    container.innerHTML = `<div class="notice"><strong>${esc(title)}</strong>
      <p>${esc(hint)}</p>${v ? "The previous source remains open. " : ""}Choose a file to try again.</div>`;
  };
  const open = async (key, deadline) => {
    discard();
    busy(true);
    container.textContent = "Opening source…";
    try {
      await init(key, () => dialog.open && container.isConnected, deadline);
      close();
    } catch {
      if (key) api({ op: "forget", upload: key }).catch(() => {});
      fail(
        "Could not open the source",
        key
          ? "The preview may have expired. Select the file again to refresh the checks."
          : "Check that the original source is still available on this machine.",
      );
      busy(false);
      pick.focus();
    }
  };
  dialog.addEventListener("close", discard, { once: true });
  if (original) original.onclick = () => open();
  pick.onclick = () => file.click();
  file.onchange = async () => {
    const f = file.files[0];
    if (!f) return;
    file.value = "";
    discard();
    busy(true);
    container.textContent = "Checking local evidence…";
    try {
      const pre = await check(f);
      if (pre.hint) return fail("File rejected", pre.hint);
      token = pre.upload;
      if (!container.isConnected || !dialog.open) return discard();
      timer = setTimeout(() => {
        discard();
        fail("Preview expired", "Reopen your file.");
      }, pre.deadline - Date.now());
      container.innerHTML = preview(pre);
      guide.hidden = true;
      dialog.scrollTop = 0;
      $("useFile").onclick = () => {
        const key = token;
        token = null;
        open(key, pre.deadline);
      };
    } catch {
      discard();
      fail(
        "Could not check the file",
        "Check file access and confirm the local dashboard is running.",
      );
    } finally {
      busy(false);
      if (container.isConnected && dialog.open) {
        if (token) container.querySelector("h3").focus({ preventScroll: true });
        else pick.focus();
      }
    }
  };
}
