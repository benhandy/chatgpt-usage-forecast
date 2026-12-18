// A charge date identifies evidence to inspect. It says nothing about the
// volume of work, the rate charged or the cause of a change.
import { $, esc } from "/decisions/ui.js";

const short = new Intl.DateTimeFormat("en-US", {
  weekday: "short", month: "short", day: "numeric", timeZone: "UTC",
});
const day = value => short.format(new Date(value));
const magnitude = x => x.replace(/^-/, "");
const negative = x => x.startsWith("-");

// Only for ranking and presenting ratios. The server owns all bill amounts.
function units(value) {
  const [whole, fraction = ""] = magnitude(value).split(".");
  return BigInt(whole + fraction.padEnd(12, "0"));
}

export function percentage(amount, base) {
  if (base === "0") return "";
  const a = units(amount), b = units(base);
  const tenths = (2000n * a + b) / (2n * b);
  if (!tenths && a) return "&lt;0.1%";
  if (tenths === 1000n && a !== b) return a < b ? "&gt;99.9%" : "&lt;100.1%";
  return `${tenths / 10n}${tenths % 10n ? "." + tenths % 10n : ""}%`;
}

function largest(items, key) {
  return items.reduce((best, item) => !best || units(item[key]) > units(best[key]) ? item : best, null);
}

function ranking(v, m) {
  const [first, second] = v.providers;
  const name = esc(first.name);
  if (v.total === "0") return "All recorded amounts are zero.";
  if (!second) return `All recorded charges are from ${name}.`;
  const count = v.providers.filter(p => p.amount === first.amount).length;
  if (count > 1) return `${count} providers tie at ${m(first.amount)} each.`;
  if (v.change) return `${name} cost the most.`;
  return `${name} led ${esc(second.name)} by ${m(v.leadGap)}.`;
}

// Choose a verifiable next check. Never describe an unmatched alias as growth.
function finding(v, m) {
  const leader = ranking(v, m);
  if (!v.change) {
    if (v.total === "0") return { text: leader };
    const highlights = v.providers.flatMap(p => p.entries.map(e => ({ ...e, name: p.name })));
    const peak = largest(highlights, "amount");
    const tie = highlights.some(e => e !== peak && e.amount === peak.amount);
    return {
      name: peak.name, text: leader, date: peak.date, amount: peak.amount,
      note: `${esc(peak.name)} ${tie ? "tied for the largest daily total at" : "had the largest daily total at"} ${m(peak.amount)}.`,
      action: `Check ${esc(peak.name)} on ${day(peak.date)}`,
    };
  }
  const { rows, increases, decreases, delta } = v.change;
  const unmatched = rows.filter(r => r.prior === null || r.now === null);
  if (unmatched.length) {
    const name = largest(unmatched, "delta").name;
    return {
      name, text: leader,
      note: `${unmatched.length} provider name${unmatched.length === 1 ? " appears" : "s appear"} in only one file. Confirm the aliases and scope before attributing the difference.`,
      action: "Check " + esc(name), unmatched: true,
    };
  }
  if (increases === "0" && decreases === "0")
    return { text: leader, note: "Recorded provider totals did not change." };
  const down = negative(delta);
  const focus = down ? rows.at(-1) : rows[0];
  const peers = rows.filter(r => r.delta === focus.delta);
  const opposite = down ? increases : decreases;
  const name = esc(focus.name);
  const direction = down ? "fell" : "rose";
  let note = peers.length > 1
    ? `${peers.length} providers ${direction} by ${m(magnitude(focus.delta))} each.`
    : `${name} ${direction} ${m(magnitude(focus.delta))}.`;
  if (opposite !== "0") {
    const offsets = rows.filter(r => r.delta !== "0" && negative(r.delta) !== down);
    const offset = offsets.length === 1 ? esc(offsets[0].name)
      : offsets.length + peers.length === rows.length ? "The other providers"
      : `A total of ${offsets.length} providers`;
    note += ` ${offset} ${down ? "rose" : "fell"} ${m(opposite)}${offsets.length > 1 ? " combined" : ""}.`;
  }
  const matches = focus.pairs.filter(p => p.delta !== "0" && negative(p.delta) === down);
  const pair = largest(matches, "delta");
  return {
    name: focus.name, text: leader, note, date: pair?.date,
    action: pair ? `Check ${name} on ${day(pair.date)}` : `Inspect ${name}’s charges`,
  };
}

