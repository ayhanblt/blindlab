// Deney Kur: görevler, kollar, tekrar, süre, hakem ve Jev. Yanında çalıştırmadan önce bilinecekler durur.
import { armsSection } from "./arms.js";
import { assistantSection } from "./assistant.js";
import { checklist, dropBlanks } from "./checklist.js";
import { h, heading, notice, path, show } from "./dom.js";
import { checkDraft, forgetDraft, isDirty, loadDraft, saveDraft } from "./drafts.js";
import { checkField, choiceField, numberField, textField } from "./fields.js";
import { tasksSection } from "./tasks.js";

const CHECK_DELAY = 350; // yazarken her tuşta sunucuya sorulmasın

export async function setupScreen(screen) {
  const { page, key, signal } = screen;
  const draft = await loadDraft(key);
  if (signal.aborted) return;
  const title = heading(draft.name, path(draft.path));
  const assistant = assistantSection(screen, {
    open: !draft.tasks.length,
    unsaved: () => isDirty(draft),
    applied: (paths) => {
      forgetDraft(key);
      return setupScreen({ ...screen, saved: false, done: `Yazıldı: ${paths.join(", ")}` });
    },
    done: screen.done,
  });
  screen = { ...screen, done: null }; // sonraki çizimde yeniden söylenmesin
  if (!draft.form) {
    show(page, title, assistant, notice(draft.problem, "problem"),
      h("p", {}, "Dosyayı deney klasöründe düzelttikten sonra sayfayı yenile."));
    return;
  }

  const summary = h("div", { "aria-live": "polite" });
  const outcome = h("div");
  const save = h("button", { type: "button", class: "primary", onclick: store }, "Kaydet");
  const undo = h("button", { type: "button", onclick: () => { forgetDraft(key); setupScreen(screen); } }, "Değişiklikleri geri al");
  const next = h("a", { class: "button", href: `#/${key}/calistir` }, "Çalıştır ekranına geç");

  async function store() {
    save.disabled = true;
    try {
      await saveDraft(key, draft);
      if (!signal.aborted) await setupScreen({ ...screen, saved: true, done: null });
    } catch (error) {
      show(outcome, notice(error.message, "problem"));
      save.disabled = false;
    }
  }

  let timer;
  let asked = 0;
  async function check() {
    const order = ++asked;
    const { problem, plan, warnings } = await checkDraft(key, draft).catch((error) =>
      ({ problem: error.message, plan: [], warnings: [] }));
    if (order !== asked || signal.aborted) return; // daha yeni bir denetim yolda
    save.disabled = Boolean(problem) || !isDirty(draft);
    show(summary, problem && notice(problem, "problem"),
      plan.map((line) => h("p", {}, line)), warnings.map((line) => notice(line)));
  }
  function changed() {
    const dirty = isDirty(draft);
    undo.hidden = !dirty;
    next.hidden = dirty;
    save.disabled = !dirty;
    show(outcome);
    clearTimeout(timer);
    timer = setTimeout(check, CHECK_DELAY);
  }
  signal.addEventListener("abort", () => clearTimeout(timer));

  show(page, title,
    h("div", { class: "split" },
      h("div", { class: "form" },
        assistant,
        general(draft.form, changed),
        tasksSection(screen, draft, changed, () => !signal.aborted && setupScreen(screen)),
        armsSection(draft, changed),
        judge(draft, changed),
        jev(draft, changed)),
      h("aside", { class: "sticky" },
        h("div", { class: "card" }, h("h2", {}, "Çalıştırmadan önce"), summary, outcome,
          h("div", { class: "actions" }, save, undo, next)))),
    h("datalist", { id: "models" }, draft.models.map((value) => h("option", { value }))));
  changed();
  if (screen.saved) show(outcome, notice("Kaydedildi.", "success"));
}

function general(form, changed) {
  return h("section", {}, h("h2", {}, "Genel"),
    h("div", { class: "columns" },
      numberField("Tekrar sayısı", form, "repeats", changed, { hint: "Her kol, her görevi bu kadar kez yapar." }),
      numberField("Süre sınırı (saniye)", form, "timeout_seconds", changed, { hint: "Bir koşu bu süreyi aşarsa başarısız sayılır." })),
    textField("Docker imajı", form, "image", changed, { hint: "Koşuların açılacağı kabın imajı. blindlab-agents indirilmez, Deneyler sayfasındaki Ortam kartından kurulur. Herkese açık bir imaj (ör. python:3.12-slim) bilgisayarda yoksa indirilir." }));
}

function judge(draft, changed) {
  const chosen = draft.form.judge;
  const details = h("div");
  const names = draft.agents.map(({ name }) => name);
  const needsModel = () => draft.agents.find(({ name }) => name === chosen.agent)?.needs_model ?? true;
  function render() {
    show(details, chosen.enabled && [
      h("div", { class: "columns" },
        choiceField("Hakemin ajanı", chosen, "agent", () => {
          if (!needsModel()) chosen.model = "";
          update();
        }, names),
        needsModel() && textField("Hakemin modeli", chosen, "model", changed, { list: "models" })),
      textField("Hakemin imajı", chosen, "image", changed, { hint: "Hakemin programı deneyin imajında yoksa yaz. Boşsa deneyin imajı kullanılır." }),
      checkField("Testi geçemeyen teslimler de kıyaslansın", chosen, "compare_failed", changed, { hint: "Hakem maliyetini artırır." }),
    ]);
  }
  function update() { render(); changed(); }
  render();
  return h("section", {}, h("h2", {}, "Kör AI hakemi"), h("div", { class: "card" },
    checkField("Hakem açık", chosen, "enabled", update, { hint: "Teslimleri kimin yaptığını bilmeden ikişer ikişer kıyaslar." }),
    details));
}

function jev(draft, changed) {
  const chosen = draft.form.jev;
  const details = h("div");
  const services = h("div", { class: "options", role: "group", "aria-label": "Jev servisi" });
  function edited() { renderServices(); changed(); }
  function renderServices() {
    show(services, draft.jev_services.map(({ name, ...service }) => {
      const active = Object.entries(service).every(([field, value]) => chosen[field] === value);
      return h("button", { type: "button", "aria-pressed": String(active), onclick: () => {
        Object.assign(chosen, service);
        render();
        changed();
        [...services.children].find((button) => button.textContent === name).focus();
      } }, name);
    }));
  }
  function render() {
    renderServices();
    show(details, chosen.enabled && [
      h("p", { class: "label" }, "Jev servisi"),
      services,
      h("div", { class: "columns" },
        textField("Jev modeli", chosen, "model", edited),
        textField("Anahtarı taşıyan ortam değişkeni", chosen, "key", edited, { hint: "Yalnızca adı. Anahtarın kendisini buraya yazma." })),
      textField("Servis adresi", chosen, "endpoint", edited, { hint: "Servisi yukarıdan seç veya aynı biçimi kullanan başka bir adres yaz." }),
      draft.tasks.map(({ id }) => checklist(id, draft.edits[id].checklist, changed)),
      h("p", { class: "hint" }, "Her madde, cevabı \"evet\" olunca iyi sayılan bir sorudur. Ajan bunları görmez."),
    ]);
  }
  render();
  return h("section", {}, h("h2", {}, "Jev kontrol listesi"), h("div", { class: "card" },
    checkField("Jev açık", chosen, "enabled", () => {
      if (!chosen.enabled) dropBlanks(draft);
      render();
      changed();
    }, { hint: "Her teslime görevin evet/hayır sorularını sorar. İsteğe bağlıdır, sonucu ayrı gösterilir." }),
    details));
}
