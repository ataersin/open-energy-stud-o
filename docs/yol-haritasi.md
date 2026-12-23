# Yol haritası

Hedef: CMG ve RUBIS'teki gibi modelin kurulduğu, çalıştırıldığı ve sonuçların grafiklerle incelendiği,
HES simülasyonu ile ekonomik analizi birlikte yapan bir uygulama.

| Aşama | İçerik | Bitti sayılması için |
| --- | --- | --- |
| 1. Hesap çekirdeği | Tek santral simülatörü, saatlik plan, HTML rapor | Elle hesap ve bağımsız çözücü aynı sonucu verir |
| 2. Ekonomik analiz | Yıllık gelir, yatırım ve işletme gideri; NPV, IRR, LCOE, geri ödeme; duyarlılık | Küçük bir nakit akışı elle hesapla, sonuçlar ayrıca SAM ile karşılaştırılır |
| 3. Kaskat | İki santral, suyun ulaşım süresi, yoldaki su | RTC-Tools ile gelir farkı %0,1'in altında veya nedeni açıklanmış |
| 4. Uygulama | Model kurma ekranı, çalıştırma, etkileşimli grafikler, senaryo karşılaştırma | Kod bilmeyen biri kendi senaryosunu kurup sonucu okur |
| 5. Gerçekçi işletme ve harita | Türbin tipleri, ünite aç kapa, boru kaybı; PTF tahmini; haritada baraj kurma, akış tahmini, iletim kaybı, 3B | Haritadan kurulan model elle düzeltmeden planlanır; hata payları ekranda yazar |
| 6. Fizibilite ve işletme takvimi | Mühendislik menüsü, sihirbaz, ön fizibilite, tasarım taraması, hava tahminiyle takvim | Kod bilmeyen biri yeni bir yer için gelir, maliyet ve kararı okur |
| 7. Gerçek fiyat ve RES | EPİAŞ fiyatını kullanıcının kendi hesabıyla alma, PyWake ile rüzgâr | Üst sınır ile gerçekçi plan yan yana |

## Kurallar

- **Çekirdek arayüzü bilmez.** Hesap modülleri ekran, dosya seçici veya grafik kütüphanesi kullanmaz.
  Komut satırı ve uygulama aynı fonksiyonları çağırır.
- **Arayüz yerel bir web sayfasıdır**, kendi penceresinde açılır. Gerekçe: `docs/kararlar/0004-uygulama.md`.
- **Ekonomik analiz planlayıcının gelirini üst sınır sayar.** Gerçekçi gelir için ayrı bir düşürme oranı
  kullanıcıdan istenir. Vergi, kur ve enflasyon varsayımları açık girdi olur.
