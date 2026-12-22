# 2. Hesap kuralları: ekonomik analiz

Tarih: 2026-12-22. Durum: geçerli. Kod bu belgeye uyar.

## Para ve zaman

- Bütün tutarlar TL'dir ve **sabit fiyatlarla** (reel) yazılır. Enflasyon hesaba katılmaz; iskonto
  oranı da enflasyondan arındırılmış olmalıdır.
- 0. yıl ilk yatırım yılıdır. Yatırım `k` yıla yayılırsa üretim `k`. yılda başlar ve `omur_yil` sürer.
- Her yılın nakit akışı yıl sonunda tek seferde gerçekleşir. 0. yıl iskonto edilmez.

## Yıllık nakit akışı

| Kalem | Hesap |
| --- | --- |
| Gelir | `enerji × ortalama fiyat` |
| İşletme gideri | `sabit yıllık gider + enerji × değişken gider` |
| Yenileme | Yazıldığı işletme yılında gider sayılır |
| Amortisman | `toplam yatırım / amortisman_yil`, eşit taksit |
| Vergi matrahı | `gelir − işletme gideri − yenileme − amortisman` |
| Vergi | Pozitif matrah × vergi oranı. Zarar, en eskisinden başlayarak sınırlı süre devredilir |
| Hurda değeri | Son yıl gelir olur; amorti edilmemiş tutar düşüldükten sonra vergilenir |
| Net akış | `gelir − işletme gideri − yenileme − vergi + hurda − yatırım` |

Vergi oranı ve zarar devir süresi kullanıcının girdisidir. Program güncel mevzuatı bilmez.

## Göstergeler

- **NPV:** `Σ net akış[t] / (1 + r)^t`
- **IRR:** NPV'yi sıfır yapan oran. −%99 ile %1000 arasında aranır. Hiç yoksa veya birden çoksa tek sayı
  verilmez, nedeni yazılır.
- **LCOE:** `iskontolu (yatırım + işletme + yenileme − hurda) / iskontolu enerji`, vergi öncesi, TL/MWh.
- **Geri ödeme:** Birikimli akışın son kez eksiden sıfıra veya artıya geçtiği an. Yıl içi doğrusal
  bölünür, 0. yıldan sayılır. Basit ve iskontolu olarak verilir.

## Gelirin kaynağı

Üretim ve fiyat ya elle yazılır ya da saatlik planlayıcıdan gelir. Planlayıcıdan gelirse:

- Plan, fiyatı önceden bildiği için **üst sınırdır**. Gelir, kullanıcının yazdığı
  `gelir_gerceklesme_orani` ile çarpılır. Oranın varsayılanı yoktur, bilerek girilmelidir.
- Yanında, fiyata bakmayan **düz işletmenin** sonucu da gösterilir.
- Senaryo bir yıldan kısaysa program durur. Kullanıcı `yila_olcekle` ile izin verirse sonuç 8.760 saate
  oranlanır ve raporda belirtilir. Kısa bir dönem mevsimleri temsil etmez.

## Bilinen basitleştirmeler

- Kredi yoktur; sonuçlar projenin kendisine aittir, özkaynağa değil.
- KDV, teşvik, YEKDEM, su kullanım bedeli ve dengesizlik maliyeti ayrı hesaplanmaz. Kullanıcı bunları
  gider veya fiyat içinde yazabilir.
- Her yıl aynı su ve aynı fiyatlar tekrarlanır. Kurak yıl etkisi duyarlılık tablosundan okunur.
- Reel hesapta amortismanın enflasyonla erimesi göz ardı edilir, bu da vergiyi biraz düşük gösterir.
