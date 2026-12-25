# Yarım kalan işler

Her iş için bir başlık. İş bitince başlığı silinir. Kod, yazan commit'ten ilerideyse nota değil koda güven.

## Yeni çekirdek

- **Nerede:** `core-rebuild` dalı. 1a bitti. 1b'nin kodu bitti: dört yerleşik ajan, giriş, ağ kapısı, token ve maliyet kaydı. Hiçbir şey push edilmedi.
- **1b'de kalan:** Gerçek modelle ilk deneme (`examples/ajanlar`). Kota harcar, Ayhan'a sorulup yapılır. O ana kadar CLI'lar yalnızca sahte model sunucusuyla ve geçersiz anahtarla denendi.
  - Önce girişler: `evalcore login examples/ajanlar codex`, aynısı `agy` için, `CLAUDE_CODE_OAUTH_TOKEN` ve `GEMINI_API_KEY`.
  - Denemede bakılacaklar: `agy` girişinin kap içinde dosyaya yazılıp sonraki koşuda tanınması ve örnekteki model adlarının geçerliliği.
- **Ayhan'a sorulacak:** Codex, `agy` ve Gemini CLI maliyet bildirmiyor. "Başarı başına maliyet" bu ajanlarda ancak bir fiyat listesiyle hesaplanabilir.
