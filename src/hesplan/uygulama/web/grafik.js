// Çizim: zaman grafikleri, akarsu şeması ve ekonomi grafikleri. Dış kütüphane kullanmaz.
import { grafikDugmesi } from "./grafikarac.js";
import { birimi, carpani, basamagi, grafikCevir, olcuDeger } from "./olcu.js";

const SVG = "http://www.w3.org/2000/svg";

export function h(ad, ozellik = {}, ...cocuklar) { return kur(document.createElement(ad), ozellik, cocuklar); }
export function s(ad, ozellik = {}, ...cocuklar) { return kur(document.createElementNS(SVG, ad), ozellik, cocuklar); }
function kur(el, ozellik, cocuklar) {
  for (const [k, v] of Object.entries(ozellik)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  el.append(...cocuklar.flat(Infinity).filter((c) => c != null && c !== false));
  return el;
}

const bicimler = {};
export function sayi(x, basamak = 0) {  // basamak -1: yıl, binlik ayracı yok
  if (Number.isNaN(x)) return "–";
  if (basamak < 0) return String(Math.round(x));
  const b = (bicimler[basamak] ??= new Intl.NumberFormat("tr-TR", { minimumFractionDigits: basamak, maximumFractionDigits: basamak }));
  return b.format(Math.abs(x) < 0.5 * 10 ** -basamak ? 0 : x);
}

function guzelAralik(alt, ust, adet = 3) {
  const kaba = (ust - alt) / adet, us = 10 ** Math.floor(Math.log10(kaba));
  const adim = [1, 2, 2.5, 5, 10].map((k) => k * us).find((a) => a >= kaba * 0.999);
  const isaretler = [];
  for (let k = Math.ceil(alt / adim - 1e-9); k * adim <= ust + adim * 1e-9; k++) isaretler.push(k * adim);
  return isaretler;
}
const basamakSec = (isaretler) => {
  const adim = isaretler.length > 1 ? isaretler[1] - isaretler[0] : Math.abs(isaretler[0]) || 1;
  return Math.min(4, Math.max(0, Math.ceil(-Math.log10(adim) - 1e-9) + (Math.abs(adim * 10 ** Math.ceil(-Math.log10(adim)) - 2.5) < 1e-6 ? 1 : 0)));
};

const sonlu = (x) => Number.isFinite(x) ? x : null;
const SOL = 62, SAG = 12, UST = 10, ALT = 24;

// Aynı zaman eksenini paylaşan grafikler. secim(i) imleç oynayınca çağrılır.
export function zamanGrafikleri(zaman, ham, { secili = 0, secim = () => {}, en: EN = 900 } = {}) {
  const grafikler = ham.map(grafikCevir);
  const kap = h("div");
  let bas = 0, son = zaman.length, surukle = null;
  const hepsi = h("button", { class: "sade", onclick: () => araligiSec(0, zaman.length) }, "Tüm dönemi göster");
  const ipucu = h("div", { class: "ust not" }, h("span", {}, "Yakınlaşmak için grafiğin üzerinde sürükleyin."), hepsi);
  const cizimler = grafikler.map((g) => {
    const deger = h("span", { class: "deger" });
    const boy = g.boy ?? 150;
    const svg = s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": g.ad });
    const kutu = h("div", { class: "grafik" },
      h("div", { class: "baslik" }, h("b", {}, g.ad), h("span", { class: "not", style: "margin:0" }, g.birim),
        g.seriler.length > 1 && g.seriler.map((d) => h("span", {}, h("i", { style: `background:${d.renk}` }), d.ad)), g.bant && h("span", {}, h("i", { style: "background:#1a78a033;height:10px" }), g.bant.ad), deger), svg);
    kutu.veri = { baslik: g.ad, birim: g.birim, seriler: g.seriler, tip: "cizgi", tablo: () => ({ baslik: ["Zaman", ...g.seriler.map((d) => d.ad), ...(g.bant ? ["Alt", "Üst"] : [])], satirlar: zaman.map((z, i) => [z, ...g.seriler.map((d) => sonlu(d.veri[i])), ...(g.bant ? [sonlu(g.bant.alt[i]), sonlu(g.bant.ust[i])] : [])]) }) };
    kutu.firstChild.append(grafikDugmesi(kutu));
    return { ...g, boy, svg, kutu, deger };
  });
  const adimEni = () => (EN - SOL - SAG) / (son - bas);
  const yer = (svg, olay) => {
    const k = svg.getBoundingClientRect();
    return Math.min(son - 1, Math.max(bas, bas + Math.floor(((olay.clientX - k.left) / k.width * EN - SOL) / adimEni())));
  };

  function ciz(c) {
    let alt = c.sinirlar ? Infinity : 0, ust = -Infinity;
    for (const d of c.seriler) for (let i = bas; i < Math.min(son, d.veri.length); i++) if (!Number.isNaN(d.veri[i])) { alt = Math.min(alt, d.veri[i]); ust = Math.max(ust, d.veri[i]); }
    for (const [, v] of c.sinirlar ?? []) { alt = Math.min(alt, v); ust = Math.max(ust, v); }
    if (c.bant) for (let i = bas; i < son; i++) if (!Number.isNaN(c.bant.ust[i])) { alt = Math.min(alt, c.bant.alt[i]); ust = Math.max(ust, c.bant.ust[i]); }
    if (!(ust - alt > 1e-9)) ust = alt + 1;
    if (c.sinirlar) { const pay = (ust - alt) * 0.06; alt -= pay; ust += pay; }
    const adim = adimEni(), x = (i) => SOL + (i - bas) * adim, y = (v) => UST + (ust - v) / (ust - alt) * (c.boy - UST - ALT);
    const isaretler = guzelAralik(alt, ust), b = basamakSec(isaretler);
    const parca = isaretler.flatMap((v) => [
      s("line", { class: "cizgi", x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v) }),
      s("text", { x: SOL - 7, y: y(v) + 4, "text-anchor": "end" }, sayi(v, b)),
    ]);
    for (const [ad, v] of c.sinirlar ?? []) parca.push(
      s("line", { x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v), stroke: "var(--g-soluk)", "stroke-dasharray": "5 4" }),
      s("text", { x: EN - SAG - 2, y: y(v) + (v > (alt + ust) / 2 ? 13 : -4), "text-anchor": "end" }, ad));
    const n = son - bas, aralik = Math.max(1, Math.ceil(n / (EN < 600 ? 5 : 8)));
    for (let i = bas; i < son; i += aralik) parca.push(s("text", { x: x(i) > EN - 75 ? EN - 2 : x(i), y: c.boy - 6, "text-anchor": x(i) > EN - 75 ? "end" : null }, n > 24 * 40 ? zaman[i].slice(0, 5) : zaman[i]));
    if (c.bant) {
      const sira = Array.from({ length: son - bas }, (_, k) => bas + k).filter((i) => !Number.isNaN(c.bant.ust[i])), kenar = (dizi, i) => [`${x(i).toFixed(1)},${y(dizi[i]).toFixed(1)}`, `${x(i + 1).toFixed(1)},${y(dizi[i]).toFixed(1)}`];
      if (sira.length) parca.push(s("polygon", { fill: RENK.mavi, opacity: 0.16, points: [...sira.flatMap((i) => kenar(c.bant.ust, i)), ...sira.toReversed().flatMap((i) => kenar(c.bant.alt, i).reverse())].join(" ") }));
    }
    c.seriler.toReversed().forEach((d) => {
      const parcalar = [[]];  // boşlukta çizgi kopar
      let nokta = parcalar[0];
      if (d.ilk !== undefined) nokta.push(`${x(bas).toFixed(1)},${y(bas ? d.veri[bas - 1] : d.ilk).toFixed(1)}`);
      for (let i = bas; i < Math.min(son, d.veri.length); i++) {
        if (Number.isNaN(d.veri[i])) { if (nokta.length) parcalar.push(nokta = []); continue; }
        const v = y(d.veri[i]).toFixed(1);
        if (d.ilk === undefined) nokta.push(`${x(i).toFixed(1)},${v}`);
        nokta.push(`${x(i + 1).toFixed(1)},${v}`);
      }
      for (const n of parcalar) if (n.length) parca.push(...(d.dolgu ? [s("polygon", { points: `${n[0].split(",")[0]},${y(Math.max(0, alt)).toFixed(1)} ${n.join(" ")} ${n.at(-1).split(",")[0]},${y(Math.max(0, alt)).toFixed(1)}`, fill: d.renk, opacity: 0.2 })] : []), s("polyline", { points: n.join(" "), fill: "none", stroke: d.renk, "stroke-width": 2, "stroke-linejoin": "round" }));
    });
    c.secimKutusu = s("rect", { class: "secim", y: UST, height: c.boy - UST - ALT, width: 0 });
    c.imlec = s("line", { class: "imlec", y1: UST, y2: c.boy - ALT });
    c.svg.replaceChildren(...parca, c.secimKutusu, c.imlec);
  }
  function imlec(i) {
    secili = i;
    const gorunur = i >= bas && i < son, x = SOL + (i - bas + 0.5) * adimEni();
    for (const c of cizimler) {
      c.imlec.setAttribute("x1", x); c.imlec.setAttribute("x2", x);
      c.imlec.style.display = gorunur ? "" : "none";
      c.deger.textContent = c.seriler.filter((d) => i < d.veri.length && !Number.isNaN(d.veri[i]))
        .map((d) => (c.seriler.length > 1 ? d.ad + " " : "") + sayi(d.veri[i], c.basamak ?? 1)).join("  ·  ") + (c.bant && !Number.isNaN(c.bant.alt[i]) ? `  ·  ${sayi(c.bant.alt[i], c.basamak ?? 1)} - ${sayi(c.bant.ust[i], c.basamak ?? 1)}` : "") + " " + c.birim;
    }
  }
  function araligiSec(a, b) { bas = a; son = b; hepsi.style.visibility = son - bas < zaman.length ? "" : "hidden"; cizimler.forEach(ciz); imlec(secili); }
  for (const c of cizimler) {
    c.svg.addEventListener("pointerdown", (o) => { surukle = yer(c.svg, o); c.svg.setPointerCapture(o.pointerId); });
    c.svg.addEventListener("pointermove", (o) => {
      const i = yer(c.svg, o);
      if (surukle !== null) for (const d of cizimler) {
        d.secimKutusu.setAttribute("x", SOL + (Math.min(i, surukle) - bas) * adimEni());
        d.secimKutusu.setAttribute("width", i === surukle ? 0 : (Math.abs(i - surukle) + 1) * adimEni());
      }
      imlec(i); secim(i);
    });
    c.svg.addEventListener("pointerup", (o) => {
      const i = yer(c.svg, o), a = Math.min(i, surukle ?? i), b = Math.max(i, surukle ?? i);
      surukle = null;
      if (b - a >= 2) araligiSec(a, b + 1);
    });
    c.svg.addEventListener("pointercancel", () => { surukle = null; araligiSec(bas, son); });
  }
  kap.append(...(zaman.length > 3 ? [ipucu] : []), ...cizimler.map((c) => c.kutu));
  araligiSec(0, zaman.length);
  return { el: kap, imlec };
}

