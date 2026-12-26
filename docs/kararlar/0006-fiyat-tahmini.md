# 6. Hesap kuralları: PTF tahmini

Tarih: 2026-12-23. Durum: geçerli; bütün saatler ve birleşim yöntemleri [0055](0055-ptf-tahmini.md) ile yenilendi.

## Veri

Kullanıcı geçmiş PTF'yi kendisi indirip dosya olarak seçer veya yapıştırır. Gerçek fiyat depoya, örneklere veya kurulum dosyasına
konmaz; geçmiş yalnız kullanıcının proje dosyasında durur. Saatler Türkiye saatidir (UTC+03:00). En çok 3
saatlik boşluk komşu değerlerle doldurulur, eksik ilk ve son gün atılır.

## Yöntemler

| Yöntem | Kural | Koşul |
| --- | --- | --- |
| Benzer gün | Salı-cuma: bir önceki gün. Pazartesi, cumartesi, pazar: geçen haftanın aynı günü | her zaman |
| Dört hafta | Son dört haftanın aynı gününün ortalaması | her zaman |
| Mevsim ve gün tipi | Hafta içi, cumartesi, pazar ve saate göre ortalama. Bir yıldan uzun geçmişte geçen yılın aynı ayı, son 8 haftanın geçen yılki aynı döneme oranıyla ölçeklenir | her zaman |
| Kapsamlı | Her saat için ridge: son 1, 2, 3 ve 7 günün fiyatı, dünün özeti, hafta günü, tatil, bayram, arife, mevsim (yılın iki dalgası) ve yapıştırılan etkenlerin dünkü değeri. 56, 119 ve 371 günlük geçmişle ayrı öğrenilir, ortalanır | 42 gün geçmiş, en çok 31 gün |
| Bütün saatler | Her saat, son 1, 2, 3 ve 7 günün 24 saatinin hepsinden ve gün tipinden öğrenir. Fiyat ortancaya göre ölçeklenip arcsinh'ten geçirilir. 84 ve 364 günlük geçmişle ayrı öğrenilir, ortalanır (LEAR modeline benzer) | aynı |
| Birleşim | Bütün saatler 1/2, kapsamlı 1/4, regresyon 1/4 | aynı |
| Regresyon | Her saat için ridge: 1, 2, 3 ve 7 gün önceki aynı saat, dünün ortalaması, en azı, en çoğu, son saati, haftanın günü | 42 gün geçmiş, en çok 31 günlük tahmin |

Hangi yöntemin kullanılacağı geriye dönük denemeyle seçilir: geçmişteki en çok 40 ayrı günden, yalnız o
günden önceki veriyle tahmin yapılır ve ortalama mutlak hatası en küçük yöntem alınır. 62 günden uzun
tahminde her zaman mevsim ortalaması kullanılır.

Alt ve üst sınır, denemelerdeki hataların saat başına (komşu iki saatle birlikte) %10 ve %90 değerleridir.
Ekrandaki "aralığın tuttuğu saatler", sınırlar denemelerin yarısından kurulup öbür yarısında sayılarak bulunur;
%80'e yakın olmalıdır. Yöntem de aynı denemelerle seçildiği için hata payı biraz iyimser olabilir.

## Gerçek fiyatlarla sınama

Gerçek PTF elimizde olmadığı için modeller, [epftoolbox](https://github.com/jeslago/epftoolbox) (Apache-2.0) deposundaki
Belçika, Almanya, Fransa, İskandinavya ve PJM saatlik fiyatlarıyla denendi. Veri depoya konmadı. Hata, benzer günü
kopyalamanın hatasına bölündü; küçük olan iyidir.

| Deneme | Eski kapsamlı | Yeni bütün saatler | Yeni birleşim | Yayımlanan LEAR |
| --- | --- | --- | --- | --- |
| 1 gün, son 364 gün | 0,83 | 0,75 | 0,75 | 0,67 |
| 1 gün, model seçiminde bakılmayan önceki 182 gün | 0,82 | 0,76 | 0,75 | 0,63 |
| 7 gün | 0,86 | 0,76 | 0,78 | yok |

Yayımlanan LEAR yük ve rüzgâr, güneş gibi üretim tahminlerini de görür; bizimki bu denemede yalnız fiyatı gördü. Fark en çok
Almanya'dadır (0,58'e 0,40). Bu yüzden aşağıdaki saatlik veri eklendi. Türkiye'deki hata ancak gerçek PTF ile ölçülür;
ekran bunu kullanıcının dosyasıyla kendisi yapar.

