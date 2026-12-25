// Türbin seçimi: çalışma alanı haritası, tiplerin yıllık üretim karşılaştırması ve verim tepesi.
// Kurallar: docs/kararlar/0051-turbin-secimi.md
import { aylikSureklilik, baslik, bilgi, kart, not, ort, seviye, tesis } from "./ekranlar.js";
import { h, kutula, RENK, s, sayi } from "./grafik.js";
import { basligi, birimi, birimli, olcuDeger } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const ALANLAR = { pelton: ["Pelton", "#7a5195"], francis: ["Francis", "#1a78a0"], kaplan: ["Kaplan", "#2f8f5b"], uskur: ["Sabit kanatlı pervane", "#8a9aa0"], capraz: ["Çapraz akışlı", "#c2510c"] };
const santral = () => u.proje().santraller[u.secili()];
const EN = 500, SOL = 58, SAG = 14, UST = 24, ALT = 40;

// ---- Çalışma alanı: ünite debisi ve düşü, iki eksen de logaritmik ----
function haritaCiz(harita, debi, dusu, unite) {
  const boy = 400, X = [0.02, 1000], Y = [1.5, 1500], log = Math.log10;
  const x = (v) => SOL + log(v / X[0]) / log(X[1] / X[0]) * (EN - SOL - SAG), y = (v) => boy - ALT - log(v / Y[0]) / log(Y[1] / Y[0]) * (boy - UST - ALT);
  const isaret = [[0.1, 1, 10, 100, 1000], [2, 5, 10, 25, 50, 100, 250, 500, 1000]], sinirli = (v, [a, b]) => Math.min(b, Math.max(a, v));
  const gucler = [[0.01, "10 kW"], [0.1, "100 kW"], [1, "1 MW"], [10, "10 MW"], [100, "100 MW"], [500, "500 MW"]].map(([mw, ad]) => {  // eş güç çizgisi, %90 verimle
    const k = mw / (9.81e-3 * 0.9), a = Math.max(X[0], k / Y[1]), b = Math.min(X[1], k / Y[0]), o = b * 0.8 > a ? b / 1.6 : b;
    return [s("line", { x1: x(a), y1: y(k / a), x2: x(b), y2: y(k / b), stroke: RENK.soluk, "stroke-width": 0.8, "stroke-dasharray": "3 4" }), s("text", { x: x(o) - 4, y: y(k / o) - 3, "text-anchor": "end", style: "font-size:10px" }, ad)];
  });
  const alanlar = Object.entries(ALANLAR).filter(([t]) => harita[t]?.length > 1).map(([t, [ad, renk]]) => {
    const l = harita[t], nokta = [...l.map(([m, a]) => [a, m]), ...l.toReversed().map(([m, , b]) => [b, m])].map(([q, m]) => `${x(sinirli(q, X)).toFixed(1)},${y(sinirli(m, Y)).toFixed(1)}`).join(" ");
    return s("polygon", { points: nokta, fill: t === "uskur" ? "none" : renk, "fill-opacity": 0.16, stroke: renk, "stroke-width": 1.6, "stroke-linejoin": "round", "stroke-dasharray": t === "uskur" ? "6 4" : null }, s("title", {}, ad));
  });
  const q = debi / unite, nx = x(sinirli(q, X)), ny = y(sinirli(dusu, Y));
  const svg = s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Türbin tiplerinin çalışma alanı" },
    isaret[0].map((v) => [s("line", { class: "cizgi", x1: x(v), x2: x(v), y1: UST, y2: boy - ALT }), s("text", { x: x(v), y: boy - ALT + 16, "text-anchor": v === 1000 ? "end" : "middle" }, olcuDeger(v, "m³/s", v < 1 ? 1 : 0))]),
    isaret[1].map((v) => [s("line", { class: "cizgi", x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v) }), s("text", { x: SOL - 7, y: y(v) + 4, "text-anchor": "end" }, sayi(v))]),
    alanlar, gucler, s("text", { x: EN - SAG, y: boy - 6, "text-anchor": "end" }, `bir ünitenin debisi, ${birimi("m³/s")}`), s("text", { x: 4, y: 12 }, "düşü, m"),
    s("circle", { cx: nx, cy: ny, r: 6, fill: RENK.turuncu, stroke: "var(--kart)", "stroke-width": 2 }), s("text", { x: nx + (nx > EN * 0.7 ? -10 : 10), y: ny - 9, "text-anchor": nx > EN * 0.7 ? "end" : "start", class: "kalin" }, `${unite} ünite`));
  const seriler = Object.entries(ALANLAR).map(([, [ad, renk]]) => ({ ad, renk }));
  return kutula("Hangi türbin nerede çalışır?", "", svg, seriler, "Kesik eğik çizgiler eş güçtür. Alanların sınırı yaklaşıktır; üretici, sınıra yakın noktada başka tip de önerebilir.", () => ({ baslik: ["Tip", "Düşü (m)", "En az debi (m³/s)", "En çok debi (m³/s)"], satirlar: Object.entries(harita).flatMap(([t, l]) => l.map((r) => [ALANLAR[t][0], ...r])) }), "alan").el;
}

