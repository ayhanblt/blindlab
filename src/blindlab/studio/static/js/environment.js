// Ortam kartı: Docker, imajlar, ajan girişleri ve bu bilgisayardaki CLI'lar. Eksik imajları kurar.
import { get, post } from "./api.js";
import { clock, h, notice, show } from "./dom.js";

const POLL = 2000;

// Kart hemen döner, Docker'ın yanıtı gelince dolar. Yavaş Docker sayfayı bekletmez.
export function environmentCard(signal) {
  const content = h("div", {}, h("p", { class: "hint" }, "Denetleniyor"));
  let timer;
  signal.addEventListener("abort", () => clearTimeout(timer));

  async function refresh() {
    clearTimeout(timer);
    try {
      const found = await get("environment");
      if (signal.aborted) return;
      show(content, body(found, refresh, prepare));
      if (found.installation?.active) timer = setTimeout(refresh, POLL);
    } catch (error) {
      if (!signal.aborted) show(content, notice(error.message, "problem"), again(refresh));
    }
  }

  async function prepare(button) {
    button.disabled = true;
    try {
      await post("environment/prepare");
      await refresh();
    } catch (error) {
      if (!signal.aborted) show(content, notice(error.message, "problem"), again(refresh));
    }
  }

  refresh();
  return h("section", { class: "card environment", "aria-label": "Ortam" }, h("h2", {}, "Ortam"), content);
}

function body(found, refresh, prepare) {
  const { problem, image, image_ready, network_ready, agents, programs, installation } = found;
  const missing = !problem && !(image_ready && network_ready);
  return [
    problem && [notice(problem, "problem"), again(refresh)],
    installation?.state === "failed" && missing && notice(installation.message, "problem"),
    missing && setup(image, installation, prepare),
    h("div", { class: "survey" },
      h("div", {}, h("h3", {}, "Koşular için"), checks([
        ["Docker", !problem, "Çalışıyor", "Çalışmıyor"],
        [["Ajan imajı ", h("code", {}, image)], image_ready, "Kurulu", "Kurulu değil"],
        ["Ağ kapısı", network_ready, "Kurulu", "Kurulu değil"],
      ]),
      h("h3", {}, "Bu bilgisayardaki CLI'lar"),
      checks(Object.entries(programs).map(([name, present]) => [h("code", {}, name), present])),
      h("p", { class: "hint" }, "Deney Kur ekranındaki AI ile Hazırla sohbeti kullanır. Koşular kap içinde çalışır.")),
      h("div", {}, h("h3", {}, "Ajan erişimi"), h("div", { class: "agents" }, agents.map(access)),
        h("p", { class: "hint" }, "Ajan başına biri yeterlidir. Docker girişi terminalde yapılır: ",
          h("code", {}, "blindlab login <deney klasörü> <ajan>"),
          ". Ortam değişkenini Studio'yu başlatmadan önce ayarla."))),
  ];
}

function setup(image, installation, prepare) {
  if (installation?.active) {
    return h("p", { class: "state", role: "status" },
      `Ortam hazırlanıyor (${clock(installation.seconds)}). Birkaç dakika sürebilir, bu sırada başka ekrana geçebilirsin.`);
  }
  const button = h("button", { type: "button", class: "primary", onclick: () => prepare(button) }, "Ortamı Hazırla");
  return h("div", { class: "lead" }, button,
    h("p", { class: "hint" }, "Yerleşik ajanların imajını (", h("code", {}, image), ") ve ağ kapısını bu bilgisayarda kurar. İnternet gerekir."));
}

const again = (refresh) => h("p", {}, h("button", { type: "button", onclick: refresh }, "Yeniden denetle"));

const access = ({ name, official, login, keys }) => h("div", {},
  h("h4", {}, name),
  checks([
    official && ["Docker girişi", login],
    ...Object.entries(keys).map(([key, present]) => [h("code", {}, key), present]),
  ].filter(Boolean)));

// null: Docker'a ulaşılamadığı için bilinmiyor.
const checks = (rows) => h("dl", { class: "checks" }, rows.map(([name, value, yes = "Var", no = "Yok"]) => [
  h("dt", {}, name),
  h("dd", { class: value ? "present" : "" }, value === null ? "Bilinmiyor" : value ? yes : no),
]));
