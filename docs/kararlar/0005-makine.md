# 5. Hesap kuralları: türbin, ünite aç kapa ve boru kaybı

Tarih: 2026-12-23. Durum: geçerli. Santralde `makine` bölümü yoksa 0001 ve 0003 aynen geçerlidir.

## Güç

Santralde `N` eş ünite ve ortak bir cebri boru vardır. `turbin_maks_m3s` bütün ünitelerin toplam tam
debisidir. `m` ünite çalışıp toplam `Q` geçerken:

```
kayıp = tam debideki boru kaybı × (Q / turbin_maks)²          m
x     = (Q / m) / (turbin_maks / N)                          bir ünitenin yükü
güç   = 1000 × 9,81 × Q × (net_dusu − kayıp) × verim × göreli_verim(x) / 10⁶      MW
```

- Çalışan üniteler debiyi eşit paylaşır.
- `net_dusu_m`, boru kaybı yazıldıysa **boru kaybından önceki** düşüdür.
- `verim`, türbin, jeneratör ve trafoyla birlikte en yüksek toplam verimdir. Eğri yalnız biçimi verir.
- Boru kaybı doğrudan yazılır (`boru_kaybi_m`) veya çap, boy ve pürüzlülükten Darcy-Weisbach ve
  Swamee-Jain ile hesaplanır. Dirsek, vana ve giriş kaybı dahil değildir. Kısmi yükte kayıp debinin
  karesiyle azalır; sürtünme katsayısının debiyle değişimi ihmal edilir.

## Göreli verim eğrileri

Bağıntılar RETScreen küçük HES modelindendir; INL HydroGenerate belgesinden okunup karşılaştırıldı.
`x` ünitenin yükü, `h` düşü (m), tepe en verimli yük.

| Tip | Bağıntı | En az yük |
| --- | --- | --- |
| Francis | `nq = 600/√h`, `tepe = 0,65 nq^0,05`; altında `1 − 1,25((tepe−x)/tepe)^(3,94−0,0195nq)`, üstünde `1 − ((x−tepe)/(1−tepe))² × 0,0072 nq^0,4` | %40 |
| Kaplan | `1 − 3,5((0,75−x)/0,75)⁶` | %15 |
| Sabit kanatlı pervane | `1 − 1,25(1−x)^1,13` | %75 |
| Pelton, `j` jet | `tepe = 0,662+0,001j`; `1 − (1,31+0,025j)·abs((tepe−x)/tepe)^(5,6+0,4j)` | %10, tek jette %30 |
| Çapraz akışlı | `(0,79 − 0,15(1−x) − 1,37(1−x)¹⁴)/0,79` | %15 |
| Kendi eğrim | Noktalar arasında doğrusal, uçların dışında sabit; en yüksek noktaya bölünür | %40 |
| Sabit verim | `1` | %0 |

En az yükte Pelton ve Kaplan değerleri ile Francis'in %40 altındaki kararsızlığı ESHA küçük HES
kılavuzundandır. Pervane ve çapraz akışlı değerleri bizim kabulümüzdür. Hepsi değiştirilebilir. Üretici
eğrisi varsa onu girmek her zaman daha doğrudur. Bağıntı eksi verirse verim 0 alınır. Francis eğrisindeki
`h`, boru kaybından önceki düşüdür ve 25-350 m aralığına kırpılır.

Kaynaklar: https://idaholabresearch.github.io/HydroGenerate/Theory_3_Efficiency.html,
https://canyonhydro.com/images/Part_2_ESHA_Guide_on_how_to_develop_a_small_hydropower_plant.pdf

## Ünite aç kapa

- Çalışan ünite, tam debisinin `en_az_debi_orani` katından az su geçiremez.
- Açılan ünite en az `en_az_calisma_saat` çalışır (varsayılan 3), duran ünite en az `en_az_durus_saat`
  kapalı kalır (varsayılan 1). Adıma tam bölünmeyen süre yukarı yuvarlanır.
- Dönem başındaki durum (`bastaki_unite`) yeterince uzun sürmüş sayılır. Dönem sonunda açılan ünitenin
  kalan zorunlu süresi dönem dışına taşabilir.
- En az yük 0 yazılırsa ünite su geçirmeden de açık sayılabilir; böylece start giderinden kaçınılabilir.
- Her açılış `start_gideri_tl` kadar gelirden düşülür. Raporlardaki gelir **start gideri düşülmüş** gelirdir.

## Çözüm

Karma tam sayılı program (HiGHS): her adımda kaç ünitenin çalışacağı tam sayıdır, güç eğrisi seçilmiş
noktalar arasında doğrusaldır. Eğrinin iç bükey olmadığı yerler parçalara bölünür; modelin gerçek gücü
aşma payı en çok %0,1 olur. Karar bulununca debiler sık noktalarla yeniden hesaplanır; ardından
0001'deki sırayla savak azaltılır ve son hacim artırılır (aç kapa kararı değişmeden). Gelir, gerçek
eğriyi kullanan simülatörden alınır.

240 adımdan uzun dönem 5 günlük pencerelerle, 2 gün bindirmeyle çözülür. Pencere sonu hacimleri, ünite
sınırları olmadan çözülen bütün dönem planından gelir. Bu bir yaklaşıktır.

Her planla birlikte bir **üst sınır** verilir: bu kurallarla hiçbir plan bu gelirin üstüne çıkamaz.
Aradaki fark planın en iyiden en fazla ne kadar uzak olabileceğini gösterir. 240 adımdan uzun dönemde
sınır ünite kurallarını saymaz; gevşek olduğu için ekranda gösterilmez.

## Karşılaştırmadaki düz işletme

Gelen suyu fiyata bakmadan türbinler. Su bir üniteye yetmiyorsa en az çalışma süresine yetecek kadar
birikene dek bekletir.

## Bilinen basitleştirmeler

- Düşü, rezervuar seviyesiyle değişmez.
- Üniteler eştir; farklı boyda ünite, yasak titreşim bölgesi ve su darbesi yoktur.

## Doğrulama (2026-12-23)

- Kodu görmeden yazılan bir dinamik programlama çözücüsü, tek santralli 4-8 adımlık rastgele örneklerle
  karşılaştırıldı. İlk sürümde örneklerin %2'sinde plan en iyinin altındaydı ve birkaç çözümsüz örnek hata
  veriyordu. Nedeni, iç bükey olmayan verim eğrisiydi; eğri parçalara bölününce düzeldi.
- Düzeltmeden sonra 1.800 örnekte hata çıkmadı. Bir örnekte (eksi fiyatlı) plan %0,12 geride kaldı.
- 60 kaskat ve 1.500 adıma kadar dört uzun dönem, ayrı yazılmış bir plan denetleyicisinden geçti
  (parça payı %0,03 iken).
- Yıllık, iki üniteli örnek yaklaşık 40 saniyede çözüldü.