// Akarsu boyunca santraller. durum(i): {doluluk 0-1, debi 0-1, savak, yazilar: [..]}
export function sema(adlar, durum, { secili = -1, sec = null } = {}) {
  const n = adlar.length, H = 178 + 100 * (n - 1);
  const svg = s("svg", { class: "sema", viewBox: `0 0 ${300 * n} ${H}`, role: "group", "aria-label": "Akarsu şeması" },
    s("rect", { width: 300 * n, height: H, fill: "#eaf3f6" }));
  const parcalar = adlar.map((ad, i) => {
    const kirp = `havza-${i}`;
    const su = s("rect", { x: 0, width: 135, fill: "#1a78a0", "clip-path": `url(#${kirp})` });
    const boru = s("path", { d: "M138 96 L206 132", stroke: "#1a78a0", fill: "none" });
    const savak = s("path", { d: "M132 38 Q160 52 172 146 L262 146", stroke: "#58b4d3", "stroke-width": 5, fill: "none" });
    const dere = s("path", { d: "M236 146 H302", stroke: "#1a78a0", fill: "none" });
    const yazilar = [0, 1].map((k) => s("text", { x: 176, y: 44 + k * 13 }));
    const g = s("g", {
      transform: `translate(${300 * i} ${100 * i})`, class: i === secili ? "secili" : "",
      ...(sec ? { role: "button", tabindex: 0, "aria-label": ad, onclick: () => sec(i), onkeydown: (o) => { if (o.key === "Enter" || o.key === " ") { o.preventDefault(); sec(i); } } } : {}),
    },
      s("clipPath", { id: kirp }, s("path", { d: "M0 40 H135 V128 L0 62Z" })),
      s("path", { d: `M0 40 V${H} H302 V150 H165 L135 128 L0 62Z`, fill: "#7a7f6c" }),
      s("path", { d: "M0 40 H135 V128 L0 62Z", fill: "#d5e4e9" }), su,
      savak, boru, dere,
      s("path", { class: "cerceve", d: "M128 32 H139 L166 150 H128Z", fill: "#c3cccd", stroke: "#8d9a9c" }),
      s("rect", { class: "cerceve", x: 202, y: 118, width: 38, height: 32, fill: "#f7f9f8", stroke: "#8d9a9c" }),
      s("path", { d: "M198 118 L221 104 L244 118Z", fill: "#0b4a5e" }),
      s("text", { class: "ad", x: 176, y: 30 }, ad.length > 22 ? ad.slice(0, 21) + "…" : ad), ...yazilar);
    return { g, su, boru, savak, dere, yazilar };
  });
  svg.append(...parcalar.map((p) => p.g));
  const guncelle = (durumu) => parcalar.forEach((p, i) => {
    const d = durumu(i), y = 122 - 82 * Math.min(1, Math.max(0, d.doluluk));
    p.su.setAttribute("y", y); p.su.setAttribute("height", 130 - y);
    p.boru.setAttribute("stroke-width", 2 + 7 * d.debi);
    p.boru.setAttribute("stroke", d.debi > 0 ? "#1a78a0" : "#9fb3ba");
    p.dere.setAttribute("stroke-width", 4 + 5 * d.debi);
    p.savak.style.display = d.savak > 1e-6 ? "" : "none";
    p.yazilar.forEach((t, k) => { t.textContent = d.yazilar[k] ?? ""; });
  });
  guncelle(durum);
  return { el: svg, guncelle };
}

