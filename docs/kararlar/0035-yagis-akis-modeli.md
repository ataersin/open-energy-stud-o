# 0035: Ölçüme göre ayarlanan yağış-akış modeli

Tarih: 2026-12-24. Kod: `src/hesplan/yagis_akis.py`; ekran: Su ve hidroloji, Akış modeli. İş: #43.

## Neden GR4J

- Santral planı sürekli günlük akış ister. SCS-CN tek yağış olayının modelidir; kuraklığı, yeraltını ve kar birikimini izlemez,
  bu yüzden taşkın ekranında kaldı.
- HBV'nin on kadar parametresi vardır. Birkaç yıllık ölçümle hepsi belirlenemez. GR4J dört parametrelidir ve yeraltı alışverişi
  ile akış deposunu içerir.
- Kar için tek parametreli derece-gün deposu eklenir: −1 °C altında yağış kar, 3 °C üstünde yağmur sayılır, arası doğrusaldır.
- Zemin nemi ölçümü istenmez; modelin zemin deposu bunu hesaplar.

Kaynaklar: Perrin, Michel ve Andréassian (2003), J. Hydrology 279, 275-289 (GR4J); Oudin ve ark. (2005), J. Hydrology 303,
290-306 (olası buharlaşma); FAO-56 (atmosfer dışı ışınım); Gupta ve ark. (2009), J. Hydrology 377, 80-91 (KGE). Denklemler
yeniden yazıldı, kod alınmadı.

## Veri

- Günlük tablo: tarih, yağış mm, sıcaklık °C, debi m³/s. En az 4 yıl. Başlıkta mm/saat, inç, K, m, m³/gün, l/s gibi başka
  bir birim yazıyorsa dosya reddedilir; dönüştürülmez. Birim hiç yazılmamışsa mm/gün, °C ve m³/s sayılır ve ekranda söylenir.
  Tekrar eden gün ve okunamayan tarih de reddedilir.
- Yağış ve sıcaklıkta en çok %5 boş gün kabul edilir: yağış sıfır, sıcaklık komşu günlerden alınır ve ekranda yazılır.
  Sıcaklık yalnız kendi döneminin (ayar, model seçimi, sınama) günlerinden doldurulur; sonraki dönemin havası öncekine sızmaz. Boş debi
  doldurulmaz, hiçbir ölçüye girmez.
- Ölçülen akış yağışın %2'sinden az veya tamamından çoksa alan ya da birim uyarısı çıkar.
- Ölçümler proje dosyasına yazılmaz; yalnız parametreler, dönemler ve sınama sonucu yazılır.

## Ayar ve sınama

- İlk 365 gün depoları doldurur. Kalan süre tarih sırasıyla %60 ayar, %20 model seçimi, %20 sınama dönemidir.
- Ayar yalnız ilk dönemin verisini alır. Amaç, debinin ve karekökünün KGE ortalamasıdır; karekök düşük debileri de hesaba katar.
  Arama diferansiyel evrimdir, tohumu sabittir.
- Karlı ve karsız modelden hangisinin kullanılacağına ikinci dönem karar verir. Sınama dönemi ikisinde de kullanılmaz; testte
  bu dönemin debisi değiştirilince parametre, seçim, tahmin ve aralık aynı kalır.
- Kıyas: ayar döneminin mevsim normali ve uygulamanın ayarsız tahmini (0009). İkisi de yalnız ayar dönemi ölçümleriyle beslenir.
- Karar: model sınamada iki basit yöntemi geçemezse "kullanmayın". KGE en az 0,6 ve toplam su hatası en çok %15 ise
  "kullanılabilir". Bu iki sınır bizim kabulümüzdür.

- "Kullanmayın" kararında santrale aktarılan aylık akış yalnız ölçülen günlerden bulunur; ölçümü olmayan ay varsa aktarılamaz.
  Öbür kararlarda boş günler modelden gelir ve kaç gün olduğu yazılır.
- Verinin kaynağı, istasyonu ve lisansı ekranda yazılabilir ve sonuçla birlikte projeye kaydedilir.

## Belirsizlik

- Aralık, ikinci dönemdeki hatanın %10 ve %90'ıdır; düşük, orta ve yüksek debide ayrı bulunur. Orta ve yüksek debide hata
  ölçüm / model oranıdır. Düşük debide farktır (m³/s), çünkü model sıfır derken oran bir şey anlatmaz. Sınama döneminde
  ölçümlerin gerçekten kaçının içeride kaldığı yazılır.
- Bu, modelin hatasıdır. Hava tahmininin belirsizliği ayrıdır ve takvimde hava modellerinin farkından gelir.
- Kurak hava denemesi aynı yağış günlerini %10 ve %20 azaltır veya havayı 2 °C ısıtır. İklim tahmini değildir.

## Sentetik sınama

Bilinen parametrelerle üretilip %10 gürültü eklenen altı yıllık seride parametreler geri bulunur ve su dengesi kapanır.
Bu, yöntemin çalıştığını gösterir; gerçek bir havzada başarı göstermez. Gerçek ölçüm depoya konmaz.

## Henüz yok

- Ayarlanan model günlük takvimdeki su tahminini beslemez; şimdilik yalnız aylık ortalama akış santrale aktarılır.
- Başka havzaya parametre taşıma ve onun belirsizliği yoktur.
- Santraller arasında su sabit gecikmeyle iner (0003). Muskingum gibi yöntemle kıyas yapılmadı; ölçüm yoksa ön fizibilite
  düzeyindedir.
- Taşkın ve baraj güvenliği kararı için kullanılamaz; saha ölçümü ve uzman gerekir.
