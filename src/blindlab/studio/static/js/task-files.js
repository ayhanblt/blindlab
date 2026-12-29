// Görevin başlangıç dosyaları ve altın çözümü. Ekleme ve silme hemen yapılır, "Kaydet" beklemez.
import { post } from "./api.js";
import { h, notice, show } from "./dom.js";
import { textField } from "./fields.js";

const MB = 1024 ** 2;

const PLACES = {
  start: { title: "Başlangıç dosyaları", hint: "Her koşu, çalışma klasöründe bu dosyalarla başlar." },
  solution: { title: "Altın çözümün dosyaları", hint: "Başlangıç dosyalarının üstüne konur, yalnızca eklenen ve değişen dosyalar yeter. Ajan bunları görmez, hiçbir koşuya girmez." },
};

// `task[place]` klasördeki dosyalardır. Değişince `changed` çağrılır.
export function taskFiles(key, task, place, limit, changed = () => {}) {
  const { title, hint } = PLACES[place];
  const summary = h("summary");
  const list = h("ul", { class: "files" });
  const outcome = h("div", { "aria-live": "polite" });
  const wanted = { folder: "" };
  const input = h("input", { type: "file", multiple: true, hidden: true, "aria-label": `${task.id}, ${title.toLocaleLowerCase("tr")}: eklenecek dosyalar`, onchange: () => add([...input.files]) });
  const button = h("button", { type: "button", onclick: () => input.click() }, "Dosya ekle");

  function render() {
    summary.textContent = `${title}: ${task[place].length || "yok"}`;
    list.hidden = !task[place].length;
    show(list, task[place].map(row));
  }

  // Silinen geri gelmez, bu yüzden aynı satırda bir kez sorulur.
  function row({ name, size }) {
    const actions = h("span", { class: "confirm" });
    function ask() {
      const cancel = h("button", { type: "button", class: "quiet", onclick: () => { idle(); actions.querySelector("button").focus(); } }, "Vazgeç");
      show(actions, "Silinsin mi?",
        h("button", { type: "button", class: "quiet danger", "aria-label": `Evet, ${name} dosyasını sil`, onclick: (event) => remove(name, event.target) }, "Evet, sil"), cancel);
      cancel.focus();
    }
    function idle() {
      show(actions, h("button", { type: "button", class: "quiet", "aria-label": `${name} dosyasını sil`, onclick: ask }, "Sil"));
    }
    if (size !== null) idle();
    return h("li", {}, h("code", {}, name),
      h("span", { class: "size" }, size === null ? "bağlantı, buradan silinmez" : amount(size)), actions);
  }

  async function send(action, body) {
    task[place] = (await post(`experiments/${key}/files/${action}`, { task: task.id, place, ...body })).files;
    render();
    changed();
  }

  async function add(files) {
    const folder = wanted.folder.trim().replace(/\/+$/, "");
    const faults = [];
    button.disabled = true;
    for (const [index, file] of files.entries()) {
      show(outcome, h("p", { class: "hint" }, `Ekleniyor: ${file.name} (${index + 1}/${files.length})`));
      try {
        if (file.size > limit) throw new Error(`'${file.name}' çok büyük, bir dosya en çok ${limit / MB} MB olur`);
        await send("add", { name: folder ? `${folder}/${file.name}` : file.name, content: await encoded(file) });
      } catch (error) {
        faults.push(error.message);
      }
    }
    input.value = ""; // aynı dosya yeniden seçilebilsin
    button.disabled = false;
    show(outcome, faults.length > 0 && notice(faults.join("\n"), "problem"));
  }

  async function remove(name, pressed) {
    pressed.disabled = true;
    show(outcome);
    try {
      await send("delete", { name });
    } catch (error) {
      show(outcome, notice(error.message, "problem"));
      pressed.disabled = false;
    }
  }

  render();
  return h("details", {}, summary,
    h("p", { class: "hint" }, hint, " Eklediğin ve sildiğin dosya hemen işlenir, silinen geri gelmez."),
    list, textField("Alt klasör (isteğe bağlı)", wanted, "folder", () => {}, { placeholder: "src" }),
    button, input, outcome,
    h("p", { class: "hint" }, "Bir dosya en çok ", `${limit / MB} MB`, " olur. Büyük projeyi deney klasörüne kopyala: ", h("code", {}, `tasks/${task.id}/${place}`)));
}

const amount = (size) => size < 1024 ? `${size} B` : size < MB ? `${(size / 1024).toFixed(1)} KB` : `${(size / MB).toFixed(1)} MB`;

const encoded = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(reader.result.split(",")[1] ?? ""); // boş dosyada virgül olmaz
  reader.onerror = () => reject(new Error(`'${file.name}' okunamadı`));
  reader.readAsDataURL(file);
});
