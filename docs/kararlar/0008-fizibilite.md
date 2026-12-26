# 0008: Mühendislik menüsü, ön fizibilite ve tasarım

Menü, bir şirketin yaptığı işlerin sırasını izler: saha, tesis, karar, işletme. Hesapta kullanılan değerler
`santraller` içinde durur. Baraj ölçüsü, aylık akış, hat ve izin bilgisi `tesisler` listesindedir.

## Yıllık üretim

- Aylık akıştan 365 günlük seri kurulur; taşkın ve kurak günler ile kurak ve sulu yıllar 0040'taki gibi eklenir.
- Yıl, 3 saatlik adımlarla doğrusal programla planlanır. Saatlik adıma göre gelir farkı denemede %0,4'tür.
- Yıl, deponun doğal olarak boşaldığı günde ve en az hacimle başlar. Başlangıç hacmini de serbest bırakan
  bağımsız bir çözümle iki depo boyutunda aynı geliri verdi.
- Türbin tipi seçiliyse güç, saatlik motorun debi-güç eğrisinden gelir (`0029-fizik-kiyaslari.md`): kısmi yük
  verimi ve boru kaybı her debide ayrıdır. Türbin seçilmemişse güç = 9,81 x debi x (düşü - tam debide boru
  kaybı) x verim x (1 - iletim kaybı) / 1000 MW.
- Fiyat: PTF geçmişinin ay ve saat ortalamaları. Geçmiş yoksa uydurma bir gün içi biçim, kullanıcının
  yazdığı ortalamaya ölçeklenir. En az 56 günlük geçmiş varsa hafta içi, cumartesi (arife) ve pazar (tatil) saatlerinin
  oranı da uygulanır (2026-12-25); bir ayın düzeyi içindeki tatil ve hafta sonu sayısından etkilenmez, yıl perşembe başlar, resmî tatiller yıla konmaz. Oran bütün
  yıl aynıdır. Gölü olan santral suyu pahalı günlere kaydırabildiği için geliri artar, gölsüzünki hemen hemen aynı kalır. Plan fiyatı ve suyu önceden bildiği için gelir bir oranla (başta %85) düşürülür.
- Can suyu: ortalama akışın %10'u; akış azsa gelenin tamamı. Türbinden geçip geçmediği ve savak kapasitesi
  saatlik plandaki gibi uygulanır; savak yetmiyorsa sayı verilmez, nedeni yazılır.

## Maliyet (hepsi değiştirilebilir varsayım)

| Kalem | Kural |
| --- | --- |
| Beton ağırlık gövde | V vadi, tepe 6 m, taban 0,8H: B(0,4H²/3 + 3H) m³ |
| Dolgu gövde | V vadi, tepe 8 m, eğim toplamı 3,5: B(1,75H²/3 + 4H) m³ |
| Cebri boru | Et kalınlığı: çember gerilmesi (140 MPa, %30 su darbesi payı) veya (D + 0,5)/400 m |
| Türbin, jeneratör, trafo; santral yapısı | USD/kW, büyüklüğe göre (0061) |
| Hat; sabit işler; proje, arazi ve beklenmeyen | USD/km; USD; ara toplamın oranı |
| Yıllık işletme | Yatırımın %2,5'i |

Birim fiyatlar bir teklif değildir. Sonuç, IRENA'nın 2024 dünya ortalaması 2.267 USD/kW ile yan yana yazılır.
Dolusavak, batardo, temel iyileştirme ve faiz ayrıca hesaplanmaz.

## "Açılsın mı?"

- **Açılabilir görünüyor:** NPV pozitif; akış %40, fiyat %20 veya yatırım %30 tek başına kötüye gidince de pozitif.
- **Sınırda:** NPV pozitif, bu durumlardan en az birinde negatif.
- **Bu haliyle açılmasın:** NPV negatif.

## Tasarım taraması

Su planı göl seviyesini de gözetir (`0011-piyasa-fikirleri.md`). Her türbin debisi için bir yıl planlanır, boru
çapları aynı planla denenir. Bu tarama yaklaşıktır: plan her çapta uygulanabilir ama en iyisi olmayabilir, yani aynı
yıllarda NPV gerçeğinden yüksek çıkmaz. Kurak ve sulu yılın taramadaki yaklaşık etkisi 0040'tadır. En iyi dört aday kendi çapıyla yeniden çözülür, seçilen boyut ve sayıları bu çözümdendir. Yükseklik taramasında haritadaki kot-hacim eğrisi kullanılır,
tepe uzunluğu yükseklikle orantılı kısalır.

## İzin listesi ve kaynaklar

- Önlisans ve üretim lisansı süreleri, teminat ve sermaye oranları: Enerji Bakanlığı lisanslama süreci belgesi.
- Fizibilite bölümleri ve can suyu: DSİ su kullanım hakkı yönetmeliği (eski metin okundu).
- ÇED eşikleri: 2022 yönetmeliğinin ekleri. 2026 değişiklikleri doğrulanamadı; ekranda yazar.
- Maliyet ve kapasite faktörü: IRENA, Renewable Power Generation Costs in 2024; IRENA-ETSAP Hydropower.
- Kur başlangıcı: TCMB, 21.12.2026 satış 51,44 TL.
- Takvimdeki süreler tipik kabuldür.
