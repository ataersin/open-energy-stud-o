# 0022: Suyun uzun dönem değeri

"Suyu bugün mü kullanayım, sonraya mı saklayayım?" sorusu için haftalık stokastik dinamik programlama kullanılır.

- **Durum:** göl hacmi (61 seviye) ve akışın sınıfı (çok kuraktan çok suluya beş eşit olasılıklı sınıf).
- **Akış:** haftalık ortalamaya oran lognormaldir ve bir önceki haftaya bağlıdır. Değişkenlik %50 ve benzerlik %80
  başlangıç varsayımıdır; ölçüm varsa kullanıcı değiştirir.
- **Gelir:** haftada bırakılan su o haftanın en pahalı saatlerine gider. Düşü göl seviyesiyle değişir.
- **Yıl döngüsü:** çözüm, değer farkları durana kadar yıl yıl geriye yürütülür; iskonto yoktur.
- **Suyun değeri:** 1 hm3 daha saklamanın beklenen getirisi, TL/MWh'ye çevrilir. Düşü kazancını da içerir.
- **Kazanç:** aynı 400 rastgele akış yolunda, her yılı ortalama sanan işletmeyle karşılaştırılır.
- **Plana bağlantı:** politikanın orta durumda ulaştığı hacim, istenirse günlük veya haftalık planın dönem sonu hedefi
  olur.

Fiyat belirsizliği, ünite kuralları, buharlaşma ve kaskat yoktur. İki haftadan kısa sürede dolan gölde haftalık karar
anlamsızdır; ekran bunu yazar. Değişkenlik sıfırken sonuç bağımsız doğrusal programla sınanır.

## Bakılan açık kaynak projeler

Kod alınmadı, yalnız yöntem karşılaştırıldı: [reservoir](https://search.r-project.org/CRAN/refmans/reservoir/html/sdp_hydro.html)
(akış sınıflı SDP), [HydroPowerModels.jl](https://github.com/LAMPSPUC/HydroPowerModels.jl) ve
[gtopt](https://github.com/gtopt-community/gtopt) (çok santral için SDDP),
[RTC-Tools](https://github.com/rtc-tools/rtc-tools). Tek göl için SDP yeterlidir; çok göllü kaskatta SDDP gerekir.
