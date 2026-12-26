# 0059: Genel denetim (26.12.2026)

Kod değişmedi; bulgular ve önerilen sıra. Tartışma: issue #82.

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
   ortalaması 2.925 TL/MWh. On projenin onu da zararda görünür; doğru fiyatla üçü kâra geçer, yedisi yine zarardadır. Bunun örnek
   fiyat olduğu sonuçta yalnız alttaki notta yazar.
2. **Debi hep ortalama akışın iki katı.** Uygulamanın kendi taraması on projede de daha küçüğünü daha kârlı buluyor
   (ortalamanın 0,9 - 1,5 katı). Öneri ile tarama birbirini tanımıyor.
3. **Maliyet ölçeği yok.** Türbin 450, santral yapısı 250 USD/kW her büyüklükte ve düşüde aynı; hat 10 km, bent 20 m, sabit iş
   1 milyon USD. 0,5 MW'ta bu 11.050 USD/kW eder. Yayımlanmış bağıntılarda kW başına maliyet güç ve düşü arttıkça azalır (kaynakta 2 MW altı).
4. **Eşikler ani.** 30 m düşüde göl 10 günlükten 1 günlüğe, gövde barajdan bende birden geçer.
5. **Türbin tipi yalnız düşüden.** Debiyi de kullanan "Türbin seçimi" hesabı varken kurulum onu kullanmıyor.

## 2. Boru önerisi

Kural: hız en çok 4 m/s, sürtünme kaybı en çok %6; 0,1 m yukarı yuvarlanır.

| Durum | Öneri | Sorun |
|---|---|---|
| 55 m³/s, 8 m | 3,7 m | Yerel kayıp (ağız, dirsek, vana) sayılmıyor; düşünün %21'i gidiyor |
| 2 m³/s, 5 km, 20 m | 1,9 m, 0,7 m/s | Ekran "yavaş, çapı öner" der; düğme aynı çapı verir, uyarı hiç gitmez |
| 239 m³/s, 150 m | 8,5 m, tek boru | Boru sayısı seçilemiyor |
| 6 m³/s, 400 m | 3,1 km cebri boru | Bütün su yolu basınçlı çelik sayılıyor; tünel, kanal ve yükleme havuzu yok |

Çap ekonomik değil, sabit kurala göre. Doğrusu: çelik maliyeti ile kayıp enerjinin değerinin toplamını en aza indiren çap; kısıtlar
toplam kayıp, hız ve su darbesi. Boy veya debi değişince öneri yenilenmeli. Karşılaştırma için ESHA'nın %4 kayıp kuralı ve
yayımlanmış ampirik bağıntılar yanında gösterilmeli.

## 3. PTF tahmini

Fransa ve Belçika fiyatları (epftoolbox, x50), 60 ayrı hafta. Ortalama mutlak hata, TL/MWh:

| | 1. gün | 2 - 7. gün | Yedi günün ortalaması |
|---|---|---|---|
| Fransa, bugünkü yöntem (yük ve üretim yalnız yarın) | 178 | 280 | 265 |
| Fransa, yük ve üretim 7 gün biliniyor | 178 | 233 | 225 |
| Belçika, bugünkü yöntem | 218 | 323 | 308 |
| Belçika, yük ve üretim 7 gün biliniyor | 218 | 283 | 273 |

İkinci satırlar **üst sınırdır**: her gün için bir gün önceki tahmin kullanıldı; 7 gün önceden yapılan tahmin daha kötüdür.
Sonuç: 7 günlük yük ve üretim en çok %11 - 15 kazandırır. Türkiye'de ölçülmedi.

Aynı haftalarda en pahalı 56 saati tahminle seçen işletme, fiyatı bilenin gelirinin %97 / %96'sını alır; 7 günlük veri bunu en çok
0,8 puan artırır, geçen haftayı kopyalamak %96 / %95 verir. Kötü haftada %88 - 91'e iner. Demek ki sıralama düzeydeki hatadan
daha önemli; tahmin yalnız ortalama hatayla değil **kaçan TL** ile de seçilmeli. Bu ölçüde ünite ve göl kuralı yoktur.

## 4. Akış

- Yıllık ortalama ölçümle sınandı (0045: istasyonların %70'i 0,6 - 1,6 içinde). Günlük tahmin yalnız GloFAS'a karşı sınandı
  (0041); GloFAS da modeldir.
- Kullanıcının günlük ölçümü var ve kullanılıyor (0035), ama tahminin hatası gün gün biriktirilip düzeltilmiyor.
- Aralık günlerin %75'inde tuttu (hedef %80).

## 5. Günlük ve haftalık optimizasyon

- Aynı akarsudaki santraller haftalık planda yok; ortak planda (0020) da ünite kuralı yok.
- Fiyat ve su tek değer; gelir için az / çok aralığı verilmiyor.
- Gün gün yenileme yok: şirket haftayı her sabah yeniden çözer, uygulama bunu tek tuşla yapmıyor.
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

## Önerilen sıra

1. Proje kurma: güncel fiyat uyarısı, kâra göre debi, ölçekli maliyet, eşiksiz geçiş.
2. Boru: ekonomik çap, toplam kayıp, boru sayısı, tünel / kanal.
3. Karne: geçen haftanın tahmini ve planı gerçekle, kaçan TL.
4. Aynı akarsuda ortak haftalık plan, ünite kurallarıyla.
5. PTF'de 7 günlük yük, rüzgâr ve güneş; geçmişte o gün bilinen tahminle sınanarak.
6. Haftalık plana az / çok gelir aralığı ve her sabah yenileme.
7. "Bugün" işletme ekranı.

## Kaynaklar

[EPİAŞ Ekim 2026 raporu](https://www.epias.com.tr/wp-content/uploads/2026/11/Ekim-2026-Elektrik-Piyasalari-Raporu.pdf),
[küçük HES tasarım bağıntıları derlemesi, 2023](https://jrenewables.springeropen.com/articles/10.1186/s40807-023-00072-1/tables/1),
[elektromekanik maliyetin güç ve düşüyle değişimi, 2009](https://econpapers.repec.org/RePEc:eee:renene:v:34:y:2009:i:1:p:6-13),
[SHOP](https://www.sintef.no/en/software/shop/), [HYDROGRID](https://hydrogrid.ai).