function daily(p, label, m) {
  if (!p) return `<p>${label} · No entry under this name. Check the export and spelling.</p>`;
  const rows = p.entries.map(e => `<div class="entry">
    <span>${day(e.date)}, ${e.date.slice(0, 4)}${e.count > 1 ? " · " + e.count + " rows" : ""}</span>
    <span>${m(e.amount)}</span></div>`);
  if (p.omitted) rows.push(`<div class="entry"><span>${p.omitted} other days combined</span><span>${m(p.rest)}</span></div>`);
  return `<p>${label} · ${p.omitted ? "Eight largest daily totals" : "Daily totals"} · UTC</p>${rows.join("")}`;
}

function detail(v, row, m, signed) {
  const match = file => file.providers.find(p => p.name === row.name);
  const now = match(v);
  const prior = v.earlier && match(v.earlier);
  const share = now && percentage(now.amount, v.total);
  const shareNote = share ? `<strong>${share} of current recorded charges</strong>` : "";
  const label = esc(row.name);
  let html = daily(now, label, m);
  let check = v.gaps ? "Incomplete period. These amounts cover recorded days only."
    : "Match the daily totals to the statement before acting.";
  if (v.change) {
    const absent = !prior || !now;
    const pairs = row.pairs;
    check = absent ? "The signed amount explains the ledger difference only. Confirm the alias and export scope."
      : "Check usage and rates separately. Charges alone cannot establish the cause.";
    if (pairs.length && !now.omitted && !prior.omitted &&
        pairs.length === now.entries.length && pairs.length === prior.entries.length) {
      html = `<p>Daily totals · Same weekday · UTC</p>` + pairs.map(pair => `<div class="matched">
        <div><span>${day(pair.earlier)}, ${pair.earlier.slice(0, 4)}</span><span>${m(pair.prior)}</span></div>
        <div><span>${day(pair.date)}, ${pair.date.slice(0, 4)}</span><span>${m(pair.now)}</span></div>
        <b>${signed(pair.delta)}</b></div>`).join("");
    } else {
      html = daily(prior, "Earlier", m) + daily(now, "Current", m);
      if (pairs.length) html += "<p>Matched days only · UTC</p>" + pairs.map(pair =>
        `<div class="entry"><span>${pair.earlier} → ${pair.date}</span><span>${signed(pair.delta)}</span></div>`).join("");
      if (!absent) html += "<p>Only dates shown in both files at matching weekday positions can be paired. Unlisted dates are unknown.</p>";
    }
  }
  return `${shareNote}${html}<p>${check}</p><button type="button" class="quiet" data-close>Close details ↑</button>`;
}

function ledger(v, list, m, signed) {
  const paired = !!v.change;
  const labels = paired ? ["Earlier", "Current", "Change"] : ["Share", "Recorded"];
  const money = x => x == null ? "Absent" : m(x);
  // State a three-letter currency once in the heading. Keep it with each
  // value in the accessible name so amounts line up at narrow widths.
  const code = v.currency === "USD" ? "" : v.currency;
  const compact = text => code ? text.replace(code + " ", "") : text;
  const cells = values => values.map((text, i) =>
    `<span><i>${labels[i]} ${code && text.includes(code) ? code + " " : ""}</i>${compact(text)}</span>`).join("");
  const amounts = row => paired
    ? [money(row.prior), money(row.now), signed(row.delta)]
    : [percentage(row.amount, v.total) || "—", m(row.amount)];
  const totals = paired ? [m(v.earlier.total), m(v.total), signed(v.change.delta)]
    : [v.total === "0" ? "—" : "", m(v.total)];
  const width = Math.max(...[...list.flatMap(amounts), ...totals].map(x => compact(x).length));
  const layout = width > 10 ? " lengthy" : width > (paired ? 7 : 9) ? " compact" : "";
  const entries = list.map((row, i) => `<div class="provider">
    <button type="button" class="columns" id="provider${i}" aria-expanded="false" aria-controls="dates${i}">
      <span><bdi>${esc(row.name)}</bdi></span>${cells(amounts(row))}
    </button><div class="daily" id="dates${i}" hidden></div></div>`);
  const visible = paired ? 6 : 4;
  return `<section class="ledger${paired ? " paired" : ""}${layout}" aria-label="Provider totals">
    <div class="columns labels"><h2>Provider${code ? " · " + code : ""}</h2>${labels.map(s => `<span>${s}</span>`).join("")}</div>
    ${entries.slice(0, visible).join("")}
    ${entries.length > visible ? `<button id="more" class="quiet" aria-controls="remaining" aria-expanded="false">Show ${entries.length - visible} more</button>
      <div id="remaining" hidden>${entries.slice(visible).join("")}</div>` : ""}
    <div class="columns sum"><strong>${v.gaps ? "Partial total" : "Total"}</strong>${cells(totals)}</div>
    ${paired && list.some(r => r.prior === null || r.now === null) ? "<small>Absent means no matching name. The change column includes the amount recorded in just one export.</small>" : ""}
    </section>`;
}

