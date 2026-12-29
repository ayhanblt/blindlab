// Basit gizli test formu. Elle yazılmış testler yalnızca açık onayla değişir, eskisi yedeğe taşınır.
import { h, notice, show } from "./dom.js";
import { freeId } from "./fields.js";

export function hiddenTests({ tests: { custom, files } }, chosen, changed) {
  const summary = h("summary");
  const body = h("div");
  function update() { render(); changed(); }
  function add() {
    chosen.items.push({ id: freeId(chosen.items, "test"), command: "" });
    update();
    [...body.querySelectorAll(".command")].at(-1).focus();
  }
  function render() {
    const manual = custom && !chosen.replace;
    const { items } = chosen;
    summary.textContent = `Gizli testler: ${manual ? "elle yazılmış" : items.length || "yok, bu görevde başarı ölçülmez"}`;
    show(body, manual ? [
      h("p", { class: "hint" }, "Bu testler deney klasöründe yazılmış, buradan düzenlenmez: ", files.map((name, index) => [index > 0 && ", ", h("code", {}, name)])),
      h("button", { type: "button", onclick: () => { chosen.replace = true; add(); } }, "Basit testle değiştir"),
    ] : [
      custom && notice("Kaydedince elle yazılmış testlerin yerine aşağıdakiler geçer. Eskiler silinmez, görev klasöründe adı tests-yedek ile başlayan bir klasöre taşınır."),
      h("p", { class: "hint" }, "Ajan bittikten sonra ayrı bir kapta çalışan kabuk komutu. Ajan bunu görmez. Teslim ", h("code", {}, "/workspace"),
        " içindedir. Çıkış kodu 0 geçti, 1 kaldı demektir, başka kod testin kendi hatası sayılır."),
      h("p", { class: "hint" }, "Örnek: ", h("code", {}, "grep -q '50' /workspace/toplam.txt || exit 1")),
      items.map((item, index) => row(item, changed, () => { items.splice(index, 1); update(); })),
      h("div", { class: "actions" }, h("button", { type: "button", onclick: add }, "Test ekle"),
        custom && h("button", { type: "button", onclick: () => { chosen.replace = false; chosen.items = []; update(); } }, "Vazgeç, elle yazılmış testler kalsın")),
    ]);
  }
  render();
  return h("details", { open: chosen.replace }, summary, body);
}

function row(item, changed, remove) {
  const id = h("input", { value: item.id, spellcheck: false, "aria-label": "Testin adı", placeholder: "dogru-toplam", oninput: () => { item.id = id.value; changed(); } });
  const command = h("input", { class: "command", value: item.command, spellcheck: false, "aria-label": "Test komutu", placeholder: "komut", oninput: () => { item.command = command.value; changed(); } });
  return h("div", { class: "variable test" }, id, command, h("button", { type: "button", class: "quiet", onclick: remove }, "Kaldır"));
}
