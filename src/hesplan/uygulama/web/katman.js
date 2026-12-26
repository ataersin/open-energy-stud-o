// Haritanın katman paneli, eşyükselti eğrileri, enlem-boylam ağı, ölçek ve uzaklık ölçümü.
import { boylamOf, enlemOf, pikselX, pikselY } from "./arazi.js";
import { h, s, sayi } from "./grafik.js";

export const acik = { kabartma: true, esyukselti: false, akarsu: true, sinir: true, adlar: true, barajlar: true, ag: false };
const im = (...icerik) => s("svg", { viewBox: "0 0 22 14", width: 22, height: 14, "aria-hidden": "true" }, icerik), cizgi = (renk, kalin, kesik) => im(s("line", { x1: 1, x2: 21, y1: 7, y2: 7, stroke: renk, "stroke-width": kalin, "stroke-dasharray": kesik }));
const KATMANLAR = [
  ["kabartma", "Arazi kabartması", () => im(s("rect", { width: 7, height: 14, fill: "#b0c8a0" }), s("rect", { x: 7, width: 8, height: 14, fill: "#d0ba98" }), s("rect", { x: 15, width: 7, height: 14, fill: "#e2e0de" }))],
  ["esyukselti", "Eşyükselti eğrileri", () => cizgi("#8a5a2b", 1.3)], ["akarsu", "Akarsular ve göller", () => cizgi("#1769aa", 2.4)], ["sinir", "İl ve ülke sınırları", () => cizgi("#5b4b4b", 1.2, "4 3")],
  ["adlar", "Yer adları", () => im(s("text", { x: 11, y: 11, "text-anchor": "middle", style: "font-size:11px;font-weight:600;fill:currentColor" }, "Aa"))],
  ["barajlar", "Mevcut barajlar ve HES'ler", () => im(s("rect", { x: 2, y: 3, width: 8, height: 8, fill: "#6b3fa0" }), s("circle", { cx: 17, cy: 7, r: 4, fill: "#6b3fa0" }))], ["ag", "Enlem ve boylam ağı", () => cizgi("#10262e", 0.8, "2 2")],
];
// Projenin kendi çizimleri; kapatılmaz, yalnız ne olduğu yazar
const LEJANT = [["Kurulan baraj", () => im(s("path", { d: "M5 1h12l-6 12z", fill: "#e8893f" }))], ["Santral ve cebri boru", () => im(s("line", { x1: 0, x2: 14, y1: 7, y2: 7, stroke: "#c2510c", "stroke-width": 2.5 }), s("rect", { x: 13, y: 3, width: 8, height: 8, fill: "#c2510c" }))], ["Bağlantı hattı", () => cizgi("#7a2ea0", 2, "5 3")]];

export function katmanDugmesi(degisti) {
  const panel = h("div", { class: "katman-panel", id: "katman-panel", role: "group", "aria-label": "Harita katmanları", hidden: true });
  const d = h("button", { class: "katman-dugme", "aria-expanded": "false", "aria-controls": "katman-panel", onclick: () => { panel.hidden = !panel.hidden; d.setAttribute("aria-expanded", String(!panel.hidden)); if (!panel.hidden) ciz(); } }, "Katmanlar");
  const ciz = () => panel.replaceChildren(h("b", {}, "Katmanlar"), ...KATMANLAR.map(([k, ad, simge]) => { const kutu = h("input", { type: "checkbox", checked: acik[k], onchange: () => { acik[k] = kutu.checked; degisti(); } }); return h("label", {}, kutu, simge(), ad); }),
    h("b", {}, "Projeniz"), ...LEJANT.map(([ad, simge]) => h("span", {}, simge(), ad)));
  panel.addEventListener("keydown", (o) => { if (o.key === "Escape") { panel.hidden = true; d.setAttribute("aria-expanded", "false"); d.focus(); } });
  return [d, panel];
}

// ---- Eşyükselti: karonun yükseklik ızgarasında yürüyen kareler, karo başına bir kez ----
export const esAralik = (z) => z >= 14 ? 20 : z >= 13 ? 50 : z >= 12 ? 100 : z >= 10 ? 200 : 0;  // m
export function esyukselti(yuk, en, aralik, adim = 2) {
  const ince = [], kalin = [];
  for (let y = 0; y + adim < en; y += adim) for (let x = 0; x + adim < en; x += adim) {
    const a = yuk[y * en + x], b = yuk[y * en + x + adim], c = yuk[(y + adim) * en + x + adim], d = yuk[(y + adim) * en + x], alt = Math.min(a, b, c, d), ust = Math.max(a, b, c, d);
    if (ust <= 0) continue;
    for (let k = Math.max(1, Math.floor(alt / aralik) + 1); k * aralik <= ust; k++) {
      const v = k * aralik, n = [], ara = (p, q) => (v - p) / (q - p);
      if ((a < v) !== (b < v)) n.push(x + adim * ara(a, b), y);
      if ((b < v) !== (c < v)) n.push(x + adim, y + adim * ara(b, c));
      if ((d < v) !== (c < v)) n.push(x + adim * ara(d, c), y + adim);
      if ((a < v) !== (d < v)) n.push(x, y + adim * ara(a, d));
      for (let i = 0; i + 3 < n.length; i += 4) (k % 5 ? ince : kalin).push(n[i], n[i + 1], n[i + 2], n[i + 3]);
    }
  }
  return { ince, kalin };
}
export function esCiz(g, karo, x0, y0, z) {
  const aralik = esAralik(z); if (!aralik || !karo.z) return;
  if (karo.es?.aralik !== aralik) { const e = esyukselti(karo.z, 256, aralik), yol = (l) => { const p = new Path2D(); for (let i = 0; i < l.length; i += 4) { p.moveTo(l[i], l[i + 1]); p.lineTo(l[i + 2], l[i + 3]); } return p; }; karo.es = { aralik, ince: yol(e.ince), kalin: yol(e.kalin) }; }
  g.save(); g.translate(x0, y0); g.strokeStyle = "#8a5a2ba0"; g.lineWidth = 0.6; g.stroke(karo.es.ince); g.lineWidth = 1.2; g.stroke(karo.es.kalin); g.restore();
}

