# 0012: Boruda türbülanslı akış ve su darbesi

Tarih: 2026-12-23. Durum: geçerli. Ön tasarım içindir; boru projesi yerine geçmez.

## Düşü kaybı

```
Re = V D / nu
sürtünme = f (L / D) V^2 / 2g        yerel = K V^2 / 2g
türbülanslı (Re > 4000): 1 / kök f = -2 log10( e / 3,7D + 2,51 / (Re kök f) )     Colebrook-White
laminer (Re < 2300): f = 64 / Re      arada doğrusal geçiş
```

- Viskozite su sıcaklığından gelir: mu = 2,414e-5 x 10^(247,8 / (T - 140)), T kelvin.
- Kayıp borudan geçen gerçek debide hesaplanır. Kaybı elle yazan modelde kayıp debinin karesiyle azalır.
- Yerel kayıp katsayıları yaygın ders kitabı değerleridir: keskin ağız 0,5, yuvarlak ağız 0,1, dirsek 0,2,
  açık kelebek vana 0,3. K yazılmamış eski modellerde sıfırdır.
- Fizibilite ve Tasarım aynı pürüzlülüğü, K'yi ve sıcaklığı kullanır.

## Su darbesi

Boru ağzında sabit seviye, altta açıklığı doğrusal kapanan vana ile iki kısmi türevli denklem karakteristikler
yöntemiyle çözülür (40 parça). Dalga hızı: `a = kök( K/rho / (1 + K D / (E e)) )`, K = 2,07 GPa, çelik
E = 206 GPa. Et kalınlığı yazılmazsa statik basınç + %30 darbe payı ve en az (D + 0,5) / 400 ile bulunur.

Ekrandaki uyarılar: basınç artışı brüt düşünün %30'unu geçerse, borudaki basınç -7 m'nin altına inerse,
suyun hızlanma süresi `L V / g H` 3 saniyeyi geçerse.

Sınırlar: boru tek çap ve düz eğimdir. Buharlaşma ve kolon kopması modellenmez, yalnız uyarılır. Türbin kanatları
vana gibi kabul edilir; devir artışı ve denge bacası salınımı hesaplanmaz.

## Sınama

- Colebrook kökü SciPy `brentq` ile; ani kapanma Joukowsky formülüyle (`a V / g`); ağır kapanma, sıkışmayan su
  kolonunun ayrı çözülen adi diferansiyel denklemiyle karşılaştırıldı.
