# 0062: Aynı akarsudaki santrallerin ortak haftalık planı

Hesap: `optimizasyon.ortak`. Ekran: Piyasa, "Haftayı optimize et". Neden: 0059. 0058'deki "bağlı santral planlanmaz" sınırını kaldırır.

Üstteki santralin bıraktığı su yolda geçen süreden sonra alttakine gelir. Alttakinin fiyat açısından en iyi planı, üsttekinin
ne zaman çalıştığına bağlıdır. Bu yüzden bağlı santraller tek problemde, gelirlerinin toplamı en büyük olacak şekilde çözülür.
Her santral kendi ünite kurallarını, göl sınırlarını, arızalarını ve işletme türünü korur (0055, 0056).

## Su

- Alttaki santralin yazılan akışı üsttekinin suyunu da içerir. Modele yalnız aradaki fark (eksiyse 0) girer; üstten bırakılan
  türbin, savak ve can suyu yol süresi sonunda eklenir. Su iki kez sayılmaz.
- Yol süresi en yakın zaman adımına yuvarlanır: 1 saatlik adımda 40 dakika 1 saat, 20 dakika 0 saat olur.
- Plan başında yolda olan su, üstteki santralin ilk adımdaki doğal akışı kadar kabul edilir. Gerçekte bir önceki günün planına bağlıdır.
- Plan bitince yolda kalan suyun değeri gelire yazılmaz. Sonucu bozabileceği için yolda kalan hacim çıktıda durur.
- Alttaki santralin can suyu hedefi, baraj olmasa oraya varacak sudan çoksa o kadardır: ara havza ile üstten yol süresi kadar
  önce geçen doğal akış. Bu, tek santralde "can suyu gelen doğal akıştan çok olamaz" kuralının gecikmeli hâlidir. Başka
  azaltma yoktur. Suyun gelişi yetmiyorsa kendi gölünden verir veya üstteki suyu zamanında bırakır;
  o da yetmiyorsa plan yerine hangi adımda ne kadar eksik olduğu yazılır.
- Elle yazılan dönem sonu hacmi korunur; ulaşılıp ulaşılamayacağına üstten gelen suyla birlikte ortak çözüm karar verir.
- Dönem sonu göl hacmi elle yazılmadıysa alttaki santralde "başladığından az olmasın" kuralı geçerlidir; üstteki göl dolarken
  alttakini de doldurma şartı çözümsüzlük çıkarabilir.

## Karşılaştırma

Aynı girdiyle santraller bir de yukarıdan aşağıya tek tek planlanır: her biri yalnız kendi gelirini yükseltir, alttaki üstten
geleni bilir. Ekran iki toplamın farkını yazar. Çözücü süre sınırında durabilir; tek tek plan daha iyiyse o kullanılır ve
ekranda söylenir. "Daha iyi", çözücünün de kullandığı ölçüdür: koruyucu türde açma kapama gideri iki kat sayılır. Ekrandaki
gelirler gerçek giderledir; bu yüzden seçilmeyen planın geliri daha yüksek olabilir ve bu da yazılır. Ortak çözücü süre içinde
hiç plan bulamazsa tek tek plan kullanılır; o da yoksa hata, kuralların değil sürenin yetmediğini söyler. Kuralların
olanaksız olduğu kanıtlandıysa tek tek plana geçilmez. Kanıtlı üst sınır varsa uzaklık da yazılır.

## Süre

Uydurma girdiyle, bu geliştirme makinesinde 7 gün: iki santral 1 saatlik adımda 27 s, 30 dakikada 42 s; üç santral 30 dakikada
69 s. Üç santralde süre sınırı içinde ortak plan tek tek planı geçemedi. Ortak planın kazancı iki santralli örnekte %0,6 idi;
yol süresi, göl büyüklüğü ve fiyat oynaklığına göre değişir. Türkiye'deki bir santralle ölçülmedi.

## Karne

Her santralin planı kendi karnesinde saklanır (0060). Kaydın gelen suyu, üsttekinin planladığı suyu da içerir; üstteki plana
uymazsa alttakinin karnesi de değişir ve ekran bunu yazar. Kaçan gelir santral santral hesaplanır, ortak kaçan gelir hesaplanmaz.

## Sınama

`tests/test_optimizasyon.py`: iki küçük santralde bütün açık/kapalı dizileri (2^18) denenir, yol süresi gece yarısını aşar, en az
çalışma süresi olan ve olmayan durumda bulunan en iyi gelir planla karşılaştırılır. Su dengesi ayrıca toplanır.
