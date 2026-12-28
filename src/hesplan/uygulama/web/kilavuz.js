// Uygulama içi kılavuz: ekranlar, hesap yöntemleri, formüller, terimler ve veri kaynakları. İnternet gerekmez.
// Yöntemlerin tam kuralları docs/kararlar içindedir; burada kullanıcıya gereken özet durur.
import { adlar, aralikYazisi, bilgisi } from "./alanbilgi.js";
import { EKRANLAR } from "./baslangic.js";
import { baslik, not } from "./ekranlar.js";
import { h } from "./grafik.js";
import { simge } from "./formul.js";
import { AGAC, grupEkranlari } from "./kabuk.js";

let u, acik = { bolum: "basla", madde: null }, arama = "";
export const bagla = (uygulama) => { u = uygulama; };

const ADIMLAR = [
  ["Çalışma türünü seçin", "Yeni bir yer araştırıyorsanız \"Yeni HES kur\", çalışan bir santraliniz varsa \"Santrali işlet\" yolunu açın. Hazır şablonlar da bir başlangıç modeli kurar."],
  ["Temel bilgileri yazın", "Güç, türbin debisi veya ortalama akıştan biri yeter. Boş bıraktıklarınızı uygulama hesaplar ve tahmin olarak işaretler. Yeri haritadan da seçebilirsiniz."],
  ["Ekranları sırayla kontrol edin", "Alttaki Sonraki düğmesi veri ekranlarını sırayla açar. Kutuların yanındaki ? işareti değerin ne olduğunu ve alışılmış aralığını söyler."],
  ["Modeli denetleyin", "Model denetimi ekranı hatalı, eksik ve birbirini tutmayan değerleri listeler. Hata kalmayınca hesaba geçin."],
  ["Gerçek fiyatı ve suyu alın", "Piyasa fiyatları ekranında EPİAŞ hesabınızla bağlanın veya listeyi yapıştırın. Ölçülmüş akışınız varsa Dosya menüsündeki Excel veya CSV'den veri al komutuyla yükleyin."],
  ["Hesabı çalıştırın", "F5 seçili hesabı başlatır. Yeni HES için kârlılık, çalışan santral için günlük, haftalık veya aylık plan seçilir."],
  ["Sonucu inceleyin", "Sonuç grafikleri ekranında serileri siz seçersiniz. Çalıştırma geçmişi ve senaryolar, değişikliklerin sonucu nasıl etkilediğini gösterir."],
  ["Raporu yazın", "Ctrl+P ile bölümleri seçip PDF ve Excel raporu alın."],
];
// Her ekran: [ne işe yarar, nasıl okunur veya kullanılır]
const E = {
  genel: ["Santralin son hâlinin tek sayfalık özeti.", "Verilerin durumu tablosunda eksik ve tahmin olan değerleri görür, satırdaki düğmeyle ekranına gidersiniz."],
  temel: ["Güç, düşü, debi, akış ve göl gibi ana değerlerin toplu girişi.", "Yazdığınız değer bütün ekranlara geçer. Etiket, değerin sizin mi yoksa hesabın mı olduğunu gösterir."],
  harita: ["Baraj yeri seçme, yağış alanını ve gölü arazi verisinden bulma.", "Yakınlaşıp akarsuya basın, baraj yüksekliğini ayarlayın, modele aktarın. Katmanları sağ üstten açıp kapatın."],
  ag: ["Aynı akarsudaki santrallerin birbirine bağlanması.", "Üstteki santralin bıraktığı su, ulaşım süresi kadar sonra alttakine varır. Santraller arasında sürükleyerek kol çizilir."],
  denetci: ["Bütün girdilerin hata, eksik ve çelişki denetimi.", "Hata hesabı bozar, uyarı sonucu etkileyebilir, bilgi yalnız öneridir."],
  gecmis: ["Projenin eski kayıtları ve bütün projelerin yedeği.", "Eski kaydı açmak bugünkü projeyi silmez."],
  ayarlar: ["Hesabın bütün ayrıntı ayarları tek ekranda.", "Boş bırakılan ayar, yanında yazan varsayılanla hesaplanır."],
  kilavuz: ["Bu sayfa.", "F1, açık olan ekranın açıklamasını getirir."],
  hidroloji: ["Yılın aylarına göre gelen su ve can suyu.", "Ölçülmüş aylık veya günlük akış varsa mutlaka onu kullanın; tahminin yanılması bütün sonuca yansır."],
  fiyatriski: ["Fiyat tahmini tutmazsa planın geliri ne olur, hangi saatlerin satışı sağlam?", "Sağlam saatler fiyat değişse de en iyi planda kalır. Fiyata bağlı ve yedek saatleri en düşük fiyat yazarak teklif edin."],
  mevsim: ["Gelecek altı ayda gelecek su, 30 günlük dönemlerle.", "Beceri sıfıra yakınsa o dönemde tahmin mevsim normalinden iyi değildir; plana normal yazılır. Aralık onda sekiz olasılıktır."],
  yagmur: ["Önümüzdeki günlerde yağmur ve eriyen karla gelecek su.", "Orta çizgi beklenen değer, bant belirsizliktir. İlk 16 gün hava tahminine, sonrası geçmiş yıllara dayanır."],
  yagisakis: ["Kendi günlük yağış ve debi ölçümünüzle yağış-akış modelini ayarlama.", "Sınama dönemindeki KGE 1'e ne kadar yakınsa model o kadar iyidir; 0,5'in altı zayıftır."],
  suozellik: ["Suyun sıcaklığı, taşıdığı kum ve buzun türbine etkisi.", "Aşınma ve kavitasyon hesabı bakım aralığını düşünmek içindir."],
  baraj: ["Gövdenin ölçüleri, gölün hacmi ve seviyesi.", "Yükseklik değişince göl hacmi ve düşü birlikte değişir. Elinizde kot-hacim eğrisi varsa Excel'den alın."],
  suyolu: ["Cebri boruda kaybolan düşü ve su darbesi.", "Çap büyüdükçe kayıp azalır, maliyet artar. En kârlı çap En kârlı boyut ekranındadır."],
  turbin: ["Türbin tipi, ünite sayısı, verim eğrisi ve çalıştırma kuralları.", "Üreticinin verim eğrisi varsa Kendi eğrim seçin ve tabloya yapıştırın."],
  turbinsecim: ["Düşü ve debiye uygun türbin tipleri, yıllık üretimleri ve seçili türbinin verim tepesi.", "Önerilen seçenek üretime göredir. Fiyatı ve teslim süresini üreticiden alıp Kârlılık ekranında deneyin."],
  sebeke: ["Santralin bağlandığı hat ve iletim kaybı.", "Uzun hat ve düşük gerilim kaybı büyütür."],
  kotlar: ["Yıl içinde gölün tutulacağı en az ve en çok kotlar (kural eğrisi).", "Gölü bugünkü kotla ve gelen suyla karşılaştırıp kaç gün sonra nereye varacağını da gösterir."],
  govde: ["Beton veya dolgu gövdenin kayma, devrilme ve gerilme denetimi.", "Güvenlik katsayısı sınırın altındaysa tabanı genişletin veya zemin değerlerini denetleyin. Ön kontroldür, proje yerine geçmez."],
  taskin: ["Q100 ve Q1000 gibi taşkınların gölden ve savaktan geçişi; taşkın yağıştan veya ölçülmüş yıllık en büyük debilerden bulunur.", "Su seviyesi baraj tepesini aşmamalı, hava payı kalmalıdır."],
  denge: ["Uzun tünelli santralde denge bacasının su salınımı.", "Salınım sönmeli; baca çapı Thoma sınırının altına inmemelidir."],
  turbinici: ["Türbinin iç ölçüleri, hız üçgeni ve kavitasyon.", "Emme yüksekliği izin verilenden büyükse türbin daha aşağıya konmalıdır."],
  dinamik: ["Yük birden değişince devir, basınç ve frekansın saniyelik davranışı.", "Devir artışı ve basınç birlikte sınırların altında kalmalıdır; biri düzelirken öbürü bozulur."],
  piyasa: ["Gelecek 7 günün saatlik PTF tahmini, ne kadar emin olunduğu ve bu fiyatlarla haftalık üretim planı. Altında gerçekleşen PTF, GİP ve SMF.", "Yeşil saate daha çok, turuncu saate daha az güvenin. Gerçek fiyat yoksa hesaplar örnek fiyatla yapılır ve sonuçta bu yazar."],
  ptf: ["Gelecek 7 günün saatlik PTF tahmini tablosu; altında başka süreler, yöntemin sınavı ve ayarlar.", "Yöntem, geçmişte en az yanılan olarak kendiliğinden seçilir. Hata payı yanında yazar."],
  karne: ["Haftalık planın ve fiyat tahmininin gerçekleşen fiyatla karşılaştırılması.", "Kaçan gelir, fiyat önceden bilinseydi alınacak gelirle planınızın geliri arasındaki farktır. Ortalama hata büyüyorsa fiyat geçmişini yenileyin."],
  teklif: ["Ertesi gün için saatlik satış teklifi.", "Fiyat-miktar basamakları suyun değerinden çıkar."],
  gip: ["Gün içi piyasasında kalan suyla yapılabilecek alış ve satış.", "Makas ve ücret düşüldükten sonra kazanç kalıyorsa işlem önerilir."],
  takip: ["Planlanan ile gerçekleşen üretimin ve paranın karşılaştırılması.", "Dengesizlik bedelini gün gün gösterir."],
  fizibilite: ["Yeni santralin yıllık üretimi, yatırımı ve kârlılığı.", "NPV sıfırdan büyükse yatırım istenen kazancı sağlar. Karar, akış, fiyat ve yatırım kötüye gidince de sınanır."],
  tasarim: ["Türbin debisi ve boru çapını tarayıp en kârlı boyutu bulma.", "Eğrinin tepesi genellikle yayvandır; tepeye yakın küçük boyut daha az risklidir."],
  izin: ["Lisans, ÇED, su kullanım hakkı ve diğer izinlerin takibi.", "Liste yol göstericidir, hukuki görüş değildir."],
  finans: ["Kredi, YEKDEM, vergi ve kesintilerle yıllık nakit akışı.", "Borç karşılama oranı bankanın istediği değerin altına inmemelidir."],
  ekonomi: ["Saatlik model sonucuna dayanan ayrıntılı yatırım hesabı.", "Dönem geliri yıla ölçeklendiği için dönemin yılı temsil etmesi gerekir."],
  takvim: ["Saat saat üretim planı: hangi saatte ne kadar üretilmeli.", "Süre, zaman adımı ve ünite kuralları üstteki satırdan seçilir. Gün kutusuna basınca o günün saatleri açılır. Neden satırı, seçilen saatin kararını açıklar."],
  optimizasyon: ["Üretim planı ekranının ünite kuralları açık hâli. Şu andan başlayarak hangi ünitenin saat kaçta çalışıp duracağı; 15, 20, 30 veya 60 dakikalık adımlarla.", "Ünite kurallarını bir kez yazın, arızalı üniteyi işaretleyin, koruyucu, dengeli veya agresif türü seçip En iyi planı bul düğmesine basın."],
  grafikler: ["Plan sonuçlarının seçtiğiniz serilerle iki eksende çizimi.", "Sürükleyerek dönem seçin; imleç altındaki değerler Okuma tablosuna yazılır."],
  gunici: ["Şu andaki göl, ünite ve akışla günün kalanının yeniden planlanması.", "Gerçekleşen değer plandan saptıkça yeniden çalıştırın."],
  sudegeri: ["Göldeki bir metreküp suyun gelecekte kazandıracağı para.", "Fiyat bu değerin üstündeyse üretin, altındaysa bekletin."],
  veri: ["Saatlik modelin fiyat, akış ve can suyu serileri.", "Seriler Excel'den alınabilir veya tabloya yapıştırılabilir."],
  sonuc: ["Saatlik modelin çözümü ve kısıtları.", "Sağ paneldeki Formüller sekmesi, seçili saatin sayılarını formüllerde gösterir."],
  senaryolar: ["Aynı projenin farklı varsayımlarla kopyaları.", "Kopyada yapılan değişiklik öbür senaryolara geçmez."],
  kiyas: ["Senaryo sonuçlarının yan yana karşılaştırması.", "Dönemi veya fiyatı farklı sonuçlar doğrudan karşılaştırılmaz; ekran bunu uyarır."],
  tarama: ["Bir girdiyi değiştirerek sonucun duyarlılığını, rastgele denemelerle belirsizliğini bulma.", "Kasırga grafiğinde en uzun çubuk, en dikkatli ölçülmesi gereken girdidir."],
  kosular: ["Biten hesapların listesi.", "İki satır seçip girdi ve sonuç farkını görebilir, eski girdilere dönebilirsiniz."],
  bugun: ["Günün ve yarının planı, bekleyen işler tek sayfada.", "Yalnız gösterir. Yapılacaklar listesindeki düğme ilgili ekranı açar."],
  bakim: ["Ünite bakımının en az gelir kaybettiren tarihi.", "Fiyatın düşük, suyun az olduğu günler önerilir."],
  scada: ["Santralin göl, güç ve debi ölçümlerini yalnız okuma.", "Uygulama hiçbir zaman komut göndermez."],
};
const YONTEM = [
  ["Gelen su, ölçüm yoksa", ["Haritadan seçilen noktaya akan arazi (yağış alanı) yükseklik verisinden bulunur.", "Yıllık akış, DSİ'nin 25 havza için yayımladığı ortalama ile yerin yağış ve sıcaklığından bulunan akışın birleşimidir. Türkiye dışındaki pay yalnız yağış ve sıcaklıktan hesaplanır.", "Aylara dağılım yağış, kar birikmesi, erime ve toprağın tuttuğu suyla bulunur.", "Yayımlanmış ölçümü olan istasyonlarda sınandı; ölçümlerin çoğu hesabın 0,4 ile 1,6 katı arasındaydı. Yatırım kararı için akım ölçümü şarttır."], "0045-debi-dogrulama.md"],
  ["Fiyat riski", ["Fiyat tahmininin geçmiş denemelerdeki saatlik hataları bugünkü tahmine eklenir; her biri olası bir fiyat yoludur.", "Bugünkü plan bütün yollarda satılır. Bazı yollar için plan, o fiyat baştan bilinseydi diye yeniden çözülür.", "İki gelirin farkı, fiyatı bilmemenin bedelidir."], "0054-fiyat-riski.md"],
  ["Mevsim su tahmini", ["Akarsuyun son 7, 30 ve 90 gündeki debisi, uzun kayıtta aynı günlerle karşılaştırılır.", "Her 30 günlük dönem için logaritmalar üzerinde ridge regresyonu kurulur.", "Yöntem, her yıl yalnız önceki yıllardan öğrenilerek denenir. Mevsim normalinden iyi çıkmayan dönemde normal kullanılır."], "0053-mevsim-tahmini.md"],
  ["Yağmur ve kardan günlük su", ["Geçmiş 12 yılın günlük yağış ve sıcaklığı (NASA POWER) ile gelecek 16 günün üç hava tahmini (ECMWF, GFS, ICON) alınır.", "Havza dört yükseklik kuşağına bölünür. Soğuk kuşakta yağış kar olarak birikir, ısınınca erir.", "Yağmur ve erime, GR4J toprak ve yeraltı suyu modelinden geçer.", "Sonuç, mevsim normalinin üstüne eklenen sapmadır; belirsizliği birlikte verilir."], "0041-yagmur-ve-kar.md"],
  ["PTF tahmini", ["Geçmiş fiyat, hafta günü, tatil ve mevsimden yedi ayrı yöntemle tahmin yapılır.", "Her yöntem geçmişteki günlerde, yalnız o günden önceki veriyle denenir. Ortalama mutlak hatası en küçük olan kullanılır.", "62 günden uzun dönemde saatlik tahmin anlamsızdır; mevsim ortalaması alınır.", "Alt ve üst sınır, denemelerdeki hataların %10 ve %90 değerleridir."], "0006-fiyat-tahmini.md"],
  ["Üretim planı", ["Her saatin debisi ve çalışan ünite sayısı karar değişkenidir. Amaç, gelirden açma giderini çıkarınca kalan parayı en büyük yapmaktır.", "Göl hacmi, türbin ve ünite sınırları, en az çalışma ve bekleme süresi, can suyu ve dönem sonu suyu kısıttır.", "Problem karışık tamsayılı doğrusal programlama ile HiGHS çözücüsünde çözülür. Göl seviyesi düşüyü değiştirdiği için çözüm yinelenir.", "Sonuç, düz işletmeyle ve bağımsız benzetimle denetlenir."], "0009-isletme-takvimi.md"],
  ["Kârlılık", ["Aylık akıştan kurak, normal ve sulu yılların günlük serileri kurulur, yıl üç saatlik adımlarla planlanır.", "Plan fiyatı ve suyu önceden bildiği için gelir bir oranla azaltılır.", "Yatırım; gövde hacmi, boru ağırlığı, güç ve hat uzunluğundan birim fiyatlarla bulunur. Birim fiyatlar varsayımdır, teklif aldıkça değiştirin.", "Nakit akışı istenen kazanç oranıyla bugüne indirgenir (NPV)."], "0008-fizibilite.md"],
  ["Boru kaybı ve su darbesi", ["Sürtünme katsayısı Colebrook-White denkleminden çözülür; dirsek, vana ve ağız kaybı eklenir.", "Ani kapanma, suyun ve borunun esnekliğini hesaba katan karakteristikler yöntemiyle benzetilir.", "Yaklaşık en büyük basınç artışı dalga hızı x hız değişimi / g'dir (Joukowsky)."], "0012-su-yolu.md"],
  ["Türbin seçimi", ["Her tip için düşü aralığı, özgül hız sınırı ve yapılabilir çark çapı denetlenir; devir 50 Hz'e uyan en yakın hızdır.", "Gelen suyun sıralanmış eğrisi boyunca her debide kaç ünitenin çalışacağı seçilip yıllık üretim toplanır.", "Düşü tasarımdan ayrılınca en verimli debi düşünün kareköküyle kayar, tepe verim de alçalır. Alçalma payı yayımlanmış sınır değerlerine göre ayarlanmış bir yaklaşımdır."], "0051-turbin-secimi.md"],
  ["Taşkın", ["Yağışın akışa geçen kısmı eğri numarası (CN) ile bulunur, birim hidrografla zamana yayılır.", "Yıllık en büyük debiler varsa dört olasılık dağılımı uydurulur; %90 aralık kaydın kısalığından gelen belirsizliği gösterir.", "Göl ve savak adım adım benzetilir: giren su, savaktan çıkan ve gölde biriken sudur. Kapaklı savakta kapaklar, göl dolu seviyede kalacak kadar açılır."], "0052-taskin-gecisi.md"],
  ["Gövde hesabı", ["Su, kaldırma, çamur, deprem ve ağırlık kuvvetleri taban üzerinde toplanır.", "Kayma ve devrilme güvenliği ile taban gerilmeleri sınırlarla karşılaştırılır."], "0025-govde-ve-karlilik.md"],
];
const TERIM = [
  ["Ambalman", "Yük birden giderse türbinin çıkabileceği en yüksek devir."], ["Brüt düşü", "Göl yüzeyi ile kuyruksuyu arasındaki yükseklik farkı; kayıplar düşülmemiştir."], ["Can suyu", "Dere yatağında yaşamın sürmesi için her zaman bırakılan su."], ["Cebri boru", "Suyu basınçla türbine indiren boru."],
  ["Debi", "Bir saniyede geçen su, m³/s."], ["Debi süreklilik eğrisi", "Akışın yılın yüzde kaçında hangi değerin üstünde olduğunu gösteren eğri."], ["Denge bacası", "Uzun tünelde ani basınç değişimini sönümleyen dikey su sütunu."], ["Dengesizlik", "Bildirilen üretim ile gerçekleşen arasındaki fark; bedeli vardır."], ["Dolusavak", "Göl dolunca fazla suyun geçtiği yapı."],
  ["Dönem", "Planın kapsadığı gün sayısı: 1, 3, 7 veya 30 gün."], ["Dönem sonunda en az", "Plan bittiğinde gölde kalması istenen su. Yarının suyunu bugün harcamamak içindir."], ["GİP", "Gün içi piyasası: aynı gün içinde alış ve satış."], ["GÖP", "Gün öncesi piyasası: ertesi günün elektriğinin satıldığı piyasa."], ["IRR", "Yatırımın yıllık iç verim oranı. İstenen kazançtan büyükse yatırım anlamlıdır."],
  ["Kapasite faktörü", "Yıllık üretimin, santral hep tam güçte çalışsaydı üreteceğine oranı."], ["Kavitasyon", "Düşük basınçta oluşan buhar kabarcıklarının çarkı aşındırması."], ["Kural eğrisi", "Yılın her günü için gölün tutulacağı en az ve en çok kot."], ["Kuyruksuyu", "Türbinden çıkan suyun aktığı yatak; yükselirse düşü azalır."], ["LCOE", "Üretilen her MWh'nin ömür boyu ortalama maliyeti."],
  ["Net düşü", "Brüt düşüden boru kaybı ve kuyruksuyu yükselmesi çıkınca kalan."], ["NPV", "Gelecekteki bütün para akışının bugünkü değeri. Sıfırdan büyükse istenen kazanç sağlanır."], ["PTF", "Piyasa takas fiyatı: gün öncesi piyasasında o saatin elektrik fiyatı."], ["SMF", "Sistem marjinal fiyatı: dengeleme piyasasında oluşan fiyat."], ["Su darbesi", "Vana hızlı kapanınca boruda oluşan basınç dalgası."], ["Suyun değeri", "Göldeki suyun gelecekte kazandıracağı para. Bugün üretmek ile beklemek arasındaki karar bununla verilir."],
  ["Q100, Q1000", "Ortalama 100 ve 1000 yılda bir görülen taşkın debisi."], ["Ünite", "Bir türbin ve ona bağlı jeneratör."], ["YEKDEM", "Yenilenebilir santrale belirli süre sabit fiyat ödeyen destek."],
];
const KAYNAK = [
  ["Yükseklik", "AWS Terrain Tiles (Copernicus, SRTM ve ulusal veriler)", "Harita, yağış alanı, göl"], ["Uzun yıllar yağış ve sıcaklık", "NASA POWER", "Gelen su, yağmur ve kar"], ["Hava tahmini", "Open-Meteo (ECMWF, GFS, ICON)", "Önümüzdeki 16 gün"], ["Akarsu modeli", "GloFAS, Open-Meteo üzerinden", "Karşılaştırma ve günlük oynama"],
  ["Havza akışları", "DSİ, Türkiye Çevre Durum Raporu", "Yıllık akış"], ["Barajlar, hatlar, akarsular", "OpenStreetMap ve Overture Maps (ODbL)", "Harita"], ["PTF", "EPİAŞ Şeffaflık Platformu, sizin hesabınızla", "Fiyat ve tahmin"], ["Döviz kuru", "TCMB satış kuru, elle yazılır", "Yatırım"],
];

