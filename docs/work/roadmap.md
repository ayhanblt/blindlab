# Yol haritası

Ayhan'ın kabul ettiği işler, onun sırasıyla. Ayhan, 25 Aralık 2026: "Onayla, agy ile". 5. işin bölünmesi, 28 Aralık 2026: "tamam 5 a ve 5b olarak bölebiliriz."

| Sıra | İş | Kullanıcının göreceği sonuç | Durum |
|---|---|---|---|
| 1a | İzole koşucu, sahte ajanla | Tek komutla küçük bir deney baştan sona çalışır, model kotası harcanmaz | Bitti |
| 1b | Ajan tanımları: Claude Code, Codex, `agy` ve API anahtarıyla Gemini CLI | Aynı görev farklı ajanlarla koşar, süre, token ve maliyet kaydı görünür | Bitti. Gemini CLI gerçek modelle bitmedi, ayrıntı `current.md` içinde |
| 2a | Gizli test ve sayılar | Terminalde başarı, tutarlılık, ihlal, maliyet, süre ve pay/payda çıkar | Bitti |
| 2b | Kör AI hakemi | Kazanma oranı ve kısa gerekçeler eklenir | Bitti |
| 2c | HTML raporu | Pareto görünümlü, sunucusuz açılan ve paylaşılabilen rapor dosyası. Maliyeti kısmen bilinen kolda bilinen koşuların alt sınırı da görünür | Bitti |
| 3 | İnce Studio ve yenilenen HTML raporu | Tek komutla tarayıcıda Deney Kur, Çalıştır ve İzle, Sonuç ve Paylaş. Rapor ve Studio aynı görünümde, açık ve koyu temalı | Bitti |
| 4 | Eklentiler: Jev ve insan hakemi (kör A/B) | Studio'da çıktıları yan yana görüp seçme ve teslimleri evet/hayır maddeleriyle denetleme. İkisi de isteğe bağlı, raporda ayrı | Bitti. Jev'in gerçek denemesi `current.md` içinde |
| 5a | Blindlab adı ve `ayhanblt/blindlab` deposu | Proje yeni adıyla Ayhan'ın hesabında, `main` dalında eski motor yok, eski deneylerin kullandığı commit'ler yeni depoda | Bitti |
| 5b | Geçmiş üç deneyi yeni depoya yönlendirme ve Studio'dan deney hazırlama (ortam kartı, elle kurulum, altın çözüm, V0 pilotu, paralel koşu, "AI ile Hazırla") | Eski deneyler yeni depodan kurulur, yeni deney terminale inmeden Studio'da hazırlanır | Bitti. Gerçek modelle denenmeyenler `current.md` içinde |
| 5c | Vitrin ve README, kişisel sitedeki bağlantılar, en son eski iki `criterialoop` deposunu silme | `ayhanblt.github.io/blindlab` açılır, eski depolar kalkar | Sürüyor. Silme Ayhan'ın son onayını bekler |

## Katman ne zaman bitmiş sayılır

- **1. katman:** Kötü niyetli sahte ajan denenir: gizli dosyaları okumaya, kaptan çıkmaya, `git` ayarıyla bilgisayarda komut çalıştırmaya ve sonraki koşuya iz bırakmaya çalışır, hiçbirini başaramaz. Eski motorlarda bulunan iki git yolu (klasörün kendi ayarı ve iç içe depo) ayrı ayrı denenir. Koşu yarıda kesilince kayıt kaybolmaz.
- **2. katman:** Sonucu önceden bilinen sahte koşularla rapordaki her sayı elle hesaplanan sayıyla aynı çıkar. İki kol birebir aynıyken hakem sırası yüzünden kazanan çıkmaz. Beş hata sınıfının her biri doğru sayılır.
- **3. katman:** Yeni bir kullanıcı terminalde tek komut yazıp Studio'da örnek deneyi kurar, çalıştırır ve raporu dışa aktarır.

- **4. katman:** Sahte Jev yanıtları ve sahte kararlarla rapordaki sayılar elle hesaplananla aynı çıkar. Tarayıcıya giden hiçbir veri kolu ele vermez, Jev anahtarı hiçbir kayda yazılmaz.

Gerçek modelle yapılan her deneme kota harcar, Ayhan'a sorulup yapılır.

## Sonraya bırakılan

- İnsan hakemine başka kıyas biçimleri. Neyin ekleneceği belli değil. Ayhan, 27 Aralık 2026'da iletilen sözü: "ilk sürüm bu şekilde uygun ilerde daha farklı alternatifler ekleyebiliriz."

## Kabul edilmemiş fikirler

Yok.