// An opt-in plain-text handoff. Generate it from the active finding, never
// from the DOM, the input filename or an unconfirmed reference.
function handoff(v, target, missing, m, includeName) {
  const period = bill => bill.start + " to " + bill.end;
  const lines = [`${period(v)} · ${v.currency} · ${m(v.total)} recorded.`];
  if (v.budget != null) lines.push(`Budget ${m(v.budget)}.`);
  if (missing) {
    lines.push(`Incomplete period. Can you confirm activity or supply records for ${missing}? The final total is unknown.`);
  } else if (v.change) {
    const { delta, increases, decreases, rows, weekdayShift } = v.change;
    const net = delta === "0" ? "Unchanged" : (negative(delta) ? "Down " : "Up ") + m(magnitude(delta));
    lines.push(`${net} from ${m(v.earlier.total)} (${period(v.earlier)}). Positive movements ${m(increases)}, negative movements ${m(decreases)}.`);
    if (weekdayShift) lines.push("Starting weekdays differ.");
    const row = rows.find(r => r.name === target.name);
    if (target.unmatched) {
      const which = row.now == null ? "earlier" : "current";
      const label = includeName ? row.name : "One provider name";
      lines.push(`${label} appears only in the ${which} file (${m(magnitude(row.delta))}). Can you verify aliases and scope before we infer any change?`);
    } else if (row) {
      const label = includeName ? row.name : "One provider";
      const pair = row.pairs.find(p => p.date === target.date);
      lines.push(`${label} ${negative(row.delta) ? "fell" : "rose"} ${m(magnitude(row.delta))}.`);
      if (pair) lines.push(`${pair.date} · ${m(pair.now)} vs ${m(pair.prior)} on ${pair.earlier}.`);
      lines.push("Can you check usage and rates separately? The charges alone do not establish the cause.");
    } else lines.push("Provider totals are unchanged. No action indicated by these amounts alone.");
  } else if (target.name) {
    const label = includeName ? target.name : "one provider";
    lines.push(`Can you check ${m(target.amount)} for ${label} on ${target.date} against the statement? We have no earlier period to establish a trend.`);
  } else lines.push("All recorded amounts are zero. Check export coverage before assuming no usage.");
  return lines.join(" ");
}

function bindNote(v, target, missing, m) {
  const panel = $("ownerNote");
  if (!panel) return;
  const field = $("noteText"), opt = $("includeAlias"), status = $("copyStatus");
  function preview() {
    status.textContent = "";
    field.value = handoff(v, target, missing, m, !!opt?.checked);
  }
  if (opt) opt.onchange = preview;
  panel.ontoggle = () => {
    if (panel.open) preview();
    else {
      if (opt) opt.checked = false;
      field.value = "";
    }
  };
  $("copyNote").onclick = async () => {
    const text = field.value;
    try {
      await navigator.clipboard.writeText(text);
      if (field.value === text) status.textContent = "Copied.";
    } catch {
      if (!panel.isConnected || !panel.open || field.value !== text) return;
      field.focus();
      field.select();
      status.textContent = "Select Copy on your device.";
    }
  };
}


