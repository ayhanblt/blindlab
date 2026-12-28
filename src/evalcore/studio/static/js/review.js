// Kör A/B: iki teslimin çıktıları yan yana. Kod istenirse açılır. Kolun adı sunucudan hiç gelmez.
import { get, post } from "./api.js";
import { h, heading, notice, show } from "./dom.js";
import { mediaCell } from "./exhibit.js";

const SIDES = ["A", "B"];
const CLOSED_SHOWN = 6;
const CHOICES = [["A", "A daha iyi"], ["tie", "Berabere"], ["B", "B daha iyi"]];

export async function reviewScreen({ page, key, signal }) {
  const address = `experiments/${key}/review`;
  const found = await get(address);
  if (!signal.aborted) draw(found);

  async function open(pair) {
    try {
      const wanted = await get(`${address}?${new URLSearchParams({ pair })}`);
      if (!signal.aborted) draw(wanted);
    } catch (error) {
      if (!signal.aborted) show(page, notice(error.message, "problem"));
    }
  }

  function draw(state, saved = false) {
    const { name, problem, total, first, pair } = state;
    const results = h("a", { class: "button primary", href: `#/${key}/sonuc` }, "Sonuçları gör");
    if (problem) {
      show(page, heading(name), h("p", { class: "blank" }, problem), results);
      return;
    }
    if (!pair) {
      show(page, heading("Karşılaştırma bitti", h("p", {}, `${total} çiftin hepsine karar verdin.`)),
        h("div", { class: "actions" }, results, h("button", { type: "button", onclick: () => open(first) }, "Kararlarımı düzelt")));
      return;
    }
    show(page,
      heading("Hangisi daha iyi?", h("p", { role: "status" }, `Çift ${pair.number}/${total}. Kararların kaydedilir, istediğin zaman bırakıp devam edebilir veya geri dönüp düzeltebilirsin.`)),
      steps(pair, open, results),
      h("details", { class: "brief" }, h("summary", {}, "Verilen görev"), h("pre", { tabIndex: 0 }, pair.prompt)),
      outputs(pair, address),
      code(pair, address),
      decision(pair, address, draw, signal, saved));
    window.scrollTo(0, 0);
  }
}

function steps({ previous, next, decision: { choice } }, open, results) {
  const step = (label, pair) => h("button", { type: "button", disabled: !pair, onclick: () => open(pair) }, label);
  return h("nav", { class: "actions", "aria-label": "Çiftler" },
    step("Önceki çift", previous), step("Sonraki çift", next), choice && !next && results);
}

function outputs({ id, sides }, address) {
  // Aynı adlı çıktılar aynı satıra gelir, böylece karşılaştırılan şey göz hizasında kalır.
  const rows = new Map();
  for (const side of SIDES) {
    for (const output of sides[side].outputs) {
      const place = `${output.place}/${output.name}`;
      rows.set(place, { ...rows.get(place), [side]: output });
    }
  }
  const cell = (side, output) => h("div", { class: "cell" },
    h("span", { class: "side", "aria-hidden": "true" }, side),
    output ? mediaCell(side, output, address, id) : h("p", { class: "blank" }, `${side} bu dosyayı üretmedi.`));
  return h("section", { class: "versus", "aria-label": "Üretilen çıktılar" },
    h("div", { class: "pair heads" }, SIDES.map((side) => h("div", {}, h("h2", {}, side), changes(sides[side].changes), closed(sides[side].closed)))),
    rows.size ? [...rows.values()].map((row) => h("div", { class: "pair" }, SIDES.map((side) => cell(side, row[side]))))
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

function decision({ id, decision: given }, address, draw, signal, saved) {
  const outcome = h("div", {}, saved && notice("Kararın güncellendi.", "success"));
  const note = h("input", { id: "note", placeholder: "İsteğe bağlı", value: given.note });
  const buttons = CHOICES.map(([choice, label]) => h("button", { type: "button",
    "aria-pressed": given.choice && String(choice === given.choice), onclick: () => decide(choice) }, label));
  async function decide(choice) {
    buttons.forEach((button) => { button.disabled = true; });
    try {
      const next = await post(address, { pair: id, choice, note: note.value, seen: given.seen });
      if (!signal.aborted) draw(next, Boolean(given.seen));
    } catch (error) {
      show(outcome, notice(error.message, "problem"));
      buttons.forEach((button) => { button.disabled = false; });
    }
  }
  return h("section", { class: "decision", "aria-label": "Kararın" }, outcome,
    given.choice && h("p", { class: "hint" }, "Bu çifte karar verdin. Değiştirmek için başka bir düğmeye bas. Yalnızca notu değiştirdiysen aynı düğmeye yeniden bas."),
    h("div", { class: "choices" }, buttons),
    h("div", { class: "note" }, h("label", { htmlFor: "note" }, "Not"), note));
}
