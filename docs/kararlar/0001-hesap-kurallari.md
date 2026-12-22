# 1. Hesap kuralları: tek santral

Tarih: 2026-12-22. Durum: geçerli. Kod bu belgeye uyar; kural değişirse önce bu belge değişir.

## Zaman

- Bir seri `T` adımdan oluşur. Adım süresi `dt` saattir ve parametredir (1 veya 0,25 gibi).
- Zaman damgası adımın başlangıcıdır ve UTC+03:00 ile yazılır.
- Debi, güç ve fiyat adım boyunca sabittir. Hacim `V[t]`, adımın **sonundaki** hacimdir.

## Denklemler

| Büyüklük | Denklem | Birim |
| --- | --- | --- |
| Güç | `P = 1000 × 9,81 × q × H × η / 10⁶` | MW |
| Enerji | `P × dt` | MWh |
| Gelir | `P × dt × fiyat` | TL |
| Hacim | `V[t] = V[t-1] + 0,0036 × dt × (giriş − bırakılan)` | hm³ |

`0,0036`, 1 m³/s debinin bir saatteki hm³ karşılığıdır (3600 / 10⁶).

Bırakılan su, can suyunun türbinden geçip geçmediğine göre değişir:

- **Baypas** (varsayılan): `türbin + savak + can suyu`. Can suyu elektrik üretmez.
- **Türbin**: `türbin + savak`. Bu toplam her adımda en az can suyu kadar olmalıdır.

## Sınırlar

- Türbin debisi 0 ile en büyük türbin debisi arasındadır.
- Hacim her adımın sonunda en az ve en çok hacim arasındadır.
- Son hacim en az başlangıç hacmi kadardır. Kullanıcı başka bir değer yazabilir. Bu sınır olmazsa
  plan rezervuarı boşaltır ve geliri yapay olarak yükseltir.
- Savak kapasitesi isteğe bağlıdır. Yazılmazsa sınırsızdır.

## Birden çok en iyi plan varsa

Fiyat sıfır olduğunda aynı geliri veren çok sayıda plan bulunur. Seçim sırayla yapılır:

1. En yüksek gelir
2. En az savaklanan su
3. En yüksek son hacim

Aynı fiyatlı saatler arasındaki dağılım yine de tek olmayabilir. Bu yüzden testler saatlik debiyi
değil geliri, toplam enerjiyi, savaklanan suyu, son hacmi ve sınırları karşılaştırır.

Fiyatın işareti kısıtlanmaz. Fiyat negatifse plan üretimi azaltır.

## Çözüm yoksa

Program yalnız "çözüm yok" demez. Sınırları en az ihlal eden durumu bulur ve eksiği söyler. Önce son
hacim koşulu gevşetilir; can suyu ve savak kapasitesi ancak bu yetmezse gevşetilir. Eksik can suyu
ve savak aşımı saatlere dağıtılırken en büyük saatlik değer en küçük tutulur.

## Bilinen basitleştirmeler

- **Net düşü ve verim sabittir.** Rezervuar seviyesi ve debiyle değişmez.
- **En küçük türbin debisi yoktur.** Can suyunun türbinlenmesinden hesaplanan ek gelir, türbinin çok
  düşük debide tam düşü ve aynı verimle çalıştığını varsayar. Türbinin alt sınırı varsa veya can
  suyunun regülatörden bırakılması zorunluysa bu gelir oluşmaz.
- Ünite açma kapama, rampa sınırı, bakım, buharlaşma ve sızma hesaba katılmaz.
- Fiyatın önceden bilindiği varsayılır. Gerçek fiyatlarla bulunan gelir bir **üst sınırdır**.
- Can suyu miktarı kullanıcının girdisidir. Program yasal miktarı hesaplamaz.
