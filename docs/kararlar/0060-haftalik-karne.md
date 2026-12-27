# 0060: Haftalık planın karnesi, Bugün ekranı ve örnek fiyat uyarısı

Hesap: `src/hesplan/hafta_karnesi.py`. Ekranlar: Tahmin karnesi, Bugün, Kârlılık. Neden: 0059.

## Karne

Piyasa ekranında hafta optimize edilince plan projede saklanır (santral başına son 8 hafta): fiyat tahmini, gelen su, ünite
debileri, göl ve kurallar. Aynı günden başlayan yeni plan eskisinin yerine geçer. Uydurma fiyatla yapılan plan saklanmaz.
Kayıt, yapıldığı senaryonun ve santralindir; öbür senaryoda veya aynı adlı başka santralde görünmez. Eşleşme yalnız santralin
kalıcı kimliğiyledir, ada bakılmaz.

Fiyatlar kesinleştikçe gün gün yanılma ve en pahalı 8 saatten kaçının bilindiği yazılır. Yedi günün hepsi kesinleşince üç plan
aynı gerçek fiyatla satılır:

| Plan | Fiyat bilgisi |
|---|---|
| Kullanıcının planı | o gün yapılan tahmin |
| Kopya | bir önceki haftanın gerçek fiyatı |
| En iyi | gerçek fiyat |

- Üçünde de gelen su, ilk göl hacmi, ünite kuralları ve işletme türü aynıdır; dönem sonu hacmi kullanıcının planındakinden az olamaz.
- **Kaçan gelir** = en iyi - kullanıcının planı. Çözücü süre sınırında durabildiği için en iyi, üç planın en yükseğidir; kanıtlı üst
  sınır varsa uzaklığı yazılır, yoksa bunun kanıtlanmış en iyi olmadığı söylenir. Hiç plan bulunamazsa kaçan gelir "bilinmiyor"dur.
- Koruyucu tür açılış giderini kararda iki kat sayar. Bu, fiyatı bilmemenin payıdır; en iyi planda gerçek gider kullanılır.
- En iyi plan gölde daha çok su bırakabilir (eksi fiyatta durmak gibi). Fark hm³ olarak yazılır, kaçan gelire değer olarak eklenmez.
- Hafta, yedinci günün gece yarısında (Türkiye saati) biter. Son günün fiyatı bir gün önce açıklandığı için yalnız fiyata bakılmaz.
  Hafta bitmeden kaçan gelir yazılmaz: kalan su başka güne kayabilir.
- Ön fiyat ve uydurma geçmiş gerçek sayılmaz. Plan ve gerçek ekranında üretim yazıldıysa onun geliri de gösterilir.
- Paylaşılan dosyaya, hem sonuç hem fiyat istenmedikçe saklanan planlar girmez; senaryoların içi de temizlenir.

- Aynı akarsudaki ortak planda alttaki santralin gelen suyu, üsttekinin planladığı suyu da içerir (0062).

Sınır: su planda beklenen sudur, gerçekleşen değil; dengesizlik bedeli yoktur. Bu yüzden gerçek üretimin geliriyle fark yalnız
fiyattan gelmez.

Sınama: sabit güçlü tek ünitede gelir, en pahalı saatler seçilerek elle bulunur (`tests/test_hafta_karnesi.py`).

## Bugün

Günün ve yarının planı, bekleyen işler. Onaylanan günlük plan varsa o, yoksa saklanan haftalık planların en yenisi gösterilir.
Yalnız okur.

## Örnek fiyat

Gerçek fiyat geçmişi veya elle yazılmış ortalama yoksa Kârlılık ve En kârlı boyut ekranları bunu sonuçtan önce söyler ve fiyatı
orada sorar.
