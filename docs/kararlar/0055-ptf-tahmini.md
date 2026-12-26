# 0055: PTF tahmini, ikinci sürüm ve piyasa saatleri

Hesap: `src/hesplan/fiyat.py`, `src/hesplan/uygulama/ulke_hava.py`. Ekranlar: Piyasa fiyatları, PTF tahmini. 0006'nın
üstüne eklenir; orada yazan sınama ve aralık kuralları aynıdır.

## Neden önemli?

Santral, yarının 24 saati için teklifini fiyatı bilmeden verir. EPİAŞ'ın gün öncesi piyasası (GÖP) saatleri:

| Saat | Ne olur? |
|---|---|
| 00:00-12:30 | Yarın için teklif verilir |
| 12:30-13:30 | Teklifler doğrulanır, fiyat hesaplanır |
| 13:30-14:00 | İlk PTF yayımlanır; 13:50'ye kadar itiraz |
| 14:00 | PTF kesinleşir |
| 18:00'den sonra | Yarının gün içi piyasası (GİP) açılır; teslimattan 60 dakika önce kapanır |

Kaynak: [EPİAŞ GÖP süreç duyurusu](https://www.epias.com.tr/tum-duyurular/piyasa-duyurulari/elektrik/gop/gun-oncesi-piyasasi-ve-ikili-anlasma-bildirim-sureclerin-yeniden-belirlenmesi-hk/).
GİP saatleri ikincil kaynaktandır. Gecikme olan günlerde EPİAŞ ayrıca duyurur.

## Değişen yöntem

- **Bütün saatler:** iki yerine beş geçmiş uzunluğuyla (56, 84, 180, 364 ve 500 gün) ayrı ayrı öğrenir, ortalaması alınır.
  Yük, rüzgâr ve güneş tahminlerinin yalnız yarınki değil, dünkü ve geçen haftaki değerleri de girdidir.
- **Birleşim:** 1/2 bütün saatler; kalan yarısı, yük ve üretim tahmini biliniyorsa yine bütün saatler ile kapsamlı,
  bilinmiyorsa kapsamlı ve regresyon.
- **Rüzgâr ve güneş:** EPİAŞ'ın lisanslı rüzgâr üretim tahmini alınır. Alınamazsa ve güneş için her zaman, Türkiye'nin 5 rüzgâr
  ve 6 güneş bölgesindeki hava tahmininden bir gösterge üretilir. Geçmiş günlerde o günden bir gün önce yapılmış tahmin
  kullanılır; gerçekleşen hava kullanılsaydı geçmişteki başarı olduğundan iyi görünürdü. Bölgeler ve ağırlıkları seçimdir.
- Yarını bilinmeyen seri, bilinenler varken modele girmez.

## Ölçüm

Gerçek PTF depoya konmadığından 0006'daki gibi Fransa ve Belçika fiyatlarıyla (epftoolbox) ölçüldü: 80 ayrı gün, bir gün
ilerisi. Sayı, benzer günü kopyalamanın hatasına orandır; küçük olan iyidir.

| | Eski birleşim | Yeni birleşim |
|---|---|---|
| Fransa, yük ve üretim tahminiyle | 0,700 | 0,658 |
| Belçika, yük ve üretim tahminiyle | 0,705 | 0,663 |
| Fransa, yalnız fiyat | 0,783 | 0,779 |
| Belçika, yalnız fiyat | 0,786 | 0,784 |

Kazanç, yük ve üretim tahmini varken yaklaşık %6'dır; yalnız fiyatla yok denecek kadar azdır. Denenip bırakılanlar: artık yükün
karesi, eski günlere azalan ağırlık, ek iki günlük gecikme, daha küçük ceza.

**Türkiye'deki hata burada ölçülmedi.** Kullanıcı EPİAŞ'tan veriyi alınca PTF tahmini ve Tahmin karnesi ekranları kendi
fiyatıyla ölçer. Yayımlanmış bir karşılaştırma: Kasım 2022-Kasım 2025 için bir dergi çalışması 435 TL/MWh RMSE bildirir; dönem,
tavan fiyat ve ölçü farklı olduğundan doğrudan kıyaslanamaz.

## Denenmeyenler

Buluttan EPİAŞ'a ve Open-Meteo'nun geçmiş tahmin arşivine ulaşılamadı. Bu iki bağlantı yalnız uydurma yanıtlarla sınandı.
