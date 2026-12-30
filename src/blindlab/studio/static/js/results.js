// Sonuç ve Paylaş: paylaşılan raporun aynı gövdesi ve indirme düğmesi.
import { download, get } from "./api.js";
import { h, heading, notice, show } from "./dom.js";

export async function resultsScreen({ page, key, signal }) {
  const { name, html, outdated, clips, review } = await get(`experiments/${key}/results`);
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
    human(key, review), report, share(key, name, clips));
}

// İnsan hakemi isteğe bağlıdır, yalnızca buradan açılır.
function human(key, { problem, total, decided }) {
  const left = total - decided;
  const label = decided ? "Kaldığın yerden devam et" : "Kör A/B'yi aç";
  return h("aside", { class: "card invite", "aria-label": "İnsan hakemi" },
    h("div", {}, h("h2", {}, "Bir de sen seç"),
      h("p", {}, problem || (left ? "Çıktıları yan yana gör, hangisinin kime ait olduğunu bilmeden iyi olanı seç."
        : `${total} çiftin hepsine karar verdin. Sonuç aşağıda, İnsan hakemi bölümünde.`)),
      !problem && left > 0 && decided > 0 && h("p", { class: "hint" }, `${decided}/${total} çift bitti.`)),
    !problem && h("a", { class: "button", href: `#/${key}/karsilastir` }, left ? label : "Kararlarını düzelt"));
}

function share(key, name, clips) {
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
      + " Kişi adı ve e-posta tanınmaz: paylaşmadan önce hakem gerekçelerine, kendi notlarına ve hata mesajlarına göz at."),
    clips && h("p", {}, "Videolar dosyanın içinde değildir: deneyin results/kanit klasörünü de indirdiğin dosyanın yanına koy."),
    button, fault);
}
