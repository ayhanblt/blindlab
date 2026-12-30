// AI ile Hazırla: bu bilgisayardaki bir CLI ile sohbet. Önerdiği dosyalar yalnızca onayla yazılır.
import { get, post } from "./api.js";
import { clock, h, notice, show } from "./dom.js";
import { areaField, choiceField } from "./fields.js";

const POLL = 1000;
const STATES = { new: "Yeni dosya", overwrite: "Mevcut dosyanın üstüne yazar", same: "Diskteki dosyayla aynı", rejected: "Reddedildi" };
const typed = new Map(); // deney → gönderilmemiş mesaj ve seçilen CLI. Form yeniden çizilince kaybolmaz

// `unsaved`, formda kaydedilmemiş değişiklik var mı? `applied`, dosyalar yazılınca formu tazeler.
export function assistantSection({ key, signal }, { open, unsaved, applied, done }) {
  const address = `experiments/${key}/chat`;
  const wanted = typed.get(key) ?? { text: "", program: "" };
  typed.set(key, wanted);
  const content = h("div");
  const node = h("details", { class: "card assistant", open }, h("summary", {}, "AI ile Hazırla"), content);
  let timer;
  let live = null; // yanıt beklenirken yalnızca bu satır değişir, konuşmanın kaydırması bozulmaz
  let asking = false; // bu ekranda izlenen soru, yarım kalırsa mesaj kutuya döner
  signal.addEventListener("abort", () => clearTimeout(timer));

  async function refresh(problem) {
    clearTimeout(timer);
    try {
      const found = await get(address);
      if (signal.aborted) return;
      const { turn, messages, preview } = found;
      if (turn?.active || messages.length || preview) node.open = node.open || !content.hasChildNodes();
      if (asking && turn && !turn.active && turn.state !== "done" && !wanted.text) wanted.text = turn.question;
      asking = Boolean(turn?.active);
      wanted.program ||= found.program ?? "";
      render(found, problem);
      // Kaydedince form yeniden çizilir, eski parça sormayı bırakır.
      if (asking) timer = setTimeout(() => node.isConnected && refresh(), POLL);
    } catch (error) {
      if (signal.aborted) return;
      show(content, notice(error.message, "problem"));
      timer = setTimeout(() => node.isConnected && refresh(), POLL * 3);
    }
  }

  async function act(name, body, button) {
    button.disabled = true;
    const problem = await post(`${address}/${name}`, body).then(() => null, (error) => error.message);
    if (!problem && name === "send") [wanted.text, asking] = ["", true];
    if (!problem && name === "apply") return applied(body.paths);
    await refresh(problem);
  }

  function render({ programs, messages, turn, preview }, problem) {
    if (turn?.active && live) return live(turn);
    live = null;
    const installed = Object.keys(programs).filter((name) => programs[name]);
    if (!installed.includes(wanted.program)) wanted.program = installed[0] ?? "";
    show(content,
      done && notice(done, "success"),
      (messages.length > 0 || turn?.active) && h("ol", { class: "talk", "aria-live": "polite" },
        messages.map(bubble), turn?.active && bubble({ role: "user", text: turn.question, files: [] })),
      problem && notice(problem, "problem"),
      !turn?.active && turn?.message && notice(turn.message, "problem"),
      preview && proposal(preview),
      turn?.active ? waiting(turn) : installed.length ? composer(installed, messages) : missing(programs));
    done = null;
    const talk = content.querySelector(".talk");
    if (talk) talk.scrollTop = talk.scrollHeight;
  }

  function waiting(turn) {
    const stop = h("button", { type: "button", class: "stop", onclick: () => act("stop", {}, stop) }, "Durdur");
    const state = h("p", { class: "state", role: "status" });
    live = (now) => {
      stop.disabled = now.state === "stopping";
      state.textContent = stop.disabled ? "Durduruluyor" : `Yanıt bekleniyor (${clock(now.seconds)})`;
    };
    live(turn);
    return h("div", { class: "lead" }, stop, state);
  }

  function composer(installed, messages) {
    const send = h("button", { type: "button", class: "primary", disabled: !wanted.text.trim(), onclick: () => act("send", wanted, send) }, "Gönder");
    const clear = h("button", { type: "button", onclick: () => act("clear", {}, clear) }, "Yeni sohbet");
    return h("div", {},
      notice("Bu sohbet bilgisayardaki yerel CLI'ı kullanır ve o sağlayıcının kotasını harcar."),
      choiceField("Kullanılacak CLI", wanted, "program", () => {}, installed),
      areaField("Mesajın", wanted, "text", () => { send.disabled = !wanted.text.trim(); }, { rows: 4,
        hint: "Neyi kıyaslamak istediğini anlat. Sağlayıcıya deneyin kayıtlı tanımı, istemleri, gizli testleri ve başlangıç dosyalarının adları da gider. Anahtar yazma." }),
      h("div", { class: "actions" }, send, messages.length > 0 && clear));
  }

  function proposal({ rows, problem, seen }) {
    const usable = rows.filter(({ state }) => state === "new" || state === "overwrite");
    const chosen = new Set(usable.map(({ path }) => path));
    const fault = h("div");
    const apply = h("button", { type: "button", class: "primary", disabled: !chosen.size, onclick: () => {
      if (unsaved()) show(fault, notice("Formda kaydedilmemiş değişiklik var, dosyalar yazılırsa kaybolur. Önce kaydet veya geri al."));
      else act("apply", { paths: [...chosen], seen }, apply);
    } }, "Seçilenleri uygula");
    const choose = (path) => h("input", { type: "checkbox", checked: chosen.has(path), disabled: !chosen.has(path), "aria-label": `${path} dosyasını seç`, onchange: (event) => {
      if (event.target.checked) chosen.add(path); else chosen.delete(path);
      apply.disabled = !chosen.size;
    } });
    return h("section", { class: "proposal", "aria-label": "Önerilen dosyalar" },
      h("h3", {}, "Önerilen dosyalar"),
      h("p", { class: "hint" }, "Bu dosyalar henüz yazılmadı. İçeriğe bak, istediklerini seç."),
      problem && notice(rows.length ? `Taslağın tamamı uygulanırsa deney çalışmaz: ${problem}` : problem, rows.length ? "warning" : "problem"),
      h("ul", { class: "proposed" }, rows.map((row) => proposed(row, choose(row.path)))),
      fault, rows.length > 0 && h("div", { class: "actions" }, apply));
  }

  refresh();
  return node;
}

