// Giriş kutularının "?" açıklamaları: ne olduğu, alışılmış aralığı ve aralığın dayanağı.
// Aralık hesabı etkilemez, yalnız uyarır. Kurallar: docs/kararlar/0049-kilavuz-ve-denetim.md
import { h, sayi } from "./grafik.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };

// Aralığın dayanağı. Ayrı bir yayına bağlanamayanlar açıkça "mühendislik kabulü" yazar.
const K = {
  esha: "ESHA, Küçük HES geliştirme kılavuzu (2004)", usace: "USACE EM 1110-2-2200, Beton ağırlık barajları", karar: (no) => `Uygulamanın karar belgesi ${no}`,
  kabul: "Yaygın mühendislik kabulü; yayımlanmış bir sınır değildir", mevzuat: "Mevzuatla değişir; güncel metni denetleyin", olcum: "Ölçümle veya üretici belgesiyle girilir",
};
// ad: [ne olduğu, alt, üst, dayanak]; aralık kutudaki birimledir, yoksa null
const A = {
  // Santral ve düşü
  "Kurulu güç": ["Bütün ünitelerin birlikte verebildiği en büyük elektrik gücü. Debi, düşü ve verimin çarpımından çıkar.", 0.1, 2500, K.kabul],
  "Düşü": ["Göl yüzeyi ile türbin çıkışı arasındaki yükseklik farkı. Güç bununla doğru orantılıdır.", 2, 1800, K.kabul],
  "Düşü (boru kaybından önce)": ["Göl yüzeyi ile türbin çıkışı arasındaki yükseklik farkı. Boru kaybı ve kuyruksuyunun yükselmesi bundan sonra düşülür.", 2, 1800, K.kabul],
  "Türbin debisi": ["Bütün türbinlerden aynı anda geçebilen en çok su. Yeni santralde çoğunlukla yıllık ortalama akışın 1,5-3 katı seçilir.", 0.05, 2000, K.kabul],
  "En büyük türbin debisi": ["Bütün türbinlerden aynı anda geçebilen en çok su. Yeni santralde çoğunlukla yıllık ortalama akışın 1,5-3 katı seçilir.", 0.05, 2000, K.kabul],
  "En yüksek verim": ["Türbin, jeneratör ve trafonun birlikte en iyi noktadaki verimi: suyun enerjisinin elektriğe dönen payı.", 75, 94, K.esha],
  "Etiket gücü (üreticinin yazdığı)": ["Jeneratör plakasındaki güç. Hesaba girmez; modelin bulduğu güçle karşılaştırılır.", null, null, K.olcum],
  "Etiket gücü": ["Bu ünitenin jeneratör plakasındaki güç.", null, null, K.olcum],
  "Ünite sayısı": ["Yan yana çalışan türbin-jeneratör takımı sayısı. Çok ünite, az suda daha verimli çalışır ama pahalıdır.", 1, 8, K.kabul],
  // Su
  "Ortalama akış": ["Akarsuyun yıl boyunca saniyede getirdiği ortalama su. Sonucu en çok bu değer değiştirir.", 0.05, 3000, K.kabul],
  "Can suyu, ortalamanın": ["Dere yatağına her zaman bırakılması gereken su. Uygulama, gelen su azsa gelenin tamamını bırakır.", 10, 30, `${K.mevzuat}. Bağlayıcı değer ÇED veya proje tanıtım dosyasındadır`],
  "Yıllık yağış": ["Bir yılda metrekareye düşen yağış. 1 mm, metrekareye 1 litredir.", 250, 2500, "Türkiye'nin kurak ve yağışlı bölgelerinin yaklaşık uçları"],
  "Akış düzeltmesi": ["Uygulamanın bulduğu akışı çarpar. Yakındaki bir ölçüm istasyonu daha az veya çok gösteriyorsa kullanın.", 50, 200, K.karar("0045")],
  "Suyun ulaşım süresi": ["Üst santralden bırakılan suyun alttaki göle varması için geçen süre.", 0, 48, K.kabul],
  "Dönemden önce bırakılan": ["Hesap başlamadan üst santralden bırakılmış, hâlâ yolda olan su.", null, null, K.olcum],
  "Kurak yıl, ortalamanın": ["Kurak bir yılda gelen suyun ortalama yıla oranı.", 40, 85, K.karar("0021")],
  "Sulu yıl, ortalamanın": ["Bol yağışlı bir yılda gelen suyun ortalama yıla oranı.", 115, 180, K.karar("0021")],
  "Kurak döneme saklama payı": ["Kurak aylarda gerekecek suyun ne kadarının önceden gölde tutulacağı.", 50, 100, K.karar("0021")],
  "Gelen suyun belirsizliği": ["Gerçek akışın yazdığınız ortalamadan ne kadar sapabileceği (standart sapma).", 10, 40, K.kabul],
  "Akış tahmin hatası": ["Önümüzdeki günlerin akış tahmininde beklenen hata.", 5, 40, K.kabul],
  "Akışın haftalık değişkenliği": ["Haftalık akışın kendi ortalamasından ne kadar oynadığı.", 10, 80, K.karar("0022")],
  "Bu haftanın gelecek haftaya benzerliği": ["Akış bu hafta yüksekse gelecek hafta da yüksek kalma eğilimi. %0 bağımsız, %100 aynı demektir.", 30, 95, K.karar("0022")],
  // Baraj ve göl
  "Baraj yüksekliği": ["Dere yatağından gövdenin tepesine kadar yükseklik.", 2, 250, "Türkiye'deki en yüksek baraj 275 m'dir"],
  "Tepe uzunluğu": ["Gövdenin üstünde bir yamaçtan öbürüne uzunluk. Gövde hacmini ve maliyeti belirler.", 10, 3000, K.kabul],
  "Göl hacmi (dolu)": ["Göl tam doluyken tuttuğu su. 1 hm³ bir milyon m³'tür.", 0.001, 50000, K.kabul],
  "Göl alanı (dolu)": ["Göl tam doluyken su yüzeyinin alanı.", 0.001, 900, K.kabul],
  "En az işletme seviyesi": ["Göl bu seviyenin altına indirilmez. Altındaki su türbine verilmez, çökelen çamura da yer bırakır.", 40, 85, K.kabul],
  "Santral dereden ne kadar aşağıda": ["Baraj yerindeki dere yatağı ile santralin kuyruksuyu arasındaki kot farkı. Santral baraj dibindeyse sıfırdır.", 0, 1500, K.kabul],
  "En az hacim": ["İşletmede gölün indirilebileceği en az hacim.", null, null, K.olcum],
  "En çok hacim": ["Gölün taşmadan tutabildiği hacim.", null, null, K.olcum],
  "En az göl hacmi": ["İşletmede gölün indirilebileceği en az hacim.", null, null, K.olcum],
  "Başlangıç hacmi": ["Hesabın ilk saatinde gölde bulunan su. En az ile en çok hacim arasında olmalıdır.", null, null, K.olcum],
  "Göldeki su": ["Planın ilk saatinde gölde bulunan su.", null, null, K.olcum],
  "Göl hacmi": ["Şu anda gölde bulunan su.", null, null, K.olcum],
  "Plan bitince gölde kalacak en az su": ["Boş bırakılırsa uygulama gelecek günlerin suyunu harcamayacak bir değer bulur.", null, null, K.karar("0009")],
  "Dere yatağının kotu": ["Baraj yerindeki dere yatağının denizden yüksekliği.", 0, 3000, K.olcum],
  "Şimdiki göl kotu": ["Göl yüzeyinin denizden yüksekliği.", null, null, K.olcum],
  // Boru
  "Boru çapı": ["Cebri borunun iç çapı. Büyük çap daha az kaybettirir ama daha ağır ve pahalıdır.", 0.2, 12, K.kabul],
  "Boru boyu": ["Su alma ağzından türbine kadar borunun gerçek uzunluğu.", 5, 10000, K.kabul],
  "Tam debide kayıp": ["Türbin tam açıkken boruda sürtünme ve dirseklerle kaybolan düşü.", 0, 100, "Çoğu tasarımda düşünün %2-10'u kadardır; mühendislik kabulü"],
  "Pürüzlülük": ["Boru iç yüzeyindeki pürüzlerin eşdeğer yüksekliği. Yeni çelik düşük, eski ve beton yüzey yüksektir.", 0.01, 3, K.esha],
  "Dirsek": ["Cebri borudaki dönüş sayısı.", 0, 15, K.kabul], "Vana": ["Boru üzerindeki vana sayısı.", 0, 4, K.kabul],
  "Toplam yerel kayıp katsayısı K": ["Ağız, dirsek, vana ve daralmaların hız yüküyle çarpılan toplam katsayısı.", 0.2, 5, K.esha],
  "Yerel kayıp katsayısı K": ["Ağız, dirsek, vana ve daralmaların hız yüküyle çarpılan toplam katsayısı.", 0.2, 5, K.esha],
  "Boru ağzının su altındaki derinliği": ["Su alma ağzının göl yüzeyinden derinliği. Azsa girdap oluşur, boruya hava girer.", 1, 60, K.kabul],
  "Vananın kapanma süresi": ["Türbin vanasının tam açıktan kapalıya geçme süresi. Kısa sürede kapanırsa boruda basınç yükselir (su darbesi).", 3, 60, K.kabul],
  "Vananın açılma süresi": ["Vananın kapalıdan tam açığa geçme süresi.", 3, 60, K.kabul],
  "Boru et kalınlığı": ["Çelik borunun duvar kalınlığı.", 4, 60, K.kabul],
  "Su sıcaklığı": ["Suyun yoğunluğunu ve akışkanlığını az da olsa değiştirir.", 2, 25, K.kabul],
  // Üniteler
  "En çok debi": ["Bu ünitenin geçirebildiği en çok su.", null, null, K.olcum], "En az debi": ["Ünite bu debinin altında çalıştırılmaz.", null, null, K.olcum],
  "En az net düşü": ["Üretici, ünitenin bu düşünün altında çalıştırılmasına izin vermez.", null, null, K.olcum], "En çok net düşü": ["Üreticinin izin verdiği en yüksek düşü.", null, null, K.olcum],
  "Jet sayısı": ["Pelton çarkına su püskürten ağız sayısı.", 1, 6, K.esha],
  "Jeneratör ve trafo verimi": ["Türbin milindeki gücün elektriğe dönüp şebekeye verilen payı.", 92, 99, K.kabul],
  "Açılınca en az çalışma": ["Açılan ünite bu süre dolmadan durdurulmaz.", 1, 8, K.karar("0005")], "Durunca en az bekleme": ["Durdurulan ünite bu süre dolmadan açılmaz.", 0.5, 8, K.karar("0005")],
  "Bir açılışın gideri": ["Her açılışta oluşan aşınma, su kaybı ve bakım payı. Yüksekse plan üniteyi daha az açıp kapatır.", null, null, K.karar("0036")],
  "Bir durdurmanın gideri": ["Her duruşta oluşan aşınma ve bakım payı.", null, null, K.karar("0036")],
  "En az yük": ["Ünitenin titreşim ve kavitasyon olmadan inebildiği en düşük yük.", 10, 60, "Pelton %10, Kaplan %20-30, Francis %40-50 dolayı; ESHA kılavuzu"],
  "Dönem başında çalışan": ["Hesabın ilk saatinden önce açık olan ünite sayısı.", null, null, K.olcum], "Çalışan ünite": ["Şu anda açık olan ünite sayısı.", null, null, K.olcum],
  "Debi saatte en çok ne kadar değişsin": ["Dere yatağında ani yükselmeyi önlemek için türbin debisinin saatlik değişim sınırı.", null, null, K.karar("0038")],
  "Savak kapasitesi": ["Savağın geçirebildiği en çok su.", null, null, K.olcum],
  "Ünite yükü dakikada en çok": ["Ünitenin dakikada yükseltebildiği veya düşürebildiği yük, gücünün yüzdesi.", 5, 100, K.kabul],
  // Şebeke
  "Bağlantı gerilimi": ["Santralin bağlandığı hattın gerilimi. Büyük güç, yüksek gerilim ister.", 6.3, 400, "Türkiye'de yaygın kademeler: 34,5, 154 ve 400 kV"],
  "Hat gerilimi": ["Santralin bağlandığı hattın gerilimi.", 6.3, 400, "Türkiye'de yaygın kademeler: 34,5, 154 ve 400 kV"],
  "Hat uzunluğu": ["Santral ile trafo merkezi arasındaki yeni hattın boyu.", 0.1, 80, K.kabul], "Hatta uzaklık": ["Santralin bağlanacağı hatta uzaklığı.", 0.1, 80, K.kabul],
  "Hesapta kullanılan kayıp": ["Hatta ısıya dönen enerji payı. Satılan enerji bu kadar azalır.", 0, 6, K.kabul], "İletim kaybı": ["Hatta ısıya dönen enerji payı. Satılan enerji bu kadar azalır.", 0, 6, K.kabul],
  "Hat birim maliyeti": ["Bir kilometre hattın maliyeti. Güncel birim fiyatı siz yazarsınız.", null, null, K.olcum],
  // Para
  "Ortalama satış fiyatı": ["Bir MWh elektriğin yıl boyunca ortalama satış fiyatı. Boşsa fiyat geçmişinin ortalaması kullanılır.", null, null, "Güncel PTF geçmişinden denetleyin"],
  "Tavan fiyat": ["Piyasada izin verilen en yüksek fiyat. Tahminler bunu aşmaz.", null, null, K.mevzuat],
  "Gelirin gerçekleşen payı": ["Hesap fiyatı ve suyu önceden bilir, gerçek işletme bilmez. Bu yüzden gelir bu oranda azaltılır.", 75, 97, K.karar("0008")],
  "Gelir gerçekleşme oranı": ["Hesap fiyatı ve suyu önceden bilir, gerçek işletme bilmez. Bu yüzden gelir bu oranda azaltılır.", 75, 97, K.karar("0008")],
  "Dolar kuru": ["Dolarla yazılan maliyetler bu kurla TL'ye çevrilir.", null, null, "TCMB satış kuru"],
  "İskonto oranı (enflasyondan arındırılmış)": ["Yatırımcının enflasyonun üstünde istediği yıllık kazanç. Gelecekteki para bu oranla bugüne indirgenir.", 4, 14, K.kabul],
  "Reel iskonto oranı": ["Yatırımcının enflasyonun üstünde istediği yıllık kazanç. Gelecekteki para bu oranla bugüne indirgenir.", 4, 14, K.kabul],
  "İşletme süresi": ["Hesapta santralin gelir getirdiği yıl sayısı. Lisans en çok 49 yıldır.", 25, 49, K.mevzuat],
  "İnşaat süresi": ["Yatırımın harcandığı, gelirin olmadığı yıllar.", 1, 8, K.kabul], "Kurumlar vergisi": ["Kârdan ödenen vergi oranı.", 20, 30, K.mevzuat], "Vergi oranı": ["Kârdan ödenen vergi oranı.", 20, 30, K.mevzuat],
  "Yatırım teklifi varsa": ["Yüklenici teklifiniz varsa yazın; kalem kalem hesap yerine bu kullanılır.", null, null, K.olcum],
  "Geri ödeme süresi": ["Kredinin kaç yılda ödeneceği.", 5, 18, K.kabul], "Vergide amortisman süresi": ["Yatırımın vergi matrahından kaç yılda düşüleceği.", 10, 50, K.mevzuat], "Amortisman süresi": ["Yatırımın vergi matrahından kaç yılda düşüleceği.", 10, 50, K.mevzuat],
  "Yatırımın başladığı yıl": ["Tarifeler ve bedeller bu yıldan başlayarak uygulanır.", 2020, 2045, K.kabul], "Yıllık sabit gider": ["Üretimden bağımsız personel, bakım ve sigorta gideri.", null, null, K.olcum], "Değişken gider": ["Üretilen her MWh için oluşan gider.", null, null, K.olcum],
  "Hurda değeri": ["Dönem sonunda satılabilecek değer. Belirsizse sıfır bırakın.", null, null, K.olcum], "Yenileme yılı": ["Büyük bakımın veya çark değişiminin yapılacağı işletme yılı.", 20, 35, K.kabul], "Yenileme tutarı": ["Büyük bakımın veya çark değişiminin gideri.", null, null, K.olcum],
  "İletim ve sistem işletim": ["TEİAŞ'a üretilen enerji için ödenen bedel.", null, null, K.mevzuat], "İletim sabit bedeli": ["TEİAŞ'a kurulu güç için ödenen yıllık bedel.", null, null, K.mevzuat], "DSİ havza izleme bedeli": ["Su kullanım hakkı anlaşmasındaki bedel.", null, null, K.mevzuat], "DSİ kaynak katkı payı": ["Su kullanım hakkı ihalesinde teklif edilen, üretilen enerji başına pay.", null, null, K.mevzuat],
  "Fiyat tahmin hatası": ["Önümüzdeki günlerin fiyat tahmininde beklenen hata.", 5, 40, K.kabul], "Fiyatın belirsizliği": ["Uzun dönem ortalama fiyatın ne kadar sapabileceği (standart sapma).", 10, 40, K.kabul],
  "Sapmanın bedeli, fiyatın": ["Bildirilenden az veya çok üretmenin MWh başına maliyeti, piyasa fiyatının yüzdesi.", 3, 30, K.mevzuat], "Alış satış makası ve ücret": ["Gün içi piyasasında alış ve satış teklifleri arasındaki fark ile işlem ücreti.", 0, 10, K.karar("0020")],
  // Gövde
  "Taban genişliği, yüksekliğin": ["Beton gövdenin tabanının yüksekliğine oranı. Geniş taban kaymaya ve devrilmeye karşı güvenlidir.", 65, 95, K.usace],
  "Memba eğimi, yatay / düşey": ["Gövdenin göl tarafındaki yüzünün eğimi: 1 m düşeyde kaç m yatay.", 0, 4, K.kabul], "Mansap eğimi, yatay / düşey": ["Gövdenin akış aşağı yüzünün eğimi: 1 m düşeyde kaç m yatay.", 0.6, 4, K.kabul],
  "Deprem katsayısı": ["Gövdeye etki ettiği varsayılan yatay ivmenin yerçekimine oranı. Yere göre AFAD haritasından bakılır.", 0.05, 0.4, "AFAD Türkiye Deprem Tehlike Haritası"],
  "Taşkında su yükselmesi": ["Büyük taşkında göl yüzeyinin dolu seviyenin ne kadar üstüne çıktığı.", 0, 8, K.kabul], "En kuvvetli rüzgâr": ["Dalga yüksekliğinin hesabında kullanılan sürekli rüzgâr hızı.", 15, 45, K.kabul], "Göl üzerinde rüzgâr yolu": ["Rüzgârın baraja doğru su üstünde kat ettiği en uzun yol.", 0.1, 40, K.kabul],
  "Baraj önünde çamur": ["Yıllar içinde gövdenin önünde birikip yatay yük yapan çamurun yüksekliği.", 0, 80, K.kabul], "Barajın arkasındaki su": ["Gövdenin akış aşağı tarafında duran suyun derinliği.", 0, 30, K.kabul],
  "Temel sürtünme açısı": ["Gövde ile kaya arasındaki sürtünmenin açısı. Kaymaya direnci verir; sondaj ve deneyle bulunur.", 30, 55, K.usace], "Temel kohezyonu": ["Temel kayasının yapışma direnci. Deney yoksa düşük tutulur.", 0, 1500, K.usace], "Temelin taşıyabildiği": ["Temel kayasının güvenle taşıdığı basınç.", 1000, 15000, K.kabul],
  "Drenlerin etkisi": ["Temeldeki drenlerin suyun kaldırma kuvvetini ne kadar azalttığı.", 25, 50, K.usace], "Dolgu sürtünme açısı": ["Dolgu malzemesinin iç sürtünme açısı. Şevin dik durabilmesini belirler.", 25, 45, K.kabul], "Dolgu ağırlığı": ["Dolgunun birim hacim ağırlığı.", 18, 23, K.kabul], "Islak dolgu ağırlığı": ["Suya doymuş dolgunun birim hacim ağırlığı.", 19, 24, K.kabul],
  // Denge bacası, dinamik
  "Göl ile baca arası tünel": ["Göl ile denge bacası arasındaki basınçlı tünelin boyu.", 200, 20000, K.kabul], "Tünel çapı": ["Basınçlı tünelin iç çapı.", 1.8, 12, K.kabul], "Baca çapı": ["Denge bacasının iç çapı. Küçükse su salınımı büyür ve sönmez (Thoma koşulu).", 2, 30, K.karar("0023")],
  "Türbinin kapanma ve açılma süresi": ["Türbinin tam yükten durmaya veya tersine geçme süresi.", 5, 60, K.kabul], "Tünel pürüzlülüğü (Manning)": ["Tünel yüzeyinin pürüzlülüğü. Beton kaplama 0,012-0,015, kaplamasız kaya 0,025-0,035 dolayıdır.", 0.01, 0.04, K.kabul],
  "Regülatör eğimi (droop)": ["Şebeke frekansı değişince ünitenin gücünü ne kadar değiştireceği.", 2, 8, K.karar("0018")], "Atalet süresi Tm": ["Ünitenin duruştan anma hızına anma torkuyla çıkma süresi. Uzunsa frekans daha az oynar.", 4, 12, K.karar("0018")],
  "Ambalman hızı oranı": ["Yük birden giderse türbinin çıkabileceği en yüksek hızın normal hıza oranı.", 1.5, 3.2, K.karar("0018")], "Anma hızı": ["Ünitenin normal dönme hızı. 50 Hz şebekede 3000'in kutup çifti sayısına bölümüdür.", 60, 1500, K.kabul], "Santralin deniz seviyesinden yüksekliği": ["Yükseklik arttıkça hava basıncı düşer, kavitasyon tehlikesi artar.", 0, 2500, K.kabul], "Santralin kotu": ["Yükseklik arttıkça hava basıncı düşer, kavitasyon tehlikesi artar.", 0, 2500, K.kabul],
  // Kuyruksuyu
  "Santral çıkışında dere genişliği": ["Türbinden çıkan suyun aktığı yatağın genişliği. Dar yatakta su yükselir, düşü azalır.", 2, 400, K.kabul], "Dere eğimi": ["Yatağın akış yönünde alçalma oranı.", 0.05, 8, K.kabul],
  // Su özellikleri
  "Akarsudaki kum ve mil": ["Suyun litresindeki askıda tane. Türbin çarkını aşındırır.", 5, 5000, K.karar("0015")], "Ortanca tane boyu": ["Askıdaki tanelerin yarısı bundan küçüktür.", 0.005, 0.5, K.karar("0015")], "Kuvars ve feldispat payı": ["Çarkı aşındıran sert minerallerin payı.", 30, 90, K.karar("0015")], "Çökeltim havuzunun tuttuğu": ["Çökeltim havuzunun taneleri tutma oranı.", 0, 95, K.karar("0015")],
  "Buz yüzünden durulan": ["Yılda buzlanma nedeniyle üretim yapılamayan gün sayısı.", 0, 60, K.kabul],
  // Taşkın
  "100 yıllık 24 saatlik yağış": ["Ortalama 100 yılda bir görülen günlük yağış. En yakın meteoroloji istasyonunun MGM kaydından alınır.", 50, 350, "MGM yağış şiddet kayıtları"], "Yağış çarpanı": ["Yağışı büyüterek daha büyük bir taşkını denemek için.", 1, 4, K.karar("0011")], "Yağış alanı": ["Suyu baraja akan arazinin alanı.", 0.5, 130000, K.kabul], "En uzun dere boyu": ["Barajdan en uzak kaynağa kadar dere uzunluğu.", 0.5, 1500, K.kabul], "Derenin ortalama eğimi": ["En uzun dere boyunca ortalama eğim. Dik havzada taşkın çabuk gelir.", 0.1, 20, K.kabul],
  "Eğri numarası (CN)": ["Toprağın yağışı ne kadar akışa çevirdiği. Orman düşük, kaya ve yerleşim yüksektir.", 55, 95, "USDA NRCS eğri numarası yöntemi"], "Savak genişliği": ["Taşkın suyunun üstünden aktığı eşiğin uzunluğu.", 2, 400, K.kabul], "Dolu göl ile baraj tepesi arası": ["Dolu göl seviyesi ile gövdenin tepesi arasındaki yükseklik.", 1.5, 15, K.kabul], "En az hava payı": ["En büyük taşkında bile su ile tepe arasında kalması istenen yükseklik.", 0.5, 4, K.kabul], "Derenin getirdiği çamur": ["Havzanın her km²'sinden yılda gelen tortu. Göl hacmini yıllar içinde azaltır.", 50, 1500, K.kabul],
  // Yer
  "Enlem": ["Ekvatora uzaklık. Türkiye 36 ile 42 derece arasındadır.", 35.8, 42.2, "Türkiye'nin sınırları"], "Boylam": ["Başlangıç boylamına uzaklık. Türkiye 26 ile 45 derece arasındadır.", 25.6, 44.9, "Türkiye'nin sınırları"],
};
export const bilgisi = (ad, birim) => { const x = A[ad]; return x && !(ad === "Göl hacmi" && birim !== "hm³") ? { ne: x[0], aralik: x[1] === null ? null : [x[1], x[2]], dayanak: x[3] } : null; };
export const adlar = () => Object.keys(A);
const yaz = (x) => sayi(x, Number.isInteger(x) ? 0 : Math.min(3, String(x).split(".")[1].length));
export const aralikYazisi = ([a, b], birim) => birim === "" && a > 1900 ? `${a} - ${b}` : `${yaz(a)} - ${yaz(b)}${birim ? ` ${birim}` : ""}`;
export const aralikDisi = (ad, birim, x) => { const a = bilgisi(ad, birim)?.aralik; return a && x !== null && (x < a[0] || x > a[1]) ? `Alışılmış aralığın dışında (${aralikYazisi(a, birim)})` : ""; };

