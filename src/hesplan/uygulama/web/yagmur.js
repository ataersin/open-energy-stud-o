// Yağmur ve kar tahmini: gün gün tablo, havzadaki kar ve yöntemin anlatımı. Kurallar: docs/kararlar/0041-yagmur-ve-kar.md
import { acilir, baslik, bilgi, debiYaz, hesapGirdisi, kart, not, tesis } from "./ekranlar.js";
import { aylar, cubuk, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { ikon } from "./ikon.js";
import { girdi, havaAl, varsayilan, yagisOrani } from "./takvim.js";
import { yagisAlani } from "./taskin.js";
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
// Son günlerin ve gelecek haftanın saatlik yağışı ile gelen suyu; öbür ekranlar da kullanır
export async function saatlikAkis(i = u.secili()) {
  const t = tesis(i), a = i === u.secili() ? varsayilan() : t.isletme, hava = a?.hava_saatlik;
  if (!hava) return null;
  const alan = yagisAlani(i), yagis = t.yagis_mm?.reduce((x, y) => x + y, 0), akisMm = t.akis_m3s.reduce((x, y) => x + y, 0) / 12 * 31536 / alan.alan_km2;
  return u.istek("saatlik_akis", { su: girdi(i), hava: { zaman: hava.zaman, yagis_mm: hava.yagis_mm, sicaklik: hava.sicaklik }, alan_km2: alan.alan_km2, toplanma_saat: alan.toplanma_saat ?? null, akis_payi: yagis > 0 ? akisMm / yagis : null });
}
const topla = (d) => d.reduce((x, y) => x + y, 0), simdiki = () => new Date(Date.now() + 3 * 36e5).toISOString().slice(0, 13) + ":00";
async function haftaKarti() {
  const t = tesis(), hava = varsayilan().hava_saatlik;
  if (!hava) return null;
  let r;
  try { r = await saatlikAkis(); } catch (e) { return bilgi(e.message); }
  const bugun = u.acilis().bugun, i0 = Math.max(0, r.zaman.findIndex((z) => z.slice(0, 10) === bugun) - 48), kes = (d) => d.slice(i0), z = kes(r.zaman), yagis = kes(r.yagis_mm), gelen = kes(r.gelen_m3s), az = kes(r.gelen_az_m3s), cok = kes(r.gelen_cok_m3s), hizli = kes(r.yagmurdan_m3s);
  const gunler = [...new Set(z.map((x) => x.slice(0, 10)))], saat = (x) => `${gunAdi(x.slice(0, 10))} ${x.slice(11, 16)}`, simdi = Math.max(0, z.indexOf(simdiki())), ileri = z.map((_, i) => i).filter((i) => i >= simdi), enBuyuk = (d, l) => l.reduce((x, i) => d[i] > d[x] ? i : x, l[0]);
  const yagan = enBuyuk(yagis, ileri), tepe = enBuyuk(gelen, ileri), bugunku = topla(yagis.filter((_, i) => z[i].startsWith(bugun))), hafta = topla(ileri.map((i) => yagis[i])), alan = yagisAlani();
  const kpi = (ad, deger, birim, alt) => h("div", {}, h("span", {}, ad), h("b", {}, deger, " ", h("small", {}, birim)), h("em", {}, alt));
  const satir = (g) => { const l = z.map((x, i) => [x, i]).filter(([x]) => x.startsWith(g)).map((x) => x[1]), en = enBuyuk(yagis, l), y = topla(l.map((i) => yagis[i])), q = l.map((i) => gelen[i]); return h("tr", { class: g === bugun ? "secili" : null }, [g === bugun ? `${gunAdi(g)}, bugün` : gunAdi(g), sayi(y, 1), y < 0.1 ? "" : `${z[en].slice(11, 16)} (${sayi(yagis[en], 1)} mm)`, debiYaz(topla(q) / q.length), `${debiYaz(Math.min(...q))} - ${debiYaz(Math.max(...q))}`, `${debiYaz(topla(l.map((i) => az[i])) / l.length)} - ${debiYaz(topla(l.map((i) => cok[i])) / l.length)}`].map((x) => h("td", {}, x))); };
  return [acilir("yagis-hafta", "Bu hafta: saat saat yağış ve gelen su", true,
    h("div", { class: "kpi" }, kpi("Bugün yağan ve yağacak", sayi(bugunku, 1), "mm", "00:00-24:00 toplamı"), kpi("Şu andan sonraki 7 gün", sayi(hafta, 1), "mm", hafta < 0.5 ? "Yağış beklenmiyor" : `En çok ${saat(z[yagan])}, saatte ${sayi(yagis[yagan], 1)} mm`), kpi("Şu an gelen su", debiYaz(gelen[simdi]), birimi("m³/s"), "Tahmin, ölçüm değil"), kpi("Haftanın en çok suyu", debiYaz(gelen[tepe]), birimi("m³/s"), saat(z[tepe]))),
    zamanGrafikleri(z.map(saat), [
      { ad: "Saatlik yağış", birim: "mm/saat", basamak: 1, boy: 130, seriler: [{ ad: "Yağış", renk: RENK.mavi, veri: yagis, dolgu: true }] },
      { ad: "Gelen su", birim: "m³/s", basamak: gelen[tepe] < 10 ? 2 : 1, boy: 190, bant: { ad: "az ve çok su", alt: az, ust: cok }, seriler: [{ ad: "Beklenen", renk: RENK.koyu, veri: gelen }, { ad: "Bunun yeni yağmurdan geleni", renk: RENK.mavi, veri: hizli }] }], { secili: simdi }).el,
    h("div", { class: "tablo", id: "yagis-gunler" }, h("table", {}, h("thead", {}, h("tr", {}, ["Gün", "Yağış mm", "En çok yağan saat", "Gelen su m³/s", "Gün içinde az - çok m³/s", "Tahmin aralığı m³/s"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, gunler.map(satir)))),
    h("details", {}, h("summary", {}, "Saat saat tablo"), h("div", { class: "tablo uzun", id: "yagis-saatler" }, h("table", {}, h("thead", {}, h("tr", {}, ["Saat", "Yağış mm", "Sıcaklık °C", "Gelen su m³/s", "Yeni yağmurdan m³/s"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, z.map((x, i) => h("tr", { class: i === simdi ? "secili" : null }, [saat(x), mm(yagis[i]), sayi(kes(r.sicaklik)[i]), debiYaz(gelen[i]), hizli[i] < 0.005 ? "" : debiYaz(hizli[i])].map((y) => h("td", {}, y)))))))),
    not(`Yağış ve sıcaklık: Open-Meteo, Avrupa, ABD ve Alman hava modellerinin ortalaması, ${gunAdi(hava.gun)} günü alındı. Uygulama açılınca günde bir kez kendiliğinden yenilenir. Günün toplam suyu üretim planıyla aynıdır; saatlere yağmurun geliş hızıyla dağıtılır.`)),
  acilir("yagis-gecikme", "Yağmur ne kadar sonra gelir?", true,
    h("p", {}, `Yağmur akarsuya hemen gelmez. Santralin üstündeki ${sayi(alan.alan_km2, alan.alan_km2 < 100 ? 1 : 0)} km² araziye düşen su önce yamaçlardan derelere, oradan santrale akar. En uzaktaki damlanın yolu burada yaklaşık `, h("b", {}, `${sayi(r.toplanma_saat, 1)} saat`), " sürer."),
    h("ol", { id: "gecikme-adim" },
      h("li", {}, h("b", {}, "Ne kadarı akar? "), `Yağmurun yaklaşık %${sayi(100 * r.akis_payi)} kadarı akarsuya geçer; kalanını toprak tutar veya buharlaşır. Bu pay, santralinizin yıllık akışının yıllık yağışa oranıdır.`),
      h("li", {}, h("b", {}, "Ne zaman gelir? "), `Bir saatlik yağmurun suyu en çok ${r.tepe_saat}. saatte gelir, yarısı ${r.yarisi_saat} saatte, neredeyse tamamı ${r.hepsi_saat} saatte geçer.`),
      h("li", {}, h("b", {}, "Ne kadar su eder? "), `Örnek: bir saatte 10 mm yağarsa gelen suya en çok ${debiYaz(Math.max(...r.ornek_m3s))} ${birimi("m³/s")} eklenir. Hesap: yağış (mm) x yağış alanı (km²) x akan pay / 3,6, saatlere bölünür.`),
      h("li", {}, h("b", {}, "Kalanı ne olur? "), "Toprağa sızan su günler, haftalar sonra kaynaklardan çıkar; yağış yokken akan su budur. Kar olarak düşen ise eriyene kadar dağda bekler.")),
    h("div", { class: "ikili" }, cubuk({ baslik: "Bir saatte 10 mm yağarsa sonraki saatlerde gelen su", birim: "m³/s", basamak: Math.max(...r.ornek_m3s) < 10 ? 2 : 1, etiketler: r.ornek_m3s.map((_, i) => String(i + 1)), seriler: [{ ad: "Eklenen su", renk: RENK.mavi, veri: r.ornek_m3s }], not: "Alt eksen: yağmurun başlamasından sonraki saat." }),
    h("div", {}, u.sayiAlani({ ad: "Suyun toplanma süresi", birim: "saat", alt: 0.1, ust: 240, bos: true, deger: alan.toplanma_saat, ipucu: "Boş bırakılırsa yağış alanından bulunur: 0,76 x alan^0,38. Kendi gözleminiz varsa yazın: şiddetli yağmurdan kaç saat sonra su yükseliyor?", yaz: (x) => { if (x === null) delete alan.toplanma_saat; else alan.toplanma_saat = x; setTimeout(u.ciz, 0); } }),
    alan.varsayim && bilgi("Yağış alanı haritadan ölçülmedi, yıllık akıştan kabaca varsayıldı. Santralin yerini haritadan seçerseniz gerçek alan kullanılır."))),
    not("Yöntem: SCS birim hidrografı ve Pilgrim-McDermott toplanma süresi. Yağmurun bütün alana eşit düştüğü ve üstteki barajların suyu tutmadığı varsayılır; saatlik tahmin ölçümle doğrulanmadı."))];
}
export async function yagmurEkrani() {
  const t = tesis(), a = varsayilan(), v = a.yagis, bugun = u.acilis().bugun, ust = baslik("yagmur", "Yağmur ve kar tahmini", h("button", { class: "ana", onclick: havaAl() }, v ? "Tahmini yenile" : "Tahmini al"));
  if (!v) return [ust, await haftaKarti(), h("p", {}, "Santralin üstündeki havzaya önümüzdeki 30 günde ne kadar yağmur ve kar düşeceğini, dağda ne kadar kar beklediğini ve bunun gelen suyu nasıl değiştireceğini gösterir."), bilgi(t.konum ? "30 günlük tahmin henüz alınmadı. İnternet gerekir." : "Önce santralin yeri gerekli. Haritadan seçin veya Üretim planı ekranındaki Hava ve akarsu tahmini bölümüne enlem ve boylamı yazın."), nasil(null)];
  const su = await u.istek("yagis_debisi", { akis_m3s: hesapGirdisi().akis_m3s, yagis_modeli: yagisOrani(a) });  // üretim planıyla aynı hesap
  const i0 = Math.max(0, v.tarih.indexOf(bugun)), top = (d, n) => d.slice(i0, i0 + n).reduce((x, y) => x + y, 0), kar = v.kar_deposu_mm[i0], olagan = v.kar_normali_mm[i0];
  const debi = v.tarih.map((_, i) => [su.az[i], su.orta[i], su.cok[i]]), kpi = (simge, ad, deger, birim, alt) => h("div", {}, ikon(simge), h("span", {}, ad), h("b", {}, deger, " ", h("small", {}, birim)), h("em", {}, alt));
  const karYazi = Math.max(kar, olagan) < 1 ? "Bu mevsimde burada kar beklenmez" : olagan < 1 ? "Olağan yılda bu günlerde kar olmaz" : `Olağanın %${sayi(100 * kar / olagan)} kadarı (${sayi(olagan)} mm)`;
  return [ust, await haftaKarti(), h("h2", { class: "bolum" }, "Önümüzdeki 30 gün"), v.tarih.at(-1) < bugun ? bilgi("Bu tahmin eski, yenileyin.") : null, !v.hava_var && bilgi("Hava tahmini alınamadığı için önümüzdeki günler geçmiş yılların ortalamasıyla hesaplandı. Kar ve toprağın bugünkü durumu yine gerçek kayıttan gelir."),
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
