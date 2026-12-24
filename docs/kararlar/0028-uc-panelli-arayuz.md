# 0028: Üç panelli arayüz ve model denetimi

## Yerleşim

- Solda proje ağacı, ortada seçilen ekran, sağda Denetim, Özellikler ve Formüller sekmeleri vardır. Üst çubukta proje,
  çalışma türü, santral, senaryo ve hesap düğmesi durur.
- Bütün ekranlar ağaçtadır; testler ekran listesiyle ağacı karşılaştırır. "Santralimi işlet" ve "Yeni santral" yolları,
  sayfa altındaki önceki ve sonraki adım düğmeleri korunur.
- 1400 pikselden dar pencerede sağ panel kapalı başlar ve ortadaki alanın üstüne açılır. Harita ekranında da kapalı başlar.
- Panel sonuç üretmez. Özellikler alanları projedeki değerin kendisini değiştirir, kopyası tutulmaz. Birden çok değeri
  birlikte değiştiren alanlar (düşü, göl hacmi, boru) panelde yalnız okunur.

## Model denetimi

Denetimi Python yapar (`plan_denetimi.denetle`); ekran yalnız gösterir. Bağımsız simülatörün bulduğu ihlaller okunur.

| Madde | Kural |
| --- | --- |
| Su dengesi | Giren, çıkan ve göldeki değişim farkı en çok 1 m³ |
| Göl sınırları, dönem sonu gölü | Aşım en çok 1 m³ |
| Türbin debisi, savak kapasitesi, can suyu | Aşım en çok 0,000001 m³/s |
| Ünite süreleri | En az çalışma ve bekleme süresine uyulur |
| En iyiye uzaklık | Geçti denmez, bilgidir: doğrusal modelde çözücünün kanıtı, üniteli modelde üst sınıra uzaklık (%) |

- Üç durum vardır: Geçti, Kaldı, Belirsiz. Aşım yokken bir santralin bile savak kapasitesi yazılmadıysa, düşü göl seviyesiyle değişiyorsa veya üniteli
  dönem 240 adımdan uzunsa ilgili madde Belirsiz'dir.
- Denetim planın modele uyduğunu gösterir. Modelin gerçek santrale uyduğunu göstermez; panelde bu yazılıdır.
- Girdi değişince eski sonuç "Güncelliğini yitirdi" diye işaretlenir. Denetimi olmayan eski kayıtlar için yeniden
  çözüm istenir.

## Kullanılan veri

Fiyat, gelen su ve göl verisi Ölçüm, Tahmin, Varsayım, Sentetik veya Girdi diye etiketlenir. Kaynağı bilinmeyen saatlik
tablo değerleri Girdi'dir. Etiketler hesap anında planla saklanır; girdi değişince eski planın altında o anki
kaynaklar, ayrı bir başlıkta sonraki hesabın kaynakları görünür.
