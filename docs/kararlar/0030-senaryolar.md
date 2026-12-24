# 0030: Senaryolar

## Senaryo nedir

- Senaryo, projenin bütün girdilerinin ayrı bir kopyasıdır: model, fiyat ve akış serileri, tesis ayrıntıları, ekonomi.
  Proje adı, çalışma türü ve simülasyon listesi ortaktır.
- Her projede silinemeyen bir baz senaryo vardır. Kopya, üst senaryosunu, açıklamasını ve oluşturma zamanını taşır.
- Bütün ekranlar açık senaryoyu gösterir. Açık senaryonun girdisi dosyanın üst düzeyindedir, öbürlerininki
  `senaryolar[].girdi` alanındadır. Böylece aynı girdinin iki kopyası olmaz.
- Geri alma her senaryo için ayrıdır.
- Fark listesinde yazılmamış alan ile yazılmış alan farklıdır. Ekranların açılınca kendiliğinden yazdığı varsayılanlar fark
  sayılmasın diye, karşılaştırmadan önce iki girdinin ayrı kopyalarında da yazılır.

## Simülasyon kaydı

Saatlik modelin her çözümü senaryosunun kimliği, girdinin tamamı, sonuç, o andaki veri kaynakları ve bir künyeyle saklanır.
Künyede hesap motorunun sürümü, hesap kodunun parmak izi, çözücü sürümü, çözüm ayarları, girdi ve sonucun özeti vardır.

- Özet; modeli, sonucu, ekonomi girdisi ve sonucunu, veri kaynaklarını, motoru ve ayarları kapsar. Dışarıda yalnız kayıt adı,
  zamanı ve senaryosu kalır. Kapsam değişirse özet sürümü artar ve eski kayıt yeniden çözülmek ister.
- Kayıt ekranda değiştirilemez. Dosyada elle değiştirilmişse özet tutmaz ve sonuç güncel sayılmaz. Özet bir imza
  değildir, kasıtlı sahteciliği önlemez.
- Sonuç dört nedenle eskir: girdi değişti, hesap motoru değişti, kayıt değiştirilmiş, eski kaydın künyesi yok. Neden ekranda yazılır.
- Bir senaryonun birden çok kaydı varsa güncel olanların sonuncusu, hiçbiri güncel değilse en son kayıt gösterilir.
- Parmak izi yalnız hesap dosyalarından alınır; ekran değişikliği sonuçları eskitmez. Paketlenmiş uygulamada kaynak dosya
  olmadığı için parmak izi paketlenirken yazılır.
- Çözülemeyen senaryoda hata yazılır, eski sonuç silinmez ve yeni gibi gösterilmez.
- Aynı girdi ve ayarla gelir, çözücünün göreli aralığı içinde aynı çıkar. Çözücü süre sınırına takılırsa farklı hızdaki
  bilgisayarlarda plan değişebilir.

## Toplu çözüm ve durdurma

- Seçilen senaryolar sırayla çözülür; girdileri başta alınır. Biri çözülemezse öbürleri sürer. Güncel sonuç yeniden çözülmez.
- "Durdur" ekranı hemen serbest bırakır. Motor sıradaki çözümden önce durur; başlamış tek çözüm yarıda kesilemez ve
  arkada en çok 20 saniye daha sürebilir. Sonucu atılır.

## Karşılaştırma

- Varsayılan olarak her senaryonun son sonucu alınır; yüzdeler ilk sütuna göredir.
- Dönem, fiyat serisi, dönem sonu gölü veya motor sürümü farklıysa uyarı yazılır.
- Suyun ortalama geliri = gelir / türbinden geçen su. Suyun marjinal değeri değildir; o, "Bugün mü, sonra mı?" ekranındadır.
- "İstenen can suyu" bırakılması istenen miktardır. Eksik varsa "Sınır ihlali" satırında görünür.
- NPV, IRR, LCOE ve geri ödeme senaryonun çözüldüğü andaki ekonomi girdileriyle hesaplanıp kaydedilir. Girdi sonra değişirse
  kayıt değişmez, uyarı yazılır; yeniden çözünce yeni kayıt olur. Aynı sayılar başka kaynaktan yüklenince de böyledir. Santral büyütülünce yatırım tutarı
  kendiliğinden artmaz.

## Dosya sürümü

Proje dosyası sürüm 2'dir. Sürüm 1 dosya açılınca bütün girdileri ve sonuçları baz senaryonun olur. İlk kayıttan önce eski
dosyanın kopyası `<ad>.surum1.json` adıyla aynı klasörde kalır.
