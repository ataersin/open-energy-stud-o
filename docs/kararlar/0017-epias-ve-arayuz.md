# 0017: Adımlı arayüz ve EPİAŞ bağlantısı

## Arayüz

Kullanıcı iki soruyla gelir: "Hazır santralimi nasıl çalıştırayım?" ve "Yeni santral mantıklı mı?". Menü bu iki yola
ayrılır. Her yol numaralı adımlardır; adımın altında o anki değeri yazar. Bir adımın ayrıntıları üstte sekme olur.

| Yol | Adımlar |
| --- | --- |
| Santralimi işlet | Santral, Gelen su, Piyasa fiyatı, Simülasyon |
| Yeni santral | Yer, Gelen su, Santral tasarımı, Piyasa fiyatı, Mantıklı mı?, İşletmeyi dene |

- Sarı numara, başlangıç varsayımı kullanıldığını; onay işareti, kullanıcının değer girdiğini gösterir.
- Üstteki tek ana düğme yola göre simülasyonu veya yatırım kararını açar. 1, 3 ve 7 günlük simülasyon ekran açılınca kendiliğinden çözülür.
- Plan yarından başlar, çünkü gün öncesi piyasasında yarın satılır.
- Saatlik veriyi olduğu gibi çözen model, hesap ayarları ve ayrıntılı ekonomi "Uzman araçları" altındadır.

## EPİAŞ

Veri, [Şeffaflık Platformu'nun elektrik servisinden](https://seffaflik.epias.com.tr/electricity-service/technical/en/index.html)
kullanıcının kendi ücretsiz hesabıyla alınır.

| Veri | Adres (`electricity-service/v1/` altında) |
| --- | --- |
| PTF (GÖP) | `markets/dam/data/mcp`, itiraz süresindeki fiyat `markets/dam/data/interim-mcp` |
| GÖP eşleşme miktarı | `markets/dam/data/clearing-quantity` |
| GİP ağırlıklı ortalama fiyat | `markets/idm/data/weighted-average-price` |
| GİP işlem hacmi | `markets/idm/data/trade-value` |
| SMF | `markets/bpm/data/system-marginal-price` |
| Yük tahmin planı | `consumption/data/load-estimation-plan` |

- Adresler ve alan adları, Apache-2.0 lisanslı [eptr2](https://github.com/Tideseed/eptr2) belgelerinden doğrulandı; kod alınmadı.
- İstekler ay ay yapılır. Yedi günden eski tam günler bilgisayarda saklanır ve yeniden istenmez.
- GİP miktarı, TL hacmin ortalama fiyata bölünmesiyle bulunur.
- Yarının kesin fiyatı varsa o, yoksa itiraz süresindeki fiyat, o da yoksa tahmin gösterilir ve hangisi olduğu yazılır.
- Yük tahmini geçmişiyle birlikte geldiği için fiyat tahmininde de kullanılır.
- Şifre yalnız `giris.epias.com.tr` adresine gider. Kullanıcı isterse Windows'un kullanıcıya özel şifrelemesiyle (DPAPI)
  bu bilgisayarda saklanır. Veriler projeye ve bilgisayardaki klasöre yazılır, depoya girmez.

**Sınanmayan:** Geliştirme ortamından EPİAŞ'a erişim kapalı olduğu için bağlantı yalnız örnek yanıtlarla sınandı. Gerçek hesapla ilk deneme
kullanıcının bilgisayarında yapılacaktır. Bağlantı çalışmazsa EPİAŞ'tan indirilen dosya aynı ekrandan seçilebilir.
