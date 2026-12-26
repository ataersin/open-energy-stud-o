# 0052: Kayıttan taşkın debisi ve kapaklı savak

Ekran: Santral, Taşkın. Hesap: `src/hesplan/taskin.py`, `src/hesplan/taskin_frekansi.py`. Yağıştan taşkın hesabı 0011'dedir;
bu belge ona eklenenleri anlatır.

## Q100 ve Q1000 kayıttan

- Girdi, her yılın en büyük debisidir (en az 10 yıl). Üç yoldan gelir: Excel/CSV dosyası, yüklenen günlük debinin yıllık en
  büyükleri (en az 330 günü olan yıllar) veya GloFAS modelinin 1984'ten beri günlük debisi.
- Dört dağılım birlikte hesaplanır: Gumbel (moment), log-normal, Log-Pearson III (logaritmaların momentleri, ağırlıksız örnek
  çarpıklığı) ve GEV (L-momentleri, Hosking yaklaşığı).
- Kullanıcı seçmezse Kolmogorov-Smirnov uzaklığı en küçük olan kullanılır. Bu ölçüt kısa kayıtta dağılımları zayıf ayırır; bu
  yüzden dördünün Q100 ve Q1000 değeri yan yana gösterilir. `1,36/√n` sınırı, parametreleri aynı kayıttan bulunan dağılım için
  gevşektir: sınırın altında kalmak dağılımın doğru olduğunu kanıtlamaz.
- %90 aralık parametrik yeniden örneklemedir (500 kez). Yalnız kaydın kısalığını gösterir; dağılımın yanlış seçilmesi, ölçüm
  ve model hatası içinde değildir.
- Gözlemler Gringorten yeriyle çizilir: `T = (n + 0,12) / (m - 0,44)`.
- 30 yıldan kısa kayıtta uyarı çıkar.
- GloFAS bir modeldir, ölçüm değildir ve hücresi yaklaşık 5 km'dir. Getirildiğinde hesaba kendiliğinden girmez, kullanıcı seçer.

## Anlık tepe

Günlük ortalama, taşkının tepesinden küçüktür. Kayıt günlükse Fuller bağıntısı önerilir: `1 + 2,66 A^-0,3` (A km²). Dosyadan
alınan yıllık en büyükler anlık tepe sayılır, çarpan 1'dir. İkisi de ekrandan değişir.

Kayıt kullanılırken taşkının süresi ve biçimi yağış-akış hesabından gelir, tepesi kayıttaki tekerrür debisine ölçeklenir. Yağıştan bulunan tepe
kayıttakinin %1'inden azsa (yağışın hemen hepsi emiliyorsa) o biçimin anlamı yoktur; yerine aynı yağışın hiç emilmeyen
(CN = 100) hidrografı kullanılır. Kayıttaki tepe her durumda korunur.

## Savak

```
Q = C L (h + P)^1,5 + Qdip
```

- `h` dolu göl seviyesinin üstü (m), `P` kapak yüksekliği (kapaksızda 0), `L` açılan kapakların net genişliği, `C` 1,4-2,4
  (başlangıç 2,0), `Qdip` göl dolunca açılan dipsavak.
- Kapaklar göl dolana kadar kapalıdır. Göl dolunca gelen su kadar açılır ve seviye sabit kalır. Gelen su bütün kapaklar açıkken
  geçebileni aşınca göl yükselir. Taşkından önce suyu boşaltma (ön boşaltma) yapılmaz.
- Açılmayan kapak denemesi genişliği `(n - k)/n` ile küçültür. "Gereken savak", açılmayan kapak dahil yapılacak genişliktir.
- `C` su yüküyle değişmez; ayak ve kenar büzülmesi hesaba girmez, net genişlik yazılmalıdır. Kısmi açıklık debisi ayrıca
  hesaplanmaz.
- Türbinler durmuş sayılır. Göl ağzına kadar dolu başlar; kullanıcı eksik seviye yazabilir.

Göl geçişi, `2V/Δt + Q` eğrisiyle adım adım çözülür (düz havuz, Puls). Göl adımın ortasında dolarsa adım
o anda bölünür: dolana kadar çıkış yoktur, kalan sürede kapaklar açıktır. Bu yüzden o adımda çıkan su, iki uçtaki debinin
ortalaması değildir; çıkan hacim gelen eksi gölde biriken olarak verilir (`cikan_hm3`).

## Hangi taşkın esas alınır

Uygulama karar vermez. Büyük barajda proje taşkınını DSİ belirler ve çoğu zaman olası en büyük taşkın da istenir; o burada
hesaplanmaz. Sonuç ön hesaptır: yalnız su seviyesini baraj tepesi ve hava payıyla karşılaştırır, gövdenin ve savağın yapısal
güvenliği için bir şey söylemez.

## Denetim

- İTÜ ders notu örneği (kapaksız savak, 18 adım): en büyük çıkış 334 m³/s ve zamanı, tablodaki debilerin hepsi en çok 4 m³/s farkla.
- Kapaklı geçiş, ayrı yazılan diferansiyel denklemle en çok 2 cm farkla.
- Log-Pearson III çarpanları Bulletin 17B tablosuyla, GEV bilinen dağılımdan çekilen uzun seriyle.
- `tests/test_taskin_gecisi.py`

## Kaynaklar

- İTÜ, Su Kaynakları ders notu 8 (rezervuar ötelemesi): https://web.itu.edu.tr/~bulu/water_resources_files/lecture_notes_08.pdf
- USGS, Bulletin 17B: https://water.usgs.gov/osw/bulletin17b/dl_flow.pdf
- Hosking, Wallis ve Wood (1985), GEV'in olasılık ağırlıklı momentlerle kestirimi. Technometrics 27(3)
- Gringorten (1963), A plotting rule for extreme probability paper. J. Geophys. Res. 68(3)
- Fuller (1914), Flood flows. Trans. ASCE 77
- GloFAS akarsu verisi: https://open-meteo.com/en/docs/flood-api
