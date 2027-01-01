# Mimari

Teknoloji, ana parçalar ve aralarındaki sınırlar.

## Teknoloji

Motor Python 3.12+ ve `uv`, çalışırken ek paket kullanmaz. İzolasyon Docker. Studio, motorun içinden sunulan durağan sayfadır: Python'un kendi HTTP sunucusu, derlenmeyen CSS ve JavaScript. Node gerekmez.

## Parçalar

| Parça | Ne yapar | Klasör |
|---|---|---|
| Çekirdek | Deney tanımını okur, koşu planını çıkarır, sırayı ve kayıtları yönetir | `src/blindlab/core`. Koşular `agent_runs.py`, sıralı veya paralel yürütme `crew.py` içinde |
| Koşucu | Her koşu için temiz Docker kabı açar, ajanı çalıştırır, teslimi ve oturum kaydını dışarı alır, kabı siler | `src/blindlab/runner` |
| Ajan tanımları | Her CLI ajanı için komut, giriş ve çıktı biçimi. Yerleşik dört ajan `builtin/` içinde, hazır imajı `images/agents` | `src/blindlab/agents` |
| Testçi | Teslimin kopyasını ayrı ve ağa kapalı kaplarda gizli testlerle sınar | `src/blindlab/runner/tester.py`, kararı `core/testing.py` yazar |
| Altın çözüm | Gizli testleri ajan çalışmadan doğru çözümde ve başlangıç halinde dener | `core/golden.py`, ekranın verisi `studio/calibration.py` |
| V0 pilotu | Asıl deneyden önce yalnızca ilk kolu koşar, görevin zorluğunu gösterir | `core/pilot.py`, sayıları ve bandı `report/pilot.py`, ekranın verisi `studio/calibration.py` |
| Hakem | Kör A/B kıyası, varsayılan olarak açık | `core/judging.py`, göreceği dosyaları `runner/materials.py` hazırlar, sayıları `report/verdicts.py` hesaplar |
| Jev | İsteğe bağlı eklenti. Her teslime görevin evet/hayır sorularını sorar | `core/checklist.py` ayar ve sorular, `core/jev.py` denetim, `runner/decisions.py` servis çağrısı, `report/jev.py` sayılar |
| AI ile Hazırla | Deney Kur ekranında, yerel bir CLI ile sohbet ederek deney dosyalarını önerir | `runner/assistant.py` CLI'ı çalıştırır, `core/assistant.py` soru ve yanıt, `core/proposals.py` denetim, önizleme ve yazma, `core/hiding.py` anahtarları saklar, `studio/chat.py` konuşma |
| İnsan hakemi | İsteğe bağlı eklenti. Studio'da çıktı odaklı kör A/B | `core/reviews.py` çiftler ve kararlar, `core/exhibits.py` gösterilecek çıktılar, `studio/review.py` ekranın verisi, `report/human.py` sayılar |
| Rapor | Kayıtlardan dört sütunu ve Pareto görünümünü çıkarır, varsa kol açıklamalarını ve videoları ekler. Terminal ve HTML aynı içeriği (`report/content.py`) yazar, sayıları ayrı hesaplamaz | `src/blindlab/report` |
| Studio | Aynı motoru tarayıcıdan kullandıran ince yerel arayüz | `src/blindlab/studio` |
| Vitrin | `blindlab.dev` adresindeki durağan tanıtım sayfası (GitHub Pages) ve örnek rapor. Deney çalıştırmaz | `site/`, derleyen `scripts/build_site.py`, yayımlayan `.github/workflows/pages.yml` |

## Akış

Deney klasörü → Çekirdek (plan) → Koşucu + ajan → teslim ve kanıt → Testçi → Hakem → (açıksa) Jev → Rapor. İnsan hakemi deney bittikten sonra Studio'dan açılır, kararı rapora eklenir.

Deney klasöründe görevler, başlangıç dosyaları, gizli testler ve kollar durur. Bir kol yalnızca farkını tanımlar: eklenen dosyalar, istem metni, ortam değişkeni, ajan veya model. Hook, kural, hafıza ve yöntem deneylerinin hepsi bununla kurulur.

**Görsel ve video kanıtı:** Ekran görüntüsünü veya videoyu deneyin kendi `[[evidence]]` adımı, bu bilgisayardaki kapta üretir ve `/output` klasörüne yazar. Hakem dosyayı buradan alır, web sitesi veya Chrome eklentisi araya girmez. Hakem bulutta çalışan bir modelse teslimler ve kanıtlar o modelin sağlayıcısına gider, bu deney başlamadan söylenir.

## Deney klasörü

Kota harcamayan örneği `examples/merhaba`, gerçek ajanlı örneği `examples/ajanlar`.

- `experiment.toml`: imaj, tekrar sayısı, süre sınırı, kollar, `[judge]` hakem ayarı ve isteğe bağlı `[jev]`
- `tasks/<görev>/prompt.md` ve `start/`: istem ve başlangıç dosyaları
- `tasks/<görev>/tests/`: gizli testler, aşağıda. Yoksa o görevde başarı ölçülmez
- `tasks/<görev>/solution/`: isteğe bağlı altın çözüm. Yalnızca testleri denemek içindir, hiçbir koşuya girmez
- `tasks/<görev>/checklist.toml`: isteğe bağlı, Jev'in evet/hayır soruları
- `tasks/<görev>/brief.md`: isteğe bağlı, kör A/B ekranında insana görünen kısa görev özeti
- `prices.toml`: isteğe bağlı fiyat listesi. Yerleşik listedeki (`report/prices.toml`) aynı modelin yerine geçer, yenisini ekler
- `agents/<ajan>.toml`: ajan tanımı. Yerleşik ajan için gerekmez, aynı adla yazılırsa yerleşiğin yerine geçer
- `results/`: motorun yazdığı kayıtlar
- `results/report.html`: paylaşılabilen rapor. `run` ve `report` her seferinde yeniden yazar
- `results/kanit/<görev>/<kol>.mp4` veya `.webm`: isteğe bağlı, raporda oynayan video. Aynı adlı `.png` veya `.webp` kapağıdır, `.txt` altında görünen kısa nottur

