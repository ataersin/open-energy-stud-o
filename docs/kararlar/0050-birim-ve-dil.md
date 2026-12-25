# 0050: Birim ve dil seçimi

## Birimler (`web/olcu.js`)

- Hesap ve proje dosyası her zaman m³/s, hm³, MW ve TL kullanır. Seçim yalnız ekrandaki yazıyı ve giriş kutularını çevirir;
  aynı proje başka birim seçili bir bilgisayarda aynı sonucu verir.
- Seçenekler: debi m³/s veya L/s, hacim hm³ veya bin m³, güç MW veya kW, para TL veya USD.
- USD, projedeki tek dolar kuruyla (TL/USD, varsayım) çevrilir; geleceğin kuru tahmin edilmez.
- Piyasaya verilecek teklif tabloları ve dosyaları TL ve MW kalır, çünkü piyasa bu birimleri ister.

## Dil (`web/dil.js`, `web/en.json`)

- Ekran Türkçe çizilir; sözlükte karşılığı olan başlık, düğme, alan adı ve kısa açıklama İngilizceye çevrilir.
  Karşılığı olmayan yazı Türkçe kalır, uydurma çeviri gösterilmez. Uzun yöntem açıklamaları ve kılavuz Türkçedir.
- Sayı yazımı iki dilde de 1.234,5 biçimindedir; dil değişince girilen değerin anlamı değişmez.
- Seçimler bilgisayarda saklanır, proje dosyasına yazılmaz.

## Dosyadan alınan dönem

- Dosyanın satır sayısı, başlangıcı veya adımı modelden farklıysa ve dosyada olmayan seriler varsa onay istenir.
  Tek satırlık dosyadan adım bilinemez; modelin başlangıcı ve adımı değişmez, bu yazılır.
- Sıraya alınan her hesabın girdi kopyası ve senaryo adı modelle aynı anda alınır.
