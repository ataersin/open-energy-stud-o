# 0019: İşletme masası

Plan tek başına yetmez: işletmeci planı piyasaya teklif olarak verir, ertesi gün sayaçla karşılaştırır ve yılın
uygun haftasında bakım yapar. Bu üç iş ve yatırımcının istediği yazılı rapor eklendi.

## Satış teklifi

- Planın ilk gününden hazırlanır. Miktar 0,1 MWh'lik lota aşağı yuvarlanır.
- Kurallar: blok en az 3 saat, bloktaki saatlik miktarlar arasında en çok üç kat fark, günde en çok 50 blok
  ([EPİAŞ fiyat belirleme yöntemi, 2025](https://www.epias.com.tr/wp-content/uploads/2025/02/Gun-Oncesi-Elektrik-Piyasasi-Fiyati-Belirleme-Yontemi_14.02.2025.pdf)).
  Kısa çalışmalar saatlik teklif olur.
- **En düşük fiyat:** teklif kabul edilmezse su kaybolmaz. Aynı suyun, planın boş saatlerinden en pahalılarında
  getireceği ortalama gelir en düşük fiyattır; start gideri eklenir. Göl dolduktan sonraki saatlere yalnız gölde yer
  bulan su taşınır, savaktan akacak pay sıfır sayılır.
- Bu değer diğer teklifler kabul edilmiş sayılarak her teklif için ayrı bulunur. Dönemin sonundan sonrası görülmez,
  bu yüzden haftalık plan önerilir.
- Uygulama teklifi EPİAŞ'a göndermez.

## Plan ve gerçek

Onaylanan günün saatlik planı saklanır, kullanıcı sayaç değerlerini yapıştırır. Planın tamamı gün öncesinde satılmış
sayılır. Eksik üretim `max(PTF, SMF) (1 + k)` ile alınır, fazla üretim `min(PTF, SMF) (1 - l)` ile satılır. 2026
katsayıları ([EPDK 14030 sayılı karar](https://www.lexpera.com.tr/resmi-gazete/metin/enerji-piyasasi-duzenleme-kurulunun-11-12-2025-tarihli-ve-14030-sayili-karari-33122)):

| Sistem | l | k |
| --- | --- | --- |
| Açık | 0,03 | 0,06 |
| Fazla | 0,06 | 0,03 |
| Dengede | 0,03 | 0,03 |

Sistemin yönü SMF ile PTF'nin farkından çıkarılır; bu yaklaşımdır. Dengeleme grubu, GİP işlemleri ve KÜPST yoktur.
2027 katsayıları ayrıca denetlenmelidir.

## Bakım zamanı

Yılın her haftası için yıllık su planı (0008), bir ünite kapalıyken yeniden çözülür. Yıl ortalama yağışlı, düşü
sabittir; kurak veya sulu yılda ucuz dönem kayabilir.

## Fizibilite raporu

"Karar" ekranının sonuçları ve santralin ölçüleri tek HTML dosyasına yazılır. Tarayıcıdan PDF olarak kaydedilebilir.

## Bilerek yapılmayanlar

GİP emirleri ve 15 dakikalık plan, birden çok santralin ortak teklifi, SCADA bağlantısı ve kullanıcı yetkileri yoktur.
Yağış belirsizliğiyle uzun dönem göl politikası da sıradaki adaylardandır.
