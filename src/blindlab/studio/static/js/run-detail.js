// Seçili koşunun özeti: durum, süre, maliyet ve ajanın çıktısı.
import { get } from "./api.js";
import { h, notice, path, round, show } from "./dom.js";
import { badge } from "./matrix.js";

export async function runDetail(node, address, run, marks, signal) {
  node.hidden = !run;
  if (!run) {
    delete node.dataset.shown; // yanıtı geciken eski seçim kapalı kartı doldurmasın
    return;
  }
  const title = h("h2", {}, badge(run.state, marks), `${run.task} / ${run.arm} / ${round(run.repeat)}`);
  if (run.state === "running" || run.state === "waiting") {
    const text = run.state === "running" ? "Çalışıyor. Çıktısı koşu bitince görünür." : "Henüz yapılmadı.";
    show(node, title, h("p", {}, text));
    return;
  }
  const query = new URLSearchParams({ task: run.task, arm: run.arm, repeat: run.repeat });
  node.dataset.shown = query;
  try {
    const found = await get(`${address}/detail?${query}`);
    if (signal.aborted || node.dataset.shown !== String(query)) return; // başka koşu seçildi
    show(node, title,
      h("dl", { class: "facts-list" }, found.facts.map(([name, value]) => [h("dt", {}, name), h("dd", {}, value)])),
      found.attempts > 1 && h("p", { class: "hint" }, `${found.attempts} deneme yapıldı, sonuncusu gösteriliyor.`),
      log("Ajanın son mesajı", found.message, true),
      log("Ekran çıktısının sonu", found.output, !found.message),
      log("Hata çıktısının sonu", found.errors, false),
      path(found.folder));
  } catch (error) {
    if (!signal.aborted) show(node, title, notice(error.message, "problem"));
  }
}

const log = (title, text, open) => text && h("details", { open }, h("summary", {}, title), h("pre", { tabIndex: 0 }, text));
