// Yürüyen deneyin ve pilotun ortak parçaları: durum adları, sıradaki iş ve toplamlar.
import { clock, h, round } from "./dom.js";

const STATES = {
  preparing: ["Hazırlanıyor", "Herkese açık imaj ilk kullanımda indirilir, bu biraz sürebilir."],
  running: ["Çalışıyor"],
  waiting: ["Kota bekleniyor", "Kota doldu, bekleniyor."],
  stopping: ["Durduruluyor"],
  stopped: ["Durduruldu", "Kaldığı yerden devam edebilirsin."],
  done: ["Bitti"],
  failed: ["Durdu"],
};

export const stateBadge = ({ state }) => h("span", { class: `badge ${state}`, role: "status" }, STATES[state][0]);
export const stateNote = ({ state }) => STATES[state][1];

export function progress(session) {
  return [stateNote(session), session.steps.length > 0 && stepText(session), ...quota(session)]
    .map((line) => line && h("p", { class: "hint" }, line));
}

// Ekranın altındaki koyu şerit: solda süren iş, sağda kota.
export function statusStrip(session) {
  const { steps, auditing } = session;
  const together = !auditing && steps.length > 1;
  const lines = together ? steps.map(runText) : [steps.length ? stepText(session) : stateNote(session) ?? "Sıradaki iş hazırlanıyor"];
  const waits = session.pause || session.held;
  return [
    h("ul", {}, lines.map((line) => h("li", {}, line))),
    h("p", { class: waits && "waits" }, quota(session).filter(Boolean).join(" ")),
  ];
}

const quota = ({ pause, held, auto_wait }) => [
  ...(held ?? []), ...(pause ?? []), auto_wait && !pause && "Kota dolarsa yenilenmesi beklenecek."];

export const totalsList = (session, totals) => h("dl", { class: "totals" },
  session && fact("Süre", clock(session.seconds)),
  totals.map(([name, value]) => fact(name, value)));

const fact = (name, value) => h("div", {}, h("dt", {}, name), h("dd", { class: /^[$\d][\d./]*( dk \d+)?( sn)?$/.test(value) && "number" }, value));

const runText = ({ task, arms, repeat }) => `${task} / ${arms[0]} / ${round(repeat)}`;

function stepText({ steps, judged, audited, auditing }) {
  const [step] = steps;
  if (auditing) {
    const count = audited ? ` (${audited[0]}/${audited[1]} teslim bitti)` : "";
    return `Jev: ${runText(step)}${count}`;
  }
  if (steps.length > 1) return `Aynı anda ${steps.length} koşu sürüyor: ${steps.map(runText).join(", ")}`;
  if (step.arms.length === 1) return runText(step);
  const count = judged ? ` (${judged[0]}/${judged[1]} kıyas bitti)` : "";
  return `Hakem: ${step.task} / ${round(step.repeat)} / ${step.arms.join(" - ")}${count}`;
}
