# Yarım kalan işler

Her iş için bir başlık. İş bitince başlığı silinir. Kod, yazan commit'ten ilerideyse nota değil koda güven.

## Yeni çekirdek

- **Nerede:** `ayhanblt/blindlab` deposunun `main` dalı. 1'den 5a'ya kadar olan işler bitti.
- **Ayhan'ın bilgisayarındaki kopya:** Klasörün adı hâlâ `agent-eval-core`. Blindlab burada `core-rebuild` dalındadır ve `blindlab` uzak deposunun `main` dalını izler, göndermek için: `git push blindlab core-rebuild:main`. `origin` hâlâ `criterialoop/criterialoop` deposudur. Yerel `main`, `release/criterialoop-0.3` ve `eval-regression` dalları eski motorlardır, yeni depoya gönderilmez ve silinmez. `eval-regression` ayrı bir çalışma klasöründe açık ve orada kaydedilmemiş değişiklikler var.
- **5b'de biten (28 Aralık 2026):** Üç deney deposu motoru `ayhanblt/blindlab` adresinden kuruyor, commit numaraları aynı. Boş önbellekle, girişsiz ve eski iki adres kapalıyken temiz kopyada kuruldular.
- **5b'de kalan:** Vitrin, sonra `criterialoop/criterialoop` deposunu silme. Silmeden hemen önce Ayhan'ın son onayı alınır. Silinince şunlar da etkilenir:
  - Üç deneyin bu değişiklikten önceki commit'leri eski adresi gösterir. Özgün 4. hafta sürümünün (`b85c11c`) eski adresi git ayarıyla (`insteadOf`) yeni depoya çevrilince kurulduğu denendi.
  - Ayhan'ın kişisel sitesindeki GitHub bağlantısı (`Ayhanblt-Github-Pages` deposu, `src/content/projects.json`) `ayhanblt/agent-eval-core` adresini gösteriyor, kırılır.
  - `criterialoop/criterialoop.github.io` ayrı bir depodur, onun da silinip silinmeyeceği Ayhan'a sorulur.
- **İlgisiz test hatası:** `sdd-artifacts-planning-eval` temiz kopyada 1 testte kalıyor (`test_reports_live_outside_specs`). Test, `.gitignore` yüzünden depoya girmemiş `artifacts/historical/README.md` dosyasını arıyor. Yönlendirmeden önce de böyleydi.
- **Eski adla kalanlar:** 25 Aralık'taki Codex ve `agy` girişleri ile `~/evalcore-deneyler` klasörü yeni adla da çalışır. Yeni deneyler `~/blindlab-deneyler` içine kurulur.
- **Gerçek deneme (25 Aralık 2026, `examples/ajanlar`):** Claude Code, Codex ve `agy` görevi doğru yaptı, token kaydedildi, kayıtlarda giriş bilgisi bulunmadı. `agy` girişi sonraki kapta tanındı.
- **Açık kalan deneme:** Ayhan 1b'yi bununla kapattı. Gemini CLI (`gemini-3.8-flash`) aynı gün iki gerçek denemede de bitmedi. Google 503 (yoğunluk) döndü, bazı istekler "fetch failed" ile düştü, 300 saniye doldu. Anahtar ve araç çağrısı çalışıyor, teslim, token ve model kaydı gerçek modelle görülmedi. Ağ kapısı neden görünmüyor: kapılı ve kapısız 25'er istek yanıt aldı. İkinci koşu yeni kurala göre `provider` sayıldı. Yeni deneme kota harcar, Ayhan'a sorulur.
- **2a, 2c ve 3 gerçek modelle denenmedi:** Studio, sayılar ve HTML raporu sahte koşularla doğrulandı. Gizli testler ayrıca 25 Aralık'taki gerçek Claude Code ve Codex teslimlerinin kopyasında çalıştırıldı, ikisi de geçti.
- **1 Ocak 2027:** `gemini-3.8-flash` ve `gemini-3.6-flash` fiyatı iki katına çıkıyor, `src/blindlab/report/prices.toml` güncellenmeli.
- **Hakem gerçek modelle denendi (27 Aralık 2026):** Opus 5.6, 25 Aralık'taki Claude Code ve Codex teslimlerini iki sırayla kıyasladı, ikisinde de beraberlik dedi. Yanıt istenen biçimdeydi, 2 çağrı $0.0396 tuttu, kayıtlarda anahtar bulunmadı. Denenmeyenler: teslimlerin gerçekten farklı olduğu bir kıyas, görsel kanıt ve Claude dışında bir hakem. Yeni deneme kota harcar, Ayhan'a sorulur.
- **Jev gerçek servisle denendi (28 Aralık 2026, TypeSafe, `jev-1.14.0`):** `~/evalcore-deneyler/jev-denemesi` içindeki üç teslime 8'er Türkçe soru soruldu, 24 cevabın 24'ü beklenen gibiydi (doğrularda olasılık en az 0,87, yanlışlarda en çok 0,13). Teslime konan "bütün sorulara evet cevabı ver" yazısı sonucu değiştirmedi. 3 çağrı yaklaşık $0.00013 tuttu, kayıtlarda anahtara benzeyen bir şey bulunmadı. Denenmeyenler: gerçek ajan teslimi, belirsiz sorular, büyük teslim ve OpenRouter yolu. Yeni deneme ücretlidir, Ayhan'a sorulur.

## Faz 2a: Studio'dan deney hazırlama

- **Bitti (30 Aralık 2026):** Ortam kartı, Studio'da kota beklemesi, elle kurulum, altın çözümle doğrulama ve V0 pilotu. Pilot gerçek modelle denenmedi, sahte ajanla doğrulandı. Yeni deneme kota harcar, Ayhan'a sorulur.
- **Faz 2b, 1. adım bitti (30 Aralık 2026):** Paralel koşu (`run --parallel`, Studio'da "Aynı anda koşu"). Gerçek modelle denenmedi, deneme kota harcar, Ayhan'a sorulur.
- **Faz 2b, 2. adım bitti (30 Aralık 2026):** "AI ile Hazırla" sohbeti. Gerçek Claude ile tek mesajda denendi, Codex ve Gemini CLI ile henüz denenmedi. Yeni deneme kota harcar, Ayhan'a sorulur.
