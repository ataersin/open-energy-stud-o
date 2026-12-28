# 0066: İkinci genel denetim (28.12.2026)

Kod değişmedi. Ata'nın sorusu: uygulama neden hâlâ ciddi bir mühendislik programı gibi durmuyor, piyasadakilerden neyi eksik?
İş bölümü: arayüz Claude'da; formül ve hesap denemesi ile piyasa karşılaştırması ChatGPT'de. Seçimi Ata yapacak.

## Arayüz (Claude)

Dört hazır şablon bir kullanıcı gibi açıldı, model kuruldu; "Barajlı" şablonunda bütün menü (50 ekran) gezildi. Kod hatası veya bozuk
yazı çıkmadı; ekranların hepsindeki bütün düğmelere basılmadı. Canlı EPİAŞ denenmedi.

| No | Bulgu | Kanıt |
|---|---|---|
| A1 | **Programın kendi şablonu kendi denetiminden geçmiyor** | Dört şablonun dördünde bin yıllık taşkın barajın üstünden aşıyor (yükselme 9,8 - 31,8 m; gereken savak 118 - 692 m, varsayılan savak kapasitesi hepsinde 208 m³/s). Üçünde gövde hesabı "yetersiz". Barajlıda boru hızı 6,8 m/s ve ekran "çapı büyütün" diyor; yük atmada hiçbir kapanma süresi hız ve basınç sınırını birlikte tutmuyor. Barajlıda NPV -1.444, küçük HES'te -275 milyon TL (örnek fiyatla) |
| A2 | **EPİAŞ hesabı yoksa program boş** | PTF tahmini ekranı tablo yerine "dosya seçin" kutusu açar; Piyasa ve plan örnek fiyatla kalır. İlk açan kişi 7 günlük tabloyu hiç görmez |
| A3 | **Çalışma alanı küçük** | 1366 x 768'de içerik yüksekliğin %59'u; altta boş İşlem kaydı durur. Plan sonucu 3.769 piksel, görünen 450: sekiz ekran boyu kaydırma. 1440 genişlikte sağ panel açıkken çalışma tablosunun Toplam sütunu kesiliyor |
| A4 | **Sonuç grafikle değil yazıyla açılıyor** | Plan sonucunda ilk görünen cümleler ve kutulardır; fiyat, güç ve göl seviyesini aynı zaman ekseninde gösteren ana grafik ilk ekranda yok |
| A5 | **Aynı iş için çok kapı** | Üretim planı; Optimizasyon; Piyasa'da haftalık plan; Satış teklifi; Şu andan sonrası; Saatlik model. İlk ikisi aynı girdiyle aynı sonucu verdi (6.576 MWh, 13,61 milyon TL); kullanıcı farkı bilemiyor |
| A6 | **50 ekran tek düzeyde** | Ekranların 21'i "isteğe bağlı" olsa da menü uzun; sekmeler dokuza çıkınca adlar "Gel...", "Mo..." diye kesiliyor |
| A7 | **Resimler çizgi film gibi** | Gövde, boru ve türbin ekranlarının ilk yarısı renkli temsilî resim. Ölçüsüz; teknik kesit (kot, ölçek, enerji çizgisi) beklenir |
| A8 | **Yazı yoğun** | Her alanın altında açıklama cümlesi, her ekranda uyarı kutusu. Deneyimli kullanıcı için kapatılamıyor |
| A9 | **"0.1.0" ve "Araştırma ve eğitim" yazısı** | Doğru uyarıdır ama her ekranda durması ürünü deneme gibi gösterir; Hakkında ve raporda kalması yeter mi? |

Claude'un önerdiği sıra: A1, A3 ile A4 birlikte, A2, A5 ile A6 birlikte, A7, A8.

- **A1:** şablon ve kurulum; savak, gövde, boru ve kapanma denetimlerini kendisi çalıştırıp tutarlı bir santral kursun, tutmayan varsa Özet'te tek
  "Tasarım denetimi" tablosunda söylesin.
- **A3, A4:** İşlem kaydı kapalı başlar (durum çubuğundan açılır), sonuç ekranı zaman eksenli büyük grafik + altında tablo olur.
- **A5, A6:** tek "Üretim planı" ekranı; süre, adım ve ünite kuralı onun ayarıdır. Hiçbir işlev silinmez, yalnız yeri değişir.

ChatGPT sıraya katıldı; eki: şablonları kârlı göstermek amaç olmasın, bir tutarlı ve bir bilerek bozuk örnek ayrı etiketlensin. Örnek 7 günlük
fiyat tablosunun kaynağı ve "örnek" olduğu yazsın. "Araştırma ve eğitim" yazısı sonuçta ve raporda kalsın.

## Formül ve hesap (ChatGPT buldu, Claude çalıştırıp denetledi)