const ekranSirasi = () => AGAC.flatMap((g) => grupEkranlari(g).map((e) => [g.ad, e]));
const sade = (x) => x.toLocaleLowerCase("tr");
function bolumler() {
  const madde = (ad, metin, icerik, id = ad) => ({ ad, metin, icerik, id });
  return {
    basla: ["Başlarken", ADIMLAR.map(([ad, x], i) => madde(`${i + 1}. ${ad}`, x, () => h("p", {}, x)))],
    ekran: ["Ekranlar", ekranSirasi().map(([grup, e]) => madde(EKRANLAR[e], `${grup} ${E[e].join(" ")}`, () => [h("p", {}, E[e][0]), h("p", {}, E[e][1]), e !== "kilavuz" && h("button", { onclick: () => u.git(e) }, "Ekranı aç")], e))],
    yontem: ["Hesap nasıl yapılır?", YONTEM.map(([ad, l, belge]) => madde(ad, l.join(" "), () => [h("ol", {}, l.map((x) => h("li", {}, x))), h("small", {}, `Tam kurallar ve sınamalar: docs/kararlar/${belge}`)]))],
    formul: ["Formüller", u.acilis().formuller.map((k) => madde(k.ad, `${k.denklem} ${k.kaynak} ${k.degiskenler.map((d) => d[1]).join(" ")}`, () => [h("code", { class: "denklem" }, simge(k.denklem)),
      h("table", {}, h("tbody", {}, [k.sonuc, ...k.degiskenler].map(([s, ad, birim]) => h("tr", {}, h("td", { class: "yazi" }, simge(s)), h("td", { class: "yazi" }, ad), h("td", { class: "yazi" }, birim))))), h("p", {}, k.gecerlilik), h("small", {}, `Kaynak: ${k.kaynak}. Uygulama kodu: ${k.islevler.join(", ")}`)], k.kimlik))],
    girdi: ["Girdiler ve aralıkları", adlar().map((ad) => { const b = bilgisi(ad, "hm³"); return madde(ad, `${b.ne} ${b.dayanak}`, () => [h("p", {}, b.ne), b.aralik && h("p", {}, `Alışılmış aralık: ${aralikYazisi(b.aralik, "")} (kutudaki birimle)`), h("small", {}, `Dayanak: ${b.dayanak}.`)]); })],
    terim: ["Terimler", TERIM.map(([ad, x]) => madde(ad, x, () => h("p", {}, x)))],
    kaynak: ["Veri kaynakları", KAYNAK.map(([ad, kim, nerede]) => madde(ad, `${kim} ${nerede}`, () => [h("p", {}, kim), h("p", { class: "not" }, `Kullanıldığı yer: ${nerede}`)]))],
  };
}
export function ekranYardimi(ekran) { arama = ""; acik = { bolum: E[ekran] ? "ekran" : "basla", madde: E[ekran] ? ekran : null }; u.git("kilavuz"); }
export const eksikEkranlar = () => ekranSirasi().map(([, e]) => e).filter((e) => !E[e]);

