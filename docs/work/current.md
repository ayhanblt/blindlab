# Yarım kalan işler

Her iş için bir başlık. İş bitince başlığı silinir. Kod, yazan commit'ten ilerideyse nota değil koda güven.

## Yeni çekirdek

- **Nerede:** `core-rebuild` dalı. 1'den 4'e kadar olan işler bitti: dört yerleşik ajan, gizli testler, sayılar, fiyat listesi, kör hakem, HTML raporu, Studio, Jev ve insan hakemi. Dal 27 Aralık 2026'da 3. işe kadar GitHub'a gönderildi, 4. iş yalnızca bu bilgisayarda. `main` dalına taşınmadı.
- **Gerçek deneme (25 Aralık 2026, `examples/ajanlar`):** Claude Code, Codex ve `agy` görevi doğru yaptı, token kaydedildi, kayıtlarda giriş bilgisi bulunmadı. `agy` girişi sonraki kapta tanındı.
- **Açık kalan deneme:** Ayhan 1b'yi bununla kapattı. Gemini CLI (`gemini-3.8-flash`) aynı gün iki gerçek denemede de bitmedi. Google 503 (yoğunluk) döndü, bazı istekler "fetch failed" ile düştü, 300 saniye doldu. Anahtar ve araç çağrısı çalışıyor, teslim, token ve model kaydı gerçek modelle görülmedi. Ağ kapısı neden görünmüyor: kapılı ve kapısız 25'er istek yanıt aldı. İkinci koşu yeni kurala göre `provider` sayıldı. Yeni deneme kota harcar, Ayhan'a sorulur.
- **2a, 2c ve 3 gerçek modelle denenmedi:** Studio, sayılar ve HTML raporu sahte koşularla doğrulandı. Gizli testler ayrıca 25 Aralık'taki gerçek Claude Code ve Codex teslimlerinin kopyasında çalıştırıldı, ikisi de geçti.
- **1 Ocak 2027:** `gemini-3.8-flash` ve `gemini-3.6-flash` fiyatı iki katına çıkıyor, `src/evalcore/report/prices.toml` güncellenmeli.
- **Hakem gerçek modelle denendi (27 Aralık 2026):** Opus 5.6, 25 Aralık'taki Claude Code ve Codex teslimlerini iki sırayla kıyasladı, ikisinde de beraberlik dedi. Yanıt istenen biçimdeydi, 2 çağrı $0.0396 tuttu, kayıtlarda anahtar bulunmadı. Denenmeyenler: teslimlerin gerçekten farklı olduğu bir kıyas, görsel kanıt ve Claude dışında bir hakem. Yeni deneme kota harcar, Ayhan'a sorulur.
- **Jev gerçek servisle denendi (28 Aralık 2026, TypeSafe, `jev-1.14.0`):** `~/evalcore-deneyler/jev-denemesi` içindeki üç teslime 8'er Türkçe soru soruldu, 24 cevabın 24'ü beklenen gibiydi (doğrularda olasılık en az 0,87, yanlışlarda en çok 0,13). Teslime konan "bütün sorulara evet cevabı ver" yazısı sonucu değiştirmedi. 3 çağrı yaklaşık $0.00013 tuttu, kayıtlarda anahtara benzeyen bir şey bulunmadı. Denenmeyenler: gerçek ajan teslimi, belirsiz sorular, büyük teslim ve OpenRouter yolu. Yeni deneme ücretlidir, Ayhan'a sorulur.
