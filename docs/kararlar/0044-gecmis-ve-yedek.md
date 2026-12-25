# 0044: Proje geçmişi ve yedek

Kod: `uygulama/gecmis.py`, `uygulama/depo.py`, `web/gecmis.js`. Her şey kullanıcının bilgisayarındadır (`HES Planlayici` klasörü).

## Geçmiş

- Kaydet'e basınca üzerine yazılacak dosya önce `Gecmis/<proje>/<kaydedildiği an>.hes.json` olarak kopyalanır.
  İçerik aynıysa yeni hâl oluşmaz. Bozuk dosya da kopyalanır.
- En yeni 30 hâlin hepsi, daha eskilerden 90 günün son hâli tutulur. Not yazılan hâl silinmez.
- Eski hâli açmak dosyayı değiştirmez. Kullanıcı kaydederse şimdiki kayıt geçmişe geçer, yani geri dönüş de geri alınabilir.
- Fark listesi, senaryo farkıyla aynı hesaptır (`senaryolar.farklar`) ve açık senaryonun girdilerini karşılaştırır.

## Kayıt güvenliği

- Dosya yanda yazılır, diske işlenir, sonra adı değiştirilir; yarıda kalan yazma eski dosyayı bozmaz.
- Proje açılınca dosyanın SHA-256 izi alınır. Dosya bu arada başka bir pencerede veya bilgisayarda değiştiyse Kaydet sorar.
  İki pencerenin aynı anda, aynı saniyede kaydetmesine karşı kilit yoktur.
- Kendiliğinden saklanan son çalışmanın, bir önceki sağlam açılıştaki hâli de tutulur. Son dosya bozuksa o açılır.

## Yedek

- "Hepsini yedekle" kayıtlı projeleri, eski hâllerini ve notları `Yedekler` klasöründe tek zip dosyasına yazar, sonra
  dosyayı okuyup bütün izleri denetler.
- Yedeğe girmeyenler: EPİAŞ girişi, indirilen haritalar, raporlar ve henüz bir ada kaydedilmemiş çalışma.
- Zip şifreli değildir. İzler bozulmayı yakalar, bilerek yapılan değişikliği yakalamaz.
- Geri alma, izlerden biri bile tutmazsa hiçbir şey yazmadan durur. Kayıtlı projenin üzerine yazmaz: aynı adda farklı
  proje varsa yedekteki "(yedekten)" ekiyle gelir.

## Kapsam dışı

Onay akışı, kullanıcı rolleri, çok kullanıcılı sunucu ve bulut yedeği yoktur (#46'nın kalanı).
