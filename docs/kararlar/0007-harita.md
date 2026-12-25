# 0007 Harita, akış tahmini, iletim ve 3B

Tarih: 2026-12-23. Durum: kabul.

Amaç: ölçümü olmayan bir yerde baraj denemek ve ilk santral modelini kurmak. Sonuçlar ön fikir verir,
tasarım verisi değildir. Ölçülmüş akım, harita paftası ve bağlantı görüşü varsa onlar kullanılır.

## Veri

| Veri | Kaynak | Koşul |
|---|---|---|
| Yükseklik | AWS Terrain Tiles (Terrarium) | SRTM, EU-DEM, Copernicus gibi açık kaynaklar; kaynak yazılır |
| Yer adları | GeoNames (cities.json) | CC BY 4.0 |
| İl ve ülke sınırı, büyük nehirler | Natural Earth | Kamu malı |
| Yağış, sıcaklık | NASA POWER, uzun yıllar aylık ortalama | Açık; hücre yaklaşık 50 km |
| Akarsular, göller, baraj gölü alanı | Overture Maps (OpenStreetMap) | ODbL; kurulum hazırlanırken alınır, depoda durmaz |
| Karşılaştırma akışı | GloFAS, Open-Meteo üzerinden | CC BY 4.0; ücretsiz erişim ticari olmayan kullanım içindir |
| İletim hatları | OpenStreetMap, Overpass üzerinden | ODbL |

Yer adları ve sınırlar uygulamanın içindedir. Diğerleri kullanıcı isteyince iner. Dışarıya yalnız
karo numarası veya koordinat gider. Yükseklik karoları bilgisayarda saklanır. Uygulamanın harita
dışındaki bölümleri internetsiz çalışır.

## Arazi hesabı (`arazi.js`)

- Çukurlar priority-flood ile doldurulur. Her hücre suyunu en dik inen komşusuna verir.
- Hesap üç ölçekte yapılır: yaklaşık 460 m, 115 m ve 14 m hücre. İnce ağda suyun hangi kenardan girip
  çıktığı kaba ağdan alınır. Yoksa vadideki bir yükseklik hatası veya var olan bir baraj, akarsuyu
  geldiği kenardan geri çıkarır ve yağış alanı çok küçük bulunur.
- Yağış alanı, kenara dayanmadığı en ince ağda ölçülür. En geniş ağ yaklaşık 800 km'dir; onu aşan
  havzada ekran uyarı verir.
- Göl, barajın yağış alanında su seviyesinden alçak ve baraja bağlı hücrelerdir. Barajın
  hemen gerisinde sınır, yağış alanı yerine baraj eksenidir; geniş vadide göl yamaçlara yayılır. Yükseklik verisinde
  var olan göllerin tabanı değil yüzeyi vardır; bu yüzden onların altındaki hacim sayılmaz.
- Geniş göl, kayıtlı yükseklik, dolma süresi ve buharlaşma: [0043](0043-gol.md).
- Yükseklik hatası birkaç metredir. Küçük barajda göl hacmi bundan çok etkilenir.

## Akış tahmini (`havza.py`)

1. Sıcaklık havza ortalama yüksekliğine 6,5 derece/km ile taşınır. Yağış taşınmaz.
2. Yıllık toplam artık DSİ'nin havza ortalamasından bulunur ([0042](0042-gelen-debi.md)); aşağıdaki yalnız Türkiye dışında kullanılır.
   Yıllık buharlaşma Turc: `E = P / sqrt(0,9 + (P/L)^2)`, `L = 300 + 25T + 0,05T^3`. Akış `P - E`.
