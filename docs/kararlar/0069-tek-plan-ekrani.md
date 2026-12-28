# 0069: Tek üretim planı ekranı ve kısa menü

Kod: `web/plansecimi.js`, `web/kabuk.js` (`AGAC`), `web/baslangic.js` (`AYNI_EKRAN`, `ESKI_ADLAR`). Kaynak: 0066, 4. madde.

- "Günlük, haftalık, aylık plan" ile "Optimizasyon" tek ekran oldu: **Plan ve optimizasyon**. Süre, zaman adımı ve ünite kuralları
  üstteki tek satırdan seçilir. Hesap motorları değişmedi: Kuralsız, saatlik planı (0009); Kurallı, ünite kurallı planı (0057) çözer.
- Bir saatten kısa adım yalnız ünite kurallarıyla çözülür; kısa adımı seçmek Kurallı'ya geçirir. Kurallı'da "1 saat" seçmek kuralları kapatmaz.
- Çözülebilen süre: Kurallı'da 15 dk 2 gün, 20 dk 3 gün, 30 dk ve 1 saat 7 gün; Kuralsız'da 30 gün. Çözülemeyen süre düğmesi kapalıdır,
  nedenini yazar. Geçişte süre kısalırsa durum satırında söylenir.
- Geçişte süre ve başlangıç günü korunur. Kurallı plan gün içinde başlıyorsa Kuralsız plan ertesi gece yarısı başlar.
  Kurallı ekrana komut aramasından girilirse eskisi gibi kendi kayıtlı süresi ve "şu an" geçerlidir.
- Sol menüde ekranın tek satırı, üstte tek sekmesi vardır; satır son açık olan hâle döner.
- Kısa menü: her zaman görünen satır 29'dan 23'e indi. Geçmiş ve yedek, Suyun değeri, Tarama ve belirsizlik,
  Çalıştırma geçmişi ve Bakım zamanı "İsteğe bağlı" altına geçti. Hiçbir ekran silinmedi.
- Eski ekran adları hem sol menü aramasında hem komut aramasında (Ctrl+K) bulunur.
