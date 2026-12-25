// Su yolu ekranı: borudaki akış, kayıplar ve su darbesi. Kurallar: docs/kararlar/0012-su-yolu.md
import { egri, h, paylar, RENK, sayi } from "./grafik.js";
import { baslik, bilgi, boruOner, guc, hesapGirdisi, kart, kesitVerisi, not, olcu, secim, tesis } from "./ekranlar.js";
import { kesit } from "./kesit.js";
import { dalgaCizimi } from "./denge.js";
import { birimli } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const santral = () => u.proje().santraller[u.secili()];
const boruBilgisi = () => (tesis().boru ??= {});
const AGIZ = { keskin: "Keskin köşeli", yuvarlak: "Yuvarlatılmış" };

function yerelYaz() {  // ağız, dirsek ve vana seçiminden toplam K
  const y = u.acilis().yerel_kayip, b = boruBilgisi();
  santral().santral.makine.yerel_kayip_k = +(y.giris[1][b.agiz ?? "keskin"] + (b.dirsek ?? 2) * y.dirsek[1] + (b.vana ?? 1) * y.vana[1]).toPrecision(6);
}
function boruKarti() {
  const t = santral().santral, m = t.makine, captan = m.boru_capi_m != null, b = boruBilgisi(), ciz = () => setTimeout(u.ciz, 0);
  const alan = (o, k, ek, sonra) => u.sayiAlani({ alt: 0, ...ek, deger: o[k] ?? ek.varsayilan, yaz: (x) => { if (x === null) delete o[k]; else o[k] = x; sonra?.(); ciz(); } });
  const yol = secim("Boru kaybı", captan ? "cap" : "elle", [["elle", "Kaybı kendim yazarım"], ["cap", "Çap ve boydan hesapla"]], (v) => {
    if (v === "cap") { delete m.boru_kaybi_m; Object.assign(m, { boru_capi_m: +Math.sqrt(t.turbin_maks_m3s / Math.PI).toFixed(1) || 0.5, boru_boyu_m: 200 }); yerelYaz(); } else for (const k of ["boru_capi_m", "boru_boyu_m", "boru_puruzlulugu_mm", "yerel_kayip_k", "su_sicakligi_c"]) delete m[k];
  });
  if (!captan) return kart("Cebri boru", yol, alan(m, "boru_kaybi_m", { ad: "Tam debide kayıp", birim: "m", bos: true }), not("Kayıp debinin karesiyle azalır. Türbülans ve su darbesi hesabı için çap ve boydan hesaplamayı seçin."));
  const malzeme = u.acilis().boru_malzemeleri, puruz = m.boru_puruzlulugu_mm ?? 0.1;
  return kart("Cebri boru", yol, alan(m, "boru_capi_m", { ad: "Boru çapı", birim: "m", alt: 0.1, ust: 20 }), alan(m, "boru_boyu_m", { ad: "Boru boyu", birim: "m", alt: 1 }),
    secim("Boru malzemesi", puruz, [...malzeme.map(([ad, mm]) => [mm, ad]), ...(malzeme.some(([, mm]) => mm === puruz) ? [] : [[puruz, "Kendi değerim"]])], (v) => { m.boru_puruzlulugu_mm = v; }),
    alan(m, "boru_puruzlulugu_mm", { ad: "Pürüzlülük", birim: "mm", alt: 0.001, ust: 50, varsayilan: 0.1 }),
    secim("Boru ağzı", b.agiz ?? "keskin", Object.entries(AGIZ), (v) => { b.agiz = v; yerelYaz(); }),
    alan(b, "dirsek", { ad: "Dirsek", birim: "adet", ust: 50, tam: true, varsayilan: 2 }, yerelYaz), alan(b, "vana", { ad: "Vana", birim: "adet", ust: 10, tam: true, varsayilan: 1 }, yerelYaz),
    alan(m, "yerel_kayip_k", { ad: "Toplam yerel kayıp katsayısı K", birim: "", ust: 100, varsayilan: 0 }), alan(m, "su_sicakligi_c", { ad: "Su sıcaklığı", birim: "°C", ust: 40, varsayilan: 15 }),
    m.yerel_kayip_k == null && bilgi("Bu modelde ağız, dirsek ve vana kaybı henüz sayılmıyor. Birini seçin veya K değerini yazın."));
}
const bin = (x) => x >= 1e6 ? `${sayi(x / 1e6, 1)} milyon` : sayi(x);
const ACIKLAMA = { türbülanslı: "Su girdaplarla karışarak akar. Kaybı hem hız hem boru yüzeyinin pürüzü belirler.", geçiş: "Akış düzenli ile girdaplı arasındadır; kayıp hesabı burada belirsizdir.", laminer: "Su katman katman düzgün akar. HES borusunda beklenmez; debi ve çapı kontrol edin." };

