# 6. Hesap kuralları: PTF tahmini

Tarih: 2026-12-23. Durum: geçerli.

## Veri

Kullanıcı geçmiş PTF'yi kendisi indirip yapıştırır. Gerçek fiyat depoya, örneklere veya kurulum dosyasına
konmaz; geçmiş yalnız kullanıcının proje dosyasında durur. Saatler Türkiye saatidir (UTC+03:00). En çok 3
saatlik boşluk komşu değerlerle doldurulur, eksik ilk ve son gün atılır.

## Yöntemler

| Yöntem | Kural | Koşul |
| --- | --- | --- |
| Benzer gün | Salı-cuma: bir önceki gün. Pazartesi, cumartesi, pazar: geçen haftanın aynı günü | her zaman |
| Dört hafta | Son dört haftanın aynı gününün ortalaması | her zaman |
| Mevsim ve gün tipi | Hafta içi, cumartesi, pazar ve saate göre ortalama. Bir yıldan uzun geçmişte geçen yılın aynı ayı, son 8 haftanın geçen yılki aynı döneme oranıyla ölçeklenir | her zaman |
| Regresyon | Her saat için ridge: 1, 2, 3 ve 7 gün önceki aynı saat, dünün ortalaması, en azı, en çoğu, son saati, haftanın günü | 42 gün geçmiş, en çok 14 günlük tahmin |

Hangi yöntemin kullanılacağı geriye dönük denemeyle seçilir: geçmişteki en çok 40 ayrı günden, yalnız o
günden önceki veriyle tahmin yapılır ve ortalama mutlak hatası en küçük yöntem alınır. 62 günden uzun
tahminde her zaman mevsim ortalaması kullanılır.

Alt ve üst çizgi, denemelerdeki hataların saat başına %10 ve %90 değerleridir. Yöntem de aynı denemelerle
seçildiği için hata payı biraz iyimser olabilir.

## Tahminle planın değeri

Son 14 günün her biri için bir gün önceki tahminle plan yapılır, gerçekleşen fiyatla satılır ve fiyatı
bilen planla karşılaştırılır. Bu oran ekonomik analizdeki gelir gerçekleşme oranı olarak kullanılabilir.
Her gün başlangıç hacmiyle başlar ve biter; günler arası su taşımanın değeri bu orana girmez.

## Bilinen basitleştirmeler

- Resmî tatil, hava, talep, doğal gaz fiyatı ve tavan fiyat değişikliği bilinmez.
- Uzun dönem tahmini ortalamadır; saatlik oynaklığı ve ondan doğan geliri küçük gösterir.
- Santralin üretimi PTF'yi etkilemez.
