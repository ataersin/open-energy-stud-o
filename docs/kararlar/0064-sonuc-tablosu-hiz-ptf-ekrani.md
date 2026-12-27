# 0064: Çalıştır sonucu, hız ve PTF ekranı

Durum: ChatGPT ile konuşuldu (#89), Ata onayladı (27.12.2026). A, B, D (`plantablo.js`, `ptfhafta.js`, `ptf.js`) ve C (0065) uygulandı. Kaynak: Ata'nın Üretim planı ekranı için geri bildirimi (27.12.2026).

## Bugünkü sorunlar

1. **Saat tablosu bozuk.** Tablo araçları düğmesi ("⋯"), iki sütunlu `.saat-tablolari` ızgarasında bir hücreyi kaplıyor. Sol yarı
   boş kalıyor, 24 saat alt alta diziliyor. Hata bizim.
2. **Haftanın bütünü görünmüyor.** Yedi kutudan gün seçiliyor; hangi gün hangi saatte ne kadar üretildiği tek tabloda yok. Günlük su
   kullanımı (hm³) ve ünite ünite çalışma hiç yazmıyor.
3. **Üç ayrı plan ekranı var.** Üretim planı, Optimizasyon ve Piyasa'daki haftalık optimizasyon benzer işi farklı kurallarla yapıyor.
   Düzeltme: ilk yazımda "Çalıştır düğmesinin seçenekleri arasında Optimizasyon yok" denmişti; yanlıştı, seçenek
   vardı. Eksik olan, adının ne işe yaradığını söylememesi ve Üretim planı sonucundan oraya bir yol olmamasıydı.
4. **PTF tahmini ekranı eski biçimde.** İstenen gün x saat tablosu, eminlik rengi ve yöntem açıklaması yalnız Piyasa ekranında;
   PTF tahmini ekranı 1 günle ve uzun listeyle açılıyor.
5. **Yavaş.** Tek çekirdekli bulut makinesinde haftalık plan (sentetik santraller):

| Santral | Şimdi | Aralık 5e-4 | Aralık 2e-3 |
|---|---|---|---|
| 5 hm³, 2 ünite | 22,0 s, 3,748 mn TL | 15,9 s, 3,759 | 7,7 s, 3,765 |
| 5 hm³, 4 ünite | 13,9 s, 3,770 mn TL | 11,5 s, 3,769 | 8,4 s, 3,772 |
| 450 hm³, 4 ünite | 2,4 s, 18,081 mn TL | 2,2 s, 18,081 | 2,4 s, 18,081 |

Zamanın çoğu ünite kararını veren tam sayılı çözümde geçiyor. Düşü göl seviyesiyle değiştiği için bu çözüm 3-5 kez yineleniyor
ve her turda 1e-4 hassasiyet isteniyor. Yineleme zaten yaklaşık olduğundan bu hassasiyet geliri artırmıyor.

## Öneri

**A. Sonuç ekranı.** Sırayla:

- Üstte bugünkü karar ve göstergeler kalır.
- **Haftanın çalışma tablosu:** satırda 24 saat, sütunda gün; hücrede güç (MW) veya seçime göre debi, su, gelir, PTF. Hücre rengi yük.
  Çalışmayan saat boş. Altta gün toplamları: çalışma saati, geçen su (hm³), üretim, gelir, ortalama satış fiyatı, gün sonu göl.
- **Gün gün özet:** başlama ve durma saatleri, açılış sayısı, kullanılan, gelen ve savaklanan su, göldeki değişim; en altta toplam.
- **Günün ayrıntısı:** saat, PTF, debi, her ünitenin MW'ı, toplam MW, MWh, gelir, su, göl kotu. Tek tablo, başlığı ve toplamı sabit.
- Saatlik değer, içindeki adımların toplamı veya ortalamasıdır (15 dk 10 MW: saatte ortalama 2,5 MW, 2,5 MWh, 0,25 saat çalışma). Brüt gelir,
  açma kapama gideri ve net gelir ayrı yazılır. Su: gelen, türbin, can suyu, savak, gölde değişim. Çalışmayan saat ile bilinmeyen değer ayrılır;
  fiyat ve gelen su, üretim olmasa da yazar. Tablo ve Excel toplamı adım sonuçlarıyla aynıdır.
- Excel dosyası ve bozuk ızgaranın düzeltilmesi. Aylık planda sütunlar yana kayar.

**B. Optimizasyon'u bulunur yapmak.** Çalıştır düğmesinin listesine "Optimizasyon (ünite kurallarıyla)" eklenir. Adım sınırları seçilirken görünür: 15 dk en çok 2, 20 dk 3,
30-60 dk 7 gün; sessizce adım değiştirilmez. Sonucu aynı
tablolarla gösterilir. İki yöntemin farkı ekranda bir cümleyle yazar. Motorlar şimdilik birleştirilmez.
Uygulanan: listedeki ad "Optimizasyon (ünite kurallarıyla)" oldu, Üretim planı sonucunda iki yöntemin farkını söyleyen bağlantı var.
Optimizasyon ve Piyasa sonuçları A'daki tablolarla gösterilir; adım tablosu (15-60 dk) ayrıca durur.
Bir saatin yalnız bir bölümü planda veya çalışmadaysa hücredeki güç, planın kapsadığı sürenin ortalamasıdır ve çalışma dakikası altında yazar
(23:30'da başlayan planda 23:00 hücresi: 10 MW, 30 dk, 5 MWh). Savak ve ayrı bırakılan can suyu adım adım Excel'de her zaman vardır.

**C. Hız.**

- Her aday gerçek düşüyle simüle edilir; kurallara uyanların karar puanı en iyi olanı saklanır. Ara turlar gevşek (2e-3), son tur sıkı.
- Durma: iki ardışık turda düşü, hacim ve puan birlikte eşik altında değişirse. Aynı aç/kapa düzeni yinelenirse en iyi uygun adayla durulur.
- Bütün hesabın tek bir toplam süre bütçesi olur ve son tura yer ayrılır. Süre biterse uygun en iyi plan "yaklaşık" etiketiyle kalır.
- Az ve çok su hesabı asıl plandan sonra gelir, yaklaşık olduğu yazılır. Girdi kimliğine bağlıdır: eski senaryonun geç gelen aralığı
  yenisine yazılmaz.
- **Kabul:** aynı makinede eşlenmiş ve yinelenmiş ölçüm, en az 20 sentetik durum (küçük/orta/büyük göl, sabit/değişken düşü, tek/çok/farklı
  ünite, negatif fiyat, kaskat). Ortanca süre en az yarıya iner; p95 ve süre aşımı oranı artmaz. Her durumda
  yeni puan ≥ eski puan - max(100 TL, 0,001 × |eski puan|); net gelir ayrıca aynı ölçüyle bakılır. Kısıt ve son hacim denetimleri aynı.
  Yukarıdaki üç örnekte kazanç henüz ortanca %40; hedef kanıtlanmış değildir. Tutmazsa bugünkü ayar kalır ve bu açıkça yazılır.
  Sonuç (0065): gelir ölçüsü bütün durumlarda tuttu, süre oranı haftalık planda iki ölçümde 0,71 ve 0,79'da kaldı. Ölçüye göre eski ayar kalırdı;
  Ata bunu bilerek yeni ayarın alınmasını seçti (2026-12-27).

**D. PTF tahmini ekranı.** 7 günlük gün x saat tablosu, eminlik rengi ve "nasıl hesaplandı" ile açılır. Piyasa ekranıyla aynı parça
kullanılır. Bugünkü grafik, etkenler ve yöntem sınavı alttaki sekmelere iner. Tahmin yöntemi değişmez.
Her hücre kesin PTF, ilk fiyat, tahmin veya uydurma olduğunu belli eder; iki ekrandaki sayı ve durum aynıdır.
Uygulanan: iki ekran da `tahminKarti`yı çizer; tür tablonun altında her gün için, hücrede ise eminlik yoksa yazılır. Uydurma geçmişte
hiçbir fiyata "kesin" denmez. Alttaki "Başka süreler" konusu son bilinen günden başlar ve yöntemi seçilen süreye göre sınar; bu yüzden
üstteki tablodan farklı olabilir, ekran bunu yazar. Tablo, ayrıntının denemelerini beklemeden açılır.

Sıra: 1) ızgara düzeltmesi, 2) A, 3) C, 4) B, 5) D. Her biri ayrı PR ve ayrı kabul testidir.
