# 0065: Üretim planının hızlandırılması

Kod: `src/hesplan/degisken_dusu.py`, `unite.py` (`zarf_plani`), `kaskat.py` (`plan_ayari`, `sure_doldu`). Yöntemin aslı:
`0010-degisken-dusu.md`. Karar ve kabul ölçüsü: 0064, C.

## Süre nereye gidiyordu?

Düşü göl seviyesiyle değişince planlayıcı düzeltilmiş fiyatla yeniden çalıştırılır (0010). Üniteli santralde her tur, hangi ünitenin
hangi saatte çalışacağını baştan sona yeniden arıyordu; süre bu arama kadardı. Oysa ara turlardan yalnız sonraki turun fiyatı alınır.
"Su tahmini şaşarsa" aralığı ölçümde yarım saniye kadar sürdüğü için asıl plandan ayrılmadı.

## Yöntem

1. İlk plan geniş aralıkla bulunur (2e-3). Bu, bir başlangıç noktasıdır ve gerçek düşüyle aday olarak saklanır.
2. Düzeltilmiş fiyat üç turda oturur. Bu turlarda ünite kararı yoktur: santralin güç eğrisinin üst zarfı kullanılır, doğrusal ve hızlıdır.
   İlk turda fiyat bütünüyle yenilenir, sonrakilerde öncekiyle ortalanır. Aynı gelirli çözümler arasında gereksiz savak bırakmayan seçilir.
3. Ünite kararı en sonda bir kez, dar aralıkla verilir (2e-4, en çok 8 s). 10 günden uzun planda aralık 1e-3'tür; işletme kurallı
   üniteler (en az çalışma süresi gibi) eski süre sınırını korur.
4. Bütün adaylar gerçek düşüyle simüle edilir. Kurala uyan plan önce gelir, sonra geliri yüksek olan seçilir.

Süre biterse o ana kadarki en iyi uygun plan kullanılır ve ekranda yaklaşık olduğu yazar. Ünitesi tanımlı olmayan santralin hesabı değişmedi.

## Ölçüm

Aynı makinede, eski ve yeni kod art arda, 25 sentetik durum x 3 fiyat serisi = 75 çift (3-450 hm³ göl, 1-4 ünite, farklı üniteler, negatif
fiyat, kaskat, 1-30 gün). Süre, "az ve çok su" aralığıyla birlikte bütün hesaptır.

| Plan | Çift | Eski ortanca, s | Yeni ortanca, s | Gelir farkı ort., % | En kötü, % | En iyi, % |
|---|---|---|---|---|---|---|
| 1 günlük | 6 | 0,9 | 0,5 | -0,02 | -0,04 | 0,01 |
| 3 günlük | 6 | 3,5 | 1,9 | -0,08 | -0,25 | 0,03 |
| 7 günlük, tek santral | 48 | 3,8 | 2,0 | 0,02 | -0,12 | 0,21 |
| 7 günlük, art arda iki santral | 3 | 23,1 | 9,4 | 0,04 | -0,01 | 0,16 |
| 7 günlük, sabit düşü | 6 | 0,5 | 0,5 | 0,00 | 0,00 | 0,00 |
| 30 günlük | 6 | 9,8 | 10,6 | 0,56 | -0,22 | 1,29 |

Bütünü: süre oranının ortancası 0,55; toplam 462 s yerine 222 s; %95'lik süre 15,9 s yerine 10,7 s; en uzunu 29,5 s yerine 15,4 s. Gelir ortalama
%0,05 arttı. Hiçbir çiftte kural ihlali veya farklı son hacim çıkmadı.

**Kabul ölçüsü tam tutmadı.** 0064 her durumda "eskiden en çok 100 TL veya binde 1 düşük" ve ortanca sürenin yarıya inmesini istiyordu:

- Süre oranı 0,55; hedef 0,50 idi. 30 günlük plan hızlanmadı.
- 75 çiftin 5'inde gelir sınırın altında kaldı: %0,11, %0,12, %0,19, %0,22 ve %0,25. 10 çiftte ise yeni plan aynı ölçüyle eskiden iyi, en çok %1,3.

Yine de uygulandı. İki yöntem de yaklaşıktır (0010) ve en iyi olduğu kanıtlanmaz; aralarındaki fark iki yöne dağılıyor, ortalaması artı.
En kötü fark da fiyat tahmininin yanılmasından çok küçük. Denenip bırakılanlar: sonda ikinci bir ünite kararı (süre oranı 0,83, kazanç
yok denecek kadar az), dört fiyat turu, ilk turda da ortalama (3 günlük planda gelir %0,46'ya kadar düştü).
