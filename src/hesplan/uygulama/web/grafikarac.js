// Grafik ve tablo araçları: büyütme, resim ve veri olarak dışa aktarma, tabloda sıralama ve süzme.
// Kurallar: docs/kararlar/0048-belge-veri-ve-grafik.md
import { h, s } from "./grafik.js";
import { belirsiz, sayiOku } from "./sayioku.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };

// ---- Açılır küçük menü ----
export function menuDugmesi(ad, secenekler) {
  const dugme = h("button", { class: "arac-dugme", type: "button", "aria-label": ad, title: ad, "aria-haspopup": "true", onclick: (o) => { o.stopPropagation(); ac(); } }, "⋯");
  function ac() {
    document.querySelector(".arac-menu")?.remove();
    const kapat = () => { menu.remove(); removeEventListener("pointerdown", disari, true); };
    const disari = (o) => { if (!menu.contains(o.target)) kapat(); };
    const menu = h("div", { class: "arac-menu", role: "group", "aria-label": ad, onkeydown: (o) => {
      const l = [...menu.children], i = l.indexOf(document.activeElement);
      if (o.key === "Escape") { o.stopPropagation(); kapat(); dugme.focus(); }
      if (o.key === "ArrowDown" || o.key === "ArrowUp") { o.preventDefault(); l[(i + (o.key === "ArrowDown" ? 1 : -1) + l.length) % l.length].focus(); }
    } }, secenekler().filter(Boolean).map(([yazi, is]) => h("button", { type: "button", onclick: u.dene(async () => { kapat(); await is(); }) }, yazi)));
    const k = dugme.getBoundingClientRect(), kap = dugme.closest("dialog") ?? document.body;
    kap.append(menu);
    const m = menu.getBoundingClientRect(), taban = kap === document.body ? { left: 0, top: 0 } : kap.getBoundingClientRect();
    menu.style.left = `${Math.max(4, Math.min(k.right, innerWidth - 4) - m.width) - taban.left}px`; menu.style.top = `${(k.bottom + m.height > innerHeight ? k.top - m.height : k.bottom) - taban.top}px`;
    menu.firstChild.focus(); addEventListener("pointerdown", disari, true);
  }
  return dugme;
}

// ---- Grafiği resme çevirme ----
const STIL = ["fill", "fill-opacity", "stroke", "stroke-width", "stroke-dasharray", "stroke-linejoin", "paint-order", "opacity", "font-size", "font-weight", "text-anchor", "display", "visibility"];
const YAZI = "'Segoe UI', Arial, sans-serif";
// Ekrandaki biçimi içine yazılmış, tek başına açılabilen SVG. Resim her zaman açık temayla çizilir.
export function svgMetni(svg, { baslik = "", birim = "", seriler = [] } = {}) {
  const kok = document.documentElement, tema = kok.dataset.tema, kopya = svg.cloneNode(true), [x, y, en, boy] = svg.getAttribute("viewBox").split(" ").map(Number);
  const cozulen = [];
  kok.dataset.tema = "acik";
  try {
    const asil = [svg, ...svg.querySelectorAll("*")], yeni = [kopya, ...kopya.querySelectorAll("*")];
    asil.forEach((e, i) => { const c = getComputedStyle(e); yeni[i].setAttribute("style", STIL.map((k) => `${k}:${c.getPropertyValue(k)}`).join(";")); });
    const olcu = getComputedStyle(kok);
    for (const d of seriler) { const m = /var\((--[\w-]+)\)/.exec(d.renk ?? ""); cozulen.push([d.ad, m ? olcu.getPropertyValue(m[1]).trim() : d.renk]); }
  } finally { if (tema === undefined) delete kok.dataset.tema; else kok.dataset.tema = tema; }
  kopya.querySelectorAll("line.imlec[y1], .secim").forEach((e) => { if (e.matches(".secim") || svg.closest(".grafik")?.veri?.tip === "cizgi") e.remove(); });
  for (const e of [kopya, ...kopya.querySelectorAll("[class]")]) e.removeAttribute("class");
  for (const k of ["fill", "stroke"]) kopya.querySelectorAll(`[${k}^="var("]`).forEach((e) => e.removeAttribute(k));  // rengi artık biçiminde yazılı
  const ust = baslik ? 22 + (cozulen.length > 1 ? 17 : 0) : 0, k = Math.max(1, en / 640);
  let sx = 6;
  const aciklama = cozulen.length > 1 ? cozulen.flatMap(([ad, renk]) => { const p = [s("rect", { x: sx, y: 30, width: 12, height: 3, fill: renk }), s("text", { x: sx + 16, y: 35, style: "font-size:11px;fill:#33414c" }, ad)]; sx += 30 + ad.length * 6.2; return p; }) : [];
  kopya.setAttribute("x", 0); kopya.setAttribute("y", ust * k); kopya.setAttribute("width", en); kopya.setAttribute("height", boy);
  const dis = s("svg", { xmlns: "http://www.w3.org/2000/svg", viewBox: `0 0 ${en} ${boy + ust * k}`, width: en, height: boy + ust * k, "font-family": YAZI }, s("rect", { width: en, height: boy + ust * k, fill: "#fff" }),
    baslik && s("g", { transform: `scale(${k})` }, s("text", { x: 6, y: 16, style: "font-size:13px;font-weight:600;fill:#1b242c" }, birim ? `${baslik} (${birim})` : baslik), aciklama), kopya);
  return { metin: new XMLSerializer().serializeToString(dis), en, boy: boy + ust * k };
}
const b64 = (metin) => { const b = new TextEncoder().encode(metin); let t = ""; for (let i = 0; i < b.length; i += 32768) t += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(t); };
export async function pngVerisi({ metin, en, boy }, kat = 2.5) {
  const resim = new Image();
  await new Promise((bitti, hata) => { resim.onload = bitti; resim.onerror = () => hata(new Error("Grafik resme çevrilemedi.")); resim.src = `data:image/svg+xml;base64,${b64(metin)}`; });
  const t = h("canvas", { width: Math.round(en * kat), height: Math.round(boy * kat) });
  t.getContext("2d").drawImage(resim, 0, 0, t.width, t.height);
  return t.toDataURL("image/png").split(",")[1];
}