// ---- Verim tepesi ----
function esCizgi(z, xs, ys, duzey) {  // hücre hücre doğrusal eş değer çizgisi
  const l = [];
  for (let j = 0; j + 1 < ys.length; j++) for (let i = 0; i + 1 < xs.length; i++) {
    const k = [[xs[i], ys[j], z[j][i]], [xs[i + 1], ys[j], z[j][i + 1]], [xs[i + 1], ys[j + 1], z[j + 1][i + 1]], [xs[i], ys[j + 1], z[j + 1][i]]];
    if (k.some((p) => p[2] === null)) continue;
    const kes = [];
    for (let e = 0; e < 4; e++) { const a = k[e], b = k[(e + 1) % 4]; if ((a[2] < duzey) !== (b[2] < duzey)) { const t = (duzey - a[2]) / (b[2] - a[2]); kes.push([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]); } }
    for (let e = 0; e + 1 < kes.length; e += 2) l.push([kes[e], kes[e + 1]]);
  }
  return l;
}
function tepeCiz(r, noktalar) {
  const boy = 400, { debi_m3s: qs, dusu_m: hs, verim } = r, x = (v) => SOL + (v - qs[0]) / (qs.at(-1) - qs[0]) * (EN - SOL - SAG), y = (v) => boy - ALT - (v - hs[0]) / (hs.at(-1) - hs[0]) * (boy - UST - ALT);
  const hepsi = verim.flat().filter((v) => v !== null), enCok = Math.max(...hepsi), taban = Math.max(Math.min(...hepsi), enCok - 30), dx = (qs[1] - qs[0]) / 2, dy = (hs[1] - hs[0]) / 2;
  const tepe = Math.floor(enCok), duzeyler = [0, 1, 2, 4, 7, 12, 20, 30].map((k) => tepe - k).filter((v) => v > Math.min(...hepsi) && v < enCok);
  const hucre = verim.flatMap((satir, j) => satir.map((v, i) => { if (v === null) return null; const a = x(Math.max(qs[0], qs[i] - dx)), b = x(Math.min(qs.at(-1), qs[i] + dx)), c = y(Math.min(hs.at(-1), hs[j] + dy)), d = y(Math.max(hs[0], hs[j] - dy)); return s("rect", { x: a, y: c, width: b - a, height: d - c, fill: "#1a78a0", "shape-rendering": "crispEdges", opacity: (0.05 + 0.6 * Math.max(0, (v - taban) / (enCok - taban)) ** 2).toFixed(3) }); }));
  const cizgiler = duzeyler.map((d) => {
    const l = esCizgi(verim, qs, hs, d); if (!l.length) return null;
    const e = l.reduce((en, p) => p[0][1] > en[0][1] ? p : en)[0], ex = Math.min(EN - SAG - 12, Math.max(SOL + 14, x(e[0])));
    return [s("path", { d: l.map(([a, b]) => `M${x(a[0]).toFixed(1)} ${y(a[1]).toFixed(1)}L${x(b[0]).toFixed(1)} ${y(b[1]).toFixed(1)}`).join(""), stroke: "var(--yazi)", "stroke-width": 1, opacity: 0.7, fill: "none" }), s("text", { x: ex, y: Math.max(UST + 11, y(e[1]) + 12), "text-anchor": "middle", class: "kalin", style: "font-size:11px" }, `%${d}`)];
  });
  const bolunmus = (a, b, k) => Array.from({ length: k + 1 }, (_, i) => a + (b - a) * i / k), icinde = ([q, m]) => q >= qs[0] * 0.999 && q <= qs.at(-1) * 1.001 && m >= hs[0] && m <= hs.at(-1);
  const g = noktalar.filter(icinde);
  const svg = s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Verim tepesi" }, hucre, cizgiler,
    bolunmus(qs[0], qs.at(-1), 5).map((v) => s("text", { x: x(v), y: boy - ALT + 16, "text-anchor": v === qs.at(-1) ? "end" : "middle" }, olcuDeger(v, "m³/s", v < 20 ? 1 : 0))), bolunmus(hs[0], hs.at(-1), 7).map((v) => s("text", { x: SOL - 7, y: y(v) + 4, "text-anchor": "end" }, sayi(v, v < 20 ? 1 : 0))),
    s("line", { x1: SOL, x2: EN - SAG, y1: y(r.tasarim_m), y2: y(r.tasarim_m), stroke: RENK.koyu, "stroke-dasharray": "6 4" }), s("text", { x: SOL + 6, y: y(r.tasarim_m) - 5, class: "kalin" }, `tasarım düşüsü ${sayi(r.tasarim_m, 1)} m`),
    r.sinir_m?.map((v) => s("line", { x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v), stroke: RENK.turuncu, "stroke-dasharray": "2 4" })),
    g.map(([q, m]) => s("circle", { cx: x(q).toFixed(1), cy: y(m).toFixed(1), r: 3.2, fill: RENK.turuncu, "fill-opacity": 0.75, stroke: "var(--kart)", "stroke-width": 0.8 })),
    s("text", { x: EN - SAG, y: boy - 6, "text-anchor": "end" }, `bir ünitenin debisi, ${birimi("m³/s")}`), s("text", { x: 4, y: 12 }, "düşü, m"));
  return kutula("Verim tepesi", "%", svg, [], [g.length ? "Turuncu noktalar planın saatleridir." : "Üretim planı hesaplanınca planın saatleri de burada görünür.", r.sinir_m && "Noktalı çizgiler, tasarım düşüsünün %65 ve %125'i: genel çalışma sınırı.", "Boş köşe: düşük düşüde kanat tam açıkken bile o debi geçmez."].filter(Boolean).join(" "),
    () => ({ baslik: ["Düşü (m) \\ Debi (m³/s)", ...qs.map((q) => +q.toPrecision(4))], satirlar: verim.map((v, j) => [+hs[j].toPrecision(5), ...v.map((z) => z === null ? null : +z.toFixed(2))]) }), "tepe").el;
}
function planNoktalari() {  // [[ünite debisi, düşü]], planın çalışılan saatleri
  const v = u.sonPlan(), i = u.secili(), sn = v?.sonuc.santraller.length === 1 && v.sonuc.santraller[0];
  if (!sn || !sn.unite) return [];
  const l = sn.turbin.map((q, k) => sn.unite[k] > 0 && q > 0 ? [q / sn.unite[k], u.proje().ayar?.sabit_dusu ? santral().santral.net_dusu_m : seviye(i, sn.hacim[k]) + tesis(i).baraj.ek_dusu_m] : null).filter(Boolean), adim = Math.ceil(l.length / 400);
  return l.filter((_, k) => k % adim === 0);
}

