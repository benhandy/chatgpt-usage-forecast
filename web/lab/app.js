import { $, post, close } from "./common.js";
import { blind } from "./blind.js";
import { year } from "./year.js";
import { display, pins } from "./case.js";
import { study } from "./study.js";

let serial = 0,
  data;
function error(e) {
  const field = $(document.querySelector("dialog").open ? "problem" : "error");
  field.hidden = false;
  field.textContent = e.message || "Unable to open this report.";
}
window.addEventListener("unhandledrejection", (e) => error(e.reason));
$("close").onclick = close;
async function render() {
  const id = ++serial;
  const active = () => id === serial;
  const [name, query] = location.hash.slice(1).split("?");
  const page = name || "year";
  const params = new URLSearchParams(query);
  const seed = Number(params.get("seed") || 2);
  if (page === "main") {
    $("main").focus();
    return;
  }
  close();
  $("error").hidden = true;
  $("tools").inert = false;
  $("tools").replaceChildren();
  $("main").innerHTML = '<p role="status">Opening report…</p>';
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  if (!["blind", "reveal"].includes(page) && (!data || data.seed !== seed)) {
    const result = await post("year", { seed });
    if (!active()) return;
    data = result;
  }
  if (page === "blind") {
    const r = await post("begin");
    if (active())
      blind(r, (revealed) => {
        location.hash = "reveal?token=" + revealed.token;
      });
  } else if (page === "reveal") {
    const request = { token: params.get("token") };
    const r = await post("reopen", request);
    if (active()) display(r, request, data);
  } else if (page === "case") {
    const request = {
      seed,
      company: +params.get("company"),
      month: +params.get("month"),
    };
    const r = await post("case", request);
    if (active()) display(r, request, data);
  } else if (page === "compare") {
    await pins(data, active);
  } else if (page === "study") {
    const s = await post("study");
    if (active()) study(s, data);
  } else year(data, params);
  if (active()) {
    $("main").focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}
function navigate() {
  const pending = render();
  const generation = serial;
  pending.catch((e) => {
    if (generation !== serial) return;
    $("main").innerHTML =
      '<h1>Unable to open this report.</h1><a href="#year">Return to the demo year →</a>';
    error(e);
  });
}
window.onhashchange = navigate;
navigate();
