// Yağmur ve kar tahmini: gün gün tablo, havzadaki kar ve yöntemin anlatımı. Kurallar: docs/kararlar/0041-yagmur-ve-kar.md
import { baslik, bilgi, debiYaz, hesapGirdisi, kart, not, tesis } from "./ekranlar.js";
import { aylar, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { ikon } from "./ikon.js";
import { havaAl, varsayilan, yagisOrani } from "./takvim.js";
import { birimi, basligi } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const gunAdi = (g) => `${+g.slice(8)} ${aylar[+g.slice(5, 7) - 1]}`, mm = (x) => x < 0.05 ? "" : sayi(x, x < 10 ? 1 : 0);
const NEREDEN = { kayit: "Uydu ve istasyon kaydı", doldurulan: "Kayıtta boş, komşu günlerden", tahmin: "Hava tahmini", elle: "Elle yazılan", sicaklik_gecmisten: "Yağış tahmin, sıcaklık geçmiş yıllardan", gecmis_yillar: "Geçmiş yılların ortalaması" };

function nasil(v) {
  const adim = (b, m) => h("li", {}, h("b", {}, b + " "), m);
  return kart("Yağmur ve kar nasıl tahmin ediliyor?", h("ol", { id: "yagmur-nasil" },
    adim("Son yılların havasına bakar.", `Son 12 yılın günlük yağışı ve sıcaklığı NASA POWER'dan alınır; uydu ve yer ölçümlerinin birleşimidir, yaklaşık 50 km'lik bir alanın ortalamasını verir.${v ? ` Kayıt ${gunAdi(v.kayit_sonu)} gününe kadar geliyor.` : ""}`),
    adim("Önümüzdeki 16 günü sorar.", "Avrupa, ABD ve Alman hava merkezlerinin tahminleri Open-Meteo'dan alınır. Üçünün ortalaması beklenen yağıştır; en azı ve en çoğu belirsizliği gösterir. 16 günden sonrasını kimse gün gün bilemez, orada geçmiş yılların aynı günleri kullanılır."),
    adim("Yağmuru kardan ayırır.", `Havza dört yükseklik kuşağına bölünür; her 1000 m'de hava 6,5 °C soğur. Bir kuşak -1 °C'nin altındaysa kar, 3 °C'nin üstündeyse yağmur yağar.${v ? ` Havzanın ortalama yüksekliği ${sayi(v.havza_kot_m)} m alındı.` : ""}`),
    adim("Karı biriktirir, sonra eritir.", "Yağan kar o gün akarsuya gelmez, dağda bekler. Hava ısındıkça sıfırın üstündeki her derece için günde 1,5 - 2,5 mm su verir. İlkbahar akışı bu yüzden kışın yağan kara bağlıdır."),
    adim("Suyu topraktan geçirir.", "Yağmur ve eriyen kar önce toprağı doldurur, bir kısmı buharlaşır, kalanı birkaç günde akarsuya ulaşır (GR4J modeli)."),
    adim("Olağanla karşılaştırır.", "Aynı hesap geçmiş yıllar için de yapılır. Sonuç, akışın mevsim normalinin yüzde kaçı olduğudur; aylık akışınız bu oranla çarpılır.")),
    not("Ne kadar güvenilir? Türkiye'nin 84 akarsuyunda 2016-2025 yıllarının günlük akışıyla denendi. Karşılaştırılan akış ölçüm değil, Avrupa'nın GloFAS modelidir. Hava tam bilindiğinde, ortadaki akarsuda yalnız mevsim normaline bakmaktan %14 daha az yanıldı; 84 akarsunun 16'sında daha kötü çıktı. Gerçek hava tahminiyle hata büyür. Akış, günlerin yaklaşık %75'inde az ile çok arasında kaldı. Kendi ölçümünüz varsa Akış modeli ekranı daha doğrudur."));
}
export async function yagmurEkrani() {
  const t = tesis(), a = varsayilan(), v = a.yagis, bugun = u.acilis().bugun, ust = baslik("yagmur", "Yağmur ve kar tahmini", h("button", { class: "ana", onclick: havaAl() }, v ? "Tahmini yenile" : "Tahmini al"));
  if (!v) return [ust, h("p", {}, "Santralin üstündeki havzaya önümüzdeki 30 günde ne kadar yağmur ve kar düşeceğini, dağda ne kadar kar beklediğini ve bunun gelen suyu nasıl değiştireceğini gösterir."), bilgi(t.konum ? "Tahmin henüz alınmadı. İnternet gerekir." : "Önce santralin yeri gerekli. Haritadan seçin veya Üretim planı ekranındaki Hava ve akarsu tahmini bölümüne enlem ve boylamı yazın."), nasil(null)];
  const su = await u.istek("yagis_debisi", { akis_m3s: hesapGirdisi().akis_m3s, yagis_modeli: yagisOrani(a) });  // üretim planıyla aynı hesap
  const i0 = Math.max(0, v.tarih.indexOf(bugun)), top = (d, n) => d.slice(i0, i0 + n).reduce((x, y) => x + y, 0), kar = v.kar_deposu_mm[i0], olagan = v.kar_normali_mm[i0];
  const debi = v.tarih.map((_, i) => [su.az[i], su.orta[i], su.cok[i]]), kpi = (simge, ad, deger, birim, alt) => h("div", {}, ikon(simge), h("span", {}, ad), h("b", {}, deger, " ", h("small", {}, birim)), h("em", {}, alt));
  const karYazi = Math.max(kar, olagan) < 1 ? "Bu mevsimde burada kar beklenmez" : olagan < 1 ? "Olağan yılda bu günlerde kar olmaz" : `Olağanın %${sayi(100 * kar / olagan)} kadarı (${sayi(olagan)} mm)`;
  return [ust, v.tarih.at(-1) < bugun ? bilgi("Bu tahmin eski, yenileyin.") : null, !v.hava_var && bilgi("Hava tahmini alınamadığı için önümüzdeki günler geçmiş yılların ortalamasıyla hesaplandı. Kar ve toprağın bugünkü durumu yine gerçek kayıttan gelir."),
    v.yaz_kari_mm > 50 && bilgi("Bu yükseklikte kar yazın da tam erimiyor görünüyor. Model karı yıldan yıla biriktirir; kar miktarı ve ona bağlı akış burada güvenilir değildir."),
    h("div", { class: "kpi" }, kpi("hidroloji", "Dağda bekleyen kar", sayi(kar), "mm su", karYazi), kpi("damla", "Gelecek 7 gün yağmur", sayi(top(v.yagmur_mm, 7)), "mm", `Kar olarak ${sayi(top(v.kar_mm, 7))} mm`), kpi("suyolu", "Gelecek 7 gün eriyen kar", sayi(top(v.erime_mm, 7)), "mm", "Akarsuya karışır"), kpi("gol", "Gelen su, 7 gün ortalaması", debiYaz(debi.slice(i0, i0 + 7).reduce((x, y) => x + y[1], 0) / Math.min(7, debi.length - i0)), birimi("m³/s"), `Mevsim normalinin %${sayi(100 * top(v.oran, 7) / Math.min(7, debi.length - i0))} kadarı`)),
    kart(null, zamanGrafikleri(v.tarih.map(gunAdi), [
      { ad: "Yağış ve erime", birim: "mm/gün", basamak: 1, boy: 150, seriler: [{ ad: "Yağmur", renk: RENK.mavi, veri: v.yagmur_mm }, { ad: "Kar", renk: "#7d8fa3", veri: v.kar_mm }, { ad: "Eriyen kar", renk: RENK.turuncu, veri: v.erime_mm }] },
      { ad: "Dağda bekleyen kar", birim: "mm su", basamak: 0, boy: 120, seriler: [{ ad: "Bu yıl", renk: RENK.koyu, veri: v.kar_deposu_mm }, { ad: "Olağan", renk: "#9aa9b5", veri: v.kar_normali_mm }] },
      { ad: "Gelen su (yalnız bu model)", birim: "m³/s", basamak: 1, boy: 150, bant: { ad: "az ve çok su", alt: debi.map((d) => d[0]), ust: debi.map((d) => d[2]) }, seriler: [{ ad: "Beklenen", renk: RENK.mavi, veri: debi.map((d) => d[1]) }] }], { secili: i0 }).el),
    kart("Gün gün tablo", h("div", { class: "tablo uzun", id: "yagmur-tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Gün", "Nereden", "Sıcaklık °C", "Yağmur mm", "Kar mm", "Eriyen kar mm", "Dağda kar mm", "Normale göre", "Gelen su m³/s", "Az - çok m³/s"].map((x) => h("th", {}, basligi(x))))),
      h("tbody", {}, v.tarih.map((g, i) => h("tr", { class: g === bugun ? "secili" : null }, [g === bugun ? `${gunAdi(g)}, bugün` : gunAdi(g), NEREDEN[v.kaynak[i]], sayi(v.sicaklik[i], 1), mm(v.yagmur_mm[i]), mm(v.kar_mm[i]), mm(v.erime_mm[i]), mm(v.kar_deposu_mm[i]), `%${sayi(100 * v.oran[i])}`, debiYaz(debi[i][1]), `${debiYaz(debi[i][0])} - ${debiYaz(debi[i][2])}`].map((x) => h("td", {}, x))))))),
      not("Kar, eridiğinde vereceği su olarak yazılır: 1 mm su yaklaşık 1 cm taze kardır. Sıcaklık havzanın ortalama yüksekliğindedir. Üretim planı bu tahmini GloFAS akarsu tahminiyle ortalar; günleri elle değiştirmek için Üretim planı ekranındaki hava tablosunu kullanın.")),
    nasil(v)];
}
