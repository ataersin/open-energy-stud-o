# 0065: Haftalık üretim planının hızlandırılması

Kod: `src/hesplan/degisken_dusu.py`, `unite.py` (`zarf_plani`), `kaskat.py` (`plan_ayari`, `sure_doldu`). Yöntemin aslı:
`0010-degisken-dusu.md`. Kabul ölçüsü: 0064, C.

## Süre nereye gidiyordu?

Düşü göl seviyesiyle değişince planlayıcı düzeltilmiş fiyatla yeniden çalıştırılır (0010). Üniteli santralde her tur, hangi ünitenin
hangi saatte çalışacağını baştan sona yeniden arıyordu; süre bu arama kadardı. Oysa ara turlardan yalnız sonraki turun fiyatı alınır.
"Su tahmini şaşarsa" aralığı yarım saniye kadar sürdüğü için asıl plandan ayrılmadı.

## Yöntem

Hızlı yol yalnız 4 günden uzun, en çok 240 adımlık (saatlik adımla 10 gün) üniteli planda çalışır. Daha kısa ve daha uzun planda, işletme
kurallı ünitelerde (en az çalışma süresi gibi) ve ünitesi tanımlı olmayan santralde yöntem 0010'daki gibi kaldı.

1. İlk plan geniş aralıkla bulunur (2e-3), gerçek düşüyle simüle edilir ve aday olarak saklanır.
2. Düzeltilmiş fiyat üç turda, ünite kararı olmadan bulunur: güç eğrisinin üst zarfı kullanılır, doğrusal ve hızlıdır. İlk turda fiyat
   bütünüyle yenilenir, sonrakilerde öncekiyle ortalanır. Aynı gelirli çözümler arasında gereksiz savak bırakmayan seçilir.
3. Ünite kararı dar aralıkla (2e-4) verilir. Bu plandan bulunan fiyat ortalamada on binde 5'ten çok değiştiyse karar bir kez daha verilir.
4. Bütün adaylar gerçek düşüyle simüle edilir. Kurala uyan plan önce gelir, sonra geliri yüksek olan seçilir.

**Süre:** ünite kararı bir çözümde en çok 8 s arar. Doğrusal çözümler ve yeniden denemeler dahil bütün çözümler aynı 20 saniyeden yer;
süre bitince eldeki plan kalır. Hiç plan çıkmadıysa eski yol baştan, kendi sınırlarıyla denenir; yalnız bu durumda toplam 20 s'yi aşar. Herhangi bir arama yarım kalırsa (uzun planın pencereleri dahil) eldeki en iyi uygun plan verilir
ve ekranda yaklaşık olduğu yazar.

## Ölçüm

Aynı makinede, eski ve yeni kod art arda, 25 sentetik durum x 3 fiyat serisi = 75 çift (3-450 hm³ göl, 1-4 ünite, farklı üniteler, negatif
fiyat, kaskat, 1-30 gün). Süre, "az ve çok su" aralığıyla birlikte bütün hesaptır. Hızlı yola giren 51 çift:

| Plan | Çift | Eski ortanca, s | Yeni ortanca, s | Oran | Gelir farkı ort., % | En kötü, % | En iyi, % |
|---|---|---|---|---|---|---|---|
| Küçük göl (3 ve 5 hm³), 7 gün | 21 | 8,2 | 3,9 | 0,51 | 0,00 | -0,09 | 0,08 |
| Orta göl (12 hm³), 7 gün | 9 | 2,3 | 1,9 | 0,84 | 0,14 | 0,03 | 0,32 |
| Büyük göl (60 ve 450 hm³), 7 gün | 18 | 2,7 | 1,9 | 0,77 | 0,01 | -0,02 | 0,07 |
| Art arda iki santral, 7 gün | 3 | 21,2 | 11,4 | 0,84 | 0,07 | -0,00 | 0,16 |

51 çiftte süre oranının ortancası 0,71; toplam 308 s yerine 185 s; %95'lik süre 15,8 s yerine 8,9 s. Öbür 24 çiftte gelir eskiyle aynıdır.
Aynı 75 çift ikinci kez ölçüldü. Yeni kodun gelirleri aynı çıktı; eskinin 12 s tur sınırına takılan bir durumu %0,03 değişti. Haftalık oran 0,79, toplam 327 s yerine 207 s, %95'lik süre 16,5 s yerine 9,5 s.

- **Gelir ölçüsü 75 çiftin hepsinde tuttu:** hiçbirinde gelir max(100 TL, binde 1)'den fazla düşmedi. İhlal, farklı son hacim ve süre aşımı yok.
- **Süre hedefi tutmadı:** 0064 ortanca sürenin yarıya inmesini istiyordu. Kazanç en çok uzun süren küçük göllü santraldedir.

Yarı süreye inen ilk hâlde (3. adımda tek karar, 3 ve 30 günlük planlarda da hızlı yol) 75 çiftin 5'inde gelir binde 1,1 - 2,5 düştü.
Bu yüzden bırakıldı: gelir, hızdan önce gelir.
