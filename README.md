<h1 align="center">
  <img src="src/blindlab/report/theme/logo.svg" alt="" width="72" height="72"><br>
  Blindlab
</h1>

<p align="center">
  Kodlama ajanlarının çalışma düzenini ve modelini, kendi bilgisayarında kör A/B kıyasıyla ölçen açık kaynak motor.
</p>

<p align="center">
  <a href="https://ayhanblt.github.io/blindlab">Vitrin</a> ·
  <a href="https://ayhanblt.github.io/blindlab/ornek-rapor.html">Örnek rapor</a> ·
  <a href="docs/kullanim.md">Kullanım</a>
</p>

## Ne yapar

"Bu kural dosyası, hook veya yöntem gerçekten işe yarıyor mu?" ve "Bu iş için hangi model daha iyi?" gibi soruları ölçer. Kıyasladığın her seçeneğe **kol** denir.

1. Aynı görevi her kola, her seferinde temiz bir Docker kabında yaptırır.
2. Teslimi, ajanın görmediği testlerle ayrı bir kapta sınar.
3. Testi geçen teslimleri kör bir AI hakemine kıyaslatır.
4. Sonucu, sunucusuz açılan tek bir HTML raporuna yazar.

Claude Code, Codex, Antigravity CLI (`agy`) ve Gemini CLI yerleşik gelir. Yeni ajan bir tanım dosyasıyla eklenir.

## Kurulum

Python 3.12+, [uv](https://docs.astral.sh/uv/) ve çalışan bir Docker gerekir.

```bash
git clone https://github.com/ayhanblt/blindlab.git
cd blindlab
uv sync
```

## Studio ile başla

```bash
uv run blindlab studio
```

Tarayıcıda açılır, yalnızca kendi bilgisayarından erişilir. Üç ekranı vardır: **Deney Kur**, **Çalıştır ve İzle**, **Sonuç ve Paylaş**. Yeni deneyler `~/blindlab-deneyler` içine kurulur, başka klasör için yolunu komutun sonuna ekle.

İlk deneme için hazır `merhaba` örneğini seç. Ajanı ve hakemi küçük birer kabuk betiğidir, kota harcamaz.

## Terminalden kullan

Aynı örnek:

```bash
uv run blindlab run examples/merhaba
```

| Komut | Ne yapar |
|---|---|
| `uv run blindlab run <deney>` | Deneyi çalıştırır, yarıda kaldıysa devam eder |
| `uv run blindlab run --parallel 2 <deney>` | Aynı anda 2 koşu yapar, en çok 4. Docker'a 8 GB bellek ayrılmışsa 2 önerilir |
| `uv run blindlab run --auto-wait <deney>` | Kota dolunca durmaz, yenilenince kaldığı koşudan sürer |
| `uv run blindlab retest <deney>` | Gizli testler değişince bitmiş koşuları yeniden test eder, ajan çalıştırmaz |
| `uv run blindlab report <deney>` | Raporu kayıtlardan yeniden çıkarır, koşu başlatmaz |
| `uv run blindlab login <deney> <ajan>` | Codex veya `agy` için ajanın kendi resmî girişini kap içinde açar |

`<deney>` deney klasörünün yoludur. Paylaşılacak rapor o klasörde `results/report.html` olarak durur.

Gerçek ajanla koşmak kota veya API ücreti harcar. Önce ajanların imajını kur (Studio'da "Ortamı Hazırla" da aynı işi yapar):

```bash
docker build --tag blindlab-agents images/agents
```

Girişler ve kendi deneyini kurmak: [docs/kullanim.md](docs/kullanim.md).

## Dört sütun

Sonuçlar tek bir puanda birleştirilmez.

| Sütun | Ne gösterir |
|---|---|
| Başarı | `pass@1`: koşuların geçme oranı. `pass^k`: bütün tekrarları geçen görevlerin oranı. Kural ihlali ayrı sayılır |
| Kör AI hakemi | Kazanma oranı. Hakem kolu, modeli, maliyeti ve test sonucunu görmez. Aynı çift iki sırayla sorulur, cevaplar çelişirse beraberliktir |
| Verimlilik | Başarı başına maliyet ve ortanca süre |
| Şeffaflık | Her oranın payı ve paydası, dışarıda kalan koşular ve nedenleri |

## Sınırlar

- Ajan, modeline ulaşmak için internete açıktır. Hazır çözüm bulma ihtimali sıfır değildir.
- Teslimin tarzı kolu ele verebilir, tam körlük garanti edilmez.
- Hakem bulutta çalışan bir modelse teslimler o modelin sağlayıcısına gider.
- Maliyetler API karşılığı tahmindir. Ölçülemeyen değer "bilinmiyor" yazar, sıfır sayılmaz.
- Ajan, çalıştığı kaptaki kendi giriş bilgisini okuyabilir. Yalnızca güvendiğin görevleri çalıştır.
- Paralel koşu ve V0 pilotu henüz gerçek modelle denenmedi, sahte ajanla doğrulandı.

Tam liste: [docs/architecture.md](docs/architecture.md), "Bilinen sınırlar".

## Lisans

[MIT](LICENSE)