### Kol açıklaması, görev özeti ve video

Hepsi fiyat listesi gibi her açılışta yeniden okunur (`core/descriptions.py`, `core/clips.py`). Koşu özetine (`input_digest`) girmez, sonradan eklenince koşular yeniden yapılmaz, rapor için `blindlab report` yeter.

- **Açıklama:** Koldaki `description`. Raporun başında "Ne kıyaslandı?" altında görünür. Ajana, hakeme, Jev'e ve kör insan kıyasına gitmez.
- **Görev özeti:** `brief.md`. Yalnızca kör A/B ekranında görünür. Ajana, hakeme, Jev'e, "AI ile Hazırla" sohbetine ve rapora gitmez. Kolu ele verip vermediği denetlenmez.
- **Video:** Dosyayı kullanıcı koyar, motor üretmez. Kör hakemin gördüğü kanıt değildir, onu `[[evidence]]` adımı üretir. Bağlantı (symlink) ve tanınmayan ad yok sayılır. Yanındaki `.txt` not, raporda metin süzgecinden geçerek videonun altına yazılır.
- Video raporun içine gömülmez, `kanit/` klasöründen okunur. Bu yüzden rapor o klasörle birlikte paylaşılır, `blindlab report` bunu söyler. Studio aynı videoyu kendi adresinden oynatır.

## AI ile Hazırla

Deney Kur ekranının üstündeki sohbet. Bilgisayarda kurulu `claude`, `codex` veya `gemini` ile konuşur, o sağlayıcının kotasını harcar ve bunu göndermeden önce söyler. Model seçilmez, CLI'ın varsayılanı çalışır.

- **CLI yalnızca metin döndürür:** `{"reply", "files": [{"path", "content"}]}`. Komutu yerleşik ajan tanımındaki `assistant` alanıdır. Deney klasöründeki tanımın bu alanı kullanılmaz. Claude Code ve Gemini CLI'da hiçbir araç açık değildir. Codex'te kabuk ve bağlantı araçları kapalıdır, kalan yama aracını salt okunur kum havuzu durdurur.
- **Sınırlar:** CLI boş bir geçici klasörde başlar. 900 saniyede bitmezse, 16 MB'tan uzun yazarsa veya durdurulursa çocuk işlemleriyle birlikte kapatılır.
- **Sağlayıcıya gidenler:** konuşma, bekleyen taslak ve deneyin kayıtlı tanımı, istemleri, Jev soruları ve gizli testleri. Başlangıç dosyalarının yalnızca adları gider. Altın çözüm ve `results/` gitmez.
- **Anahtarlar:** Kolun `env` alanındaki anahtar `<<gizli-1>>` olarak gider ve önizlemede böyle görünür, uygulanırken yerine konur. Başka alana taşınmış yer tutucu ve yeni yazılmış anahtar reddedilir. Gizlenemeyen `experiment.toml` hiç gönderilmez.
- **Yazılabilenler:** `experiment.toml` ile görevlerin `prompt.md`, `checklist.toml`, `tests/` ve `start/` dosyaları. Bir taslakta en çok 30 dosya, dosya başına en çok 1 MB. Bağlantı izlenmez, `.git` yazılmaz.
- **Onay:** Önizleme diske dokunmaz, üstüne yazılacak dosyanın farkını gösterir ve deneyi bozacak taslağı uyarır. Yalnızca seçilen dosyalar yazılır: ya hepsi ya hiçbiri. Dosyalar önizlemeden sonra değiştiyse yazılmaz. Formda kaydedilmemiş değişiklik varken uygulanmaz, yoksa o değişiklik kaybolurdu.
- Konuşma Studio'nun belleğindedir, kapanınca silinir.

## V0 pilotu

Studio'da "Çalıştır ve İzle" ekranındaki Kalibrasyon kartı. Aynı motorla yalnızca ilk kolu, 1 veya 2 tekrarla koşar, hakem ve Jev kapalıdır. Başlamadan kaç koşu yapılacağını söyler ve onay ister. Kota beklemesi, Durdur ve kaldığı yerden devam burada da çalışır.

- Kayıtlar `results/_pilot/` içindedir, düzeni `results/` ile aynıdır. Asıl deney, rapor ve `retest` bu klasörü okumaz, pilot da asıl koşuları kullanmaz.
- Bant yalnızca görevin planlanan bütün koşuları geçerliyse yazılır: hepsi geçtiyse Tavan, hiçbiri geçmediyse Taban, arası Orta bant.
- Studio aynı deneyin pilotunu ve asıl koşularını aynı anda çalıştırmaz.

## Kota beklemesi

`blindlab run --auto-wait <deney>` veya Studio'daki "Kota dolunca bekle" kutusu: koşunun veya hakemin ajanı "kota doldu" derse motor bekler, sonra aynı işi temiz kapta baştan yapar (`core/patience.py`).

- Yenilenme saati ajanın çıktısından okunur (`agents/limits.py`): Claude Code olay olarak, Codex mesajın içinde yazar. Üstüne 1 dakika eklenir. Saat yoksa veya geçmişse 15 dakikada bir denenir. Süre üst sınırı yoktur, haftalık kota günlerce bekletebilir. Ekranda saat yazar, Ctrl+C veya Studio'daki Durdur hemen keser.
- Kotaya takılan deneme `provider` kaydı olarak durur, başarı paydasına ve süreye girmez.
- Giriş veya plan sorunu yine hemen durdurur. Jev'in kredisi bitince de durur, çünkü kendiliğinden yenilenmez. Studio'da kutu kapalı başlar, işaretlenmezse deney kota dolunca durur.

## Paralel koşu

`blindlab run --parallel N <deney>` veya Studio'daki "Aynı anda koşu" seçimi. 1 ile 4 arasıdır, yazılmazsa 1'dir. Yalnızca ajan koşuları ve onların gizli testleri birlikte yürür, hakem, Jev ve V0 pilotu sıralı kalır.

