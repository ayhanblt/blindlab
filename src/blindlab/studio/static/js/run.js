// Çalıştır ve İzle: ayarlar ve başlat / durdur, toplamlar, canlı matris, seçili koşunun özeti.
import { get, post } from "./api.js";
import { h, notice, show } from "./dom.js";
import { hasUnsavedDraft } from "./drafts.js";
import { checkField, pickButtons } from "./fields.js";
import { matrix, sameRun, undone } from "./matrix.js";
import { pilotCard } from "./pilot.js";
import { stateBadge, stateNote, statusStrip, totalsList } from "./progress.js";
import { runDetail } from "./run-detail.js";

const POLL = 1000;

export async function runScreen({ page, key, about, signal }) {
  const address = `experiments/${key}/run`;
  const state = h("span");
  const actions = h("div", { class: "actions" });
  const after = h("div");
  const before = h("div");
  const totals = h("div");
  const board = h("section", { class: "card board" });
  const detail = h("section", { class: "card detail", "aria-live": "polite", hidden: true });
  const strip = h("aside", { class: "strip", "aria-label": "Süren iş", hidden: true });
  let status = await get(address);
  const options = { auto_wait: status.session?.auto_wait ?? false, parallel: status.session?.parallel ?? 1 };
  let selected = null;
  let drawn = "";
  let shown = "";
  let timer;
  if (signal.aborted) return;
  signal.addEventListener("abort", () => clearTimeout(timer));

  async function refresh() {
    clearTimeout(timer);
    try {
      status = await get(address);
      if (signal.aborted) return;
      render();
    } catch (error) {
      if (signal.aborted) return;
      show(before, notice(error.message, "problem"));
      timer = setTimeout(refresh, POLL * 3);
    }
  }

  async function act(name, button) {
    button.disabled = true;
    try {
      await post(`${address}/${name}`, name === "start" ? options : {});
      if (name === "start") { // asıl deney başlayınca pilot kartı matrisi aşağı itmesin
        pilot.hidden = true;
        mark();
      }
      shown = ""; // durum aynı kalsa da basılan düğme yeniden açılsın
      await refresh();
    } catch (error) {
      show(before, notice(error.message, "problem"));
      button.disabled = false;
    }
  }

  function select(run) {
    selected = selected && sameRun(run, selected) ? null : run; // ikinci tıklama özeti kapatır
    drawn = "";
    render();
  }

  function render() {
    const { session } = status;
    const steps = !session || session.auditing || session.pause ? [] : session.steps.filter(({ arms }) => arms.length === 1);
    const runs = status.runs.map((run) =>
      steps.some((step) => sameRun(run, { ...step, arm: step.arms[0] })) ? { ...run, state: "running" } : run);
    drawControls();
    show(totals, totalsList(session, status.totals));
    strip.hidden = !session?.active;
    if (session?.active) show(strip, statusStrip(session));
    show(before, !session?.active && [
      hasUnsavedDraft(key) && notice("Deney Kur ekranında kaydedilmemiş değişikliğin var. Çalıştırınca kayıtlı hali kullanılır."),
      ...status.warnings.map((line) => notice(line)),
    ]);
    const now = JSON.stringify([runs, selected, status.arms]);
    if (now !== drawn) { // değişmeyen matris yeniden çizilmez, klavye odağı yerinde kalır
      drawn = now;
      const focused = board.contains(document.activeElement) && document.activeElement.dataset.run;
      show(board, matrix({ ...status, runs }, about.marks, selected, select));
      if (focused) board.querySelector(`[data-run="${CSS.escape(focused)}"]`)?.focus();
      runDetail(detail, address, runs.find((run) => selected && sameRun(run, selected)), about.marks, signal);
    }
    if (session?.active) timer = setTimeout(refresh, POLL);
  }

  // Yalnızca değişince yeniden çizilir, yoksa düğmedeki klavye odağı her saniye kaybolurdu.
  function drawControls() {
    const { session, runs, parallel } = status;
    const now = JSON.stringify([session?.active, session?.state, session?.message, runs.map((run) => run.state)]);
    if (now === shown) return;
    shown = now;
    const kept = actions.contains(document.activeElement);
    const view = summary(status);
    show(state, session && stateBadge(session));
    show(actions, !session?.active && settings(parallel, options), pilotToggle, buttons(view, session, act, key));
    show(after, view.text && h("p", { class: "hint" }, view.text), session?.message && notice(session.message, "problem"));
    if (kept && !actions.contains(document.activeElement)) actions.querySelector(".main")?.focus();
  }

  const pilotToggle = h("button", { type: "button", "aria-controls": "pilot", onclick: () => { pilot.hidden = !pilot.hidden; mark(); } }, "V0 pilotu");
  const mark = () => pilotToggle.setAttribute("aria-expanded", String(!pilot.hidden));
  const pilot = pilotCard({ key, about, signal, toggled: mark, open: !status.runs.some((run) => run.state !== "waiting") });
  mark();
  show(page,
    h("section", { class: "card controls" },
      h("header", {}, h("h1", {}, status.name, state)), factList(status.facts), actions, after),
    before, pilot, totals, h("div", { class: "watch" }, board, detail), strip);
  render();
}

// Uzun açıklaması olan etiket basınca açılır (ör. hakemin adı ve kaç kez çağrılacağı).
const factList = (facts) => h("ul", { class: "sizes" }, facts.map(({ text, detail }) =>
  h("li", {}, detail ? h("details", {}, h("summary", {}, text), h("p", {}, detail)) : text)));

function summary({ session, runs }) {
  const waiting = runs.filter(undone).length;
  const started = runs.some(({ state }) => state !== "waiting");
  // Koşular bittikten sonra hakemde de durmuş olabilir.
  const unfinished = waiting > 0 || (started && ["failed", "stopped"].includes(session?.state));
  const left = waiting ? `${waiting} koşu bekliyor.` : "Bütün koşular yapılmış.";
  const note = session && stateNote(session);
  const text = session?.active ? note ?? "" : `${note ?? left} Biten ve ayarı değişmeyen koşular yeniden yapılmaz.`;
  return { started, unfinished, text };
}

function buttons({ started, unfinished }, session, act, key) {
  if (session?.active) {
    const stop = h("button", { type: "button", class: "stop main", disabled: session.state === "stopping", onclick: () => act("stop", stop) }, "Durdur");
    return stop;
  }
  const start = h("button", { type: "button", class: unfinished ? "primary main" : "main", onclick: () => act("start", start) }, unfinished && started ? "Devam et" : "Çalıştır");
  return [start, started && h("a", { class: unfinished ? "button" : "button primary", href: `#/${key}/sonuc` }, "Sonuçları aç")];
}

// Seçimin etkisi seçilince söylenir.
function settings(parallel, options) {
  const hint = h("p", { class: "hint" });
  const explain = () => {
    hint.textContent = [
      options.parallel > 1 && `${parallel.advice} Hakem ve Jev her zaman sırayla çalışır.`,
      options.auto_wait && "Kota dolunca deney durmaz, yenilenince aynı koşu baştan yapılır. Haftalık kota günlerce bekletebilir.",
    ].filter(Boolean).join(" ");
  };
  explain();
  return [
    h("div", { class: "choice" }, h("span", {}, "Aynı anda koşu"),
      pickButtons("Aynı anda koşu", parallel.choices, options.parallel, (count) => { options.parallel = count; explain(); })),
    checkField("Kota dolunca bekle", options, "auto_wait", explain),
    hint,
  ];
}
