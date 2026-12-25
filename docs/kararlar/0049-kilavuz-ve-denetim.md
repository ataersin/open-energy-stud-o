# 0049: Kılavuz, "?" yardımı, model denetimi, harita katmanları ve senaryo grafikleri

## "?" yardımı (`web/alanbilgi.js`)

- Sayı kutularında değerin ne olduğu, alışılmış aralığı ve aralığın dayanağı yazar. Belirli bir yayına bağlanamayan aralık
  "yaygın mühendislik kabulü" diye yazılır; kaynaklı gibi gösterilmez.
- Aralık dışındaki değer kabul edilir, yalnız uyarılır. Hesabı durduran sınırlar kutunun kendi alt ve üst sınırıdır.

## Model denetimi (`web/denetci.js`)

- Hata: hesabı durduran veya anlamsız yapan çelişki (başlangıç hacmi göle sığmıyor, gelen su sıfır, motor modeli reddediyor).
- Uyarı: eksik değer, birbirini tutmayan değer veya alışılmış aralığın dışı. Bilgi: ekranların önerileri.
- Aralıklar "?" yardımındakilerle aynı listeden gelir. Girdinin ölçüme uygunluğu denetlenmez; ekran bunu yazar.

## Kılavuz (`web/kilavuz.js`)

- İnternetsiz açılır; F1 açık ekranın maddesine gider. Formüller motorun kayıtlarından (0032) okunur, elle kopyalanmaz.
- Menüdeki her ekranın kılavuzda maddesi olmalıdır; ekran testi bunu denetler.

## Harita katmanları (`web/katman.js`)

- Eşyükselti eğrileri haritadaki yükseklik karosundan, iki pikselde bir örneklenerek çizilir: yakınlığa göre 200, 100, 50 veya 20 m.
  Göz içindir; baraj ve göl hesabı kendi arazi ağını kullanır.
- Uzaklık ölçümü basılan noktalar arasındaki kuş uçuşu (büyük daire) uzaklıkların toplamıdır.

## Senaryo grafikleri (`web/senaryo.js`, `web/kosular.js`)

- Yalnız zamanları birebir aynı sonuçlar üst üste çizilir veya farkı alınır.
- Plan ve kârlılık kıyası, her senaryonun aynı türdeki son çalıştırmasının kayıtlı özetidir; yeniden hesap yapılmaz.
