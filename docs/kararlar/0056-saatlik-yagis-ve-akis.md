# 0056: Saatlik yağış, gelen suyun gecikmesi ve savak kapasitesi

Hesap: `src/hesplan/saatlik_akis.py`. Ekranlar: Yağmur ve kar, Gelen su, Taşkın ve savak.

## Yağış ne zaman suya dönüşür?

1. Yeri belli santral için Open-Meteo'dan geçmiş 7 ve gelecek 8 günün saatlik yağış ve sıcaklığı alınır (Avrupa, ABD ve
   Alman modellerinin ortalaması). Uygulama açılınca günde bir kez kendiliğinden yenilenir.
2. Yağışın bir payı akarsuya geçer: santralin yıllık akışının yıllık yağışa oranı, %10-90 arasında tutulur. Kar, sıcaklığa
   göre ayrılır ve bu hesapta beklemede sayılır.
3. Suyun havzanın en uzak ucundan gelme süresi `Tc = 0,76 A^0,38` saattir (Pilgrim-McDermott, A km²). Kullanıcı kendi
   gözlemini yazabilir.
4. Saatlik yağmur, SCS birim hidrografıyla sonraki saatlere yayılır; tepe `0,5 + 0,6 Tc` saat sonradır. Bir saatte 1 mm =
   alan / 3,6 m³/s.
5. **Günlük su değişmez.** Gün ortalaması 0009 ve 0041'deki tahminin aynısıdır; bu hesap onu yalnız saatlere dağıtır. Yeni
   yağmura ayrılan su, günlük tahminin son üç günün tabanı üstündeki artışı kadardır. Artış yoksa en çok %10 gösterilir.

## Savak kapasitesi neden m³/s?

Göl seviyesi savak eşiğini geçince su savaklanır; bu doğrudur. Kapasite, seviye en yüksek izinli kota geldiğinde savaktan
**bir saniyede geçebilen** sudur: `Q = C L H^1,5` (C yaklaşık 2; L genişlik, H eşik üstündeki su, m). Gelen taşkın bundan
büyükse göl yükselmeyi sürdürür. Ekran bu eğriyi çizer ve seçilen değeri plana yazar.

## Sınırlar

Yağmurun bütün alana eşit düştüğü ve yukarıdaki barajların suyu tutmadığı varsayılır. Saatlik dağılım ölçümle doğrulanmadı.
Denetim: birim hidrografın toplamı, gün ortalamalarının korunması ve elle hesaplanan tek yağmur
(`tests/test_saatlik_akis.py`).

Elle yazılan akış ölçümü, üretim planının ilk gününe aittir (`olcum_tarihi`). Günlük ve saatlik su aynı günden bağlanır;
etkisi o günden uzaklaştıkça on günde kaybolur, 60 günden uzaksa kullanılmaz.
