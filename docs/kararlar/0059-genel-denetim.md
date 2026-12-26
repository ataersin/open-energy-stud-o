# 0059: Genel denetim (26.12.2026)

Kod değişmedi; bulgular ve ChatGPT ile uzlaşılan sıra. Tartışma: issue #82, PR #83.

## 1. Yeni proje neden mantıksız çıkıyor?

Uygulamanın kendi ekranından, yalnız güç ve düşü (birinde akış) yazılarak on proje kuruldu; eksikleri uygulama doldurdu.
NPV milyon TL'dir. "En iyi debi", aynı projede "En kârlı boyut" taramasının sonucudur.

| Proje | Önerilen debi m³/s | NPV, 1.833 TL/MWh | NPV, 2.925 TL/MWh | En iyi debi (2.925) | NPV |
|---|---|---|---|---|---|
| 0,5 MW, 40 m | 1,6 | -303 | -283 | 1,1 | -279 |
| 5 MW, 100 m | 6,2 | -324 | -182 | 2,8 | -128 |
| 12 MW, 50 m | 29,7 | -362 | -14 | 13,6 | 100 |
| 20 MW, 400 m | 6,0 | -869 | -310 | 2,8 | 155 |
| 50 MW, 25 m | 244 | -279 | 1.376 | 170 | 1.647 |
| 100 MW, 100 m | 120 | -4.692 | -1.329 | 85 | -867 |
| 300 MW, 150 m | 239 | -3.348 | 5.273 | 113 | 8.861 |
| Akış 5 m³/s, 100 m | 10 | -329 | -83 | 5 | -13 |
| 30 MW, düşü bilinmiyor | 36,5 | -573 | 266 | 17 | 592 |
| 3 MW, 8 m | 55 | -197 | -103 | 42 | -87 |

Nedenler, önem sırasıyla:

1. **Örnek fiyat düşük.** Fiyat girilmezse örnek 24 saatin ortalaması olan 1.833 TL/MWh kullanılır; EPİAŞ'ın bildirdiği ekim 2026
   ortalaması 2.925 TL/MWh. İkisi de 40 yıllık fiyat tahmini değildir, tarihli birer senaryodur. On projenin onu da zararda görünür; ekim fiyatıyla üçü kâra geçer, yedisi yine zarardadır. Bunun örnek
   fiyat olduğu sonuçta yalnız alttaki notta yazar.
2. **Debi hep ortalama akışın iki katı.** Uygulamanın kendi taraması on projede de daha küçüğünü daha kârlı buluyor
   (ortalamanın 0,9 - 1,5 katı). Öneri ile tarama birbirini tanımıyor. Güç yazılan dokuz projede ortalama akış da türbin debisinin
   yarısı sayılarak uydurulur; akışı verilen tek projede (5 m³/s) sonuç aynı yöndedir. Doğal akış, türbin debisi değişince
   değişmemeli; bütün seçenekler zarardaysa "en az zararlı" olan kârlı diye sunulmamalı.
3. **Maliyet ölçeği yok.** Türbin 450, santral yapısı 250 USD/kW her büyüklükte ve düşüde aynı; hat 10 km, bent 20 m, sabit iş
   1 milyon USD. 0,5 MW'ta bu 11.050 USD/kW eder. Yayımlanmış bağıntılarda kW başına maliyet güç ve düşü arttıkça azalır (kaynakta 2 MW altı).
4. **Eşikler ani.** 30 m düşüde göl 10 günlükten 1 günlüğe, gövde barajdan bende birden geçer.
5. **Türbin tipi yalnız düşüden.** Debiyi de kullanan "Türbin seçimi" hesabı varken kurulum onu kullanmıyor.

## 2. Boru önerisi

Kural: hız en çok 4 m/s, sürtünme kaybı en çok %6; 0,1 m yukarı yuvarlanır.

