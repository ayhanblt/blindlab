// Adres → ekran. Yeni ekran: bir modül yaz, SCREENS listesine ekle.
import { get } from "./api.js";
import { h, notice, show } from "./dom.js";
import { hasUnsavedDraft } from "./drafts.js";
import { libraryScreen } from "./library.js";
import { resultsScreen } from "./results.js";
import { runScreen } from "./run.js";
import { setupScreen } from "./setup.js";

const SCREENS = [
  { name: "kur", title: "Deney Kur", open: setupScreen },
  { name: "calistir", title: "Çalıştır ve İzle", open: runScreen },
  { name: "sonuc", title: "Sonuç ve Paylaş", open: resultsScreen },
];
const view = document.getElementById("view");
const steps = document.getElementById("steps");
let about;
let leave = new AbortController();

async function navigate() {
  leave.abort(); // önceki ekranın bekleyen işleri durur
  leave = new AbortController();
  const [, key, name] = location.hash.split("/");
  const screen = key ? SCREENS.find((known) => known.name === name) ?? SCREENS[0] : null;
  show(steps, SCREENS.map((known) => step(known, key, known === (screen ?? SCREENS[0]))));
  document.title = `${screen?.title ?? "Deneyler"} | Studio`;
  const page = h("div", { class: `screen ${screen?.name ?? "deneyler"}` });
  show(view, page);
  window.scrollTo(0, 0);
  try {
    about ??= await get("about");
    document.querySelector(".brand").textContent = `${about.product} Studio`;
    await (screen?.open ?? libraryScreen)({ page, key, about, signal: leave.signal });
  } catch (error) {
    show(page, notice(error.message, "problem"), h("p", {}, h("a", { href: "#/" }, "Deneylere dön")));
  }
}

function step({ name, title }, key, current) {
  if (!key && !current) return h("span", { class: "step", "aria-disabled": "true" }, title);
  const props = { class: "step", href: key ? `#/${key}/${name}` : "#/" };
  return h("a", current ? { ...props, "aria-current": "page" } : props, title);
}

window.addEventListener("hashchange", navigate);
window.addEventListener("beforeunload", (event) => {
  if (hasUnsavedDraft()) event.preventDefault();
});
navigate();
