// Göl kotları: karakteristik kotlar, gelen ve giden debiyle kotun gidişi, aylık işletme bandı. Kurallar: docs/kararlar/0021-kotlar-ve-kural-egrisi.md
import { aylar, egri, h, RENK, s as svg, sayi, zamanGrafikleri } from "./grafik.js";
import { baslik, bilgi, debiYaz, golEgrisi, kart, not, olcu, ort, tesis } from "./ekranlar.js";
import { taskinGirdisi } from "./taskin.js";
import { birimi, basligi } from "./olcu.js";

let u, yilTipi = "orta";
export const bagla = (uygulama) => { u = uygulama; };
const santral = () => u.proje().santraller[u.secili()];
const GUNLER = Array.from({ length: 365 }, (_, i) => { const d = new Date(Date.UTC(2026, 0, 1 + i)); return `${d.getUTCDate()} ${aylar[d.getUTCMonth()]}`; });
const YIL = [["kurak", "Kurak yıl"], ["orta", "Ortalama yıl"], ["sulu", "Sulu yıl"]];

export function kuralAyari(i = u.secili()) {
  const k = tesis(i).kural ?? {};
  return { kurak_orani: k.kurak_orani ?? 0.6, sulu_orani: k.sulu_orani ?? 1.5, guvenli_pay: k.guvenli_pay ?? 0.7 };
}
function girdi() {
  const i = u.secili(), t = tesis(i), s = santral(), k = t.kural ?? {}, m = s.santral.makine;
  return { ...k, ...kuralAyari(i), akis_m3s: t.akis_m3s, can_suyu_orani: t.can_orani, rezervuar: { min_hm3: s.rezervuar.min_hm3, maks_hm3: s.rezervuar.maks_hm3 }, turbin_maks_m3s: s.santral.turbin_maks_m3s / (m?.isale_capi_m ? 1 : m?.boru_adedi ?? 1), gol_egrisi: golEgrisi(i), dere_kotu_m: t.baraj.dere_kotu_m ?? k.dere_kotu_m ?? 0, ek_dusu_m: t.baraj.ek_dusu_m, agiz_capi_m: m?.isale_capi_m ?? m?.boru_capi_m ?? null };
}
const alan = (k, ek) => { const t = tesis(); return u.sayiAlani({ ...ek, deger: t.kural?.[k] ?? ek.varsayilan ?? null, yaz: (x) => { t.kural ??= {}; if (x === null) delete t.kural[k]; else t.kural[k] = x; setTimeout(u.ciz, 0); } }); };

