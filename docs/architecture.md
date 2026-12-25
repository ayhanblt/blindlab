# Mimari

Teknoloji, ana parçalar ve aralarındaki sınırlar. Testçi, Hakem, Rapor ve Studio henüz yazılmadı, sıraları `docs/work/roadmap.md` içinde.

## Teknoloji

Motor Python 3.12+ ve `uv`, çalışırken ek paket kullanmaz. İzolasyon Docker. Studio motorun içinden sunulan durağan sayfa olacak, kullanıcı ayrıca Node kurmayacak.

## Parçalar

| Parça | Ne yapar | Klasör |
|---|---|---|
| Çekirdek | Deney tanımını okur, koşu planını çıkarır, sırayı ve kayıtları yönetir | `src/evalcore/core` |
| Koşucu | Her koşu için temiz Docker kabı açar, ajanı çalıştırır, teslimi ve oturum kaydını dışarı alır, kabı siler | `src/evalcore/runner` |
| Ajan tanımları | Her CLI ajanı için komut, argüman ve çıktı biçimi | `src/evalcore/agents` |
| Testçi | Teslimin kopyasını ayrı ve ağa kapalı bir kapta gizli testlerle sınar | |
| Hakem | Kör A/B kıyası. AI hakemi varsayılan, Jev ve insan hakemi eklenti | |
| Rapor | Kayıtlardan dört sütunu, Pareto görünümünü ve durağan HTML raporunu üretir | |
| Studio | Aynı motoru tarayıcıdan kullandıran ince yerel arayüz | |

## Akış

Deney klasörü → Çekirdek (plan) → Koşucu + ajan → teslim ve kanıt → Testçi → Hakem → Rapor

Deney klasöründe görevler, başlangıç dosyaları, gizli testler ve kollar durur. Bir kol yalnızca farkını tanımlar: eklenen dosyalar, istem metni, ortam değişkeni, ajan veya model. Hook, kural, hafıza ve yöntem deneylerinin hepsi bununla kurulur.

**Görsel ve video kanıtı:** Ekran görüntüsünü veya videoyu deneyin kendi test adımı, bu bilgisayardaki kapta üretir ve kanıt klasörüne yazar. Hakem dosyayı buradan alır, web sitesi veya Chrome eklentisi araya girmez. Hakem bulutta çalışan bir modelse seçilen kanıtlar o modelin sağlayıcısına gider, Studio bunu çalıştırmadan önce gösterir.

## Deney klasörü

Çalışan örneği `examples/merhaba`.

- `experiment.toml`: imaj, tekrar sayısı, süre sınırı ve kollar
- `tasks/<görev>/prompt.md` ve `start/`: istem ve başlangıç dosyaları
- `agents/<ajan>.toml`: ajan tanımı
- `results/`: motorun yazdığı kayıtlar

## Sınırlar

- Çekirdek hiçbir ajanın, modelin veya haftalık konunun adını bilemez. Ajanı tanımından, konuyu deney klasöründen okur.
- Ajan kabı gizli testleri, diğer kolları, önceki koşuları ve Docker'ın kendisini göremez. Yalnızca kendi çalışma kopyasına yazar.
- Testçi ajanın kabında çalışamaz. Ajan bittikten sonra teslimin kopyasını, salt okunur olarak alır.
- Beklenen cevaplar teslim edilen kodun çalıştığı kaba konmaz, karşılaştırma dışarıda yapılır.
- Kaba bilgisayardan klasör bağlanamaz (mount). Dosyalar paket (tar) olarak girer ve çıkar. Teslim bilgisayarda klasör olarak açılmaz, `delivery.tar` halinde veri olarak okunur.
- Program çalıştıran tek dosya `runner/docker.py`. Komutlar kabuk metni olarak birleştirilemez, argüman listesi olarak verilir.
- Hakem testleri çalıştıramaz ve başarı kaydını değiştiremez. Ona yalnızca kol kimliği çıkarılmış teslim ve kanıt gider.
- Rapor koşu başlatamaz, yalnızca kayıtları okur. Aynı kayıttan her zaman aynı sayılar çıkar.
- Studio hesap yapamaz ve Docker'ı doğrudan çağıramaz, çekirdeği kullanır. Yalnızca bu bilgisayardan (`127.0.0.1`) erişilir.

