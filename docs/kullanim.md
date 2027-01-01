# Kullanım

Kendi deneyini kurmak, çalıştırmak ve sonucunu okumak için. Kurulum ve komut listesi [README](../README.md) içinde, bütün ayrıntılar ve sınırlar [architecture.md](architecture.md) içindedir.

**Kol**, kıyasladığın seçeneklerden biridir (ör. kurallı ve kuralsız). **Koşu**, bir kolun bir görevi bir kez yapmasıdır. Toplam koşu sayısı görev × kol × tekrardır, gerçek ajanla her biri kota harcar.

Deney dosyalarla da Studio'dan da kurulur. Yalnızca birinde yapılabilen işlerin yanında yeri yazar.

## Deney klasörü

```text
deneyim/
├── experiment.toml          kollar, tekrar, süre sınırı, hakem
├── tasks/
│   └── rapor/               görev, adı serbest
│       ├── prompt.md        ajana verilen istem
│       ├── start/           başlangıç dosyaları (isteğe bağlı)
│       ├── tests/           gizli testler, ajan görmez
│       ├── solution/        altın çözüm (isteğe bağlı)
│       ├── brief.md         kör A/B'de sana görünen kısa özet (isteğe bağlı)
│       └── checklist.toml   Jev soruları (isteğe bağlı)
├── arms/kuralli/            bir kolun eklediği dosyalar (isteğe bağlı)
└── results/                 kayıtlar ve report.html, motor yazar
```

Çalışan en küçük örnek [`examples/merhaba`](../examples/merhaba), gerçek ajanlı örnek [`examples/ajanlar`](../examples/ajanlar) klasöründedir.

## `experiment.toml`

```toml
image = "blindlab-agents"   # Docker imajı, yerleşik ajanlar bunda kurulu
repeats = 3                 # her kol her görevi kaç kez yapar, yazılmazsa 1
timeout_seconds = 900       # bir koşunun süre sınırı, yazılmazsa 900

[[arms]]
id = "kuralsiz"
agent = "claude"            # claude, codex, agy veya gemini
model = "claude-opus-5-6"

[[arms]]
id = "kuralli"
agent = "claude"
model = "claude-opus-5-6"
files = "arms/kuralli"      # yalnızca bu kolda bulunan dosyalar
description = "Kısa bir kural dosyası eklendi"   # isteğe bağlı, raporun başında görünür
```

Kollar yalnızca ölçmek istediğin farkta ayrılmalı. Fark dört yerden gelebilir:

| Alan | Ne ekler |
|---|---|
| `files` | Kural, hook, hafıza gibi dosyalar. Klasörü elle oluşturursun, Studio'ya yalnızca yolunu yazarsın |
| `prompt_before`, `prompt_after` | İstemin önüne veya sonuna metin |
| `env` | Ortam değişkeni, ör. `env = { AD = "değer" }` |
| `agent`, `model` | Başka ajan veya model |

`description` koşuyu etkilemez, ajan ve hakem görmez. Yalnızca dosyada yazılır, Studio formunda alanı yoktur. Sonradan eklersen `uv run blindlab report <deney>` yeter.

## Ajan girişi

| Ajan | Giriş |
|---|---|
| Claude Code | `claude setup-token` ile aldığın anahtarı `CLAUDE_CODE_OAUTH_TOKEN` olarak veya API anahtarını `ANTHROPIC_API_KEY` olarak ortamında tut |
| Codex, `agy` | Terminalde `uv run blindlab login <deney> codex` veya `agy` |
| Gemini CLI | `GEMINI_API_KEY` ortam değişkeni |

Motor anahtarı sormaz, kayda ve rapora yazmaz. Studio'daki Ortam kartı neyin eksik olduğunu gösterir.

## Gizli testler

Başarıyı yalnızca bunlar belirler. `tests/tests.toml` içinde yazılır:

```toml
[[tests]]                                              # hepsi geçerse koşu başarılıdır
id = "toplam"
run = ["python3", "toplam.py", "/input/sayilar.txt"]  # isteğe bağlı: teslim edilen kodu çalıştırır
check = ["sh", "toplam.sh"]                           # testin kendisi

[[rules]]                                              # kural ihlali, başarıya karışmaz
id = "veri-degismedi"
check = ["sh", "veri.sh"]
```

- `run`, teslimin kopyasında çalışır ve yalnızca `tests/input/` klasörünü görür. Beklenen cevabı oraya koyma.
- `check`, `/tests` klasöründe başlar. Teslim `/workspace`, `run` çıktısı `/evidence/run-stdout.log` içindedir. Teslim edilen kodu burada çalıştırma, beklenen cevabı okuyabilir.
- `check` çıkış kodu 0 ise geçti, 1 ise kaldı. Başka kod testin kendi hatası sayılır ve koşu sonuca girmez. `grep`, `cmp` ve `diff` dosya yoksa 2 döndürür, sonlarına `|| exit 1` yaz.
- Testler istemin söylemediği bir biçimi şart koşmamalı.
- Studio'daki form yalnızca tek satırlık `check` komutu yazar. `run` ve `[[rules]]` için dosyayı elle düzenle veya "AI ile Hazırla" sohbetine yazdır.

Testi sonradan düzelttiysen terminalde `uv run blindlab retest <deney>` bitmiş koşuları yeni testle sınar, kota harcamaz.

## Altın çözüm

*Yalnızca Studio'da: Deney Kur, görevin altında "Altın çözümle doğrula".*

Doğru çözümün dosyalarını `solution/` içine koy. Testler doğru çözümü geçirmeli, başlangıç halini geçirmemeli. İkisinden biri tutmuyorsa Studio uyarır. Kota harcamaz, altın çözüm hiçbir koşuya girmez.

## V0 pilotu

*Yalnızca Studio'da: Çalıştır ve İzle, "V0 pilotu".*

Asıl deneyden önce yalnızca ilk kolu 1 veya 2 tekrarla koşar, görevin zorluğunu gösterir. Gerçek ajanla kota harcar.

| Bant | Geçen koşu | Anlamı |
|---|---|---|
| Tavan | Hepsi | Görev kolay olabilir, kollar arasındaki fark görünmez |
| Orta bant | Bir kısmı | Kıyas için uygun |
| Taban | Hiçbiri | Görev aşırı zor veya test hatalı olabilir |

Pilot kayıtları ayrı durur, asıl sonuca sayılmaz.

## Kör hakem

Varsayılan olarak açıktır, en az iki kol ister. İki teslimi kolun adını, modeli, maliyeti, süreyi ve test sonucunu görmeden kıyaslar. Her çift iki sırayla sorulur, yani çift başına iki çağrı yapılır ve kota harcanır.

```toml
[judge]                  # yazılmazsa Claude Opus 5.6
agent = "codex"
model = "gpt-6-sol"
# compare_failed = true  # testi geçemeyenleri de kıyaslar, maliyet artar
```