function akisKartlari(r, m, t) {
  const q = t.turbin_maks_m3s, e = r.kayip_egrisi;
  return [
    kart(null, egri({ baslik: "Debiye göre düşü kaybı", birim: "m", xBirim: "m³/s", basamak: 2, seriler: [{ ad: "Toplam", renk: RENK.turuncu, alan: true, noktalar: e.map(([x, a, b]) => [x, a + b]) }, { ad: "Yalnız sürtünme", renk: RENK.mavi, noktalar: e.map(([x, a]) => [x, a]) }], dikey: [["türbin debisi", q]], not: `Kayıp yaklaşık debinin karesiyle artar: yarım debide ${sayi(ara(e, q / 2), 2)} m, tam debide ${sayi(r.kayip_m, 2)} m.` })),
    kart(null, egri({ baslik: "Sürtünme katsayısı (Moody eğrisi)", birim: "f", xBirim: "Reynolds sayısı", basamak: 4, xBasamak: 0, logX: true, seriler: [{ ad: "Bu boru", renk: RENK.mavi, noktalar: r.moody.map((n) => [n[0], n[1]]) }, { ad: "Pürüzsüz boru", renk: RENK.soluk, noktalar: r.moody.map((n) => [n[0], n[2]]) }], isaret: [["tam debi", r.reynolds, r.f, RENK.turuncu]], not: "Sağda eğri düzleşir: pürüz baskındır. 2.300 altı düzenli, 4.000 üstü türbülanslı akıştır." })),
  ];
}
const ara = (e, x) => { const i = e.findIndex((n) => n[0] >= x), [a, b] = [e[i - 1] ?? e[i], e[i]], k = b[0] > a[0] ? (x - a[0]) / (b[0] - a[0]) : 0, t = (n) => n[1] + n[2]; return t(a) + k * (t(b) - t(a)); };

