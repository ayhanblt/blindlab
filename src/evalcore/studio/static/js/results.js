// Sonuç ve Paylaş: paylaşılan raporun aynı gövdesi ve indirme düğmesi.
import { download, get } from "./api.js";
import { h, heading, notice, show } from "./dom.js";

export async function resultsScreen({ page, key, signal }) {
  const { name, html, outdated } = await get(`experiments/${key}/results`);
  if (signal.aborted) return;
  if (!html) {
    show(page, heading(name), h("p", { class: "blank" }, "Bu deney henüz çalıştırılmadı. "),
      h("a", { class: "button primary", href: `#/${key}/calistir` }, "Çalıştır ekranına geç"));
    return;
  }
  const report = h("div", { class: "result" });
  report.innerHTML = html; // motorun raporu. İçindeki her metin sunucuda süzülüp yazıya çevrildi
  show(page,
    outdated && notice("Deney son çalıştırmadan sonra değişti. Bu sonuçlar eski haline ait."),
    report, share(key, name));
}

function share(key, name) {
  const fault = h("div");
  const button = h("button", { type: "button", class: "primary", onclick: async () => {
    button.disabled = true;
    show(fault);
    try {
      await download(`experiments/${key}/report.html`, `${name}-rapor.html`);
    } catch (error) {
      show(fault, notice(error.message, "problem"));
    } finally {
      button.disabled = false;
    }
  } }, "Paylaşılabilir HTML İndir");
  return h("aside", { class: "share", "aria-label": "Paylaş" },
    h("p", {}, "Dosya kendi başına açılır. Kişisel klasör yolları ve anahtarlar silinir, görseller eklenmez."
      + " Kişi adı ve e-posta tanınmaz: paylaşmadan önce hakem gerekçelerine ve hata mesajlarına göz at."),
    button, fault);
}