| Durum | Öneri | Sorun |
|---|---|---|
| 55 m³/s, 8 m | 3,7 m, 5,1 m/s | Çap, güç tutturulmadan önceki küçük debiyle seçiliyor ve sonra yenilenmiyor; yerel kayıp (ağız, dirsek, vana) sayılmıyor; net düşünün en az %21'i gidiyor |
| 2 m³/s, 5 km, 20 m | 1,9 m, 0,7 m/s | Ekran "yavaş, çapı öner" der; düğme aynı çapı verir, uyarı hiç gitmez |
| 239 m³/s, 150 m | 8,5 m, tek boru | Boru sayısı seçilemiyor |
| 6 m³/s, 400 m | 3,1 km cebri boru | Bütün su yolu basınçlı çelik sayılıyor; tünel, kanal ve yükleme havuzu yok |

Çap ekonomik değil, sabit kurala göre. Doğrusu: çelik maliyeti ile kayıp enerjinin değerinin toplamını en aza indiren çap; kısıtlar
toplam kayıp, hız ve su darbesi. Boy veya debi değişince öneri yenilenmeli. Karşılaştırma için ESHA'nın %4 kayıp kuralı ve
yayımlanmış ampirik bağıntılar yanında gösterilmeli.

Ekonomik çap, ChatGPT ve Claude tarafından ayrı ayrı hesaplandı (4,5 USD/kg, %35 pay, 51,4 TL/USD, 40 yıl, %8, 1.833 TL/MWh, yılda
3.700 saat tam debi, K = 1,3). Et kalınlığı kabulü sonucu değiştirir; ChatGPT'nin kabulü girilince Claude'un hesabı üç çapı da aynen verir.

| Durum | ChatGPT: 100 MPa, tam düşü, en az 6 mm | Claude: 140 MPa, %30 darbe, ortalama basınç, en az (D + 0,5) / 400 |
|---|---|---|
| 5,98 m³/s, 400 m, 3.086 m | 1,15 m | 1,28 m |
| 55,2 m³/s, 8 m, 30 m | 8,26 m | 5,96 m |
| 238,6 m³/s, 150 m, 1.086 m | 6,59 m | 7,40 m |

Uygulama tek sayı yerine aralık vermeli ve bunun ön tarama olduğunu yazmalı. İmalat, taşıma, dış basınç ve ankraj ayrıca denetlenir.
Tek boru, ikiye bölmekten yalnız birkaç yüzde ucuzdur; büyük debide ünite başına boru seçilebilmeli.

## 3. PTF tahmini

Fransa ve Belçika fiyatları (epftoolbox, x50), 60 ayrı hafta. Ortalama mutlak hata, TL/MWh:

| | 1. gün | 2 - 7. gün | Yedi günün ortalaması |
|---|---|---|---|
| Fransa, bugünkü yöntem (yük ve üretim yalnız yarın) | 178 | 280 | 265 |
| Fransa, yük ve üretim 7 gün biliniyor | 178 | 233 | 225 |
| Belçika, bugünkü yöntem | 218 | 323 | 308 |
| Belçika, yük ve üretim 7 gün biliniyor | 218 | 283 | 273 |

İkinci satırlar iyimserdir: her gün için bir gün önceki tahmin kullanıldı; 7 gün önceden yapılan tahmin daha kötüdür.
Bu denemede 7 günlük yük ve üretim %11 - 15 kazandırdı; gerçekte daha azı beklenir, kesin sınır değildir. Türkiye'de ölçülmedi.

Aynı haftalarda en pahalı 56 saati tahminle seçen işletme, fiyatı bilenin gelirinin %97 / %96'sını alır; 7 günlük veri bunu
0,8 puana kadar artırdı, geçen haftayı kopyalamak %96 / %95 verir. Kötü haftada %88 - 91'e iner. Demek ki sıralama düzeydeki hatadan
daha önemli; tahmin yalnız ortalama hatayla değil **kaçan TL** ile de seçilmeli. Bu ölçüde ünite ve göl kuralı
yoktur; Türkiye'deki HES gelirine genellenemez.

## 4. Akış

