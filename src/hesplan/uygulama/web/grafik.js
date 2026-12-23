// Çizim: zaman grafikleri, akarsu şeması ve ekonomi grafikleri. Dış kütüphane kullanmaz.
const SVG = "http://www.w3.org/2000/svg";

export function h(ad, ozellik = {}, ...cocuklar) { return kur(document.createElement(ad), ozellik, cocuklar); }
export function s(ad, ozellik = {}, ...cocuklar) { return kur(document.createElementNS(SVG, ad), ozellik, cocuklar); }
function kur(el, ozellik, cocuklar) {
  for (const [k, v] of Object.entries(ozellik)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  el.append(...cocuklar.flat().filter((c) => c != null && c !== false));
  return el;
}

const bicimler = {};
export function sayi(x, basamak = 0) {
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

const EN = 900, SOL = 62, SAG = 12, UST = 10, ALT = 24;

// Aynı zaman eksenini paylaşan grafikler. secim(i) imleç oynayınca çağrılır.
export function zamanGrafikleri(zaman, grafikler, { secili = 0, secim = () => {} } = {}) {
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
        g.seriler.length > 1 && g.seriler.map((d) => h("span", {}, h("i", { style: `background:${d.renk}` }), d.ad)), deger), svg);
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
    if (!(ust - alt > 1e-9)) ust = alt + 1;
    if (c.sinirlar) { const pay = (ust - alt) * 0.06; alt -= pay; ust += pay; }
    const adim = adimEni(), x = (i) => SOL + (i - bas) * adim, y = (v) => UST + (ust - v) / (ust - alt) * (c.boy - UST - ALT);
    const isaretler = guzelAralik(alt, ust), b = basamakSec(isaretler);
    const parca = isaretler.flatMap((v) => [
      s("line", { class: "cizgi", x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v) }),
      s("text", { x: SOL - 7, y: y(v) + 4, "text-anchor": "end" }, sayi(v, b)),
    ]);
    for (const [ad, v] of c.sinirlar ?? []) parca.push(
      s("line", { x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v), stroke: "#8a9aa0", "stroke-dasharray": "5 4" }),
      s("text", { x: EN - SAG - 2, y: y(v) + (v > (alt + ust) / 2 ? 13 : -4), "text-anchor": "end" }, ad));
    const n = son - bas, aralik = Math.max(1, Math.ceil(n / 8));
    for (let i = bas; i < son; i += aralik) parca.push(s("text", { x: x(i), y: c.boy - 6 }, n > 24 * 40 ? zaman[i].slice(0, 5) : zaman[i]));
    c.seriler.toReversed().forEach((d) => {
      const nokta = [];
      if (d.ilk !== undefined) nokta.push(`${x(bas).toFixed(1)},${y(bas ? d.veri[bas - 1] : d.ilk).toFixed(1)}`);
      for (let i = bas; i < Math.min(son, d.veri.length); i++) {
        if (Number.isNaN(d.veri[i])) continue;  // yalnız serinin başındaki boşluk
        const v = y(d.veri[i]).toFixed(1);
        if (d.ilk === undefined) nokta.push(`${x(i).toFixed(1)},${v}`);
        nokta.push(`${x(i + 1).toFixed(1)},${v}`);
      }
      parca.push(s("polyline", { points: nokta.join(" "), fill: "none", stroke: d.renk, "stroke-width": 2, "stroke-linejoin": "round" }));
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
        .map((d) => (c.seriler.length > 1 ? d.ad + " " : "") + sayi(d.veri[i], c.basamak ?? 1)).join("  ·  ") + " " + c.birim;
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

export function birikim(seri) {
  const EN = 640, boy = 220, alt0 = Math.min(0, ...seri), ust0 = Math.max(0, ...seri), pay = (ust0 - alt0 || 1) * 0.05, alt = alt0 - pay, ust = ust0 + pay;
  const x = (i) => SOL + i * (EN - SOL - SAG) / Math.max(1, seri.length - 1), y = (v) => UST + (ust - v) / (ust - alt) * (boy - UST - ALT);
  const isaretler = guzelAralik(alt, ust, 4), b = basamakSec(isaretler);
  const yaz = s("text", { x: EN - SAG, y: 20, "text-anchor": "end" }), cizgi = s("line", { class: "imlec", y1: UST, y2: boy - ALT, style: "display:none" });
  const svg = s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Birikimli nakit akışı" },
    isaretler.flatMap((v) => [s("line", { class: "cizgi", x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v), ...(Math.abs(v) < 1e-9 ? { style: "stroke:#4d626a" } : {}) }),
      s("text", { x: SOL - 7, y: y(v) + 4, "text-anchor": "end" }, sayi(v, b))]),
    seri.map((_, i) => i % Math.ceil(seri.length / 10) === 0 && s("text", { x: x(i), y: boy - 6, "text-anchor": "middle" }, `${i}`)),
    s("polyline", { points: seri.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" "), fill: "none", stroke: "#1a78a0", "stroke-width": 2 }), cizgi, yaz);
  svg.addEventListener("pointermove", (o) => {
    const k = svg.getBoundingClientRect(), i = Math.min(seri.length - 1, Math.max(0, Math.round(((o.clientX - k.left) / k.width * EN - SOL) / (EN - SOL - SAG) * (seri.length - 1))));
    cizgi.setAttribute("x1", x(i)); cizgi.setAttribute("x2", x(i)); cizgi.style.display = "";
    yaz.textContent = `${i}. yıl: ${sayi(seri[i], 1)} milyon TL`;
  });
  return svg;
}

export function tornado(satirlar, temel) {
  const EN = 640, degerler = [temel, ...satirlar.flatMap(([, a, b]) => [a, b])], alt = Math.min(...degerler), ust = Math.max(...degerler);
  const sol = 150, sag = 80, x = (v) => sol + (v - alt) / (ust - alt || 1) * (EN - sol - sag), boy = 26 + 36 * satirlar.length;
  return s("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Duyarlılık" },
    satirlar.flatMap(([ad, dusuk, yuksek], i) => {
      const y = 26 + i * 36;
      return [s("text", { x: 0, y: y + 14, style: "font-size:13px;fill:#10262e" }, ad), ...[[dusuk, "#c2510c"], [yuksek, "#1a78a0"]].flatMap(([v, renk]) => [
        s("rect", { x: Math.min(x(v), x(temel)), y, width: Math.abs(x(v) - x(temel)), height: 20, fill: renk }),
        s("text", { x: x(v) + (v < temel ? -5 : 5), y: y + 14, "text-anchor": v < temel ? "end" : "start" }, sayi(v / 1e6))])];
    }),
    s("line", { class: "imlec", x1: x(temel), x2: x(temel), y1: 18, y2: boy }),
    s("text", { x: x(temel), y: 12, "text-anchor": "middle" }, `bugünkü değerlerle ${sayi(temel / 1e6)}`));
}
