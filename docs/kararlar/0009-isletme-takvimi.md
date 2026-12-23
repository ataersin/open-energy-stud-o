# 0009: İşletme takvimi, hava tahmini ve mevcut barajlar

## Gelen su tahmini

- Mevsim normali: aylık akıştan günlük değer. %40'ı yeraltından gelir ve yağıştan etkilenmez.
- %60'ı, yağışın mevsim normaline oranıyla çarpılır. Oran 3 günlük doğrusal depodan geçer, en çok 10 alınır.
- Sıcaklık 0 °C altındaysa yağış kar sayılır, akışa geçmez. Karın sonradan erimesi eklenmez.
- Bugün ölçülen akış yazılırsa tahmin ondan başlar, fark 10 günlük üstel hızla kapanır.
- Bu katsayılar ölçüme göre ayarlanmadı. Yağışın yönünü ve kabaca büyüklüğünü gösterir.
- Hava: Open-Meteo, son 7 gün ve gelecek 16 gün. Sonrası mevsim normalidir. Tablo elle de yazılabilir.

## Plan

- 1, 7 veya 30 gün, saatlik; ünite açma kapama kuralları dahil. PTF tahmini tarihe göre hizalanır.
- Dönem sonu hacmi, seçilmezse: bol suda korunur; kurakta akışın ortalamadan eksiği depodan karşılanır, ama
  kullanılabilir hacim en az 120 güne yayılır.
- Gün onaylanınca hacim gün sonu değerine geçer ve plan ertesi günden başlar.

## Haritada mevcut barajlar

OpenStreetMap'ten (ODbL) adı yazılı `waterway=dam` ve hidroelektrik `power=plant` kayıtları kullanıcının
bilgisayarına iner ve orada saklanır. Depoya konmaz. Kayıtlar eksik olabilir.

## Harita hızı

Karolar arka planda çözülür. Zemin ekrandan geniş bir tuvale bir kez çizilir, gezerken kaydırılır.
Aynı deneme makinesinde kaydırırken karelerin %95'i 50 ms yerine 17 ms içinde çizildi.

Sınanmayan: NASA POWER, Open-Meteo ve Overpass bağlantıları geliştirme ortamından açılamadığı için canlı
denenmedi; yanıt çözümü örnek yanıtlarla sınanır.