## Dosya okuma

EPİAŞ'tan indirilen .xlsx, .csv veya metin dosyaları başlıklarından tanınır; dolar ve avro sütunları atlanır. Birden çok dosya
birleştirilir, aynı saatte yeni değer geçerlidir. Dosya yalnız bilgisayarda okunur.

## Yük, rüzgâr ve güneş

İsteğe bağlı saatlik tahmin tablolarıdır; en az 42 gün geçmişle birlikte ve yarını içermelidir. Verisi olan gelecek günler
bu verileri gören ikinci bir modelle, öbür günler yalnız fiyatı gören modelle hesaplanır. Denemede de bugün kaç gün ilerisi
biliniyorsa o kadarı kullanılır. Uydurma bir piyasada bir günlük hata 124'ten 11 TL/MWh'e indi; bu yalnız kodun doğru
öğrendiğini gösterir, gerçek kazanç daha küçük olacaktır.

## Doğruluk ölçüleri

MAE, MAPE (ortalamanın onda birinden ucuz saatler sayılmaz), RMSE, kayma, kopyalamaya göre hata ve günün en pahalı 8
saatini bilme oranı. Aralık, uzak günlerde o günün ortalama hatası kadar genişler.

## PTF tahmini ekranı

Menüde Piyasa altındadır. Bir günlük tahmin saat saat tabloyla (tahmin, en az, en çok, son bilinen gün, geçen hafta aynı
gün, en pahalı 8 saat), 3 ve 7 günlük tahmin saat x gün tablosuyla, daha uzunu gün gün ortalamayla gösterilir ve CSV olarak
yazılır. Tablonun altında yöntem, sınandığı gün sayısı, ortalama yanılması ve kullanılan veriler düz cümlelerle anlatılır.
Uydurma geçmişten gelen tablo açıkça işaretlenir.

## Tatiller

Resmî tatil ve bayram günü pazar, arife ve tatille hafta sonu arasında kalan iş günü cumartesi gibi sayılır.
Bayram tarihleri 2027'ye kadar Diyanet takviminden, sonrası hicrî takvim hesabındandır ve bir gün kayabilir.

## Etkenler ve senaryo

Doğal gaz fiyatı, talep, baraj doluluğu ve dolar kuru isteğe bağlı yapıştırılır. Tahminde yalnız bir önceki
günün değeri kullanılır; böylece denemeler geleceği görmez. "Ya şöyle olursa" kutusu fiyatı
`(1 + değişim)^esneklik` ile çarpar. Esneklik, 26 haftadan uzun etken verisi varsa haftalık ortalamaların
logaritmik regresyonundan ölçülür; yoksa varsayımdır (gaz 0,35, talep 1, su -0,2, kur 0,3). Bunlar yayımlanmış
bir ölçüm değildir.

Tavan fiyat kullanıcının girdisidir. Başlangıç değeri 4.500 TL/MWh:
[EPDK kararı 14459, 4 Nisan 2026](https://www.epias.com.tr/tum-duyurular/piyasa-duyurulari/elektrik/dgp/gun-oncesi-piyasasinda-ve-dengeleme-guc-piyasasinda-azami-fiyat-limitinin-4-500-tl-mwh-belirlenmesine-iliskin-kurul-karari/).

## Tahminle planın değeri

Son 14 günün her biri için bir gün önceki tahminle plan yapılır, gerçekleşen fiyatla satılır ve fiyatı
bilen planla karşılaştırılır. Bu oran ekonomik analizdeki gelir gerçekleşme oranı olarak kullanılabilir.
Her gün başlangıç hacmiyle başlar ve biter; günler arası su taşımanın değeri bu orana girmez.

## Bilinen basitleştirmeler

- Rüzgâr ve güneş üretimi, dosyası verilmezse bilinmez. Etkenlerin geleceği son değer (talepte geçen hafta) sayılır.
- Uzun dönem tahmini ortalamadır; saatlik oynaklığı ve ondan doğan geliri küçük gösterir.
- Santralin üretimi PTF'yi etkilemez.
