# 0015: Suyun özellikleri ve üretime etkisi

Amaç, doğal suyun saf ve 15 derecelik sudan farkının yıllık üretime etkisini ölçmek, küçük olanı küçük göstermektir.

## Ne ne kadar önemli?

| Özellik | Etki | Büyüklük |
| --- | --- | --- |
| Kum ve mil | Çarkı aşındırır, verim düşer | Kirli suda yılda %1'den fazla olabilir. En büyük etki |
| Buz | Izgarayı tıkar, santral durur | Durulan gün kadar |
| Sıcaklık, yoğunluk | 0 ile 30 derece arasında güç %0,4 değişir | Yıllık ortalamada yaklaşık %0,1 |
| Sıcaklık, viskozite | Reynolds sayısı iki kat oynar, boru kaybı az değişir | Genellikle %0,1'in altında |
| Yerçekimi | Türkiye'de 9,81 yerine yaklaşık 9,80 | Yaklaşık %0,1 |
| Kumun ağırlığı | Karışım ağırlaşır, güç artar | 1 g/L için %0,06 |
| Çözünmüş gaz | Güce etkisi yok sayılır | Kavitasyon ve canlılar için önemlidir |

Borudaki hızı debi ve çap belirler; sıcaklık hızı değiştirmez, Reynolds sayısını ve sürtünmeyi değiştirir.

## Hesap

- Yoğunluk: Kell formülü. Viskozite: 0012'deki bağıntı. Buhar basıncı: Magnus. Oksijen: Benson-Krause, kota göre
  basınçla. Yerçekimi: GRS80 enlem formülü ve kot düzeltmesi. Değerler testte bilinen çizelgelerle karşılaştırılır.
- Su sıcaklığı: aylık hava sıcaklığından S biçimli eğri (Mohseni ve Stefan'ın biçimi: en az 0,8, en çok 26,2, orta 13,3
  derece, diklik 0,18). Katsayılar kabuldür, kaynak metinden doğrulanamadı. Derin su alma ağzında mevsim salınımının
  %40'ı kalır; bu da kabuldür. Ölçülen aylık değer yazılabilir.
- Kum: derişim debiyle orantılıdır. Girilen değer debi ağırlıklı yıllık ortalamadır; boşsa havzanın çamur veriminden
  (0011) bulunur. Göl, Brune eğrisi kadarını tutar. İri tane önce çöker: geçen pay kadar tane boyu küçülür.
- Aşınma: IEC 62364'te derinlik, hızın 3,4. kuvveti ile kum yükünün (derişim x saat), tane boyunun, sert mineral payının ve
  malzeme katsayısının çarpımıyla artar. Verim kaybı aynı orantıyla alınır ve bir ölçüme bağlanır:
  [Jhimruk HES](https://www.un.org/esa/sustdev/sdissues/energy/op/hydro_pratik_pradhan.pdf) (205 m, ünite başına 2,35 m3/s),
  bir ünitede 6.900 ton kum, en iyi noktada %4, %25 yükte %8 kayıp. Kısmi yükte kaybın iki katına çıkması modele girer.
- Onarım: aşınma onarımla sıfırlanır. Kaybolan gelir ile onarım giderinin toplamını en az yapan yıl seçilir.
- Durma sınırı: o saatin geliri, o saatte aşınan verimin bir sonraki onarıma kadarki bedeline eşit olan derişim.
- Kavitasyon: izin verilen kurulum yüksekliği, ESHA küçük HES rehberindeki sigma bağıntısıyla. Hız terimi sayılmaz.
  Francis bağıntısı rehberdeki örnekle tutar; Kaplan bağıntısı ayrıca doğrulanmadı.

"Etkileri modele işle" düğmesi aşınmanın ortalamasını, suyun ağırlık oranını ve boru varsa sıcaklığı makineye yazar. Plan,
fizibilite ve gün içi plan bunları kullanır. Aşınmış türbin kısmi yükte daha çok kaybettirdiği için plan da değişebilir.

## Kaba denetim

[Fieschertal HES](https://www.renewableenergyworld.com/?p=728920504) (509 m, Pelton, kaplamalı) 2012 yazında ortalama 0,5 g/L ve
15 mikron kumla %0,9 verim kaybetti. Kaplama katsayısı 0,2 bu ölçüme uyacak şekilde seçildi: model %0,8 ile %1,3 arasında verir. Yani bu, bağımsız bir
doğrulama değildir; yalnız 205 metrelik santralden 509 metreliğe geçişin mantıklı kaldığını gösterir. Santral,
15 g/L üstünde durduruluyor ([ETH](https://www.research-collection.ethz.ch/entities/publication/a423a9ab-19ee-4bd9-8bf3-3752660d7ff3));
modelin bulduğu durma sınırı da çoğunlukla bu büyüklüktedir.

## Sınırlar

- Aşınma tek santralin ölçümüne bağlıdır. Jhimruk'ta türbine giren tanenin boyu kaynaklarda 0,025 ile 0,2 mm arasında
  verilir, burada 0,1 mm alındı. Sonuç birkaç kat yanılabilir; "Aşınma düzeltmesi" kutusu ölçüme uydurmak içindir.
- Onarım gideri, elektromekanik bedelin %10'u kabulüdür.
- Buzun kaç gün durduracağı hesaplanmaz; hava ortalaması sıfırın altındaki aylarda uyarılır.
- Sülfat, asitlik gibi kimyasal etkiler (korozyon, kireçlenme) hesaplanmaz.
