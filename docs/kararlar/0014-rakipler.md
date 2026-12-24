# 0014: Benzer programlar ve yolumuz

23.12.2026'da ürün sayfalarından ve bir derleme makalesinden okundu; programlar denenmedi.

| Program | Güçlü yanı | Örnek alınan | Bizde farklı olan |
|---|---|---|---|
| SHOP (SINTEF) | Kısa dönem plan, çok santralli kaskat, start gideri, göl seviyesi | Göl seviyesine bağlı plan, start gideri | Yatırım, kredi ve harita aynı programda |
| HYDROGRID | Havzaya özel su tahmini, sade ekran, sürekli yenilenen plan | Su tahmini aralığı, "az su, çok su" geliri, sade özet | Bilgisayarda çalışır, veri dışarı gitmez, hesap kuralları açık |
| SIMAHPP 5 | Boru malzemesi, türbin seçimi, duyarlılık, uzun kayıt | Malzeme listesi, duyarlılık grafikleri | Saatlik fiyata göre plan, su darbesi |
| RETScreen | Maliyet, finans, süreklilik eğrisiyle enerji | Kredi, borç karşılama, nakit akışı grafikleri | YEKDEM ve Türkiye bedelleri, göl işletmesi |

## Üstüne gidilen avantajlar

- Yer seçimi, fizibilite, kredi ve günlük plan tek modelde: bir sayı değişince hepsi değişir.
- Türkiye'ye özel: YEKDEM, PTF tavanı, resmî ve dinî tatiller, DSİ ve iletim bedelleri.
- Her karar "Neden?" diye açıklanır, her kural `docs/kararlar` altında yazılıdır ve sınanır.

"Piyasada yok" denmez: yalnız bu dört ürün incelendi.

## Onlarda olup bizde olmayan

15 dakikalık plan, gün içi piyasası, havzaya özel eğitilmiş su tahmini, SCADA bağlantısı, suyun uzun dönem değeri (stokastik),
çok kullanıcılı çalışma, sayısal çevre etkisi hesabı.

Kaynaklar: sintef.no/en/software/shop, hydrogrid.ai/hydrogrid-vs-other-platforms, energy-xprt.com (SIMAHPP 5),
mdpi.com/1996-1073/4/9/1258 (küçük HES programları derlemesi).