// ---- Karşılaştırma ----
function sec(x) {
  const t = santral().santral, { en_az_debi_orani, verim_egrisi, jet_sayisi, uniteler, bastaki_unite, ...kalan } = t.makine ?? { en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: 0 };
  u.degistir(() => { t.makine = { ...kalan, turbin_tipi: x.tip, unite_sayisi: x.unite, ...(x.jet ? { jet_sayisi: x.jet } : {}) }; });
}
function tablo(r) {
  const m = santral().santral.makine, enCok = Math.max(...r.satirlar.map((x) => x.enerji_mwh ?? 0)), uygun = r.satirlar.filter((x) => !x.neden).sort((a, b) => b.enerji_mwh - a.enerji_mwh), olmayan = Object.keys(ALANLAR).filter((t) => !uygun.some((x) => x.tip === t));
  const simdiki = (x) => m && !m.uniteler && m.turbin_tipi === x.tip && (m.unite_sayisi ?? 1) === x.unite, onerilen = (x) => r.oneri && x.tip === r.oneri.tip && x.unite === r.oneri.unite;
  const satir = (x) => h("tr", { "data-secenek": `${x.tip}-${x.unite}`, class: simdiki(x) ? "secili" : null }, h("td", { class: "yazi", style: "white-space:nowrap" }, `${ALANLAR[x.tip][0]}, ${x.unite} ünite${x.jet ? `, ${x.jet} jet` : ""} `, onerilen(x) && h("span", { class: "durum-im tamam" }, "Önerilen"), simdiki(x) && h("span", { class: "durum-im bilgi" }, "Şimdiki")),
    h("td", {}, !simdiki(x) && h("button", { class: "sade", onclick: u.dene(async () => { sec(x); await u.ciz(); u.bildir(`${ALANLAR[x.tip][0]}, ${x.unite} ünite seçildi. Verim ve açma giderini Türbin ekranında gözden geçirin.`); }) }, "Seç")),
    h("td", {}, sayi(x.enerji_mwh / 1000, 1)), h("td", {}, `%${sayi(100 * x.enerji_mwh / enCok, 1)}`), h("td", {}, `%${sayi(100 * x.ortalama_verim, 1)}`), h("td", {}, `%${sayi(100 * x.kullanilan_su)}`), h("td", {}, olcuDeger(x.en_az_m3s, "m³/s", 2)), h("td", {}, sayi(x.devir_dk)), h("td", {}, sayi(x.cap_m, 2)), h("td", {}, x.kurulum_m === null ? "–" : sayi(x.kurulum_m, 1)));
  const neden = (t) => { const l = r.satirlar.filter((x) => x.tip === t); return `${ALANLAR[t][0]}: ${l.at(-1).neden}`; };
  return kart("Uygun seçenekler", uygun.length ? h("div", { class: "tablo" }, h("table", { id: "turbin-secenekleri" }, h("thead", {}, h("tr", {}, h("th", { class: "yazi" }, "Seçenek"), ["", "Üretim GWh/yıl", "En iyiye göre", "Ort. verim", "Kullanılan su", "En az debi m³/s", "Devir/dk", "Çark çapı m", "Kurulum m"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, uygun.map(satir)))) : bilgi("Bu düşü ve debide 1-4 ünitelik hiçbir hazır tip uymuyor. Düşüyü veya türbin debisini denetleyin."),
    olmayan.length > 0 && not(`Uymayanlar. ${olmayan.map(neden).join("; ")}.`),
    not("Üretim, göl yokmuş gibi gelen suyun olduğu gün kullanılmasıyla bulunur; seçenekleri birbiriyle karşılaştırmak içindir. Yıllık üretiminiz Kârlılık ekranındadır. Önerilen, en çok üretenin en az %98,5'ini üreten en az üniteli seçenektir; fiyatı hesaba katmaz. Kurulum: çarkın kuyruk suyundan ne kadar yukarı konabileceği, eksiyse altına konur. Türbin verimleri rehberin tipik değerleri, jeneratör ve trafo %96 varsayımıdır; üretici teklifi alınca değişir."));
}

export function ekran() {
  const t = santral().santral, tt = tesis(), m = t.makine, yer = h("div", {}, h("p", { class: "not", role: "status" }, "Karşılaştırılıyor")), tepeYeri = h("div", {});
  const can = ort(tt.akis_m3s) * (tt.can_orani ?? 0);
  u.istek("turbin_secimi", { debi_m3s: t.turbin_maks_m3s, dusu_m: t.net_dusu_m, sureklilik_m3s: aylikSureklilik(tt), can_suyu_m3s: t.can_suyu_yolu === "turbin" ? 0 : can, kot_m: Math.max(0, (tt.baraj.dere_kotu_m ?? 500) - Math.max(0, tt.baraj.ek_dusu_m)), sicaklik_c: 15 }).then((r) => {
    yer.replaceChildren(tablo(r)); haritaYeri.replaceChildren(haritaCiz(r.harita, t.turbin_maks_m3s, t.net_dusu_m, m?.uniteler?.length ?? m?.unite_sayisi ?? 1));
  }, (e) => yer.replaceChildren(bilgi(e.message)));
  const haritaYeri = h("div", {});
  if (m) u.istek("verim_tepesi", { santral: t }).then((r) => tepeYeri.replaceChildren(tepeCiz(r, planNoktalari())), (e) => tepeYeri.replaceChildren(h("h2", {}, "Verim tepesi"), not(e.message)));
  else tepeYeri.replaceChildren(h("h2", {}, "Verim tepesi"), not("Önce aşağıdaki listeden bir türbin seçin."));
  const kutu = m && !m.uniteler && h("label", { class: "onay" }, h("input", { type: "checkbox", checked: !!m.dusuye_gore_verim, onchange: (o) => { u.degistir(() => { if (o.target.checked) m.dusuye_gore_verim = true; else delete m.dusuye_gore_verim; }); u.ciz(); } }), " Planlarda verim düşüye göre de değişsin");
  return [baslik("turbin", "Türbin seçimi", h("button", { onclick: () => u.git("turbin") }, "Türbin bilgileri"), h("button", { onclick: () => u.git("turbinici") }, "Türbinin içi")),
    h("p", {}, `Santral: ${sayi(t.net_dusu_m, 1)} m düşü, ${birimli(t.turbin_maks_m3s, "m³/s", 1)} türbin debisi. Tipin alanı içinde kalmak, yıl boyunca en çok çalışılan yükte yüksek verim ve az ünite aranır.`),
    h("div", { class: "ikili" }, kart(null, haritaYeri), kart(null, tepeYeri, kutu, kutu && not("İşaretlenirse göl seviyesi düştükçe verim ve geçebilen su azalır; plan suyu buna göre saklar. Düşünün etkisi yaklaşıktır, üreticinin tablosu varsa farklı ünite olarak girin."))), yer];
}
