# 0021: Göl kotları, kural eğrisi ve yere göre baraj

## Kural eğrisi (aylık işletme bandı)

Yılın her günü için iki sınır, günlük su dengesi geriye doğru yürütülerek bulunur.

- **Alt sınır:** kurak yılda (ortalamanın %60'ı) güvenli debiyi kesintisiz vermeye yetecek en az su. Güvenli debi,
  gölün kurak yılda sağlayabildiği en büyük sabit debinin %70'idir. Oranlar varsayımdır, ekrandan değişir.
- **Üst sınır:** sulu yılda (%150) tam yükle çalışırken gölün taşmaması için bırakılacak boşluk.
- İki sınır çakışırsa alt sınır önceliklidir.
- Yıl benzetiminde göl üst sınırda tam yükle, alt sınırda güvenli debiyle, arada orantılı çalışır. Bu bir kuraldır,
  gelir eniyilemesi değildir.
- "Simülasyon bu aralığın dışına çıkmasın" seçilirse plan, dönemin günlerindeki en geniş aralığı rezervuar sınırı
  olarak kullanır. Az suda tutulması olanaksız sınır, tutulabilen seviyeye kadar gevşetilir.
- Göl birkaç günde doluyorsa mevsimlik bant anlamsızdır, ekran bunu yazar.

## Kotlar

- Göl kotu haritadaki arazi eğrisinden, harita yoksa V vadi kabulünden gelir.
- **Su alma ağzı:** çamurun 50 yılda dolduracağı kotun 1 m üstü. En düşük işletme kotu önerisi buna boru çapını ve
  Gordon'un girdap sınırını ekler: `S / D = 2,27 Fr` (yandan yaklaşım; simetrik yaklaşımda 1,70)
  ([ODTÜ tezi, 2. bölüm](https://etd.lib.metu.edu.tr/upload/12623847/index.pdf)). Çamurun dipten yukarı doldurduğu
  varsayılır.
- **Kuyruksuyu:** dikdörtgen kesitte düzgün akım (Manning). Modeldeki düşü ortalama akıştaki su yüzeyine göre sayılır.
  Dere genişliği yazılmazsa `4,8 √Q` ile kestirilir. Kuyruksuyu yükselmesi üretim planına girmez.
- **Kret:** en yüksek işletme kotu, seçilen taşkındaki yükselme ve hava payının toplamı (0011).

## Yere göre baraj

Yükseklik, türbin debisi ve gövde tipi birlikte denenir; her yükseklikte en yüksek NPV kalır. Üretim ve maliyet
0008'deki hesaptır. Haritadan yer seçilmişse hacim ve düşü o arazinindir. Gövde tipi yalnız maliyetle seçilir; zemin,
deprem ve malzeme etüdü yoktur. Kemer baraj hesaplanmaz, dar vadide yalnız hatırlatılır.
