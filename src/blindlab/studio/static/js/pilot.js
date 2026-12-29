// Kalibrasyon: yalnızca ilk kolu (V0) koşar, her görevin çok kolay mı çok zor mu olduğunu gösterir.
import { get, post } from "./api.js";
import { h, notice, show } from "./dom.js";
import { checkField } from "./fields.js";
import { STATES, progress, totalsList } from "./progress.js";

const POLL = 1000;

export function pilotCard({ key, signal, open }) {
  const address = `experiments/${key}/pilot`;
  const content = h("div");
  const node = h("details", { class: "card pilot", open }, h("summary", {}, "Kalibrasyon (V0 pilotu)"), content);
  const options = { auto_wait: false };
  let repeats = null; // seçilmediyse sunucu son pilotunkini verir
  let timer;
  signal.addEventListener("abort", () => clearTimeout(timer));

  async function refresh(problem) {
    clearTimeout(timer);
    try {
      const found = await get(repeats ? `${address}?repeats=${repeats}` : address);
      if (signal.aborted) return;
      repeats = found.repeats;
      if (found.session?.active) {
        node.open = node.open || !content.hasChildNodes(); // sürerken açılan ekranda görünsün
        options.auto_wait = found.session.auto_wait;
        timer = setTimeout(refresh, POLL);
      }
      render(found, problem);
    } catch (error) {
      if (signal.aborted) return;
      show(content, notice(error.message, "problem"));
      timer = setTimeout(refresh, POLL * 3);
    }
  }

  async function act(name, button) {
    button.disabled = true;
    const body = name === "start" ? { ...options, repeats } : {};
    await refresh(await post(`${address}/${name}`, body).then(() => null, (error) => error.message));
  }

  function render(found, problem) {
    const { arm, session, started, rows, totals } = found;
    show(content,
      h("p", { class: "hint" }, "Asıl deneyden önce yalnızca ilk kol (", h("code", {}, arm), ") koşar, hakem ve Jev kapalıdır. Kayıtları ayrı durur, asıl sonuca ve rapora sayılmaz."),
      problem && notice(problem, "problem"),
      session?.active ? running(session) : idle(found),
      session?.message && notice(session.message, "problem"),
      (started || session?.active) && [table(rows), totalsList(session, totals)]);
  }

  function running(session) {
    const stop = h("button", { type: "button", class: "stop", disabled: session.state === "stopping", onclick: () => act("stop", stop) }, "Durdur");
    return h("div", { class: "lead" }, stop, h("div", {},
      h("p", { class: "state", role: "status" }, STATES[session.state]), progress(session)));
  }

  function idle({ choices, warning, started, unfinished, session }) {
    const label = started && unfinished ? "Devam et" : "Pilotu çalıştır";
    const place = h("div", { class: "lead" });
    function closed() {
      const ask = h("button", { type: "button", onclick: asked }, label);
      show(place, ask, session && h("p", { class: "state", role: "status" }, STATES[session.state]));
    }
    function asked() {
      const start = h("button", { type: "button", class: "primary", onclick: () => act("start", start) }, "Evet, başlat");
      show(place, h("div", { class: "warning", role: "alert" }, warning,
        h("div", { class: "actions" }, start, h("button", { type: "button", onclick: () => { closed(); place.querySelector("button").focus(); } }, "Vazgeç"))));
      start.focus();
    }
    closed();
    return [
      h("div", { class: "choice" },
        h("div", { class: "options", role: "group", "aria-label": "Pilotun tekrar sayısı" }, choices.map((count) =>
          h("button", { type: "button", "aria-pressed": String(count === repeats), onclick: () => { repeats = count; refresh(); } }, `${count} tekrar`))),
        checkField("Kota dolunca bekle (auto-wait)", options, "auto_wait", () => {})),
      repeats === 1 && h("p", { class: "hint" }, "Tek tekrarda orta bant çıkmaz, yalnızca tavan veya taban görünür."),
      place,
    ];
  }

  refresh();
  return node;
}

const table = (rows) => h("div", { class: "scroll outcome" }, h("table", {},
  h("thead", {}, h("tr", {}, ["Görev", "Başarı", "Bant", "Ortanca süre", "Maliyet (API karşılığı tahmin)"].map((name) => h("th", { scope: "col" }, name)))),
  h("tbody", {}, rows.map(({ task, success, band, notes, median, cost }) => h("tr", {},
    h("th", { scope: "row" }, task),
    h("td", {}, success),
    h("td", {}, band ? [h("span", { class: `band ${band.name}` }, band.label), h("small", {}, band.meaning)] : "Henüz belli değil",
      notes.map((note) => h("small", {}, note))),
    h("td", {}, median),
    h("td", {}, cost))))));
