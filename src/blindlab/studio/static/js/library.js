// Deney seçme: bulunan deneyler, boş veya hazır örnekle başlama, başka klasör açma.
import { get, post } from "./api.js";
import { environmentCard } from "./environment.js";
import { h, heading, notice, show } from "./dom.js";

export async function libraryScreen({ page, signal }) {
  const { experiments, templates, folder } = await get("experiments");
  show(
    page,
    heading("Deneyler", h("p", {}, "Var olan bir deneyi aç, boş bir deney kur veya hazır örneğin kopyasıyla başla.")),
    h("div", { class: "shelf" },
      h("section", { class: "card" }, h("h2", {}, "Kayıtlı deneyler"),
        experiments.length ? h("ul", { class: "rows" }, experiments.map(row)) : empty()),
      environmentCard(signal)),
    h("div", { class: "starts" }, blank(folder), fromTemplate(templates, folder), otherFolder()),
  );
}

function row({ id, name, about, path, scale, online, problem }) {
  return h("li", {},
    h("a", { href: `#/${id}/kur` }, name),
    scale && h("span", { class: "scale" }, scale),
    online && h("span", { class: "tag" }, "Gerçek ajan, kota harcar"),
    about && h("p", {}, about),
    problem && h("p", { class: "fault" }, problem),
    h("code", {}, path));
}

const empty = () => h("p", { class: "blank" }, "Burada henüz deney yok. Hazır örnekle başlayabilirsin.");

function blank(folder) {
  const name = h("input", { id: "blank-name", required: true, placeholder: "ilk-deneyim" });
  return panel("Boş deney kur", "Kur", "", () => post("experiments/blank", { name: name.value }),
    h("p", { class: "hint" }, "Görevleri ve kolları formda kendin eklersin. Kurulacağı klasör: ", h("code", {}, folder)),
    labelled("Yeni deneyin adı", name));
}

function fromTemplate(templates, folder) {
  if (!templates.length) return null;
  const note = h("p", { class: "hint" });
  const place = h("p", { class: "hint" });
  const name = h("input", { id: "new-name", required: true, value: `${templates[0].id}-deneyi`, oninput: describe });
  const choice = h("select", { id: "template", onchange: () => {
    name.value = `${choice.value}-deneyi`;
    describe();
  } }, templates.map(({ id, online }) =>
    h("option", { value: id }, online ? `${id} (kota harcar)` : `${id} (kota harcamaz)`)));
  function describe() {
    note.textContent = templates.find(({ id }) => id === choice.value).about;
    show(place, "Kurulacağı yer: ", h("code", {}, `${folder}/${name.value.trim()}`));
  }
  describe();
  return panel("Hazır örnekten başla", "Kopyasını oluştur", "primary",
    () => post("experiments/create", { template: choice.value, name: name.value }),
    labelled("Örnek", choice), note, labelled("Deneyin adı", name), place);
}

function otherFolder() {
  const path = h("input", { id: "path", required: true, spellcheck: false, placeholder: "/Users/ad/deneyler/deneyim" });
  return panel("Başka klasördeki deneyi aç", "Aç", "", () => post("experiments/open", { path: path.value }),
    labelled("Deney klasörünün yolu", path));
}

const labelled = (text, input) => h("div", { class: "field" }, h("label", { htmlFor: input.id }, text), input);

function panel(title, action, emphasis, submit, ...content) {
  const fault = h("div");
  const button = h("button", { class: emphasis }, action);
  return h("form", { class: "card", onsubmit: async (event) => {
    event.preventDefault();
    button.disabled = true;
    try {
      location.hash = `#/${(await submit()).id}/kur`;
    } catch (error) {
      show(fault, notice(error.message, "problem"));
    } finally {
      button.disabled = false;
    }
  } }, h("h2", {}, title), ...content, fault, button);
}
