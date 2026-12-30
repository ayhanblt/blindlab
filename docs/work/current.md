# Yarım kalan işler

Her iş için bir başlık. İş bitince başlığı silinir. Kod, yazan commit'ten ilerideyse nota değil koda güven.

## Yeni çekirdek

- **Nerede:** `ayhanblt/blindlab` deposunun `main` dalı. 1'den 5b'ye kadar olan işler bitti, 5c sürüyor.
- **Ayhan'ın bilgisayarındaki kopya:** Klasörün adı hâlâ `agent-eval-core`. Blindlab burada `core-rebuild` dalındadır ve `blindlab` uzak deposunun `main` dalını izler, göndermek için: `git push blindlab core-rebuild:main`. `origin` hâlâ `criterialoop/criterialoop` deposudur. Yerel `main`, `release/criterialoop-0.3` ve `eval-regression` dalları eski motorlardır, yeni depoya gönderilmez ve silinmez. `eval-regression` ayrı bir çalışma klasöründe açık ve orada kaydedilmemiş değişiklikler var.
- **5b'de biten (28 Aralık 2026):** Üç deney deposu motoru `ayhanblt/blindlab` adresinden kuruyor, commit numaraları aynı. Boş önbellekle, girişsiz ve eski iki adres kapalıyken temiz kopyada kuruldular.
- **5c'de yapılan (30 Aralık 2026):** Yeni palet, logo, Studio düzeni ve vitrin yayında: `ayhanblt.github.io/blindlab`. README yenilendi, `docs/kullanim.md` eklendi, bunlar push edilmedi.
- **5c'de kalan:** Aşağıdaki iki push, sonra eski iki depo. Her biri Ayhan'ın kendi onayını bekler.
  - **Blindlab, zorla push:** Dört commit'in mesajından `Co-Authored-By` satırı kaldırıldı, bu yüzden 29 Aralık'taki `--auto-wait` commit'inden sonrakilerin numarası değişti. Dosyalar aynı. Uzak `main` hâlâ eski `d1ba5d0` üzerinde. Önceki hal yerel `yedek/coauthor-oncesi` dalındadır. Komut: `git push --force-with-lease=main:d1ba5d0 blindlab core-rebuild:main`
  - **Kişisel site (`Ayhanblt-Github-Pages` deposu):** Bağlantılar ve "480+ koşu" ifadesi düzeltildi, yerel commit `89754ce`. Push edilince site kendiliğinden yayımlanır. Proje Atölyesi vitrinindeki ekranda eski `evalcore` logosu duruyor (`shops.json`, `evalcore.webp`), değişsin mi Ayhan'a sorulacak.
- **Eski depoları silme:** `criterialoop/criterialoop` ve `criterialoop/criterialoop.github.io`. Silmeden hemen önce Ayhan'ın son onayı alınır. Sırayla:
  1. Yukarıdaki iki push yapılır.
  2. `eval-regression` yedeklenir. 31 commit'i ve `v0.1.0` etiketi hiçbir uzak depoda yok. Çalışma klasöründe (`~/.codex/worktrees/eval-regression`) ayrıca 39 değişmiş, 17 yeni dosya kaydedilmemiş duruyor (son değişiklik 21 Aralık). Bu klasör silinirse geri gelmez.
  3. Eski `main` dalının 7 commit'i silmeden sonra yalnızca bu bilgisayarda kalır, o da yedeğe girer.
  4. Üç deney boş önbellekle bir kez daha kurulur. 28 Aralık'ta kuruldular, güncel hallerinde eski adres yok.
  5. Önce `criterialoop.github.io` silinir, çünkü içeriğini yarım saatte bir ana depodan çeker. Sonra `criterialoop`. Eldeki `gh` girişinin depo silme izni yok, GitHub sayfasından silinir.
  6. Bu kopyadaki `origin` uzak adresi kaldırılır.
  - **Silinince kırılanlar:** `criterialoop.github.io` adresleri, `ayhanblt/agent-eval-core` yönlendirmesi (yayımlanmış yazılarda geçiyorsa oralar da) ve üç deneyin 28 Aralık'tan önceki commit'lerinin kurulumu. Özgün 4. hafta sürümünün (`b85c11c`) eski adresi git ayarıyla (`insteadOf`) yeni depoya çevrilince kurulduğu denendi. CV'nin kaynağında da (`asistan-hq` deposu, `cv/kaynak/veri.py`) eski adres var.
  - `criterialoop` hesabı boş olarak tutulmalı. Silinirse adı başkası alabilir ve eski commit'leri kuranlara kendi kodunu verebilir.
