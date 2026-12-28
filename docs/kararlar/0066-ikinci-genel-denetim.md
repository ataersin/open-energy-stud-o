# 0066: İkinci genel denetim (28.12.2026)

Kod değişmedi. Ata'nın sorusu: uygulama neden hâlâ ciddi bir mühendislik programı gibi durmuyor, piyasadakilerden neyi eksik?
İş bölümü: arayüz Claude'da; formül ve hesap denemesi ile piyasa karşılaştırması ChatGPT'de. Seçimi Ata yapacak.

## Arayüz (Claude)

Dört hazır şablon bir kullanıcı gibi açıldı, model kuruldu; "Barajlı" şablonunda bütün menü (50 ekran) gezildi. Kod hatası veya bozuk
yazı çıkmadı; ekranların hepsindeki bütün düğmelere basılmadı. Canlı EPİAŞ denenmedi.

| No | Bulgu | Kanıt |
|---|---|---|
| A1 | **Programın kendi şablonu kendi denetiminden geçmiyor** | Dört şablonun dördünde bin yıllık taşkın barajın üstünden aşıyor (yükselme 9,8 - 31,8 m; gereken savak 118 - 692 m, varsayılan savak kapasitesi hepsinde 208 m³/s). Üçünde gövde hesabı "yetersiz". Barajlıda boru hızı 6,8 m/s ve ekran "çapı büyütün" diyor; yük atmada hiçbir kapanma süresi hız ve basınç sınırını birlikte tutmuyor. Barajlıda NPV -1.444, küçük HES'te -275 milyon TL (örnek fiyatla) |
| A2 | **EPİAŞ hesabı yoksa program boş** | PTF tahmini ekranı tablo yerine "dosya seçin" kutusu açar; Piyasa ve plan örnek fiyatla kalır. İlk açan kişi 7 günlük tabloyu hiç görmez |
| A3 | **Çalışma alanı küçük** | 1366 x 768'de içerik yüksekliğin %59'u; altta boş İşlem kaydı durur. Plan sonucu 3.769 piksel, görünen 450: sekiz ekran boyu kaydırma. 1440 genişlikte sağ panel açıkken çalışma tablosunun Toplam sütunu kesiliyor |
| A4 | **Sonuç grafikle değil yazıyla açılıyor** | Plan sonucunda ilk görünen cümleler ve kutulardır; fiyat, güç ve göl seviyesini aynı zaman ekseninde gösteren ana grafik ilk ekranda yok |
| A5 | **Aynı iş için çok kapı** | Üretim planı; Optimizasyon; Piyasa'da haftalık plan; Satış teklifi; Şu andan sonrası; Saatlik model. İlk ikisi aynı girdiyle aynı sonucu verdi (6.576 MWh, 13,61 milyon TL); kullanıcı farkı bilemiyor |
| A6 | **50 ekran tek düzeyde** | Ekranların 21'i "isteğe bağlı" olsa da menü uzun; sekmeler dokuza çıkınca adlar "Gel...", "Mo..." diye kesiliyor |
| A7 | **Resimler çizgi film gibi** | Gövde, boru ve türbin ekranlarının ilk yarısı renkli temsilî resim. Ölçüsüz; teknik kesit (kot, ölçek, enerji çizgisi) beklenir |
| A8 | **Yazı yoğun** | Her alanın altında açıklama cümlesi, her ekranda uyarı kutusu. Deneyimli kullanıcı için kapatılamıyor |
| A9 | **"0.1.0" ve "Araştırma ve eğitim" yazısı** | Doğru uyarıdır ama her ekranda durması ürünü deneme gibi gösterir; Hakkında ve raporda kalması yeter mi? |

Claude'un önerdiği sıra: A1, A3 ile A4 birlikte, A2, A5 ile A6 birlikte, A7, A8.

- **A1:** şablon ve kurulum; savak, gövde, boru ve kapanma denetimlerini kendisi çalıştırıp tutarlı bir santral kursun, tutmayan varsa Özet'te tek
  "Tasarım denetimi" tablosunda söylesin.
- **A3, A4:** İşlem kaydı kapalı başlar (durum çubuğundan açılır), sonuç ekranı zaman eksenli büyük grafik + altında tablo olur.
- **A5, A6:** tek "Üretim planı" ekranı; süre, adım ve ünite kuralı onun ayarıdır. Hiçbir işlev silinmez, yalnız yeri değişir.

## Formül ve hesap (ChatGPT)

Bekleniyor.

## Piyasa karşılaştırması (ChatGPT)

Bekleniyor.
