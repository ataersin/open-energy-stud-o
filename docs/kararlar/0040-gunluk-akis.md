# 0040: Taşkın ve kurak günleri olan günlük akış

Aylık ortalamadan düz çizgiyle kurulan günlük seride taşkın yoktur. Türbin her gün ortalamaya yakın su bulur,
savak az görünür, üretim fazla çıkar. Bu belge kârlılık, en kârlı boyut, risk ve bakım hesaplarının günlük
akışını anlatır. Kod: `gunluk_akis.py`, `fizibilite._girdi`, `fizibilite._yillar`.

## Ay içindeki günler

1. Aylık ortalamalardan düzgün seri kurulur (`ay_serisi`).
2. Her ayın günlerine, ortalaması 1 olan lognormal dağılımın eşit aralıklı noktaları dağıtılır. Dağılımın
   genişliği o ayın değişim katsayısıdır (standart sapma / ortalama).
3. Hangi günün sulu olduğu, sabit tohumlu yağış dalgalarından gelir: günde 1/6 olasılıkla yeni dalga,
   8 günde sönüm. Taşkın ani yükselir, yavaş çekilir. Aynı girdi hep aynı sonucu verir.
4. Seri, her ayın ortalaması yazılan değere eşit kalacak biçimde ölçeklenir.

Değişim katsayısının kaynağı, sırayla:

- Haritadan aktarılan yerin GloFAS günlük debileri (on yılın kareli ortalaması).
- Akış ekranında seçilen bölgenin ortancası (`BOLGE_DEGISIMI`).
- Bölge bilinmiyorsa 84 akarsuyun ortancası.
- "Yıl boyunca aynı" seçilirse ay içi değişim yoktur.

`akis_degisim` alanı hiç verilmezse seri eskisi gibi düzgündür ve tek yıl hesaplanır.

## Kurak, normal ve sulu yıl

Fazla su türbine sığmadığı için sulu yılın kazancı kurak yılın kaybını karşılamaz. Üretim, gelir, savak ve ay
sonu hacmi; akışı 1 - d, 1 ve 1 + d kat olan üç yılın ağırlıklı ortalamasıdır. d = 0,4; yıllar daha değişkense
d = s. Yanlardaki her yılın payı s² / (2d²)'dir; böylece ortalama 1, varyans s² olur. s en çok 0,95 alınır. s, geçmiş yılların akış katlarının standart
sapmasıdır; geçmiş alınmamışsa 0,25'tir. Göl ve suyun değeri grafikleri normal yılı gösterir.

- Risk ekranı aynı günlük seriyi kullanır ve yılları kendisi dağıtır (0011); üç yıl ortalaması orada yeniden
  uygulanmaz.
- "Akış, %40" duyarlılığı üç yılın hepsini aynı oranda kaydırır: işletme süresi boyunca su %40 az veya çok gelir.
  Yalnız duyarlılıkta denenen çok sulu yıl, 1,4 (1 + d) kat, savağa sığmazsa o yıl işletilemez. Üretimi yerine
  1 + d katlık yılınki yazılır ve kârlılık ekranı bunu uyarıyla söyler (`savak_yetmeyen_kat`). Temel üç yıldan
  biri sığmazsa sayı verilmez, nedeni yazılır.
- Tasarım taramasında kurak ve sulu yılın etkisi sabit düşüyle bulunur ve normal yılın değişken düşülü
  sonucuna çarpan olarak uygulanır. En iyi dört aday ile şimdiki boyut üç yılda da kendi borusu ve değişken düşüyle
  yeniden çözülür, en iyi boyut yalnız bunlar arasından seçilir. Bu sayılar kârlılık ekranıyla aynıdır; taramadaki
  öteki noktalar yaklaşıktır, bulunan boyutun bütün boyutların en iyisi olduğu kanıtlanmaz.
- Bakım haftası normal yılda aranır.
- İşletme takvimi, göl kotları ve saatlik model mevsim normalini kullanmayı sürdürür.

## Deneme

Türkiye'nin sekiz bölgesinde 84 akarsu noktasının 2016-2025 günlük GloFAS debileri. Göl yok; türbin debisi
ortalama akışın katıdır. Hata: hesaplanan üretim / günlük debiden bulunan üretim - 1. Her noktada bölge
ortancası, o nokta dışarıda bırakılarak bulundu.

| Türbin / ortalama akış | Eski, ortanca hata | Yeni, ortanca hata | Eski, ortalama mutlak | Yeni, ortalama mutlak |
| --- | --- | --- | --- | --- |
| 1 | %12,4 | %5,3 | %18,7 | %10,8 |
| 1,5 | %14,7 | %4,4 | %20,4 | %10,8 |
| 2 | %12,7 | %3,8 | %19,5 | %10,1 |
| 2,5 | %9,5 | %3,2 | %17,1 | %9,2 |

## Sınırlar

- GloFAS ölçüm değil modeldir; küçük havzada taşkını yumuşatır. Oradaki gerçek kayıp daha büyük olabilir.
- Deneme gölsüz santral içindir. Göl büyüdükçe günlük iniş çıkışın etkisi azalır.
- Bölge içinde akarsular farklıdır; ortalama %10 mutlak hata kalır. Yatırım kararı için günlük akım ölçümü gerekir.
- Kurak ve sulu yılda günlerin sırası aynıdır, yalnız debi büyür veya küçülür.

Kaynak: Copernicus Emergency Management Service, GloFAS v4, Open-Meteo üzerinden (CC BY 4.0). Depoda yalnız bölge
ortancaları vardır; tek tek noktaların serisi yoktur.
