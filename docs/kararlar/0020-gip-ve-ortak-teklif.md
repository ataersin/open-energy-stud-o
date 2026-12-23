# 0020: Gün içi piyasası ve ortak teklif

## Gün içi piyasasında alım satım

Üretim gün öncesinde satılmıştır. Santral bir saatte satılandan çok üretirse fazlayı GİP'te satar, az üretirse eksiği
GİP'ten alır. Bu yüzden GİP fiyatı yazılan saatte üretimin değeri PTF değil o fiyattır.

- Plan (0016'daki model) bu fiyatlarla yeniden çözülür. Satılandan her sapma, yazılan "alış satış makası ve ücret"
  oranı kadar gider yazar. %1 varsayımdır, kullanıcı değiştirir; EPİAŞ'ın işlem ücreti ayrıca doğrulanmadı.
- Teslimata 60 dakikadan az kalan saatte işlem yapılamaz
  ([EPİAŞ duyurusu](https://www.epias.com.tr/tum-duyurular/piyasa-duyurulari/elektrik/gip/gipte-fiziki-teslimattan-once-islem-suresinin-60-dakikaya-dusurulmesi/)).
  Uygulama saati tam saat bildiği için en erken iki saat sonrasını açık sayar.
- Fiyatı yazılmayan veya kapanmış saatte fark dengesizliğe düşer ve %6 giderle cezalandırılır (2026'nın en yüksek
  katsayısı, 0019).
- **Kazanç:** yeni planın değeri eksi satılan planı koruyan işletmenin değeri. İkisi de aynı su ve kurallarla yürütülür,
  dönem sonunda gölde kalan suyun farkı da sayılır. Bu nedenle kazanç, işlemlerin nakdinden farklı olabilir.
- Yazılan fiyattan istenen miktarın bulunacağı varsayılır. Derinlik, blok emir ve fiyatın işlemle değişmesi yoktur.
- Uygulama emir göndermez.

## Ortak teklif

- Projedeki bütün santraller kaskat modeliyle (0003) birlikte saatlik planlanır; üstten bırakılan su yolculuk süresi
  sonunda alta gelir. Alttaki santralin akışı üsttekini de içerdiği için aradaki fark kendi suyu sayılır. Plan 1, 3 veya 7 gündür.
- Her santralin en düşük fiyatı 0019'daki kuralla bulunur. Bir saatteki miktarlar en düşük fiyata göre dizilir ve
  "bu fiyattan bu kadar MWh" basamağı çıkar.
- Tablo saatlik tekliftir, blok bağı taşımaz. Yalnız bir kısmı kabul edilirse en az çalışma süresi bozulabilir;
  o zaman GİP ekranıyla düzeltilir.
- En düşük fiyat, üstte saklanan suyun alttaki santrale etkisini saymaz.