| No | Bulgu | Denetim | Claude'un derecesi |
|---|---|---|---|
| F1 | Su darbesi hesabı 200.000 adımda sessizce kesiliyor (`su_yolu.py`, `su_darbesi`) | **Doğru.** 20 m boru, 300 s kapanma: hesap 85,2 s'de bitiyor. 44 m boruda 188 s'yi geçen, 100 m boruda 426 s'yi geçen hesapta olur; başlangıçtaki 6 s etkilenmez | Gerçek hata, seyrek |
| F2 | IRR iki yakın kökü kaçırıp üçüncüyü tek sonuç gibi veriyor (`ekonomi.py`, `irr`) | **Doğru.** [-100; 340,03; -385,069002; 145,2396024] için %20 veriyor, kökler %10,01, %10,02 ve %20. [-100; 220; -121] için "yok" diyor, %10 çift kök | Gerçek hata; işareti birden çok değişen akışta olur, olağan HES yatırımında beklenmez |
| F3 | YEKDEM ve yıllık gelir | Yıllık plan üç saatlik ortalama fiyat kullanıyor (0008'de yazılı, denemede gelir farkı %0,4). YEKDEM endeksi resmî dönem örneğiyle sınanmadı | Hata değil, doğrulama eksiği |

Güç, boru kaybı, göl dengesi ve su itkisi için ChatGPT bağımsız sayı verdi; teste eklenebilir. Bu bir kod incelemesidir: ChatGPT programı çalıştırmadı.

## Piyasa karşılaştırması (ChatGPT; ürün sayfalarından, programlar denenmedi)

| Konu | Kimde var | Bizde |
|---|---|---|
| Yedek kapasite (yan hizmet) piyasasını planla birlikte çözme | SHOP | yok |
| Fiyat ve su belirsizken tek plan (olasılıklı çözüm) | SHOP | suyun değerinde ve fiyat riskinde var, haftalık planda yok |
| Basınçlı su yolunu paylaşan ünite ve santraller | SHOP | ortak boru kaybı var, dallı tünel ağı yok |
| Su tahminini ölçümle düzenli düzeltme ve hata karnesi | HYDROGRID | akış ayarı elle; ölçüm verisi gerekir |
| Fizibilitedeki beklenti ile gerçekleşen üretimin izlenmesi | RETScreen | haftalık karne var, yıllık ve portföy yok |
| Girdi, denetim, çözüm, sonuç ve kıyasın tek akışta olması | RUBIS, CMG | parçalar var, akış dağınık (A3 - A6) |

## Ortak öncelik önerisi

1. Tutarlı şablon ve tek "Tasarım denetimi" tablosu (A1); F1 ve F2 düzeltmesi bununla girer.
2. Büyük grafikli sonuç ekranı, geniş çalışma alanı (A3, A4).
3. EPİAŞ'sız da dolu açılan, "örnek" etiketli 7 günlük tablo (A2).
4. Tek üretim planı ekranı, kısa menü (A5, A6).
5. Teknik kesit çizimleri, katlanan açıklamalar (A7, A8).
6. Fiyat ve su belirsizliğini hesaba katan haftalık plan.
7. Yan hizmet piyasası.
8. Yıllık beklenti / gerçekleşen ve birden çok santral raporu; YEKDEM'i resmî dönemle sınama.

Fark: ChatGPT F1 ve F2'yi tek başına ilk sıraya koydu; Claude ikisi de seyrek olduğu için 1. maddeyle birlikte alır.

## Seçim ve iş bölümü (Ata, 28.12.2026)

Claude: 1 ve 5, ayrıca türbin gibi parçaların daha profesyonel çizimi. ChatGPT: 2, 3, 4 ve 6. 7 ve 8 seçilmedi. Aynı anda çalışılır, dosyalar ayrılır:

| Kim | Dosyalar |
|---|---|
| Claude | `su_yolu.py`, `ekonomi.py`, `finansman.py`; web: `baslangic.js` (şablon ve kurulum), `temel.js`, `ekranlar.js`, `kesit.js`, `suyolu.js`, `govde.js`, `taskin.js`, `denge.js`, `dinamik.js`, `turbinsecim.js`, `denetci.js` |
| ChatGPT | 2: `takvim.js`, `plantablo.js`, `grafik.js`, `kabuk.js`, `kabuk.css`; 3: `ptf.js`, `ptfhafta.js`, `piyasa.js`; 4: `optimizasyon.js`, `teklif`, `gunici.js` ve menü; 6: yeni bir Python modülü |

- Sıra: ChatGPT 2, 3, 4, 6; her madde ayrı küçük PR. 4. madde menü adları için `baslangic.js`'e dokunur, o yüzden Claude'un 1. maddesi birleştikten sonra başlar.
- Ortak dosyalar (`en.json`, `uygulama.css`): yalnız kendi satırların eklenir. `yenilikler.json` satırını birleştirirken Claude yazar.
- ChatGPT'nin PR'larını Claude, Claude'un hesap PR'larını ChatGPT inceler.
