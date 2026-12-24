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

Onaylanan günün saatlik planı saklanır, kullanıcı sayaç değerlerini yapıştırır. Başka işlem yazılmazsa planın tamamı gün
öncesinde satılmış sayılır. Para kalemleri, katsayılar ve tarihleri: [0034](0034-piyasa-kurallari.md).

## Bakım zamanı

Yılın her haftası için yıllık su planı (0008), bir ünite kapalıyken yeniden çözülür. Yıl ortalama yağışlı, düşü
sabittir; kurak veya sulu yılda ucuz dönem kayabilir.

## Fizibilite raporu

"Karar" ekranının sonuçları ve santralin ölçüleri tek HTML dosyasına yazılır. Tarayıcıdan PDF olarak kaydedilebilir.

## Bilerek yapılmayanlar

GİP'te işlem ve ortak teklif 0020'de eklendi. 15 dakikalık plan, SCADA bağlantısı ve kullanıcı yetkileri yoktur.
Yağış belirsizliğiyle uzun dönem göl politikası da sıradaki adaylardandır.
