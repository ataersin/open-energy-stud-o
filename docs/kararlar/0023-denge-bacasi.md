# 0023: Denge bacası ve su darbesinin görseli

- **Kütle salınımı:** tüneldeki suyun hareketi ile bacanın dolup boşalması birlikte, dördüncü dereceden Runge-Kutta ile
  çözülür. Tünel kaybı Manning ile bulunur. Üç olay hesaplanır: tam kapanma, tam açılma, yarım yükten tam yüke.
- Yük alırken regülatör gücü sabit tutar: düşü azalınca debi en çok %20 artar.
- **En küçük kesit (Thoma):** `F = L f / (2 g b H)`, tünel kaybı `b V²`. Önerilen çap bunun 1,6 katı kesittir; tünel
  çapından küçük olmaz.
- **Su darbesi:** baca serbest su yüzeyi olduğundan dalganın baca ile türbin arasında kaldığı varsayılır. Bacalı ve
  bacasız basınç artışı 0012'deki yöntemle karşılaştırılır; yerel kayıplar burada sayılmaz.
- "Gerekli görünüyor" kararı: suyun hızlanma süresi 3 saniyeyi veya basınç artışı %30'u geçerse. Ön değerlendirmedir.
- Bacanın ağzındaki daralma, hava kaybı, art arda gelen olaylar ve göl seviyesinin değişimi yoktur.

Sınama: [İTÜ ders notundaki](https://web.itu.edu.tr/~bulu/hyroelectic_power_files/lecture_notes_11.pdf) iki çözülmüş
örnek (sürtünmesiz 20,2 m; sürtünmeli 12,1 m tepe ve -8,8 m dip) ve Thoma sınırının altında büyüyen, üstünde sönen
salınım.
