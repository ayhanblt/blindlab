// Kör A/B: iki teslimin çıktıları yan yana. Kod istenirse açılır. Kolun adı sunucudan hiç gelmez.
import { get, post } from "./api.js";
import { decisionBox } from "./decision.js";
import { h, heading, notice, show } from "./dom.js";
import { mediaCell } from "./exhibit.js";
import { SIDES, absence, rows } from "./pairing.js";

const CLOSED_SHOWN = 6;

export async function reviewScreen({ page, key, signal }) {
  const address = `experiments/${key}/review`;
  let box = null; // ekrandaki çiftin karar kutusu
  guard(() => box, signal);
  const found = await get(address);
  if (!signal.aborted) draw(found);

  // Çift yazılmazsa sıradaki kararsız çift, hepsi bittiyse bitiş ekranı gelir.
  async function open(pair) {
    try {
      const wanted = await get(pair ? `${address}?${new URLSearchParams({ pair })}` : address);
      if (!signal.aborted) draw(wanted);
    } catch (error) {
      if (!signal.aborted) show(page, notice(error.message, "problem"));
    }
  }

  function draw(state) {
    const { name, problem, total, first, pair } = state;
    const results = () => h("a", { class: "button primary", href: `#/${key}/sonuc` }, "Sonuçları gör");
    box = null;
    if (problem) {
      show(page, heading(name), h("p", { class: "blank" }, problem), results());
      return;
    }
    if (!pair) {
      show(page, heading("Karşılaştırma bitti", h("p", {}, `${total} çiftin hepsine karar verdin.`)),
        h("div", { class: "actions" }, results(), h("button", { type: "button", onclick: () => open(first) }, "Kararlarımı düzelt")));
      return;
    }
    const top = h("nav", { class: "actions", "aria-label": "Çiftler" });
    const bottom = h("nav", { class: "actions", "aria-label": "Çiftler, sayfa sonu" });
    const steps = (choice) => {
      const step = (label, to) => h("button", { type: "button", disabled: !to, onclick: () => box.leave(() => open(to)) }, label);
      for (const nav of [top, bottom]) {
        show(nav, step("Önceki çift", pair.previous), step("Sonraki çift", pair.next), choice && !pair.next && results());
      }
    };
    async function send(decision) {
      const { pair: { decision: saved } } = await post(address, decision);
      steps(saved.choice);
      return saved;
    }
    steps(pair.decision.choice);
    box = decisionBox(state, send, () => !signal.aborted && open(pair.next));
    show(page,
      heading("Hangisi daha iyi?", h("p", { role: "status" }, `Çift ${pair.number}/${total}. Seçimini yap, istersen not yaz ve kaydet. İstediğin zaman bırakıp devam edebilir veya geri dönüp düzeltebilirsin.`)),
      top,
      pair.brief && h("section", { class: "card gist", "aria-label": "Görev özeti" }, h("h2", {}, "Görev özeti"), h("p", {}, pair.brief)),
      h("details", { class: "brief" }, h("summary", {}, "Verilen görev"), h("pre", { tabIndex: 0 }, pair.prompt)),
      outputs(pair, address),
      code(pair, address),
      box.node,
      bottom);
    window.scrollTo(0, 0);
  }
}

// Kaydedilmemiş karar varken sekme kapanırsa tarayıcı, Studio içinde bir bağlantıya basılırsa kutu sorar.
function guard(current, signal) {
  window.addEventListener("beforeunload", (event) => {
    if (current()?.dirty()) event.preventDefault();
  }, { signal });
  document.addEventListener("click", (event) => {
    const link = event.target.closest?.('a[href^="#/"]');
    if (!link || event.metaKey || event.ctrlKey || event.shiftKey || !current()?.dirty()) return;
    event.preventDefault();
    current().leave(() => { location.hash = link.hash; });
  }, { signal, capture: true });
}

function outputs({ id, sides }, address) {
  const all = rows(sides);
  const cell = (side, row) => h("div", { class: "cell" },
    h("span", { class: "side", "aria-hidden": "true" }, side),
    row[side] ? mediaCell(side, row[side], address, id) : h("p", { class: "blank" }, absence(side, row, sides, all)));
  return h("section", { class: "versus", "aria-label": "Üretilen çıktılar" },
    h("div", { class: "pair heads" }, SIDES.map((side) => h("div", {}, h("h2", {}, side), changes(sides[side].changes), closed(sides[side].closed)))),
    all.length ? all.map((row) => h("div", { class: "pair" }, SIDES.map((side) => cell(side, row))))
      : h("p", { class: "blank" }, "Bu görevde gösterilecek görsel, video, tablo veya belge yok. Kod aşağıda açılabilir."));
}

function changes({ added, changed, deleted }) {
  const groups = [["eklendi", added], ["değişti", changed], ["silindi", deleted]].filter(([, names]) => names.length);
  if (!groups.length) return h("p", { class: "hint" }, "Hiçbir dosya değişmedi.");
  return h("details", { class: "changes" },
    h("summary", {}, groups.map(([verb, names]) => `${names.length} dosya ${verb}`).join(", ")),
    h("ul", {}, groups.flatMap(([verb, names]) => names.map((name) => h("li", {}, h("code", {}, name), ` ${verb}`)))));
}

function closed(names) {
  const more = names.length - CLOSED_SHOWN;
  return names.length > 0 && h("p", { class: "closed" }, `Burada açılamayan: ${names.slice(0, CLOSED_SHOWN).join(", ")}${more > 0 ? ` ve ${more} dosya daha` : ""}`);
}

function code({ id }, address) {
  const body = h("div", { class: "pair" });
  let asked = false;
  return h("details", { class: "code", ontoggle: async (event) => {
    if (!event.target.open || asked) return;
    asked = true;
    show(body, h("p", { class: "blank" }, "Yükleniyor"));
    try {
      const found = await get(`${address}/code?${new URLSearchParams({ pair: id })}`);
      show(body, SIDES.map((side) => h("div", { class: "cell" }, h("h3", {}, side), files(found[side]))));
    } catch (error) {
      asked = false;
      show(body, notice(error.message, "problem"));
    }
  } }, h("summary", {}, "Kodu gör"), body);
}

function files({ files: found, more }) {
  if (!found.length) return h("p", { class: "blank" }, "Gösterilecek kod yok.");
  return [
    found.map(({ name, text, cut }) => [h("h4", {}, h("code", {}, name)), h("pre", { tabIndex: 0 }, text),
      cut && h("p", { class: "hint" }, "Dosyanın yalnızca başı gösteriliyor.")]),
    more > 0 && h("p", { class: "hint" }, `${more} dosya daha var.`),
  ];
}
