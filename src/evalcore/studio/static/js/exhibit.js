// Tek bir çıktının görünümü: görsel, video, tablo, belge veya metin.
import { h } from "./dom.js";

export function mediaCell(side, output, address, pair) {
  const query = new URLSearchParams({ pair, side, place: output.place, name: output.name });
  const source = `/api/${address}/file?${query}`;
  return h("figure", {}, SHOWN[output.kind](output, source, side), h("figcaption", {}, title(output)));
}

const title = ({ place, name }) => (name === "stdout.log" ? "Programın yazdıkları"
  : name === "stderr.log" ? "Programın hata çıktısı" : place === "delivery" ? name : `${name} (kanıt)`);

function picture({ name }, source, side) {
  const alt = `${side}: ${name}`;
  return h("button", { type: "button", class: "enlarge", title: "Büyüt", "aria-label": `${alt}, büyüt`, onclick: () => enlarge(source, alt) },
    h("img", { src: source, alt }));
}

function enlarge(source, alt) {
  const view = h("dialog", { class: "large", "aria-label": alt, onclick: () => view.close(), onclose: () => view.remove() },
    h("button", { type: "button", autofocus: true }, "Kapat"), h("img", { src: source, alt }));
  document.body.append(view);
  view.showModal();
}

const video = ({ name }, source, side) =>
  h("video", { src: source, controls: true, preload: "metadata", "aria-label": `${side}: ${name}` });

function table({ rows: [head, ...rows], count, cut }) {
  return h("div", {},
    h("div", { class: "scroll sheet", tabIndex: 0 }, h("table", {},
      h("thead", {}, h("tr", {}, head.map((cell) => h("th", { scope: "col" }, cell)))),
      h("tbody", {}, rows.map((row) => h("tr", {}, row.map((cell) => h("td", {}, cell))))))),
    h("p", { class: "hint" }, cut ? `${count} satır. Tablonun yalnızca başı gösteriliyor.` : `${count} satır`));
}

const file = ({ name }, source) =>
  h("p", { class: "file" }, h("a", { class: "button", href: source, target: "_blank", rel: "noopener" }, name.toLowerCase().endsWith(".pdf") ? "PDF'i aç" : "Dosyayı aç"));

const text = ({ text: content, cut }) => [
  h("pre", { tabIndex: 0 }, content || "(boş)"), cut && h("p", { class: "hint" }, "Dosyanın yalnızca başı gösteriliyor."),
];

const SHOWN = { picture, video, table, document: file, text };