export async function kotlarEkrani() {
  const t = tesis(), g = girdi(), ust = baslik("baraj", "Göl kotları");
  const taskin = taskinGirdisi(), tas = await u.istek("taskin", taskin).catch(() => null);
  const c = await u.istek("dolma", { maks_hm3: g.rezervuar.maks_hm3, ortalama_akis_m3s: ort(t.akis_m3s), sediment_t_km2_yil: t.havza.sediment_t_km2_yil, alan_km2: t.havza.alan_km2 }).catch(() => null);
  Object.assign(g, { taskin_yukselme_m: tas?.secili.yukselme_m ?? null, hava_payi_m: taskin.hava_payi_m, olu_hacim_hm3: c ? g.rezervuar.maks_hm3 - c.hacim_hm3[50] : 0 });
  let r;
  try { r = await u.istek("kotlar", g); } catch (e) { return [ust, h("p", { class: "bilgi hata" }, e.message)]; }
  const kot = Object.fromEntries(r.kotlar.map((x) => [x.kod, x.kot_m])), y = r.yillar[yilTipi], deniz = g.dere_kotu_m > 0, b1 = kot.maks - kot.min < 5 ? 2 : 1;
  const dusuk = kot.min < r.en_az_oneri_m - 0.05, kucuk = r.depo_gun < 5;
  return [ust,
    h("div", { class: "olculer" }, olcu("En yüksek işletme kotu", sayi(kot.maks, b1), "m"), olcu("En düşük işletme kotu", sayi(kot.min, b1), "m"), olcu("Kuyruksuyu kotu", sayi(kot.kuyruk, 1), "m"), olcu("Düşü", `${sayi(r.dusu_m[0], 1)} - ${sayi(r.dusu_m[1], 1)}`, "m"), olcu("Kurak yılda güvenli debi", debiYaz(r.guvenli_m3s), birimi("m³/s"))),
    h("div", { class: "ikili" }, kart("Barajın kotları", cetvel(r.kotlar), not(deniz ? "Kotlar deniz seviyesinden metredir." : "Dere yatağının deniz seviyesinden yüksekliği yazılmadığı için dere yatağı 0 m sayıldı."), dusuk ? h("p", { class: "bilgi" }, r.en_az_oneri_m > kot.maks ? "Bu hızla çamur 50 yılda gölün çoğunu doldurup su alma ağzına ulaşır. Dip savağı, çamur geçidi veya temizleme planı gerekir." : `En düşük işletme kotu ${sayi(kot.min, 1)} m, ama su alma ağzına hava girmemesi için en az ${sayi(r.en_az_oneri_m, 1)} m önerilir.`) : not(`Su alma ağzı için gereken en az kot ${sayi(r.en_az_oneri_m, 1)} m; en düşük işletme kotu bunun üstünde.`)),
      seyirKarti(g, kot, r)),
    kart("Her ay göl hangi kotlar arasında kalmalı?", h("p", {}, "Üst sınırın üstünde göl taşma riskine girer, tam yükle çalışılır. Alt sınırın altında kurak dönem için su kalmaz, üretim kısılır. İki sınır, gelen ve giden suyun yıl boyu hesabından çıkar."), kucuk && bilgi(`Bu göl ortalama akışla ${sayi(r.depo_gun, 1)} günde dolar. Mevsimlik saklama yapamaz; aylık sınır yerine saatlik plan önemlidir.`),
      h("div", { class: "ust" }, YIL.map(([k, ad]) => h("button", { class: k === yilTipi ? "ana" : "", "aria-pressed": String(k === yilTipi), onclick: () => { yilTipi = k; u.ciz(); } }, ad))),
      zamanGrafikleri(GUNLER, [{ ad: "Göl kotu", birim: "m", basamak: b1, boy: 230, sinirlar: [["en yüksek işletme kotu", kot.maks], ["en düşük işletme kotu", kot.min]], bant: { ad: "izin verilen aralık", alt: r.bant_alt, ust: r.bant_ust }, seriler: [{ ad: "Göl", renk: RENK.koyu, veri: y.gol }] }, { ad: "Su", birim: "m³/s", basamak: 1, boy: 160, seriler: [{ ad: "Gelen", renk: RENK.mavi, veri: y.gelen }, { ad: "Giden", renk: RENK.turuncu, veri: y.giden }] }]).el,
      h("label", { class: "kutu" }, h("input", { type: "checkbox", checked: !!t.kural?.uygula, onchange: (o) => { u.degistir(() => { (t.kural ??= {}).uygula = o.target.checked; }); u.bildir(o.target.checked ? "Simülasyon artık bu kotların dışına çıkmaz." : "Simülasyon yalnız en az ve en çok kota uyar."); } }), h("span", {}, "Simülasyon bu aralığın dışına çıkmasın"))),
    h("div", { class: "ikili" }, kart("Ay ay kotlar", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Ay", "Alt m", "Üst m", "Göl m", "Gelen m³/s", "Giden m³/s"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, r.aylik.map((x) => h("tr", {}, [aylar[x.ay], sayi(x.alt_m, b1), sayi(x.ust_m, b1), sayi(x.gol_m, b1), debiYaz(x.gelen_m3s), debiYaz(x.giden_m3s)].map((v) => h("td", {}, v))))))), not("Sınırlar ay başı içindir. Göl kotu ile gelen ve giden debi ortalama yılın ay ortalamasıdır.")),
      kart("Varsayımlar", alan("kurak_orani", { ad: "Kurak yıl, ortalamanın", birim: "%", carpan: 0.01, alt: 5, ust: 100, varsayilan: 0.6 }), alan("sulu_orani", { ad: "Sulu yıl, ortalamanın", birim: "%", carpan: 0.01, alt: 100, ust: 500, varsayilan: 1.5 }), alan("guvenli_pay", { ad: "Kurak döneme saklama payı", birim: "%", carpan: 0.01, alt: 0, ust: 100, varsayilan: 0.7, ipucu: "%100: kurak yılda verilebilen en büyük sabit debiyi garanti eder. %0: alt sınır yalnız en düşük işletme kotudur." }), !t.baraj.dere_kotu_m && alan("dere_kotu_m", { ad: "Dere yatağının kotu", birim: "m", alt: 0, ust: 5000, bos: true }), alan("dere_genisligi_m", { ad: "Santral çıkışında dere genişliği", birim: "m", alt: 0.5, bos: true, ipucu: `Boşsa akıştan kestirilir: ${sayi(r.dere_genisligi_m, 1)} m` }), alan("dere_egimi", { ad: "Dere eğimi", birim: "%", carpan: 0.01, alt: 0.001, ust: 50, varsayilan: 0.005 }), not("Taşkın yükselmesi ve hava payı Taşkın ekranından, 50 yıllık çamur Akış ekranındaki değerden gelir."))),
    h("div", { class: "ikili" }, kart(null, egri({ baslik: "Kuyruksuyu: debi arttıkça santral çıkışındaki su yükselir", birim: "m", xBirim: "m³/s", xBasamak: 0, basamak: 2, sifirdan: false, seriler: [{ ad: "Kuyruksuyu kotu", renk: RENK.mavi, noktalar: r.kuyruk_egrisi }], dikey: [["tam yük", g.turbin_maks_m3s]], not: "Düzgün akım (Manning). Yükselen kuyruksuyu düşüyü azaltır; üretim planları ve kârlılık bunu sayar." })),
      kart(null, egri({ baslik: "Gelen eksi giden debiye göre göl kaç metre oynar?", birim: "m/gün", xBirim: "m³/s", xBasamak: 0, basamak: 2, sifirdan: false, seriler: [["min", "Göl düşükken", RENK.turuncu], ["maks", "Göl doluyken", RENK.mavi]].filter(([k]) => r.hiz[k]).map(([k, ad, renk]) => ({ ad, renk, noktalar: r.hiz[k] })), yatay: [["değişmez", 0]], not: "Göl dolu iken yüzeyi geniştir, aynı su kotu daha az değiştirir." })))];
}

// Kotların düşey cetveli: baraj, göl ve kuyruksuyu gerçek düşey ölçekte
function cetvel(liste) {
  const EN = 560, BOY = 360, k = Object.fromEntries(liste.map((x) => [x.kod, x.kot_m])), ust = k.kret, alt = Math.min(k.kuyruk, k.dere), pay = 0.04 * (ust - alt || 1), y = (z) => 18 + (ust + pay - z) / (ust - alt + 2 * pay) * (BOY - 36);
  const sirali = liste.toSorted((a, b) => b.kot_m - a.kot_m), etiket = [];
  let son = -Infinity;
  for (const x of sirali) { son = Math.max(y(x.kot_m), son + 21); etiket.push([x, son]); }
  let tasma = Math.max(0, son - (BOY - 6));
  for (let i = etiket.length - 1; i >= 0 && tasma > 0; i--) { etiket[i][1] = Math.min(etiket[i][1], i === etiket.length - 1 ? BOY - 6 : etiket[i + 1][1] - 21); }
  const L = 190, dere = y(k.dere), renk = { maks: RENK.mavi, min: RENK.mavi, taskin: RENK.turuncu };
  return svg("svg", { viewBox: `0 0 ${EN} ${BOY}`, role: "img", "aria-label": "Barajın kotları" },
    svg("rect", { x: 0, y: y(k.min), width: 150, height: Math.max(0, dere - y(k.min)), fill: "#2b7da1" }), svg("rect", { x: 0, y: y(k.maks), width: 150, height: Math.max(0, y(k.min) - y(k.maks)), fill: "#8cc4dc" }),
    svg("rect", { x: 0, y: y(k.olu), width: 150, height: Math.max(0, dere - y(k.olu)), fill: "#a08c66" }),
    svg("path", { d: `M150 ${dere}V${y(k.kret)}h12L${L + 6} ${dere}Z`, fill: "#b9c0c0", stroke: "#7d8888" }), svg("rect", { x: 142, y: y(k.agiz) - 9, width: 14, height: 9, fill: RENK.koyu }),
    svg("path", { d: `M0 ${dere}H${L + 6}L${L + 24} ${y(k.kuyruk)}H250V${BOY}H0Z`, fill: "#8b8066" }), svg("rect", { x: L + 22, y: Math.min(y(k.kuyruk_tam), y(k.kuyruk) - 3), width: 32, height: 5, fill: "#2b7da1" }),
    ...etiket.flatMap(([x, e]) => [svg("path", { d: `M${["kuyruk", "kuyruk_tam"].includes(x.kod) ? 250 : 162} ${y(x.kot_m)}H262L282 ${e}H290`, fill: "none", stroke: renk[x.kod] ?? "#8a9aa0", "stroke-width": renk[x.kod] ? 2 : 1, "stroke-dasharray": renk[x.kod] ? null : "4 3" }), svg("text", { x: 296, y: e + 4, style: `font-size:13px;fill:var(--yazi);${renk[x.kod] ? "font-weight:600" : ""}` }, x.ad), svg("text", { x: EN - 2, y: e + 4, "text-anchor": "end", style: "font-size:13px;fill:var(--yazi);font-weight:600" }, `${sayi(x.kot_m, 1)} m`)]));
}

// Sabit gelen ve giden debiyle kot
function seyirKarti(g, kot, r) {
  const t = tesis(), a = (t.kotDenemesi ??= {}), yer = h("div", {}), orta = +((kot.min + kot.maks) / 2).toFixed(2), sinirla = (x) => Math.min(kot.maks, Math.max(kot.min, x));
  const d = { gelen_m3s: a.gelen_m3s ?? +r.ortalama_m3s.toPrecision(3), giden_m3s: a.giden_m3s ?? g.turbin_maks_m3s, kot_m: sinirla(a.kot_m ?? orta), gun: a.gun ?? 10 };
  const kutu = (k, ek) => u.sayiAlani({ ...ek, deger: d[k], yaz: (x) => { a[k] = x; setTimeout(u.ciz, 0); } });
  u.istek("kot_seyir", { ...d, gol_egrisi: g.gol_egrisi, dere_kotu_m: g.dere_kotu_m, rezervuar: g.rezervuar }).then((x) => {
    const sinir = x.yon === "dolar" ? "en yüksek kota" : "en düşük kota", sure = x.sinira_gun;
    yer.replaceChildren(h("p", {}, h("b", {}, x.yon === "değişmez" ? "Göl kotu değişmez." : sure < 1e-6 ? `Göl zaten ${x.yon === "dolar" ? "dolu, fazla su savaktan akar" : "en düşük kotta, türbin durur"}.` : `Göl ${x.yon} ve ${sure < 2 ? `${sayi(sure * 24, 1)} saatte` : `${sayi(sure, 1)} günde`} ${sinir} ulaşır.`), ` ${sayi(d.gun)} gün sonra kot ${sayi(x.son_kot_m, 2)} m.`),
      egri({ baslik: "Göl kotu", birim: "m", xBirim: "gün", xBasamak: 0, basamak: 1, boy: 190, sifirdan: false, seriler: [{ ad: "Kot", renk: RENK.mavi, noktalar: x.gun.map((v, i) => [v, x.kot[i]]) }], yatay: [["en yüksek", x.ust_m], ["en düşük", x.alt_m]] }));
  }, (e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message)));
  return kart("Bu debiyle göl nereye gider?", kutu("gelen_m3s", { ad: "Gelen debi", birim: "m³/s", alt: 0 }), kutu("giden_m3s", { ad: "Giden debi", birim: "m³/s", alt: 0 }), kutu("kot_m", { ad: "Şimdiki göl kotu", birim: "m", alt: +kot.min.toFixed(3), ust: +kot.maks.toFixed(3) }), kutu("gun", { ad: "Kaç gün sonra?", birim: "gün", alt: 1, ust: 365 }), yer);
}
