# agent-eval-core (çalışma adı)

Kodlama ajanlarının çalışma düzenlerini (kural, hook, hafıza, yöntem) ve modellerini, bu bilgisayarda izole ortamda A/B kıyaslayan yalın, açık kaynak değerlendirme motoru.

@docs/architecture.md
@docs/product/rules.md

## Komutlar

- Kur: `uv sync` (Docker açık olmalı)
- Studio, tarayıcıda kurma, çalıştırma ve sonuç: `uv run evalcore studio` (yeni deneyler `~/evalcore-deneyler` içine kurulur, başka klasör için yolunu ekle)
- Örnek deney, kota harcamaz: `uv run evalcore run examples/merhaba`
- Raporu kayıtlardan yeniden çıkar, koşu başlatmaz: `uv run evalcore report examples/merhaba` (paylaşılacak dosya: `results/report.html`)
- Gerçek ajanlar (kota harcar): `docker build --tag evalcore-agents images/agents`, girişler için `docs/architecture.md` "Giriş", sonra `uv run evalcore run examples/ajanlar`
- Test: `scripts/test.sh` (izolasyon testleri gerçek Docker kabı açar)
- Commit kontrolü: `node scripts/commit-check.mjs --staged` (commit sırasında kendisi çalışır, Docker testlerini çalıştırmaz)

Yeni kopyada bir kez: `node scripts/commit-check.mjs --install`

## Dallar

- `core-rebuild`: sıfırdan yazılan yeni çekirdek. Eski dallarla ortak geçmişi yok.
- `main`, `eval-core-minimal`, `eval-regression`, `release/criterialoop-0.3`: eski motorlar. `main` dalına taşıma adımına kadar değiştirme, hiçbirini silme. Nedeni `docs/product/rules.md` içinde.

## Belge haritası

- `docs/architecture.md`: parçalar ve sınırlar. Yukarıda yüklü
- `docs/product/rules.md`: ürün kuralları, ölçüm standardı ve Ayhan'ın kararları. Yukarıda yüklü
- `docs/work/current.md`: yarım kalan işler. İş devralırken oku
- `docs/work/roadmap.md`: sonraki işler. Sıradaki iş sorulunca oku

Bu listede olmayan bir belge gerekirse önce Ayhan'a öner.
