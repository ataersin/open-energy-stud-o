# 0041: Yağmur ve kar modeli

Ölçümü olmayan havzada günlük akışın mevsim normaline oranını bulur. Ölçümü olan havzada 0035'teki ayarlanmış
model kullanılır. Kod: `yagmur_kar.py`; ekran: Su, Yağmur ve kar.

## Eski hesabın sorunu

Önceki hesap (0009) yalnız son 7 günün yağışına bakıyordu: dağdaki karı ve toprağın durumunu bilmiyordu. 84 akarsuda,
havanın tam bilindiği varsayılsa bile, 57'sinde yalnız mevsim normalini söylemekten kötü çıktı; ortanca mutlak hatası
normalin 1,16 katıydı.

## Veri

- Geçmiş: NASA POWER günlük yağış ve sıcaklık (PRECTOTCORR, T2M), bulunulan yıldan 12 yıl geriye. Yaklaşık 50 km'lik hücre.
- Gelecek 16 gün: Open-Meteo üzerinden ECMWF, GFS ve ICON (0009). NASA'nın birkaç günlük gecikmesi de buradan dolar.
- Sonrası ve hava tahmini alınamayan günler: geçmiş yılların (en çok 10) aynı günlerinin havası.
- Sıcaklık havzanın ortalama yüksekliğine 6,5 °C/km ile taşınır. Yükseklik haritadan aktarılan santralde bilinir,
  bilinmiyorsa NASA hücresinin yüksekliği alınır. Yağış yükseklikle düzeltilmez.

## Hesap

1. Havza, ortalamadan -4,5, -1,5, 1,5 ve 4,5 °C farklı dört eşit kuşağa bölünür.
2. Kuşakta sıcaklık -1 °C'nin altındaysa yağış kar, 3 °C'nin üstündeyse yağmurdur; arası doğrusal.
3. Kar birikir; erime = katsayı x sıfırın üstündeki derece, depodakinden çok olamaz.
4. Yağmur ve erime GR4J'ye girer (0035'teki uygulama). Buharlaşma Oudin (2005).
5. Beş parametre takımının ortalaması alınır:

| Kar erimesi mm/°C/gün | x1 mm | x2 mm/gün | x3 mm | x4 gün |
|---|---|---|---|---|
| 1,5 | 275 | 0,32 | 48 | 2,4 |
| 1,5 | 347 | -0,37 | 48 | 2,15 |
| 1,5 | 273 | -0,23 | 113 | 2,55 |
| 1,5 | 495 | 0,06 | 25 | 2,25 |
| 2,5 | 482 | 0,34 | 75 | 2,1 |

6. Oran = modelin o günkü akışı / aynı modelin mevsim normali. Normal, ilk iki yıl atılarak tam yıllardan bulunur.
7. Normalden sapmanın yarısı alınır: oran' = 1 + 0,5 x (oran - 1). Yarısı, %60 ve %75'inden iyi çıktı.
8. Gelen su = kullanıcının mevsim normali x oran'. GloFAS tahmini de varsa ikisinin ortalaması (0009).
9. Aralık: üyelerin %10 ve %90'ı, model hatasıyla (0,38 ve 1,55) çarpılır.

## Ayar ve deneme

Türkiye'nin sekiz bölgesinden 84 akarsuda 2016-2025 günlük GloFAS akışıyla (Open-Meteo Flood API) 180 rastgele takım
denendi; en iyi beşi seçildi. **GloFAS ölçüm değil, başka bir modeldir;** sonuç ölçülen akıştaki başarıyı kanıtlamaz.
Karşılaştırılan yıllardaki hava tahmin değil, gerçekleşen havadır; gerçek tahminde hata büyür.

| Yöntem (hava bilinirken) | Hata / normalin hatası (ortanca) | Normalden kötü akarsu |
|---|---|---|
| Mevsim normali | 1,00 | - |
| Eski hesap | 1,16 | 57 / 84 |
| Eski hesabın sapmasının üçte biri | 0,96 | 24 / 84 |
| Yeni model, bölge dışarıda bırakılarak seçilen takımlarla | 0,86 | 16 / 84 |

Bölge dışarıda: her bölgenin sonucu, takımları o bölgeye hiç bakmadan seçilen modeldendir.
Zayıf yerler: İç Anadolu (0,98) ve Batı Karadeniz (0,96). En iyi: Güneydoğu (0,69).

Yayımlanan kod ayrıca 84 akarsuda 252 rastgele günde 30 gün ileri çalıştırıldı (takımların seçildiği yıllar içinden):
hava bilinirken hata normalin 0,85'i, hava tahmini hiç yokken 0,86 (ilk hafta) ile 0,91'i. Akış günlerin
%75'inde aralıkta kaldı (hedef %80).

## Sınırlar

- 50 km'lik hücre dağ yamacındaki yağışı düşük gösterebilir; oran kullanıldığı için sapmanın bir kısmı götürür.
- Open-Meteo ile NASA yağışı aynı yerde farklı olabilir; ikisi arasında düzeltme yapılmaz.
- Çok küçük havzada su daha hızlı, büyük havzada daha yavaş gelir; toplanma süresi 2,1 - 2,55 gün sabittir.
- Üstteki barajların işletmesi bilinmez.
- Karın yazın erimediği yükseklikte model karı yıldan yıla biriktirir. Yılın en az karlı gününde normal 50 mm'yi aşarsa
  ekran kar miktarının güvenilmez olduğunu söyler.

## Verinin kökeni

Her günün havası nereden geldiğiyle yazılır: kayıt, kayıtta boş olup komşu günlerden doldurulan, hava tahmini, elle
yazılan, sıcaklığı geçmiş yıllardan alınan tahmin ve geçmiş yıllar. Santralin yeri değişince hava, akarsu ve model
tahminleri silinir. Yenilenemeyen eski tahmin hesaba girmez.

## Denemeyi yinelemek için

Yerler, bölge kutularının içinden rastgele (tohum 3) seçilip ortalama debisi 1 - 300 m³/s olanlardan alındı: Ege, Toros,
Marmara, İç Anadolu, Batı ve Doğu Karadeniz, Doğu ve Güneydoğu Anadolu. Dönem 2016-2025, model 2014'ten başlatıldı.
Takımlar tohum 1 ile çekildi: x1 60-1000, x2 -1 ile 0,6, x3 20-400, x4 0,8-5, erime 1,5, 2,5 ve 4. Ölçüt: günlük mutlak
hatanın normalin hatasına oranı, bölgelerin ortancalarının ortalaması. GloFAS günlük verisi depoya konmadı.
