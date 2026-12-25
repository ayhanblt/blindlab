# agent-eval-core (çalışma adı)

Kodlama ajanlarının çalışma düzenlerini (kural, hook, hafıza, yöntem) ve modellerini, bu bilgisayarda izole ortamda A/B kıyaslayan yalın, açık kaynak değerlendirme motoru.

@docs/architecture.md
@docs/product/rules.md

## Komutlar

Bu dalda henüz kod yok. Kurma, açma ve test komutları ilk aşamayla birlikte buraya yazılır.

## Dallar

- `core-rebuild`: sıfırdan yazılan yeni çekirdek. Eski dallarla ortak geçmişi yok.
- `main`, `eval-core-minimal`, `eval-regression`, `release/criterialoop-0.3`: eski motorlar. `main` dalına taşıma adımına kadar değiştirme, hiçbirini silme. Nedeni `docs/product/rules.md` içinde.

## Belge haritası

- `docs/architecture.md`: parçalar ve sınırlar. Yukarıda yüklü
- `docs/product/rules.md`: ürün kuralları, ölçüm standardı ve Ayhan'ın kararları. Yukarıda yüklü
- `docs/work/current.md`: yarım kalan işler. İş devralırken oku
- `docs/work/roadmap.md`: sonraki işler. Sıradaki iş sorulunca oku

Bu listede olmayan bir belge gerekirse önce Ayhan'a öner.