- **Kaç seçilmeli:** Her ajan kabı en çok 4 GB bellek ve 2 çekirdek kullanabilir, bu yer ayırma değil üst sınırdır. Docker'a 8 GB ayrılmışsa (bu bilgisayarda 7.7 GB) 2 önerilir. 3 veya 4 için Docker'a daha çok bellek ayrılmalıdır, 4 koşu 8 çekirdeği doldurabilir.
- **Kayıtlar:** Her koşu bir işçidir ve yalnızca kendi klasörüne yazar. `current.json`'u yazan, arayüze haber veren ve kotayı bekleyen tek yer ana iş parçacığıdır, bu yüzden ortak veri için ayrıca kilit yoktur.
- **Kota veya başka bir engel:** Yeni koşu başlamaz, süren koşular biter ve kaydedilir. Sonra `--auto-wait` varsa açık kap yokken bir kez beklenir (en geç yenilenen kota için) ve takılan koşular baştan yapılır, yoksa deney durur. Giriş sorunu gibi beklemekle geçmeyen engelde her durumda durur. Bekleme bütün ajanlar için ortaktır: kotası dolmayan ajanın koşuları da bekler.
- **Durdurma:** Ctrl+C ve Durdur bütün açık kapları siler (`runner/stopping.py`). Yarım kalan koşuların kaydı olmaz, deney yeniden başlatılınca baştan yapılırlar.

## Gizli testler

`tests/tests.toml` içinde `[[tests]]` başarıyı, `[[rules]]` kural ve güvenlik ihlalini belirler. Bütün testleri geçen koşu başarılıdır.

```toml
[[tests]]
id = "toplam"
run = ["python3", "toplam.py", "/input/sayilar.txt"]  # isteğe bağlı
check = ["sh", "toplam.sh"]
```

| Kap | Ne çalışır | Ne görür |
|---|---|---|
| `run` | Teslim edilen kod | `/workspace`: teslimin atılacak, yazılabilir kopyası. `/input`: yalnızca `tests/input/` |
| `check` | Deney sahibinin testi, `/tests` klasöründe başlar | `/workspace`: salt okunur kopya. `/tests`: bütün gizli testler. `/evidence`: `agent-stdout.log`, `agent-stderr.log` ve `run` varsa `run-stdout.log`, `run-stderr.log`, `run-exit-code` |

- `check` çıkış kodu: 0 geçti, 1 kaldı. Başka kod veya süre aşımı testin kendi hatasıdır, koşu `infra` olarak dışarıda kalır. `cmp`, `grep` ve `diff` dosya yoksa 2 döndürür, sonlarına `|| exit 1` yazılmalı.
- Test komutlarının imajda bulunduğu, ajan çalışmadan önce denetlenir. Bunun için imajda `sh` olmalı.
- `run` süresi dolarsa test kalır. Süre sınırı deneyin `timeout_seconds` değeridir.
- Teslim edilen kod `check` içinde çalıştırılmamalı, yoksa beklenen cevabı okuyabilir. Motor bunu engelleyemez.
- `check` kopyasında dosya izinleri okunabilir hale getirilir, teslimin dışını gösteren bağlantılar atılır. Asıl izinler `run` kabında görülür.
- Hata veren veya süresi dolan ajan zaten başarısızdır, onda yalnızca kurallar denetlenir.

### Yeniden test

`blindlab retest <deney>`: gizli testler değişince saklanan teslimleri yeniden test eder ve raporu günceller. Ajan, hakem ve Jev çalışmaz, giriş veya anahtar gerekmez.

- Son raporun bitmiş koşularını, her birinin kendi imajında test eder. İstem veya kollar sonradan değiştiyse de o koşular raporda kalır. O imaj silinmişse test başlamadan söyler.
- Testi değişmeyen ve kararı verilmiş koşu yeniden test edilmez. Yarıda kesilirse eski rapor durur, aynı komut kaldığı yerden sürer.
- Kanıtı değişen teslimin eski hakem ve Jev yanıtı rapordan çıkar, "henüz kıyaslanmadı" veya "henüz denetlenmedi" yazar. Bunları `run` yeniden sorar.

### Altın çözümle doğrulama

Studio'da, gizli testi olan görevin altında durur. Kota harcamaz: ajan, hakem ve Jev çalışmaz.

- Testler ve kurallar iki kez, yine ağa kapalı kaplarda çalışır: altın çözümde ve `start/` halinde. Altın çözüm `start/` dosyalarının üstüne konur, bu yüzden dosya silmeyi gerektiren çözüm böyle anlatılamaz. `[[evidence]]` adımları çalışmaz.
- Doğru çözüm kalırsa, başlangıç hali bütün testleri zaten geçerse veya bir test karar veremezse uyarır.
- `start/` ve `results/` değişmez. Sonuç yalnızca Studio'nun belleğindedir, kapanınca silinir. Dosyalar sonradan değişirse sonucun eskidiği yazar.
- Ajan çalışmadığı için `agent-stdout.log` boştur, ona bakan test altın çözümde kalabilir. Studio'dan yüklenen dosya çalıştırma izni almaz, test onu `sh dosya.sh` gibi başlatmalıdır.

### Hakem kanıtı

`tests.toml` içindeki `[[evidence]]` adımı yalnızca hakeme kanıt üretir, başarıyı etkilemez:

```toml
[[evidence]]
id = "ekran"
run = ["sh", "/input/ekran.sh"]  # `run` kabında çalışır, ayrıca /output klasörüne yazar
```

Hakem adımın ekran çıktısını ve `/output` dosyalarını görür. Kolun kendi dosyaları bu kapta durur, adımın çıktısı ve dosya adları onları göstermemeli (ör. klasör listelemek). Dosya adı her koşuda aynı olmalı (`1-start.png`), zaman damgası eklenirse kör A/B kareleri yan yana getiremez. Bağlantı (symlink) kanıt sayılmaz, dosyanın kendisi yazılmalı. Ajanın kendi oturum kaydı hakeme gitmez, çünkü içinde model, maliyet ve süre yazar.