// ---- Veri ----
const virgul = (x) => typeof x === "number" ? (Number.isFinite(x) ? String(+x.toPrecision(12)).replace(".", ",") : "") : String(x ?? "");
export async function panoya(basliklar, satirlar) {
  const metin = [basliklar, ...satirlar].filter(Boolean).map((r) => r.map((x) => virgul(x).replace(/[\t\n]+/g, " ")).join("\t")).join("\n");
  try { await navigator.clipboard.writeText(metin); } catch {
    const el = h("textarea", { style: "position:fixed;opacity:0" }); el.value = metin; (document.querySelector("dialog[open]") ?? document.body).append(el); el.select(); const oldu = document.execCommand("copy"); el.remove();
    if (!oldu) throw new Error("Panoya kopyalanamadı. Excel'e yaz seçeneğini kullanın.");
  }
  u.bildir(`${satirlar.length} satır kopyalandı. Excel'de Ctrl+V ile yapıştırın.`);
}
// bolumler: her biri ayrı sayfa; yoksa parcalar tek sayfaya yazılır. ek: { dosya, kunye }; adı verilen dosya öncekini ezmez
export async function excele(ad, parcalar, bolumler = [{ ad, parcalar }], ek = {}) {
  const r = await u.istek("belge", { belge: { baslik: ad, tarih: new Date().toLocaleDateString("tr-TR"), kunye: [["Proje", u.proje().ad], ...(ek.kunye ?? [])], bolumler }, bicimler: ["xlsx"], proje_adi: u.proje().ad, ad: ek.dosya ?? ad, koru: !!ek.dosya, goster: true });
  u.bildir(`Excel dosyası yazıldı: ${r.dosyalar[0]}`);
}

// ---- Grafik düğmesi: grafik.js her grafiğin başlığına koyar. el.veri = {baslik, birim, seriler, tip, tablo()} ----
export const grafikDugmesi = (el) => menuDugmesi("Grafik araçları", () => {
  const v = el.veri, svg = el.querySelector("svg"), t = v.tablo?.();
  const ciz = (uzanti) => async () => {
    const x = svgMetni(svg, v), r = await u.istek("cizim_yaz", { proje_adi: u.proje().ad, ad: v.baslik, uzanti, veri: uzanti === "svg" ? b64(x.metin) : await pngVerisi(x, 3), goster: true });
    u.bildir(`Grafik yazıldı: ${r.dosya}`);
  };
  return [!el.closest("dialog") && ["Büyüt", () => buyut(el, v)], ["Resim olarak kaydet (PNG)", ciz("png")], ["Çizim olarak kaydet (SVG)", ciz("svg")],
    t && ["Verisini kopyala", () => panoya(t.baslik, t.satirlar)], t && ["Verisini Excel'e yaz", () => excele(v.baslik, [{ tur: "resim", ad: v.baslik, tablo: { ...t, tip: v.tip, birim: v.birim } }])]];
});
async function buyut(el, v) {
  const yer = document.createComment(""), d = document.querySelector("dialog");
  el.replaceWith(yer); d.classList.add("genis");
  try { await u.soru(v.baslik, h("div", { class: "buyuk-grafik" }, el), [["Kapat", null, true]]); } finally { d.classList.remove("genis"); const simdi = d.querySelector(".buyuk-grafik > .grafik"); yer.replaceWith(simdi ?? el); }
}

