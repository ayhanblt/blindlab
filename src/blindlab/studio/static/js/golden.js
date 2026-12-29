// Altın çözümle doğrula: kayıtlı gizli testler doğru çözümü geçiriyor, başlangıç halini geçirmiyor mu?
import { get, post } from "./api.js";
import { clock, h, notice, show } from "./dom.js";
import { badge } from "./matrix.js";
import { taskFiles } from "./task-files.js";

const POLL = 1000;
const LABELS = { passed: "Geçti", task: "Kaldı", infra: "Karar veremedi" };

export function goldenCheck({ key, about, signal }, task, limit) {
  if (!task.tests.custom && !task.tests.items.length) return null;
  const address = `experiments/${key}/golden`;
  const content = h("div", { "aria-live": "polite" });
  const node = h("div", { class: "golden" }, h("h3", {}, "Altın çözümle doğrula"),
    taskFiles(key, task, "solution", limit, () => refresh()), content);
  let timer;
  signal.addEventListener("abort", () => clearTimeout(timer));

  async function refresh(problem) {
    clearTimeout(timer);
    try {
      const { check } = await get(`${address}?${new URLSearchParams({ task: task.id })}`);
      if (signal.aborted) return;
      render(check, problem);
      // Kaydedince form yeniden çizilir, eski parça sormayı bırakır.
      if (check?.active) timer = setTimeout(() => node.isConnected && refresh(), POLL);
    } catch (error) {
      if (!signal.aborted) show(content, notice(error.message, "problem"));
    }
  }

  async function act(name, button) {
    button.disabled = true;
    const problem = await post(`${address}/${name}`, { task: task.id }).then(() => null, (error) => error.message);
    await refresh(problem);
  }

  function render(check, problem) {
    if (check?.active) {
      const stop = h("button", { type: "button", class: "stop", disabled: check.state === "stopping", onclick: () => act("stop", stop) }, "Durdur");
      show(content, h("p", { class: "state", role: "status" }, `Testler deneniyor (${clock(check.seconds)})`), stop);
      return;
    }
    const result = check?.result;
    const ready = task.solution.length > 0;
    const start = h("button", { type: "button", disabled: !ready, onclick: () => act("start", start) }, result ? "Yeniden doğrula" : "Altın çözümle doğrula");
    show(content,
      problem && notice(problem, "problem"),
      check?.state === "failed" && notice(check.message, "problem"),
      result ? outcome(result, about.marks) : notice("Bu görevin gizli testleri altın çözümle denenmedi. Testler doğru çözümü geçirmeli, başlangıç halini geçirmemeli."),
      start,
      h("p", { class: "hint" }, !ready && "Önce yukarıdan doğru çözümün dosyalarını ekle. ",
        "Testlerin kayıtlı hali çalışır. Kota harcamaz: ajan, hakem ve Jev çalışmaz. Sonuç Studio kapanınca silinir."));
  }

  refresh();
  return node;
}

function outcome({ headline, start, passed, rows, warnings, current }, marks) {
  const cell = ({ state, detail }) => h("td", {}, badge(state, marks), LABELS[state], detail && h("small", {}, detail));
  return [
    !current && notice("Dosyalar bu denetimden sonra değişti, sonuç eski olabilir. Yeniden doğrula."),
    h("p", { class: `state ${passed ? "success" : ""}` }, headline),
    h("p", {}, start),
    warnings.map((line) => notice(line)),
    h("div", { class: "scroll outcome" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Test", "Altın çözüm", "Başlangıç hali"].map((name) => h("th", { scope: "col" }, name)))),
      h("tbody", {}, rows.map((row) => h("tr", {},
        h("th", { scope: "row" }, row.id, row.rule && h("small", {}, "kural")), cell(row.solution), cell(row.start)))))),
  ];
}
