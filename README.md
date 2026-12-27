# HES planlayıcısı

Bir hidroelektrik santralin hangi saatte ne kadar üretmesi gerektiğini hesaplayan açık kaynaklı araç.
Gelen suyu, rezervuar sınırlarını, can suyunu ve saatlik fiyatı alır; geliri en yüksek yapan planı
bulur ve grafikli bir rapor yazar.

Bu araç araştırma ve eğitim içindir. Gerçek santral işletme kararlarında kullanılmamalıdır.
Depodaki bütün veriler sentetiktir.

## Windows uygulaması

Model kurma, simülasyon, grafikler, çalışmaları karşılaştırma ve ekonomik analiz tek pencerededir. Python
gerekmez. İnternet yalnız harita, hava tahmini ve EPİAŞ verisi için gerekir.
[Deneme sürümünün kurulum dosyasını indirin](https://github.com/ataersin/open-energy-stud-o/releases/download/deneme/HES-Planlayici-Kurulum.exe)
ve çift tıklayın. Dosya imzalı olmadığı için Windows uyarırsa **Ek bilgi > Yine de çalıştır** seçin.

- **Başlangıç ekranı:** "Hazır santralimi simüle et" veya "Yeni santral mantıklı mı?" yolunu seçin. Solda
  veri girişinin sırasını gösteren proje ağacı ve altında Çalıştır düğmesi, ortada seçilen ekran, sağda model denetimi, santralin özellikleri ve formüller
  vardır. [Kurallar](docs/kararlar/0028-uc-panelli-arayuz.md)
- **Piyasa fiyatları:** ücretsiz EPİAŞ hesabınızla PTF, GİP, SMF ve eşleşme miktarları; bugün ve yarın, 3 gün, 1 hafta, 1 ay,
  1 yıl. Yarının fiyatı açıklanmadıysa tahmin edilir. [Kurallar](docs/kararlar/0017-epias-ve-arayuz.md)
- **Harita:** yer arayın, akarsuya baraj kurun. Yağış alanı, göl hacmi, düşü ve yaklaşık akış bulunur, model
  tek düğmeyle kurulur, baraj 3B görülür. [Yöntem, kaynaklar ve sınırlar](docs/kararlar/0007-harita.md)
- **Adım adım veri girişi:** temel bilgiler, su, gövde, boru, türbin, bağlantı ve fiyat sırayla girilir. Bilinmeyeni
  uygulama hesaplar veya tahmin eder ve nedenini yazar. Yeni santral konum olmadan da başlar. Kârlılık ekranı "yapılmalı
  mı" sorusunu yanıtlar; En kârlı boyut ekranında en kârlı boru çapı, güç ve yükseklik. [Kurallar](docs/kararlar/0037-adim-adim-veri-girisi.md)
- **Santral ağı:** aynı akarsudaki santraller ve birleşen kollar sürüklenerek bağlanır; hesap bu çizimi kullanır, sonuçta su saat
  saat aynı ağda görünür. [Kurallar](docs/kararlar/0039-havza-agi.md)
- **Su yolu:** boruda türbülanslı akış, yerel kayıplar, Moody eğrisi ve ani kapanmada su darbesi. [Kurallar](docs/kararlar/0012-su-yolu.md)
- **Türbinin içi:** dönen çark, su hızları, kısmi yükte girdap halatı, devir, çark çapı ve kavitasyon sınırı.
- **Santral dinamiği:** şebeke kopması, takılan vana, talep değişimi ve devreye almada saniye saniye hız, basınç ve güç; güvenli kapanma süresi. [Kurallar](docs/kararlar/0018-santral-dinamigi.md)
- **Saatlik model (uzman):** saatlik plan; düşü göl seviyesiyle değişir. İnce ayarlar Hesap ayarları ekranındadır.
- **Kredi ve YEKDEM:** enflasyon, kur, kredi, YEKDEM, DSİ ve iletim bedelleriyle yıl yıl para akışı, borç karşılama ve kötü durum denemeleri. [Kurallar](docs/kararlar/0013-turkiye-ekonomisi.md)
- **Suyun özellikleri:** sıcaklık, kum, buz ve çözünmüş gazın yıllık üretime etkisi, çark aşınması ve en ucuz onarım aralığı. [Kurallar](docs/kararlar/0015-su-ozellikleri.md)
- **Gün içi plan:** şu anki göl, akış ve ünite durumundan saat saat ünite ve yük kararı; planı gün içinde yenilemenin kazancı. [Kurallar](docs/kararlar/0016-gun-ici-plan.md)
- **Satış teklifi:** planın ilk gününden lotlu saatlik ve blok teklif tablosu; satmayıp saklamanın daha kârlı olduğu en düşük fiyat; Excel dosyası.
- **Ortak teklif:** aynı akarsudaki santraller birlikte planlanır; saat saat, hangi fiyattan kaç MWh satılacağı.
- **Gün içi piyasası (GİP):** satılmış üretimin üstüne hangi saatte alım, hangi saatte satım kârlı ve kazancı ne kadar. [Kurallar](docs/kararlar/0020-gip-ve-ortak-teklif.md)
- **Plan ve gerçek:** sayaç değerleriyle planın farkı, fiyat ve üretim etkisi, dengesizlik bedeli.
- **Denge bacası:** türbin kapanınca tünelde ve bacada suyun salınımı, gereken baca çapı ve yüksekliği; borudaki basınç dalgasının hareketli çizimi. [Kurallar](docs/kararlar/0023-denge-bacasi.md)
- **Gövde hesabı:** beton ağırlık barajın kayma ve devrilme dengesi, dolgunun şevi, dalga ve hava payı ([0025](docs/kararlar/0025-govde-ve-karlilik.md)).
- **SCADA:** göl kotu, akış, güç ve çalışan üniteyi Modbus TCP cihazından veya CSV dosyasından okur, gün içi plana yazar. Komut göndermez ([0026](docs/kararlar/0026-scada.md)).
- **Tahmin karnesi ve 15 dakikalık program:** fiyat tahmini geçmiş günlerde ne kadar tuttu, üniteler hangi çeyrekte kaç MW yüklenecek ([0024](docs/kararlar/0024-ceyrek-ve-karne.md)).
- **Göl kotları:** her ay gölün kalması gereken en düşük ve en yüksek kot, gelen ve giden debiyle kotun gidişi, kuyruksuyu, su alma ağzı ve kret kotu. [Kurallar](docs/kararlar/0021-kotlar-ve-kural-egrisi.md)
- **Suyun değeri:** yağış belirsizken gölde saklanan suyun değeri ve bu haftanın kararı. [Kurallar](docs/kararlar/0022-suyun-degeri.md)
- **Yere göre baraj:** haritada seçilen arazi için yükseklik, göl hacmi, güç ve gövde tipi önerisi.
- **Bakım zamanı:** üniteyi durdurmanın en az kaybettirdiği hafta. [Kurallar](docs/kararlar/0019-isletme-masasi.md)
- **Fizibilite raporu:** "Yeni santral" yolunda Rapor düğmesi, yazdırılabilir tek dosya yazar.
- **Üretim planı:** üç hava modeli, 30 günlük akarsu tahmini ve PTF tahminiyle günlük, haftalık, aylık plan. Her saat için "Neden bu karar?" yazar. [Kurallar](docs/kararlar/0009-isletme-takvimi.md), [değişken düşü](docs/kararlar/0010-degisken-dusu.md)
- **Optimizasyon:** 15, 20, 30 veya 60 dakikalık adımlarla, istenen saatten başlayan ünite planı; kaydedilen ünite kuralları, arıza
  saatleri, koruyucu, dengeli ve agresif türler; gün gün ve saat saat PTF, debi, üretim, gelir. [Kurallar](docs/kararlar/0057-optimizasyon.md)
- **Saatlik yağış:** bir haftanın saat saat yağışı ve gelen suyu, yağmurun gecikmesi. [Kurallar](docs/kararlar/0056-saatlik-yagis-ve-akis.md)
- **Taşkın denemesi:** büyük yağmurda gölün ne kadar yükseldiğini ve yeterli savak genişliğini bulur. Gölün
  kaç yılda çamurla dolacağını gösterir. [Kurallar](docs/kararlar/0011-piyasa-fikirleri.md)
- **Kurak yıl riski:** 1991'den bu yana yağışla her yılın üretimi, P90 ve 5.000 denemede zarar olasılığı.
- **PTF tahmini:** geçmiş fiyat, tatiller, mevsim, gaz, talep, su ve kurdan saatlik tahmin; olasılık aralığı,
  "ya şöyle olursa" denemesi ve geçmişte ne kadar yanıldığı. [Yöntem](docs/kararlar/0006-fiyat-tahmini.md), [son sürüm](docs/kararlar/0055-ptf-tahmini.md), [7 günlük veri](docs/kararlar/0063-yedi-gunluk-ptf-verisi.md)
- **Haftalık piyasa planı:** gelecek 7 günün saatlik PTF tahmini, saat saat eminliği ve bu fiyatlarla haftalık üretim
  planı aynı ekranda; aynı akarsudaki santraller birlikte planlanır. [Kurallar](docs/kararlar/0058-haftalik-piyasa.md),
  [ortak plan](docs/kararlar/0062-ortak-haftalik-plan.md)
- **Haftalık karne:** yapılan plan saklanır, hafta bitince gerçek fiyatla karşılaştırılır; tahmin yüzünden kaçan gelir
  yazılır. Bugün ekranı günün planını ve bekleyen işleri gösterir. [Kurallar](docs/kararlar/0060-haftalik-karne.md)
- **Boru ve tünel önerisi:** borunun gideri ile kaybolan elektriğin değerini dengeleyen çap; yan yana boru ve tünel
  seçenekleri. [Kurallar](docs/kararlar/0061-proje-kurma-ve-boru.md)
- **Türbin ve üniteler:** tip, verim eğrisi, boru kaybı, en az çalışma ve duruş süresi. [Kurallar](docs/kararlar/0005-makine.md)

Kaynak koddan açmak için, aşağıdaki kurulumdan sonra: `uv run hesplan ac`

## Komut satırı: kurulum ve ilk çalıştırma

1. [uv](https://docs.astral.sh/uv/getting-started/installation/) kurun.
2. Bu sayfada **Code > Download ZIP** ile dosyaları indirip klasöre çıkarın.
3. O klasörde bir terminal açıp şunu yazın:

```
uv run hesplan ornekler/tek_santral.json
```

Rapor `sonuclar/tek_santral/rapor.html` dosyasına yazılır, tarayıcıda açılır. Aynı klasördeki
`plan.csv` Türkçe Excel'de açılır; `run.json` çalışmanın sürüm ve girdi kaydıdır.

## Kendi senaryonuz

`ornekler/tek_santral.json` ve `tek_santral.csv` dosyalarını kopyalayıp değiştirin.

| Alan | Anlamı |
| --- | --- |
| `net_dusu_m`, `verim` | Net düşü (m) ve toplam verim (0-1) |
| `turbin_maks_m3s` | En büyük türbin debisi |
| `savak_maks_m3s` | Savak kapasitesi, isteğe bağlı |
| `can_suyu_yolu` | `baypas` veya `turbin` |
| `min_hm3`, `maks_hm3`, `baslangic_hm3` | Rezervuar hacimleri |
| `son_min_hm3` | Dönem sonunda istenen en az hacim; yazılmazsa başlangıç hacmi |
| `adim_saat` | Adım süresi, örneğin 1 veya 0.25 |

CSV sütunları: `zaman`, `giris_m3s`, `can_suyu_m3s`, `fiyat_tl_mwh`. Türkçe Excel'in noktalı virgüllü,
ondalık virgüllü CSV dosyası da okunur.

## Kaskat: aynı akarsudaki santraller

```
uv run hesplan kaskat ornekler/kaskat.json
```

Üst santralin bıraktığı suyun alttakine gecikmeyle ulaşmasını hesaba katar ve bütün santralleri birlikte
planlar. Rapor, bunu her santrali ayrı planlamayla karşılaştırır. Kaskat dosyası santralleri yukarıdan
aşağıya sıralar; her santral yukarıdaki senaryo biçimindedir ve alttakinin `giris_m3s` sütunu yalnız ara
havzadan gelen sudur.

| Alan | Anlamı |
| --- | --- |
| `senaryo_dosyasi` | Santralin senaryo dosyası |
| `ulasim_saat` | Suyun üst santralden buraya ulaşma süresi, adım süresinin katı |
| `gecmis_birakilan_m3s` | Dönem başlamadan önceki `ulasim_saat` içinde üstten bırakılan debi: tek sayı veya en eskiden yeniye liste |

Birden çok kolun birleştiği akarsular uygulamadaki Santral ağı ekranında kurulur ("İki kolu birleşen dört santral"
örneği); komut satırı tek kol okur.

Kaskatın ekonomik analizi için `uv run hesplan ekonomi ornekler/kaskat_yatirim.json` çalıştırın.

## Ekonomik analiz

```
uv run hesplan ekonomi ornekler/yatirim.json
```

Yatırım, gider ve vergi girdilerinden NPV, IRR, LCOE, geri ödeme süresi ve duyarlılık hesaplar. Rapor
`sonuclar/yatirim/ekonomi.html` dosyasına yazılır.

| Alan | Anlamı |
| --- | --- |
| `yatirim_tl` | Yatırım yıllarına göre tutarlar, örneğin `[800000000, 1000000000]` |
| `omur_yil`, `iskonto_orani` | İşletme süresi ve reel iskonto oranı (yüzde 8 için `0.08`) |
| `sabit_gider_tl_yil`, `degisken_gider_tl_mwh` | İşletme giderleri; değişken gider isteğe bağlı |
| `vergi_orani`, `amortisman_yil`, `zarar_devir_yil` | Vergi girdileri, isteğe bağlı |
| `yenileme_tl`, `hurda_tl` | `[[20, 250000000]]` 20. işletme yılındaki yenileme demektir; isteğe bağlı |
| `uretim` | Yıllık `senaryo_dosyasi` veya `kaskat_dosyasi` ile `gelir_gerceklesme_orani`, ya da `yillik_enerji_mwh` ile `ortalama_fiyat_tl_mwh` |

Saatlik plan fiyatı önceden bildiği için geliri bir üst sınırdır. `gelir_gerceklesme_orani`, bunun ne
kadarına ulaşılacağına dair sizin varsayımınızdır.

## Belgeler

- [Hesap kuralları ve sınırlamalar](docs/kararlar/0001-hesap-kurallari.md)
- [Ekonomik analiz kuralları](docs/kararlar/0002-ekonomik-analiz.md)
- [Kaskat kuralları](docs/kararlar/0003-kaskat.md)
- [Uygulama kararları](docs/kararlar/0004-uygulama.md)
- [Türbin ve ünite kuralları](docs/kararlar/0005-makine.md)
- [Fiyat tahmini](docs/kararlar/0006-fiyat-tahmini.md)
- [Harita ve akış tahmini](docs/kararlar/0007-harita.md)
- [Eksik değerlerin hesabı ve tahmini](docs/kararlar/0036-eksik-deger-onerileri.md)
- [Adım adım veri girişi ve tek Çalıştır düğmesi](docs/kararlar/0037-adim-adim-veri-girisi.md)
- [Kolları birleşen akarsular ve santral ağı](docs/kararlar/0039-havza-agi.md)
- [Taşkın ve kurak günleri olan günlük akış](docs/kararlar/0040-gunluk-akis.md)
- [Yağmur ve kar modeli](docs/kararlar/0041-yagmur-ve-kar.md)
- [Ölçümü olmayan yerde gelen debi](docs/kararlar/0042-gelen-debi.md)
- [Baraj kurulunca oluşan göl, dolma süresi ve buharlaşma](docs/kararlar/0043-gol.md)
- [Proje geçmişi ve yedek](docs/kararlar/0044-gecmis-ve-yedek.md)
- [Yol haritası](docs/yol-haritasi.md)

## Geliştirme

```
uv run pytest
uv run ruff check .
```

Benzer programlarla karşılaştırma: [0014](docs/kararlar/0014-rakipler.md)
