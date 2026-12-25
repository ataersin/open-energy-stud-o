# 0046: Menülü mühendislik arayüzü

## Komutlar

- Menü, araç çubuğu, klavye kısayolları ve komut arama (Ctrl+K) tek listeden çalışır: `komutlar.js`, `KOMUTLAR`.
  Yeni bir işlem önce buraya yazılır. Bir komut o an yapılamıyorsa her yerde soluk görünür.
- Bütün ekranlar menüdedir; test, ekran listesiyle menüyü karşılaştırır.
- Ctrl+Z ve Ctrl+Y modeli geri alır ve yineler. Kutuda bitmemiş yazı varken yazıyı geri alır. Her senaryonun geçmişi
  ayrıdır, son 100 değişiklik tutulur.

## Görünüm

- Bütün renkler `tema.css` içindedir. Ekranlar yalnız oradaki değişkenleri kullanır; tuvale çizenler `BOYA` renklerini alır.
- Koyu temada kendi zemini olan çizimler (kesit, harita, türbin) açık kalır.
- Test, iki temada yazı ile zemin karşıtlığının en az 3 olmasını ister.
- Tema ve işlem kaydının açık olup olmadığı bu bilgisayarda `tercihler.json` dosyasında durur, projeye yazılmaz.

## Göstergeler ve işlem kaydı

- Üstteki göstergeler yalnız şimdiki girdinin sonucunu yazar. Girdi değişince eski sayı kalmaz, çizgi görünür.
- İşlem kaydı uygulamanın bütün iletilerini saatiyle tutar. Pencere kapanınca silinir.

## Uzun hesaplar

- Plan, kârlılık, boyut taraması ve simülasyon alt çubukta süresiyle görünür ve durdurulabilir. Durdurma, çözücünün
  sıradaki çağrısında geçerli olur; ekran beklemeden eski hâline döner.
- Boyut taraması biten ve denenecek seçenek sayısını bildirir. Toplam üst sınırdır: olmayacak boyutlar atlanır.
- Haritada akarsu çizimi ile baraj hesabı aynı arazi ağını isteyince ağ bir kez çözülür.
