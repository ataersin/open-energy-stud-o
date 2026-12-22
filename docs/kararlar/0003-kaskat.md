# 3. Hesap kuralları: kaskat

Tarih: 2026-12-22. Durum: geçerli. Tek santral kuralları (0001) her santral için aynen geçerlidir.

## Su yolu

- Santraller yukarıdan aşağıya sıralanır. Üst santralin bıraktığı **bütün su** (türbin, savak ve
  baypas can suyu) `ulasim_saat` sonra alt rezervuara ulaşır. Suyun şekli değişmez, yolda kayıp yoktur.
- Alt santralin giriş serisi yalnız **ara havzadan** gelen sudur. Üstten gelen su buna eklenir.
- `ulasim_saat`, adım süresinin tam katı olmalıdır. `L` adımlık gecikmede:

```
giriş_toplam[t] = ara_havza[t] + üst_bırakılan[t − L]
```

- İlk `L` adımda alta ulaşan su, dönem başlamadan önce bırakılmıştır. Kullanıcı bunu
  `gecmis_birakilan_m3s` ile yazar: tek sayı veya en eskiden yeniye `L` sayı. Varsayılanı yoktur.

## Yoldaki su

Son `L` adımda üstten bırakılan su dönem içinde alta ulaşmaz. Bu su kaybolmuş sayılmaz: dönem başında ve
sonunda yoldaki hacim ayrı raporlanır ve bütün sistemin su dengesi bununla birlikte denetlenir. Planlayıcı
sondaki yoldaki suya gelir yazmaz.

## Amaç

Seçim sırası tek santraldeki gibidir, bütün santraller birlikte ele alınır:

1. En yüksek toplam gelir
2. En az toplam savaklanan su
3. Dönem sonunda rezervuarlarda en yüksek **enerji**. Üstteki 1 hm³, altındaki santrallerden de geçeceği
   için daha değerlidir. Tek santralde bu, en yüksek son hacim demektir.

Son hacim koşulu her rezervuara ayrı uygulanır. Bütün santraller aynı zaman ve fiyat serisini kullanır.

Çözüm yoksa tek santraldeki sıra geçerlidir ve eksik, santral adıyla söylenir.

## Bilinen basitleştirmeler

- Gecikme debiden bağımsızdır; gerçekte yüksek debide su daha hızlı gider.
- Alt rezervuarın seviyesi üst santralin düşüsünü etkilemez.
- Yalnız tek kol vardır; iki kolun birleştiği düzen desteklenmez.
- Ekonomik analiz henüz kaskat dosyası almaz.

## Doğrulama (2026-12-22)

- Planlayıcıyı görmeden yazılan bir dinamik programlama çözücüsü 4.000 küçük rastgele kaskatta aynı
  çözülebilirlik sonucunu ve aynı geliri verdi.
- RTC-Tools 2.8.3 ile 168 saatlik, 3 saat gecikmeli üç kaskatta gelir farkı %0,0000001 oldu. Bu,
  amaçlar arasında bırakılan paydır. Karşılaştırmada dönem öncesi debi sabit alındı: RTC-Tools'a verdiğimiz
  değişken geçmiş serisinin yalnız son değeri kullanıldı. Değişken geçmiş ilk yöntemle denetlendi.
