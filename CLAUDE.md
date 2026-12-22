# Çalışma kuralları

- Kullanıcıya görünen metinler ve belgeler Türkçe yazılır.
- Yalnız sentetik veri kullanılır. Gerçek santral, şirket, staj veya EPİAŞ verisi depoya girmez.
- Her iş ayrı bir dalda (`claude/<no>-<konu>`) yapılır ve `gelistirme` dalına PR ile girer.
- `main` dalına geçişi yalnız Ata onaylar.
- Birimler değişken adında veya açıklamada yazılır: m3/s, hm3, MW, MWh, TL/MWh.
- Beklenen test sonucu, test edilen fonksiyondan bağımsız hesaplanır. Test geçsin diye silinmez
  veya gevşetilmez.

Kontrol komutları: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`