function bubble({ role, text, files }) {
  return h("li", { class: role }, h("strong", {}, role === "user" ? "Sen" : "AI"), h("p", {}, text),
    files.length > 0 && h("small", {}, `Önerdiği dosyalar: ${files.join(", ")}`));
}

function proposed({ path, state, reason, text, diff, cut }, box) {
  return h("li", { class: state },
    h("label", {}, box, h("code", {}, path), h("span", { class: "tag" }, STATES[state])),
    reason && h("p", { class: "fault" }, reason),
    (state === "new" || state === "overwrite") && h("details", { open: state === "overwrite" },
      h("summary", {}, diff ? "Farkı gör" : "İçeriği gör"),
      h("pre", { tabIndex: 0 }, diff ? text.split("\n").map(line) : text),
      cut && h("p", { class: "hint" }, "Yalnızca baş kısmı gösteriliyor, dosya bundan uzun.")));
}

const line = (text) => h("span", { class: text.startsWith("+") ? "added" : text.startsWith("-") ? "removed" : "" }, `${text}\n`);

function missing(programs) {
  return notice(`Bu bilgisayarda desteklenen bir CLI kurulu değil (${Object.keys(programs).join(", ")}). Birini kurup giriş yaptıktan sonra Studio'yu yeniden başlat. Deneyi elle hazırlamaya devam edebilirsin.`);
}
