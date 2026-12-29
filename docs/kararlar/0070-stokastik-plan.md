# 0070 — İki aşamalı stokastik plan (hesap çekirdeği)

Issue #96, madde 6. İlk aşamada (varsayılan 24 saat) türbin ve savak debileri ve
ünite/eğri kararları eşitlenir. İlk aşama giriş ve fiyatları biliniyor ve aynıdır.
Kalan ufuktaki giriş ve fiyat birlikte senaryolaştırılır; ikinci aşamanın başında
senaryonun tamamının öğrenildiği iki aşamalı yaklaşım kullanılır. Bu, gün gün
öğrenilen çok aşamalı bir politika değildir.

Her senaryo için mevcut su dengesi ve işletme modeli kurulur. Ortak kararlar
bloklar arası eşitliklerle bağlanır; amaç olasılık ağırlıklı net satış geliri
(açma gideri dahil) ve santral başına terminal su değeridir. Su değeri başlangıca
göre hacim farkına uygulanır; bu sabit çıkarma kararları ve fark ölçülerini
değiştirmez. RP ortak kararın optimumu; EEV ortalama giriş/fiyatla bulunan ilk
kararın gerçek senaryolarda en iyi devamı; WS senaryoların önceden bilindiği
iyimser sınırdır. EEV politikası uygulanamıyorsa değer boş döner, sıfır değildir.
VSS = RP − EEV, EVPI = WS − RP.

RP/EEV/WS aynı parçalı doğrusal amaçta ölçülür; simülatörün gerçek fizik hesabı
ayrıca döner. Ünitelerde eğri yaklaşımı yüzünden iki değer farklı olabilir.
Her başarılı çözüm bağımsız simülatör tarafından su dengesi ve işletme sınırlarında
denetlenir. Süre dolduğunda sonuç uydurulmaz; açık süre hatası döner.
Tek senaryoda sıfır su değeri için mevcut deterministik planlayıcı kullanılır
(mevcut planlayıcının kendi süre ayarları geçerlidir).

## İlk kapsam ve kalanlar

- Sabit düşü, makinesiz veya eş üniteli santral ve kaskat; olasılıklar 1–9 senaryo.
- Farklı üniteler ve değişken düşü bu ilk hesap PR'ında açık hata ile reddedilir;
  bir sonraki hesap geliştirmesi gerekir. Arayüz ve senaryo üretimi bu PR'da yok.
- Makinesiz 168 saatlik yapay örnek: 3 senaryo 0,07 s, 9 senaryo 0,16 s.
- Eş üniteli 168 saatlik yapay örnekte 3 ve 9 senaryo 12 saniyelik toplam
  çözücü bütçesinde tamamlanmadı. Performans çalışması ve gerçek santral
  verisiyle doğrulama yapılmadan tam madde 6 kabulü istenmemelidir.

Elle örnek: 1 m³/s türbin kapasitesi, 0,0036 hm³ başlangıç ve üst hacim,
1 saat/adım, fiyat 100 / 110 TL/MWh, güç katsayısı 1 MW/(m³/s).
İkinci adım girişi 0 veya 1 m³/s, eş olasılıklı. EEV 132,5; RP 155;
WS 160; VSS 22,5 ve EVPI 5 TL. Ünite, kaskat, tek senaryo, su değeri ve
geçersiz girdi testleri de kapsanır.
