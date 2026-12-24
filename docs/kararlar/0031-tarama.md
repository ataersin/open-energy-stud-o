# 0031: Tarama, hassasiyet ve belirsizlik

Her deneme, saatlik modelin girdisini bir katsayıyla çarpar ve planı aynı planlayıcıyla yeniden çözer. Ara değer kestirimi
yapılmaz. Kod: `tarama.py`; ekran: Senaryolar, Tarama ve belirsizlik.

| Girdi | Kural |
| --- | --- |
| Gelen su | Bütün santrallerin giriş serisi çarpılır. Can suyu gereği değişmez |
| Fiyat düzeyi | Bütün fiyatlar çarpılır |
| Fiyatın oynaklığı | Ortalama aynı kalır, ortalamadan sapmalar çarpılır |
| Türbin debisi, verim, açılış gideri | Yalnız seçili santral |

- **Tarama:** tek girdi eşit aralıklarla değişir.
- **Hassasiyet:** her girdi tek başına aynı yüzdeyle azalır ve artar. Birlikte değişmenin etkisi değildir.
- **Belirsizlik:** akış ve fiyat katsayıları ortalaması 1 olan lognormal dağılımdan çekilir. Belirsizlik, standart sapmanın
  ortalamaya oranıdır. Korelasyon, katsayıların logaritmaları arasındadır. Üreteç NumPy PCG64'tür; aynı NumPy sürümünde
  aynı tohum aynı denemeleri verir. Az deneme istemek aynı dizinin başını verir.

## Varsayılanlar

Su %25, fiyat %15 belirsizlik ve sıfır korelasyon varsayımdır, ölçüme dayanmaz. Kullanıcı kendi verisine göre değiştirir.

## Sınırlar

- Katsayı bütün dönemi aynı oranda değiştirir. Taşkın gününün kayması veya fiyat biçiminin değişmesi denenmez.
- Plan her denemede geleceği bilir. Ortalama gelir bu yüzden bir üst sınırdır, risk azaltan tek bir plan değildir.
- Sınırlara uymayan denemeler sayılır ve ekranda yazılır; ortalamaya sessizce sıfır diye girmez.
- P90, denemelerin %90'ında aşılan değerdir. Ortalamanın yanındaki aralık yalnız örnekleme hatasıdır (1,96 standart hata),
  modelin hatası değildir.
- Fiyat katsayısı piyasa tavanını aşan fiyat üretebilir, kırpılmaz.
- Yatırım tutarı girdiyle birlikte değişmez. Boyut seçimi için "En kârlı boyut" ekranı kullanılır.
- Denemeler proje dosyasına yazılmaz. CSV'de tohum, varsayımlar, NumPy ve motor sürümü, çözücü ayarları, temel modelin
  parmak izi ve her denemenin katsayısı ile durumu bulunur; temel modelin kendisi yanındaki JSON dosyasına yazılır.
  Santral, adıyla birlikte modeldeki sırasıyla yazılır. Dosya adında santral sırası ve parmak izi vardır.
- Sonuç vermeyen denemeler üçe ayrılır: sınırlara uyan plan yok, geçersiz girdi, teknik hata. Hiçbiri çözülmese de CSV
  yazılabilir.
- Yazılan korelasyon logaritmalar arasındadır. Katsayıların kendi korelasyonu (e^(ρσ₁σ₂) − 1) / (CV₁·CV₂) olur ve
  belirsizlik büyüdükçe ondan ayrılır.
