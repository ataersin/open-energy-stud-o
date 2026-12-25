// Su özellikleri: sıcaklık, kum, gaz ve buzun üretime etkisi. Kurallar: docs/kararlar/0015-su-ozellikleri.md
import { aylar, cubuk, egri, h, RENK, sayi } from "./grafik.js";
import { aylikAlan, baslik, bilgi, fiz, guc, hesapGirdisi, kart, not, olcu, ort, secim, tesis } from "./ekranlar.js";
import { yagisAlani } from "./taskin.js";
import { birimli, birimIkili } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const HAVA = [0, 1, 5, 10, 14, 18, 22, 22, 17, 12, 6, 2];
const yuzde = (x) => { const a = Math.abs(100 * x); return a < 0.005 ? "%0" : `${x < 0 ? "-" : "+"}%${sayi(a, a < 0.1 ? 3 : 2)}`; };
const santral = () => u.proje().santraller[u.secili()];

function ayar() {  // yazılmayan değerler varsayımdır, projeye girmez
  const t = tesis(), hv = yagisAlani(), o = ort(t.akis_m3s) * 31.536, a = (t.su ??= {});
  return { a, d: { hava_c: [...(t.hava_c ?? HAVA)], kot_m: Math.max(0, Math.round((t.baraj.dere_kotu_m ?? 500) - Math.max(0, t.baraj.ek_dusu_m))), enlem: t.konum?.enlem ?? 39, kum_mg_l: Math.round(Math.min(1e5, hv.sediment_t_km2_yil * hv.alan_km2 / (o || 1))), tane_mm: 0.1, sert_oran: 0.7, cokeltim_orani: 0, buz_gun: 0, onarim_tl: Math.round(guc(santral()) * 1000 * 450 * 0.1 * fiz().kur_tl_usd / 1e5) * 1e5, olcek: 1, kaplama: "celik", derin: false, ...a } };
}
export function suOzellikEkrani() {
  const { a, d } = ayar(), t = tesis(), m = santral().santral.makine, ciz = () => setTimeout(u.ciz, 0), yer = h("div", {});
  const alan = (k, ek) => u.sayiAlani({ bos: true, alt: 0, ...ek, deger: d[k], yaz: (x) => { if (x === null) delete a[k]; else a[k] = x; ciz(); } });
  const iklimAl = u.dene(async () => { u.bildir("Yerin sıcaklık ortalaması alınıyor"); const i = await u.istek("iklim", t.konum); u.degistir(() => { t.hava_c = i.sicaklik; }); u.ciz(); u.bildir("Aylık hava sıcaklığı alındı."); });
  (async () => {
    try {
      const g = hesapGirdisi(), r = await u.istek("su_ozellikleri", { ...g, ...d, ortalama_fiyat_tl_mwh: g.ortalama_fiyat_tl_mwh ?? ort(g.ptf.fiyat_tl_mwh.slice(-8760)) });
      yer.replaceChildren(...sonuc(r, d, a, m));
    } catch (x) { yer.replaceChildren(h("p", { class: "bilgi hata" }, x.message)); }
  })();
  const elle = Array.isArray(a.su_c);
  return [baslik("suozellik", "Suyun özellikleri"), not("Doğal su saf değildir: sıcaklığı mevsimle değişir, kum taşır, içinde hava çözünür. Her birinin yıllık üretimi ne kadar değiştirdiğini gösterir."), yer,
    h("div", { class: "izgara" },
      kart("Sıcaklık", secim("Su sıcaklığı", elle ? "elle" : "hava", [["hava", "Hava sıcaklığından tahmin et"], ["elle", "Ölçtüğüm aylık değerler"]], (v) => { if (v === "elle") a.su_c = [3, 4, 7, 10, 13, 17, 20, 20, 17, 12, 8, 5]; else delete a.su_c; }),
        elle ? aylikAlan("su sıcaklığı", a.su_c, () => {}) : aylikAlan("hava sıcaklığı", d.hava_c, () => { t.hava_c = d.hava_c; }, true),
        !elle && t.konum && h("button", { onclick: iklimAl }, "Sıcaklığı yerime göre al"), !elle && !t.hava_c && not("Hava sıcaklığı şimdilik örnek değerdir."),
        !elle && secim("Su nereden alınıyor?", d.derin, [[false, "Yüzeye yakın"], [true, "Gölün derininden"]], (v) => { a.derin = v; }), alan("kot_m", { ad: "Santralin kotu", birim: "m", ust: 5000 })),
      kart("Kum ve mil", alan("kum_mg_l", { ad: "Akarsudaki kum ve mil", birim: "mg/L", ust: 1e5, ipucu: "Yıllık, debiye göre ağırlıklı ortalama. Boş bırakılırsa havzanın çamur veriminden hesaplanır." }), alan("tane_mm", { ad: "Ortanca tane boyu", birim: "mm", alt: 0.001, ust: 5 }), alan("sert_oran", { ad: "Kuvars ve feldispat payı", birim: "%", carpan: 0.01, ust: 100, ipucu: "Çelikten sert mineraller. Laboratuvarda ölçülür." }),
        alan("cokeltim_orani", { ad: "Çökeltim havuzunun tuttuğu", birim: "%", carpan: 0.01, ust: 100 }), secim("Çark yüzeyi", d.kaplama, [["celik", "Kaplamasız çelik"], ["kaplama", "Sert kaplama (aşınma beşte bire iner)"]], (v) => { a.kaplama = v; })),
      kart("Onarım ve buz", alan("onarim_tl", { ad: "Bir çark onarımı", birim: "TL" }), alan("onarim_yil", { ad: "Kaç yılda bir onarılıyor", birim: "yıl", alt: 1, ust: 15, tam: true, ipucu: "Boş bırakılırsa en ucuz aralık kullanılır." }), alan("olcek", { ad: "Aşınma düzeltmesi", birim: "kat", ust: 20, ipucu: "Santralinizde ölçülen verim kaybına uydurmak için." }),
        alan("buz_gun", { ad: "Buz yüzünden durulan", birim: "gün/yıl", ust: 120 })))];
}
function sonuc(r, d, a, m) {
  const s = santral().santral, ay = r.aylar, toplam = r.etkiler.reduce((x, e) => x + e.oran, 0), enCok = Math.max(1e-9, ...r.etkiler.map((e) => Math.abs(e.oran))), o = r.onarim, i = r.onarim_yil - 1, uc = (f) => [Math.min(...ay.map(f)), Math.max(...ay.map(f))];
  const [t0, t1] = uc((x) => x.su_c), [n0, n1] = uc((x) => x.viskozite_mm2_s), islenmis = m && (m.asinma_kaybi_orani != null || m.su_agirligi_orani != null), guncel = islenmis && Math.abs(m.asinma_kaybi_orani - r.model.asinma_kaybi_orani) < 1e-6 && Math.abs(m.su_agirligi_orani - r.model.su_agirligi_orani) < 1e-6;
  const isle = () => { u.degistir(() => { m.asinma_kaybi_orani = r.model.asinma_kaybi_orani; m.su_agirligi_orani = r.model.su_agirligi_orani; if (m.boru_capi_m != null) m.su_sicakligi_c = r.model.su_sicakligi_c; }); u.ciz(); u.bildir("Etkiler modele işlendi. Plan, fizibilite ve gün içi plan artık bunlarla hesaplanır."); };
  const cikar = () => { u.degistir(() => { for (const k of ["asinma_kaybi_orani", "su_agirligi_orani", "su_sicakligi_c"]) delete m[k]; }); u.ciz(); u.bildir("Etkiler modelden çıkarıldı."); };
  return [h("section", { class: "kart" }, h("div", { class: "olculer" }, olcu("Üretime toplam etki", yuzde(toplam)), olcu("Yılda", ...birimIkili(toplam * r.gelir_tl, "TL")), olcu("Su sıcaklığı", `${sayi(t0)} - ${sayi(t1)}`, "°C"), olcu("Türbinden geçen kum", sayi(r.turbin_kum_ton_yil), "ton/yıl")),
      h("div", { class: "tablo etki" }, h("table", {}, h("thead", {}, h("tr", {}, ["Etki", "", "Üretim", "MWh/yıl", "TL/yıl"].map((x) => h("th", {}, x)))), h("tbody", {}, r.etkiler.toSorted((x, y) => Math.abs(y.oran) - Math.abs(x.oran)).map((e) => h("tr", {}, h("td", {}, e.ad), h("td", {}, h("i", { style: `width:${Math.max(1, 100 * Math.abs(e.oran) / enCok)}%;background:${e.oran < 0 ? RENK.turuncu : RENK.mavi}` })), h("td", {}, yuzde(e.oran)), h("td", {}, sayi(e.enerji_mwh, Math.abs(e.enerji_mwh) < 10 ? 1 : 0)), h("td", {}, sayi(e.gelir_tl))))))),
      not("Karşılaştırma: 15 °C, temiz, 1.000 kg/m³ su. Çözünmüş havanın güce etkisi ölçülemeyecek kadar küçüktür; kavitasyon ve balıklar için önemlidir."),
      m ? h("div", { class: "ust" }, h("button", { class: "ana", disabled: guncel, onclick: isle }, guncel ? "Etkiler modelde" : islenmis ? "Modeldeki etkileri güncelle" : "Etkileri modele işle"), islenmis && h("button", { class: "sade", onclick: cikar }, "Modelden çıkar")) : bilgi("Etkileri modele işlemek için Türbin ve jeneratör ekranında türbin tipi seçin.")),
    a.kum_mg_l == null && bilgi(`Kum miktarı ölçülmedi: ${sayi(d.kum_mg_l)} mg/L, havzanın varsayılan çamur veriminden bulundu. Aşınma sonucu buna doğrudan bağlıdır ve birkaç kat yanılabilir. Su örneğiyle ölçülen değeri yazın.`),
    r.buz_aylari.length > 0 && !d.buz_gun && !a.su_c && bilgi(`${r.buz_aylari.map((k) => aylar[k]).join(", ")} ayında hava ortalaması sıfırın altında. Su alma ağzında buz ızgarayı tıkayabilir. Durulan gün yazılmadığı için üretimden düşülmedi.`),
    h("div", { class: "ikili" },
      kart(null, egri({ baslik: "Çark kaç yılda bir onarılmalı?", birim: "milyon TL/yıl", xBirim: "yıl", xBasamak: 0, basamak: 1, seriler: [{ ad: "Toplam", renk: RENK.koyu, noktalar: o.yil.map((y, k) => [y, (o.kayip_tl[k] + o.onarim_tl[k]) / 1e6]) }, { ad: "Kaybolan gelir", renk: RENK.turuncu, noktalar: o.yil.map((y, k) => [y, o.kayip_tl[k] / 1e6]) }, { ad: "Onarım", renk: RENK.mavi, noktalar: o.yil.map((y, k) => [y, o.onarim_tl[k] / 1e6]) }], dikey: [[a.onarim_yil ? "seçilen" : "en ucuz", r.onarim_yil]] }),
        not(r.yillik_asinma < 1e-5 ? "Bu suda aşınma yok denecek kadar az." : `Kum her yıl verimden ${yuzde(-r.yillik_asinma).slice(1)} götürür. ${o.en_iyi_yil >= 15 ? "En ucuzu 15 yıldan uzun aralıktır." : `En ucuz onarım aralığı ${o.en_iyi_yil} yıl`}${o.en_iyi_yil < 15 ? `; ${r.onarim_yil} yılda bir onarımın yıllık bedeli ${birimli((o.kayip_tl[i] + o.onarim_tl[i]) / 1e6, "milyon TL", 1)}.` : ""}`), r.durma_mg_l != null && r.durma_mg_l < 1e5 && not(`Suda ${sayi(r.durma_mg_l / 1000, 1)} g/L'den çok kum varken çalışmak, kazandırdığından fazla aşındırır. O saatlerde durmak daha kârlıdır.`)),
      kart(null, cubuk({ baslik: "Suyun taşıdığı kum", birim: "mg/L", seriler: [{ ad: "Akarsuda", renk: RENK.soluk, veri: ay.map((x) => x.kum_mg_l) }, { ad: "Türbinde", renk: RENK.turuncu, veri: ay.map((x) => x.turbin_kum_mg_l) }], not: `Gölde ve havuzda tutulan: %${sayi(100 * (1 - (1 - r.tutma) * (1 - d.cokeltim_orani)))}. Türbine ulaşan tanenin ortancası ${sayi(r.turbin_tane_mm, 3)} mm.` })),
      kart(null, cubuk({ baslik: "Su sıcaklığı", birim: "°C", basamak: 0, seriler: [{ ad: "Su", renk: RENK.mavi, veri: ay.map((x) => x.su_c) }], not: `Soğuk su ağdalıdır: viskozite ${sayi(n0, 2)} ile ${sayi(n1, 2)} mm²/s arasında değişir.` })),
      ay[0].reynolds != null ? kart(null, cubuk({ baslik: "Reynolds sayısı, tam debide", birim: "milyon", basamak: 1, seriler: [{ ad: "Reynolds", renk: RENK.mavi, veri: ay.map((x) => x.reynolds / 1e6) }], not: `Hız hep ${sayi(r.hiz_m_s, 2)} m/s; hızı debi ve boru çapı belirler, sıcaklık değiştirmez. Akış her ay türbülanslıdır; boru kaybı ${sayi(Math.min(...ay.map((x) => x.kayip_m)), 2)} ile ${sayi(Math.max(...ay.map((x) => x.kayip_m)), 2)} m arasında oynar.` })) : kart("Boruda Reynolds sayısı", not("Boru çapı ve boyu yazılınca sıcaklığın akışa etkisi de hesaplanır."), h("button", { onclick: () => u.git("suyolu") }, "Boruyu yaz"))),
    kart("Ay ay su", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Ay", "Su °C", "Yoğunluk kg/m³", "Viskozite mm²/s", "Oksijen mg/L", "Boru kaybı m", "Sürtünme f", "En yüksek kurulum m"].map((x) => h("th", {}, x)))), h("tbody", {}, ay.map((x, k) => h("tr", {}, h("td", {}, aylar[k]), h("td", {}, sayi(x.su_c, 1)), h("td", {}, sayi(x.yogunluk_kg_m3, 1)), h("td", {}, sayi(x.viskozite_mm2_s, 2)), h("td", {}, sayi(x.oksijen_mg_l, 1)), h("td", {}, x.kayip_m == null ? "-" : sayi(x.kayip_m, 3)), h("td", {}, x.f == null ? "-" : sayi(x.f, 5)), h("td", {}, x.kurulum_m == null ? "-" : sayi(x.kurulum_m, 1))))))),
      not("En yüksek kurulum: kavitasyon olmadan çarkın kuyruk suyundan ne kadar yukarı konabileceği. Eksi değer, çarkın suyun altında kalması gerektiğini söyler. Pelton türbinde aranmaz."))].filter(Boolean);
}
