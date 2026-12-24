# 0032: Formül kayıtları ve hesap izi

Tarih: 2026-12-24. Durum: ilk dilim (#47). Kod: `src/hesplan/formuller.py`, `iz_rapor.py`, `web/formul.js`.

## Kayıt

- Her formülün değişmeyen bir kimliği vardır (`HES-GUC-01` gibi). Kayıtta denklem, değişkenler ve birimleri, kaynak,
  geçerlilik sınırı, hesabı yapan Python fonksiyonu ve bağımsız testin adı bulunur.
- Kaynağın sürümü ve ayrıntısı `docs/kararlar` içindeki belgededir; kayıt o belgeye bağlanır.
- Yalnız saatlik planın ve ekonomi özetinin gerçekten kullandığı formüller vardır. Fonksiyonun, belgenin ve testin var
  olduğu testte denetlenir; biri silinir veya adı değişirse test kalır.
- Formül değişince kayıt, belge ve test birlikte değişir. Kimlik başka bir formüle verilmez.

## Hesap izi

- İkinci bir hesap motoru değildir. Sonuç kaydedilen plandan okunur, plan yeniden çözülmez. Düşü, verim ve kayıp gibi ara
  değerler motorun kendi fonksiyonlarından gelir.
- Sayılar formülde yerine konur ve plandaki değerle karşılaştırılır. Pay oranla 2e-6'dır, çünkü kayıttaki seriler yedi
  anlamlı basamaktır. Tutmazsa ekran ve rapor bunu yazar.
- Bu karşılaştırma kaydın ve anlatımın tutarlı olduğunu gösterir. Formülün doğru olduğunu kayıttaki bağımsız testler
  gösterir; saha doğrulaması değildir.
- Yalnız o adımda çalışan formüller sayıyla görünür. NPV ve LCOE'de yıllık akış yazılmaz, yalnız ana girdiler ve kayıttaki
  sonuç yazılır.
- Güç iki karttır: suyun verdiği güç (HES-GUC-01) ve jeneratör sınırından sonra santralin gücü (HES-GUC-02). Sınır yalnız
  düşü modeldeki net düşüyü aşınca uygulanır; o zaman iki sayı da görünür, uygulanmadığında kart `P = P_h` yazar.
- Bir formülün başka dalı çalıştıysa (laminer akış, geçiş bölgesi, eğrinin dışındaki göl) o dalın denklemi yazılır.
- Kayıt başka bir motor sürümüyle çözülmüşse kartlar mevcut motorla geriye dönük kontroldür; ekran ve rapor bunu yazar.
- Fiyatın ve gelen suyun yanında verinin türü yazar: ölçüm, tahmin, varsayım, sentetik veya girdi. "Girdi", sayıyı
  kullanıcının veya örnek projenin yazdığını söyler; doğrulandığını söylemez.

## Rapor

- `rapor.html` her santralin en çok gelir getiren adımında formülleri, hesabın künyesini (senaryo, simülasyon, motor sürümü,
  çözüm yöntemi, denetim maddeleri, veri kaynakları) içerir. `formuller.csv` aynı sayıları Excel için verir.
- Rapor tek bir simülasyon kaydına dayanır; model, ekonomi girdisi ve veri kaynağı o kayıttan okunur. Bunlardan biri
  çözümden sonra değiştiyse önce yeni kayıt alınır.
- Rapor planı aynı girdilerle yeniden çözer. Geliri ekrandaki kayıttan oranla 1e-6'dan çok ayrılırsa künyeye uyarı yazılır.
- Rapor klasörü aynı adla yeniden yazılırken önceki rapordan kalan `ekonomi.html` ve `plan_N.csv` silinir.
- PDF için rapor tarayıcıda açılıp yazdırılır; ayrı bir PDF dosyası üretilmez. Yazdırırken
  formül kartları kendiliğinden açılır.

## Düzeltilen hata

Tek santral raporundaki "elle kontrol" bölümü, düşü göl seviyesiyle değişirken de modeldeki sabit düşüyü yazıyordu; bu yüzden
gösterilen güç plandakiyle tutmuyordu. Rapor ayrıca böyle planlarda da düşünün değişmediğini söylüyordu.

## Henüz yok

Hidroloji, su değeri, taşkın, su darbesi, gövde ve finansman ekranlarının formülleri kendi ekranlarındadır, bu kayda geçmedi.
