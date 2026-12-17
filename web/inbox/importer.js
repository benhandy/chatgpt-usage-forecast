import { $, esc, modal, close } from "/decisions/ui.js";
import { api, rows, currency, when } from "./common.js";
export function importer(c, init) {
  const v = c?.v;
  modal(
    "Source evidence",
    `${v ? `<div class="kicker">${when(v)}</div><p>${esc(v.source)} · revision ${v.revision} · recorded ${v.recorded}</p>` : ""}
 <p>Use only de-identified spend-1 JSON or an opportunity scenario. No message content, emails, keys or headers. The file is checked on this machine. This selection expires after one hour or on reload. Local approvals and reviews persist.</p>
 <label class="selectrow">Choose local evidence<input type="file" id="baseFile" accept=".json,application/json"></label>
 <div id="preflight" aria-live="polite"></div>
 ${c?.upload ? '<button id="original">Return to original source</button>' : ""}
 <p class="muted">Selecting a new source clears this page’s plan and comparisons. For an adjacent invoice use Check the next bill.</p>`,
  );
  const file = $("baseFile"),
    container = $("preflight"),
    dialog = document.querySelector("dialog");
  let token;
  const discard = () => {
    if (token) api({ op: "forget", upload: token }).catch(() => {});
    token = null;
  };
  dialog.addEventListener("close", discard, { once: true });
  if ($("original"))
    $("original").onclick = async () => {
      await init();
      close();
    };
  file.onchange = async () => {
    discard();
    const f = file.files[0];
    container.textContent = "";
    if (!f) return;
    file.disabled = true;
    try {
      if (f.size > 16000000) throw Error();
      const pre = await api({
        op: "preflight",
        raw: new TextDecoder("utf-8", { fatal: true }).decode(
          await f.arrayBuffer(),
        ),
      });
      token = pre.upload;
      if (!container.isConnected || !dialog.open) return discard();
      const m = currency(pre.currency);
      container.innerHTML = `<h3>Check before opening</h3><p>${esc(pre.currency)} · Service spend · recorded ${esc(pre.recorded)} · revision ${pre.revision}</p>${rows({ "Period (end exclusive)": pre.start + " to " + pre.end, "Service charges": m(pre.amount), "With owner": m(pre.owned), Coverage: pre.coverage.represented + " / " + pre.coverage.days + " days", Unallocated: pre.totals.unallocated, "Statement difference": pre.totals.statement_delta, "Eligible records": pre.eligible + " / " + pre.records })}
 <p>${pre.stale ? "Stale evidence. " : ""}${pre.eligible ? "Only supported changes can be rehearsed." : "Exploration only. Check coverage, terms, quality and statement totals."}</p>
 <button id="useFile" class="primary">Open validated source</button>`;
      $("useFile").onclick = async (e) => {
        e.target.disabled = true;
        const key = token;
        token = null;
        try {
          await init(key);
          close();
        } catch {
          token = key;
          throw Error();
        }
      };
    } catch {
      container.textContent =
        "File rejected. Check JSON schema, 16 MB size, dates and identifiers. The previous source remains open.";
    } finally {
      file.disabled = false;
    }
  };
}
