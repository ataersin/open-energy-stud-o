# 0054: Fiyat riski

Ekran: Üretim planı, Fiyat riski. Hesap: `src/hesplan/fiyat_riski.py`. Soru: "Fiyat tahmini tutmazsa bu plan ne kazanır?"

## Yöntem

1. Tahmin yöntemi, geçmişteki en çok 40 ayrı günde sınanır (0006). Her sınamanın saatlik hatası bugünkü tahmine eklenir;
   her biri olası bir **fiyat yoludur**. Hata bütün olarak taşınır, saatler ve günler arasındaki bağ korunur. Tavan ve
   taban tahmindekiyle aynıdır. Açıklanmış fiyat bütün yollarda aynıdır.
2. Bugünkü plan bütün yollarda satılır: %10, %50, %90 gelir ve en kötü onda birin ortalaması.
3. Yolların bir bölümünde (1 günde 20, 3 günde 12, 7 günde 8) plan, o fiyat baştan biliniyormuş gibi aynı kurallarla yeniden
   çözülür. Farkın ortalaması **fiyatı bilmemenin bedelidir**.
4. **Çalışma payı:** bir saatin bu planların kaçında çalıştığı. Plandaki en büyük gücün %5'inden az üretim çalışma sayılmaz.

| Durum | Planda | Pay |
|---|---|---|
| Sağlam | var | en az %80 |
| Fiyata bağlı | var | %40-80 |
| Zayıf | var | %40'tan az |
| Yedek saat | yok | en az %40 |

Eşikler seçimdir. Sekiz yolda pay %12,5 adımlarla değişir.

## Sınırlar

- Su beklenen değerde tutulur; suyun belirsizliği üretim planı ekranındadır.
- Yollar geçmişteki hata kadar yayılır. Tavan fiyat, yakıt veya kural değişirse gelecek geçmişe benzemez.
- Yöntem aynı denemelerle seçildiği için hatalar biraz iyimser olabilir (0006).
- Dönem sonu göl hedefi bütün planlarda aynıdır. Hedefin üstünde kalan suyun farkı paraya çevrilmez.
- Değişken düşüde "bilen" plan da yaklaşıktır (0010); bugünkü plan o yolda daha iyiyse o sayılır, bu yüzden bedel eksi çıkmaz.
- Ekran teklif vermez. Yedek saat ile plandaki saat birlikte kabul edilirse göldeki su yetmeyebilir.

## Denetim

Sabit düşülü, kuralsız ve altı saatlik suyu olan santralde bütün gelirler ve paylar, saatlerin fiyata göre sıralanmasıyla
bulunan değerlerle aynıdır (`tests/test_fiyat_riski.py`).