export function birikim(ham) {
  const seri = ham.map((x) => x * carpani("milyon TL"));
  const EN = 480, boy = 210, alt0 = Math.min(0, ...seri), ust0 = Math.max(0, ...seri), pay = (ust0 - alt0 || 1) * 0.05, alt = alt0 - pay, ust = ust0 + pay;
  const x = (i) => SOL + i * (EN - SOL - SAG) / Math.max(1, seri.length - 1), y = (v) => UST + (ust - v) / (ust - alt) * (boy - UST - ALT);
  const isaretler = guzelAralik(alt, ust, 4), b = basamakSec(isaretler);
  const yaz = s("text", { x: EN - SAG, y: 20, "text-anchor": "end" }), cizgi = s("line", { class: "imlec", y1: UST, y2: boy - ALT, style: "display:none" });
  const svg = s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Birikimli nakit akışı" },
    isaretler.flatMap((v) => [s("line", { class: "cizgi", x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v), ...(Math.abs(v) < 1e-9 ? { style: "stroke:var(--soluk)" } : {}) }),
      s("text", { x: SOL - 7, y: y(v) + 4, "text-anchor": "end" }, sayi(v, b))]),
    seri.map((_, i) => i % Math.ceil(seri.length / 10) === 0 && s("text", { x: x(i), y: boy - 6, "text-anchor": "middle" }, `${i}`)),
    s("polyline", { points: seri.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" "), fill: "none", stroke: "var(--g-mavi)", "stroke-width": 2 }), cizgi, yaz);
  svg.addEventListener("pointermove", (o) => {
    const k = svg.getBoundingClientRect(), i = Math.min(seri.length - 1, Math.max(0, Math.round(((o.clientX - k.left) / k.width * EN - SOL) / (EN - SOL - SAG) * (seri.length - 1))));
    cizgi.setAttribute("x1", x(i)); cizgi.setAttribute("x2", x(i)); cizgi.style.display = "";
    yaz.textContent = `${i}. yıl: ${sayi(seri[i], basamagi("milyon TL", 1))} ${birimi("milyon TL")}`;
  });
  return svg;
}