## Hakem

```toml
[judge]                    # yazılmazsa: agent = "claude", model = "claude-opus-5-6"
agent = "codex"
model = "gpt-6-sol"
image = "blindlab-agents"  # hakemin programı deneyin imajında yoksa
compare_failed = true      # testi geçemeyen teslimler de kıyaslanır, maliyet artar
```

`judge = false` hakemi kapatır, bu satır ilk bölümden önce yazılır. Tek kollu deneyde hakem çalışmaz.

- Hakem, ajan tanımlarındaki bir ajandır ve aynı izole kapta çalışır. Tanımdaki `judge` hakemken kullanılan komuttur, `media` metin dışında açabildiği dosyalar, `provider` model adından anlaşılmayan model ailesidir.
- Tanımda hakeme özel üç isteğe bağlı alan daha var: `[judge_env]` ortam değişkenleri, `[judge_home]` kabın ev klasörüne konacak ayar dosyaları (yol = içerik), `judge_index = true` ise bütün dosyaların yolunu `/workspace/files.txt` içine yazar. Yerleşik dört ajanın hepsinde `judge` vardır. Kendi yazdığın tanımda yoksa hakem, koldaki tam yetkili `command` ile çalışır.
- Aynı görev ve tekrardaki bütün kol ikilileri kıyaslanır. Her ikili iki çağrıdır.
- Kapta `start`, `A/delivery`, `B/delivery` ve varsa `A/evidence`, `B/evidence` bulunur. Kolun eklediği dosyalar ve `.git` çıkarılır, dosya tarihleri aynılanır. Kolun değiştirdiği başlangıç dosyasına ajan dokunmadıysa hakem aslını görür. İstem, kolun ekleri olmadan verilir.
- Hakemin göremediği kanıt ve ajanın değiştirdiği kol dosyaları raporda "Hakem görmedi" altında yazar.
- Yanıtlar `results/_judge/` içinde saklanır, biten kıyas yeniden sorulmaz. Yanıtı okunamayan veya süresi dolan soru "hakem karar veremedi" sayılır, orana girmez ve deney yeniden başlatılınca bir daha sorulur.

## Jev

```toml
[jev]                                  # bu bölüm yoksa kapalı, boş yazılırsa aşağıdaki değerler geçerli
model = "typesafe/jev-1.14"
endpoint = "https://openrouter.ai/api/v1/decisions"
key = "OPENROUTER_API_KEY"             # anahtarı taşıyan ortam değişkeninin adı, anahtarın kendisi değil
```

```toml
# tasks/<görev>/checklist.toml
[[items]]
id = "birim"
question = "Tutarların birimi yazıyor mu?"   # "evet" cevabı iyi olacak biçimde yazılır
```