// ---- Sonuç tabloları: sıralama, süzme, kopyalama ----
const EN_AZ_SATIR = 5;
const hucre = (td) => (td?.innerText ?? td?.textContent ?? "").replace(/\s+/g, " ").trim();
export function tabloOku(t) {
  const v = tumTablo(t), dugme = v.baslik.map((b, k) => !b && [...t.tBodies].every((g) => [...g.rows].every((r) => r.cells[k]?.querySelector("button") && !r.cells[k].querySelector("input, select"))));  // yalnız düğme olan sütun
  return dugme.some(Boolean) ? { baslik: v.baslik.filter((_, k) => !dugme[k]), satirlar: v.satirlar.map((r) => r.filter((_, k) => !dugme[k])) } : v;
}
const tumTablo = (t) => ({ baslik: [...(t.tHead?.rows[0]?.cells ?? [])].map(hucre), satirlar: [...t.tBodies, t.tFoot].flatMap((b) => [...(b?.rows ?? [])]).filter((r) => !r.hidden).map((r) => [...r.cells].map((c) => { const g = c.querySelector("input, select"); return g && !hucre(c) ? (g.type === "checkbox" ? (g.checked ? "Evet" : "Hayır") : g.value) : hucre(c); })) });
// Sıralamada "1.234" bin iki yüz otuz dörttür: tablodaki sayıları uygulama yazar
const deger = (m) => { const x = m.replace(/^([-−+]?)%/, "$1").replace(/\s?(MWh|MW|TL|hm³|m³\/s|m|sn|%|km|mm).*$/, ""); return belirsiz(x) ? Number(x.replace(".", "").replace("−", "-")) : sayiOku(x); };
function sirala(t, k, yon) {
  const govde = t.tBodies[0], l = [...govde.rows];
  l.forEach((r, i) => { r.ilkSira ??= i; });
  const toplam = (r) => /^(toplam|ortalama)/i.test(hucre(r.cells[0]));
  const anahtar = new Map(l.map((r) => { const m = hucre(r.cells[k]); return [r, [deger(m), m]]; }));
  l.sort((a, b) => {
    if (!yon) return a.ilkSira - b.ilkSira;
    if (toplam(a) !== toplam(b)) return toplam(a) ? 1 : -1;
    const [x, m] = anahtar.get(a), [y, n] = anahtar.get(b);
    if (Number.isNaN(x) !== Number.isNaN(y)) return Number.isNaN(x) ? 1 : -1;
    return yon * (Number.isNaN(x) ? m.localeCompare(n, "tr") : x - y) || a.ilkSira - b.ilkSira;
  });
  govde.append(...l);
}
function donat(t) {
  const bas = t.tHead?.rows, govde = t.tBodies[0];
  if (t.dataset.donandi || !bas || bas.length !== 1 || t.tBodies.length !== 1 || govde.rows.length < EN_AZ_SATIR || t.closest(".veri, .izgara-tablo, .grafik") || t.matches(".isi") || t.querySelector("[colspan], [rowspan]")) return;
  t.dataset.donandi = "1";
  const duzenli = !govde.querySelector("input, select, textarea");  // giriş kutulu tabloda satır yeri anlam taşır
  if (duzenli) [...bas[0].cells].forEach((th, k) => {
    if (!hucre(th)) return;
    let yon = 0;
    const d = h("button", { type: "button", class: "sirala", title: "Sırala", onclick: () => { yon = yon === 0 ? 1 : yon === 1 ? -1 : 0; bas[0].querySelectorAll("[aria-sort]").forEach((x) => x.removeAttribute("aria-sort")); if (yon) th.setAttribute("aria-sort", yon > 0 ? "ascending" : "descending"); sirala(t, k, yon); } }, ...th.childNodes);
    th.append(d);
  });
  const suz = h("input", { class: "suz", placeholder: "Süz", "aria-label": "Tabloyu süz", hidden: true, oninput: () => { const a = suz.value.toLocaleLowerCase("tr"); for (const r of govde.rows) r.hidden = a !== "" && !hucre(r).toLocaleLowerCase("tr").includes(a); } });
  const ad = () => t.closest(".kart, section")?.querySelector("h2, h3")?.textContent || document.querySelector("main h1")?.textContent || "Tablo";
  const cubuk = h("div", { class: "tablo-arac" }, suz, menuDugmesi("Tablo araçları", () => [duzenli && ["Süz", () => { suz.hidden = !suz.hidden; if (suz.hidden) { suz.value = ""; suz.dispatchEvent(new Event("input")); } else suz.focus(); }],
    ["Kopyala", () => { const v = tabloOku(t); return panoya(v.baslik, v.satirlar); }], ["Excel'e yaz", () => excele(ad(), [{ tur: "tablo", ...tabloOku(t) }])]]));
  (t.closest(".tablo") ?? t).before(cubuk);
}
export function tablolariIzle(kok) {
  let bekleyen = false;
  const bak = () => { bekleyen = false; kok.querySelectorAll("table:not([data-donandi])").forEach(donat); };
  new MutationObserver(() => { if (!bekleyen) { bekleyen = true; requestAnimationFrame(bak); } }).observe(kok, { childList: true, subtree: true });
}
