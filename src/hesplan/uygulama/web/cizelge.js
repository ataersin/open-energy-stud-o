// Sonuç grafikleri: planın serileri iki düşey eksende, kullanıcının seçtiği gibi çizilir.
import { baslik, kart, not, seviye } from "./ekranlar.js";
import { h, s, sayi } from "./grafik.js";
import { grafikDugmesi } from "./grafikarac.js";
import { basamagi, seriCevir } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
export const RENKLER = ["var(--g-mavi)", "var(--g-turuncu)", "var(--g-yesil)", "var(--g-mor)", "var(--g-altin)", "var(--g-koyu)"];
const HAZIR = { "Fiyat ve güç": { fiyat: "sol", guc: "sag" }, "Su dengesi": { giris: "sol", turbin: "sol", savak: "sol", hacim: "sag" }, "Göl ve gelir": { seviye: "sol", birikim: "sag" } };
const durum = { secim: { ...HAZIR["Fiyat ve güç"] }, adim: 1, aralik: null };

// ad, birim, nasıl toplanır (ortalama, toplam, son)
function seriler(v, i) {
  const sn = v.sonuc.santraller[0], sa = v.sonuc.adim_saat;
  let t = 0;
  const l = [
    ["fiyat", "Fiyat", "TL/MWh", "ort", v.sonuc.fiyat], ["guc", "Güç", "MW", "ort", sn.guc], ["enerji", "Üretim", "MWh", "top", sn.guc.map((x) => x * sa)], ["gelir", "Gelir", "bin TL", "top", sn.gelir.map((x) => x / 1000)], ["birikim", "Birikimli gelir", "milyon TL", "son", sn.gelir.map((x) => (t += x) / 1e6)],
    ["giris", "Gelen su", "m³/s", "ort", sn.giris], ["turbin", "Türbinden geçen", "m³/s", "ort", sn.turbin], ["savak", "Savaktan geçen", "m³/s", "ort", sn.savak], ["hacim", "Göl hacmi", "hm³", "son", sn.hacim], ["doluluk", "Göl doluluğu", "%", "son", sn.hacim.map((x) => 100 * x / sn.maks_hacim)],
  ];
  if (v.sonuc.santraller.length === 1) l.push(["seviye", "Göl seviyesi (dere yatağından)", "m", "son", sn.hacim.map((x) => seviye(i, x))]);
  return l.map(([id, ad, birim, tur, veri]) => seriCevir({ id, ad, birim, tur, veri, b: basamagi(birim, birim === "TL/MWh" ? 0 : 2) }));
}
function topla(veri, n, tur) {
  if (n === 1) return veri;
  const c = [];
  for (let i = 0; i < veri.length; i += n) { const p = veri.slice(i, i + n), t = p.reduce((a, b) => a + b, 0); c.push(tur === "son" ? p.at(-1) : tur === "top" ? t : t / p.length); }
  return c;
}
const isaretler = (alt, ust) => { const kaba = (ust - alt) / 5, us = 10 ** Math.floor(Math.log10(kaba)), a = [1, 2, 2.5, 5, 10].map((k) => k * us).find((x) => x >= kaba * 0.999), l = []; for (let k = Math.ceil(alt / a - 1e-9); k * a <= ust + a * 1e-9; k++) l.push(k * a); return [l, Math.min(4, Math.max(0, -Math.floor(Math.log10(a) + 1e-9) + (Math.abs(a / us - 2.5) < 1e-6 ? 1 : 0)))]; };

