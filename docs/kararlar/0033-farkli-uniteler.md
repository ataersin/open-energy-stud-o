# 33. Farklı üniteler

Tarih: 2026-12-24. Durum: geçerli (#44, ilk dilim). `makine.uniteler` listesi yoksa 0005'teki eş ünite kuralları
aynen geçerlidir; eski proje dosyaları değişmeden açılır.

## Ünite

Her ünitenin kimliği, türbin tipi, en az ve en çok debisi (m³/s), en az ve en çok net düşüsü (m), etiket gücü (MW),
jeneratör verimi, iletim kaybı, durumu, yasak debi aralıkları, açma ve durdurma gideri (TL), en az çalışma ve duruş
süresi (saat) vardır.

- Etiket gücü jeneratör çıkışındadır ve yazılırsa üretimi sınırlar. Yazılmazsa 0005'teki gibi, anma düşüsünde
  ulaşılan en büyük güç yalnız düşü anma değerinin üstündeyken sınır olur.
- Bakımdaki veya arızalı ünite bütün dönemde çalışmaz. Dönem içinde başlayan bakım henüz yoktur.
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
iç bükey olmadığından üç ve daha çok ünitede genel en iyi kanıtlanmaz. Testte 0,05 m³/s adımlı tam sayımla
karşılaştırılır.

## Plan

Kimliği ve baştaki durumu dışında aynı olan üniteler bir gruptur. Her adımda her gruptan kaç ünitenin çalıştığı karma
tam sayılı modelin kararıdır; her birlikte çalışma durumunun kendi güç eğrisi vardır. En az süreler ve giderler grup
başına yazılır. En çok 64 birlikte çalışma durumu olabilir. Sayılardan ünitelere geçerken en uzun çalışan önce durur.

Göl seviyesi düşüyü değiştiriyorsa çalışma kararı 0010'daki yinelemeyle, paylaşım ise her adımın kendi düşüsüyle
yapılır. Sınırlara uyan plan, geliri düşük olsa da uymayandan önce gelir. Kalan ihlal "Model denetimi"nde görünür.

## Doğrulama

- El hesabı: A 4-8 m³/s η 0,90, B 3-6 m³/s η 0,80, 50 m, 12 m³/s. En iyi 8 + 4: 5,1012 MW; eşit 6 + 6: 5,0031 MW.
- İki farklı ünite, beş adım: bütün 0,5 m³/s katları, açma ve durdurma gideri, en az süreler ve yasak bölgeyle ayrı
  yazılmış bir sayım. Gelir farkı en çok %0,15.
- Eş iki ünite, eski modelle ve tek tek yazılarak: aynı debide aynı güç.

## Hesaplanmayanlar

Kavitasyon, titreşim, rampa sınırı, debiyle yükselen kuyruksuyu, dönem içinde başlayan bakım. Fizibilite, En kârlı
boyut, gün içi, dinamik ve çeyrek saatlik hesaplar eş ünite ister; farklı ünitelerde açık bir hata verir. Gerçek cihaz
veya saha doğrulaması yapılmamıştır.
