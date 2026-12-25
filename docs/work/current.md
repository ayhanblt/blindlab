# Yarım kalan işler

Her iş için bir başlık. İş bitince başlığı silinir. Kod, yazan commit'ten ilerideyse nota değil koda güven.

## Yeni çekirdek

- **Nerede:** `core-rebuild` dalı. 1a bitti. 1b'nin kodu bitti: dört yerleşik ajan, giriş, ağ kapısı, token ve maliyet kaydı. Hiçbir şey push edilmedi.
- **Gerçek deneme (25 Aralık 2026, `examples/ajanlar`):** Claude Code, Codex ve `agy` görevi doğru yaptı, token kaydedildi, kayıtlarda giriş bilgisi bulunmadı. `agy` girişi sonraki kapta tanındı.
- **1b'de kalan:** Gemini CLI gerçek modelle bitmedi. Google önce 503 (yoğunluk) döndü, sonra istekler "fetch failed" ile düştü ve 300 saniye doldu. Ağ kapısı neden değil: kapılı ve kapısız 25'er istek de yanıt aldı. Yeniden denemek kota harcar, Ayhan'a sorulur.
- **Ayhan'a sorulacak:**
  - Süre, sağlayıcı hatası yüzünden dolduysa koşu `timeout` mu `provider` mı sayılsın? Şu an `timeout`, yani ajanın başarısızlığı sayılıyor ve yeniden denenmiyor.
  - Codex, `agy` ve Gemini CLI maliyet bildirmiyor. "Başarı başına maliyet" bu ajanlarda ancak bir fiyat listesiyle hesaplanabilir.
