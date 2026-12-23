# 0011: Piyasadaki araçlardan alınan fikirler

Yalnız yöntem fikirleri alındı; kod alınmadı. Yöntemler açık yayınlardaki standart yöntemlerdir.

| Eklenen | Fikrin geldiği araç |
|---|---|
| Yıllık planda göl seviyesi ve suyun değeri | SHOP |
| Tasarım yağmurundan taşkına | HEC-HMS |
| Taşkının gölde ötelenmesi, savak genişliği | HEC-ResSim |
| Kurak ve sulu yıllar, P50 ve P90 | PLEXOS |
| NPV olasılık dağılımı | RETScreen |
| Kar erimesi, gölün çamurla dolması | SWAT |

## Yıllık planda göl seviyesi

- Kod: `fizibilite._yil_plani`. Güç = su x (o anki düşü - tam debideki boru kaybı). Gelir, su ile
  düşünün çarpımı olduğu için son planın çevresinde doğrusallaştırılıp en çok altı kez çözülür. Eski
  ve yeni planın en iyi karışımı alınır, bu yüzden gelir hiç azalmaz.
- Güç, ortalama hacimdeki düşüyle bulunan anma gücünü geçmez (jeneratör sınırı).
- Yıl kendini tekrarlar: yıl sonu hacmi yıl başına eşittir, başlangıç hacmini hesap seçer.
- Sınama: hacim ızgarasında ayrı bir dinamik programlama. Izgara inceldikçe (161, 321, 641 nokta) iki
  sonucun farkı üç örnekte %0,7-1,6'dan %0,0-0,3'e iner.
- Eşik fiyat: göldeki ek suyun değeri / o suyun üreteceği enerji. Fiyat eşiği geçince üretmek, suyu
  saklamaktan kârlıdır. Sınama: akış biraz artırılıp gelir farkına bakılır.
- Çalıştır düğmesi, kaskat ve rapor hâlâ sabit düşüyle hesaplar. İşletme takviminde jeneratör sınırı
  uygulanmaz.

## Taşkın denemesi

- Yağış: NASA POWER'ın 1991'den bu yana günlük yağışında her yılın en yağışlı günü, Gumbel dağılımı
  (moment yöntemi). Takvim gününden 24 saatlik yağışa 1,13 ile geçilir.
- NASA hücresi yaklaşık 50 km olduğu için şiddetli yağmuru az gösterir. Yağış çarpanının başlangıç
  değeri 1,5'tir ve varsayımdır.
- 35 yıllık kayıttan 1.000 ve 10.000 yıllık yağış bulmak uzun bir uzatmadır; belirsizliği büyüktür.
- Gün içi dağılım SCS Tip II, kayıp SCS eğri numarası (ilk kayıp 0,2 S), akış SCS birim hidrografı
  (tepe katsayısı 484), gecikme 0,6 x toplanma süresi, toplanma süresi Kirpich.
- Göl dolu başlar, türbinler durur, savak kapaksızdır: Q = 2,0 L h^1,5. Dolu seviyenin üstünde göl
  alanı sabit tutulur; gerçekte büyür, yani hesap güvenli yandadır.
- Sınama: eğri numarası elle, Tip II tablosuyla, öteleme SciPy diferansiyel denklem çözücüsüyle.
- Hangi tekerrürün isteneceğini uygulama söylemez; DSİ belirler.

## Kurak yıllar ve NPV olasılığı

- Her yılın akış katı, o yılın aylık yağış ve sıcaklığından 0007'deki yöntemle bulunur.
- Yıl planı dokuz akış katında çözülür, ara yıllar doğrusal bulunur. Her yıl kendi içinde planlanır;
  çok yıllık su biriktirme yoktur.
- P90: yılların veya denemelerin %90'ında aşılan değer.
- 5.000 deneme. Akış tahmini, fiyat ve yatırım bağımsız lognormaldir; standart sapmalar %25 (ölçüm
  varsa %10), %15 ve %20 varsayımdır. İşletme yılları geçmiş yıllardan rastgele çekilir.
- Geçmiş yoksa yıllık akışın değişkenliği %25 varsayılır ve ekranda yazılır.
- Vergi ve zarar devri `ekonomi.nakit_akisi` ile aynıdır; testle karşılaştırılır.

## Kar ve çamur

- 0 derecenin altındaki yağış birikir, ısınınca derece başına günde 3 mm erir. Yalnız hava
  tahmini penceresinde yağan kar izlenir; önceden yerde duran kar mevsim normalinin içindedir.
- Gölde tutulan çamur payı Brune eğrisinin orta çizgisi: x / (0,012 + 1,02 x), x = hacim / yıllık
  akış. Kuru birim ağırlık 1,1 t/m3.
- Başlangıç değeri 170 t/km2/yıl. Öztürk'ün (IAHS 236) 25 Türkiye havzası için verdiği 12-609
  aralığının ağırlıksız ortalaması yaklaşık 167'dir. Bu değerler yalnız askıdaki malzemedir.

## Kaynaklar

- HEC-HMS Technical Reference Manual (CPD-74B); HEC-ResSim User's Manual (CPD-82)
- TxDOT Hydraulic Design Manual, NRCS boyutsuz birim hidrograf tablosu
- Öztürk, IAHS Yayını 236: https://iahs.info/uploads/dms/10423.65-71-236-Ozturk.pdf
- SHOP tanıtımı: https://www.sintef.no/globalassets/project/brukermote-produksjonsplanlegging/poster/shop.pdf
