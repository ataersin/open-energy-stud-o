# 0018: Santral dinamiği ve türbinin içi

Üretim planı saatlerle, bu iki ekran saniyelerle çalışır. "Santral dinamiği" şebeke kopunca, vana takılınca, talep
değişince ve ünite devreye alınırken hızı, basıncı ve gücü hesaplar. "Türbinin içi" çarktaki su hızlarını ve kısmi
yükteki girdapları gösterir. Sonuçlar ön tasarım içindir; kesin değerleri türbin üreticisi verir.

## Hesap

- **Boru:** karakteristikler yöntemi ([0012](0012-su-yolu.md)). Üst uç göl, alt uç türbin.
- **Su:** `q = y (1 + k (n - 1)) kök(h)`. y açıklık, n hız, h düşü; hepsi anma değerine oran.
- **Tork:** `m = (q - q0)/(1 - q0) x (A kök(h) - n)/(A - 1)`. A ambalman hızı oranı, q0 boşta dönmek için gereken su.
  Hız anma değerindeyken 1, ambalman hızında sıfırdır. q0 terimi Kundur ve IEEE (1992) su türbini modelindeki gibidir
  ([ders notu](https://overbye.engr.tamu.edu/wp-content/uploads/sites/146/2021/10/ECEN667_2021_Lect13.pdf)).
- **Hız:** `Tm dn/dt = türbin torku - jeneratör torku`.
- **Regülatör:** PI ve eğim (droop). Ayarı Kundur'un bağıntısından gelir: geçici eğim `(2,3 - 0,15 (Tw - 1)) Tw/Tm`,
  sıfırlama süresi `(5 - 0,5 (Tw - 1)) Tw`.
- **Kapanma süresi:** 1 ile 60 saniye arasında 16 süre denenir. Hız ve basınç sınırını birlikte tutan aralık verilir;
  yoksa basıncı tutan en kısa sürede hızı da tutacak atalet aranır.
- **Pelton:** saptırıcı huzmeyi 1,5 saniyede çarktan ayırır, iğne yavaş kapanır.

| Tip | A | q0 | k |
| --- | --- | --- | --- |
| Francis | 1,8 | 0,08 | -0,2 |
| Kaplan | 2,6 | 0,10 | 0,3 |
| Sabit kanatlı pervane | 2,3 | 0,12 | 0,3 |
| Pelton | 1,85 | 0,03 | 0 |
| Çapraz akışlı | 1,8 | 0,05 | 0 |

k'nin işareti: düşük özgül hızlı Francis'te hız artınca su azalır, pervane ve Kaplan'da artar
([Renewable Energy World](https://www.renewableenergyworld.com/hydro-power/technology-equipment/special-concerns-related-to-the-runaway-effect-in-francis-turbines/)).

## Türbinin içi

- Devir, düşüye uygun özgül hızdan bulunur ve 50 Hz'in senkron hızına yuvarlanır. Çark çapı ve kurulum yüksekliği ESHA küçük HES
  rehberindeki bağıntılardandır.
- Giriş hız üçgeni Euler denkleminden: `g H verim = u1 cu1 - u2 cu2`. Çıkışta su en iyi noktada dönmez, azaldıkça
  çarkla birlikte döner. Kaplan'ın kanatları uyum sağladığı için onda dönme sıfır alınır.
- Girdap halatının frekansı çark frekansının 0,2-0,4 katıdır, üst kısmi yük bölgesi en iyi debinin 0,7-0,85 katıdır
  ([Favrel ve diğerleri](https://core.ac.uk/download/211983074.pdf)). Diğer bölge sınırları (0,4 ve 1,1) yaklaşıktır.
- Borunun ilk titreşimi `a / 4L`. Bunun 1, 3 veya 5 katı halat frekansına düşerse uyarı çıkar.

## Varsayımlar

A, q0 ve k tipik değerlerdir. Atalet süresi yazılmazsa ünite gücünden tahmin edilir (1 MW'ta 2,5 s, 100 MW'ta 7 s);
bu eğri ve %50 hız, %30 basınç sınırları Claude'un varsayımıdır, ekrandan değiştirilir. Bütün üniteler aynı anda
etkilenir. Denge bacası, kuyruk suyu tüneli ve jeneratörün elektrik salınımı hesapta yoktur.
