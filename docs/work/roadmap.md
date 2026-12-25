# Yol haritası

**Durum: Ayhan'ın onayını bekliyor.** Üç katman Neon'un aktardığı sıradır, adımların içi öneridir. Onaylanmadan motor kodu yazılmaz.

| Sıra | İş | Kullanıcının göreceği sonuç | Durum |
|---|---|---|---|
| 1a | İzole koşucu, sahte ajanla | Tek komutla küçük bir deney baştan sona çalışır, model kotası harcanmaz | Onay bekliyor |
| 1b | Ajan tanımları: Claude Code, Codex, Gemini CLI | Aynı görev farklı ajanlarla koşar, süre, token ve maliyet kaydı görünür | Onay bekliyor |
| 2a | Gizli test ve sayılar | Terminalde başarı, tutarlılık, ihlal, maliyet, süre ve pay/payda çıkar | Onay bekliyor |
| 2b | Kör AI hakemi | Kazanma oranı ve kısa gerekçeler eklenir | Onay bekliyor |
| 2c | HTML raporu | Pareto görünümlü, sunucusuz açılan ve paylaşılabilen rapor dosyası | Onay bekliyor |
| 3 | İnce Studio | Tek komutla tarayıcıda Deney Kur, Çalıştır ve İzle, Sonuç ve Paylaş | Onay bekliyor |
| 4 | Eklentiler: Jev ve insan hakemi (kör A/B) | İstenirse açılan iki ek değerlendirme | Onay bekliyor |
| 5 | İsim, depo, vitrin ve `main` dalına taşıma | Proje yeni adıyla yayında, GPT ile yazılan eski motor `main`'in güncel halinden kalkmış, eski deneyler çalışmaya devam eder | Onay bekliyor |

## Katman ne zaman bitmiş sayılır

- **1. katman:** Kötü niyetli sahte ajan denenir: gizli dosyaları okumaya, kaptan çıkmaya, `git` ayarıyla bilgisayarda komut çalıştırmaya ve sonraki koşuya iz bırakmaya çalışır, hiçbirini başaramaz. Eski motorlarda bulunan iki git yolu (klasörün kendi ayarı ve iç içe depo) ayrı ayrı denenir. Koşu yarıda kesilince kayıt kaybolmaz.
- **2. katman:** Sonucu önceden bilinen sahte koşularla rapordaki her sayı elle hesaplanan sayıyla aynı çıkar. İki kol birebir aynıyken hakem sırası yüzünden kazanan çıkmaz. Beş hata sınıfının her biri doğru sayılır.
- **3. katman:** Yeni bir kullanıcı terminalde tek komut yazıp Studio'da örnek deneyi kurar, çalıştırır ve raporu dışa aktarır.

Gerçek modelle yapılan her deneme kota harcar, Ayhan'a sorulup yapılır.

## Kabul edilmemiş fikirler

Yok.
