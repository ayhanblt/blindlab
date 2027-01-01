// Kör A/B'nin karar kutusu: seçim, not ve kaydetme. Hiçbir şey düğmeye basılmadan kaydedilmez.
import { h, notice, show } from "./dom.js";

const CHOICES = [["A", "A daha iyi"], ["tie", "Berabere"], ["B", "B daha iyi"]];

// `send` kararı yazar ve kayıtlı halini döndürür. `forward`, kayıttan sonra sıradaki çifte geçer.
export function decisionBox({ pair, total, decided }, send, forward) {
  let saved = pair.decision;
  let chosen = saved.choice;
  let busy = false;
  const left = total - decided - (saved.choice ? 0 : 1); // bu çiftten başka karar bekleyenler
  const outcome = h("div", { class: "outcome", role: "status" });
  const note = h("input", { id: "note", placeholder: "İsteğe bağlı", value: saved.note, oninput: refresh });
  const choices = CHOICES.map(([choice, label]) => [choice, h("button", { type: "button", onclick: () => { chosen = choice; refresh(); } }, label)]);
  const keep = h("button", { type: "button", onclick: () => save(false) }, "Kaydet");
  const next = h("button", { type: "button", class: "primary", onclick: () => save(true) }, pair.next || left > 0 ? "Kaydet ve sonraki" : "Kaydet ve bitir");
  const buttons = [...choices.map(([, button]) => button), keep, next];
  const dirty = () => chosen !== saved.choice || note.value !== saved.note;

  function refresh() {
    for (const [choice, button] of choices) button.setAttribute("aria-pressed", String(choice === chosen));
    const state = dirty() ? "Kaydedilmemiş değişikliğin var." : saved.choice ? "Bu çiftin kararı kayıtlı." : "Birini seç, istersen not yaz, sonra kaydet.";
    show(outcome, h("p", { class: "hint" }, state));
  }

  function hold(on) {
    busy = on;
    note.readOnly = on;
    for (const button of buttons) button.disabled = on;
  }

  async function save(onward) {
    if (!chosen) {
      show(outcome, notice("Kaydetmek için önce A, B veya Berabere seç."));
      return;
    }
    if (dirty()) {
      hold(true);
      try {
        saved = await send({ pair: pair.id, choice: chosen, note: note.value, seen: saved.seen });
      } catch (error) {
        show(outcome, notice(error.message, "problem"));
        return;
      } finally {
        hold(false);
        (onward ? next : keep).focus({ preventScroll: true });
      }
      note.value = saved.note;
      refresh();
    }
    if (onward) forward();
    else show(outcome, notice("Kaydedildi.", "success"));
  }

  // Kaydedilmemiş değişiklik varsa çiftten ayrılmadan önce bir kez sorulur.
  function leave(go) {
    if (busy) return;
    if (!dirty()) {
      go();
      return;
    }
    const stay = h("button", { type: "button", onclick: () => { refresh(); note.focus(); } }, "Burada kal");
    show(outcome, notice("Bu çiftte kaydetmediğin değişiklik var. Geçersen kaybolur."),
      h("div", { class: "actions" }, stay, h("button", { type: "button", onclick: go }, "Kaydetmeden geç")));
    stay.focus({ preventScroll: true });
  }

  refresh();
  const node = h("section", { class: "decision", "aria-label": "Kararın" },
    h("div", { class: "choices" }, choices.map(([, button]) => button)),
    h("div", { class: "note" }, h("label", { htmlFor: "note" }, "Not"), note),
    h("div", { class: "keep" }, outcome, h("div", { class: "actions" }, keep, next)));
  return { node, dirty, leave };
}
