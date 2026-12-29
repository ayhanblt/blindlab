// Deney Kur'un görevler bölümü: istem, başlangıç dosyaları, gizli testler ve yeni görev.
import { h, notice, show } from "./dom.js";
import { addTask } from "./drafts.js";
import { areaField, textField } from "./fields.js";
import { hiddenTests } from "./hidden-tests.js";
import { startFiles } from "./start-files.js";

export function tasksSection(key, draft, changed, reopen) {
  return h("section", {}, h("h2", {}, "Görevler"),
    draft.tasks.map((task) => h("div", { class: "card" },
      areaField(`${task.id}: istem`, draft.prompts, task.id, changed, { rows: 5 }),
      startFiles(key, task, draft.max_file_bytes),
      hiddenTests(task, draft.edits[task.id].tests, changed))),
    newTask(key, draft, reopen));
}

function newTask(key, draft, reopen) {
  const place = h("div", { class: "new-task" });
  const wanted = { id: "", prompt: "" };
  function closed() {
    show(place, h("button", { type: "button", onclick: () => { opened(); place.querySelector("input").focus(); } }, "Görev ekle"));
  }
  function opened() {
    const fault = h("div");
    const create = h("button", { type: "button", onclick: async () => {
      create.disabled = true;
      try {
        await addTask(key, draft, wanted.id.trim(), wanted.prompt);
        await reopen();
      } catch (error) {
        show(fault, notice(error.message, "problem"));
        create.disabled = false;
      }
    } }, "Görevi oluştur");
    show(place, h("div", { class: "card" },
      textField("Yeni görevin adı", wanted, "id", () => {}, { placeholder: "rapor-ozeti", hint: "Küçük harf, rakam, - ve _ kullanılabilir. Klasörün adı olur." }),
      areaField("Yeni görevin istemi", wanted, "prompt", () => {}, { rows: 5, hint: "Ajandan ne isteniyor? Her kol aynı istemi alır." }),
      fault,
      h("div", { class: "actions" }, create,
        draft.tasks.length > 0 && h("button", { type: "button", onclick: closed }, "Vazgeç"))));
  }
  if (draft.tasks.length) closed(); else opened();
  return place;
}