function darbeKarti(r, brut) {
  const b = boruBilgisi(), d = r.darbe, oran = d.yukselme_orani, kapanma = b.kapanma_s ?? 6, enAz = r.en_az_kapanma_s, x = d.konum_m;
  const alan = (k, ek) => u.sayiAlani({ alt: 0, ...ek, deger: b[k] ?? ek.varsayilan, yaz: (v) => { if (v === null) delete b[k]; else b[k] = v; setTimeout(u.ciz, 0); } });
  const kopma = d.en_dusuk_basinc_m < -7, iyi = oran <= 0.3 && !kopma, basinc = (dizi) => dizi.map((v) => Math.max(-10, v));
  return [h("section", { class: "kart" }, h("h2", {}, "Türbin aniden kapanırsa: su darbesi"), dalgaCizimi(d, brut, kapanma),
    h("p", { class: iyi ? "bilgi iyi" : "bilgi" }, iyi ? `Vana ${sayi(kapanma, 1)} saniyede kapanınca basınç %${sayi(100 * oran)} yükselir. Boru hesabındaki %30 payın içinde.`
      : (oran > 0.3 ? `Vana ${sayi(kapanma, 1)} saniyede kapanınca basınç %${sayi(100 * oran)} yükselir; boru %30 için hesaplandı. ` : "") + (kopma ? "Boruda vakum oluşur, su kolonu kopup boruyu ezebilir. " : "") + (enAz === null ? "Kapanmayı uzatmak yetmiyor: denge bacası gerekir." : oran > 0.3 ? `En az ${sayi(enAz, 1)} saniyede kapatın, boruyu kalınlaştırın veya denge bacası ekleyin.` : "")),
    h("div", { class: "izgara", style: "margin-top:4px" }, h("div", {}, alan("kapanma_s", { ad: "Vananın kapanma süresi", birim: "s", ust: 600, varsayilan: 6 }), alan("kalinlik_mm", { ad: "Boru et kalınlığı", birim: "mm", alt: 1, ust: 500, bos: true, varsayilan: +r.kalinlik_mm.toPrecision(3), ipucu: "Boş bırakılırsa basınca göre hesaplanır." }), alan("agiz_derinligi_m", { ad: "Boru ağzının su altındaki derinliği", birim: "m", ust: 300, varsayilan: 5 })),
      h("div", { class: "olculer", style: "margin-top:0" }, olcu("Basınç dalgası", sayi(r.dalga_hizi_m_s), "m/s"), olcu("Dalganın gidip gelmesi", sayi(r.gidis_donus_s, 2), "s"), olcu("Ani kapanmada artış", sayi(r.joukowsky_m), "m su"), olcu("Suyun hızlanma süresi", sayi(r.hizlanma_s, 1), "s"))),
    r.hizlanma_s > 3 && bilgi(`Borudaki suyu hızlandırmak ${sayi(r.hizlanma_s, 1)} saniye sürüyor. 3 saniyenin üstünde güç ayarı zorlaşır; genellikle denge bacası düşünülür.`), h("button", { onclick: () => u.git("denge") }, "Denge bacasını dene")),
    h("div", { class: "ikili" },
      kart(null, egri({ baslik: "Vananın önündeki basınç", birim: "m su", xBirim: "s", basamak: 0, xBasamak: 1, sifirdan: false, seriler: [{ ad: "Basınç", renk: RENK.turuncu, noktalar: d.saat_s.map((s, i) => [s, d.vana_m[i]]) }], yatay: [["durgun su", brut]], dikey: [["vana kapandı", kapanma]] })),
      kart(null, egri({ baslik: "Boru boyunca en yüksek ve en düşük basınç", birim: "m su", xBirim: "m, borunun ağzından", basamak: 0, xBasamak: 0, seriler: [{ ad: "En yüksek", renk: RENK.turuncu, noktalar: x.map((v, i) => [v, d.en_cok_m[i] - d.boru_kotu_m[i]]) }, { ad: "En düşük", renk: RENK.mavi, noktalar: basinc(x.map((_, i) => d.en_az_m[i] - d.boru_kotu_m[i])).map((v, i) => [x[i], v]) }], yatay: [["hava basıncı", 0]], not: "Borunun içindeki basınç, kotundan ölçülür. Sıfırın altı vakumdur; -10 m'de su buharlaşır, çizgi orada kesilir." })))];
}
export function suyoluEkrani() {
  const s = santral(), t = s.santral, m = t.makine, yer = h("div", {}), ozet = h("div", {}), hazir = m?.boru_capi_m && m.boru_boyu_m;
  if (hazir) (async () => {
    const g = hesapGirdisi(), b = boruBilgisi();
    try {
      const [r, e, b2] = await Promise.all([u.istek("su_yolu", { ...g, darbe: { kapanma_s: b.kapanma_s, kalinlik_mm: b.kalinlik_mm, agiz_derinligi_m: b.agiz_derinligi_m } }), u.istek("boru_egrisi", g), u.istek("makine", { santral: t })]);
      const brutGuc = 9.81 * t.turbin_maks_m3s * t.net_dusu_m / 1000, oran = r.kayip_m / t.net_dusu_m, iletim = t.iletim_kaybi_orani ?? 0, boruSonrasi = brutGuc * (1 - oran), makine = boruSonrasi - b2.guc_mw / (1 - iletim);
      ozet.replaceChildren(h("div", { class: "olculer" }, olcu("Su hızı", sayi(r.hiz_m_s, 1), "m/s"), olcu("Akış", r.rejim), olcu("Reynolds sayısı", bin(r.reynolds)), olcu("Sürtünme kaybı", sayi(r.surtunme_m, 2), "m"), olcu("Yerel kayıp", sayi(r.yerel_m, 2), "m"), olcu("Düşünün kaybı", "%" + sayi(100 * oran, 1))),
        not(ACIKLAMA[r.rejim] + (r.hiz_m_s > 6 ? " Hız 6 m/s üstünde: aşınma ve su darbesi artar, çapı büyütün." : r.hiz_m_s < 2 ? " Hız 2 m/s altında: boru gereğinden pahalı olabilir." : "")));
      yer.replaceChildren(h("div", { class: "ikili" }, ...akisKartlari(r, m, t),
          kart(null, paylar({ baslik: "Suyun gücü nereye gidiyor?", birim: "MW", birimNotu: ", tam debide", basamak: brutGuc < 20 ? 2 : 1, satirlar: [["Şebekeye verilen", (boruSonrasi - makine) * (1 - iletim)], ["Türbin ve jeneratör kaybı", makine], ["Boru sürtünmesi", brutGuc * r.surtunme_m / t.net_dusu_m], ["Ağız, dirsek, vana", brutGuc * r.yerel_m / t.net_dusu_m], ["İletim kaybı", (boruSonrasi - makine) * iletim]] })),
          kart(null, egri({ baslik: "Boru çapına göre kayıp", birim: "m", xBirim: "m", xBasamak: 2, basamak: 2, seriler: [{ ad: "Kayıp", renk: RENK.turuncu, noktalar: e.map((x) => [x.cap_m, x.kayip_m]) }], dikey: [["şimdiki çap", m.boru_capi_m]], not: `Büyük çap az kaybettirir ama ağırdır: şimdiki boru yaklaşık ${sayi(e.reduce((a, c) => Math.abs(c.cap_m - m.boru_capi_m) < Math.abs(a.cap_m - m.boru_capi_m) ? c : a).agirlik_t)} ton çelik. En kârlı çapı En kârlı boyut ekranı bulur.` }))),
        ...darbeKarti(r, t.net_dusu_m));
    } catch (x) { yer.replaceChildren(h("p", { class: "bilgi hata" }, x.message)); }
  })();
  return [baslik("suyolu", "Su yolu ve boru", h("button", { onclick: () => u.git("tasarim") }, "En kârlı çapı bul")), h("div", { class: "sol-form" },
    m ? boruKarti() : kart("Cebri boru", bilgi("Boru ve türbin henüz seçilmedi."), h("div", { class: "ust" }, h("button", { class: "ana", onclick: () => boruOner() }, "Uygun boru ve türbini öner"), h("button", { onclick: () => u.git("turbin") }, "Kendim seçeceğim"))),
    h("div", {}, kart(null, kesit(kesitVerisi()).el, not(`Hesaplanan en büyük güç ${birimli(guc(s), "MW", 1)}, düşü ${sayi(t.net_dusu_m, 1)} m, türbin debisi ${birimli(t.turbin_maks_m3s, "m³/s", 1)}.`), ozet))), yer];
}
