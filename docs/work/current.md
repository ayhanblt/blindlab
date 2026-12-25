# Yarım kalan işler

Her iş için bir başlık. İş bitince başlığı silinir. Kod, yazan commit'ten ilerideyse nota değil koda güven.

## Yeni çekirdek

- **Nerede:** `core-rebuild` dalı. 1a ve 1b bitti: dört yerleşik ajan, giriş, ağ kapısı, token ve maliyet kaydı. Hiçbir şey push edilmedi.
- **Gerçek deneme (25 Aralık 2026, `examples/ajanlar`):** Claude Code, Codex ve `agy` görevi doğru yaptı, token kaydedildi, kayıtlarda giriş bilgisi bulunmadı. `agy` girişi sonraki kapta tanındı.
- **Açık kalan deneme:** Ayhan 1b'yi bununla kapattı. Gemini CLI (`gemini-3.8-flash`) aynı gün iki gerçek denemede de bitmedi. Google 503 (yoğunluk) döndü, bazı istekler "fetch failed" ile düştü, 300 saniye doldu. Anahtar ve araç çağrısı çalışıyor, teslim, token ve model kaydı gerçek modelle görülmedi. Ağ kapısı neden görünmüyor: kapılı ve kapısız 25'er istek yanıt aldı. İkinci koşu yeni kurala göre `provider` sayıldı. Yeni deneme kota harcar, Ayhan'a sorulur.
- **2a'dan önce Ayhan'a sorulacak:**
  - Codex, `agy` ve Gemini CLI maliyet bildirmiyor. "Başarı başına maliyet" bu ajanlarda ancak bir fiyat listesiyle hesaplanabilir.
