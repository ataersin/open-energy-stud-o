# 0010: Düşünün göl seviyesiyle değişmesi

Tarih: 2026-12-23. Durum: geçerli. Şimdilik yalnız işletme takviminde ve tek santralde kullanılır. "Çalıştır"
düğmesi, kaskat ve rapor hâlâ sabit düşüyle hesaplar. Fizibilite ve tasarım: `0011-piyasa-fikirleri.md`.

## Hesap

- Düşü eğrisi `[[hacim hm3, düşü m], ...]`: göl seviyesi ile kuyruk suyu arasındaki fark, boru kaybından önce.
  Haritadan gelen kot-hacim eğrisinden, yoksa V vadi kabulünden (hacim, derinliğin 2,5 üssü) üretilir.
- Bir adımın düşüsü, adım başındaki ve sonundaki hacmin ortalamasındaki değerdir.
- Kuyruk suyu seviyesi sabittir. Türbinin geçirebildiği en büyük debi düşüyle değişmez. Gerçekte ikisi de değişir.

## Plan

Planlayıcı düşüyü sabit aldığı için aynı planlayıcı düzeltilmiş fiyatla yeniden çalıştırılır:

```
düzeltilmiş fiyat(t) = fiyat(t) x düşü(t) / net_dusu - su_degeri(t) / (1 hm3'ün net_dusu'daki enerjisi, MWh)
su_degeri(t) = o adımdan sonraki adımlarda, 1 hm3 fazla suyun düşüyü artırarak getireceği gelir, TL/hm3
```

Fiyat her turda öncekiyle ortalanır; 240 adıma kadar dört, daha uzunda iki tur yapılır. Her turun planı
değişken düşüyle yeniden hesaplanır ve gerçek geliri en yüksek olan seçilir. İlk aday sabit düşü planıdır, bu
yüzden sonuç ondan kötü olamaz. Bu bir yaklaşıktır, en iyi olduğu kanıtlanmaz.

## Sınama

Hacmi ızgaraya bölen, ayrı yazılmış bir dinamik programlama çözücüsüyle karşılaştırıldı (türbin kuralları
olmadan, 24 adım, rastgele uydurma veri):

- 4.001 hacim noktasıyla 8 örnekte plan, ızgaralı çözümün geliriyle aynı veya en çok %0,6 üstündeydi. Üstünde
  olması ızgaranın kabalığındandır.
- Aynı örneklerde sabit düşü planının geliri ortalama %1,5, en kötü örnekte %7,9 düşüktü.

## Neden bu karar?

Seçili saatin açıklaması plandaki fiyat, hacim, savak ve çalışma serilerinden kuralla yazılır; yeni bir
eniyileme yapmaz. Göl dolmadan ulaşılabilen saatlerin fiyatlarına bakar. Birden çok neden varsa en belirgin
olanı söyler.