export function investigation(v, m, dates) {
  const signed = x => (x === "0" ? "" : negative(x) ? "−" : "+") + m(magnitude(x));
  const list = v.change ? v.change.rows : v.providers;
  const target = v.gaps ? {} : finding(v, m);
  const i = list.findIndex(p => p.name === target.name);
  const ranges = v.gaps?.ranges.map(([start, end]) => dates.formatRange(new Date(start), new Date(end)));
  const missing = ranges && ranges.join(" · ") + (v.gaps.count > ranges.length ?
    ` and ${v.gaps.count - ranges.length} more gaps` : "");
  let lead = missing ? `<p class="dateCheck">Request the records for <strong>${missing}</strong> or confirm no activity on those dates.</p>`
    : `<p class="finding">${target.text}</p>${target.note ? `<p class="movement">${target.note}</p>` : ""}`;
  let proof = "", caption = "";
  if (missing && v.providers[1]?.amount === v.providers[0].amount)
    lead += `<small>Among the recorded charges, ${v.providers.filter(p => p.amount === v.providers[0].amount).length} providers tie for the lead.</small>`;
  if (v.change) {
    const { delta, increases, decreases, weekdayShift } = v.change;
    const span = dates.formatRange(new Date(v.earlier.start), new Date(v.earlier.end));
    caption = delta === "0" ? "unchanged" : `${negative(delta) ? "down" : "up"} ${m(magnitude(delta))}`;
    lead = `<p class="prior">From ${m(v.earlier.total)} · ${span}</p>` + lead;
    const relative = v.earlier.total === "0" || delta === "0" ? "" :
      ` (${percentage(delta, v.earlier.total)} ${negative(delta) ? "below" : "above"} the earlier total)`;
    proof = `<p>Earlier total + increases − decreases</p>
      <p class="equation">${m(v.earlier.total)} + ${m(increases)} − ${m(decreases)} = <b>${m(v.total)}</b></p>
      <p>Net change ${signed(delta)}${relative}. Both files were confirmed to cover the same billing scope. Check the statements for completeness.</p>`;
    if (weekdayShift) lead += "<small>Different starting weekdays. Compare period totals only.</small>";
  }
  if (target.action) lead += `<button class="quiet inspect" id="inspect" aria-controls="dates${i}">${target.action} →</button>`;
  const note = `<details id="ownerNote"><summary>Prepare a note for the budget owner</summary>
    <label for="noteText">Preview · Nothing is sent</label>
    <textarea id="noteText" rows="7" readonly autocomplete="off" spellcheck="false"></textarea>
    ${target.name ? '<label><input type="checkbox" id="includeAlias"> Include the provider name</label>' : ""}
    <button type="button" class="quiet" id="copyNote">Copy note</button>
    <span id="copyStatus" role="status"></span></details>`;
  return { lead, caption, proof, note, statement: ledger(v, list, m, signed), bind() {
    bindNote(v, target, missing, m);
    const more = $("more");
    const buttons = Array.from(document.querySelectorAll(".provider button.columns"));
    function show(index, origin, scroll) {
      const button = buttons[index];
      if (button.closest("[hidden]") && more) more.click();
      const box = $("dates" + index);
      const previous = window.scrollY;
      const close = () => {
        button.setAttribute("aria-expanded", "false");
        box.hidden = true;
        box.replaceChildren();
        origin.focus({ preventScroll: true });
        if (origin !== button) window.scrollTo(0, previous);
        else button.scrollIntoView({ block: "nearest" });
      };
      button.setAttribute("aria-expanded", "true");
      box.innerHTML = detail(v, list[index], m, signed);
      box.hidden = false;
      box.querySelector("[data-close]").onclick = close;
      button.parentElement.onkeydown = event => {
        if (event.key === "Escape" && !box.hidden) close();
      };
      if (scroll) {
        button.focus({ preventScroll: true });
        button.parentElement.scrollIntoView({ block: "nearest" });
      }
    }
    buttons.forEach((button, index) => {
      button.onclick = () => {
        const close = $("dates" + index).querySelector("[data-close]");
        if (close) close.click();
        else show(index, button, true);
      };
    });
    if ($("inspect")) $("inspect").onclick = () => show(i, $("inspect"), true);
  }};
}
