# 0016: Gün içi plan

Amaç, şu anki göl, akış ve ünite durumundan başlayıp yarının sonuna kadar hangi saatte kaç ünitenin hangi yükte
çalışacağını bulmak, yeni bilgi gelince planı yenilemektir.

## Plan

- Çözücü 0005'teki ünite modelidir. Son açma veya kapamanın saati verilir; en az çalışma ve duruş süreleri kaldığı yerden sayılır.
- Farklı ünitelerde paylaşım ve çalışan üniteler 0033'teki gibidir. Yük, eş üniteler arasında eşit bölünür. Ekrandaki verim grafiği, her debide en verimli ünite sayısını gösterir.
- Ölçülen akış, tahmine oranlanır. Fark ilk saatte tam uygulanır ve 24 saatlik sabitle azalır.
- Açıklanan PTF yazılırsa o saatlerde tahminin yerine geçer.
- Satılan üretim yazılırsa, ondan sapmanın bedeli fiyatın %3'üdür. Bu, dengesizlik fiyatındaki
  [k ve l katsayılarıdır](https://www.dunyaenerji.org.tr/wp-content/uploads/2020/02/UzlastirmaSunum25Subat2020.pdf) (0,03 en düşük
  değerdir; 2026'da sistemin yönüne göre 0,06 da olabilir, bkz. [0019](0019-isletme-masasi.md)). Sistem marjinal fiyatının PTF'den farkı ve KÜPST hesaplanmaz.
- Düşü seviyeyle değişiyorsa, gölde bekleyen suyun sonraki saatlerin düşüsünü artırma değeri fiyattan düşülür (0010'daki
  düşünce). Plan iki tur çözülür, gerçek düşüyle en çok kazandıran seçilir. Denemedeki ara yenilemeler tek turdur.
- Yarının sonunda istenen hacim 0009'daki kuraldır. Ünite kuralları buna izin vermezse hedef adım adım gevşer.
- Tek santral içindir; kaskatta seçili santral hesaplanır.

## Deneme

Bir gün önce tahminle plan yapılır ve saatlik üretim satılır. Sonra tahminden sapan bir gün üretilir:

- **Sabah planı:** değişmeden uygulanır. Su yetmezse yük ve ünite azaltılır; göl taşacaksa çalışan ünite tam yüke çıkar.
- **Yenilenen:** bugünün PTF'si günün başında, yarınınki 14:00'te öğrenilir. Akış tahminden %2 saparsa plan o saatte yeniden çözülür.
  Yeni plan eskisinden iyi değilse eskisi sürer.
- **Geleceği bilen:** bütün gerçek değerleri baştan görür. Yaklaşık üst sınırdır.

Göldeki farklı su, ertesi günün gerçek fiyatıyla yapılacak geliriyle sayılır. Akış sapması, planın kullandığı 24 saatlik
hafızayla üretilir; bu, yenilenen plana biraz avantaj sağlar. Kazanç gerçek santralde daha küçük olabilir.

Bir örnekte (80 m, üç Francis ünite, 4 hm3 kullanılabilir göl; akış hatası %20, fiyat hatası %10) 11-14 günlük
denemelerin ortalaması:

| Ay | Yenilemenin kazancı | Geleceği bilen planla farkın kapatılan payı | Önde olduğu gün |
| --- | --- | --- | --- |
| Şubat | %0,2 | %31 | 10 / 14 |
| Mayıs | %1,0 | geleceği bileni geçti | 8 / 13 |
| Eylül | %1,7 | %57 | 8 / 11 |

Mayısta yenilenen plan geleceği bileni %0,3 geçti. Çözücü süreyle sınırlı olduğu ve yarından sonrasını kaba saydığı için
"geleceği bilen" kesin üst sınır değildir. Süre sınırı yüzünden gün sayısı ve sonuçlar bilgisayara göre biraz değişir.

## Sınama

- Küçük örnekte plan, bütün açık-kapalı dizilerini deneyen aramayla aynı geliri bulur.
- Güç eğrisi bu planda %1 hatayla parçalanır (0005'te %0,1). Çözüm hızlanır; gelir yine gerçek eğriyle hesaplanır.
- 70'ten çok rastgele santralde (altı türbin tipi, 1-6 ünite, birkaç saatlik ile 100 günlük göl) hacim sınırları hiç aşılmadı.
- Son düzeltmeden sonra yinelenen 28 santralin 27'si çözüldü. Birinde su, altı ünitenin altı saatlik en az çalışma süresine
  yetmedi; uygulama plan yerine bunu söyler.
- Yenilenen plan her gün kazandırmaz; birkaç gün üst üste denenmelidir. Türbin akışa göre çok büyükse ve günde birkaç saat
  çalışıyorsa, dönem sonu hacmine tam varılamadığı için geleceği bilen plan bile öbürlerinin gerisinde görünebilir.