export function tornado(satirlar, temel) {
  const EN = 640, degerler = [temel, ...satirlar.flatMap(([, a, b]) => [a, b])], alt = Math.min(...degerler), ust = Math.max(...degerler);
  const sol = 150, sag = 80, x = (v) => sol + (v - alt) / (ust - alt || 1) * (EN - sol - sag), boy = 26 + 36 * satirlar.length;
  return s("svg", { class: "tornado", viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Duyarlılık" },
    satirlar.flatMap(([ad, dusuk, yuksek], i) => {
      const y = 26 + i * 36;
      return [s("text", { x: 0, y: y + 14, style: "font-size:13px;fill:var(--yazi)" }, ad), ...[[dusuk, RENK.turuncu], [yuksek, RENK.mavi]].flatMap(([v, renk]) => [
        s("rect", { x: Math.min(x(v), x(temel)), y, width: Math.abs(x(v) - x(temel)), height: 20, fill: renk }),
        s("text", { x: x(v) + (v < temel ? -5 : 5), y: y + 14, "text-anchor": v < temel ? "end" : "start" }, olcuDeger(v / 1e6, "milyon TL"))])];
    }),
    s("line", { class: "imlec", x1: x(temel), x2: x(temel), y1: 18, y2: boy }),
    s("text", { x: x(temel), y: 12, "text-anchor": "middle" }, `bugünkü değerlerle ${olcuDeger(temel / 1e6, "milyon TL")}`));
}

// ---- Genel grafikler ----
// Renkler temayla değişir (tema.css). Tuvale (canvas) çizen ekranlar değişkeni okuyamaz, BOYA kullanır.
export const RENK = { mavi: "var(--g-mavi)", turuncu: "var(--g-turuncu)", koyu: "var(--g-koyu)", soluk: "var(--g-soluk)" };
export const BOYA = { mavi: "#1a78a0", turuncu: "#c2510c", koyu: "#10262e", soluk: "#8a9aa0" };
const AY_KISA = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
export const aylar = AY_KISA;

function eksenler(EN, boy, alt, ust, sol = SOL) {
  const y = (v) => 16 + (ust - v) / (ust - alt) * (boy - 16 - ALT - 6), isaret = guzelAralik(alt, ust, 4), b = basamakSec(isaret);
  return { y, parca: isaret.flatMap((v) => [
    s("line", { class: "cizgi", x1: sol, x2: EN - SAG, y1: y(v), y2: y(v), ...(Math.abs(v) < 1e-9 && alt < 0 ? { style: "stroke:var(--soluk)" } : {}) }),
    s("text", { x: sol - 7, y: y(v) + 4, "text-anchor": "end" }, sayi(v, b))]) };
}
export function kutula(baslik, birim, svg, seriler = [], not = null, tablo = null, tip = "egri") {
  const deger = h("span", { class: "deger" });
  const el = h("div", { class: "grafik" }, h("div", { class: "baslik" }, h("b", {}, baslik), h("span", { class: "not", style: "margin:0" }, birim),
    seriler.length > 1 && seriler.map((d) => h("span", {}, h("i", { style: `background:${d.renk}` }), d.ad)), deger), svg, not && h("p", { class: "not" }, not));
  el.veri = { baslik, birim, seriler, tablo, tip };
  el.firstChild.append(grafikDugmesi(el));
  return { el, deger };
}

// Çubuklar: etiketler ve bir veya iki seri. seriler: [{ad, renk, veri}]
export function cubuk(g) {
  const { baslik, birim, etiketler = AY_KISA, seriler, basamak = 0, boy = 210, cizgi = null, not = null } = grafikCevir(g);
  const EN = 480, hepsi = seriler.flatMap((d) => d.veri).concat(cizgi ? [cizgi[1]] : []), ust = Math.max(1e-9, ...hepsi) * 1.05, alt = Math.min(0, ...hepsi) * 1.05;
  const { y, parca } = eksenler(EN, boy, alt, ust), n = etiketler.length, en = (EN - SOL - SAG) / n, ic = Math.min(46, en * 0.72), tek = (ic - 2 * (seriler.length - 1)) / seriler.length, atla = Math.ceil(n * Math.max(...etiketler.map((e) => String(e).length + 1)) / 62);
  const golge = s("rect", { y: 16, height: boy - 46, width: en, fill: "var(--secim)", style: "display:none" });
  const svg = s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": baslik }, parca, golge,
    etiketler.map((e, i) => i % atla === 0 && s("text", { x: SOL + (i + 0.5) * en, y: boy - 8, "text-anchor": "middle" }, e)),
    seriler.flatMap((d, k) => d.veri.map((v, i) => {
      const x = SOL + i * en + (en - ic) / 2 + k * (tek + 2), a = y(Math.max(0, v)), c = y(Math.min(0, v)), r = Math.min(3, (c - a) / 2, tek / 2);
      return s("path", { fill: d.renklerim?.[i] ?? d.renk, d: v >= 0 ? `M${x} ${c}V${a + r}Q${x} ${a} ${x + r} ${a}H${x + tek - r}Q${x + tek} ${a} ${x + tek} ${a + r}V${c}Z` : `M${x} ${a}V${c}H${x + tek}V${a}Z` });
    })),
    cizgi && [s("line", { x1: SOL, x2: EN - SAG, y1: y(cizgi[1]), y2: y(cizgi[1]), stroke: RENK.koyu, "stroke-dasharray": "5 4" }), s("text", { x: EN - SAG, y: y(cizgi[1]) - 5, "text-anchor": "end", class: "kalin" }, cizgi[0])]);
  const k = kutula(baslik, birim, svg, seriler, not, () => ({ baslik: ["", ...seriler.map((d) => d.ad)], satirlar: etiketler.map((e, i) => [String(e), ...seriler.map((d) => sonlu(d.veri[i]))]) }), "cubuk");
  svg.addEventListener("pointermove", (o) => {
    const r = svg.getBoundingClientRect(), i = Math.min(n - 1, Math.max(0, Math.floor(((o.clientX - r.left) / r.width * EN - SOL) / en)));
    golge.setAttribute("x", SOL + i * en); golge.style.display = "";
    k.deger.textContent = `${etiketler[i]}: ` + seriler.map((d) => (seriler.length > 1 ? d.ad + " " : "") + sayi(d.veri[i], basamak)).join("  ·  ") + ` ${birim}`;
  });
  svg.addEventListener("pointerleave", () => { golge.style.display = "none"; k.deger.textContent = ""; });
  return k.el;
}

