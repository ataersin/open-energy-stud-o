# HES planlayıcısı

Bir hidroelektrik santralin hangi saatte ne kadar üretmesi gerektiğini hesaplayan açık kaynaklı araç.
Gelen suyu, rezervuar sınırlarını, can suyunu ve saatlik fiyatı alır; geliri en yüksek yapan planı
bulur ve grafikli bir rapor yazar.

Bu araç araştırma ve eğitim içindir. Gerçek santral işletme kararlarında kullanılmamalıdır.
Depodaki bütün veriler sentetiktir.

## Kurulum ve ilk çalıştırma

1. [uv](https://docs.astral.sh/uv/getting-started/installation/) kurun.
2. Bu sayfada **Code > Download ZIP** ile dosyaları indirip klasöre çıkarın.
3. O klasörde bir terminal açıp şunu yazın:

```
uv run hesplan ornekler/tek_santral.json
```

Rapor `sonuclar/tek_santral/rapor.html` dosyasına yazılır, tarayıcıda açılır. Aynı klasördeki
`plan.csv` Türkçe Excel'de açılır; `run.json` çalışmanın sürüm ve girdi kaydıdır.

## Kendi senaryonuz

`ornekler/tek_santral.json` ve `tek_santral.csv` dosyalarını kopyalayıp değiştirin.

| Alan | Anlamı |
| --- | --- |
| `net_dusu_m`, `verim` | Net düşü (m) ve toplam verim (0-1) |
| `turbin_maks_m3s` | En büyük türbin debisi |
| `savak_maks_m3s` | Savak kapasitesi, isteğe bağlı |
| `can_suyu_yolu` | `baypas` veya `turbin` |
| `min_hm3`, `maks_hm3`, `baslangic_hm3` | Rezervuar hacimleri |
| `son_min_hm3` | Dönem sonunda istenen en az hacim; yazılmazsa başlangıç hacmi |
| `adim_saat` | Adım süresi, örneğin 1 veya 0.25 |

CSV sütunları: `zaman`, `giris_m3s`, `can_suyu_m3s`, `fiyat_tl_mwh`. Türkçe Excel'in noktalı virgüllü,
ondalık virgüllü CSV dosyası da okunur.

## Belgeler

- [Hesap kuralları ve sınırlamalar](docs/kararlar/0001-hesap-kurallari.md)
- [Yol haritası](docs/yol-haritasi.md)

## Geliştirme

```
uv run pytest
uv run ruff check .
```