- Hakemi, kollardakinden başka bir model ailesinden seç. Aynı ailedense motor uyarır.
- Hakem `claude`, `codex`, `agy` veya `gemini` olabilir. Codex dışındakiler teslimleri yalnızca okuyabilir. Kanıt videosunu yalnızca `agy` açabilir.
- Kapatmak için ilk bölümden önce `judge = false` yaz.
- Hakeme ekran görüntüsü gibi kanıt vermek için `tests.toml` içine [`[[evidence]]` adımı](architecture.md#hakem-kanıtı) eklenir.
- Kanıt dosyasına her koşuda aynı kalan bir ad ver: `1-start.png`, `2-dragging.png`. Adına saat veya süre ekleme (`1-start-0.5s.png`). Kör A/B aynı adlı dosyaları yan yana koyar, ad değişirse kareler ayrı satırlara düşer.

## Jev

İsteğe bağlı ve ücretlidir, başlangıçta kapalıdır. Her teslime evet/hayır soruları sorar. Açmak için `experiment.toml` sonuna boş bir `[jev]` bölümü ekle, `OPENROUTER_API_KEY` ortam değişkenini ayarla ve soruları `checklist.toml` içine yaz:

```toml
[[items]]
id = "birim"
question = "Tutarların birimi yazıyor mu?"   # "evet" iyi cevap olmalı
```

Studio'da servis tek tıkla TypeSafe'e çevrilebilir. Jev'in sonucu raporda ayrı durur, başarıyı ve hakemin oranını değiştirmez.

## İnsan hakemi

*Yalnızca Studio'da: Sonuç ve Paylaş, "Kör A/B'yi aç".*

İki teslimin çıktılarını yan yana görür, hangisinin kime ait olduğunu bilmeden seçersin. Görsel, video, tablo ve belge önce gelir, kod istersen açılır. Sonuç rapora ayrı bir bölüm olarak eklenir.

- Seçimin ve notun, "Kaydet" veya "Kaydet ve sonraki" düğmesine basınca kaydedilir. "Kaydet" aynı çiftte kalır. Kararını veya yalnızca notunu sonradan aynı yerden düzeltebilirsin.
- Kaydetmeden başka çifte geçersen ekran önce sorar.
- Bir dosya yalnızca bir taraftaysa karşısında nedeni yazar: dosya yok, adı farklı, silinmiş veya hiç değiştirilmemiş.

İstem uzunsa veya başka dildeyse görevin yanına kısa bir özet koy, ekranın üstünde görünür:

```text
tasks/rapor/brief.md

Satış tablosundan özet rapor hazırlanacak. Şunlara bak:
- Toplamlar doğru mu?
- Tablo kolay okunuyor mu?
```

Düz metin olarak görünür. Ajana, AI hakemine ve Jev'e gitmez, sonradan eklersen koşular yeniden yapılmaz. İçine kolun adını veya hangi kolun ne yaptığını yazma, körlük bozulur.

## AI ile Hazırla

*Yalnızca Studio'da: Deney Kur ekranının üstündeki sohbet.*

Ne ölçmek istediğini yazarsın, bilgisayarında kurulu `claude`, `codex` veya `gemini` deney dosyalarını önerir. Dosya yazamaz ve komut çalıştıramaz. Önerileri önizler, yalnızca seçtiklerini uygularsın.

Kendi aboneliğinin veya API anahtarının kotasını harcar. Konuşman, deneyin istemleri ve gizli testleri o sağlayıcıya gider, bu yüzden mesaja anahtar veya şifre yazma.

## Raporu oku ve paylaş

- Pay ve paydaya bak: 2/2 ile 20/20 aynı oranı verir, aynı güveni vermez.
- Bir kolda dışarıda kalan koşu fazlaysa kıyas yanıltıcı olabilir. Rapor nedenlerini kol kol yazar.
- Pareto grafiği maliyetle başarıyı birlikte gösterir. Maliyeti bilinmeyen kol grafiğe girmez, altında yazar.
- Rapora video eklemek için dosyayı `results/kanit/<görev>/<kol>.mp4` (veya `.webm`) olarak koy, istersen yanına aynı adla `.png` veya `.webp` kapak ekle, sonra `uv run blindlab report <deney>` çalıştır. Video varsa raporu `kanit/` klasörüyle birlikte paylaş.
- Videonun hangi tekrardan alındığını yazmak için yanına aynı adla bir `.txt` koy, ör. `results/kanit/<görev>/<kol>.txt` içinde `1. tekrar, 4 koşunun 3'ü geçti`. Raporda videonun altında görünür.
- Videonun içindekiler ve `.txt` dosyasının kendisi süzülmez. Paylaşmadan önce ikisine de bak, anahtar veya kişisel bilgi görünmesin.
- Video yoksa `results/report.html` tek başına açılır. Anahtarlar ve kişisel klasör yolları silinir, kişi adı ve e-posta tanınmaz. Paylaşmadan önce hakem gerekçelerine ve hata mesajlarına göz at.