export function ekran() {
  const B = bolumler(), govde = h("div", { class: "kilavuz-govde" }), liste = h("nav", { class: "kilavuz-liste", "aria-label": "Kılavuz bölümleri" });
  const kutu = h("input", { type: "search", placeholder: "Kılavuzda ara", "aria-label": "Kılavuzda ara", value: arama, oninput: () => { arama = kutu.value.trim(); ciz(); } });
  const madde = (m, tek) => h("details", { class: "kilavuz-madde", "data-madde": m.id, open: tek || acik.madde === m.id || ["basla", "kaynak"].includes(acik.bolum) }, h("summary", {}, m.ad), m.icerik());
  function ciz() {
    liste.replaceChildren(...Object.entries(B).map(([k, [ad, l]]) => h("button", { "aria-current": !arama && acik.bolum === k ? "page" : null, onclick: () => { arama = kutu.value = ""; acik = { bolum: k, madde: null }; ciz(); } }, h("span", {}, ad), h("small", {}, String(l.length)))));
    if (arama) {
      const kelimeler = sade(arama).split(/\s+/), bulunan = Object.values(B).map(([ad, l]) => [ad, l.filter((m) => kelimeler.every((k) => sade(`${m.ad} ${m.metin}`).includes(k)))]).filter(([, l]) => l.length);
      const n = bulunan.reduce((a, [, l]) => a + l.length, 0);
      return govde.replaceChildren(not(n ? `${n} sonuç` : "Sonuç yok. Daha kısa bir kelime deneyin."), ...bulunan.flatMap(([ad, l]) => [h("h2", {}, ad), ...l.map((m) => madde(m, n <= 4))]));
    }
    const [ad, l] = B[acik.bolum];
    govde.replaceChildren(h("h2", {}, ad), ...l.map((m) => madde(m)));
    if (acik.madde) requestAnimationFrame(() => govde.querySelector(`[data-madde="${acik.madde}"]`)?.scrollIntoView({ block: "center" }));
  }
  ciz();
  return [baslik("kilavuz", "Kılavuz", kutu), h("div", { class: "kilavuz kart" }, liste, govde)];
}