- **İlgisiz test hatası:** `sdd-artifacts-planning-eval` temiz kopyada 1 testte kalıyor (`test_reports_live_outside_specs`). Test, `.gitignore` yüzünden depoya girmemiş `artifacts/historical/README.md` dosyasını arıyor. Yönlendirmeden önce de böyleydi.
- **Eski adla kalanlar:** 25 Aralık'taki Codex ve `agy` girişleri ile `~/evalcore-deneyler` klasörü yeni adla da çalışır. Yeni deneyler `~/blindlab-deneyler` içine kurulur.
- **Gerçek deneme (25 Aralık 2026, `examples/ajanlar`):** Claude Code, Codex ve `agy` görevi doğru yaptı, token kaydedildi, kayıtlarda giriş bilgisi bulunmadı. `agy` girişi sonraki kapta tanındı.
- **Açık kalan deneme:** Ayhan 1b'yi bununla kapattı. Gemini CLI (`gemini-3.8-flash`) aynı gün iki gerçek denemede de bitmedi. Google 503 (yoğunluk) döndü, bazı istekler "fetch failed" ile düştü, 300 saniye doldu. Anahtar ve araç çağrısı çalışıyor, teslim, token ve model kaydı gerçek modelle görülmedi. Ağ kapısı neden görünmüyor: kapılı ve kapısız 25'er istek yanıt aldı. İkinci koşu yeni kurala göre `provider` sayıldı. Yeni deneme kota harcar, Ayhan'a sorulur.
- **2a, 2c ve 3 gerçek modelle denenmedi:** Studio, sayılar ve HTML raporu sahte koşularla doğrulandı. Gizli testler ayrıca 25 Aralık'taki gerçek Claude Code ve Codex teslimlerinin kopyasında çalıştırıldı, ikisi de geçti.
- **1 Ocak 2027:** `gemini-3.8-flash` ve `gemini-3.6-flash` fiyatı iki katına çıkıyor, `src/blindlab/report/prices.toml` güncellenmeli.
- **Hakem gerçek modelle denendi (27 Aralık 2026):** Opus 5.6, 25 Aralık'taki Claude Code ve Codex teslimlerini iki sırayla kıyasladı, ikisinde de beraberlik dedi. Yanıt istenen biçimdeydi, 2 çağrı $0.0396 tuttu, kayıtlarda anahtar bulunmadı. Denenmeyenler: teslimlerin gerçekten farklı olduğu bir kıyas, görsel kanıt ve Claude dışında bir hakem. Yeni deneme kota harcar, Ayhan'a sorulur.
- **Jev gerçek servisle denendi (28 Aralık 2026, TypeSafe, `jev-1.14.0`):** `~/evalcore-deneyler/jev-denemesi` içindeki üç teslime 8'er Türkçe soru soruldu, 24 cevabın 24'ü beklenen gibiydi (doğrularda olasılık en az 0,87, yanlışlarda en çok 0,13). Teslime konan "bütün sorulara evet cevabı ver" yazısı sonucu değiştirmedi. 3 çağrı yaklaşık $0.00013 tuttu, kayıtlarda anahtara benzeyen bir şey bulunmadı. Denenmeyenler: gerçek ajan teslimi, belirsiz sorular, büyük teslim ve OpenRouter yolu. Yeni deneme ücretlidir, Ayhan'a sorulur.

## 5b: Studio'dan deney hazırlama

- **Faz 2a bitti (30 Aralık 2026):** Ortam kartı, Studio'da kota beklemesi, elle kurulum, altın çözümle doğrulama ve V0 pilotu. Pilot gerçek modelle denenmedi, sahte ajanla doğrulandı. Yeni deneme kota harcar, Ayhan'a sorulur.
- **Faz 2b, 1. adım bitti (30 Aralık 2026):** Paralel koşu (`run --parallel`, Studio'da "Aynı anda koşu"). Gerçek modelle denenmedi, deneme kota harcar, Ayhan'a sorulur.
- **Faz 2b, 2. adım bitti (30 Aralık 2026):** "AI ile Hazırla" sohbeti. Gerçek Claude ile tek mesajda denendi, Codex ve Gemini CLI ile henüz denenmedi. Yeni deneme kota harcar, Ayhan'a sorulur.

## 6. hafta deneyi

Notları bu depoda tutulmaz. Ayhan'ın bilgisayarında, git'e eklenmeyen `docs/work/hafta-6.local.md` dosyasındadır.
