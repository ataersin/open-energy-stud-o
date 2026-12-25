# 33. Farklı üniteler

Tarih: 2026-12-24. Durum: geçerli (#44, ilk dilim). `makine.uniteler` listesi yoksa 0005'teki eş ünite kuralları
aynen geçerlidir; eski proje dosyaları değişmeden açılır.

## Ünite

Her ünitenin kimliği, türbin tipi, en az ve en çok debisi (m³/s), en az ve en çok net düşüsü (m), etiket gücü (MW),
jeneratör verimi, iletim kaybı, durumu, yasak debi aralıkları, açma ve durdurma gideri (TL), en az çalışma ve duruş
süresi (saat) vardır.

- Etiket gücü jeneratör çıkışındadır ve yazılırsa üretimi sınırlar. Yazılmazsa 0005'teki gibi, anma düşüsünde
  ulaşılan en büyük güç yalnız düşü anma değerinin üstündeyken sınır olur. Bu güç, borudan yalnız o ünitenin suyu
  geçerken bulunur (0010).
- Bakımdaki veya arızalı ünite bütün dönemde çalışmaz. Hiçbir ünite çalışamıyorsa plan üretim yapmaz, su savaklanır;
  savak yetmiyorsa plan yoktur. Dönem içinde başlayan bakım henüz yoktur.
- Çalışan ünitenin debisi sıfırdan büyüktür. 0005'teki "su geçirmeden açık ünite" burada yoktur.
- Santralin türbin debisi ünitelerin toplamı, verimi debiyle ağırlıklı ortalamasıdır. Dosyada farklı bir değer varsa
  model hata verir, sessizce düzeltmez.

## Performans tablosu

İsteğe bağlı debi × düşü × türbin verimi tablosudur. Dört komşu nokta arasında doğrusal okunur. Tablo ünitenin bütün
debi aralığını kapsamak zorundadır. Düşü tablonun dışına çıkarsa planlayıcı üniteyi çalıştırmaz; simülatör kenardaki
verimle hesaplar ve ihlal olarak bildirir. Tablo yoksa tipik verim eğrisi kullanılır. Depoda üretici verisi yoktur;
örnek ve testler sentetiktir.

## Debi paylaşımı

Boru ortak olduğundan toplam debi `Q` belliyken net düşü bütün ünitelerde aynıdır. Aranan paylaşım:

```
en çok  Σ min(ρ g q_j H η_j(q_j, H) / 10⁶, etiket_j)      Σ q_j = Q,  q_j izinli aralıklardan birinde
```

Yasak bölgeler üniteyi ayrı aralıklara böler; her aralık seçimi ayrı çözülür. Başlangıç noktaları orantılı bölüşüm ve
kafes üzerinde dinamik programlamadır; sonra debi ünite çiftleri arasında kaydırılarak iyileştirilir. Verim eğrileri
iç bükey olmadığından üç ve daha çok ünitede genel en iyi kanıtlanmaz; bu durumda ekranda üst sınır da yazılmaz. Testte 0,05 m³/s adımlı tam sayımla
karşılaştırılır.

Fiyatın eksi olduğu saatte geçmesi zorunlu su en az güçle geçirilir: aynı debide en az gücü veren paylaşım seçilir, plan
da bu eğriyi ayrı seçenek olarak görür.

## Plan

Kimliği ve baştaki durumu dışında aynı olan üniteler bir gruptur. Her adımda her gruptan kaç ünitenin çalıştığı karma
tam sayılı modelin kararıdır; her birlikte çalışma durumunun kendi güç eğrisi vardır. En az süreler ve giderler grup
başına yazılır. En çok 64 birlikte çalışma durumu olabilir. Sayılardan ünitelere geçerken en uzun çalışan önce durur.

Göl seviyesi düşüyü değiştiriyorsa çalışma kararı 0010'daki yinelemeyle, paylaşım ise her adımın kendi düşüsüyle
yapılır. Güç eğrileri ve performans tablosu planın kendi düşüsünden okunur: önce başlangıç seviyesi, sonra önceki turun
ortalaması. Düşü sınırları ise her adımda ayrı uygulanır: bir ünite, ancak o adımın ortalama göl hacmi ona izinli net
düşüyü veriyorsa çalışır. Sınırın kendisi izinlidir; tolerans 0,0001 m'dir ve simülatörde de aynıdır. Debi paylaşımı,
ilk denetimden önce her adımın kendi düşüsüyle yapılır. Sınır, güç eğrisinin debi noktalarında düşü-hacim eğrisinden okunur, iki nokta
arasında doğrusal alınır; boru kaybı büyükse arada küçük fark kalabilir ve simülatör her planı yeniden denetler. Güç
eğrisi tek düşüde çizildiği için gelir en iyi olmayabilir.

Yinelemenin sonraki turunda plan bulunamazsa önceki turun geçerli planı korunur. Eş ünitelerde jeneratör sınırına
yeten debinin üstü güç vermez; plan bunu tercih olarak kullanır, geçmesi zorunlu su varsa debiyi kısmaz.

## Öbür hesaplarda

- **Fizibilite ve En kârlı boyut:** her debide en iyi birlikte çalışmanın gücü kullanılır. Denenen türbin debisi
  ünitelerin toplamından farklıysa bütün üniteler aynı oranda büyütülür veya küçültülür (en az debi, yasak bölge, etiket
  gücü ve performans tablosunun debileri dahil). Bugünkü arıza ve bakım yıllık hesaba girmez.
- **Bakım zamanı:** duracak ünite seçilir; kalan ünitelerle yıl yeniden planlanır.
- **Gün içi plan:** şu anda hangi ünitelerin çalıştığı işaretlenir. Hepsi için tek bir "ne zamandan beri" süresi vardır.
  Plan bozulup su yetmezse, durunca kalanların en çok güç verdiği ünite durur.
- **15 dakikalık program:** saatin en çok ve en az gücü, o saatte çalışan ünitelerin tek başına güçlerinin toplamıdır.
- **Dinamik ve Türbinin içi:** incelenen ünite seçilir. Ortak borudaki suyun tamamı birlikte değişir; hız ve atalet
  seçilen ünitenindir. Farklı ünitelerin birbirine etkisi hesaplanmaz.

## Doğrulama

- El hesabı: A 4-8 m³/s η 0,90, B 3-6 m³/s η 0,80, 50 m, 12 m³/s. En iyi 8 + 4: 5,1012 MW; eşit 6 + 6: 5,0031 MW.
- İki farklı ünite, beş adım: bütün 0,5 m³/s katları, açma ve durdurma gideri, en az süreler ve yasak bölgeyle ayrı
  yazılmış bir sayım. Gelir farkı en çok %0,15.
- Eksi fiyat, 12 m³/s zorunlu: 6 + 6 ile saatte 5003,1 TL zarar, 8 + 4 ile 5101,2 TL. Beş adımda aynı sayımla kıyas.
- Düşü 45-70 m arasında 1 cm artarken güç hiç azalmaz (eş ve farklı ünite, 12 m kayıp).
- Eş iki ünite, eski modelle ve tek tek yazılarak: aynı debide aynı güç.

- Düşü sınırı 59 m, göl 1-1,036 hm³ iken 50-70 m, 15 m³/s gelen su, savak yok: tek saatlik planda ortalama düşü tam 59 m,
  debi 6 m³/s, güç 3,1255 MW. Aynı göl en çok 58 m verirse plan yoktur.
- Net düşü sınırın tam üstünde (60 m), 12 m³/s zorunlu: 6,12144 MW; alt ve üst sınırda, sınır performans tablosundayken de.
- Başta 50 m, adımın ortalaması 65 m, sınır 60-70 m, A'da 6-7,5 m³/s yasak, 12 m³/s zorunlu: 8 + 4 ile 6,63156 MW; fiyat
  eksiyken 6 + 6 ile 6,50403 MW.
- Performans tablosunun köşesi 7,35 m³/s: 50 m'de 3,42492 MW; 50,01 m'de de aynı.

- Yıllık: 12 m³/s sürekli akışta 5,1012 MW × 8760 saat. A bakımdayken 2,3544 MW, B bakımdayken 3,5316 MW kalır.
- Tek tek yazılan iki eş ünite; yıllık üretimde, gün içi planda, 15 dakikalık programda ve dinamikte eş ünite sonucunu verir.

## Hesaplanmayanlar

Kavitasyon, titreşim, rampa sınırı, debiyle yükselen kuyruksuyu, dönem içinde başlayan bakım. Gerçek cihaz veya saha
doğrulaması yapılmamıştır.
