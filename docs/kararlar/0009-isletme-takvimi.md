# 0009: İşletme takvimi, hava tahmini ve mevcut barajlar

## Gelen su tahmini

- Mevsim normali: aylık akıştan günlük değer. %40'ı yeraltından gelir ve yağıştan etkilenmez.
- %60'ı, yağışın mevsim normaline oranıyla çarpılır. Oran 3 günlük doğrusal depodan geçer, en çok 10 alınır.
- Sıcaklık 0 °C altındaysa yağış kar sayılır, akışa geçmez. Hava ısınınca derece başına günde 3 mm erir.
- Bugün ölçülen akış yazılırsa tahmin ondan başlar, fark 10 günlük üstel hızla kapanır.
- 2026-12-25: bu hesap 84 akarsuda denendi ve çoğunda mevsim normalinden kötü çıktı. Yerini yağmur ve kar modeli aldı ([0041](0041-yagmur-ve-kar.md)); model kurulamazsa bu hesabın normalden sapmasının yalnız üçte biri alınır.
- Bu katsayılar ölçüme göre ayarlanmadı (ölçümle ayarlanan model: [0035](0035-yagis-akis-modeli.md); o varsa plan suyu ondan alır). Yağışın yönünü ve kabaca büyüklüğünü gösterir.
- Hava: Open-Meteo, son 7 gün ve gelecek 16 gün. ECMWF, GFS ve ICON modelleri birlikte istenir; ortalaması beklenen,
  en azı ve en çoğu belirsizliktir. Tablo elle de yazılabilir.
- Akarsu: GloFAS'ın 30 günlük tahmini (orta, %25 ve %75). Hücre 5 km olduğu için debi değil, aynı hücrenin 10 yıllık
  mevsim normaline oranı kullanılır; oran en çok 8 alınır.
- İkisi de olan günde beklenen akış iki tahminin ortalamasıdır, aralık en düşük ve en yüksek tahmindir. Tahmin olmayan gün normaldir.
- Az ve çok suyun geliri, ünite kuralı olmayan hızlı planın oranıyla asıl plandan türetilir; yaklaşıktır.

## Plan

- 1, 7 veya 30 gün, saatlik; ünite açma kapama kuralları dahil. PTF tahmini tarihe göre hizalanır.
- Dönem sonu hacmi, seçilmezse: bol suda korunur; kurakta akışın ortalamadan eksiği depodan karşılanır, ama
  kullanılabilir hacim en az 120 güne yayılır.
- Gün onaylanınca hacim gün sonu değerine geçer ve plan ertesi günden başlar.

## Haritada mevcut barajlar

Liste kurulum dosyasında hazır gelir; internet gerekmez. Paket hazırlanırken `paket/baraj_listesi.py`
Overture Maps'in altyapı katmanından Türkiye sınırı içindeki baraj ve hidroelektrik santral kayıtlarını alır.
Kayıtların aslı OpenStreetMap'tendir (ODbL). Liste depoya konmaz, işletmeci adı alınmaz. Aynı barajın
5 km'den yakın aynı adlı parçaları birleştirilir; adsız bentler yalnız yakınlaşınca görünür.

"İşletme modeline al" düğmesi kayıttaki ad, yer, güç ve yüksekliği kullanır. Açık kayıtta göl hacmi, akış ve
net düşü yoktur, bunları kullanıcı yazar. Boş bırakılırsa: düşü baraj yüksekliğinin %80'i önerilir, akış
santralin yılın %40'ında tam güçte çalışmasına yeten değer, göl 10 günlük su alınır. Bunlar varsayımdır.

## Harita hızı

Karolar arka planda çözülür. Zemin ekrandan geniş bir tuvale bir kez çizilir, gezerken kaydırılır.
Aynı deneme makinesinde kaydırırken karelerin %95'i 50 ms yerine 17 ms içinde çizildi.

NASA POWER ve GloFAS 23.12.2026'da canlı denendi. Open-Meteo hava tahmini ve Overpass (yalnız iletim hattı
araması kullanır) geliştirme ortamından veri vermedi; yanıt çözümü örnek yanıtlarla sınanır.
