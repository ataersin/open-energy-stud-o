# 0029: Fizik kıyasları ve fizibilite farkı

Tablo: `../kiyas-tablosu.md`. Her satır CI'da sınanır (`tests/test_kiyas.py`).

## Ne kanıtlar, ne kanıtlamaz

- Beklenen değerler elle veya programdan ayrı bir hesapla bulunmuştur. Programın yazılan formülleri doğru
  uyguladığını, su ve enerji dengesinin tuttuğunu gösterir.
- **Saha doğrulaması yapılmadı.** Gerçek bir santralin ölçümüyle karşılaştırma yoktur. Gövde, taşkın ve su
  darbesi hesapları ön incelemedir, güvenlik tasarımının yerine geçmez.
- Tolerans: tek formüllerde ve doğrusal planda oranla 1e-6 (çözücünün uygunluk payı). Daha geniş her payın
  gerekçesi tablodadır.
- Sıralı doğrusallaştırma ve ünite açma kapama planı yaklaşıktır, "en iyi" diye gösterilmez; ünite planında
  aşılamayacak gelir (üst sınır) verilir.

## Fizibilite enerjisi neden saatlik motordan farklıydı

Aynı santral, akış, kayıp ve fiyatla ölçülen fark çoğunlukla %3-4,7, en çok %7,3 düşüktü. Üç nedeni vardı:

1. Türbin seçiliyse verim sabit 0,97 ile çarpılıyordu.
2. Boru kaybı her debide tam debideki kadar alınıyordu.
3. Yıllık plan verim eğrisini görmüyor, suyu hep tam yükte harcıyordu.

Tam yükte ise Francis sonucu %1,1 yüksekti; yani tek bir düzeltme katsayısı farkı kapatamazdı. Şimdi yıllık plan,
saatlik motorun kendi güç fonksiyonundan çıkan eğriyi kullanır:

- Her debide en iyi ünite sayısı seçilir, en az debinin altı çıkarılır, noktaların içbükey zarfı alınır. Göl suyu
  biriktirdiği için iki yük arasında dönüşümlü çalışılabilir; zarf bunu anlatır.
- Güç bir debiden sonra azalsa da eğri türbinin geçirebildiği son debiye kadar sürer: su geçirme kapasitesi ile
  en yüksek güç aynı şey değildir.
- Fiyat eksiyken (üretmek zarar) savak serbestse üretilmez; değilse su, dur-tam yük dönüşümüyle en az enerjiyle
  geçirilir. Bu saatlerde eğri yerine 0 ile tam yük arasındaki doğru kullanılır.
- Zarf, en büyük gücün binde birinden az hatayla birkaç doğru parçasına indirilir.

48 santral durumunda, her biri iki fiyatla (4 türbin tipi, 1-2 ünite, %35, %70, %100 akış, boru kaybı %0 ve %5, düz ve gün içi değişen
fiyat; aynı göl, dönem sonu hacmi başa eşit) gelir farkı en çok %0,1, enerji farkı düz fiyatta en çok %0,1, değişken
fiyatta en çok %0,41 oldu. 96 kıyasın hepsi testte çalışır, tabloda en büyükleri yazar. Değişken fiyatta enerjinin biraz
ayrılması hata değildir: iki plan neredeyse aynı gelire farklı yüklerle ulaşır.

Aynı fizik şu noktalarda da sağlanır: iletim kaybı motorun verim sınırından önce çarpılır, can suyunun yolu ve savak
kapasitesi yıllık planda da uygulanır, bakımda yalnız açık ünitelerin eğrisi kullanılır.

## Tasarım taraması ne kadar yaklaşık

65 adaylı üç örnekte tarama, tam çözümle karşılaştırıldı. İkisinde sonuç alındı (Francis, 45 hm³ kullanılabilir göl; Kaplan,
3 hm³): her adayı kendi çapıyla çözmek aynı boyutu birinci seçti. Tarama en iyi adayda 0,003 ve 2,3 milyon TL, uçtaki
küçük çaplarda 37 milyon TL'ye kadar düşük kaldı. Değişken düşülü üçüncü örnek süre sınırında bitmedi; orada
sıralama karşılaştırılmadı. Kaplan örneği CI'da sınanır.

## Kalan sınırlar

- Yıllık plan ünite açma giderini, en az çalışma ve duruş sürelerini görmez; saatlik plan görür.
- Nehir tipi, gölü çok küçük santralde dönüşümlü çalışma yapılamaz; orada en az debinin altındaki akışta üretim
  yüksek, eksi fiyatlı ve savaksız saatte zarar düşük görünür.
- Üniteler eştir. Farklı üniteler geldiğinde kabul testi: A 4-8 m³/s verim 0,90, B 3-6 m³/s verim 0,80, düşü 50 m,
  toplam 12 m³/s ise A = 8, B = 4 ve 5,1012 MW beklenir (6 ve 6 ise 5,0031 MW).
