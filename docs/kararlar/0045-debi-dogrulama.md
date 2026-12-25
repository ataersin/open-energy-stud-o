# 0045: Gelen debinin ölçümle sınanması

0042'deki hesap, seçilirken bakılmamış istasyonlarda denendi, geçemedi ve düzeltildi. Kod: `havza_verimi.py`
(`havza_akisi`, `hucre_kotu`), `havza.py`, `web/arazi.js` (`alanOrnekleri`).

## Ölçümler

Alanı ve ortalama akışı yayımlanmış 85 istasyon. Ölçüm değerleri depoya konmadı; kaynaklar:

| Bölge | İstasyon | Kaynak | Yeri |
|---|---|---|---|
| Çoruh | 10 | dergipark 1015429 | yayımlanmış |
| Doğu Karadeniz (İyidere) | 5 | open.metu.edu.tr 11511/20534 | yayımlanmış |
| Yeşilırmak | 31 | open.metu.edu.tr 11511/43438 (akış = yağış x akış oranı, 1973-77) | yayımlanmış |
| Seyhan | 3 | dergipark 3067142 | yayımlanmış |
| Susurluk | 3 | dergipark 3665471 ve 588990 | yayımlanmış |
| Filyos | 1 | dergipark 892668 ve 878176; nehrin ortalaması, iki yayının ortası | yayımlanmış |
| Gediz, Menderesler, Batı Akdeniz | 21 | polen.itu.edu.tr 9215ccdd, dergipark 4275465 | biri yayımlanmış, 20'si addan |
| Sakarya | 11 | core.ac.uk 229921342 | addan |

Yeri addan konan istasyon, 25 km içinde yağış alanı yayımlanana uyan akarsu noktasına oturtuldu. Bir istasyon (818) iki
yayında 4 kat farklı olduğu için alınmadı. Yağış alanı 1 km'lik yükseklik ağından çizildi; alanı 40 km²'den küçük olan
ve çizilen alanı yayımlanana uymayan 5 istasyon düzeltmenin denemesine girmedi, geriye 80 kaldı.

Ölçüt hesap çalıştırılmadan yazıldı: ölçülen / hesaplanan, istasyonların %80'inde 0,6 - 1,6 içinde; ortanca 0,85 - 1,2;
ortanca yanılma katı en çok 1,35.

## Sonuç: 0042 geçemedi

85 istasyonun 42'si aralıktaydı. Ortanca oran 0,85, ortanca yanılma katı 1,6. 0042'deki 16 / 18 sonucu Fırat'a özgüymüş.
Yalnız yağıştan (Turc) hesap da aynı düzeydeydi (43 / 85).

İki neden bulundu:

- Hesap yalnız barajın olduğu noktaya bakıyordu. Çoruh ve Sakarya ağzında nokta, komşu ve çok yağışlı havzanın değerini
  alıyordu.
- NASA yağışı 50 km'lik hücrenin ortalamasıdır. Hücresinden yüksek küçük havzada gerçek akış hesaptan çok, alçakta az çıktı
  (korelasyon 0,49).

## Yeni hesap

`akış = yağış alanına yayılmış en çok 48 noktanın 0042 akışlarının ortalaması x e^(yükseklik farkı, km)`

- Yükseklik farkı = yağış alanının ortalama kotu - içindeki NASA hücrelerinin ortalama kotu. Çarpan 0,5 - 2 arasında tutulur.
- Yağış ve sıcaklık baraj noktasından değil yağış alanının ortasından alınır.
- Katsayı ölçümlerde 1,9 çıktı; aşırı uydurmamak için 1 alındı. 1 ile 2 arasında sonuç hemen aynıdır.
- Yükseklik çarpanı yalnız 50 km'lik hücre yağışı içindir. Elle yazılan yağışta uygulanmaz; yazılan sayı da hücre verisiyse
  kullanıcı kutuyu işaretler. Elle yazılan yerel yağışla hesap ölçümlerde denenmedi.
- Alan Türkiye sınırını aşıyorsa: `akış = iç pay x yukarıdaki hesap + dış pay x yağıştan (Turc) hesap`. İç pay, noktaların
  Türkiye'de kalan oranıdır ve ekranda yazar. Kot farkının iki tarafı da bütün alandandır. Dış pay ölçümle sınanmadı.
- Noktası olmayan eski projelerde 0042 geçerlidir; ekran bunu ve eski yöntemin başarısını ayrıca yazar.

Aynı 80 istasyonda:

| | 0042 | Yeni |
|---|---|---|
| Ortanca yanılma katı | 1,65 | 1,45 |
| 0,6 - 1,6 içinde | %49 | %70 |
| 500 km²'den küçük havzada 0,6 - 1,6 içinde | %42 | %79 |
| 3.000 km²'den büyük havzada 0,6 - 1,6 içinde | %56 | %78 |

Bu tablo tam bağımsız değildir: düzeltme bu istasyonlara bakılarak bulundu. İki ek deneme:

- Her havza sırayla dışarıda bırakılıp katsayı kalanlardan bulununca, dışarıdaki havzada %69 aralıkta kaldı. Katsayı 1,7 - 2,1
  arasında oynadı.
- 0042'deki Fırat ve Körkün istasyonlarından alanı çizilebilen 10'unda sonuç değişmedi (8 / 10); yükseklik farkları orada küçük.

## Aralık

Yazılan ölçüte (%80) yeni hesap da ulaşmadı. Bu yüzden aralık genişletildi: hesabın 0,4 - 1,6 katı, 90 istasyonun 75'ini
kapsar. Aralık bu istasyonlardan seçildi, olasılık bandı değildir.

Deneme yalnız yıllık ortalamayı ölçer ve #43 ile #64'teki saha kıyasını kapatmaz. Açık kalanlar: hiç bakılmamış havza veya
dönemle deneme, aylık dağılımın denemesi. İstasyon değerleri depoya girmediği için (CLAUDE.md) çalıştırılabilir kıyas da
depoda değildir; kaynaklar yukarıdaki tablodadır.

## Denenip alınmayan

- GloFAS ile birleştirme: %25 payla ortanca yanılma katı 1,63'ten 1,56'ya indi; %50'den sonra kötüleşti. Hücre zaten bu hesaba
  bakılarak seçildiği için alınmadı.
- Yağış, sıcaklık, alan ve kış yağışı payını ayrı ayrı katmak: dışarıda bırakılan havzada hata azalmadı.

## Sınırlar

- Ölçülen akış, sulama ve şehir suyu alındıktan sonra kalandır; 3.000 km²'den büyük havzada ortanca oran 0,76.
- Kuru iç bölgede (Çorum, Yozgat, Çekerek) hesap 2 - 6 kat fazla olabilir. DSİ ortalaması bütün havzaya aittir.
- Doğu Karadeniz'in yüksek kollarında gerçek akış hesaptan çoktur (1,3 - 1,5 kat). İstasyonların bir kısmı aynı akarsu
  üstündedir, 90 ayrı bilgi sayılmaz. Aylara dağılım bu denemede sınanmadı.
