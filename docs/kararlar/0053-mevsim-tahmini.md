# 0053: Gelecek altı ayın su tahmini

Ekran: Su, Mevsim su tahmini. Hesap: `src/hesplan/mevsim_tahmini.py`. Günlük tahmin (0041, 0045) 30 günde biter; bu hesap
gölü doldurma, bakım ve uzun dönem satış için altı ayı 30 günlük dönemlerle verir.

## Yöntem

1. Seçili GloFAS hücresinin günlük debisi alınır (bugün yaklaşık 1997'den düne kadar). 29 Şubat atılır.
2. Değişkenler, tahmin gününden önceki 7, 30 ve 90 günün ortalama debisinin logaritmasıdır.
3. Her dönem için, önceki yılların aynı gününden kurulan ridge regresyonu (ceza 0,3) dönem ortalamasının logaritmasını verir.
4. %80 aralık, kalan sapmanın 1,28 katıdır. Ortadaki değer (P50) beklenen diye gösterilir.
5. **Beceri** = 1 - (tahminin hata karesi / mevsim normalinin hata karesi). Her yıl yalnız önceki yıllardan öğrenilir, ilk 10 yıl
   yalnız öğrenmededir. Beceri sıfır veya eksiyse o dönemde mevsim normali kullanılır.
6. Sonuç, GloFAS'ın kendi normaline oranıyla projenin aylık akışına taşınır. Projedeki akış değişirse oran kalır.

## Sınama

Fırat dışındaki yayımlanmış istasyonların yakınındaki 46 GloFAS hücresi (yağış alanı 800 km²'den büyük), her ayın ilk günü:

| Dönem | Beceri, ortanca | Normalden kötü çıkan nokta | "Bugünkü sapma aynen sürer" |
|---|---|---|---|
| 1. 30 gün | %50 | %0 | %33 |
| 2. | %25 | %11 | -%3 |
| 3. | %11 | %24 | -%27 |
| 4. | %5 | %30 | -%42 |
| 5. | -%3 | %59 | -%45 |
| 6. | -%5 | %67 | -%57 |

Gerçek değer dönemlerin %80-81'inde aralıkta kaldı. Tek bir noktada ve tek bir günde 15-20 deneme yılı vardır; ekrandaki
beceri bu yüzden kabadır.

Sınama GloFAS'ın kendi serisiyledir. Model akışı gerçek akarsudan düzgün olabilir; ölçülen akışta beceri daha düşük çıkabilir.

## Denenip alınmayan

Aynı kayıttan haftalık değişkenlik ve süreklilik bulunup "suyun değeri" hesabına (0022) verildi. Son 15 yılda, ilk 14 yıldan
öğrenilen değerlerle: 30 günlük gölde gelir ortalama %0,07, 90 günlük gölde %0,79 azaldı. Kazanç olmadığı için bağlanmadı;
oradaki varsayımlar (%50 ve %80) kaldı.

## Sınırlar

- Hava tahmini, deniz sıcaklığı ve ölçülen kar girmez. Karın bilgisi yalnız akışa yansıdığı kadardır.
- Üstteki barajın işletmesi değişirse geçmiş geçerliğini yitirir.
- GloFAS'ın son günlerdeki akışı yanlışsa ilk dönem de yanlış olur.
