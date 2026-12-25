# Yarım kalan işler

Her iş için bir başlık. İş bitince başlığı silinir. Kod, yazan commit'ten ilerideyse nota değil koda güven.

## Yeni çekirdek

- **Nerede:** `core-rebuild` dalı. 1a bitti: izole koşucu sahte ajanla çalışıyor. Hiçbir şey push edilmedi.
- **Sıradaki:** 1b, gerçek ajanlar. Kota harcayan ilk deneme Ayhan'a sorulup yapılır.
- **1b'de çözülecekler:**
  - Kap içinde resmî şartlara uygun giriş (`docs/architecture.md`, "Henüz karar verilmedi").
  - Ağa açık kabın bu bilgisayardaki yerel servislere ulaşmasını kesmek.
  - Anahtar girmeden önce kolun `env` değerlerini komut satırından çıkarmak. Şu an koşu başlarken bilgisayarın işlem listesinde görünebiliyor.
  - `provider` hatasını ajanın çıktısından tanımak. Şu an hata koduyla kapanan her ajan `tool` sayılıyor.
  - Token, maliyet ve gerçekte çalışan modeli kayda eklemek.
  - Ajanın ekran çıktısı yarıda koparsa koşuyu `infra` saymak. Token ve maliyet bu çıktıdan okunacak.