- Yıllık ortalama ölçümle sınandı (0045: istasyonların %70'i 0,6 - 1,6 içinde). Günlük tahmin yalnız GloFAS'a karşı sınandı
  (0041); GloFAS da modeldir.
- Kullanıcının günlük ölçümü var ve kullanılıyor (0035), ama tahminin hatası gün gün biriktirilip düzeltilmiyor.
- Aralık günlerin %75'inde tuttu (hedef %80); ufka ve kurak / sulu mevsime göre ayrı ölçülmedi.

## 5. Günlük ve haftalık optimizasyon

- Aynı akarsudaki santraller haftalık planda yok; ortak planda (0020) da ünite kuralı yok.
- Fiyat ve su tek değer; gelir için az / çok aralığı verilmiyor.
- Gün gün yenileme yok: şirket haftayı her sabah yeniden çözer, uygulama bunu tek tuşla yapmıyor.
- Yeniden çözümde ünitelerin önceki süresi ve dönem sonundaki suyun değeri korunmalı; yoksa sahte kazanç çıkar.
- Geçen haftanın planı saklanıp gerçekle otomatik karşılaştırılmıyor.
- Eş ünitede düşüyle değişen verim, Optimizasyon ekranında kullanılmıyor (0057).

## 6. Arayüz

Bir örnek projede 49 ekran 1024, 1366 ve 1920 genişlikte açıldı: kod hatası, sayfa taşması, "NaN" gibi bozuk yazı bulunmadı. Bu
tarama düğmelere basmaz. Kalan sorunlar akıştadır: öneri ile kârlılık taraması ayrı ekranlarda; örnek fiyat sonuçta öne çıkmıyor;
49 ekran için "bugün ne yapmalıyım?" diyen tek bir işletme ekranı yok.

## 7. Piyasadakilerle kıyas

Ürün sayfalarından okundu, programlar denenmedi (0014'ün devamı).

| Konu | SHOP | HYDROGRID | Bizde |
|---|---|---|---|
| Aynı akarsuda çok santral | var | var | ünite kuralı olmadan |
| 7 - 14 gün, 15 dk / saatlik | var | var | 7 gün 30 dk; 15 dk iki güne kadar |
| Canlı veriyle yeniden plan | - | var | "Şu andan sonrası" elle |
| Olasılıklı çözüm | var | - | yalnız suyun değerinde |
| Plan / gerçek raporu | - | var | elle girilir |
| Kullanıcı yetkisi, değişiklik kaydı | - | var | geçmiş var, yetki yok |
| Yer seçimi, fizibilite, YEKDEM | - | - | var |

"-" sayfada görülmedi demektir, yok demek değildir. Artımız: kuruluştan günlük plana tek model, Türkiye kuralları, açık yöntem ve
bilgisayarda kalan veri.

## Uzlaşılan sıra

1. **Karne:** tahmin ve plan yapıldığı anda saklanır; hafta bitince aynı su, aynı son hacim ve aynı kurallarla gerçek fiyatta yeniden
   hesaplanır; kaçan TL, günlere göre hata ve kötü haftalar gösterilir. Örnek fiyat uyarısı da buradadır.
2. **Proje kurma ve boru:** debi, ünite, çap, boru sayısı ve su yolu birlikte taranır; ölçekli maliyet; fiyatın kaynağı ve tarihi
   üstte; "yapmamak" da seçenektir.
3. **Aynı akarsuda ortak haftalık plan:** suyun yolda geçen süresi, ünite kuralları, her adımda su dengesi.
4. **Her sabah yenileme ve gelir aralığı.**
5. **PTF'de 7 günlük yük, rüzgâr ve güneş:** karne kazancı gösterirse açık kalır.
6. **Ölçümle akış ayarı** (#43): istasyon verisi gerekir.
7. Kullanıcı yetkisi ve değişiklik kaydı.

"Bugün" ekranı karneyle küçük başlar: yalnız okur, planı ve uyarıları gösterir. ChatGPT akış ayarını proje kurmadan önce ister; Claude
veri gerektiği için sonraya koydu.

## Kaynaklar

[EPİAŞ Ekim 2026 raporu](https://www.epias.com.tr/wp-content/uploads/2026/11/Ekim-2026-Elektrik-Piyasalari-Raporu.pdf),
[küçük HES tasarım bağıntıları derlemesi, 2023](https://jrenewables.springeropen.com/articles/10.1186/s40807-023-00072-1/tables/1),
[elektromekanik maliyetin güç ve düşüyle değişimi, 2009](https://econpapers.repec.org/RePEc:eee:renene:v:34:y:2009:i:1:p:6-13),
[SHOP](https://www.sintef.no/en/software/shop/), [HYDROGRID](https://hydrogrid.ai).