// Eğrinin [a, b] aralığındaki parçası; uçlar iki nokta arasından bulunur
function kirp(n, [a, b]) {
  const uc = (x) => { const i = n.findIndex((v) => v[0] >= x); if (i <= 0) return null; const [p, q] = [n[i - 1], n[i]]; return [x, p[1] + (q[1] - p[1]) * (x - p[0]) / (q[0] - p[0] || 1)]; };
  return [uc(a), ...n.filter((v) => v[0] > a && v[0] < b), uc(b)].filter(Boolean);
}
const artan = (n) => n.every((v, i) => !i || v[0] >= n[i - 1][0]);
// x ekseni sayı olan çizgiler. Üzerinde sürükleyince o aralığa yakınlaşır, çift tıklayınca tümüne döner.
// seriler: [{ad, renk, noktalar:[[x,y]...], alan}], dikey: [[ad, x]], yatay: [[ad, y]]
export function egri(secenek) {
  const { aralik: _, ...ham } = secenek;
  const { baslik, birim, xBirim, seriler: butun, basamak = 1, xBasamak = 1, boy = 230, dikey = [], yatay = [], sifirdan = true, isaret: isaretler0 = [], logX = false, not = null } = grafikCevir(ham), aralik = secenek.aralik ?? null;
  const seriler = aralik ? butun.map((d) => ({ ...d, noktalar: kirp(d.noktalar, aralik) })) : butun, isaret = isaretler0.filter(([, a]) => !aralik || (a >= aralik[0] && a <= aralik[1]));
  const EN = 480, T = logX ? Math.log10 : (v) => v, xs = seriler.flatMap((d) => d.noktalar.map((n) => T(n[0]))), ys = seriler.flatMap((d) => d.noktalar.map((n) => n[1])).concat(yatay.map((v) => v[1]));
  let a0 = Math.min(...xs), a1 = Math.max(...xs), alt = Math.min(...ys), ust = Math.max(...ys);
  if (!(a1 > a0)) { a0 -= 0.5; a1 += 0.5; }
  if (sifirdan) alt = Math.min(0, alt);
  const pay = (ust - alt || 1) * 0.06; ust += pay; if (alt < 0 || !sifirdan) alt -= pay;
  const { y, parca } = eksenler(EN, boy, alt, ust), x = (v) => SOL + (T(v) - a0) / (a1 - a0) * (EN - SOL - SAG);
  const uslu = logX && a1 - a0 > 4;
  const xi = (uslu ? Array.from({ length: 12 }, (_, k) => 10 ** k) : logX ? (a1 - a0 > 2.7 ? [1, 2, 5, 10, 50, 100, 500, 1000, 5000] : [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000]) : guzelAralik(a0, a1, 6)).filter((v) => (!logX || (T(v) >= a0 && T(v) <= a1)) && (xBasamak >= 0 || Number.isInteger(v))), xb = xBasamak < 0 ? -1 : logX ? 0 : basamakSec(xi);
  const imlec = s("line", { class: "imlec", y1: 16, y2: boy - 30, style: "display:none" }), benek = seriler.map((d) => s("circle", { r: 4, fill: d.renk, stroke: "var(--kart)", "stroke-width": 2, style: "display:none" }));
  const yol = (d) => d.noktalar.map((n) => `${x(n[0]).toFixed(1)},${y(n[1]).toFixed(1)}`).join(" ");
  const svg = s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": baslik }, parca,
    xi.map((v) => s("text", { x: x(v), y: boy - 14, "text-anchor": x(v) > EN - 24 ? "end" : "middle" }, uslu ? "10" + [...String(Math.round(T(v)))].map((c) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[c]).join("") : sayi(v, xb))), s("text", { x: EN - SAG, y: boy - 1, "text-anchor": "end" }, xBirim),
    seriler.filter((d) => d.benek).map((d) => d.noktalar.map((n) => s("circle", { cx: x(n[0]).toFixed(1), cy: y(n[1]).toFixed(1), r: 3.2, fill: d.renk, opacity: 0.8 }))),
    seriler.filter((d) => d.alan).map((d) => s("polygon", { fill: d.renk, opacity: 0.13, points: `${x(d.noktalar[0][0])},${y(Math.max(0, alt))} ${yol(d)} ${x(d.noktalar.at(-1)[0])},${y(Math.max(0, alt))}` })),
    yatay.map(([ad, v]) => [s("line", { x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v), stroke: RENK.soluk, "stroke-dasharray": "5 4" }), s("text", { x: yatay.length > 1 ? EN - SAG : EN * 0.42, y: y(v) - 5, "text-anchor": yatay.length > 1 ? "end" : "start", class: "kalin" }, ad)]).flat(),
    dikey.filter(([, v]) => T(v) >= a0 && T(v) <= a1).map(([ad, v], i) => [s("line", { x1: x(v), x2: x(v), y1: 16, y2: boy - 30, stroke: RENK.koyu, "stroke-dasharray": "5 4" }), s("text", { x: x(v) + (x(v) > EN * 0.7 ? -5 : 5), y: 26 + 15 * i, "text-anchor": x(v) > EN * 0.7 ? "end" : "start", class: "kalin" }, ad)]).flat(),
    seriler.filter((d) => !d.benek).map((d) => s("polyline", { points: yol(d), fill: "none", stroke: d.renk, "stroke-width": d.ince ? 1.2 : 2, "stroke-dasharray": d.ince ? "5 4" : null, "stroke-linejoin": "round" })),
    isaret.map(([ad, a, b, renk]) => [s("circle", { cx: x(a), cy: y(b), r: 5, fill: renk, stroke: "var(--kart)", "stroke-width": 2 }), s("text", { x: x(a) + (x(a) > EN * 0.75 ? -9 : 9), y: y(b) + (y(b) < 40 ? 18 : -8), "text-anchor": x(a) > EN * 0.75 ? "end" : "start", class: "kalin" }, ad)]).flat(), imlec, benek);
  const k = kutula(baslik, birim, svg, seriler, not, () => {
    const ayni = seriler.every((d) => d.noktalar.length === seriler[0].noktalar.length && d.noktalar.every((n, i) => n[0] === seriler[0].noktalar[i][0]));
    if (ayni) return { baslik: [xBirim, ...seriler.map((d) => d.ad)], satirlar: seriler[0].noktalar.map((n, i) => [n[0], ...seriler.map((d) => sonlu(d.noktalar[i][1]))]) };
    const xler = [...new Set(seriler.flatMap((d) => d.noktalar.map((n) => n[0])))].sort((a, b) => a - b), bul = seriler.map((d) => new Map(d.noktalar.map((n) => [n[0], n[1]])));
    return { baslik: [xBirim, ...seriler.map((d) => d.ad)], satirlar: xler.map((v) => [v, ...bul.map((m) => sonlu(m.get(v)))]) };
  });
  const yenidenCiz = (a) => k.el.replaceWith(egri({ ...secenek, aralik: a }));
  if (aralik) k.deger.before(h("button", { type: "button", class: "sade", onclick: () => yenidenCiz(null) }, "Tümünü göster"));
  if (seriler.length && butun.every((d) => d.noktalar.length > 2 && artan(d.noktalar))) {
    const secimKutusu = s("rect", { class: "secim", y: 16, height: boy - 46, width: 0 });
    svg.append(secimKutusu);
    let ilk = null;
    const yer = (o) => { const r = svg.getBoundingClientRect(); return Math.min(EN - SAG, Math.max(SOL, (o.clientX - r.left) / r.width * EN)); };
    const deger = (px) => { const v = a0 + (px - SOL) / (EN - SOL - SAG) * (a1 - a0); return logX ? 10 ** v : v; };
    svg.addEventListener("pointerdown", (o) => { ilk = yer(o); svg.setPointerCapture(o.pointerId); });
    svg.addEventListener("pointermove", (o) => { if (ilk !== null) { secimKutusu.setAttribute("x", Math.min(ilk, yer(o))); secimKutusu.setAttribute("width", Math.abs(yer(o) - ilk)); } });
    svg.addEventListener("pointercancel", () => { ilk = null; secimKutusu.setAttribute("width", 0); });
    svg.addEventListener("pointerup", (o) => {
      const [a, b] = [ilk ?? yer(o), yer(o)].sort((p, q) => p - q); ilk = null; secimKutusu.setAttribute("width", 0);
      const yeni = [deger(a), deger(b)];
      if (b - a > 12 && butun.every((d) => kirp(d.noktalar, yeni).length > 1)) yenidenCiz(yeni);
    });
    if (aralik) svg.addEventListener("dblclick", () => yenidenCiz(null));
  }
  svg.addEventListener("pointermove", (o) => {
    const r = svg.getBoundingClientRect(), hedef = (o.clientX - r.left) / r.width * EN, metin = [];
    let konum = null;
    seriler.forEach((d, i) => {
      const n = d.noktalar.reduce((en, v) => Math.abs(x(v[0]) - hedef) < Math.abs(x(en[0]) - hedef) ? v : en);
      konum ??= n[0]; benek[i].setAttribute("cx", x(n[0])); benek[i].setAttribute("cy", y(n[1])); benek[i].style.display = "";
      metin.push((seriler.length > 1 ? d.ad + " " : "") + sayi(n[1], basamak));
    });
    imlec.setAttribute("x1", x(konum)); imlec.setAttribute("x2", x(konum)); imlec.style.display = "";
    k.deger.textContent = `${sayi(konum, xBasamak)} ${xBirim}: ${metin.join("  ·  ")} ${birim}`;
  });
  svg.addEventListener("pointerleave", () => { imlec.style.display = "none"; benek.forEach((b) => { b.style.display = "none"; }); k.deger.textContent = ""; });
  return k.el;
}

