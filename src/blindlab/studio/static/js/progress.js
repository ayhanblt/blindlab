// Yürüyen deneyin ve pilotun ortak parçaları: durum adları, sıradaki iş ve toplamlar.
import { clock, h } from "./dom.js";

export const STATES = {
  preparing: "Hazırlanıyor. Herkese açık imaj ilk kullanımda indirilir, bu biraz sürebilir.",
  running: "Çalışıyor",
  waiting: "Kota doldu, bekleniyor",
  stopping: "Durduruluyor",
  stopped: "Durduruldu. Kaldığı yerden devam edebilirsin.",
  done: "Bitti",
  failed: "Durdu",
};

export function progress(session) {
  return [
    session.step && h("p", { class: "hint" }, stepText(session)),
    session.pause?.map((line) => h("p", { class: "hint" }, line)),
    session.auto_wait && !session.pause && h("p", { class: "hint" }, "Kota dolarsa yenilenmesi beklenecek."),
  ];
}

export const totalsList = (session, totals) => h("dl", { class: "totals" },
  session && fact("Süre", clock(session.seconds)),
  totals.map(([name, value]) => fact(name, value)));

const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", { class: /^[$\d][\d./]*( dk \d+)?( sn)?$/.test(value) && "number" }, value));

function stepText({ step, judged, audited, auditing }) {
  if (auditing) {
    const count = audited ? ` (${audited[0]}/${audited[1]} teslim bitti)` : "";
    return `Jev: ${step.task} / ${step.arms[0]} / ${step.repeat}. tekrar${count}`;
  }
  if (step.arms.length === 1) return `${step.task} / ${step.arms[0]} / ${step.repeat}. tekrar`;
  const count = judged ? ` (${judged[0]}/${judged[1]} kıyas bitti)` : "";
  return `Hakem: ${step.task} / ${step.repeat}. tekrar / ${step.arms.join(" - ")}${count}`;
}
