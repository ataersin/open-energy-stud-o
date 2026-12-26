# 0058: Haftalık PTF tablosu ve planı

Ekran: Piyasa fiyatları (`ptfhafta.js`). Hesap: `isletme.ptf_tablosu`, `fiyat._yakinlik`; plan `optimizasyon.py` (0057).

Şirket yarının teklifini tahmin edilen fiyatla verir. Bu yüzden ekranın başında gelecek 7 gün durur; gerçekleşen PTF, GİP
ve SMF altta özetlenir.

## Tablo

- Üstte günler, solda saatler; ilk gün yarındır. Yarının PTF'si açıklandıysa o sütunda tahmin değil açıklanan
  fiyat vardır. İtiraz süresi bitmemişse "ön fiyat" yazar, eminlik verilmez; planın fiyat kaynağında da belirtilir.
- Yarının fiyatı hem projede hem EPİAŞ kaydında olabilir: kesin fiyat ön fiyata, ön fiyat tahmine üstündür; eşitlikte
  projedeki geçerlidir. Projedeki geride kalmışsa ekran bunu yazar ve EPİAŞ fiyatını almayı önerir.
- Fiyatlar, planların kullandığı tahminin aynısıdır (0055). Yük, rüzgâr ve güneş tahmini yalnız bilindiği günlere girer;
  bugün bu yalnız yarındır. Sonraki günler fiyat geçmişinden bulunur.

## Eminlik

Hücredeki yüzde, gerçek fiyatın tahmine seçilen yanılma payı (100, 200, 300 veya 500 TL/MWh) kadar veya daha yakın çıkma
olasılığıdır. En çok 40 geçmiş hafta tahmin edilip gerçekle karşılaştırılır:

- Her günün hatası o günün ortalama hatasına bölünür; saatin kendisi ve iki komşusu birlikte sayılır.
- Yeni denemeler daha çok sayılır (yarı ömür 20 gün), hatalar 1,25 ile büyütülür. Yöntem aynı denemelerde seçildiği için
  yeni haftada biraz daha çok yanılır.

Ölçüm: epftoolbox'ın Fransa ve Belçika fiyatları TL ölçeğine çarpılarak (x50) 60 ayrı haftada, tahminde görülmeyen günlerle.
Sayı, söylenen eminlik / gerçekte tutan pay, %:

| Yanılma payı | Fransa | Belçika |
|---|---|---|
| 100 | 28 / 29 | 27 / 29 |
| 200 | 52 / 51 | 49 / 51 |
| 300 | 71 / 69 | 65 / 67 |
| 500 | 90 / 86 | 84 / 84 |

20 gün ve 1,25 bu iki pazarda, aynı haftalarda seçildi; düzeltmeden önce eminlik Fransa'da 9-15, Belçika'da 5-8 puan fazla
çıkıyordu. **Türkiye'de ölçülmedi**; ekran ve CSV bunu yazar.

## Haftalık plan

- Yarın 00:00'dan 7 gün, 30 veya 60 dakikalık adımla. Ünite kuralları ve arıza saatleri Optimizasyon ekranındakilerdir.
- Plan yarın başladığı için "kaç saattir çalışıyor/duruyor" bilgisi kullanılmaz: aradaki işletme bilinmez. Ünitenin
  bugünkü durumu yarın da aynı ve en az süresi dolmuş sayılır; bu varsayım planın özelliklerinde yazar.
- Durdurulan veya başka projeye geçilen hesap bütün santraller için bırakılır, önceki plan kalır.
- 336 adım tek seferde çözülür. Denemede bir ile dört ünite 1-16 saniye sürdü.
- Birden çok santral ayrı ayrı planlanır. Aynı akarsuda bağlı olanlar bu ekranda planlanmaz, çünkü birinin bıraktığı su
  öbürüne gelir; ortak plan Satış teklifi ekranındadır.
- Gelir, beklenen fiyatla bulunur; fiyatın yanılma payı gelire yansıtılmaz.