## Ajan tanımı

[Orca](https://github.com/stablyai/orca) desteklediği ajanları tek tabloda tutuyor: algılama komutu, başlatma komutu, istemin nasıl verildiği (argüman, bayrak, sonradan yazma), `--` ayracı ve izin argümanları. Aynı fikri kullanıyoruz, kodunu kopyalamıyoruz.

Orca ajanı ekranda açıyor, biz ekransız çalıştırıp ölçüyoruz. Bu yüzden bizim tanımımızda bunlar da var: sürüm komutu, model argümanı, resmî giriş komutu ve **çıktı biçimi** (token, maliyet ve gerçekte çalışan model buradan okunur).

- Claude Code, Codex ve `agy` yerleşik gelir. Gemini CLI, API anahtarı olanlar içindir.
- Yeni ajan bir tanım dosyasıyla eklenir, çekirdek kod değişmez. Çıktı biçimi tanınmıyorsa koşu yine yapılır ve test edilir, token ve maliyet "bilinmiyor" görünür.
- Yerel model, onu çalıştırabilen bir CLI ajanının tanımıyla eklenir.

## Veri

Veritabanı yok. Her deney kendi klasöründe, motorun deposunun dışında durur. Koşu kayıtlarını yalnızca çekirdek yazar. Biten koşunun kaydı değiştirilmez, yarıda kalan deney kaldığı yerden devam eder. İstem, dosyalar, ajan veya imaj değişince yalnızca etkilenen koşular yeniden yapılır, eski kayıtları durur. Her kayıtta ajan sürümü, gerçekte çalışan model, imaj kimliği ve deney dosyalarının özeti bulunur.

## Bilinen sınırlar

- Ağa açık bir kap, Docker Desktop'ta bu bilgisayarda çalışan yerel servislere de (`host.docker.internal`) ulaşabilir. Gerçek ajanlar 1b'de bağlanmadan önce çözülecek. Sahte ajanın ağı kapalıdır.
- Ajan modeline ulaşmak için internete açıktır. İnternetten hazır çözüm bulma ihtimali sıfır değildir, rapor bunu belirtir.
- Ajanın kendi giriş bilgisi, çalıştığı kabın içindedir ve ajan onu teknik olarak okuyabilir. Yalnızca güvenilen görevler çalıştırılmalıdır.
- Docker, yolu yaklaşık 4 bin karakteri aşan dosyayı teslime sessizce katmayabilir.
- Kol kimliği çıkarılsa da teslimin tarzı kolu ele verebilir, tam körlük garanti edilmez.

## Eski motordan çıkan dersler

Eski kod taşınmaz. İlk hata yeni koşucuda kapatıldı ve testi var (`tests/test_isolation.py`), ikincisi ölçüm standardıyla kapatıldı:

- **Kaptan çıkış:** Eski motorlar, ajanın bıraktığı klasörü bilgisayar tarafında `git` ile okuyor. Ajan bir git ayar dosyasına komut yazarsa bu komut bilgisayarda çalışabiliyor. `eval-core-minimal` dalında bu, klasörün kendi `.git/config` dosyasıyla da oluyor. `main` o yolu kapatmış, ama ajanın alt klasörde açtığı ikinci bir git deposu ikisinde de komut çalıştırıyor. 25 Aralık 2026'da Docker olmadan, ajanın yazacağı dosyalar taklit edilerek zararsız biçimde denendi.
- **Karma puan:** Testler ve hakem tek 10'luk puanda birleşiyordu, hangi sütunun sonucu değiştirdiği görünmüyordu.

## Henüz karar verilmedi

- **Abonelikle giriş:** Anthropic, üçüncü taraf geliştiricinin [Claude giriş bilgisini toplamasına, saklamasına veya aktarmasına izin vermiyor](https://code.claude.com/docs/en/legal-and-compliance), kullanıcının değiştirilmemiş Claude Code'a kendi hesabıyla girmesine izin veriyor. OpenAI [programla kullanımda API anahtarını öneriyor](https://developers.openai.com/codex/auth). Kap içindeki giriş yöntemi ilk aşamada bu şartlara göre seçilecek.
