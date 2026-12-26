# 0061: Proje kurma, boru, tünel ve debi önerisi

Tarih: 2026-12-27. Kod: `su_yolu_onerisi.py`, `fizibilite.py`, `oneri.py`, `makine.py`. Neden: 0059.

Eski öneride boru, kaybı düşünün %6'sına indiren çaptı; elektriğin değerine, santralin yılda kaç saat çalıştığına bakmıyordu.
Türbin debisi her projede ortalama akışın 2 katıydı ve her büyüklükte santralin kW'ı aynı fiyattaydı. Küçük projeler bu yüzden
olduğundan ucuz, borular bazen gereğinden geniş çıkıyordu.

## Ekonomik boru

Aranan çap, şu toplamı en küçük yapar: **borunun yıllık gideri + yılda kaybolan elektriğin değeri**.

- Yıllık gider: çelik ağırlığı × birim fiyat × (1 + proje ve beklenmeyen payı) × yıllık pay. Yıllık pay, Kârlılık ekranındaki
  iskonto, işletme süresi, inşaat yılları (1; 0,5-0,5; 0,3-0,4-0,3), vergi, amortisman ve işletme gideri oranından, aynı nakit
  akışıyla çıkar. Vergi indirimi yalnız projenin gideri düşülmüş yıllık geliri artıdaysa sayılır (yaklaşık: tek bir ortalama yıl).
- Kayıp: türbinin **gerçek yıllık planda** geçirdiği debilerde ayrı ayrı hesaplanır ve o saatlerin fiyatıyla çarpılır. Az çalışan
  santralde boru bu yüzden daralır. Plan önce yaklaşık bir boruyla, gerekirse bulunan çapla bir kez daha yapılır.
- Borudaki kayıp türbini de küçültür. Küçülen türbinin gideri kayıptan düşülür; 1 MW'ın bedeli, aşağıdaki maliyet kuralının
  o büyüklükteki eğimidir, yazılan birim fiyat varsa odur. En çok kaybın %80'i düşülür; bu sınır kabuldür.
- Sınırlar: hız en çok 7 m/s, tam debide **tünel ve boru birlikte** kayıp düşünün en çok %10'u. Çap yukarı yuvarlanır, sınır
  yuvarlanmış çapta sağlanır. Şimdiki boru sayısı yola yetmese de öbür sayılar denenir. 20 m çapla bile sağlanmıyorsa öneri yerine hata verilir. Sınır belirleyiciyse ekranda yazılır; ekonomik çap o
  zaman daha dardır.
- Aralık: çelik %40 pahalı ve elektrik %30 ucuz ile çelik %30 ucuz ve elektrik %40 pahalı arasındaki çaplar.
- Karşılaştırma için ESHA'nın (Guide on How to Develop a Small Hydropower Plant, 2004) %4 kayıp kuralı da yazılır.

Kendi denetimi: önerilen çap, bütün projenin NPV'sini her çap için ayrı hesaplayan taramanın dibine %15'ten yakındır
(`tests/test_su_yolu_onerisi.py`). İki hesap ayrı koddur.

## Yan yana borular ve tünel

- `boru_adedi`: 1-12 eş boru; `boru_capi_m` bir borunun çapıdır, debi eşit bölünür. Bütün borular açık sayılır.
- `isale_capi_m`, `isale_boyu_m`: borunun önündeki beton kaplı basınçlı tünel; pürüz 1 mm. Kaybı boru kaybına eklenir.
- Tünel, yolun düşünün 2,5 katından uzun kısmı en az 300 m ise seçenek olur. En küçük iç çap 2,2 m'dir.
  Suyun hızı en çok 5 m/s'dir (beton kaplama için kabul). Toplam kayıp sınırı aşıyorsa sınır, tünel ve boruya ekonomik
  çaplarındaki kayıpları oranında bölünür.
- Tünel fiyatı 300 USD/m³ kazı kabulüdür (iç çap + 0,6 m kesit). Zemin bunu birkaç kat değiştirebilir; ekranda değişir.
- Aynı yolda tek boru hesapta hep biraz ucuzdur. 5 m'den geniş boru sahada zor yapıldığı için varsa dar seçenek öne alınır.
- Serbest yüzeyli kanal yoktur.

Öneri, debi, düşü ve boy bilgisiyle saklanır. Bunlardan biri %3'ten çok değişirse ekran önerinin eskidiğini söyler.

## Büyüklüğe göre maliyet

Kullanıcının yazdığı birim fiyat aynen kullanılır. Yazmadıkları ölçeklenir; dayanak 60 MW, 100 m, 2 ünitedir:

| Kalem | Dayanak | Kat | Sınır |
|---|---|---|---|
| Türbin ve jeneratör | 450 USD/kW | (MW/60)^-0,2366 × (düşü/100)^-0,12 × (ünite/2)^0,2366 | 0,5-4 |
| Santral yapısı | 250 USD/kW | (MW/60)^-0,2366 × (düşü/100)^-0,12 | 0,5-4 |
| Yol, şantiye, sabit işler | 0008'deki | (MW/10)^0,5 | 0,2-3 |
| İletim hattı | 0008'deki | 100 kV altında 0,4 | |

Güç üssü Alvarado-Ancieta (2009), düşü üssü Ogayar ve Vidal'dir (2009). Santral yapısının aynı üsle değiştiği ve sabit işlerin
karekök kuralı kabuldür, kaynağı yoktur. Bunlar ön inceleme içindir, teklif değildir.

## Türbin debisi ve kurulum

- Yalnız akış yazılan projede türbin debisi, ortalama akışın 0,5-3 katı denenerek bulunur; her debide boru kendi ekonomik
  çapındadır. Akarsuyun doğal akışı değişmez. Suyu geçirilemeyen veya borusu sınıra uymayan debi atlanır ve nedeni saklanır.
- **Hiçbir debi kâra geçmiyorsa debi önerilmez.** Tasarım ekranı da "Bu kabullerle yapmamak daha iyi" der; en az zararlı boyut
  yalnız bilgi olarak yazılır.
- Hızlı tahmin gereken yerde (0036) yeni santral için kat 2'den 1,5'e indi.
- Bağlama yüksekliği 20 m yerine 2,5 × Q^0,4 (3-20 m) oldu. Baraj ile bağlama arasındaki düşü sınırı 120 × (MW/50)^0,861 m
  (5-120 m) ile güçle değişir; sınırın bir ve iki katı arasında kademeli geçilir. 1 m düşü veya 1 MW farkı projeyi
  değiştirmez, yarım MW'lık santrale yüksek baraj önerilmez. Bu sınırlar kabuldür.
- Türbin tipi düşüye göre seçilir; ünite debisi o tipe uymuyorsa uyanların en verimlisi alınır.
- Tasarım taraması bulunan boyutta 1-4 üniteyi de dener. Hızı 7 m/s'yi (tünelde 5 m/s'yi) veya kaybı %10'u geçen su yolu aday olmaz;
  borusu yazılmamış projede tünelin kaybı yine sayılır. Kullanıcının şimdiki borusu sınırı aşıyorsa yalnız kıyas içindir ve ekran bunu yazar.
- Baraj yüksekliği taramasında sınır her yüksekliğin kendi düşüsüyle yeniden denetlenir: düşü azalınca boru gerekiyorsa genişler,
  sınıra uyan çap yoksa o yükseklik atlanır.
