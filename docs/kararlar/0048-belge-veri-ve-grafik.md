# 0048: Rapor belgesi, Excel'den veri ve grafik araçları

## Rapor (`belge.py`, `web/rapor.js`)

- Rapor ayrı bir hesap yapmaz. Seçilen ekranlar arka planda çizilir, içindeki değerler, tablolar ve grafikler toplanır; böylece
  rapor ile ekran farklı sayı gösteremez. Hazırlanırken proje veya senaryo değişirse rapor yazılmaz.
- Aynı çizim rapora bir kez girer. Grafikler, uygulama koyu temada olsa da açık temayla basılır.
- PDF'te kapak, başlıca sonuçlar, içindekiler ve yer imleri vardır. Çok uzun tablonun kalanı Excel'dedir; PDF bunu yazar.
- Excel'de sayılar metin değil sayıdır, grafikler Excel'in kendi grafiğidir. "=" ile başlayan metin formül olarak çalışmaz.
- Eski saatlik model raporu (`rapor.html`, `formuller.csv`) aynı pencereden yazılır.
- PDF için `reportlab` (BSD), Excel için `openpyxl` (MIT) kullanılır. Kurulum denemesi ikisini de paketin içinde çalıştırır.

## Excel ve CSV'den veri (`veri_dosyasi.py`, `web/verial.js`)

- Dosya yalnız bilgisayarda okunur. Sütunları uygulama önerir, kullanıcı görür ve değiştirir; birim kullanıcının seçimidir.
- Okunamayan tek hücre bile alımı durdurur, satırı yazılır. Boş hücre sıfır sayılmaz.
- Aylık akış 12 satırdır. Günlük ölçüm en az 365 gün ve her aydan 20 gün ister; aylık ortalama ve süreklilik eğrisi ondan hesaplanır.
- Göl eğrisinde alan yoksa hacim ve kot farkından bulunur (1 hm³ / 1 m = 1 km²).
- Alınan veri tek bir geri alınabilir değişikliktir.

## Grafik ve tablolar (`web/grafikarac.js`, `web/izgara.js`, `web/cizelge.js`)

- Sonuç grafiklerinde bir düşey eksende tek birim durur. Günlük görünümde güç, debi ve fiyat ortalanır; enerji ve gelir
  toplanır; göl hacmi gün sonu değeridir. Günlük fiyat, saatlerin düz ortalamasıdır.
- Giriş kutulu tablolar sıralanmaz: satırın yeri anlam taşır.
- Sıralamada "Toplam" ve "Ortalama" satırları altta kalır.
