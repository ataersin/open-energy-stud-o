# 39. Kolları birleşen akarsular ve santral ağı çizimi

Tarih: 2026-12-25. Durum: geçerli (#42). Tek koldaki kaskat kuralları (0003) her su yolu için aynen geçerlidir.

## Hesap

- Her santral suyunu **en çok bir** santrale bırakır. Bir santrale birden çok santralin suyu gelebilir.
- Her su yolunun kendi ulaşım süresi ve dönemden önceki debisi vardır. `U(i)`, suyunu `i`'ye bırakanlar olsun:

```
giriş_toplam[i, t] = ara_havza[i, t] + Σ_{j ∈ U(i)} bırakılan[j, t − L_j]
```

- Santraller, üsttekiler önce gelecek sırayla hesaplanır; dosyadaki sıra sonucu değiştirmez.
- Dönem sonunda kalan suyun değeri, geçeceği bütün santrallerin toplam üretimiyle ölçülür. Farklı kollardaki
  1 hm³ bu yüzden farklı değerde olabilir.
- Yoldaki su her yol için ayrı toplanır ve bütün sistemin su dengesi bununla denetlenir.
- Ulaşım süresi dönemden uzunsa dönem içinde alttakine yalnız önceden bırakılmış su gelir.
- Ortak satış teklifi modelin döneminden başka bir günü planlar. Bu yüzden modeldeki dönem öncesi debiyi değil, üstteki
  santralin planın ilk günündeki akışını yoldaki su sayar; ulaşım süresini tam saate yuvarlar. İkisi de ekranda yazar.
- Bütün santraller aynı fiyat ve zaman serisini kullanır, birlikte planlanır.
- Kendi üstüne dönen yol, suyu ikiye ayıran santral ve olmayan hedef hesaba başlamadan reddedilir.

## Proje dosyası

Tek kolda dosya biçimi değişmez: santraller yukarıdan aşağıya sıralanır, `ulasim_saat` alttakinde durur. Kollar
birleşiyorsa her santralde şunlar bulunur:

| Alan | Anlamı |
| --- | --- |
| `kimlik` | Santralin değişmeyen kısa adı, örneğin `s2` |
| `bosaltim` | `null` (su modelin dışına akar) veya `hedef`, `ulasim_saat` (saat), `gecmis_birakilan_m3s` (m³/s) |

İki yazılış karıştırılmaz. Eski sürümler kollu dosyayı açmaz. Komut satırındaki kaskat dosyası yalnız tek kol okur.

## Ekran

- Çizim modelin kendisini gösterir; ayrı bir kopya tutulmaz. Çizimdeki bağlantı değişince hesabın girdisi değişir.
- Bağlantı, santralin sağ kenarındaki daireyi sürükleyerek veya "Suyunu nereye bırakıyor?" listesinden kurulur. Hesabın
  reddedeceği bağlantı çizimde de kurulmaz ve nedeni yazılır.
- Santralin çizimdeki yeri hesaba girmez; senaryo farkında sayılmaz.
- Aylık akış, santralin yerindeki **toplam** akıştır. Kendi havzasının suyu, bundan üstteki santrallerin toplam akışı
  çıkarılarak bulunur ve sıfırın altına inmez. Bağlantı değişince aylık akıştan üretilmiş seriler yeniden yazılır;
  saatlik veri veya CSV ile verilmiş seriye dokunulmaz.
- Silinen santralin üstündekiler suyunu onun altındakine bırakır, iki yolun süresi toplanır. Bu, tek kolda da geçerlidir.
  Dönem öncesi debi adım adım verilmişse yeni yolda bütün adımlar için son değeri kullanılır; bu bir varsayımdır.

## Kapsam dışı

- Suyun iki yola ayrılması (sulama, içme suyu, ayrı kanal), pompalı depolama, türbini olmayan baraj.
- Debiye göre değişen ulaşım süresi ve yolda kayıp. Alttaki gölün üstteki santralin düşüsünü azaltması.
- Haritadan aktarma tek kol kurar; yan kollar Santral ağı ekranında eklenir.

## Doğrulama

- İki kollu 12 küçük rastgele ağda en iyi gelir, bütün tam sayılı planları deneyen ve hesap motorunu kullanmayan ayrı
  bir hesapla aynı çıktı (`tests/test_havza_agi.py`).
- Elle hesaplanmış iki kollu satırlar `../kiyas-tablosu.md` içindedir. Bu bir saha doğrulaması değildir.