// Saçılım: gerçek ve tahmin çiftleri, eşitlik çizgisiyle. noktalar: [[x, y]]
export function sacilim(g) {
  const { baslik, birim, xAd, yAd, noktalar, not = null } = grafikCevir(g);
  const EN = 480, boy = 300, hepsi = noktalar.flat(), a0 = Math.min(0, ...hepsi), a1 = Math.max(a0 + 1, ...hepsi) * 1.04, { y, parca } = eksenler(EN, boy, a0, a1), x = (v) => SOL + (v - a0) / (a1 - a0) * (EN - SOL - SAG), xi = guzelAralik(a0, a1, 5);
  return kutula(baslik, birim, s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": baslik }, parca, xi.map((v) => s("text", { x: x(v), y: boy - 14, "text-anchor": x(v) > EN - 24 ? "end" : "middle" }, sayi(v, basamakSec(xi)))),
    s("line", { x1: x(a0), y1: y(a0), x2: x(a1), y2: y(a1), stroke: RENK.koyu, "stroke-dasharray": "5 4" }), noktalar.map(([a, b]) => s("circle", { cx: x(a).toFixed(1), cy: y(b).toFixed(1), r: 3, fill: RENK.mavi, opacity: 0.4 }, s("title", {}, `${xAd} ${sayi(a)}, ${yAd.toLocaleLowerCase("tr")} ${sayi(b)} ${birim}`))),
    s("text", { x: EN - SAG, y: boy - 1, "text-anchor": "end" }, `${xAd} fiyat`), s("text", { x: SOL + 4, y: 14 }, yAd)), [], not, () => ({ baslik: [xAd, yAd], satirlar: noktalar }), "sacilim").el;
}

