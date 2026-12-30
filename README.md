# Blindlab

Kodlama ajanlarının çalışma düzenini (kural, hook, hafıza, yöntem) ve modelini, kendi bilgisayarında kör A/B kıyasıyla ölçen açık kaynak motor.

Aynı görevi farklı kollarla, her seferinde temiz bir Docker kabında koşar. Başarıyı ajanın görmediği testler, niteliği kör bir hakem söyler. Sonuç, sunucusuz açılan tek bir HTML raporudur.

## Kurulum

Python 3.12+, [uv](https://docs.astral.sh/uv/) ve çalışan bir Docker gerekir.

```bash
git clone https://github.com/ayhanblt/blindlab.git
cd blindlab
uv sync
```

## Hızlı başlangıç

Tarayıcıda kur, çalıştır ve sonucu gör:

```bash
uv run blindlab studio
```

Terminalden, kota harcamayan örnek deney (ajanı ve hakemi küçük birer kabuk betiğidir):

```bash
uv run blindlab run examples/merhaba
```

Kendi deneyin, aynı anda iki koşuyla:

```bash
uv run blindlab run --parallel 2 <deney>
```

Paylaşılacak rapor deney klasöründe `results/report.html` olarak durur. Claude Code, Codex, Antigravity CLI (`agy`) ve Gemini CLI yerleşik gelir. Bunlarla koşmak kota veya API ücreti harcar. İmajın kurulumu, girişler ve deney klasörünün düzeni [docs/architecture.md](docs/architecture.md) içindedir.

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
- Maliyetler API karşılığı tahmindir. Ölçülemeyen değer "bilinmiyor" yazar, sıfır sayılmaz.
- Ajan, çalıştığı kaptaki kendi giriş bilgisini okuyabilir. Yalnızca güvendiğin görevleri çalıştır.
- Paralel koşu ve V0 pilotu henüz gerçek modelle denenmedi, sahte ajanla doğrulandı.

Tam liste: [docs/architecture.md](docs/architecture.md), "Bilinen sınırlar".

## Lisans

[MIT](LICENSE)
