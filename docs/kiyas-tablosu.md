# Kıyas tablosu

Beklenen değerler programdan bağımsız hesaplanmıştır; veri sentetiktir. Saha doğrulaması değildir
(`kararlar/0029-fizik-kiyaslari.md`). Yenilemek için: `uv run python tests/test_kiyas.py`.

| Konu | Beklenen | Gerçekleşen | Birim | Tolerans | Gerekçe |
| --- | --- | --- | --- | --- | --- |
| Tek santral, güç | 3,5316 | 3,5316 | MW | %0,0001 | Q = 10 - 2 = 8; 9,81 x 8 x 50 x 0,90 / 1000 |
| Tek santral, enerji | 84,7584 | 84,7584 | MWh | %0,0001 | 3,5316 x 24 |
| Tek santral, gelir | 169516,8 | 169516,8 | TL | %0,0001 | 84,7584 x 2000 |
| Tek santral, türbin suyu | 691200 | 691200 | m³ | %0,0001 | 8 x 86400; giren 864000 - can suyu 172800 |
| Aynı örnek, 96 adet 15 dakika | 169516,8 | 169516,8 | TL | %0,0001 | Girdi sabitken adım boyu sonucu değiştirmez |
| İki santral, güç | 6,53346 | 6,53346 | MW | %0,0001 | Üst 3,5316. Alt: Q = 3 + 10 - 1 = 12; 9,81 x 12 x 30 x 0,85 / 1000 = 3,00186 |
| İki santral, enerji | 156,80304 | 156,80304 | MWh | %0,0001 | 6,53346 x 24 |
| İki santral, gelir | 313606,08 | 313606,08 | TL | %0,0001 | 156,80304 x 2000 |
| İki santral, dönem sonunda yoldaki su | 36000 | 36000 | m³ | %0,0001 | 10 m³/s x 1 saat x 3600 |
| İki santral, sistemden çıkan su | 1123200 | 1123200 | m³ | %0,0001 | Giren (10 + 3) x 86400; hacim ve yoldaki su değişmez |
| Darbeli akış, 3 saat gecikme: 8. saatte gelen | 20 | 20 | m³/s | %0,0001 | 5. saatte bırakılan 20, 5 + 3 = 8. saatte görünür |
| Darbeli akış: 7. ve 9. saatte gelen toplam | 20 | 20 | m³/s | %0,0001 | Darbenin iki yanı 10 + 10; darbe yayılmaz |
| Darbeli akış: altta biriken su | 36000 | 36000 | m³ | %0,0001 | (20 - 10) x 3600; alt hep 10 m³/s bırakır |
| Değişken düşü, 24 saat 10 m³/s | 104,11722 | 104,11722 | MWh | %0,0001 | Ortalama hacim 5 - 0,036 x 12 = 4,568 hm³; düşü 40 + 2 x 4,568 = 49,136 m; 9,81 x 10 x 49,136 x 0,9 x 24 / 1000 |
| Cebri boru kaybı (Darcy-Weisbach ve yerel) | 5,01553 | 5,0154655 | m | %0,1 | 20 m³/s, çap 2,5 m, boy 800 m, pürüz 0,5 mm, K 1,5, 20 °C (ν = 1,004e-6 m²/s): hız 4,0744 m/s; Colebrook kökü ikiye bölmeyle; tolerans ν'nün yuvarlanmasından |
| Ünite verimi, 2 üniteden 1'i %60 yükte | 4,382716 | 4,3827156 | MW | %0,0001 | Q = 6 / 20: kayıp 8 x 0,3² = 0,72 m; verim eğrisi 0,75, en iyisi 0,9 olduğundan 0,9 x 0,75 / 0,9; 9,81 x 6 x (100 - 0,72) x 0,75 / 1000 |
| İletim kaybı | 0,0223422 | 0,022342195 | oran | %0,001 | 10 MW, 34,5 kV, 20 km, 0,12 ohm/km, cos φ 0,95: I = 176,156 A; 3 I² R / P |
| Hesaplanan en büyük güç | 9,81 | 9,81 | MW | %0,0001 | 9,81 x 10 x 100 x 0,95 x 1,1: verim x ağırlık 1,045, motor 1'de keser |
| Hesaplanan en büyük net güç | 9,226305 | 9,226305 | MW | %0,0001 | 9,81 x 10 x 100 x 0,95 x 1,1 x (1 - 0,10) / 1000 |
| Negatif fiyat, enerji | 0 | 0 | MWh | 1e-06 MWh | -100 TL/MWh'te üretmek zarardır, su savaklanır |
| Dolu göle fazla su, savak | 1,9008 | 1,9008 | hm³ | %0,0001 | (30 - 8) x 86400 / 1e6 |
| Sıfır akış, enerji | 0 | 0 | MWh | 1e-06 MWh | Son hacim başa eşit |
| Fizibilite / saatlik motor, Francis, 2 ünite, akış %35, düz fiyat, enerji | 1 | 1,0000098 | oran | %0,1 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı |
| Fizibilite / saatlik motor, Francis, 2 ünite, akış %35, gün içi değişen fiyat, enerji | 1 | 1,0018247 | oran | %0,5 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı. İki çözüm aynı gelire farklı su dağılımıyla ulaşabildiği için pay geniş |
| Fizibilite / saatlik motor, Francis, 2 ünite, akış %35, gün içi değişen fiyat, gelir | 1 | 0,99956973 | oran | %0,1 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı |
| Fizibilite / saatlik motor, Kaplan, 1 ünite, akış %70, düz fiyat, enerji | 1 | 0,99942082 | oran | %0,1 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı |
| Fizibilite / saatlik motor, Kaplan, 1 ünite, akış %70, gün içi değişen fiyat, enerji | 1 | 1,0018612 | oran | %0,5 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı. İki çözüm aynı gelire farklı su dağılımıyla ulaşabildiği için pay geniş |
| Fizibilite / saatlik motor, Kaplan, 1 ünite, akış %70, gün içi değişen fiyat, gelir | 1 | 0,99994217 | oran | %0,1 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı |
| Fizibilite / saatlik motor, sabit verim, 1 ünite, akış %35, düz fiyat, enerji | 1 | 0,99959574 | oran | %0,1 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı |
| Fizibilite / saatlik motor, sabit verim, 1 ünite, akış %35, gün içi değişen fiyat, enerji | 1 | 1,0003217 | oran | %0,5 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı. İki çözüm aynı gelire farklı su dağılımıyla ulaşabildiği için pay geniş |
| Fizibilite / saatlik motor, sabit verim, 1 ünite, akış %35, gün içi değişen fiyat, gelir | 1 | 0,99984175 | oran | %0,1 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı |
| Fizibilite / saatlik motor, Francis, 2 ünite, akış %100, düz fiyat, enerji | 1 | 1 | oran | %0,1 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı |
| Fizibilite / saatlik motor, Francis, 2 ünite, akış %100, gün içi değişen fiyat, enerji | 1 | 1 | oran | %0,5 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı. İki çözüm aynı gelire farklı su dağılımıyla ulaşabildiği için pay geniş |
| Fizibilite / saatlik motor, Francis, 2 ünite, akış %100, gün içi değişen fiyat, gelir | 1 | 1 | oran | %0,1 | Aynı akış, kayıp, ünite ve fiyat; oran 1 olmalı |
