# 0027: Sayı girişi, SCADA ölçümü ve ekrandaki güç

## Sayı girişi

- `12.345` gibi tek noktadan sonra üç basamaklı yazı belirsizdir: 12345 veya 12,345 olabilir. Ekranda, PTF
  yapıştırmada ve SCADA dosyasında kabul edilmez; iki yazılış da kullanıcıya gösterilir.
- `1.234,5`, `1,234.5`, `1.234.567`, `1234.5` ve `0.500` belirsiz değildir. Tek virgül ondalıktır: `12,345`.
- Gaz fiyatı ile MW cinsinden talep, yük, rüzgâr ve güneş sütunlarında nokta binliktir (`14.000` on dört bindir).
- Yapıştırılan metinde fiyat, tarih ve saatten sonraki ilk alandır; boş veya
  bozuksa yandaki sütuna geçilmez, satır numarasıyla reddedilir. Hücrenin tamamı okunur: `.5` 0,5 olur, `1e+` satır numarasıyla reddedilir.
- Binlik ayırıcı yalnız doğru yerdeyse kabul edilir. `12.34,5`, `1,2,3` ve sonsuza taşan `1e999` sayı değildir.
  Ekran (`sayioku.js`) ve Python (`sayi.py`) aynı örnek listesiyle sınanır.
- SCADA dosyasında ondalık ayırıcı, sütundaki öbür değerlerden bulunur; `12.345` ve `12,345` kanıt sayılmaz. Virgülle
  ayrılmış dosyada ondalık noktadır. Kanıt yoksa belirsiz değer, kanıtlar çelişiyorsa sütunun tamamı okunmaz; iki durumun
  mesajı ayrıdır ve kullanıcı ayırıcıyı ekranda seçebilir. Seçilen ayırıcıya uymayan değer okunmaz.
- Noktalı virgüllü senaryo dosyasında noktalı sayı önceden olduğu gibi hiç kabul edilmez.

## SCADA ölçümü

- Ölçüm yalnız okunduğu proje, santral ve bağlantı ayarı için geçerlidir. Biri değişirse, okuma sürüyor olsa da atılır.
- 15 dakikadan eski veya bilgisayar saatinden 5 dakikadan çok ileride olan ölçüm plana yazılmaz.
- Plana, düğmeye basılan an değil ölçümün alındığı gün ve saat yazılır.
- Uydurma (deneme) ölçüm ancak ayrıca onaylanırsa yazılır.
- Dosyada zaman sütunu seçilirse ölçüm zamanı oradan okunur: gün önce gelir, tarih ve saat birlikte olmalıdır. Yazıda
  saat dilimi varsa o, yoksa ekranda seçilen (Türkiye veya UTC) geçerlidir. Okunamayan zaman tahmin edilmez, ölçüm alınmaz.
- Zaman sütunu seçilmezse dosyanın yazıldığı an kullanılır, Modbus'ta okuma anı kullanılır. İkisi de ölçüm zamanı
  değildir; böyle bir ölçüm plana ancak her seferinde ayrıca onaylanırsa yazılır.
- Kalite sütunu seçilirse yalnız iyi sayılan değerler (başlangıçta GOOD, OK, İYİ, 192) okunur.
- Son okuma başarısızsa (kötü kalite dahil) önceki ölçüm ekranda kalır ama plana yazılamaz.
- Plana yazılan ölçümün kaynağı, zamanı, zamanın doğrulanıp doğrulanmadığı ve kalitesi gün içi planda görünür.
- Plana yazılan gün ve saat Türkiye saatidir (UTC+3); bilgisayarın saat dilimi sonucu değiştirmez.
- Her okumanın sıra numarası vardır. Santral değişip geri dönülse bile önceki isteğin geciken yanıtı kullanılmaz.

## Ekrandaki güç

- Üç güç ayrı yazılır. **Hesaplanan en büyük güç** motordan (`makine.kurulu_guc_mw`) gelir. **Etiket gücü** kullanıcının
  yazdığı üretici değeridir ve hesaba girmez; ikisi %5'ten çok ayrılırsa uyarı çıkar. **Hesaplanan en büyük
  net güç** iletim kaybından sonradır ve o da motordan (`makine.net_guc_mw`) gelir.
- Hesaplanan en büyük güç: anma düşüsünde, boru kaybı ve verim eğrisiyle
  ulaşılabilen en büyük güçtür, iletim kaybından öncedir. Ekranda ayrı güç formülü yoktur.
- Hat kaybı ve "Suyun gücü nereye gidiyor?" grafiği de bu motorun değerlerini kullanır.
- Haritadaki ilk boyutlandırma ve yeni santral sihirbazı, türbin seçilmeden önce yaklaşık güç formülü kullanır.
