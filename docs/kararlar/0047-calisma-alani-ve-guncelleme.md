# 0047: Çalışma alanı, çalıştırma geçmişi, paylaşma ve güncelleme

## Sekmeler ve yan yana ekran (`web/sekmeler.js`)

- Açılan her ekran sekme olur; en çok 9 sekme durur, en eskisi kapanır. Sekmeler projeye yazılmaz.
- F6 ikinci ekranı açar. Harita tek bir tuvale çizdiği için yalnız ana ekranda açılır.
- Aynı ekran iki yanda birden açılamaz. Aynı kimlikli kutu iki yanda varsa yandakinin kimliği değişir.

## Çalıştırma geçmişi (`web/kosular.js`)

- Üretim planı, kârlılık, boyut taraması ve simülasyon bittiğinde zaman, süre, senaryo ve başlıca sonuçlar yazılır (en çok 200).
- Özet projeyle saklanır. Girdilerin tam kopyası yalnız uygulama açıkken bellekte durur (en çok 60); dosya büyümesin diye projeye
  yazılmaz. Kalıcı kopya için senaryo kullanılır.
- "Girdilerine dön" geri alınabilir bir değişikliktir; senaryolara, sonuçlara ve geçmişe dokunmaz.
- Yarıda kesilen hesap yazılmaz. Geçmişe satır eklenmesi "kaydedilmemiş değişiklik" uyarısı çıkarmaz.

## Tek dosya olarak paylaşma (`depo.paylas`)

- Kopya `Paylasilan` klasörüne yazılır; açık proje değişmez.
- SCADA ayarları (cihaz adresi) hiçbir zaman girmez. Sonuçlar istenirse, yüklenen PTF geçmişi ancak açıkça istenirse girer:
  EPİAŞ verisinin yeniden dağıtımı kullanıcının sorumluluğundadır.
- Dosya pencereye sürüklenince, her açılan dosya gibi önce denetlenir.

## Güncelleme (`guncelleme.py`)

- Paketlenirken `surum.json` (kaynak kodun commit'i, yapı numarası, tarih) yazılır. Yayımlanan sürümün commit'i farklıysa yeni sürüm
  vardır.
- Açılışta bakma kapatılabilir. İstek yalnız GitHub'ın sürüm adresine gider; proje bilgisi gönderilmez.
- Kurulum dosyası ancak kullanıcı isteyince iner. Boyutu ve SHA-256 özeti GitHub'ın bildirdiğiyle aynı değilse silinir, kurulmaz.
  Kurulumu da kullanıcı ayrıca onaylar.
- Özet, dosyanın yolda bozulmadığını gösterir; yayımlayanı kanıtlamaz. Kurulum dosyası imzasızdır: Windows'un tanıyacağı imza için
  ücretli bir kod imzalama sertifikası gerekir.
