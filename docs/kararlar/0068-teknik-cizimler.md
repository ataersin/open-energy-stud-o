# 0068: Ölçülü teknik çizimler ve gizlenebilen açıklamalar

Kod: `web/teknikcizim.js`. Ata daha profesyonel çizim istedi (0066, 5. madde).

| Çizim | Ekran | Ölçülü olan | Temsili olan |
| --- | --- | --- | --- |
| Su yolu boy kesiti | Su yolu ve boru | Kotlar, boru ve tünel boyu, düşüler, kayıp, enerji ve basınç çizgisi | Santral binası, dağın biçimi, çok uzun yolda gövde genişliği |
| Gövde en kesiti | Gövde hesabı | Bütün ölçüler; yatay ve düşey ölçek aynı | Kil çekirdek |
| Türbin kesiti | Türbinin içi | Çark çapı, devir, kuyruk suyunun sınır konumu (yazıyla) | Salyangoz, emme borusu, mil ve kanat oranları |

- Boy kesitinde düşey ölçek yataydan farklıdır; kaç katı olduğu çizimin altında yazar. Boru ile tünelin yatay uzunluğu ayrı ayrı,
  kendi boyundan ve iki ucunun kot farkından bulunur. Yazılan boy bu farktan kısaysa yatay ölçek çubuğu çizilmez, çizimde yatay
  uzunlukların temsili olduğu yazar. Göl, düşünün tanımlandığı orta seviyededir; bu yüzden brüt düşü ekrandaki düşüyle aynıdır.
- Enerji çizgisi göl seviyesinden yerel kayıp ve sürtünme düşülerek, basınç çizgisi bunun o kesitteki hız yüksekliği (V²/2g) kadar
  altına çizilir; çap tünelden boruya geçerken değiştiği için basınç çizgisi orada basamak yapar. Yerel kaybın tamamı boru ağzında
  gösterilir.
- Deniz seviyesinden kot biliniyorsa o, bilinmiyorsa dere yatağına göre kot yazılır.
- Pelton'da en çok iki meme çizilir; fazlası yazıyla belirtilir.
- **Açıklamalar:** Görünüm menüsündeki "Açıklama yazıları" kapatılınca soluk açıklama paragrafları gizlenir. Uyarı kutuları, tablolar,
  değerler ve hesabın sınırını söyleyen yazılar (`sinirNotu`) gizlenmez. Tercih bilgisayara aittir, projeye yazılmaz.
