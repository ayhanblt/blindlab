# Ürün kuralları

İş bittikten sonra da geçerli kalan kararlar. Karar değişince eskisi silinir. Tırnak içindekiler Ayhan'ın 25 Aralık 2026'da iletilen kendi cümleleridir. Tırnaksız maddeler Neon'un aktardığı kapsam veya teknik tanımdır. Ayhan bunları aynı gün yol haritasıyla birlikte onayladı.

Bu belgede **kol**, kıyaslanan seçeneklerden biridir (ör. "hook'lu" ve "hook'suz"). **Koşu**, bir kolun bir görevi bir kez yapmasıdır. **Geçerli koşu**, `infra` ve `provider` hatası yüzünden dışarıda kalmayan koşudur.

## Ürün

- Motor yalın bir çekirdektir, haftalık konunun ihtiyaçları deneyin kendi klasöründe durur. "core bir yapı olsun üzerine her hafta konumuzdaki ihtiyaçları ekleriz"
- Açık kaynaktır, başkaları da kendi araştırmasında kullanabilir. "insanların da araştırmalarını kullanabilmesiydi"
- Her şey kullanıcının bilgisayarında çalışır: yerel motor ve tarayıcıda açılan yerel Studio. Vitrin yalnızca durağan bir sayfadır, orada deney çalışmaz. "ok bana uygun."
- Studio tek komutla açılır ve üç akışı vardır: Deney Kur, Çalıştır ve İzle, Sonuç ve Paylaş. Elle kurulum tek sayfalık formdur, kullanıcıyı adım adım ilerleten bir sihirbaz yapılmaz. "studioda her adımı oluştur vs zorlayıcı geldi sanki bana" "AI ile Hazırla" bunun dışındadır, o bir sohbettir (30 Aralık 2026).
- "AI ile Hazırla" isteğe bağlıdır ve bilgisayardaki yerel CLI'ı kullanır, kota harcadığını göndermeden önce söyler. CLI dosya yazamaz ve komut çalıştıramaz, yalnızca öneri döndürür. Önerilen dosyalar kullanıcı önizleyip seçmeden diske yazılmaz (30 Aralık 2026).
- Studio ve paylaşılan rapor aynı görsel dili kullanır. Açık tema varsayılandır, koyu temaya düğmeyle geçilir. "default light olsun dark mode seçeneği de açık koyu geçişiyle yapılabilsin."
- Studio sonradan yeni parça eklenebilecek biçimde, ayrı parçalarla yazılır. "geliştirilebilir olsun bazı şeyleri eklemek isteyebiliriz bu nedenle spagetti kod olmamalı."
- Ürün tek bir sağlayıcıya bağlı kalmaz. İlk sürümde Claude Code, Codex ve Google tarafında Antigravity CLI (`agy`) yerleşiktir. Gemini CLI, API anahtarı olanlar için kalır. Yeni ajan, çekirdek koda dokunmadan bir tanım dosyasıyla eklenir. "sonradan başka sağlayıcılar yerel modeller kolayca eklenecek şekilde", "Onayla, agy ile"
  - Nedeni: Gemini CLI 18 Haziran 2026'dan beri [bireysel Google hesaplarında çalışmıyor](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/). Google, `agy`'nin [başka bir araçtan ekransız çalıştırılmasına izin veriyor](https://antigravity.google/docs/faq).
- Ürün adı Blindlab'dir. Ayhan, 28 Aralık 2026: "blindlab iyi o zaman ya onu kullanalım". Ad kodda tek yerde durur (`src/blindlab/__init__.py`). Eski adlar (CriteriaLoop, EvalCore, agent-eval-core) ürün adı olarak kullanılmaz.
- Depo Ayhan'ın kişisel hesabındadır: `ayhanblt/blindlab`. Ayhan, 28 Aralık 2026: "bu yeni yaptığımızı benim kişisel hesabıma taşıyalım." Vitrin `blindlab.dev` adresindedir (30 Aralık 2026).
- Vitrin ve Studio, teknik terim bilmeyen biri için yazılır (30 Aralık 2026).
- Vitrinin başlığı Ayhan'ındır, 31 Aralık 2026: "Modelleri ve yöntemleri tarafsızca kıyasla."
- Commit'lerde yapay zeka ortak yazar olarak görünmez, insan ortak yazarlar serbesttir (30 Aralık 2026).

## Ölçüm standardı

Tek bir karma puan (8/2 gibi) yoktur ve deney sahibi ağırlık ayarlayamaz. "kanıtlanmış ölçüm birimleri üzerinden gitmek daha iyi" ve dört sütun için "Evet bu daha mantıklı bir yaklaşım."

| Sütun | Ne gösterir | Nasıl hesaplanır |
|---|---|---|
| Başarı | `pass@1` | Her görevde başarılı koşu / geçerli koşu, sonra görevlerin ortalaması |
| | `pass^k` (tutarlılık) | k tekrarın tamamı başarılı olan görev / k geçerli tekrarı olan görev. k planlanan tekrar sayısıdır, tek tekrarda gösterilmez |
| | Kural ve güvenlik ihlali | İhlal görülen koşu / denetlenen koşu. Başarıya karıştırılmaz, yanında ayrı durur |
| Kör AI hakemi | Kazanma oranı ve kısa gerekçe | (Kazanma + beraberliğin yarısı) / geçerli kıyas. Kazanma, beraberlik ve kaybetme sayıları da görünür |
| Verimlilik | Başarı başına maliyet | Geçerli koşuların toplam maliyeti / başarılı koşu. Başarı yoksa "hesaplanamaz" |
| | Ortanca süre | Geçerli koşuların ajan süresi. Zaman aşımı, sınır süresiyle sayılır |
| Şeffaflık | Pay, payda, tekrar | Her oranın yanında sayıları, görev ve tekrar sayısı, dışarıda kalan koşular ve nedenleri |

Ölçülemeyen değer "bilinmiyor" yazılır, sıfır sayılmaz. Gösterilen her maliyet API karşılığı tahmindir ve öyle etiketlenir, Claude Code'un bildirdiği de [kendi belgesine göre tahmindir](https://code.claude.com/docs/en/agent-sdk/cost-tracking). Hakemin maliyeti ayrı gösterilir.

Maliyet bildirmeyen ajanın maliyeti, kullanıcının da güncelleyebildiği sade bir fiyat listesinden hesaplanır. Listede olmayan modelde "bilinmiyor" yazar. Ayhan, 26 Aralık 2026: "evet önerindeki gibi uygun."

Ayhan'ın 26 Aralık 2026'da onayladığı iki öneri ("tamam 2 konuda hem fikirim"):

- Bir koşunun maliyeti bile bilinmiyorsa kolun maliyeti "bilinmiyor" çıkar ve kol Pareto grafiğine girmez. Bilinen koşuların toplamı yanında alt sınır olarak yazar.
- `pass@1` yanında güven aralığı v1'de gösterilmez, ham pay ve payda yeterlidir.

### Başarıyı kim belirler

- Başarıyı yalnızca kesin sonuç veren testler belirler. Testler ajanın göremediği ve değiştiremediği ayrı bir yerde çalışır. Hakem test sonucunu değiştiremez.
- AI hakemi varsayılan olarak açıktır ve ilk sıradaki nitelik değerlendirmesidir. "ai hakemliği ilk sırada"
- Hakem iki teslimi kör kıyaslar: kolun adını, modeli, maliyeti, süreyi ve test sonucunu görmez. Aynı çift iki sırayla sorulur, iki cevap çelişirse beraberlik sayılır.
- Hakeme varsayılan olarak yalnızca iki teslimi de testi geçen çift gider. Kalanlar raporda "testten geçmediği için kıyaslanmadı" diye ayrı sayılır. Kullanıcı deney tanımında testi geçemeyen çiftleri de açabilir, maliyetin artacağı kendisine söylenir. Ayhan, 26 Aralık 2026: "alternatif bir seçenek olarak kalabilir kullanıcı planlarken bunu seçebilsin ancak maliyetin artacağını belirtelim."
- Varsayılan hakem Claude Opus 5.6'dır ve değiştirilebilir. Hakem bir kolla aynı model ailesindense kullanıcı deney başlamadan ve raporda uyarılır. Ayhan, 26 Aralık 2026: "claude testinde claude hakem olursa bu taraflı bir test olur. benim tercihim her zaman üçüncü bir göz ama kullanıcının hangi modellerle test yapacağını bilemeyeceğimiz için default opus 5.6 ve değiştirilebilir olsun."
- Hakeme log, ekran görüntüsü ve video gibi yerel kanıtlar da verilebilir. Hakemin okuyamadığı kanıt raporda "hakem görmedi" diye yazar.
- Jev isteğe bağlı eklentidir, başlangıçta kapalıdır. "jevi opsiyonel düşünmüştüm" Görevin kapalı evet/hayır maddelerini her teslimde tek tek denetler. Oranı sağlanan madde / sorulan maddedir. Maliyeti ajan ve hakem maliyetinden ayrı gösterilir. Ayhan, 28 Aralık 2026: "varsayılan jev openrouter kalabilir sorun yok typesafe seçimi önerdiğin gibi tek tıkla seçim güzel olur."
- İnsan hakemi isteğe bağlıdır ve yalnızca kör A/B karşılaştırması yapar. Puan veya form doldurmaz, üç düğme ve isteğe bağlı kısa bir not vardır. "insan hakeminde yalnızca A/B karşılaştırması tercih ederim"
- İnsan hakemi çıktı odaklıdır: önce görsel, video, tablo ve belge yan yana görünür, kod yalnızca istenirse açılır. "çıktı odaklı olsa kullanırım [...] ama kod okumam yani." SVG düz resim, HTML ise kodları çalışmayan kilitli önizleme olarak görünür. Makro taşıyabilen eski Office türleri açılmaz.
- İnsan hakeminin kararı sonradan düzeltilebilir. Ayhan, 28 Aralık 2026: "kör a/b kararları düzeltileiblir olsun ya."
- İnsan hakeminin kazanma oranı AI hakemininkiyle aynı formülle hesaplanır ve varsayılan olarak aynı çiftleri (ikisi de testi geçen) kıyaslar.
- Jev ve insan hakemi başarıya, tutarlılığa ve AI hakeminin oranına karışmaz. Raporda ayrı satır ve bölümdedir. "Şimdilik  Jev (kapalı kural kontrolü) + Çıktı Odaklı Kör A/B İnsan Hakemi böyle devam edelim."

### Hata ayrımı

Ayhan: "Calibra'dan alıp bizim standarda katabileceğimiz 3 iyi fikir bunlar ıalalım". Üç fikir: aşağıdaki beş sınıf, Pareto görünümü ve durağan HTML raporu.

| Sınıf | Anlamı | Tekrar denenir mi | Başarı paydasına girer mi |
|---|---|---|---|
| `infra` | Docker, disk veya motorun kendi hatası | Geçiciyse evet | Hayır |
| `provider` | Kota, hız sınırı, sunucu hatası, giriş sorunu | Geçiciyse evet. Giriş sorununda durur. Kotada durur, `--auto-wait` ile bekler | Hayır |
| `tool` | Kolun ajan programı, hook'u, MCP'si veya aracı bozuldu | Hayır | Evet, başarısız |
| `timeout` | Süre sınırı aşıldı | Hayır | Evet, başarısız |
| `task` | Ajan işi bitirdi ama test geçmedi | Hayır | Evet, başarısız |

Süre dolduğunda ajanın son işareti, yeniden denediği bir sağlayıcı hatasıysa koşu `timeout` değil `provider` sayılır. Yolda atlatılmış hata bunu değiştirmez. Ayhan, 25 Aralık 2026: "Say, Gemini'yi de dene"

`run --auto-wait` ile kota dolunca deney durmaz: sağlayıcının yazdığı yenilenme saatini bekler, saat yazmıyorsa 15 dakikada bir dener ve aynı koşuyu baştan yapar. Ayhan'ın kararı, 29 Aralık 2026.

Pilot (kalibrasyon) koşularının kayıtları asıl deneyin sonuçlarından ayrı tutulur, asıl sonuca sayılmaz (30 Aralık 2026). Görev pilotun sonucuna bakılarak seçildiği için aynı koşuları yeniden saymak o kolun sonucunu yanlı yapar. Pilot yalnızca ilk kolu koşar, hakem ve Jev kapalıdır. Görevin sonucu üç bantta söylenir: %100 Tavan (görev kolay olabilir), %0 Taban (görev aşırı zor veya test hatalı olabilir), arası Orta bant (kıyas için uygun).

Tekrar denenen koşunun ilk kaydı silinmez. Paydadan çıkan koşular kol kol gösterilir, çünkü bir kolda fazlaysa kıyas yanıltıcı olur.

### Pareto görünümü

Yatayda koşu başına ortalama maliyet, dikeyde `pass@1`. Bir kol, başka bir kol iki eksende de en az onun kadar iyi ve birinde daha iyiyse geride sayılır. Maliyeti bilinmeyen kol grafiğe girmez, altında listelenir. "pareto görünümünü ben de beğenmiştim"

### Dayanaklar

Sütunları ve üç Calibra fikrini Ayhan seçti. Formül, payda ve beraberlik ayrıntıları bu kaynaklara göre teknik olarak seçildi:

- `pass^k`: [tau-bench](https://arxiv.org/abs/2406.12045). `pass@1` ve temiz ortam: [Anthropic, ajan değerlendirme rehberi](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- İki sırayla sorma ve çelişkide beraberlik: [MT-Bench](https://arxiv.org/abs/2306.05685)
- Farklı ölçümleri keyfî birleştirmeme, maliyeti başarıyla birlikte raporlama: [NIST AI 800-2, ilk kamu taslağı](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.800-2.ipd.pdf)
- Hata sınıflarının adları, Pareto, HTML raporu: [Calibra](https://github.com/Swival/calibra) (MIT). Hangi sınıfın paydaya girdiği bizim tanımımızdır

## Güvenlik ve gizlilik

- Her koşu temiz bir Docker kabında başlar. Bitince kap, geçici ev klasörü ve çalışma kopyası silinir, yalnızca deney kaydı kalır.
- Ajanın ürettiği hiçbir şey bilgisayarda doğrudan çalıştırılmaz. Ajanın klasöründe `git` çalıştırmak da buna dahildir, çünkü ajan git ayarına komut yazabilir.
- Bu bilgisayarda, kap dışında çalışan tek ajan programı "AI ile Hazırla" sohbetindeki CLI'dır. Araçları kapalıdır, önerdiği dosyalar yalnızca saklanır ve ancak kapta çalışır.
- Giriş, her ajanın kendi resmî giriş akışıyla yapılır. Motor şifre veya anahtar istemez, loga ve rapora yazmaz.
- Paylaşılan HTML raporu kendi başına açılır. Kullanıcı video eklediyse yanındaki `kanit/` klasörüyle birlikte paylaşılır (31 Aralık 2026). İçinde anahtar, kişisel klasör yolu ve ham oturum kaydı bulunmaz.

## Eski çalışmaların korunması

"eval-core-minimal i koruyalım" ve "geçmiş deneyleri koruruz hatta gptnin müdahalelerini temizleriz"

- GPT ile yazılan motorun kodu Blindlab'e taşınmaz. `ayhanblt/blindlab` deposunun `main` dalında o kod da geçmişi de yoktur.
- `eval-core-minimal` dalına dokunulmaz, yeni depoya olduğu gibi taşınır. Ayhan, 28 Aralık 2026: "Şimdi eval-core-minimal’e dokunmayın o kalacak."
- Eski dallar silinmez ve geçmişleri yeniden yazılmaz. Yayımlanmış deneyler motoru commit numarasıyla indiriyor:
  - `hooks-guardrails-eval` ve `context-rules-memory-eval`: `1ed914d`, `ayhanblt/blindlab` deposunun `eval-core-minimal` dalında durur.
  - `sdd-artifacts-planning-eval`: `514c384`, `ayhanblt/blindlab` deposunun `engine-514c384` dalında durur.
  - Üç deneyin 28 Aralık 2026'dan önceki commit'leri motoru hâlâ `criterialoop/criterialoop` veya ona yönlenen `ayhanblt/agent-eval-core` adresinden indirir.
- `criterialoop/criterialoop` en son silinir: önce üç deney yeni depoya yönlendirilir ve kurulabildikleri doğrulanır. Daha önce silinirse üçü de kurulamaz. Ayhan, 28 Aralık 2026: "önce ayhanblt/blindlab ı oluşturalım eval-core-minimal branchini de alarak, sonra geçmiş koşuların hepsini buraya yönlendirelim. en son criterialoop u komple silelim."

## Bilerek yapmadıklarımız (v1)

- Vaka bankası. "vaka bankası oluştur [...] zorlayıcı geldi sanki bana"
- Chrome eklentisi. "ilk etapta chrome eklentisine bence de gerek yok"
- Bulutta deney çalıştırma, merkezi hesap ve veritabanı.
- `pass@1` için güven aralığı.
- 60 binlik sentetik simülasyonlar ve karmaşık istatistik sihirbazları.
- Çekirdeğe gömülü haftalık konu kodu (SDD, hook gibi).
- Çekirdeğe gömülü tarayıcı veya video aracı. Gerekirse deney kendi klasöründe getirir.

## Henüz karar verilmedi

- **`eval-regression` dalı yayımlansın mı?** Bu dalda `514c384` sonrasında 31 commit var. İlk 16'sı (`19ea7cf`'ye kadar) `criterialoop/criterialoop` adresinden commit numarasıyla açılabiliyor, son 15'i hiç yayımlanmadı. Yeni depoya yalnızca deneyin kullandığı `514c384` taşınır. Dal Ayhan'ın bilgisayarında durur, silinmemeli.