3. Aylara dağılım: beş sıcaklık kuşağında (-4 ile +4 derece) kar birikimi ve erimesi, 120 mm zemin nemi,
   Thornthwaite olası buharlaşması. Yağışın, zeminin doluluk oranı kadarı ve zeminden taşanı dereye gider:
   %60'ı hızlı akar (o ay %70'i), %40'ı yeraltına iner (ayda %15'i boşalır). Zemin nemi ay içinde on dilimde izlenir.
   Bu katsayılar kabuldür, bir havzaya göre ayarlanmadı. 2026-12-25'e kadar yağışın tamamı önce zemini dolduruyordu;
   bu yüzden Ege ve Akdeniz'de ekim ve kasım akışı eylülden bile az çıkıyordu. Türkiye'nin 15 yerinde aylık biçim
   GloFAS ile karşılaştırıldı: ortalama karesel fark 0,61'den 0,54'e indi (1 = yıl ortalaması). GloFAS da ölçüm
   değildir, bu yüzden katsayılar ona göre ince ayarlanmadı.
4. Yıllık belirsizlik (0042'nin dışında) %40 kabul edilir ve ekranda aralık olarak yazılır. Bu da bir kabuldür.

GloFAS bağımsız bir modeldir ve karşılaştırma için gösterilir. İki sonuç üç kattan çok ayrılırsa uyarılır.

## Yeni barajın ilk yüksekliği

Akarsuya tıklanınca arazinin hacim eğrisi 60 m'ye kadar çıkarılır. İlk yükseklik, göl hacmi bir yılda gelen suyun
onda birini geçmeyecek en büyük değerdir (en az 5 m). Bu anda akış bilinmediği için yılda 230 mm akış kabul edilir.
Vadi kapanmıyorsa veya göl hesaplanan alandan taşıyorsa yükseklik azaltılır. Eskiden her barajın ilk yüksekliği 60 m idi,
geniş vadide göl gerçek dışı büyüyordu. Kullanıcı sürgüyle değiştirir.

## Modele aktarma

- Düşü: ortalama işletme seviyesi eksi santral kotu. Santral baraj dibinde veya seçilen noktadadır.
- En az işletme seviyesi baraj yüksekliğinin %60'ı, türbin debisi ortalama akışın iki katı; ikisi de değişir.
- Türbin: düşü 35 m'ye kadar Kaplan, 300 m'ye kadar Francis, üstünde Pelton. İki ünite.
- Boru çapı: hız 4 m/s'yi, sürtünme düşünün %6'sını geçmeyecek en küçük çap (0,1 m adımla).
- Can suyu: ortalama akışın %10'u, kurak ayda gelen suyun %90'ı. Mevzuat değeri değildir.
- Kısa dönemde (yaklaşık 290 günden az) dönem sonu hacmi, akışın ortalamadan eksik kalan kısmı kadar
  düşebilir. Düşüş, yarı dolu depoyu en az 120 günde boşaltacak hızla sınırlıdır.
- Birden çok baraj aynı akarsuda olmalıdır. Alt barajın kendi girişi iki akışın farkıdır. Suyun yolu
  1,5 m/s kabul edilir. Ayrı kollar desteklenmez ve ekran bunu söyler.

## İletim

- Türkiye'de PTF bütün ülkede aynıdır. Konum, geliri kayıp ve bağlantı maliyetiyle etkiler.
- Kayıp oranı `3 I^2 R L / P`, tam güçte. Direnç kabulü: 100 kV altı 0,12, 300 kV altı 0,06, üstü 0,03 ohm/km.
  Kısmi yükte kayıp daha azdır; plan tam güç oranını kullanır.
- Uzaklık en yakın hatta kuş uçuşudur. Hat kapasitesi, trafo yeri ve bağlantı izni bilinmez.
- Hat birim maliyetini kullanıcı yazar; uygulama fiyat önermez.

## 3B

WebGL ile küçük bir görüntüleyici yazıldı. Baraj gövdesi ve santral semboliktir, boru kuş uçuşu çizilir.
Yükseklik abartısı ekrandan değişir. Ekran kartı desteklemezse harita çalışmaya devam eder.
