# 0034: Tarihli piyasa kuralları ve gün sonu uzlaştırması

Tarih: 2026-12-24. Kod: `src/hesplan/uzlastirma.py`; ekran: Piyasa, Plan ve gerçek. İş: #45.

## Kural kaydı

- Her kuralın ilk günü, biliniyorsa son günü, denetlendiği son gün, dayanağı ve bağlantısı vardır. Hesap günün tarihine göre
  kuralı seçer.
- O gün için kural yoksa veya denetlenmemişse en yakın dönemin kuralı kullanılır ve ekranda uyarı çıkar. 2027'nin bütün
  günleri şu an böyledir: 2027 için yeni k ve l kararı bulunamadı.
- Mevzuat değişince eski kayıt silinmez; bitişi yazılır, yenisi eklenir.

| Kural | Dönem | Değer | Dayanak |
| --- | --- | --- | --- |
| k ve l | 1.1.2026 | açıkta k 0,06, l 0,03; fazlada k 0,03, l 0,06; dengede 0,03 | EPDK 14030 |
| V | 31.10.2026'ya kadar | 150 TL/MWh, başlangıç günü bilinmiyor | [sözlük](https://frekansenerji.com/sozluk/), ikincil |
| V | 1.11.2026 | 100 TL/MWh | [EPDK 14911](https://www.enerjigunlugu.net/epdkdan-dengesizlik-hesabina-100-tlmwh-duzenlemesi-70251h.htm), ikincil |
| KÜPST | 1.11.2026 | tolerans %5; fiyat katsayısı 0,03 | [EPDK 14907](https://www.enerjigunlugu.net/epdk-uretim-sapmalarinda-yeni-hesaplama-belirledi-70247h.htm), ikincil; katsayı 13025 sayılı karardan |

Resmî Gazete ve mevzuat.gov.tr bu geliştirme ortamından açılamadı. "İkincil" yazanlar resmî metinden denetlenmelidir.

## Hesap (saat başına)

- `fark = üretim − (GÖP + GİP + ikili + yük alma − yük atma)`. Satış artı, alış eksidir. Yerine getirilen talimat
  dengesizlik sayılmaz. DUY madde 111'in 5.12.2026'da değişen formülü görsel olarak yayımlandığı için okunamadı; bu işaretler
  enerji dengesinden çıkarılmıştır.
- Eksik üretim: `fark × max(V, PTF, SMF) × (1 + k)`. Fazla üretim: `fark × min(PTF, SMF) × (1 − l)`.
- Sistemin yönü resmî olarak net talimat hacminden bulunur. Burada SMF ile PTF'nin farkından çıkarılır; bu yaklaşımdır.
- Talimatın fiyatı yazılmazsa SMF'dir. Kısıt gibi başka nedenle verilen talimatlarda fiyat farklıdır, elle yazılır.
- KÜPST: `max(0, |üretim − (KGÜP + yük alma − yük atma)| − 0,05 × KGÜP) × max(PTF, SMF) × 0,03`. Toleransın KGÜP'ün yüzdesi
  olduğu kabulümüzdür; hesap yönteminin resmî metni okunamadı.
- Plan geliri + fiyat etkisi + üretim etkisi + öbür işlemler − dengesizlik bedeli − KÜPST = gerçekleşen gelir.

## Tahmin ile gerçek ayrımı

Plan geliri tahmindir; "Paranın kalemleri" ise kullanıcının yazdığı gerçekleşen değerlerden bulunur. Kesin uzlaştırma EPİAŞ'ındır.
Dengeleme grubu paylaşımı (2026'da %5, 2027'de %4,9 sınırı), vadeli piyasa, işlem ücretleri, KDV ve geriye dönük düzeltme yoktur.
Uygulama teklif, talimat veya bildirim göndermez.

## EPİAŞ verisi

Her serinin alınma zamanı saklanır. Piyasa ekranı birimi, dönemi, saat dilimini, boş saatleri ve şüpheli değerleri (eksi değer
veya azami fiyatı aşan PTF) gösterir. Boş saat doldurulmaz.
