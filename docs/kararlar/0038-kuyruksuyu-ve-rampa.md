# 38. Üretim planında kuyruksuyu ve debi değişim hızı

Tarih: 2026-12-25. Durum: geçerli (#44). Yıllık hesaptaki kuyruksuyu (0021) saatlik, günlük ve gün içi planlara da girer.

## Kuyruksuyu

- Santral çıkışındaki dere dikdörtgen kesitli sayılır. Su derinliği `y`, Manning denkleminden bulunur:
  `Q = B·y · (B·y / (B + 2y))^(2/3) · √S / n`.
- Modeldeki düşü, derede ortalama akış varken geçerlidir. Türbinden daha çok su geçince su yüzü yükselir ve düşü
  `Δ = y(Q) − y(Q₀)` kadar azalır. Ortalamadan az suda düşü artışı sayılmaz (`Δ = 0`), sonuç biraz temkinli kalır.
- Net düşü, boru kaybı ve `Δ` düşülünce kalandır. Güç eğrisi, ünite düşü sınırları, ünite paylaşımı ve hesap izi aynı
  net düşüyü kullanır.
- Dere genişliği, eğimi ve pürüzlülüğü Göl kotları ekranındadır. Genişlik yazılmazsa `4,8 √Q` ile kestirilir.
- Bütün üniteler Pelton ise `Δ = 0`: çark kuyruksuyunun üstünde, havada döner. Yıllık hesap da aynı kuralı kullanır.
- Farklı ünitelerde verim, düşü sınırı ve etiket gücü, kuyruksuyu düşülmüş net düşüyle okunur.
- Ayarlardaki "sabit düşü" seçilirse göl seviyesi gibi kuyruksuyu da hesaba katılmaz.
- Savaklanan su, can suyu, yandan katılan dere, aşağıdaki barajın kabartması ve suyun yayılma süresi sayılmaz.
- Türbin seçilmemişse (sabit verimli doğrusal model) kuyruksuyu hesaplanmaz.

## Debi değişim hızı

- İsteğe bağlıdır; boş bırakılırsa sınır yoktur. Aşağıdaki derede suyun aniden yükselmesini veya çekilmesini önlemek için
  kullanılır. İzin verilen değer santralin işletme talimatından yazılır; uygulama bir değer önermez.
- Sınır, çalışan ünitelerin en az debilerinin üstündeki suya uygulanır: bu miktar saatte en çok `R` m³/s değişir. Açılan
  ünite en az debisine, duracak ünite en az debisinden sıfıra bir adımda geçebilir; yoksa hiçbir ünite açılamazdı.
- Bu yüzden toplam debi, ünite açılıp kapanırken `R` artı o ünitenin en az debisi kadar değişebilir.
- Dönemden önceki debi bilinmediği için ilk adım bağlanmaz. Savak ve can suyu sınıra girmez.
- Gün içi denemede yenilenen planın ilk saati, bir önceki saatte gerçekten geçen debiden sürer. Su
  yetmez veya göl dolarsa sınır aşılabilir; böyle saatler sayılıp ekranda yazılır. Yıllık hesaplar sınırı kullanmaz.
- Üniteler dakikalar içinde yüklenebildiği için saatlik planda ayrıca MW sınırı yoktur; dakikalık yük değişimi 15
  dakikalık programdadır (0024).

## Doğrulama

- `B = 20 m`, `√S / n = 1`: 1 m derinlikte 18,771 m³/s, 2 m derinlikte 56,229 m³/s. Q₀ birincisiyken tam debide `Δ = 1 m`.
- 50 m düşü, 0,9 verim: güç `9,81 · 56,229 · 49 · 0,9 / 1000` MW. Yıllık ve saatlik hesap aynı gücü verir.
- Hesap izindeki `Δ`, motordan ayrı bir yinelemeyle bulunur.
- Debi sınırı: 5 saatte bütün açık-kapalı dizileri, her biri ayrı bir doğrusal programla sayılmıştır; plan aynı geliri verir.
