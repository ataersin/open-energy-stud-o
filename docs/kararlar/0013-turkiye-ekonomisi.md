# 0013: Türkiye'de kredi, YEKDEM, enflasyon ve bedeller

"Kredi ve YEKDEM" ekranı, fizibilitenin yıllık üretim ve maliyetini alıp yıl yıl para akışını çıkarır.

## Hesap

- Tutarlar o yılın TL'siyle hesaplanır, sonuç enflasyondan arındırılıp bugünün TL'siyle verilir.
- Kur: önceki kur x (1 + TL enflasyonu) / (1 + dolar enflasyonu) x (1 + reel değişim).
- Kredi: inşaatta faiz borca eklenir, işletmede ana para eşit taksitle ödenir. Dolar kredisinin kur farkı giderdir.
- İnşaat döneminde borcun faizi ve kur farkı aktife eklenir, amortismanla gider olur. 24.12.2026'dan önce kur farkı
  hiçbir yerde gider sayılmıyordu; vergi olduğundan biraz yüksek çıkıyordu (#45). Bu, vergi
  hesabı için kabulümüzdür (VUK 163 sayılı tebliğ). TFRS'de (TMS 23) kur farkının yalnız faiz düzeltmesi sayılan kısmı eklenir.
- Vergi: gelir - işletme - bedeller - faiz - kur farkı - amortisman. Zarar 5 yıl devreder. KDV ve ÖTV yoktur.
- Amortisman tarihî bedelle ayrılır; yeniden değerleme varsayılan olarak kapalıdır.
- Borç karşılama oranı: vergiden sonra kalan para / o yılın taksit ve faizi. 1,20 sınırı bizim kabulümüzdür.
- YEKDEM: 10 yıl; fiyat %60 kur, %40 enflasyonla güncellenir ve dolar taban-tavanını aşamaz. Yönetmelikteki
  aylık formülün (ÜFE %25, TÜFE %15, dolar %30, avro %30) yıllık sadeleşmesidir: avro dolarla, ÜFE TÜFE ile aynı sayılır.
- Yerli aksam desteği 5 yıl sürer ve TÜFE ile artar.
- 2030'dan sonra açılan santralde YEKDEM hesaplanmaz.

## Değerler ve kaynakları (23.12.2026'da bakıldı)

| Değer | Sayı | Kaynak |
|---|---|---|
| YEKDEM, Aralık 2026 | rezervuarlı 4.035,8, nehir 3.783,5, yerli aksam 807,2 TL/MWh | enerjiajansi.com.tr |
| Taban ve tavan | rezervuarlı 67,5-82,5, nehir 63-77 USD/MWh; güncelleme ağırlıkları | tskb.com.tr, 7189 sayılı karar özeti |
| Enflasyon | 12 ay %24,1, 24 ay %18,6, 5 yıl %12,3 | TCMB Piyasa Katılımcıları Anketi, forbes.com.tr |
| DSİ havza izleme bedeli | 19,44 TL/MWh | yesilhaber.net |
| İletim ve sistem işletim | 109,68 + 60,71 TL/MWh; sabit 123.430-273.224 TL/MW-yıl | enoptimal.com (ikincil kaynak, EPDK 14204) |
| Kurumlar vergisi | %25 | ekonomigazetesi.com |

Varsayım olanlar: 10. yıldan sonraki enflasyon %8, dolar enflasyonu %2,5, kredi payı %70, dolar faizi %9, vade 10 yıl,
sabit iletim bedeli 185.000 TL/MW-yıl. DSİ kaynak katkı payı ihaleye bağlıdır, bilinene kadar 0 kalır.
Sanayi sicil belgeli üreticiye indirimli verginin elektrik üretimini kapsayıp kapsamadığı doğrulanmadı; uygulanmaz.

## Sınama

Enflasyon, kur, bedel ve kredi sıfırlanınca sonuç 0002'deki hesapla aynıdır. Vergisiz durumda faiz iskonto oranına
eşitse NPV kredi payından bağımsız çıkar (Modigliani-Miller). İki yıllık kredi örneği elle hesaplandı.
