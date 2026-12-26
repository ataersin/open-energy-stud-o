# 0051: Türbin seçimi ve verim tepesi

Ekran: Santral, Türbin seçimi. Hesap: `src/hesplan/turbin_secimi.py`, `verim.dusulu_verim`.

## Hangi tip nerede çalışır

Bir tip, bir ünitenin debisi ve düşüsü için aşağıdakilerin hepsini sağlarsa uygundur:

| Denetim | Değer | Dayanak |
|---|---|---|
| Düşü | Kaplan ve pervane 2-40, Francis 25-350, Pelton 50-1300, çapraz akışlı 5-200 m | ESHA rehberi, tablo 6.3 |
| Özgül hız nQE | Pelton (jet başına) 0,005-0,025; Francis 0,05-0,33; Kaplan ve pervane 0,19-1,55 | ESHA rehberi, tablo 6.2 |
| Devir | 60-1500 dev/dk, 50 Hz'e uyan hız | Varsayım |
| Çark çapı | 0,3 m ile Pelton 5, Francis 10, Kaplan 11 m | Yapılmış en büyükler düzeyinde, varsayım |
| Çapraz akışlı ünite | en çok 9,8 m³/s ve 5 MW | Çap bağıntısının sınırı; üretici Ossberger |

`nQE = n sqrt(Q) / (g H)^0,75` (n devir/s). Devir, düşünün tipik özgül hızından bulunur; sınırın dışına düşerse sınırdaki
senkron devir alınır. Pelton'da uygun çıkan en az jet sayısı (1-6) kullanılır. Kaplan büyük santrallerde 40 m'nin üstünde de
yapılır; rehber küçük HES içindir, sınırlar bu yüzden temkinlidir.

## Yıllık üretim karşılaştırması

- Debi süreklilik eğrisi boyunca, göl yokmuş gibi. Can suyu türbinden geçmiyorsa önce düşülür.
- Su eş ünitelere eşit bölünür; her debide en çok gücü veren ünite sayısı çalışır. En az yükün altındaki su kullanılmaz.
- En yüksek türbin verimi: Francis 0,94, Kaplan 0,93, pervane 0,91, Pelton 0,90 (tek jet 0,89), ESHA tablo 6.7; çapraz akışlı
  0,79 (0005'teki eğri). Jeneratör ve trafo birlikte 0,96, varsayım.
- Önerilen: en çok üretenin en az %98,5'ini üreten en az üniteli seçenek. Fiyat ve işçilik hesaba girmez.

## Düşü değişince verim

Devir sabitken düşü tasarımdan (Hd) ayrılırsa, benzerlik kuralıyla en verimli debi `sqrt(H/Hd)` ile kayar ve tepe alçalır:

```
verim(Q, H) = verim_egrisi(x r) × (1 - k (r - 1)²) / max(1, x r)      r = sqrt(Hd / H), x = Q / Qtam
```

Son çarpan, düşük düşüde kanat tam açıkken geçebilecek debiden fazlasının güç vermemesidir.

| Tip | k | Dayanak |
|---|---|---|
| Pelton, çapraz akışlı | 1 | Kepçe hızı oranı `f = r/2` için `4 f (1 - f) = 1 - (r - 1)²`, türetildi |
| Francis | 3,6 | %65 düşüde tepe verim %94-95'ten %75 dolayına iner (IEA Hydro 3.1, türbin seçimi) |
| Kaplan, pervane | 1,9 | %60 düşüde 15 puan, %140 düşüde 2-5 puan kayıp (aynı kaynak, pervane; Kaplan için temkinli) |

- Francis ve Kaplan'da %65-125 düşü, genel çalışma sınırı olarak çizilir (aynı kaynak).
- Planlarda bu etki varsayılan olarak kapalıdır, çünkü üretici eğrisine değil genel sınır değerlerine dayanır. Türbin seçimi
  ekranından açılır (`dusuye_gore_verim`). Açıkken plan, düşük seviyedeki verim kaybını suyun değerine katar.
- Eğrisi elle yazılan, sabit verimli veya farklı üniteli türbinde etki yoktur; orada üreticinin düşü-debi tablosu girilir.

## Kaynaklar

- ESHA, Guide on How to Develop a Small Hydropower Plant (2004):
  https://www.canyonhydro.com/images/Part_2_ESHA_Guide_on_how_to_develop_a_small_hydropower_plant.pdf
- Standards/Manuals/Guidelines for Small Hydro Development 3.1:
  https://www.ieahydro.org/media/4992a422/3-1-Selection-of-turbine-and-governing-system.pdf
- Ossberger çapraz akışlı türbin: https://www.energy-xprt.com/products/cross-flow-hydro-turbines-549398
