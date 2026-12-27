# 0063: PTF tahmininde 7 günlük yük, rüzgâr ve güneş

Hesap: `fiyat.ileri_birlesim`, `uygulama/ulke_hava.py`. Ekran: Piyasa, PTF tahmini. Neden: 0059. 0055'in üstüne eklenir.

Eskiden yük, rüzgâr ve güneş tahmini yalnız yarının fiyatında kullanılıyordu. Şimdi bilindiği kadar sonraki günlerde de denenir ve
**yalnız kullanıcının kendi fiyat geçmişinde işe yarıyorsa** kullanılır.

## Veri

- **Rüzgâr ve güneş:** Open-Meteo'nun 7 günlük hava tahmini, 0055'teki bölgelerle. Geçmiş için aynı tahminin 2, 3, ... 7 gün
  önce yapılmış hâli de alınır (son 180 gün, Previous Runs API: en eski denemenin de öncesinde 42 gün kalır).
- **Yük:** EPİAŞ yalnız yarını yayımlar. Sonraki 7 gün: geçen haftanın aynı günü × son haftanın bir önceki haftaya oranı
  (günlük oranların ortancası). Kendisi veya dayandığı gün tatilse bilinmiyor sayılır.
- Yarının fiyatı da açıklandıysa tahminin ilk günü öbür gündür; o gün için iki gün önce yapılan tahmin kullanılır.

## Uzak günün belirsizliği

Yedi gün sonrasının rüzgârı yarınki kadar tutmaz. Olduğu gibi kullanılsa model ona yarınki kadar güvenir. Bu yüzden her uzaklık
için tahminin saat ortalamasından sapması, gerçekte ne kadar tuttuysa o oranla küçültülür (en küçük kareler). Hiç tutmayan
tahmin ortalamaya iner. Oran **her denemede yeniden**, yalnız o güne kadar bilinen son 42-140 ortak günden bulunur. 42 gün yoksa
o uzaklık kullanılmaz; ekran bunu yazar.

## Deneme ve seçim

- Geçmişteki deneme, ileri günleri o gün elde olan tahminle görür. Daha sonra yapılmış tahmin kopya verilmez
  (`test_denemede_o_gun_bilinmeyen_ileri_veri_gorulmez`, `test_uzak_gun_ayari_kesitten_sonrasini_gormez`).
- Düz seri, fiyatın bittiği günün ertesinde (en çok yarın) biter; arşiv yoksa da sonrası konmaz. Yoksa eski denemeler,
  sonradan yapılmış tahmini görürdü. Fiyat birkaç gün geride kaldıysa tahmin, o gün yapılıyormuş gibi kurulur.
- İki koşul birden sağlanırsa kullanılır: aynı denemelerde ortalama hata bütün yöntemlerin en küçüğü ve her gün en pahalı 8
  saate satış geliri (karnedeki ölçü; su günden güne aktarılmaz), ileri veri kullanılmayana göre 0,5 puandan çok düşmüyor. Sonuç ekranda yazar.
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

**Pahalı saatleri seçme başarısı neredeyse aynı:** günde 8 saatlik suyun geliri, fiyatı bilenin gelirine göre Fransa'da %98,2'den
%98,3'e çıktı; Belçika'da %96,9'da kaldı. Yani tablo daha isabetli olur, ama haftalık planın geliri buna bağlı olarak belirgin
artmaz.

**Türkiye'de ölçülmedi.** Buluttan EPİAŞ'a ve Open-Meteo'ya ulaşılamadı; bağlantı yalnız uydurma yanıtlarla sınandı. Gerçek
sonuç, kullanıcı fiyatları güncelleyince Piyasa ekranında "Bu fiyatlar nasıl hesaplandı?" altında görünür.
