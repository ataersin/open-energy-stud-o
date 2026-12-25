# 0042: Ölçümü olmayan yerde gelen debi

0007'deki akış tahmininin yıllık büyüklüğünü değiştirir. Aylara dağılım aynıdır. Kod: `havza_verimi.py`,
`havza.py`, `cevrim_ici.py` (`akarsu_hucresi`). Tek nokta yerine yağış alanının tamamı, yükseklik düzeltmesi ve yeni aralık: 0045.

## Eski hesabın sorunu

Yıllık akış yalnız NASA yağışı ve Turc buharlaşmasından bulunuyordu. DSİ'nin 25 havza için yayımladığı akışla
karşılaştırıldı (her havzada 4 - 27 örnek nokta):

- Türkiye toplamı 108 km³ çıktı, DSİ 178,8 km³ veriyor.
- 25 havzanın yalnız 12'si ±%40 içindeydi. Fırat-Dicle 0,32, Seyhan 0,22, Ceyhan 0,19, Antalya 0,28 katıydı.
- Nedenler: 50 km'lik hücre dağ yağışını düşük gösteriyor; Turc yıllık ortalamayla çalıştığı için kışın yağıp ilkbaharda
  akan suyu buharlaşmış sayıyor; Toroslar'da kaynaklar komşu alanın suyunu getiriyor.

## Yeni hesap

`akış (mm/yıl) = havzanın DSİ ortalaması x (yerin Turc akışı / havzanın Turc ortalaması)^0,25`

- Son çarpan 0,5 - 2 arasında tutulur. Üs, ölçümlere bakılarak küçük seçildi: NASA yağışının havza içindeki farkları
  ölçülen akış farklarını kötü izliyor (Murat ve yukarı Karasu'da üs 1, akışı iki katına çıkarıyordu).
- Havza sınırları bilinmez; elle seçilmiş örnek noktaların en yakın dördü 1/uzaklık² ile ağırlıklanır. Havza sınırına
  yakın yerde iki havzanın karışımı çıkar.
- Türkiye sınırının dışında (5 km payla) eski hesap kullanılır. Sınır: Natural Earth 1:10m, kamu malı; adalar yoktur.
- Yağış sıfırsa akış da sıfırdır. Havza ortalaması yazılan yağıştan çok akış verirse ekran uyarır; sonuç değiştirilmez,
  çünkü Toroslar'da kaynak beslemesi ve NASA yağışının düşük kalması bunu gerçekten yapabilir.
- Debi = akış x haritadan ölçülen yağış alanı.
- Aralık: hesabın 0,6 ile 1,6 katı (yalnız bu kararın ilk hâlinde; bugün geçerli aralık 0045'teki 0,4 - 1,6); kullanıcının akış düzeltmesiyle birlikte ölçeklenir. Olasılık bandı değildir.

Kaynak: Çevre, Şehircilik ve İklim Değişikliği Bakanlığı, Türkiye 7. Çevre Durum Raporu, Tablo 52 (DSİ, 2024), 2022 sütunu:
https://webdosya.csb.gov.tr/db/cis/edergi/7_State_Of_Environment_Report_Of_Turkiye/files/basic-html/page159.html

## Ölçümle deneme

Yayımlanmış yağış alanı ve ortalama debisi olan 18 istasyon: Yukarı ve Orta Fırat'ta 15 (Water 2020, 12, 459,
https://www.mdpi.com/2073-4441/12/2/459), Körkün Suyu'nda 3 (https://dergipark.org.tr/en/download/article-file/2651920).
Bu istasyonlar hesaba girmedi; ama üs ve aralık onlara bakılarak seçildi, bu yüzden bağımsız doğrulama sayılmaz.
Koordinatı yayımlanmayan 10 Fırat istasyonu bölgenin ortalama hesabıyla karşılaştırıldı.

| | Eski | Yeni |
|---|---|---|
| Ölçülen / hesaplanan, ortanca | 2,5 | 1,1 |
| Ortanca yanılma katı | 2,6 | 1,2 |
| 0,6 - 1,6 arasında kalan | 3 / 18 | 16 / 18 |

En büyük sapma 2,6 kat: 3.285 km²'lik, yılda 859 mm akan bir kol (kaynak beslemesi olası). Anamur Çayı'nda iki istasyonda
ölçülen akış, hesabın 7 ve 20 katından çoktur; yağış alanı dışından kaynak suyu gelir. Ekran bunu uyarır, hesap düzeltmez.

## GloFAS hücresi

GloFAS 5 km'lik hücrelerle çalışır; tıklanan hücre akarsuyun üstünde olmayabilir. Palu'da (Murat, ölçülen 240 m³/s) tıklanan
hücre 0,8, yan hücre 155 m³/s verdi. Artık 3 x 3 hücrenin 2019 ortalamalarından beklenen debiye oranca en yakın olanı alınır;
ortadaki, en iyinin 1,3 katı içindeyse o kalır. Haritada seçilen hücre santralle birlikte modele taşınır; işletme
takvimindeki 30 günlük tahmin aynı hücreyi kullanır. Santralin yeri veya ortalama akışı (1,3 kattan çok) değişirse hücre
ve ondan gelen her şey (30 günlük tahmin, günlük oynaklık, süreklilik eğrisi) hesaptan çıkar, sonraki tahminde yeniden
seçilir. Haritada yağış elle değişip hesap 1,3 kattan çok oynarsa da hücre yeniden seçilir. Debisi yakın diye seçilen hücrenin doğru akarsu olduğu kanıtlanmış olmaz. 2019 olağan bir yıldır; 2025 gibi kurak yılda büyük akarsuyun hücresi küçük kola uyuyordu.

GloFAS karşılaştırma içindir: denenen 5 yerde ölçülenin 0,4 - 0,7 katını verdi. Hücre beklenen debiye göre seçildiği için
GloFAS artık tam bağımsız bir denetim değildir.

## Denenip alınmayan

Aylık dağılım için günlük GR4J (0041) denendi. 84 akarsuda GloFAS'ın aylık biçimine ortanca kareli sapma 0,53, şimdiki
hesapta 0,37 (1 = yıl ortalaması). Şimdiki hesap kaldı.

## Sınırlar

- Havza ortalaması küçük havzayı iyi anlatmaz: Seyhan'da ölçülen verim 0,4 ile 102 L/s/km² arasında değişiyor.
- Üstteki baraj, sulama ve su aktarımı bilinmez.
- Doğal akış değil, yayımlanan akış temel alınır.