export function ciftEksen({ ad, zaman, liste, aralik = null, imlecte = () => {}, araligiSec = () => {} }) {
  const EN = 1000, BOY = 420, SOL = 70, SAG = 70, UST = 26, ALT = 34, [bas, son] = aralik ?? [0, zaman.length], n = son - bas, x = (i) => SOL + (i - bas) / n * (EN - SOL - SAG), parca = [], ekseni = {};
  for (const yan of ["sol", "sag"]) {
    const l = liste.filter((d) => d.eksen === yan);
    if (!l.length) continue;
    const hepsi = l.flatMap((d) => d.veri.slice(bas, son)); let alt = Math.min(...hepsi), ust = Math.max(...hepsi);
    if (alt > 0 && alt < 0.6 * ust) alt = 0;
    if (!(ust - alt > 1e-9)) { alt -= 0.5; ust += 0.5; } else { ust += 0.05 * (ust - alt); if (alt !== 0) alt -= 0.05 * (ust - alt); }
    const y = (v) => UST + (ust - v) / (ust - alt) * (BOY - UST - ALT), [is, b] = isaretler(alt, ust), px = yan === "sol" ? SOL - 8 : EN - SAG + 8, yasla = yan === "sol" ? "end" : "start";
    ekseni[yan] = y;
    if (yan === "sol" || !ekseni.sol) parca.push(...is.map((v) => s("line", { class: "cizgi", x1: SOL, x2: EN - SAG, y1: y(v), y2: y(v) })));
    parca.push(...is.map((v) => s("text", { x: px, y: y(v) + 4, "text-anchor": yasla }, sayi(v, b))), s("text", { x: yan === "sol" ? 6 : EN - 6, y: 14, "text-anchor": yan === "sol" ? "start" : "end", class: "kalin" }, l[0].birim));
  }
  const kac = 9, adim = Math.max(1, Math.ceil(n / kac));
  for (let i = bas; i < son; i += adim) if (x(i) < EN - SAG - 30) parca.push(s("line", { class: "cizgi", x1: x(i), x2: x(i), y1: BOY - ALT, y2: BOY - ALT + 5 }), s("text", { x: x(i), y: BOY - 12 }, zaman[i]));
  for (const d of liste) {
    const y = ekseni[d.eksen], noktalar = []; for (let i = bas; i < son; i++) { const v = y(d.veri[i]).toFixed(1); noktalar.push(`${x(i).toFixed(1)},${v}`, `${x(i + 1).toFixed(1)},${v}`); }
    parca.push(s("polyline", { points: noktalar.join(" "), fill: "none", stroke: d.renk, "stroke-width": 1.8, "stroke-dasharray": d.eksen === "sag" ? "7 3" : null }));
  }
  const kutu = s("rect", { class: "secim", y: UST, height: BOY - UST - ALT, width: 0 }), imlec = s("line", { class: "imlec", y1: UST, y2: BOY - ALT, style: "display:none" });
  const svg = s("svg", { viewBox: `0 0 ${EN} ${BOY}`, role: "img", "aria-label": ad }, parca, kutu, imlec);
  const yer = (o) => { const k = svg.getBoundingClientRect(); return Math.min(son - 1, Math.max(bas, bas + Math.floor(((o.clientX - k.left) / k.width * EN - SOL) / (EN - SOL - SAG) * n))); };
  let ilk = null;
  svg.addEventListener("pointerdown", (o) => { ilk = yer(o); svg.setPointerCapture(o.pointerId); });
  svg.addEventListener("pointermove", (o) => { const i = yer(o), xi = x(i + 0.5); imlec.setAttribute("x1", xi); imlec.setAttribute("x2", xi); imlec.style.display = ""; imlecte(i); if (ilk !== null) { kutu.setAttribute("x", x(Math.min(i, ilk))); kutu.setAttribute("width", i === ilk ? 0 : x(Math.max(i, ilk) + 1) - x(Math.min(i, ilk))); } });
  svg.addEventListener("pointercancel", () => { ilk = null; kutu.setAttribute("width", 0); });
  svg.addEventListener("pointerup", (o) => { const i = yer(o), [a, b] = [ilk ?? i, i].sort((p, q) => p - q); ilk = null; kutu.setAttribute("width", 0); if (b - a >= 2) araligiSec([a, b + 1]); });
  svg.addEventListener("dblclick", () => araligiSec(null));
  const el = h("div", { class: "grafik" }, h("div", { class: "baslik" }, h("b", {}, ad), liste.map((d) => h("span", {}, h("i", { style: `background:${d.renk}` }), `${d.ad}, ${d.birim}${d.eksen === "sag" ? " (sağ)" : ""}`))), svg);
  el.veri = { baslik: ad, birim: "", seriler: liste.map((d) => ({ ad: `${d.ad}, ${d.birim}${d.eksen === "sag" ? " (sağ eksen)" : ""}`, renk: d.renk })), tip: "cizgi", tablo: () => ({ baslik: ["Zaman", ...liste.map((d) => `${d.ad} (${d.birim})`)], satirlar: zaman.slice(bas, son).map((z, k) => [z, ...liste.map((d) => d.veri[bas + k])]) }) };
  el.firstChild.append(grafikDugmesi(el));
  return el;
}

