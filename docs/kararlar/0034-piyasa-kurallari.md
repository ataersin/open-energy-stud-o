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
| V | 1.11.2026 | 100 TL/MWh | [EPDK 14911](https://www.enerjigunlugu.net/epdkdan-dengesizlik-hesabina-100-tlmwh-duzenlemesi-70251h.htm) |
| B | 1.1.2026 | 100 TL/MWh, başlangıç günü bilinmiyor | DUY madde 110 |
| Azami fiyat | 4.4.2026 (önce 3.400) | 4.500 TL/MWh; fiyat sınırdayken eksik üretime %5 ek | [EPDK 14459](https://www.resmigazete.gov.tr/eskiler/2026/04/20260403.pdf#page=110), DUY madde 110 |
| KÜPST | 1.1.2026 | tolerans %5; katsayı 0,05, ayda 30 veya daha çok arızada 0,08; taban 750 TL/MWh | EPDK 14029, 1.11.2026'dan beri [14907](https://www.resmigazete.gov.tr/eskiler/2026/10/20261019-9.pdf) |

Resmî Gazete ve mevzuat.gov.tr bu geliştirme ortamından açılamadı. k, l, V, B, KÜPST katsayıları ile taban fiyatı ChatGPT
resmî metinden okudu (PR #56). Aynı değerler açık kaynaklı `eptr2` 1.4.3 paketinin kural tablosunda da görüldü; kod alınmadı.
Yenilenebilir sayılmayan santralde arıza eşiği 25'tir; depolamalı ve lisanssız santraller hesapta yoktur.

## Hesap (saat başına)

- `fark = üretim − (GÖP + GİP + ikili + yük alma − yük atma)`. Satış artı, alış eksidir. Yerine getirilen talimat
  dengesizlik sayılmaz. DUY madde 111'in 5.12.2026'da değişen formülü görsel olarak yayımlandığı için okunamadı; bu işaretler
  enerji dengesinden çıkarılmıştır.
- Eksik üretim: `fark × max(V, PTF, SMF_N) × (1 + k)`; `max(PTF, SMF_N)` azami fiyata eşitse ayrıca `× 1,05`. Azami fiyatı
  aşan girdi için uyarı çıkar.
- Fazla üretim: `fark × min(PTF, SMF_P) × (1 − l)`; `min(PTF, SMF_P) < V` ise santral `fark × B × (1 + l)` öder.
- `SMF_N` saatin en yüksek, `SMF_P` en düşük çeyreğidir. SMF 96 çeyrek saatlik yazılırsa bunlardan bulunur; 24 değer
  yazılırsa ikisi de saatlik SMF sayılır ve sonuçta uyarı çıkar.
- Sistemin yönü resmî olarak net talimat hacminden bulunur ve yazılabilir. Yazılmazsa SMF ile PTF'nin farkından çıkarılır;
  bu yaklaşım da sonuçta uyarı verir.
- Talimatın fiyatı yazılmazsa SMF'dir. Kısıt gibi başka nedenle verilen talimatlarda fiyat farklıdır, elle yazılır.
- KÜPST: `P = KGÜP + yük alma − yük atma`; `max(0, |üretim − P| − 0,05 × P) × max(750, PTF, SMF) × n`. Tolerans talimatlarla
  düzeltilmiş plana uygulanır. `P`, gün içi kapanışından sonraki güncel plan olmalıdır; yan hizmet ve çekiş yoktur. SMF, DUY
  madde 109'daki saatlik SMF'dir (çeyreklerin en yükseği değil). SMF çeyrek saatlik yazıldıysa saatlik değer ayrıca yazılır;
  yazılmazsa ortalama alınır ve uyarı çıkar. KGÜP yazılmazsa bedel hesaplanmaz ve toplamın onu içermediği söylenir. Arıza sayısı yazılmazsa 30'dan az sayılır ve uyarı çıkar.
- Plan geliri + fiyat etkisi + üretim etkisi + öbür işlemler − dengesizlik bedeli − KÜPST = gerçekleşen gelir.

## Tahmin ile gerçek ayrımı

Plan geliri tahmindir; "Paranın kalemleri" ise kullanıcının yazdığı gerçekleşen değerlerden bulunur. Kesin uzlaştırma EPİAŞ'ındır.
Dengeleme grubu paylaşımı (2026'da %5, 2027'de %4,9 sınırı), vadeli piyasa, işlem ücretleri, KDV ve geriye dönük düzeltme yoktur.
Uygulama teklif, talimat veya bildirim göndermez.

## EPİAŞ verisi

Her serinin verinin geldiği son zaman ile son deneme zamanı ayrı saklanır; boş cevap eski veriyi ve zamanını değiştirmez. Piyasa ekranı birimi, dönemi, saat dilimini, boş saatleri ve şüpheli değerleri (eksi değer
veya azami fiyatı aşan PTF) gösterir. Boş saat doldurulmaz.
