# 0037: Adım adım veri girişi ve tek Çalıştır düğmesi

## Sorun

Yeni santral, hiç bilgi girilmeden örnek değerli bir santralle açılıyordu; kullanıcı kendisinin
olmayan bir modeli görüyordu. Aynı işi yapan üç ayrı düğme vardı ("Mantıklı mı? Hesapla", "Adım adım
gir", "Günlük simüle et") ve alttaki "Sonraki" düğmesi ekranları atlıyordu.

## Karar

- Yeni santral boş başlar. İki başlangıç vardır: konum olmadan değerlerle veya haritadan. Model
  kurulana kadar (`taslak`) santrale bağlı ekranlar kapalıdır.
- Temel bilgiler ekranında güç, türbin debisi veya ortalama akıştan biri yeter. Kalanını 0036'daki
  kurallar doldurur. Yeni santralde türbin debisi, boru kaybından sonra istenen güç çıkacak kadar
  büyütülür.
- Veri ekranlarının tek sırası vardır: temel bilgiler, gelen su, gövde ve göl, boru, türbin, şebeke,
  piyasa ve (yeni santralde) izinler. Menü bu sırayı numarayla gösterir, alttaki Önceki ve Sonraki
  düğmeleri ekranları birer birer açar.
- Ayrıntı ekranları her grupta "İsteğe bağlı" satırının altındadır. Hiçbir ekran kaldırılmadı; eski
  sihirbazın yerini bu sıra aldı.
- Her veri ekranının durumu üç hâldedir. Eksik: hesap için gereken değer yok. Kontrol edin: değer
  var, kullanıcı onaylamadı. Tamam: kullanıcı "Kontrol ettim" dedi. Fiyatta gerçek PTF, izinlerde
  bütün onaylar gerekir. Durum bilgidir, hesabı durdurmaz.
- Uygulamanın doldurduğu değer, gerekçesiyle birlikte ilgili ekranın başında yazar. Değer sonradan
  değişirse tahmin sayılmaz. Tahminden hesaplanan değer de tahmindir.
- Özet ekranı veri girilen yer değildir; durumu ve eksikleri gösterir. "Eksikleri uygulama
  doldursun" düğmesi boru, türbin, açma gideri ve iletim kaybını doldurur.
- Bütün hesaplar sol alttaki kutudan çalışır: günlük, 3 günlük, haftalık, aylık plan, kârlılık,
  saatlik model. Seçim yapılmadıysa açık ekranın hesabı önerilir.
- Uzun bir istek beklenirken başka proje veya senaryo açılırsa sonuç yazılmaz.
