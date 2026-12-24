# 0027: Sayı girişi, SCADA ölçümü ve ekrandaki güç

## Sayı girişi

- `12.345` gibi tek noktadan sonra üç basamaklı yazı belirsizdir: 12345 veya 12,345 olabilir. Ekranda, PTF
  yapıştırmada ve SCADA dosyasında kabul edilmez; iki yazılış da kullanıcıya gösterilir.
- `1.234,5`, `1,234.5`, `1.234.567`, `1234.5` ve `0.500` belirsiz değildir. Tek virgül ondalıktır: `12,345`.
- Gaz fiyatı ile MW cinsinden talep, yük, rüzgâr ve güneş sütunlarında nokta binliktir (`14.000` on dört bindir).
- SCADA dosyasında ondalık ayırıcı, sütundaki öbür değerlerden bulunur. Virgülle ayrılmış dosyada ondalık noktadır.
  Bulunamazsa ölçüm okunmaz; kullanıcı ayırıcıyı ekranda seçer.
- Noktalı virgüllü senaryo dosyasında noktalı sayı önceden olduğu gibi hiç kabul edilmez.

## SCADA ölçümü

- Ölçüm yalnız okunduğu proje, santral ve bağlantı ayarı için geçerlidir. Biri değişirse, okuma sürüyor olsa da atılır.
- 15 dakikadan eski veya bilgisayar saatinden 5 dakikadan çok ileride olan ölçüm plana yazılmaz.
- Plana, düğmeye basılan an değil ölçümün alındığı gün ve saat yazılır.
- Uydurma (deneme) ölçüm ancak ayrıca onaylanırsa yazılır.
- Dosyadan okumada ölçüm zamanı dosyanın değiştirilme zamanıdır. Dosya eski veriyle yeniden yazılır veya kopyalanırsa
  yaş denetimi bunu fark etmez.

## Ekrandaki güç

- Kurulu güç hesap motorundan (`makine.kurulu_guc_mw`) gelir: anma düşüsünde, boru kaybı ve verim eğrisiyle
  ulaşılabilen en büyük güçtür, iletim kaybından öncedir. Ekranda ayrı güç formülü yoktur.
- Hat kaybı ve "Suyun gücü nereye gidiyor?" grafiği de bu motorun değerlerini kullanır.
- Haritadaki ilk boyutlandırma ve yeni santral sihirbazı, türbin seçilmeden önce yaklaşık güç formülü kullanır.