// "?" düğmesi: açıklama kutunun altında açılır, Escape kapatır
let acikKutu = null;
const kapat = () => { acikKutu?.remove(); acikKutu = null; };
addEventListener("pointerdown", (o) => { if (acikKutu && !o.target.closest(".alan-bilgi, .soru-im")) kapat(); });
addEventListener("keydown", (o) => { if (o.key === "Escape" && acikKutu) { o.stopPropagation(); const d = acikKutu.dugme; kapat(); d.focus(); } }, true);
export function soruDugmesi(ad, birim, ipucu, bilgi = bilgisi(ad, birim)) {
  if (!bilgi && !ipucu) return null;
  const d = h("button", { type: "button", class: "soru-im", title: "Bu nedir?", onclick: (o) => {
    o.preventDefault(); const ayni = acikKutu?.dugme === d; kapat(); if (ayni) return;
    acikKutu = h("div", { class: "alan-bilgi", role: "note", "aria-label": ad }, h("b", {}, ad), bilgi && h("p", {}, bilgi.ne), ipucu && ipucu !== bilgi?.ne && h("p", {}, ipucu),
      bilgi?.aralik && h("p", {}, h("span", {}, "Alışılmış aralık: "), h("strong", {}, aralikYazisi(bilgi.aralik, birim))), bilgi && h("small", {}, `Dayanak: ${bilgi.dayanak}.`));
    acikKutu.dugme = d; d.closest(".alan").append(acikKutu);
  } }, h("span", { class: "gizli-yazi" }, `${ad} nedir `), "?");
  return d;
}
