# 0063: PTF tahmininde 7 günlük yük, rüzgâr ve güneş

Hesap: `fiyat.ileri_birlesim`, `uygulama/ulke_hava.py`. Ekran: Piyasa, PTF tahmini. Neden: 0059. 0055'in üstüne eklenir.

Eskiden yük, rüzgâr ve güneş tahmini yalnız yarının fiyatında kullanılıyordu. Şimdi bilindiği kadar sonraki günlerde de denenir ve
**yalnız kullanıcının kendi fiyat geçmişinde işe yarıyorsa** kullanılır.

## Veri

- **Rüzgâr ve güneş:** Open-Meteo'nun 7 günlük hava tahmini, 0055'teki bölgelerle. Geçmiş için aynı tahminin 2, 3, ... 7 gün
  önce yapılmış hâli de alınır (son 140 gün, Previous Runs API).
- **Yük:** EPİAŞ yalnız yarını yayımlar. Sonraki 7 gün: geçen haftanın aynı günü × son haftanın bir önceki haftaya oranı
  (günlük oranların ortancası). Kendisi veya dayandığı gün tatilse bilinmiyor sayılır.
- Yarının fiyatı da açıklandıysa tahminin ilk günü öbür gündür; o gün için iki gün önce yapılan tahmin kullanılır.

## Uzak günün belirsizliği

Yedi gün sonrasının rüzgârı yarınki kadar tutmaz. Olduğu gibi kullanılsa model ona yarınki kadar güvenir. Bu yüzden her uzaklık
için tahminin saat ortalamasından sapması, son günlerde gerçekte ne kadar tuttuysa o oranla küçültülür (en küçük kareler; en az
42 ortak gün). Hiç tutmayan tahmin ortalamaya iner. Oran bütün saklanan günlerden bir kez bulunur; denemede bu tek sayı, denenen
günden sonrasını da görmüş olur. Bu küçük bir iyimserliktir.

## Deneme ve seçim

- Geçmişteki deneme, ileri günleri o gün elde olan tahminle görür. Daha sonra yapılmış tahmin kopya verilmez
  (`test_denemede_o_gun_bilinmeyen_ileri_veri_gorulmez`).
- İki koşul birden sağlanırsa kullanılır: aynı denemelerde ortalama hata bütün yöntemlerin en küçüğü ve en pahalı günde 8 saate
  satış geliri, ileri veri kullanılmayana göre 0,5 puandan çok düşmüyor. Sonuç ekranda yazar.
- Dosyadan 7 günlük veri yüklenirse önceki hâli bilinmediğinden denemede bir gün önceki değer kullanılır; hata olduğundan küçük
  görünebilir.

## Ölçüm

Fransa ve Belçika fiyatları (epftoolbox, x50), 100 ayrı hafta. Bu veride rüzgâr yok, üretim tahmini var; yalnız bir gün
önceki hâli yayımlanmış. Uzak günler, tutma oranı 2. günden 7. güne 0,93'ten 0,58'e düşecek şekilde yapay bozuldu. Bu oranlar
kabuldür. Ortalama mutlak hata, TL/MWh; ± farkın standart hatasıdır:

| | Yalnız yarın | 7 günlük | Fark | 7 günlük yalnız yük |
|---|---|---|---|---|
| Fransa | 263 | 240 - 244 | -%7 ile -%9 (± 9) | 252 (-%4, ± 9) |
| Belçika | 310 | 294 - 295 | -%5 (± 6) | 303 (-%2, ± 6) |

**Pahalı saatleri seçme başarısı değişmedi:** fiyatı bilenin gelirinin payı Fransa'da %96,9, Belçika'da %95,5; iki yöntemde de
aynı (0,1 puan içinde). Yani tablo daha isabetli olur, ama haftalık planın geliri buna bağlı olarak artmaz.

**Türkiye'de ölçülmedi.** Buluttan EPİAŞ'a ve Open-Meteo'ya ulaşılamadı; bağlantı yalnız uydurma yanıtlarla sınandı. Gerçek
sonuç, kullanıcı fiyatları güncelleyince Piyasa ekranında "Bu fiyatlar nasıl hesaplandı?" altında görünür.
