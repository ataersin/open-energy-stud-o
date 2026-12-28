# 0067: Tasarım denetimi, tutarlı örnek santraller ve iki hesap düzeltmesi

Kod: `src/hesplan/tasarim_denetimi.py`, `web/tasarimdenetimi.js`, `su_yolu.py`, `ekonomi.py`. Nedeni: 0066, 1. madde.

## Tasarım denetimi

Yeni santralde Özet ekranının başında tek tablo vardır. Satırları öbür ekranların kendi hesabından gelir, yeni fizik yoktur:

| Satır | Sınır | Hesap |
| --- | --- | --- |
| Borudaki su hızı | 7 m/s | 0061'deki öneri sınırı. Ekranlardaki 6 ve 8 m/s uyarıları da 7 oldu |
| Boruda kaybolan düşü | %10 | 0061 |
| Şebeke koparsa hız ve basınç artışı | %50, %30 | Santral dinamiği ekranı; sınırlar orada değişir |
| Taşkında tepeye kalan | gereken hava payı | Taşkın denemesi (0052) ve dalga hesabı (0025) |
| Savak genişliği | tepe uzunluğunun %80'i | Kalan %20 orta ayaklar ve yanlar için kabuldür |
| Gövde | bütün durumlarda yeterli | 0025 |

Hesaplanamayan satır "Hesaplanmadı" yazar, uygun sayılmaz.

## Uygunsuz ölçülerin düzeltilmesi

Model kurulunca ve "Uygunsuzları düzelt" düğmesiyle çalışır. Geçen ölçüye dokunmaz, değişenleri listeler:

1. **Boru ve vana.** Çap %5'lik adımlarla, en çok 1,5 katına kadar büyür; hem hız hem basınç sınırını tutan bir kapanma süresi bulununca
   durur. Volanla atalet en çok 1,5 katına çıkabilir. Bu da yetmezse boru önerildiği gibi kalır ve tablo uygunsuz yazar: denge bacası
   veya başka bir yol gerekir.
2. **Tepe payı.** Dalganın gerektirdiği hava payı eklenir, suyun yükselebileceği pay korunur.
3. **Savak.** Kapaksız genişlik gövdeye sığmıyorsa kapaklı savak konur: kapak yüksekliği gövdenin 0,6 katı, 2 ile 15 m arası; her
   kapak yaklaşık 12 m, en çok 50 kapak. 50 kapakta kapak eni 15 m'yi geçiyorsa savak değiştirilmez. O da sığmazsa beton bağlamanın tepesi uzatılır. Haritadan gelen tepe uzunluğu araziden ölçüldüğü için değişmez.
4. **Gövde.** Gövde hesabının verdiği yeterli en küçük taban veya eğim yazılır.

0,6, 12 m, %80 ve 1,5 kat ön tasarım için bizim kabulümüzdür, bir yönetmelikten alınmadı.

**Sınırları:** Volanın ve kapakların bedeli yatırıma katılmaz. Örnekler denetimden geçsin diye kârlı yapılmadı: fiyat ve birim maliyet
değişmedi. "Küçük HES" örneğinde boru boyu 383 m yerine 150 m'dir; 55 m düşüye 383 m boruyla ne çap ne volan yük atmayı kurtarıyordu.

## Su darbesi: süre bitmeden sonuç verilmez

Kısa boruda yavaş kapanma 200.000 adımda kesiliyor, yarım hesabın basıncı sonuç diye yazılıyordu (20 m boru, 300 s: 85 s'de duruyordu).
Artık kapanma dalga süresine göre çok yavaşsa boru daha az parçaya bölünür (en az 8) ve sürenin tamamı hesaplanır. Yine bitmiyorsa
sonuç verilmez, hata yazılır. Ani kapanma ve olağan süreler eski ayrıntısıyla kalır.

## IRR: yakın ve çakışık kökler

NPV'nin işareti 4.000 oranda taranıyordu; iki kök aynı aralığa düşünce atlanıyor, üç köklü akışa tek IRR yazılıyordu. Artık
x = 1/(1+r) polinomunun Bernstein katsayılarındaki işaret değişimi sayılır: 0 ise aralıkta kök yoktur, 1 ise tektir, çoksa aralık ikiye
bölünür. (1+r) olarak milyonda birden yakın kökler ayrılmaz, çakışık sayılır. Birden çok veya çakışık kökte IRR yazılmaz, "karar için
NPV kullanın" denir.