// Yatay paylar: [[ad, değer]]
export function paylar(g) {
  const { baslik, birim: b, birimNotu = "", satirlar, basamak = 0, pay = true } = grafikCevir(g), birim = b + birimNotu;
  const EN = 540, enCok = Math.max(1e-9, ...satirlar.map((r) => r[1])), toplam = satirlar.reduce((a, r) => a + r[1], 0) || 1, sol = 212, x = (v) => v / enCok * (EN - sol - 130);
  return kutula(baslik, birim, s("svg", { viewBox: `0 0 ${EN} ${8 + 28 * satirlar.length}`, role: "img", "aria-label": baslik }, satirlar.flatMap(([ad, v], i) => [
    s("text", { x: sol - 10, y: 20 + 28 * i, "text-anchor": "end", style: "font-size:13px;fill:var(--yazi)" }, ad),
    s("rect", { x: sol, y: 7 + 28 * i, width: Math.max(1, x(v)), height: 18, rx: 3, fill: RENK.mavi }),
    s("text", { x: sol + x(v) + 7, y: 20 + 28 * i, style: "font-size:13px" }, sayi(v, basamak) + (pay ? `  (%${sayi(100 * v / toplam)})` : ""))])), [], null, () => ({ baslik: ["", birim], satirlar }), "cubuk").el;
}

