// Çalıştır ve İzle: tek başlat / durdur düğmesi, canlı matris ve seçili koşunun özeti.
import { get, post } from "./api.js";
import { h, heading, notice, show } from "./dom.js";
import { hasUnsavedDraft } from "./drafts.js";
import { matrix, sameRun } from "./matrix.js";
import { runDetail } from "./run-detail.js";

const POLL = 1000;
const STATES = {
  preparing: "Hazırlanıyor. İmaj ilk kullanımda indirilir, bu biraz sürebilir.",
  running: "Çalışıyor",
  stopping: "Durduruluyor",
  stopped: "Durduruldu. Kaldığı yerden devam edebilirsin.",
  done: "Bitti",
  failed: "Durdu",
};

export async function runScreen({ page, key, about, signal }) {
  const address = `experiments/${key}/run`;
  const controls = h("section", { class: "card controls" });
  const before = h("div");
  const board = h("section", { class: "card" });
  const detail = h("section", { class: "card detail", "aria-live": "polite" });
  let status = await get(address);
  let selected = null;
  let drawn = "";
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
      await post(`${address}/${name}`);
      await refresh();
    } catch (error) {
      show(before, notice(error.message, "problem"));
      button.disabled = false;
    }
  }

  function select(run) {
    selected = run;
    drawn = "";
    render();
  }

  function render() {
    const { session } = status;
    const step = session?.step;
    const runs = status.runs.map((run) =>
      step?.arms.length === 1 && !session.auditing && sameRun(run, { ...step, arm: step.arms[0] }) ? { ...run, state: "running" } : run);
    show(controls, bar(status, act, key));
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

  show(page, heading(status.name, status.plan.map((line) => h("p", {}, line))), before, controls,
    h("div", { class: "watch" }, board, detail));
  render();
}

function bar({ session, runs, totals }, act, key) {
  const active = session?.active;
  const waiting = runs.filter(({ state }) => state === "waiting").length;
  const resumed = waiting > 0 && waiting < runs.length;
  const button = active
    ? h("button", { type: "button", class: "stop", disabled: session.state === "stopping", onclick: () => act("stop", button) }, "Durdur")
    : h("button", { type: "button", class: waiting && "primary", onclick: () => act("start", button) }, resumed ? "Devam et" : "Çalıştır");
  return [
    h("div", { class: "lead" }, button, h("div", {},
      h("p", { class: "state", role: "status" }, stateText(session, waiting)),
      session?.active && session.step && h("p", { class: "hint" }, stepText(session)),
      !active && h("p", { class: "hint" }, "Biten ve ayarı değişmeyen koşular yeniden yapılmaz."))),
    session?.message && notice(session.message, "problem"),
    h("dl", { class: "totals" },
      session && fact("Süre", clock(session.seconds)),
      totals.map(([name, value]) => fact(name, value))),
    !active && waiting < runs.length && h("a", { class: waiting ? "button" : "button primary", href: `#/${key}/sonuc` }, "Sonuçları aç"),
  ];
}

const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", { class: /^[$\d][\d./]*( dk \d+)?( sn)?$/.test(value) && "number" }, value));

function stateText(session, waiting) {
  if (session) return STATES[session.state];
  return waiting ? `${waiting} koşu bekliyor` : "Bütün koşular yapılmış";
}

function stepText({ step, judged, audited, auditing }) {
  if (auditing) {
    const count = audited ? ` (${audited[0]}/${audited[1]} teslim bitti)` : "";
    return `Jev: ${step.task} / ${step.arms[0]} / ${step.repeat}. tekrar${count}`;
  }
  if (step.arms.length === 1) return `${step.task} / ${step.arms[0]} / ${step.repeat}. tekrar`;
  const count = judged ? ` (${judged[0]}/${judged[1]} kıyas bitti)` : "";
  return `Hakem: ${step.task} / ${step.repeat}. tekrar / ${step.arms.join(" - ")}${count}`;
}

function clock(seconds) {
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes} dk ${seconds % 60} sn` : `${seconds} sn`;
}
