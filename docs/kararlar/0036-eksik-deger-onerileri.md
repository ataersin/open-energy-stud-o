# 0036: Yazılmayan değerlerin hesabı ve tahmini

Tarih: 2026-12-25. Kod: `src/hesplan/oneri.py`; ekran: Temel bilgiler.

Kullanıcı bildiği değerleri yazar, kalanını uygulama bulur. Her değerin yanında kaynağı durur: siz, hesap veya tahmin.

| Eksik değer | Kural | Tür |
|---|---|---|
| Türbin debisi | güç × 1000 / (9,81 × düşü × 0,90) | hesap |
| Türbin debisi (güç veya düşü yoksa) | ortalama akışın 1,5 katı; çalışan santralde 2,5 katı | tahmin |
| Net düşü | güç ve debiden; yoksa baraj yüksekliğinin %80'i; o da yoksa 100 m | hesap / tahmin |
| Güç | 9,81 × debi × düşü × 0,90 / 1000 | hesap |
| Ortalama akış | türbin debisi / 1,5; çalışan santralde / 2,5 | tahmin |
| Baraj yüksekliği | düşü / 0,8; göl bilinmiyor ve düşü sınırı (50 MW ve üstünde 120 m, 10 MW'ta 30 m, arada güçle değişir, en az 5 m) geçiyorsa bağlama: 2,5 × debi^0,4, 3-20 m; sınırın iki katına kadar kademeli geçilir (0061) | tahmin |
| Göl hacmi | göl alanı × yükseklik / 2,5; alan yoksa 10 günlük (bağlamada 1 günlük) akış | tahmin |
| Bir açılışın gideri | 150 + 10 × ünite gücü (MW) dolar, kurla TL | tahmin |

En az güç, türbin debisi veya ortalama akıştan biri yazılmalıdır. Güç, düşü ve debi birlikte yazılır ve %15'ten çok
ayrılırsa ekran uyarır; hesap düşü ve debiyi kullanır.

Göl bağıntısı, hacmin derinliğin 2,5 üssüyle arttığı V biçimli vadiden gelir: alan = dV/dz = 2,5 V / H.

Açılış gideri bağıntısı Eliasson (2006) içindir ve ±%50 belirsizdir; "Start and Stop Costs for Hydro Power Plants:
A Critical Literature Review" (2021) derlemesinden alındı. Aynı derlemedeki öbür değerler 15-110 MW ünitede açılış başına
70-880 dolar arasındadır. Santralin kendi bakım kaydı varsa o yazılmalıdır.