// Sıfırdan iki yana katkılar: [[ad, değer]]; artı mavi, eksi turuncu
export function katkilar(g) {
  const { baslik, birim, satirlar, basamak = 0 } = grafikCevir(g);
  const EN = 540, sol = 180, orta = sol + (EN - sol) / 2, enCok = Math.max(1e-9, ...satirlar.map((r) => Math.abs(r[1]))), x = (v) => v / enCok * ((EN - sol) / 2 - 62);
  return kutula(baslik, birim, s("svg", { viewBox: `0 0 ${EN} ${14 + 34 * satirlar.length}`, role: "img", "aria-label": baslik }, satirlar.flatMap(([ad, v], i) => [
    s("text", { x: sol - 10, y: 24 + 34 * i, "text-anchor": "end", style: "font-size:13px;fill:var(--yazi)" }, ad), s("rect", { x: orta + Math.min(0, x(v)), y: 9 + 34 * i, width: Math.max(1, Math.abs(x(v))), height: 20, rx: 3, fill: v >= 0 ? RENK.mavi : RENK.turuncu }),
    s("text", { x: orta + x(v) + (v >= 0 ? 7 : -7), y: 24 + 34 * i, "text-anchor": v >= 0 ? "start" : "end", style: "font-size:13px" }, (v >= 0 ? "+" : "-") + sayi(Math.abs(v), basamak))]), s("line", { class: "imlec", x1: orta, x2: orta, y1: 2, y2: 12 + 34 * satirlar.length })), [], null, () => ({ baslik: ["", birim], satirlar }), "cubuk").el;
}

// Isı haritası: hücreler [[satır][sütun]] = {deger, metin} | null; mavi iyi, turuncu kötü, sıfır gri
export function isi({ baslik, birim, birimNotu = "", satirlar, sutunlar, hucreler, sec = null, etiket = "" }) {  // hücre değerleri ana birimdedir
  const enCok = Math.max(1e-9, ...hucreler.flat().filter(Boolean).map((c) => Math.abs(c.deger)));
  const karis = (t) => { const [a, b] = [[238, 240, 240], t >= 0 ? [26, 120, 160] : [194, 81, 12]], k = Math.sqrt(Math.abs(t)); return `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * k))})`; };
  return h("div", { class: "grafik" }, h("div", { class: "baslik" }, h("b", {}, baslik), h("span", { class: "not", style: "margin:0" }, birimi(birim) + birimNotu)),
    h("div", { class: "tablo" }, h("table", { class: sutunlar.length > 12 ? "isi sik" : "isi" }, h("thead", {}, h("tr", {}, h("th", {}, etiket), sutunlar.map((x) => h("th", {}, x)))),
      h("tbody", {}, satirlar.map((r, i) => h("tr", {}, h("th", {}, r), sutunlar.map((_, j) => {
        const c = hucreler[i][j];
        if (!c) return h("td", {}, "");
        const t = c.deger / enCok;
        return h("td", { style: `background:${karis(t)};color:${Math.abs(t) > 0.3 ? "#fff" : "#10262e"}`, class: c.isaret ? "isaretli" : null, title: c.metin }, sec ? h("button", { onclick: () => sec(c), "aria-label": c.metin }, c.yazi ?? olcuDeger(c.deger, birim)) : c.yazi ?? olcuDeger(c.deger, birim));
      })))))));
}