export function ekran() {
  const v = u.sonPlan(), i = u.secili();
  if (!v && u.surenVar()) {
    const bekle = () => { if (u.gorunum() !== "grafikler") return; if (u.surenVar()) setTimeout(bekle, 300); else u.ciz(); };
    setTimeout(bekle, 300);
    return [baslik("genel", "Sonuç grafikleri"), kart(null, not("Hesap sürüyor. Bitince grafikler burada açılır."))];
  }
  if (!v) return [baslik("genel", "Sonuç grafikleri"), kart(null, not("Bu ekran üretim planının saatlik sonuçlarını çizer. Önce planı hesaplayın."), h("button", { class: "ana", onclick: () => u.simuleEt?.(7) ?? u.git("takvim") }, "Haftalık planı hesapla"))];
  const sa = v.sonuc.adim_saat, gunluk = Math.round(24 / sa), n = durum.adim === 24 && v.gunler.length > 1 ? gunluk : 1;
  const hepsi = seriler(v, i).map((d) => ({ ...d, veri: topla(d.veri, n, d.tur) })), zaman = v.sonuc.zaman.filter((_, k) => k % n === 0).map((z) => n > 1 ? z.slice(0, 5) : z);
  if (durum.aralik && durum.aralik[1] > zaman.length) durum.aralik = null;
  const cizim = h("div", {}), okuma = h("div", {});
  const ciz = () => {
    const liste = hepsi.filter((d) => durum.secim[d.id]).map((d, k) => ({ ...d, eksen: durum.secim[d.id], renk: RENKLER[k % RENKLER.length] })), [a, b] = durum.aralik ?? [0, zaman.length];
    if (!liste.length) { cizim.replaceChildren(not("Tablodan en az bir seri seçin.")); okuma.replaceChildren(); return tabloCiz([]); }
    const anlik = h("tbody", {});
    const oku = (k) => anlik.replaceChildren(...liste.map((d) => { const p = d.veri.slice(a, b), t = p.reduce((x, y) => x + y, 0), bs = d.b; return h("tr", {}, h("td", { class: "yazi" }, h("i", { class: "seri-renk", style: `background:${d.renk}` }), `${d.ad} (${d.birim})`), h("td", {}, k === null ? "" : sayi(d.veri[k], bs)), h("td", {}, sayi(Math.min(...p), bs)), h("td", {}, sayi(t / p.length, bs)), h("td", {}, sayi(Math.max(...p), bs)), h("td", {}, d.tur === "top" ? sayi(t, bs) : "")); }));
    const imlecBas = h("th", {}, "İmleç");
    okuma.replaceChildren(h("div", { class: "tablo" }, h("table", { id: "cizelge-okuma" }, h("thead", {}, h("tr", {}, h("th", { class: "yazi" }, "Seri"), imlecBas, ["En az", "Ortalama", "En çok", "Toplam"].map((x) => h("th", {}, x)))), anlik)));
    oku(null);
    cizim.replaceChildren(ciftEksen({ ad: "Plan sonuçları", zaman, liste, aralik: durum.aralik, imlecte: (k) => { imlecBas.textContent = zaman[k]; oku(k); }, araligiSec: (x) => { durum.aralik = x; ciz(); } }), durum.aralik && h("button", { class: "sade", onclick: () => { durum.aralik = null; ciz(); } }, "Tüm dönemi göster") || "");
    tabloCiz(liste);
  };
  const secimler = h("tbody", {});
  // Bir eksende tek birim durur; başka birimli seri seçilince o eksendekiler çıkar
  const sec = (d, eksen) => { if (eksen) for (const x of hepsi) if (durum.secim[x.id] === eksen && x.birim !== d.birim) delete durum.secim[x.id]; if (eksen) durum.secim[d.id] = eksen; else delete durum.secim[d.id]; ciz(); };
  const tabloCiz = (liste) => secimler.replaceChildren(...hepsi.map((d) => { const r = liste.find((x) => x.id === d.id)?.renk, el = h("select", { "aria-label": `${d.ad} ekseni`, onchange: () => sec(d, el.value) }, [["", "Gizli"], ["sol", "Sol eksen"], ["sag", "Sağ eksen"]].map(([k, a]) => h("option", { value: k, selected: (durum.secim[d.id] ?? "") === k }, a))); return h("tr", {}, h("td", { class: "yazi" }, r && h("i", { class: "seri-renk", style: `background:${r}` }), d.ad), h("td", { class: "yazi" }, d.birim), h("td", {}, el)); }));
  ciz();
  const adim = v.gunler.length > 1 && h("div", { class: "secmeli" }, [[1, "Saatlik"], [24, "Günlük"]].map(([k, ad]) => h("button", { "aria-pressed": String(durum.adim === k), onclick: () => { durum.adim = k; durum.aralik = null; u.ciz(); } }, ad)));
  return [baslik("genel", "Sonuç grafikleri", adim), kart(null, cizim, not("Yakınlaşmak için sürükleyin, dönmek için çift tıklayın. Sağ eksendeki seriler kesik çizilir.")),
    h("div", { class: "ikili" }, kart("Okuma", okuma), h("section", { class: "kart", "data-raporsuz": true }, h("h2", {}, "Seriler"), h("div", { class: "ust" }, Object.entries(HAZIR).map(([ad, x]) => h("button", { onclick: () => { durum.secim = { ...x }; ciz(); } }, ad))), h("div", { class: "tablo" }, h("table", { class: "seri-secim" }, secimler))))];
}
