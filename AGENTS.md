# Blindlab

Kodlama ajanlarının çalışma düzenlerini (kural, hook, hafıza, yöntem) ve modellerini, bu bilgisayarda izole ortamda A/B kıyaslayan yalın, açık kaynak değerlendirme motoru.

@docs/architecture.md
@docs/product/rules.md

## Komutlar

- Kur: `uv sync` (Docker açık olmalı)
- Studio, tarayıcıda kurma, çalıştırma ve sonuç: `uv run blindlab studio` (yeni deneyler `~/blindlab-deneyler` içine kurulur, başka klasör için yolunu ekle)
- Örnek deney, kota harcamaz: `uv run blindlab run examples/merhaba`
- Raporu kayıtlardan yeniden çıkar, koşu başlatmaz: `uv run blindlab report examples/merhaba` (paylaşılacak dosya: `results/report.html`)
- Gizli test değişince bitmiş koşuları yeniden test et, kota harcamaz: `uv run blindlab retest <deney>`
- Gerçek ajanlar (kota harcar): `docker build --tag blindlab-agents images/agents`, girişler için `docs/architecture.md` "Giriş", sonra `uv run blindlab run examples/ajanlar`
- Kota dolunca durmasın, yenilenince sürsün: `uv run blindlab run --auto-wait <deney>`
- Aynı anda 2 koşu (en çok 4, bellek önerisi `docs/architecture.md` "Paralel koşu"): `uv run blindlab run --parallel 2 <deney>`
- Vitrini `dist/site` içine derle: `uv run python scripts/build_site.py`. Rapor görünümü veya temsili kayıtlar (`scripts/example_report.py`) değişince örnek raporu da yenile: aynı komut `--report` ile
- Test: `scripts/test.sh` (izolasyon testleri gerçek Docker kabı açar)
- Commit kontrolü: `node scripts/commit-check.mjs --staged` (commit sırasında kendisi çalışır, Docker testlerini çalıştırmaz)

Yeni kopyada ve kontrol değişince bir kez: `node scripts/commit-check.mjs --install`. Mesajında Claude veya Anthropic'i `Co-Authored-By` ile ekleyen commit'i de reddeder.

## Dallar

Depo: `ayhanblt/blindlab`.

- `main`: Blindlab.
- `eval-core-minimal` ve `engine-514c384`: eski motorlar. Yayımlanmış deneyler motoru bunların commit numarasıyla indiriyor. Değiştirme, silme, geçmişlerini yeniden yazma. Nedeni `docs/product/rules.md` içinde.

Ayhan'ın bilgisayarındaki kopyada adlar farklıdır, ayrıntısı `docs/work/current.md` içinde.

## Belge haritası

- `docs/architecture.md`: parçalar ve sınırlar. Yukarıda yüklü
- `docs/product/rules.md`: ürün kuralları, ölçüm standardı ve Ayhan'ın kararları. Yukarıda yüklü
- `docs/kullanim.md`: kullanıcı için kullanım belgesi. Deney biçimi, komut veya Studio ekranı değişince güncelle
- `docs/work/current.md`: yarım kalan işler. İş devralırken oku
- `docs/work/roadmap.md`: sonraki işler. Sıradaki iş sorulunca oku

Bu listede olmayan bir belge gerekirse önce Ayhan'a öner.
