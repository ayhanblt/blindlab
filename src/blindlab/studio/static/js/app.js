// Adres → ekran. Yeni ekran: bir modül yaz, SCREENS listesine ekle.
import { get } from "./api.js";
import { h, notice, show } from "./dom.js";
import { hasUnsavedDraft } from "./drafts.js";
import { showHealth } from "./health.js";
import { libraryScreen } from "./library.js";
import { resultsScreen } from "./results.js";
import { reviewScreen } from "./review.js";
import { runScreen } from "./run.js";
import { setupScreen } from "./setup.js";

const SCREENS = [
  { name: "kur", title: "Deney Kur", open: setupScreen },
  { name: "calistir", title: "Çalıştır ve İzle", open: runScreen },
  { name: "sonuc", title: "Sonuç ve Paylaş", open: resultsScreen },
  { name: "karsilastir", title: "Kör A/B", open: reviewScreen, within: "sonuc" }, // üst çubukta ayrı adım değildir
];
const STEPS = SCREENS.filter(({ within }) => !within);
const view = document.getElementById("view");
const steps = document.getElementById("steps");
const product = document.title;
let about;
let leave = new AbortController();

async function navigate() {
  leave.abort(); // önceki ekranın bekleyen işleri durur
  leave = new AbortController();
  const [, key, name] = location.hash.split("/");
  const screen = key ? SCREENS.find((known) => known.name === name) ?? SCREENS[0] : null;
  const current = screen?.within ?? screen?.name;
  show(steps, link("Deneyler", "#/", !screen), STEPS.map(({ name: own, title }) => key
    ? link(title, `#/${key}/${own}`, own === current)
    : h("span", { class: "step", "aria-disabled": "true" }, title)));
  showHealth();
  document.title = `${screen?.title ?? "Deneyler"} | ${product}`;
  const page = h("div", { class: `screen ${screen?.name ?? "deneyler"}` });
  show(view, page);
  window.scrollTo(0, 0);
  try {
    about ??= await get("about");
    await (screen?.open ?? libraryScreen)({ page, key, about, signal: leave.signal });
  } catch (error) {
    show(page, notice(error.message, "problem"), h("p", {}, h("a", { href: "#/" }, "Deneylere dön")));
  }
}

const link = (title, href, current) => h("a", { class: "step", href, "aria-current": current && "page" }, title);

window.addEventListener("hashchange", navigate);
window.addEventListener("beforeunload", (event) => {
  if (hasUnsavedDraft()) event.preventDefault();
});
navigate();
