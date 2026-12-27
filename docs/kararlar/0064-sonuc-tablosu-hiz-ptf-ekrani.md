# 0064: Çalıştır sonucu, hız ve PTF ekranı (öneri, henüz uygulanmadı)

Durum: tartışma. Ata onaylayınca uygulanır. Kaynak: Ata'nın Üretim planı ekranı için geri bildirimi (27.12.2026).

## Bugünkü sorunlar

1. **Saat tablosu bozuk.** Tablo araçları düğmesi ("⋯"), iki sütunlu `.saat-tablolari` ızgarasında bir hücreyi kaplıyor. Sol yarı
   boş kalıyor, 24 saat alt alta diziliyor. Hata bizim.
2. **Haftanın bütünü görünmüyor.** Yedi kutudan gün seçiliyor; hangi gün hangi saatte ne kadar üretildiği tek tabloda yok. Günlük su
   kullanımı (hm³) ve ünite ünite çalışma hiç yazmıyor.
3. **Üç ayrı plan ekranı var.** Üretim planı, Optimizasyon ve Piyasa'daki haftalık optimizasyon benzer işi farklı kurallarla yapıyor.
   Çalıştır düğmesinin seçenekleri arasında Optimizasyon yok, bu yüzden bulunamıyor.
4. **PTF tahmini ekranı eski biçimde.** İstenen gün x saat tablosu, eminlik rengi ve yöntem açıklaması yalnız Piyasa ekranında;
   PTF tahmini ekranı 1 günle ve uzun listeyle açılıyor.
5. **Yavaş.** Tek çekirdekli bulut makinesinde haftalık plan (sentetik santraller):

| Santral | Şimdi | Aralık 5e-4 | Aralık 2e-3 |
|---|---|---|---|
| 5 hm³, 2 ünite | 22,0 s, 3,748 mn TL | 15,9 s, 3,759 | 7,7 s, 3,765 |
| 5 hm³, 4 ünite | 13,9 s, 3,770 mn TL | 11,5 s, 3,769 | 8,4 s, 3,772 |
| 450 hm³, 4 ünite | 2,4 s, 18,081 mn TL | 2,2 s, 18,081 | 2,4 s, 18,081 |

Zamanın çoğu ünite kararını veren tam sayılı çözümde geçiyor. Düşü göl seviyesiyle değiştiği için bu çözüm 3-5 kez yineleniyor
ve her turda 1e-4 hassasiyet isteniyor. Yineleme zaten yaklaşık olduğundan bu hassasiyet geliri artırmıyor.

## Öneri

**A. Sonuç ekranı.** Sırayla:

- Üstte bugünkü karar ve göstergeler kalır.
- **Haftanın çalışma tablosu:** satırda 24 saat, sütunda gün; hücrede güç (MW) veya seçime göre debi, su, gelir, PTF. Hücre rengi yük.
  Çalışmayan saat boş. Altta gün toplamları: çalışma saati, geçen su (hm³), üretim, gelir, ortalama satış fiyatı, gün sonu göl.
- **Gün gün özet:** başlama ve durma saatleri, açılış sayısı, kullanılan, gelen ve savaklanan su, göldeki değişim; en altta toplam.
- **Günün ayrıntısı:** saat, PTF, debi, her ünitenin MW'ı, toplam MW, MWh, gelir, su, göl kotu. Tek tablo, başlığı ve toplamı sabit.
- Excel dosyası ve bozuk ızgaranın düzeltilmesi. Aylık planda sütunlar yana kayar.

**B. Optimizasyon'u bulunur yapmak.** Çalıştır düğmesinin listesine "Optimizasyon (ünite kuralları, 15-60 dk)" eklenir. Sonucu aynı
tablolarla gösterilir. İki yöntemin farkı ekranda bir cümleyle yazar. Motorlar şimdilik birleştirilmez.

**C. Hız.**

- Ara turlarda gevşek (2e-3), yalnız son turda sıkı aralık ve kısa süre sınırı; bulunan en iyi plan saklanır.
- Az ve çok su hesabı asıl plandan sonra gelir; plan beklemeden görünür.
- Kabul: yukarıdaki üç durumda ve en az 20 sentetik santralde gelir %0,1'den çok düşmez, denetim maddeleri aynı kalır, ortanca süre
  en az yarıya iner. Sağlanmazsa ayar değişmez.

**D. PTF tahmini ekranı.** 7 günlük gün x saat tablosu, eminlik rengi ve "nasıl hesaplandı" ile açılır. Piyasa ekranıyla aynı parça
kullanılır. Bugünkü grafik, etkenler ve yöntem sınavı alttaki sekmelere iner. Tahmin yöntemi değişmez.

Sıra: ızgara düzeltmesi, C, A, B, D.

## Sorular

1. C'de gevşek ara tur, sabit noktaya yakınsamayı bozabilir mi? Daha iyi bir durma ölçüsü önerir misin?
2. A'daki tabloda eksik veya fazla gördüğün sütun var mı?
3. B'de motorları ayrı tutmak doğru mu, yoksa kullanıcıyı yanıltır mı?
