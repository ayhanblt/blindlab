# Yol haritası

Ayhan'ın kabul ettiği işler, onun sırasıyla. Ayhan, 25 Aralık 2026: "Onayla, agy ile"

| Sıra | İş | Kullanıcının göreceği sonuç | Durum |
|---|---|---|---|
| 1a | İzole koşucu, sahte ajanla | Tek komutla küçük bir deney baştan sona çalışır, model kotası harcanmaz | Bitti |
| 1b | Ajan tanımları: Claude Code, Codex, `agy` ve API anahtarıyla Gemini CLI | Aynı görev farklı ajanlarla koşar, süre, token ve maliyet kaydı görünür | Bitti. Gemini CLI gerçek modelle bitmedi, ayrıntı `current.md` içinde |
| 2a | Gizli test ve sayılar | Terminalde başarı, tutarlılık, ihlal, maliyet, süre ve pay/payda çıkar | Bitti |
| 2b | Kör AI hakemi | Kazanma oranı ve kısa gerekçeler eklenir | Bitti |
| 2c | HTML raporu | Pareto görünümlü, sunucusuz açılan ve paylaşılabilen rapor dosyası. Maliyeti kısmen bilinen kolda bilinen koşuların alt sınırı da görünür | Bitti |
| 3 | İnce Studio ve yenilenen HTML raporu | Tek komutla tarayıcıda Deney Kur, Çalıştır ve İzle, Sonuç ve Paylaş. Rapor ve Studio aynı görünümde, açık ve koyu temalı | Bitti |
| 4 | Eklentiler: Jev ve insan hakemi (kör A/B) | İstenirse açılan iki ek değerlendirme | Sırada |
| 5 | İsim, depo, vitrin ve `main` dalına taşıma | Proje yeni adıyla yayında, GPT ile yazılan eski motor `main`'in güncel halinden kalkmış, eski deneyler çalışmaya devam eder | Bekliyor |

## Katman ne zaman bitmiş sayılır

- **1. katman:** Kötü niyetli sahte ajan denenir: gizli dosyaları okumaya, kaptan çıkmaya, `git` ayarıyla bilgisayarda komut çalıştırmaya ve sonraki koşuya iz bırakmaya çalışır, hiçbirini başaramaz. Eski motorlarda bulunan iki git yolu (klasörün kendi ayarı ve iç içe depo) ayrı ayrı denenir. Koşu yarıda kesilince kayıt kaybolmaz.
- **2. katman:** Sonucu önceden bilinen sahte koşularla rapordaki her sayı elle hesaplanan sayıyla aynı çıkar. İki kol birebir aynıyken hakem sırası yüzünden kazanan çıkmaz. Beş hata sınıfının her biri doğru sayılır.
- **3. katman:** Yeni bir kullanıcı terminalde tek komut yazıp Studio'da örnek deneyi kurar, çalıştırır ve raporu dışa aktarır.

Gerçek modelle yapılan her deneme kota harcar, Ayhan'a sorulup yapılır.

## Kabul edilmemiş fikirler

Yok.
