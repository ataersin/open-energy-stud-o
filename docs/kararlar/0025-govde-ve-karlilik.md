# 0025: Gövde hesabı, kuyruksuyu ve kârlılık

## Beton ağırlık gövde

- 1 metrelik dilim, memba yüzü dik. Dolu göl derinliği projedeki baraj yüksekliğidir; tepe bunun "tepe payı" kadar
  üstündedir. Fizibilitedeki gövde hacmi tepe payını saymaz.
- Yükler: ağırlık, su itkisi, tabanda kaldırma, dalmış çamur (Rankine), depremde ağırlığın yatay payı ve Westergaard su
  itkisi (`7/12 k γ h²`, tabandan 0,4 h yukarıda).
- Kaldırma topuktan uca doğrusaldır; drenler (tabanda 0,1 h içeride) etkileri kadar düşürür. Bileşke orta üçte birin
  dışına çıkarsa taban açılmış sayılır ve orada tam su basıncı alınır. Deprem sırasında kaldırma değişmez.
- Sınırlar [USACE EM 1110-2-2200](https://damtoolbox.org/images/a/af/EM_1110-2-2200.pdf) Tablo 4-1: kayma güvenliği 2,0 /
  1,7 / 1,3; bileşke orta üçte bir / orta yarı / taban içinde. Boş göl, taşkınla aynı sınıfta sayılır.
- "Yeterli en küçük gövde": taban oranı 0,40'tan başlayarak 0,01 adımla aranır.

## Dolgu gövde

- Yüzeye paralel kayma (sonsuz şev), kohezyonsuz malzeme. Memba yüzünde depremde doygun ağırlık, batık ağırlığa
  oranla etki eder. Sınırlar 1,5 ve depremde 1,0 bu projenin kabulüdür.
- Dairesel kayma, sızma, çekirdek, ani boşalma ve sıvılaşma yoktur.

## Dalga ve hava payı

- Dalga TR-69, yüzde tırmanma ve Zuider Zee yığma bağıntıları;
  [USDA örneğiyle](https://damtoolbox.org/images/c/c0/WDEN-V01-I2-2013.07-Predicting_Wave_Runup_on_Dam_Slopes.pdf)
  sınandı (3,2 ft dalga, 2,9 ft tırmanma, 0,6 ft yığma). Dik yüzde tırmanma, dalga yüksekliğinin 1,5 katı alınır (kabul).

## Kuyruksuyu

- Projedeki düşü ortalama akıştaki su yüzeyine göredir. Türbin tam yükte çalışınca dere yükselir ve düşü azalır; bu
  fark Manning ile bulunup yıllık planda boru kaybı gibi düşülür. Türbin debisi ortalamadan küçükse fark sıfırdır.
- Dere genişliği yazılmamışsa `4,8 √Q` ile kestirilir. Saatlik takvimde bu etki henüz yoktur.

## Kârlılık

- Başabaş: NPV'yi sıfır yapan satış fiyatı, yatırım ve üretim; her biri tek başına, vergi yeniden hesaplanarak aranır.
- 1 MWh'nin dağılımı: gelir, işletme, yatırım ve vergi iskontolu enerjiye bölünür. Kalan, istenen getirinin üstündeki
  ek kazançtır.