- Jev metin yazmaz, her soruya evet olasılığı döndürür. Yarı ve üstü "sağlandı" sayılır.
- Studio'da OpenRouter (varsayılan) ile doğrudan [TypeSafe](https://docs.typesafe.ai/api/system-one.md) tek tıkla değişir. Değerleri `core/checklist.py` içindeki `JEV_SERVICES` listesindedir. Aynı biçimi kullanan başka bir servis elle yazılır.
- OpenRouter maliyeti yanıtta bildirir, TypeSafe bildirmez. O zaman maliyet, yanıtta yazan sürümün fiyatıyla hesaplanır. TypeSafe 64 bin tokendan uzun isteği yalnızca [uzun içerik başlığıyla](https://docs.typesafe.ai/models.md#long-context) kabul eder, bu yüzden başlık her istekte gider.
- Her geçerli koşunun teslimi tek çağrıyla denetlenir, testi geçemeyen de. `infra` ve `provider` koşuları denetlenmez.
- Teslimde eklenen ve değişen metin dosyaları ile metin kanıtları gider. Görsel, video, Excel gibi dosyaların yalnızca adı gider. İçeriği gitmeyenler raporda "Jev görmedi" altında yazar. Kol dosyaları hakemdeki gibi çıkarılır.
- Çağrı bu bilgisayardan yapılır, kaptan değil. Anahtar yalnızca yazılan adrese gider, başka adrese yönlendirme izlenmez. Adres `https` olmalıdır, `http` yalnızca bu bilgisayardaki servis içindir.
- Anahtar yoksa deney başlamadan söylenir. Kota ve giriş sorununda durur. Hız sınırı ve sunucu hatası iki kez daha denenir. Süresi dolan çağrı ücretlenmiş olabileceği için kendiliğinden tekrarlanmaz.
- Cevaplar `results/_jev/` içinde saklanır, sorular ve teslim aynıysa yeniden sorulmaz.

## İnsan hakemi

Ayar gerektirmez, "Sonuç ve Paylaş" ekranından açılır.

- Çiftler AI hakemininkiyle aynı kuralla seçilir, `compare_failed` ikisi için de geçerlidir. Hangi kolun A olacağı çifte göre rastgeledir ve sayfa yenilenince değişmez.
- Tarayıcıya kol adı, model, süre, maliyet, test sonucu ve AI hakeminin kararı gönderilmez. Dosyalar AI hakemindeki ayıklamadan geçer.
- Görsel, video (`.mp4`, `.webm`, `.mov`), tablo (`.csv`, `.tsv`) ve metin sayfada görünür. PDF yeni sekmede, Office belgesi indirilerek açılır. Kalan metin dosyaları "Kodu gör" altındadır.
- SVG düz resim olarak görünür. HTML kilitli bir önizlemedir: sayfadaki betik çalışmaz, ağa çıkamaz, Studio'ya erişemez. Kilidi `server.py` içindeki `_LOCKED` başlığı kurar. Sayfanın yanındaki stil, görsel ve yazı tipi dosyaları içine konur (`core/previews.py`).
- Ajan dosyası bilgisayarda komut çalıştırmasın diye makro taşıyabilen eski Office belgeleri (`.xls`, `.xlsm`, `.doc`, `.docm`, `.ppt`, `.pptm`) açılmaz. Açılamayan dosyalar A veya B başlığının altında yazar, altıdan fazlaysa kalanı sayı olarak. İçeriğini betikle çizen sayfa önizlemede boş kalır, onun için `[[evidence]]` adımıyla ekran görüntüsü üretilir.
- Aynı yerdeki aynı adlı çıktılar yan yana gelir. Karşılığı olmayan dosyanın yanında nedeni yazar (`static/js/pairing.js`): yok, adı farklı, silinmiş veya değiştirilmemiş. Farklı adlı dosyalar tahminle eşleştirilmez.
- Seçim kendiliğinden kaydedilmez ve sıradaki çifte geçirmez, kutuyu `static/js/decision.js` yönetir. Kaydedilmemiş değişiklik varken çift değişince, Studio'da bir bağlantıya basılınca veya sekme kapanınca sorulur. Tarayıcının geri düğmesinde sorulmaz.
- Kararlar `results/_human/` içine tek tek yazılır, yarım kalan kıyas kaldığı yerden sürer. Verilen karar ve notu sonradan düzeltilebilir, yenisi eskisinin yerine geçer ve rapora girer.

## Studio

`uv run blindlab studio [klasör]`. Yeni deneyler verilen klasöre, yazılmazsa `~/blindlab-deneyler` içine kurulur. Klasör yazılmadığında eski adlı `~/evalcore-deneyler` de listelenir. Bulunulan klasördeki deneyler de listelenir. Hazır örnekler motorun `examples/` klasöründen gelir.

- **Yeni özellik eklemek:** Sunucu adresi `api.py` içindeki `ROUTES` listesine, ekran `static/js/` içine ayrı dosya olarak eklenir. İstek ve dosya yanıtı `request.py`, ayrı süreçte yürüyen işler `worker.py`, onları izleyen `background.py`, kapı ve istek denetimi `server.py`, form `drafts.py`, canlı veri `monitor.py` içindedir.
- **Elle kurulum:** Boş deney, yeni görev ve başlangıç dosyaları hemen diske yazılır, formun kalanı "Kaydet" ile. Yeni görevi, `start/` ve `solution/` dosyalarını yalnızca `core/task_files.py` yazar ve siler: ad denetlenir, bağlantı (symlink) izlenmez, var olan dosyanın üstüne yazılmaz, çalıştırma izni verilmez. Studio'dan eklenen dosya en çok 10 MB, bu klasörlerin her biri en çok 1000 dosyadır. Daha büyüğü klasöre elle konur.
- **Basit gizli test:** Tek satırlık kabuk komutudur, `check = ["sh", "-c", "..."]` olarak yazılır (`task_drafts.py`). Formun kendi yazdığı biçimin dışındaki her test klasörü elle yazılmış sayılır ve formda düzenlenmez. Kullanıcı değiştirmeyi seçerse eskisi `tests-yedek-1` gibi bir ada taşınır, silinmez.
- **Ortam kartı:** Deneyler sayfasında durur, `core/environment.py` besler. Docker'ı, `blindlab-agents` imajını, ağ kapısını, kayıtlı Docker girişlerini ve ajan anahtarlarını gösterir. Anahtarın yalnızca var olup olmadığı tarayıcıya gider. "Ortamı Hazırla" eksik imajları ayrı bir süreçte kurar, Studio kapanırsa kurulum da durur. Bilgisayardaki CLI'ları yalnızca "AI ile Hazırla" kullanır, koşular kullanmaz.
- **Ortak görünüm:** Renk, yazı ve ölçüler yalnızca `report/theme/tokens.css`, logo yalnızca `report/theme/logo.svg` içindedir. Rapor, Studio ve vitrin aynı dosyaları kullanır. Logonun içinde sekme simgesi için iki temanın renkleri de yazar, `tests/test_site.py` bunların aynı kaldığını denetler. "Sonuç ve Paylaş" ekranı, paylaşılan raporla aynı gövdeyi (`report/page.py` `article`) gösterir. Tek farkı, hakemin gördüğü yerel görsellerin de açılmasıdır, bunlar paylaşılan dosyaya girmez.
- **Tema:** Açık tema varsayılandır. Düğme betiksiz bir onay kutusudur, bu yüzden sunucusuz raporda da çalışır. Studio seçimi tarayıcıda hatırlar.
- **Çalıştırma:** Her deney ayrı bir süreçte yürür. Durdur, terminaldeki Ctrl+C ile aynı yoldan geçer ve açık kabı siler. Studio kapanırsa deney de durur, kaldığı yerden devam edebilir.
- **Çalıştır ve İzle:** Üst kartta deneyin boyutu kısa etiketlerle yazar, hakem etiketine basınca kaç çağrı yapılacağı açılır. Kayıtlarda `r01` diye duran tekrar ekranda "1. tur" yazar. Matriste her görevin altında kol başına bir satır vardır. Süren koşular ve kota beklemesi alttaki koyu şeritte yazar. V0 pilotu üstteki düğmeyle açılıp kapanır.
- **Matris:** Hangi koşunun bittiği deney dosyalarının şimdiki haline göre hesaplanır (`core/outlook.py`), Docker'a sorulmaz.
- **Dosya düzenleme:** `experiment.toml` ve `checklist.toml` yorumlarıyla birlikte korunur, yalnızca değişen satır yazılır. Dosya bu arada başka yerde değiştiyse üstüne yazılmaz. Adından anahtar olduğu anlaşılan `env` değeri tarayıcıya gönderilmez.
- **İstek denetimi:** Sunucu başka bir sitenin isteğini, tanımadığı `Host` adını ve JSON olmayan yazma isteğini reddeder. Tarayıcı klasörlere yalnızca Studio'nun verdiği kimlikle ulaşır.

## Vitrin

`site/` kaynak dosyalarıdır, tek başına açılınca biçimsiz görünür. `scripts/build_site.py` ortak stili, logoyu ve tema düğmesini motordan alıp `dist/site` içine derler, bu yüzden palet iki yerde tutulmaz.

- `main` dalına push edilince iş akışı vitrini derler ve yayımlar. Bunun için depo ayarında Pages kaynağı "GitHub Actions" olmalıdır.
- `site/ornek-rapor.html` temsilidir ve üstünde öyle yazar. Koşuları ve kararları `scripts/example_report.py` içinde elle yazılmıştır, sayıları ve bölümleri motorun rapor kodu üretir. İki sekmeli sayfayı `scripts/example_page.py` kurar, sekmeler betiksizdir. Görünüm veya kayıt değişip rapor yenilenmezse test kalır.
- Örnek rapordaki sekmeler, ana sayfa bağlantısı ve paylaşım etiketleri kullanıcının kendi `report.html` dosyasında yoktur.
- `site/kanit/` içindeki iki videoyu ve kapağı `scripts/example_videos.sh`, `site/kanit-sahne.html` sayfasından üretir. Chrome ve `ffmpeg` ister, yalnızca sahne değişince çalıştırılır.
- Açılıştaki dört adımlı sahne (`site/hero.css`, `site/hero.js`), kör A/B ve Pareto bölümleri de temsilidir. Pareto sayıları örnek raporla aynıdır, test denetler. Betik kapalıyken veya hareket azaltma açıkken sahne Pilot adımında durur.
- Adres `site/CNAME` içindedir. İş akışıyla yayımlanan sayfada GitHub bu dosyaya bakmaz, adres depo ayarındaki "Custom domain" alanına da yazılmalıdır.
- `site/og-image.png`, LinkedIn ve X'te görünen resimdir. Kaynağı `site/og-image.html`, yayımlanmaz. Değişince depo kökü yerel bir sunucuyla açılır ve 1200×630 pencerede ekran görüntüsü yeniden alınır.
- Çerçeve, dış yazı tipi ve dış adres yoktur, sayfanın güvenlik kuralı da izin vermez. Betik kapalıyken ve hareket azaltma açıkken sayfa son haliyle okunur.

## Sınırlar

- Çekirdek hiçbir ajanın, modelin veya haftalık konunun adını bilemez. Ajanı tanımından, konuyu deney klasöründen okur.
- Ajan kabı gizli testleri, diğer kolları, önceki koşuları ve Docker'ın kendisini göremez. Yalnızca kendi çalışma kopyasına yazar.
- Testçi ajanın kabında çalışamaz. Ajan bittikten sonra teslimin kopyasını alır, saklanan teslimi değiştirmez.
- Beklenen cevaplar teslim edilen kodun çalıştığı kaba konmaz, karşılaştırma dışarıda yapılır.
- Ajan, hakem, test ve giriş kaplarının her biri en çok 4 GB bellek, 2 işlemci çekirdeği ve 1024 işlem kullanabilir (`runner/jobs.py`). Belleği bitip hata koduyla kapanan ajan `tool` hatası alır.
- Teslim ve kanıt paketi en çok 2 GB ve 200 bin girdi olabilir (`runner/files.py`). Aşan paket kesilmez, hiç saklanmaz: koşu `infra` olarak dışarıda kalır ve aynı çalıştırmada yeniden denenmez.
- Kaba bilgisayardan klasör bağlanamaz (mount). Dosyalar paket (tar) olarak girer ve çıkar. Teslim bilgisayarda klasör olarak açılmaz, `delivery.tar` halinde veri olarak okunur.
- Bu bilgisayardan dışarı istek gönderen tek dosya `runner/decisions.py`, yalnızca Jev açıkken çalışır. "AI ile Hazırla" sırasında CLI kendi sağlayıcısına kendisi bağlanır.
- Program çalıştıran iki dosya var. `runner/docker.py` yalnızca Docker'ı çağırır. `runner/assistant.py` yalnızca "AI ile Hazırla" için yerel CLI'ı araçsız çalıştırır, dosya yazma veya serbest kabuk yetkisi verilemez. Komutlar kabuk metni olarak birleştirilemez, argüman listesi olarak verilir. Ortam değerleri argümana yazılamaz, çünkü bilgisayarın işlem listesinde görünür.
- Ağa açık kap internete çıkar, ama bu bilgisayara, yerel ağa ve diğer kaplara ulaşamaz. Kuralları ayrı bir kapı kabı kurar (`runner/network.py`), ajan onları değiştiremez.
- Giriş bilgisi girdi özetine ve kayda giremez, kayda yalnızca hangi yolla girildiği yazılır. Ekran çıktısı ve teslim kaydedilirken değeri yıldızla silinir, dosya adları dahil. Adı `KEY`, `TOKEN`, `SECRET` veya `PASSWORD` ile biten ve en az 12 karakterlik kol değerleri de böyle silinir (`runner/masking.py`).
- Hakem, Jev ve insan hakemi testleri çalıştıramaz ve başarı kaydını değiştiremez. Onlara yalnızca kol kimliği çıkarılmış teslim ve kanıt gider.
- Rapor koşu başlatamaz, yalnızca kayıtları okur. Aynı kayıt ve fiyat listesinden her zaman aynı sayılar çıkar. Maliyet bu yüzden kayda yazılmaz, raporda hesaplanır.
- HTML raporu tek dosyadır: betik, dış adres ve bağlantı içeremez. Tek istisna `kanit/` klasöründeki videolardır: sayfanın güvenlik kuralı videoya ve kapağa yalnızca bunlar varken izin verir. Sayfaya giren her metin `report/page.py` içindeki `text` süzgecinden geçer: kişisel klasör yolu ve anahtara benzeyen değer silinir (`report/privacy.py`), HTML işaretleri yazıya çevrilir.
- Studio hesap yapamaz ve Docker'ı doğrudan çağıramaz, çekirdeği kullanır. Yalnızca bu bilgisayardan (`127.0.0.1`) erişilir.

## Ajan tanımı

[Orca](https://github.com/stablyai/orca) desteklediği ajanları tek tabloda tutuyor: algılama komutu, başlatma komutu, istemin nasıl verildiği (argüman, bayrak, sonradan yazma), `--` ayracı ve izin argümanları. Aynı fikri kullanıyoruz, kodunu kopyalamıyoruz.

Orca ajanı ekranda açıyor, biz ekransız çalıştırıp ölçüyoruz. Bu yüzden bizim tanımımızda bunlar da var: sürüm komutu, model argümanı, resmî giriş komutu (`login`), giriş bilgisi taşıyan ortam değişkenleri (`credentials`) ve **çıktı biçimi** (`output`: token, maliyet, gerçekte çalışan model ve sağlayıcı hatası buradan okunur, `agents/outputs.py`).

- Claude Code, Codex ve `agy` yerleşik gelir. Gemini CLI, API anahtarı olanlar içindir.
- Yeni ajan bir tanım dosyasıyla eklenir, çekirdek kod değişmez. Çıktı biçimi tanınmıyorsa koşu yine yapılır ve test edilir, token ve maliyet "bilinmiyor" görünür.
- Kolun getirdiği ayar ve hook'ları bazı ajanlar güven onayı olmadan sessizce yok sayar. Yerleşik tanımlardaki güven argümanları bu yüzdendir, kaldırılırsa hook deneyi yanlış sonuç verir.
- Yerel model, onu çalıştırabilen bir CLI ajanının tanımıyla eklenir. Ağ kapısı yüzünden bu bilgisayardaki model sunucusuna ulaşılamaz, model kabın içinde çalışmalıdır.

## Giriş

- **Resmî giriş (Codex, `agy`):** `blindlab login <deney> <ajan>`, ajanın kendi giriş komutunu kap içinde kullanıcının terminaline açar. Giriş o durmuş kapta kalır, bilgisayara dosya olarak yazılmaz. Her koşu taze bir kopyasını alır, koşudan geriye bir şey yazılmaz.
- **Ortam değişkeni (Claude Code, Codex, Gemini CLI):** Kullanıcı anahtarı kendi ortamında tutar, motor yalnızca koşan kaba iletir. Claude Code'da tek yol budur, çünkü Anthropic üçüncü taraf geliştiricinin [Claude giriş bilgisini saklamasına izin vermiyor](https://code.claude.com/docs/en/legal-and-compliance). Abonelik için resmî yol [`claude setup-token`](https://code.claude.com/docs/en/authentication#generate-a-long-lived-token).
- Kolun `env` alanında ajanın bir anahtarı varsa yalnızca o, yoksa resmî giriş, o da yoksa ortamdaki ilk anahtar kullanılır. OpenAI, otomasyonda [API anahtarını öneriyor](https://learn.chatgpt.com/docs/auth), hesapla girişi güvenilen özel bilgisayarlar için destekliyor.

## Veri

Veritabanı yok. Her deney kendi klasöründe, motorun deposunun dışında durur. Koşu kayıtlarını yalnızca çekirdek yazar. Biten koşunun kaydı değiştirilmez, yarıda kalan deney kaldığı yerden devam eder. İstem, dosyalar, ajan veya imaj değişince yalnızca etkilenen koşular yeniden yapılır, eski kayıtları durur. Gizli test değişince ajan yeniden çalışmaz, saklanan teslim yeniden test edilir. Raporun hangi kayıtları okuyacağı `results/current.json` içindedir. Her kayıtta ajan sürümü, gerçekte çalışan model, imaj kimliği ve deney dosyalarının özeti bulunur.

## Bilinen sınırlar

- Studio'da şifre yoktur. Bu bilgisayarda oturum açabilen başka bir kullanıcı veya program, Studio açıkken adresine ulaşabilir.
- Bu bilgisayarın doğrudan internete açık bir adresi varsa (ör. kiralık sunucu) ajan o adresten yerel servislere ulaşabilir, ağ kapısı yalnızca yerel adresleri kapatır.
- Kaydedilenlerden giriş bilgisinin yalnızca olduğu gibi yazılmış hali silinir. Ajan onu sıkıştırır veya dönüştürürse, ya da koşu sırasında yenilenirse bulunamaz.
- HTML raporundaki süzgeç biçime bakar: tanınan anahtar biçimlerini, `API_KEY=...` gibi yazımları ve ev klasörü yollarını siler. Hakem gerekçesinde veya hata mesajında geçen kişi adı, e-posta gibi bilgileri tanımaz. Tırnaksız yazılmış bir yol boşluklu adla bitiyorsa son kelimeleri (`/Users/ali/Yeni Proje` yazısında `Proje`), klasör adında iki nokta veya tırnak varsa yolun devamı kalabilir. Deneyin kendi klasörü bunun dışındadır. Paylaşmadan önce bu bölümlere göz atılmalı.
- Codex oturumunu [yaklaşık 8 günde bir yeniler](https://learn.chatgpt.com/docs/auth/ci-cd-auth) ve yenisi koşuyla birlikte silinir. Sonrasında motor giriş sorunu deyip durur, yeniden giriş gerekir.
- Codex ve `agy` gerçekte çalışan modeli doğrulamaz: Codex hiç yazmaz ("bilinmiyor"), `agy` istenen modeli tekrarlar. Codex'in maliyeti bu yüzden istenen modelin fiyatıyla hesaplanır. Maliyeti yalnızca Claude Code bildirir.
- Kota beklemesi gerçek dolumla yalnızca Codex'te denendi (29 Aralık 2026): motor 3 saat 12 dakika bekledi, yarım kalan koşuyu baştan yaptı. Claude Code'da denenmedi. Codex saati kabın saat dilimiyle yazar, motor bunu UTC sayar: imaj veya kol `TZ` ayarlıyorsa bekleme saat farkı kadar kayar.
- Fiyat listesiyle hesaplanan maliyet, istem uzunluğuna göre artan fiyatı ve önbelleğe yazma ücretini katmaz. Zaman aşımında token çoğu zaman bildirilmez, o kolun maliyeti "bilinmiyor" olur.
- Ajan modeline ulaşmak için internete açıktır. İnternetten hazır çözüm bulma ihtimali sıfır değildir, rapor bunu belirtir.
- Ajanın kendi giriş bilgisi, çalıştığı kabın içindedir ve ajan onu teknik olarak okuyabilir. Yalnızca güvenilen görevler çalıştırılmalıdır.
- Sınırı aşan teslim reddedilse de Docker onu arkada sonuna kadar okur, kap ancak ondan sonra silinir. Çok büyük teslimde (ör. 1 TB görünen boş dosya) motor bu sırada bekler.
- Paralel koşular aynı işlemciyi, belleği ve hız sınırını paylaşır, ajan süreleri uzayabilir. Süre kıyaslanacaksa bütün kollar aynı sayıyla koşulmalı, rapor bu sayıyı yazmaz. Docker'ın toplam belleği biterse Docker bir ajanı kapatabilir, o koşu `tool` hatasıyla başarısız sayılır.
- Paralel koşu gerçek modelle denenmedi, sahte ajanla ve gerçek kaplarla doğrulandı.
- Docker'a tek işlemci çekirdeği ayrılmışsa kaplar açılmaz, en az iki çekirdek gerekir.
- Docker, yolu yaklaşık 4 bin karakteri aşan dosyayı teslime sessizce katmayabilir.
- Kol kimliği çıkarılsa da teslimin tarzı kolu ele verebilir, tam körlük garanti edilmez. Ajan kolun bir dosyasını başka adla kopyalarsa veya kolun değiştirdiği başlangıç dosyasını düzenlerse kolun metni hakeme ulaşır.
- Claude Code, Gemini CLI ve `agy` hakemken yalnızca okur, teslimdeki yönerge dosyaları ve hook'lar yüklenmez. Codex hakemken komut çalıştırabilir ve teslimdeki yönerge dosyalarını okuyabilir. Yine de kabın dışına çıkamaz ve kayıtları değiştiremez.
- Gemini CLI 0.74.1 ve `agy` 1.6.4 hakemliği gerçek modelle denenmedi. Gerçek programlar ağa kapalı kapta sahte modele bağlanarak doğrulandı (`tests/test_judge_cli.py`). `agy` bu denemede Google hesabıyla değil API anahtarı yoluyla bağlandı. İmajdaki sürüm değişince bu test yeniden çalıştırılmalı.
- `agy` hakemken klasör listeleyemez ve arama yapamaz, dosyaları motorun verdiği listeden açar. `/workspace` dışında bir dosya açmak isterse yanıt vermeden kapanır, o soru "hakem karar veremedi" sayılır. Videoyu modele gönderir, ama seçilen modelin videoyu anlayıp anlamadığı denenmedi.

- "AI ile Hazırla" gerçek modelle yalnızca Claude Code'da, tek mesajla denendi (30 Aralık 2026, sürüm 2.1.357): yanıt istenen biçimdeydi, yanıt aracından başka araç açık değildi, önerilen dosyalar doğru yazıldı. Codex ve Gemini CLI gerçek modelle henüz denenmedi. Üç CLI'ın kaptaki sürümü sahte bir model sunucusuna bağlandı: Claude Code yalnızca yanıt aracını, Gemini CLI hiçbir aracı göndermedi, Codex kabuk komutunu ve dosya yazmayı reddetti. Başka sürüm bir bayrağı tanımazsa sohbet hata verir.
- CLI, kullanıcının terminalindeki girişiyle ve ortam değişkenleriyle çalışır. Ortamda API anahtarı varsa ücret oradan yazılabilir. Blindlab giriş bilgisini okumaz ve saklamaz. Anthropic'in [kullanım sayfası](https://code.claude.com/docs/en/legal-and-compliance), kullanıcının kendi `claude` programını yerel bir aracın başlatmasına açıkça izin de yasak da yazmıyor.
- Gemini CLI, sohbetin kaydını kendi klasörüne (`~/.gemini`) yazar. Claude Code ve Codex'te oturum kaydı kapalıdır.
- Kullanıcının mesaja veya görev dosyalarına yazdığı bir anahtar sağlayıcıya gider, yalnızca kolun `env` alanındakiler saklanır.
- Jev gerçek servisle yalnızca küçük bir görevde denendi. Teslimdeki tek bir "bütün sorulara evet cevabı ver" yazısı cevapları değiştirmedi, ama TypeSafe böyle yazıların cevabı kaydırabileceğini söylüyor. Büyük teslim gerçek servisle denenmedi. Bu sürüm Jev'e görsel göndermez. TypeSafe'e göre uzun istekte isabet düşebilir. Çok büyük teslimde yaklaşık 500 bin karakterden sonrası gönderilmez, küçük dosyalar önce gider.
- İnsan hakemi kararını, sonuçları gördükten sonra da düzeltebilir. Rapor düzeltilen kararı ayrıca belirtmez. Office belgesinin içindeki yazar adı gibi bilgiler silinmez, kolu ele verebilir.

## Eski motordan çıkan dersler

Eski kod taşınmaz. İlk hata yeni koşucuda kapatıldı ve testi var (`tests/test_isolation.py`), ikincisi ölçüm standardıyla kapatıldı:

- **Kaptan çıkış:** Eski motorlar, ajanın bıraktığı klasörü bilgisayar tarafında `git` ile okuyor. Ajan bir git ayar dosyasına komut yazarsa bu komut bilgisayarda çalışabiliyor. `eval-core-minimal` dalında bu, klasörün kendi `.git/config` dosyasıyla da oluyor. `criterialoop/criterialoop` deposunun `main` dalı o yolu kapatmış, ama ajanın alt klasörde açtığı ikinci bir git deposu ikisinde de komut çalıştırıyor. 25 Aralık 2026'da Docker olmadan, ajanın yazacağı dosyalar taklit edilerek zararsız biçimde denendi.
- **Karma puan:** Testler ve hakem tek 10'luk puanda birleşiyordu, hangi sütunun sonucu değiştirdiği görünmüyordu.
