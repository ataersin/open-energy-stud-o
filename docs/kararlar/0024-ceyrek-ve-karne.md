# 0024: 15 dakikalık program ve tahmin karnesi

## 15 dakikalık program

- Saatlik planın enerjisi korunur; yük, 15 dakikalık dilimlere doğrusal programlamayla bölünür. Yük bir ünite için
  dakikada en çok ünite gücünün %5'i kadar değişir (varsayım, ekranda değiştirilir).
- Üniteler devreye girerken en az yükün altından geçebilir. Rampa yüzünden üretilemeyen enerji "sapma" olarak gösterilir.
- Türkiye'de satış ve uzlaştırma saatliktir. 15 dakikalık uzlaştırma için hazırlık süresi 5 Aralık 2026 tarihli Resmî
  Gazete'de [1 Ocak 2028'e ertelendi](https://yesilhaber.net/dengeleme-15-dakika-hazirlik-2028/) (ikincil kaynak). Bu
  yüzden "çeyrek fiyatından kazanç" yalnız fikir verir: çeyrek fiyatları komşu saatlerin eğiminden kestirilir.
- Program santrale gönderilmez; tablo olarak yazılır.

## Tahmin karnesi

- Son 60 günün her biri, yalnız bir önceki güne kadarki fiyatlarla yeniden tahmin edilir. Yöntem de bu günlerden önceki
  verilerle seçilir; geleceğe ait bilgi kullanılmaz.
- Kıyas: dünün, hafta sonu ve pazartesi için geçen haftanın aynı gününün fiyatını kopyalamak.
- Yakalanan gelir: tahminin seçtiği 8 saatin gerçek geliri, gerçekten en pahalı 8 saatin gelirine oranla.
- Not sınırları (hata, kopyalamanın %75, %92 ve %102'si) bu projenin kabulüdür.
- Gerçek EPİAŞ verisi depoya girmez; karne kullanıcının bilgisayarındaki geçmişle çıkar.
