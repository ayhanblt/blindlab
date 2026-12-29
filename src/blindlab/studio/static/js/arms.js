// Deney Kur'un kollar bölümü. Bir kol yalnızca farkını tanımlar.
import { h, show } from "./dom.js";
import { areaField, choiceField, freeId, textField } from "./fields.js";

// Tek tıkla istemin sonuna eklenen örnek yönergeler.
const EXAMPLES = [
  ["Kendini denetle", "Bitirmeden önce yaptığın işi çalıştırıp denetle. Hata bulursan düzelt."],
  ["Önce planla", "Başlamadan önce kısa bir plan yaz, sonra plana göre ilerle."],
  ["Yalnızca isteneni yap", "Yalnızca isteneni yap. İstenmeyen özellik ekleme, ilgisiz dosyalara dokunma."],
];
const opened = new WeakMap(); // kol → farkı açık mı? Bölüm yeniden çizilince kapanmasın

export function armsSection(draft, changed) {
  const { arms } = draft.form;
  const list = h("div", { class: "arms" });

  function update() { render(); changed(); }
  function render() {
    show(list, arms.map((arm, index) => armCard(arm, draft.agents, changed, update,
      arms.length > 1 && (() => { arms.splice(index, 1); update(); }))));
  }
  function add() {
    const { agent, model } = arms.at(-1);
    arms.push({ origin: null, id: freeId(arms, "kol"), agent, model, files: "", prompt_before: "", prompt_after: "", env: [] });
    update();
    list.lastElementChild.querySelector("input").select();
  }
  render();
  return h("section", {}, h("h2", {}, "Kollar"),
    h("p", { class: "hint" }, "Kıyaslanan seçenekler. Aradaki tek fark ölçmek istediğin şey olmalı."),
    list, h("button", { type: "button", onclick: add }, "Kol ekle"));
}

function armCard(arm, agents, changed, update, remove) {
  const needsModel = agents.find(({ name }) => name === arm.agent)?.needs_model ?? true;
  const differs = arm.files || arm.prompt_before || arm.prompt_after || arm.env.length;
  return h("fieldset", { class: "card" },
    h("legend", { class: "hidden" }, `Kol: ${arm.id}`),
    h("div", { class: "columns" },
      textField("Kolun adı", arm, "id", changed),
      choiceField("Ajan", arm, "agent", () => {
        // Komutunda model olmayan ajana model yazılamaz.
        if (!agents.find(({ name }) => name === arm.agent)?.needs_model) arm.model = "";
        update();
      }, agents.map(({ name }) => name)),
      needsModel && textField("Model", arm, "model", changed, { list: "models" })),
    h("details", { open: Boolean(opened.get(arm) ?? differs), ontoggle: (event) => opened.set(arm, event.target.open) },
      h("summary", {}, "Bu kolun farkı"),
      textField("Eklenen dosyalar", arm, "files", changed, { placeholder: "arms/kuralli", hint: "Deney klasörü içindeki bir klasör. İçindekiler yalnızca bu kolun çalışma klasörüne konur." }),
      areaField("İstemin başına eklenen metin", arm, "prompt_before", changed, { rows: 2 }),
      instructions(arm, changed),
      variables(arm, changed)),
    remove && h("button", { type: "button", class: "quiet remove", onclick: remove }, "Kolu kaldır"));
}

function instructions(arm, changed) {
  const field = areaField("İstemin sonuna eklenen metin", arm, "prompt_after", changed, { rows: 3 });
  const area = field.querySelector("textarea");
  field.append(h("div", { class: "examples" }, h("span", { class: "hint" }, "Örnek ekle:"),
    EXAMPLES.map(([name, text]) => h("button", { type: "button", class: "quiet", title: text, onclick: () => {
      area.value = arm.prompt_after = [arm.prompt_after.trimEnd(), text].filter(Boolean).join("\n");
      changed();
    } }, name))));
  return field;
}

function variables(arm, changed) {
  const list = h("div");
  function update() { render(); changed(); }
  function render() {
    show(list, arm.env.map((variable, index) => {
      const name = h("input", { value: variable.name, spellcheck: false, "aria-label": "Değişkenin adı", placeholder: "AD",
        readOnly: variable.secret, oninput: () => { variable.name = name.value; changed(); } });
      const value = h("input", { value: variable.value ?? "", spellcheck: false, "aria-label": "Değeri",
        placeholder: variable.secret ? "Kayıtlı değer korunur" : "değer",
        oninput: () => { variable.value = value.value === "" && variable.secret ? null : value.value; changed(); } });
      return h("div", { class: "variable" }, name, value,
        h("button", { type: "button", class: "quiet", onclick: () => { arm.env.splice(index, 1); update(); } }, "Kaldır"));
    }));
  }
  render();
  return h("div", { class: "field" }, h("span", { class: "label" }, "Ortam değişkenleri"), list,
    h("button", { type: "button", class: "quiet", onclick: () => { arm.env.push({ name: "", value: "", secret: false }); update(); } }, "Değişken ekle"));
}