// ---- Enlem-boylam ağı ----
const AG = [5, 2, 1, 0.5, 0.25, 0.1, 0.05, 0.02, 0.01, 0.005];
export function agCiz(g, w, b, sx, sy, z, yaz) {
  const l0 = boylamOf(sx, z), l1 = boylamOf(sx + w, z), e0 = enlemOf(sy + b, z), e1 = enlemOf(sy, z), a = AG.find((x) => (l1 - l0) / x >= 4) ?? 0.005, bas = a >= 1 ? 0 : a >= 0.1 ? (a === 0.25 ? 2 : 1) : a >= 0.01 ? 2 : 3;
  g.strokeStyle = "#10262e70"; g.lineWidth = 0.8; g.setLineDash([3, 3]); g.beginPath();
  const yazilar = [];
  for (let k = Math.ceil(l0 / a); k * a <= l1; k++) { const x = pikselX(k * a, z) - sx; g.moveTo(x, 0); g.lineTo(x, b); yazilar.push([`${sayi(k * a, bas)}° D`, x + 4, 14 + 44]); }
  for (let k = Math.ceil(e0 / a); k * a <= e1; k++) { const y = pikselY(k * a, z) - sy; g.moveTo(0, y); g.lineTo(w, y); if (y > 70 && y < b - 50) yazilar.push([`${sayi(k * a, bas)}° K`, 6, y - 4]); }
  g.stroke(); g.setLineDash([]);
  for (const [m, x, y] of yazilar) yaz(g, m, x, y, "11.5px", "left");
}

// ---- Ölçek çubuğu ve kuzey oku ----
const uzunluk = (m) => m >= 1000 ? `${sayi(m / 1000, m % 1000 ? 1 : 0)} km` : `${sayi(m)} m`;
export function olcekCiz(g, b, m, yaz) {
  const hedef = m * 150, us = 10 ** Math.floor(Math.log10(hedef)), uz = [5, 2, 1].map((k) => k * us).find((k) => k <= hedef), en = uz / m, x = 14, y = b - 16;
  g.lineWidth = 1; g.strokeStyle = "#10262e";
  for (let i = 0; i < 4; i++) { g.fillStyle = i % 2 ? "#fff" : "#10262e"; g.fillRect(x + i * en / 4, y, en / 4, 5); }
  g.strokeRect(x, y, en, 5);
  yaz(g, "0", x, y - 4, "12px", "left"); yaz(g, uzunluk(uz / 2), x + en / 2, y - 4, "12px", "center"); yaz(g, uzunluk(uz), x + en, y - 4, "12px", "center");
  g.fillStyle = "#10262e"; g.beginPath(); g.moveTo(x + 8, y - 48); g.lineTo(x + 14, y - 28); g.lineTo(x + 8, y - 33); g.lineTo(x + 2, y - 28); g.closePath(); g.fill(); g.strokeStyle = "#fff"; g.stroke(); yaz(g, "K", x + 8, y - 51, "600 12px", "center");
}

// ---- Uzaklık ölçümü ----
export function olcumCiz(g, noktalar, ekran, uzaklik, yaz) {
  if (!noktalar.length) return;
  const p = noktalar.map((n) => ekran(...n)), toplam = noktalar.reduce((a, n, i) => i ? a + uzaklik(...noktalar[i - 1], ...n) : 0, 0);
  g.strokeStyle = "#b3261e"; g.lineWidth = 2.5; g.beginPath(); p.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.stroke();
  for (const [x, y] of p) { g.fillStyle = "#fff"; g.beginPath(); g.arc(x, y, 4, 0, 7); g.fill(); g.lineWidth = 2; g.stroke(); }
  if (toplam) yaz(g, toplam < 1 ? `${sayi(1000 * toplam)} m` : `${sayi(toplam, 2)} km`, p.at(-1)[0] + 9, p.at(-1)[1] - 8, "600 14px", "left", "#b3261e");
}
