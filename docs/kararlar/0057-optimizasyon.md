# 0057: İşletme optimizasyonu

Ekran: Üretim planı, Optimizasyon. Hesap: `src/hesplan/optimizasyon.py`; kısıtlar `unite.py`, denetim `simulator.py`.
Soru: "Şu andan başlayarak hangi ünite saat kaçta çalışsın, kaçta dursun, ne kadar su geçirsin?"

## Zaman

- Adım 15, 20, 30 veya 60 dakikadır. Başlangıç bir sonraki adıma yuvarlanır (12:30, 20 dakikada 12:40 olur); plan son günün
  24:00'ünde biter.
- Bütün ünite kararları birlikte çözülsün diye süre sınırlıdır: 15 dk'da 2, 20 dk'da 3, 30 dk'da 5, 60 dk'da 7 gün.
- PTF saatliktir; bir saatin adımlarında fiyat aynıdır. Gelen su, saatlik yağış varsa 0056'daki seri, yoksa günlük tahmindir.

## Ünite kuralları

Santralle kaydedilir ve yalnız bu ekranda uygulanır. Eş üniteler hesaptan önce aynı değerlerle tek tek yazılır; güç değişmez.

| Kural | Plandaki karşılığı |
|---|---|
| En az, en çok debi (veya MW) | Ünite açıkken bu aralıkta kalır; verim eğrisi değişmez |
| En az çalışma, en az duruş | Açılan ünite bu süre dolmadan durmaz, duran açılmaz |
| En çok aralıksız çalışma, duruş | Süre dolunca durur veya açılır. Plandan önceki süre de sayılır. Zaman adımından kısa sınırda ünite o adımlarda hiç çalışamaz (veya duramaz); ekranda söylenir |
| Günde en çok açılış | Takvim gününe göre, ünite başına |
| Açılış ve durdurma gideri | Gelirden düşer |
| Açılışta boşa giden su | Açılış adımında elektrik üretmeden akar (savakla birlikte sayılır) |
| Kapalı saatler | Adımın bir bölümü bile kapalıysa o adımda çalışmaz. Arıza, en az çalışma süresini beklemez; en çok duruş süresi arıza bitince yeniden başlar |
| Birlikte çalışan ünite | Aynı adımda açık ünite sayısının üst sınırı |

**Mantıklı aralık:** ünite tek başına çalışırken bir m³ suyun verdiği enerjinin, en iyi noktadakinin en az %95'i olduğu
kesintisiz debi aralığı. Boru kaybı dahildir. %95 seçimdir.

## İşletme türleri

| | Günde açılış | En az çalışma / duruş | Yük | Açma kapama gideri |
|---|---|---|---|---|
| Koruyucu | 1 | 4 / 2 saat | mantıklı aralık | kararda 2 kat |
| Dengeli | 2 | ünite kuralı | bütün izinli aralık | gerçek |
| Agresif | 4 | ünite kuralı | bütün izinli aralık | gerçek |

Sayılar bu programın seçimidir, bir standarttan alınmadı; açılış sayısını kullanıcı değiştirebilir. Kayıtlı en az süre hiçbir
türde kısaltılmaz, kayıtlı en çok süre uzatılmaz. Gelir her türde gerçek giderle yazılır.

## Çözüm ve denetim

- Karma tam sayılı program (0005), en çok 20 saniye. Düşü göl seviyesiyle değişiyorsa 0010'daki turlar yapılır.
- Bulunan plan, kuralları ayrı sayan simülatörden geçer; ihlal varsa plan gösterilmez.
- Bir veya iki üniteli, düşüsü sabit santralde olabilecek en iyi gelire uzaklık ekranda yazar; öbürlerinde üst sınır kanıtlı değildir.
- Plan çıkmazsa kurallar sırayla kaldırılıp hangisinin engel olduğu söylenir.
- Test: iki ünitenin yedi adımdaki bütün aç kapa dizileri 120 rastgele kural kümesinde tek tek sayılır; en çok gelir
  programınkiyle aynıdır (`tests/test_optimizasyon.py`).

## Sınırlar

- Fiyat ve su beklenen değerdir. Fiyat tutmazsa ne olacağı 0054'tedir.
- Santral tek başına planlanır; akarsudaki öbür santraller için ortak plan 0020'dedir.
- Bir ünitenin en az yükünün altında kısa süreli geçişi ve yüklenme hızı bu ekranda yalnız açılış suyu olarak sayılır.
- Düşü tasarımdan ayrılınca verimin değişmesi (eş ünite ayarı) burada kullanılmaz.
- Program santrale komut göndermez.

## Plan sonu hacmi

Elle yazılan hacim serttir: gelen su yetmiyorsa plan verilmez, ulaşılabilen hacim ve eksik yazılır. Mevsimden bulunan
hedef, gelen suyun yettiği kadar düşürülür ve iki sayı da ekranda gösterilir.
