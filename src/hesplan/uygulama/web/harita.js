// Harita ekranı: araziyi gösterir, baraj kurdurur, bulunanları santral modeline çevirir.
// Kurallar: docs/kararlar/0007-harita.md
import { boylamOf, enlemOf, kabartma, pikselBoyu, pikselX, pikselY } from "./arazi.js";
import { h, sayi } from "./grafik.js";
import { ucBoyut } from "./uc_boyut.js";

const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const EN_AZ_ZOOM = 5, EN_COK_ZOOM = 14, SU_HIZI = 1.5;  // m/s, taşkın dışı akarsu hızı kabulü
const DUZEYLER = [[8, 3], [10, 2], [13, 2]];  // [yakınlık, karo yarıçapı]: yaklaşık 800, 150 ve 19 km genişlik
const KAYNAK = "Yükseklik: AWS Terrain Tiles (SRTM, EU-DEM, Copernicus). Yer adları: GeoNames, CC BY 4.0. Sınır ve nehirler: Natural Earth. Hatlar: © OpenStreetMap katkıcıları.";

let u;  // uygulama.js'in verdikleri: anahtar, proje(), istek, degistir, bildir, sayiAlani, soru, git
let isci, isNo = 0, temel = null;
const bekleyen = new Map(), karolar = new Map();
const gorunum = { enlem: 39, boylam: 35.2, zoom: 6 };
let tuval = null, kap = null, panel = null, kip = "gez", secili = 0, nehirler = null, nehirSayac = 0, cizimBekliyor = false, uc = null, mesgul = "";
let gecici = {};  // seçili barajın çizim katmanları: {anahtar, yakin, genis, gol}

const isle = (is, veri) => new Promise((ok, olmaz) => {
  if (!isci) {
    isci = new Worker("arazi-isci.js", { type: "module" });
    isci.onmessage = ({ data }) => { const b = bekleyen.get(data.no); bekleyen.delete(data.no); if (data.hata) b?.[1](new Error("Arazi hesabı yapılamadı: " + data.hata)); else b?.[0](data.sonuc); };
  }
  bekleyen.set(++isNo, [ok, olmaz]); isci.postMessage({ no: isNo, is, ...veri });
});
const harita = () => u.proje().harita ?? { barajlar: [] };
const baraj = () => harita().barajlar[secili];
const anahtarOf = (enlem, boylam) => `${enlem.toFixed(5)} ${boylam.toFixed(5)}`;
// Yüklü arazi ve göl, seçili barajın mı
const hazir = () => !!gecici.gol && gecici.anahtar === anahtarOf(baraj().enlem, baraj().boylam);
const yaz = (is) => u.degistir((p) => { p.harita ??= { barajlar: [] }; is(p.harita); });

// ---- Yükseklik karoları ----
function karo(z, x, y) {
  const n = 2 ** z; x = ((x % n) + n) % n;
  if (y < 0 || y >= n) return null;
  const k = `${z}/${x}/${y}`;
  let t = karolar.get(k);
  if (t) { karolar.delete(k); karolar.set(k, t); return t; }  // son kullanılan sona
  t = { soz: null, z: null, resim: null, hata: false };
  t.soz = (async () => {
    const yanit = await fetch("/karo/" + k, { headers: { "X-Anahtar": u.anahtar } });
    if (!yanit.ok) throw new Error(await yanit.text() || "Yükseklik verisi alınamadı");
    const bmp = await createImageBitmap(await yanit.blob(), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
    const c = new OffscreenCanvas(256, 256), g = c.getContext("2d", { willReadFrequently: true });
    g.drawImage(bmp, 0, 0);
    const d = g.getImageData(0, 0, 256, 256).data, yuk = new Float32Array(65536);
    for (let i = 0; i < 65536; i++) yuk[i] = d[4 * i] * 256 + d[4 * i + 1] + d[4 * i + 2] / 256 - 32768;
    t.z = yuk;
    t.resim = await createImageBitmap(new ImageData(kabartma({ z: yuk, en: 256, boy: 256, zoom: z, x0: x * 256, y0: y * 256 }), 256, 256));
    cizdir();
    return yuk;
  })();
  t.soz.catch((e) => { t.hata = true; karolar.delete(k); if (kap?.isConnected) u.bildir(e.message, true); });
  karolar.set(k, t);
  if (karolar.size > 500) karolar.delete(karolar.keys().next().value);
  return t;
}
async function agYukle(enlem, boylam, zoom, r) {
  const x = Math.floor(pikselX(boylam, zoom) / 256), y = Math.floor(pikselY(enlem, zoom) / 256), n = 2 * r + 1, en = n * 256, z = new Float32Array(en * en), n2 = 2 ** zoom;
  await Promise.all(Array.from({ length: n * n }, async (_, k) => {
    const i = k % n, j = Math.floor(k / n), Y = Math.min(n2 - 1, Math.max(0, y - r + j)), d = await karo(zoom, x - r + i, Y).soz;
    for (let s = 0; s < 256; s++) z.set(d.subarray(s * 256, s * 256 + 256), ((j * 256 + s) * n + i) * 256);
  }));
  return { z, en, boy: en, zoom, x0: (x - r) * 256, y0: (y - r) * 256 };
}
const agPiksel = (ag, enlem, boylam) => [Math.floor(pikselX(boylam, ag.zoom) - ag.x0), Math.floor(pikselY(enlem, ag.zoom) - ag.y0)];
const agYer = (ag, x, y) => [enlemOf(ag.y0 + y + 0.5, ag.zoom), boylamOf(ag.x0 + x + 0.5, ag.zoom)];

// ---- Çizim ----
function cizdir() { if (!cizimBekliyor) { cizimBekliyor = true; requestAnimationFrame(() => { cizimBekliyor = false; ciz(); }); } }
function ekran(enlem, boylam) {
  const { clientWidth: w, clientHeight: b } = tuval, z = gorunum.zoom;
  return [pikselX(boylam, z) - pikselX(gorunum.boylam, z) + w / 2, pikselY(enlem, z) - pikselY(gorunum.enlem, z) + b / 2];
}
function yer(px, py) {
  const { clientWidth: w, clientHeight: b } = tuval, z = gorunum.zoom;
  return [enlemOf(pikselY(gorunum.enlem, z) + py - b / 2, z), boylamOf(pikselX(gorunum.boylam, z) + px - w / 2, z)];
}
function maskeResmi(ag, maske, [r, g, b, a]) {
  const c = new OffscreenCanvas(ag.en, ag.boy), g2 = c.getContext("2d"), d = new ImageData(ag.en, ag.boy);
  for (let i = 0; i < maske.length; i++) if (maske[i]) { d.data[4 * i] = r; d.data[4 * i + 1] = g; d.data[4 * i + 2] = b; d.data[4 * i + 3] = a; }
  g2.putImageData(d, 0, 0);
  return { ag, c };
}
function ciz() {
  if (!tuval?.isConnected || !tuval.clientWidth) return;
  const w = tuval.clientWidth, b = tuval.clientHeight, o = devicePixelRatio || 1, g = tuval.getContext("2d"), z = gorunum.zoom;
  if (tuval.width !== Math.round(w * o) || tuval.height !== Math.round(b * o)) { tuval.width = Math.round(w * o); tuval.height = Math.round(b * o); }
  g.setTransform(o, 0, 0, o, 0, 0); g.fillStyle = "#cfdadd"; g.fillRect(0, 0, w, b);
  const sx = pikselX(gorunum.boylam, z) - w / 2, sy = pikselY(gorunum.enlem, z) - b / 2;
  for (let y = Math.floor(sy / 256); y <= (sy + b) / 256; y++) for (let x = Math.floor(sx / 256); x <= (sx + w) / 256; x++) {
    const t = karo(z, x, y), a = Math.round(x * 256 - sx), c = Math.round(y * 256 - sy);
    if (t?.resim) g.drawImage(t.resim, a, c);
    else for (let k = 1; k < 5; k++) {  // inene dek üst düzeyin karosu büyütülür
      const n = 2 ** (z - k), X = (((x >> k) % n) + n) % n, ust = karolar.get(`${z - k}/${X}/${y >> k}`);
      if (!ust?.resim) continue;
      const boy = 256 >> k; g.drawImage(ust.resim, (x - ((x >> k) << k)) * boy, (y - ((y >> k) << k)) * boy, boy, boy, a, c, 256, 256); break;
    }
  }
  const cizgiler = (liste, renk, kalin, kesik = []) => {
    g.strokeStyle = renk; g.lineWidth = kalin; g.setLineDash(kesik); g.beginPath();
    for (const c of liste ?? []) for (let i = 0; i < c.length; i += 2) { const [x, y] = ekran(c[i + 1], c[i]); if (i) g.lineTo(x, y); else g.moveTo(x, y); }
    g.stroke(); g.setLineDash([]);
  };
  g.lineJoin = g.lineCap = "round";
  const resim = (k) => { if (!k) return; const s = 2 ** (z - k.ag.zoom); g.imageSmoothingEnabled = s < 1; g.drawImage(k.c, k.ag.x0 * s - sx, k.ag.y0 * s - sy, k.ag.en * s, k.ag.boy * s); g.imageSmoothingEnabled = true; };
  resim(gecici.havzaResmi);
  if (temel) {
    if (z < 9) { cizgiler(temel.nehir, "#2f86ad", z < 7 ? 1 : 1.6); cizgiler(temel.gol, "#2f86ad", 1); }
    if (z < 11) cizgiler(temel.sinir, "#5b4b4bb0", 1, [5, 4]);
    cizgiler(temel.ulke, "#4a3a3a", 1.4);
  }
  if (nehirler && z >= 9) {
    const s = 2 ** (z - nehirler.zoom), p = nehirler.parca, gruplar = [[], [], [], []];
    for (let i = 0; i < p.length; i += 5) gruplar[Math.min(3, Math.floor(Math.log10(p[i + 4] / nehirler.esik) / 0.7))].push(i);
    gruplar.forEach((liste, k) => {
      g.strokeStyle = "#1f7ba6"; g.lineWidth = [0.8, 1.5, 2.6, 4][k]; g.beginPath();
      for (const i of liste) { g.moveTo((nehirler.x0 + p[i] + 0.5) * s - sx, (nehirler.y0 + p[i + 1] + 0.5) * s - sy); g.lineTo((nehirler.x0 + p[i + 2] + 0.5) * s - sx, (nehirler.y0 + p[i + 3] + 0.5) * s - sy); }
      g.stroke();
    });
  }
  resim(gecici.golResmi);
  adlar(g, w, b, z);
  harita().barajlar.forEach((d, i) => {
    const [x, y] = ekran(d.enlem, d.boylam), sec = i === secili;
    if (d.hat?.enlem) { const [a, c] = ekran(d.hat.enlem, d.hat.boylam), [sX, sY] = d.santral ? ekran(d.santral.enlem, d.santral.boylam) : [x, y]; g.strokeStyle = "#7a2ea0"; g.lineWidth = 2; g.setLineDash([7, 5]); g.beginPath(); g.moveTo(sX, sY); g.lineTo(a, c); g.stroke(); g.setLineDash([]); }
    if (d.eksen) { g.strokeStyle = "#10262e"; g.lineWidth = 5; g.beginPath(); g.moveTo(...ekran(...d.eksen[0])); g.lineTo(...ekran(...d.eksen[1])); g.stroke(); }
    if (d.santral) { const [a, c] = ekran(d.santral.enlem, d.santral.boylam); g.strokeStyle = "#c2510c"; g.lineWidth = 3; g.beginPath(); g.moveTo(x, y); g.lineTo(a, c); g.stroke(); g.fillStyle = "#c2510c"; g.fillRect(a - 6, c - 6, 12, 12); g.strokeStyle = "#fff"; g.lineWidth = 1.5; g.strokeRect(a - 6, c - 6, 12, 12); }
    g.fillStyle = sec ? "#e8893f" : "#0b4a5e"; g.strokeStyle = "#fff"; g.lineWidth = 2;
    g.beginPath(); g.moveTo(x, y); g.lineTo(x - 9, y - 18); g.lineTo(x + 9, y - 18); g.closePath(); g.fill(); g.stroke();
    yazi(g, d.ad, x, y - 24, "600 14px", "center");
  });
  // Ölçek çubuğu
  const m = pikselBoyu(gorunum.enlem, z), hedef = m * 110, us = 10 ** Math.floor(Math.log10(hedef)), uz = [5, 2, 1].map((k) => k * us).find((k) => k <= hedef);
  g.strokeStyle = "#10262e"; g.lineWidth = 2; g.beginPath(); g.moveTo(14, b - 20); g.lineTo(14, b - 14); g.lineTo(14 + uz / m, b - 14); g.lineTo(14 + uz / m, b - 20); g.stroke();
  yazi(g, uz >= 1000 ? `${uz / 1000} km` : `${uz} m`, 20, b - 20, "13px", "left");
}
function yazi(g, metin, x, y, font, hiza) { g.font = font + ' "Segoe UI", system-ui, sans-serif'; g.textAlign = hiza; g.strokeStyle = "#fffffff0"; g.lineWidth = 3.5; g.strokeText(metin, x, y); g.fillStyle = "#10262e"; g.fillText(metin, x, y); }
function adlar(g, w, b, z) {
  if (!temel) return;
  const kutular = [], sigar = (x, y, en) => { const k = [x - en / 2, y - 14, x + en / 2, y + 4]; if (k[0] < 0 || k[2] > w || k[1] < 0 || k[3] > b || kutular.some((d) => k[0] < d[2] + 6 && k[2] > d[0] - 6 && k[1] < d[3] + 3 && k[3] > d[1] - 3)) return false; kutular.push(k); return true; };
  const koy = (ad, enlem, boylam, font, en, nokta) => {
    const [x, y] = ekran(enlem, boylam);
    if (x < 0 || y < 0 || x > w || y > b || !sigar(x, y - (nokta ? 6 : 0), ad.length * en)) return;
    if (nokta) { g.fillStyle = "#10262e"; g.beginPath(); g.arc(x, y, 2.2, 0, 7); g.fill(); }
    yazi(g, ad, x, y - (nokta ? 6 : 0), font, "center");
  };
  if (z < 10) for (const [ad, e, l] of temel.iller) koy(ad, e, l, z < 7 ? "12px" : "600 14px", z < 7 ? 6.5 : 8);
  if (z >= 9) for (const [ad, e, l] of temel.yerler) koy(ad, e, l, "13px", 7, true);
}
function nehirleriIste() {
  clearTimeout(nehirSayac);
  if (gorunum.zoom < 9) return;
  nehirSayac = setTimeout(async () => {
    const zoom = Math.min(12, gorunum.zoom - 1), x = Math.floor(pikselX(gorunum.boylam, zoom) / 256), y = Math.floor(pikselY(gorunum.enlem, zoom) / 256), anahtar = `${zoom}/${x}/${y}`;
    if (nehirler?.anahtar === anahtar) return;
    try {
      const { enlem, boylam } = gorunum, aglar = await Promise.all([[Math.max(6, zoom - 3), 2], [zoom, 2]].map(([a, r]) => agYukle(enlem, boylam, a, r))), ag = aglar[1], esik = 350 * (pikselBoyu(gorunum.enlem, zoom) / 1000) ** 2, parca = await isle("nehir", { aglar, esik_km2: esik });
      nehirler = { anahtar, zoom, x0: ag.x0, y0: ag.y0, esik, parca }; cizdir();
    } catch { /* karo hatası altta yazılır; harita gezilmeye devam eder */ }
  }, 300);
}
function git(enlem, boylam, zoom) { Object.assign(gorunum, { enlem: Math.max(-80, Math.min(80, enlem)), boylam, zoom: Math.max(EN_AZ_ZOOM, Math.min(EN_COK_ZOOM, zoom)) }); cizdir(); nehirleriIste(); }
function yakinlas(d, px = tuval.clientWidth / 2, py = tuval.clientHeight / 2) {
  const z = Math.max(EN_AZ_ZOOM, Math.min(EN_COK_ZOOM, gorunum.zoom + d));
  if (z === gorunum.zoom) return;
  const [e, l] = yer(px, py); gorunum.zoom = z;
  const [x, y] = ekran(e, l), [e2, l2] = yer(tuval.clientWidth / 2 + x - px, tuval.clientHeight / 2 + y - py);
  git(e2, l2, z);
}

// ---- Baraj ----
async function mesgulken(metin, is) {
  if (mesgul) return;
  mesgul = metin; panelCiz(); u.bildir(metin);
  try { u.bildir(await is() || "Hazır."); } catch (e) { u.bildir(e.message, true); } finally { mesgul = ""; panelCiz(); cizdir(); }
}
// Seçili barajın çevresini üç ölçekte yükler ve yağış alanını bulur.
async function hazirla(enlem, boylam, oturtma) {
  const anahtar = anahtarOf(enlem, boylam);
  if (gecici.anahtar === anahtar) return gecici;
  const aglar = await Promise.all(DUZEYLER.map(([zoom, r]) => agYukle(enlem, boylam, zoom, r))), ag = aglar.at(-1), [x, y] = agPiksel(ag, enlem, boylam);
  const b = await isle("baraj", { aglar, x, y, yaricap: oturtma }), genisAg = aglar[b.sira], [e, l] = agYer(ag, b.x, b.y);
  gecici = { anahtar: anahtarOf(e, l), enlem: e, boylam: l, baraj: b, yakinAg: ag, genisAg, havzaResmi: maskeResmi(genisAg, b.maske, [240, 180, 41, 80]) };
  return gecici;
}
async function golHesapla(yukseklik) {
  const g = await isle("gol", { yukseklik });
  gecici.gol = g; gecici.golResmi = maskeResmi(gecici.yakinAg, g.maske, [20, 110, 170, 205]);
  const e = g.eksen && [g.eksen.a, g.eksen.b].map(([x, y]) => agYer(gecici.yakinAg, x, y));
  return { yukseklik_m: yukseklik, egri: g.egri, gol_tasti: g.kenarda, kret_m: g.eksen?.boy_m ?? null, eksen: e ?? null };
}
const barajKoy = (enlem, boylam) => mesgulken("Yağış alanı ve göl hesaplanıyor", async () => {
  gecici = {};
  const g = await hazirla(enlem, boylam, Math.round(Math.min(48, Math.max(8, 9 * 2 ** (13 - gorunum.zoom))))), gol = await golHesapla(60), no = harita().barajlar.length + 1;
  yaz((p) => p.barajlar.push({ ad: `Baraj ${no}`, enlem: g.enlem, boylam: g.boylam, dere_kotu_m: g.baraj.kot, alan_km2: g.baraj.alan_km2, ortalama_kot_m: g.baraj.ortalama_m, alan_eksik: g.baraj.kenarda, cozunurluk_m: pikselBoyu(g.enlem, g.genisAg.zoom), en_az_oran: 0.6, santral: null, ...gol }));
  secili = harita().barajlar.length - 1; kip = "gez";
});
const barajSec = (i) => { ucKapat(); secili = i; const d = baraj(); if (!d) return panelCiz(); gorunum.enlem = d.enlem; gorunum.boylam = d.boylam; if (gorunum.zoom < 11) gorunum.zoom = 12; nehirleriIste(); return mesgulken("Baraj yükleniyor", async () => { await hazirla(d.enlem, d.boylam, 1); await golHesapla(d.yukseklik_m); }); };
const santralKoy = (enlem, boylam) => mesgulken("Santral yeri bulunuyor", async () => {
  const d = baraj(); await hazirla(d.enlem, d.boylam, 1);
  const ag = gecici.yakinAg, [x, y] = agPiksel(ag, enlem, boylam), s = await isle("asagi", { x, y });
  if (s.piksel > 60) throw new Error("Santral, barajın altındaki akarsuya yakın olmalı. Dereye daha yakın bir yer seçin.");
  const [e, l] = agYer(ag, s.x, s.y);
  yaz(() => { d.santral = { enlem: e, boylam: l, kot_m: s.kot, akarsu_m: s.akarsu_m, boru_m: s.kus_ucusu_m }; delete d.hat; }); kip = "gez";
});

// Barajın modele giden sayıları
const araDeger = (egri, sutun, x, sonuc) => { let o = [egri[0][0] - (egri[1]?.[0] - egri[0][0] || 1), 0, 0]; for (const n of egri) { if (x <= n[sutun]) return o[sonuc] + (n[sonuc] - o[sonuc]) * (x - o[sutun]) / (n[sutun] - o[sutun] || 1); o = n; } return o[sonuc]; };
function boyutlar(d) {
  const maks = d.dere_kotu_m + d.yukseklik_m, enAz = d.dere_kotu_m + d.yukseklik_m * d.en_az_oran, hacim = d.egri.at(-1)[1], enAzHacim = araDeger(d.egri, 0, enAz, 1);
  const orta = araDeger(d.egri, 1, (hacim + enAzHacim) / 2, 0), alt = d.santral?.kot_m ?? d.dere_kotu_m, akis = d.akis ? secilenAkis(d) : null, ort = akis ? akis.reduce((a, b) => a + b, 0) / 12 : null;
  const dusu = orta - alt, debi = d.turbin_debisi_m3s ?? (ort ? +(2 * ort).toPrecision(3) : null);
  return { maks, enAz, hacim, enAzHacim, dusu, akis, ort, debi, mw: debi ? 9.81 * debi * dusu * 0.9 / 1000 : null };
}
const baglanti = (d) => (d.hat?.uzaklik_km ?? 0) * (harita().hat_tl_km ?? 0);
const debiYaz = (q) => sayi(q, q < 0.1 ? 3 : q < 10 ? 2 : q < 100 ? 1 : 0);
const secilenAkis = (d) => (d.akis_kaynagi === "glofas" && d.glofas ? d.glofas.debi_m3s : d.akis.debi_m3s).map((q) => q * (d.akis_katsayisi ?? 1));
// Boru çapı, m: hız 4 m/s'yi, sürtünme kaybı (f = 0,016) düşünün %6'sını geçmez
const boruCapi = (q, boy, dusu) => Math.ceil(10 * Math.max(0.2, Math.sqrt(q / Math.PI), (8 * 0.016 * boy * q * q / (Math.PI ** 2 * 9.81 * 0.06 * dusu)) ** 0.2)) / 10;
const tipSec = (dusu) => dusu > 300 ? "pelton" : dusu > 35 ? "francis" : "kaplan";
async function akisHesapla(d) {
  const { yagis_mm, sicaklik, kot_m } = d.iklim;
  const akis = await u.istek("akis", { yagis_mm, sicaklik, olcum_kotu: kot_m, hedef_kot: d.ortalama_kot_m, enlem: d.enlem, alan_km2: d.alan_km2 });
  yaz(() => { d.akis = akis; });
}
const iklimAl = () => mesgulken("Uzun yıllar yağış ve sıcaklığı alınıyor", async () => {
  const d = baraj(), iklim = await u.istek("iklim", { enlem: d.enlem, boylam: d.boylam });
  yaz(() => { d.iklim = { ...iklim, kaynak: "NASA POWER" }; });
  await akisHesapla(d);
  try { const g = await u.istek("model_debisi", { enlem: d.enlem, boylam: d.boylam }); yaz(() => { d.glofas = g; delete d.glofas_hata; }); } catch (e) { yaz(() => { delete d.glofas; d.glofas_hata = e.message; }); }
});
// Tam güçteki kayıp oranı; havza.py'deki hat_kaybi ile aynı kural
const hatKaybi = (mw, km, kv) => (kv < 100 ? 0.12 : kv < 300 ? 0.06 : 0.03) * km * mw * 1e6 / (kv * 1e3 * 0.95) ** 2;
const hatBul = () => mesgulken("Yakındaki iletim hatları aranıyor", async () => {
  const d = baraj(), b = boyutlar(d), s = d.santral ?? d, r = await u.istek("hat", { enlem: s.enlem, boylam: s.boylam, guc_mw: b.mw ?? 10 });
  if (!r.hatlar.length) throw new Error(`${r.yaricap_km} km içinde, gerilimi yazılı bir hat bulunamadı. Uzaklığı elle yazabilirsiniz.`);
  yaz(() => { d.hatlar = r.hatlar; d.hat = r.hatlar.find((x) => x.onerilen) ?? r.hatlar[0]; });
});

async function modeleAktar() {
  const liste = harita().barajlar.map((d) => ({ d, b: boyutlar(d) })).sort((a, b) => a.d.alan_km2 - b.d.alan_km2);
  const eksik = liste.find(({ b }) => !b.akis);
  if (eksik) throw new Error(`${eksik.d.ad}: önce akışı tahmin edin veya aylık yağışı yazın.`);
  const kotu = liste.find(({ b }) => b.dusu <= 1 || b.hacim <= 0);
  if (kotu) throw new Error(`${kotu.d.ad}: düşü veya göl hacmi çok küçük. Baraj yüksekliğini artırın.`);
  const p = u.proje(), yol = [];
  for (let i = 1; i < liste.length; i++) {
    gecici = {};
    const alt = liste[i].d, ust = liste[i - 1].d;
    await hazirla(alt.enlem, alt.boylam, 1);
    const [x, y] = agPiksel(gecici.genisAg, ust.enlem, ust.boylam), m = await isle("ustten", { x, y });
    if (m === null) throw new Error(`${ust.ad} suyunu ${alt.ad} barajına vermiyor. Model tek akarsu üzerindeki barajları destekler; ayrı kollardaki barajlar için ayrı proje açın.`);
    yol.push(m);
    const ustKot = ust.santral?.kot_m ?? ust.dere_kotu_m, fark = liste[i].b.maks - ustKot;
    if (fark > 5) throw new Error(`${alt.ad} gölü, ${ust.ad} santralini ${sayi(fark)} m su altında bırakıyor. ${alt.ad} yüksekliğini azaltın veya barajları ayırın.`);
  }
  const dolu = p.calismalar.length || p.harita.aktarildi;
  if (!dolu && !await u.soru("Model haritadan kurulsun mu?", "Şimdiki santrallerin yerine haritadaki barajlar yazılır. Fiyat ve dönem aynı kalır. Geri al düğmesiyle dönebilirsiniz.", [["Vazgeç", false], ["Modeli kur", true, true]])) return;
  const n = p.fiyat_tl_mwh.length, dt = p.adim_saat, bas = Date.parse(p.baslangic.slice(0, 16) + "Z"), r3 = (x) => +x.toPrecision(5);
  const seri = (akis) => Array.from({ length: n }, (_, i) => {  // ay ortalarındaki değerler arasında doğrusal
    const t = new Date(bas + (i + 0.5) * dt * 36e5), ay = t.getUTCMonth(), gun = new Date(Date.UTC(t.getUTCFullYear(), ay + 1, 0)).getUTCDate(), k = ay + (t.getUTCDate() - 1 + t.getUTCHours() / 24) / gun - 0.5, a = Math.floor(k), f = k - a;
    return r3(akis[(a + 12) % 12] * (1 - f) + akis[(a + 1) % 12] * f);
  });
  u.degistir((q) => {
    let onceki = 0;
    q.santraller = liste.map(({ d, b }, i) => {
      const ara = b.akis.map((x, k) => Math.max(0, x - (i ? liste[i - 1].b.akis[k] : 0))), can = b.akis.map((x) => Math.min(0.1 * b.ort, 0.9 * x)), boru = d.santral ? Math.max(d.santral.boru_m, b.maks - d.santral.kot_m) : null;
      // Kısa dönemde baraj, akışın ortalamanın altında kalan kısmını depodan karşılar; dolu depo en az 120 gün yeter
      const giris = seri(ara), T = n * dt * 0.0036, bas0 = (b.enAzHacim + b.hacim) / 2, gelen = giris.reduce((x, y) => x + y, 0) / n, ortAra = ara.reduce((x, y) => x + y, 0) / 12;
      const cekis = n * dt > 7000 ? 0 : Math.min(Math.max(0, ortAra - gelen) * T, (bas0 - b.enAzHacim) * n * dt / 2880);
      const s = {
        ad: d.ad,
        santral: { net_dusu_m: r3(b.dusu), verim: 0.9, turbin_maks_m3s: b.debi, ...(d.hat ? { iletim_kaybi_orani: +Math.min(0.5, d.hat.kayip_orani).toPrecision(3) } : {}),
          makine: { turbin_tipi: tipSec(b.dusu), unite_sayisi: 2, en_az_calisma_saat: 3, en_az_durus_saat: 1, ...(boru ? { boru_capi_m: boruCapi(b.debi, boru, b.dusu), boru_boyu_m: Math.round(boru) } : {}) } },
        rezervuar: { min_hm3: r3(b.enAzHacim), maks_hm3: r3(b.hacim), baslangic_hm3: r3(bas0), son_min_hm3: r3(bas0 - Math.max(0, cekis)) },
        giris_m3s: giris, can_suyu_m3s: seri(can),
      };
      if (i) { s.ulasim_saat = Math.round(yol[i - 1] / SU_HIZI / 3600 / dt) * dt; s.gecmis_birakilan_m3s = r3(onceki); }
      onceki = b.ort;
      return s;
    });
    q.harita.aktarildi = true;
    const tl = liste.reduce((t, { d }) => t + baglanti(d), 0);
    if (q.ekonomi) q.ekonomi.yatirim_tl[0] = Math.max(0, q.ekonomi.yatirim_tl[0] - (q.harita.baglanti_tl ?? 0)) + tl;
    q.harita.baglanti_tl = tl;
  });
  u.git("santral");
  return `${liste.length} santral modele yazıldı. Değerler yaklaşıktır; düzenleyip Çalıştır düğmesine basın.`;
}

// ---- Panel ----
let kaydirSayac;
function panelCiz() {
  if (!panel) return;
  const d = baraj(), liste = harita().barajlar;
  kap.classList.toggle("nisan", kip !== "gez");
  const kur = h("button", { class: liste.length ? null : "ana", disabled: !!mesgul, "aria-pressed": kip === "baraj", onclick: () => { kip = kip === "baraj" ? "gez" : "baraj"; panelCiz(); u.bildir(kip === "baraj" ? "Baraj kurmak için haritada bir akarsuya tıklayın." : "Hazır."); } }, kip === "baraj" ? "Vazgeç" : "Baraj kur");
  const parca = [h("div", { class: "ust" }, h("h1", {}, "Harita"), h("div", { class: "sag ust" }, kur, liste.length > 0 && h("button", { class: "ana", disabled: !!mesgul, onclick: () => mesgulken("Model hazırlanıyor", modeleAktar) }, "Modele aktar")))];
  if (mesgul) parca.push(h("p", { class: "bilgi" }, mesgul + "…"));
  else if (kip === "baraj") parca.push(h("p", { class: "bilgi" }, gorunum.zoom < 10 ? "Akarsuları görmek için yakınlaşın, sonra akarsuya tıklayın." : "Haritada akarsuyun üstüne tıklayın."));
  else if (kip === "santral") parca.push(h("p", { class: "bilgi" }, "Barajın aşağısında, akarsu üzerinde santralin yerine tıklayın."));
  if (!liste.length && kip === "gez") parca.push(h("p", { class: "not" }, "Bir yer arayın veya haritada gezin. Baraj kurunca yağış alanı, göl hacmi, düşü ve yaklaşık akış bulunur; sonra tek düğmeyle modele aktarılır."));
  if (liste.length > 1) parca.push(h("div", { class: "alan genis" }, h("label", { for: "h-secim" }, "Seçili baraj"), h("select", { id: "h-secim", disabled: !!mesgul, onchange: (o) => barajSec(+o.target.value) }, liste.map((x, i) => h("option", { value: i, selected: i === secili }, x.ad)))));
  if (d) parca.push(...barajPaneli(d));
  parca.push(h("p", { class: "not", style: "font-size:12.5px;margin-top:16px" }, KAYNAK));
  const yerinde = panel.scrollTop;
  panel.replaceChildren(...parca.filter(Boolean)); panel.scrollTop = yerinde;
}
function barajPaneli(d) {
  const b = boyutlar(d), satir = (ad, deger) => h("tr", {}, h("td", { style: "white-space:normal" }, ad), h("td", {}, deger)), kapali = !!mesgul;
  const ad = h("input", { id: "h-ad", value: d.ad, maxlength: 60, onchange: () => { yaz(() => { d.ad = ad.value.trim() || d.ad; }); panelCiz(); cizdir(); } });
  const deger = h("b", {}, `${d.yukseklik_m} m`), surgu = h("input", { type: "range", min: 5, max: 250, step: 1, value: d.yukseklik_m, disabled: kapali, "aria-label": "Baraj yüksekliği", oninput: () => {
    deger.textContent = `${surgu.value} m`; clearTimeout(kaydirSayac);
    kaydirSayac = setTimeout(async () => { try { await hazirla(d.enlem, d.boylam, 1); const g = await golHesapla(+surgu.value); yaz(() => Object.assign(d, g)); panelCiz(); cizdir(); if (uc) ucGoster(); } catch (e) { u.bildir(e.message, true); } }, 250);
  } });
  const alan = (k, ek) => u.sayiAlani({ ...ek, deger: d[k], yaz: (x) => { if (x === null) delete d[k]; else d[k] = x; setTimeout(panelCiz, 0); } });
  const parca = [
    h("section", { class: "kart" }, h("div", { class: "alan genis" }, h("label", { for: "h-ad" }, "Ad"), ad),
      h("div", { class: "ust" }, h("span", {}, "Baraj yüksekliği"), h("span", { class: "sag" }, deger)), surgu,
      alan("en_az_oran", { ad: "En az işletme seviyesi", birim: "%", carpan: 0.01, alt: 1, ust: 99, ipucu: "Baraj yüksekliğine oranı. Altındaki su türbine verilmez." }),
      h("table", {}, h("tbody", {}, satir("Dere kotu", `${sayi(d.dere_kotu_m)} m`), satir("Göl hacmi", `${sayi(b.hacim, b.hacim < 10 ? 2 : 0)} hm³`), satir("Kullanılan hacim", `${sayi(b.hacim - b.enAzHacim, b.hacim < 10 ? 2 : 0)} hm³`), satir("Göl alanı", `${sayi(d.egri.at(-1)[2], 2)} km²`), satir("Baraj tepe uzunluğu", d.kret_m ? `${sayi(d.kret_m)} m` : "vadi kapanmıyor"), satir("Yağış alanı", `${sayi(d.alan_km2, d.alan_km2 < 100 ? 1 : 0)} km²`), satir("Havza ortalama kotu", `${sayi(d.ortalama_kot_m)} m`), satir("Ortalama düşü", `${sayi(b.dusu, 1)} m`))),
      d.gol_tasti && h("p", { class: "bilgi" }, "Göl, hesaplanan alanın dışına taşıyor; hacim gerçekte daha büyüktür. Yüksekliği azaltın."),
      !d.kret_m && h("p", { class: "bilgi" }, "Bu yükseklikte vadinin iki yanı 3 km içinde kapanmıyor. Yüksekliği azaltın veya daha dar bir yer seçin."),
      d.alan_eksik && h("p", { class: "bilgi" }, "Yağış alanı hesaplanan en geniş alanın dışına taşıyor; gerçek alan daha büyüktür."),
      h("div", { class: "ust", style: "margin-top:10px" }, h("button", { disabled: kapali, onclick: () => ucGoster(true) }, "3B göster"),
        h("button", { disabled: kapali, onclick: () => { kip = "santral"; panelCiz(); u.bildir("Santralin yeri için barajın aşağısında akarsuya tıklayın."); } }, "Santral yerini seç"),
        d.santral && h("button", { class: "sade", onclick: () => { yaz(() => { d.santral = null; }); panelCiz(); cizdir(); } }, "Santrali baraj dibine al"),
        h("button", { class: "sade", disabled: kapali, onclick: () => { yaz((p) => p.barajlar.splice(secili, 1)); secili = Math.max(0, secili - 1); gecici = {}; ucKapat(); panelCiz(); cizdir(); } }, "Barajı sil")),
      d.santral ? h("p", { class: "not" }, `Santral ${sayi(d.santral.akarsu_m)} m aşağıda, ${sayi(d.santral.kot_m)} m kotunda. Boru kuş uçuşu ${sayi(d.santral.boru_m)} m alındı.`) : h("p", { class: "not" }, "Santral baraj dibinde sayılıyor.")),
    h("section", { class: "kart" }, h("h2", {}, "Yağış ve akış"),
      h("div", { class: "ust" }, h("button", { class: d.akis ? null : "ana", disabled: kapali, onclick: iklimAl }, d.iklim ? "Yağışı yeniden al" : "Yağıştan akışı tahmin et"),
        !d.iklim && h("button", { onclick: u.dene(async () => { yaz(() => { d.iklim = { yagis_mm: Array(12).fill(50), sicaklik: [0, 1, 5, 10, 14, 18, 22, 22, 17, 12, 6, 2], kot_m: d.ortalama_kot_m, kaynak: "elle" }; }); await akisHesapla(d); panelCiz(); }) }, "Yağışı kendim yazarım")),
      ...(d.akis ? akisBolumu(d, b) : [h("p", { class: "not" }, "İnternetten uzun yıllar ortalaması alınır veya aylık yağışı siz yazarsınız.")])),
  ];
  if (d.akis) parca.push(h("section", { class: "kart" }, h("h2", {}, "Türbin ve iletim"),
    u.sayiAlani({ ad: "Türbin debisi", birim: "m³/s", alt: 0.001, bos: true, deger: b.debi, yaz: (x) => { if (x === null) delete d.turbin_debisi_m3s; else d.turbin_debisi_m3s = x; setTimeout(panelCiz, 0); } }),
    h("p", { class: "not" }, `Başlangıç değeri ortalama akışın iki katıdır. Bu debiyle yaklaşık ${sayi(b.mw, b.mw < 1 ? 3 : 1)} MW.`),
    h("div", { class: "ust" }, h("button", { disabled: kapali, onclick: hatBul }, "En yakın iletim hattını bul"),
      !d.hat && h("button", { onclick: () => { const kv = b.mw > 40 ? 154 : 34.5; yaz(() => { d.hat = { kv, uzaklik_km: 10, kayip_orani: hatKaybi(b.mw, 10, kv), elle: true }; }); panelCiz(); } }, "Uzaklığı kendim yazarım")),
    ...(d.hat?.elle ? [["uzaklik_km", "Hatta uzaklık", "km", 0], ["kv", "Hat gerilimi", "kV", 1]].map(([k, ad, birim, alt]) => u.sayiAlani({ ad, birim, alt, deger: d.hat[k], yaz: (x) => { d.hat[k] = x; d.hat.kayip_orani = hatKaybi(b.mw, d.hat.uzaklik_km, d.hat.kv); setTimeout(panelCiz, 0); } })) : []),
    d.hat?.elle && h("p", { class: "not" }, `Tam güçte kayıp yaklaşık %${sayi(100 * d.hat.kayip_orani, 2)}.`),
    d.hatlar && h("table", {}, h("thead", {}, h("tr", {}, ["Gerilim", "Uzaklık", "Kayıp"].map((x) => h("th", {}, x)))), h("tbody", {}, d.hatlar.slice(0, 5).map((x) => h("tr", { class: d.hat?.kv === x.kv ? "secili" : null }, h("td", {}, h("button", { class: "sade", onclick: () => { yaz(() => { d.hat = x; }); panelCiz(); cizdir(); } }, `${sayi(x.kv, x.kv % 1 ? 1 : 0)} kV`)), h("td", {}, `${sayi(x.uzaklik_km, 1)} km`), h("td", {}, `%${sayi(100 * x.kayip_orani, 2)}`))))),
    d.hat && u.sayiAlani({ ad: "Hat birim maliyeti", birim: "mn TL/km", carpan: 1e6, alt: 0, bos: true, deger: harita().hat_tl_km, ipucu: "Güncel birim fiyatı siz yazın. Bütün barajlar için aynıdır ve modele aktarınca yatırıma eklenir.", yaz: (x) => { if (x === null) delete harita().hat_tl_km; else harita().hat_tl_km = x; setTimeout(panelCiz, 0); } }),
    d.hat && harita().hat_tl_km > 0 && h("p", { class: "not" }, `Bağlantı maliyeti yaklaşık ${sayi(baglanti(d) / 1e6, 1)} milyon TL.`),
    h("p", { class: "not" }, "PTF ülkenin her yerinde aynıdır; konum geliri iletim kaybı ve bağlantı maliyetiyle etkiler. Uzaklık kuş uçuşudur, bağlantı izni ve hat kapasitesi bilinmez.")));
  return parca;
}
function akisBolumu(d, b) {
  const { iklim: i, akis: a } = d, hucre = (dizi, k, eksi) => { const e = h("input", { value: String(+dizi[k].toFixed(1)).replace(".", ","), "aria-label": `${AYLAR[k]} ${eksi ? "sıcaklık" : "yağış"}`, onchange: u.dene(async () => { const x = u.sayiOku(e.value); if (Number.isNaN(x) || (!eksi && x < 0)) { panelCiz(); throw new Error("Değer değişmedi: geçerli bir sayı yazın."); } yaz(() => { dizi[k] = x; i.kaynak = "elle"; }); await akisHesapla(d); panelCiz(); }) }); return h("td", {}, e); };
  const alt = a.ortalama_m3s * (1 - a.belirsizlik), ust = a.ortalama_m3s * (1 + a.belirsizlik), oran = d.glofas ? d.glofas.ortalama_m3s / a.ortalama_m3s : null, enCok = Math.max(...b.akis);
  const sec = h("select", { id: "h-kaynak", onchange: () => { yaz(() => { d.akis_kaynagi = sec.value; }); panelCiz(); } }, h("option", { value: "yagis" }, "Yağıştan tahmin"), h("option", { value: "glofas", selected: d.akis_kaynagi === "glofas" }, "GloFAS modeli"));
  return [
    h("div", { class: "olculer" }, h("div", {}, h("span", {}, "Ortalama akış"), h("b", {}, debiYaz(b.ort)), " m³/s"), h("div", {}, h("span", {}, "Yağıştan tahminin aralığı"), h("b", {}, `${debiYaz(alt)}-${debiYaz(ust)}`), " m³/s")),
    h("p", { class: "not" }, `Yıllık yağış ${sayi(a.yagis_mm)} mm, bunun %${sayi(100 * a.akis_orani)} kadarı akışa geçiyor. Kaynak: ${i.kaynak}. Ölçülmüş akım varsa her zaman onu kullanın.`),
    d.glofas && h("p", { class: oran > 3 || oran < 1 / 3 ? "bilgi" : "not" }, `Bağımsız model GloFAS bu hücre için ${sayi(d.glofas.ortalama_m3s, 2)} m³/s veriyor (${d.glofas.yillar}).` + (oran > 3 || oran < 1 / 3 ? " İkisi çok farklı; 5 km'lik hücre başka bir akarsuya denk gelmiş olabilir." : "")),
    d.glofas_hata && h("p", { class: "not" }, d.glofas_hata),
    d.glofas && h("div", { class: "alan genis" }, h("label", { for: "h-kaynak" }, "Kullanılacak akış"), sec),
    u.sayiAlani({ ad: "Akış düzeltmesi", birim: "%", carpan: 0.01, alt: 1, ust: 1000, deger: d.akis_katsayisi ?? 1, ipucu: "Komşu bir ölçüm istasyonuna göre akışı artırın veya azaltın.", yaz: (x) => { d.akis_katsayisi = x; setTimeout(panelCiz, 0); } }),
    h("div", { class: "tablo veri aylar" }, h("table", {}, h("thead", {}, h("tr", {}, ["Ay", "Yağış mm", "Sıcaklık °C", "Akış m³/s"].map((x) => h("th", {}, x)))), h("tbody", {}, AYLAR.map((ay, k) => h("tr", {}, h("td", {}, ay), hucre(i.yagis_mm, k, false), hucre(i.sicaklik, k, true), h("td", { class: "cubuk", style: `background:linear-gradient(90deg,#cfe4ec ${100 * b.akis[k] / (enCok || 1)}%,transparent 0)` }, sayi(b.akis[k], enCok < 0.5 ? 3 : enCok < 10 ? 2 : 1))))))),
  ];
}

// ---- 3B ----
function ucKapat() { uc?.kapat(); uc = null; kap?.querySelector(".uc")?.remove(); }
async function ucGoster(ac = false) {
  const d = baraj();
  if (!d || (!ac && !uc)) return;
  const aci = uc?.aci;
  ucKapat();
  if (!hazir()) await mesgulken("3B görünüm hazırlanıyor", async () => { await hazirla(d.enlem, d.boylam, 1); await golHesapla(d.yukseklik_m); });
  if (!hazir()) return;
  const kutu = h("div", { class: "uc" }, h("button", { class: "uc-kapat", onclick: ucKapat }, "Haritaya dön")), ag = gecici.yakinAg;
  kap.append(kutu);
  try {
    uc = ucBoyut(kutu, { ag, gol: gecici.gol, baraj: [gecici.baraj.x, gecici.baraj.y], dere: d.dere_kotu_m, seviye: d.dere_kotu_m + d.yukseklik_m, santral: d.santral && [...agPiksel(ag, d.santral.enlem, d.santral.boylam), d.santral.kot_m], hucre: pikselBoyu(d.enlem, ag.zoom), aci });
  } catch (e) { ucKapat(); u.bildir(e.message, true); }
}

// ---- Ekran ----
const sade = (s) => s.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i");
function arama() {
  const sonuc = h("div", { class: "arama-sonuc" }), kutu = h("input", { type: "search", placeholder: "İl, ilçe veya köy ara", "aria-label": "Yer ara", autocomplete: "off" });
  const bul = () => { const q = sade(kutu.value.trim()); return q.length < 2 || !temel ? [] : [...temel.iller.map((i) => [...i, "il"]), ...temel.yerler].filter(([a]) => sade(a).startsWith(q)).slice(0, 8); };
  const sec = ([ad, e, l, il]) => { kutu.value = ad; sonuc.replaceChildren(); git(e, l, il === "il" ? 9 : 12); };
  kutu.addEventListener("input", () => sonuc.replaceChildren(...bul().map((s) => h("button", { onclick: () => sec(s) }, s[0], h("small", {}, " " + s[3])))));
  kutu.addEventListener("keydown", (o) => { if (o.key === "Enter") { const s = bul()[0]; if (s) sec(s); } if (o.key === "Escape") sonuc.replaceChildren(); });
  return h("div", { class: "arama" }, kutu, sonuc);
}
let acikProje = null;
export function haritaEkrani(uygulama) {
  u = uygulama;
  if (acikProje !== u.projeNo) { acikProje = u.projeNo; ucKapat(); gecici = {}; secili = 0; kip = "gez"; const d = baraj(); if (d) Object.assign(gorunum, { enlem: d.enlem, boylam: d.boylam, zoom: 12 }); }
  secili = Math.min(secili, Math.max(0, harita().barajlar.length - 1));
  if (!temel) fetch("turkiye.json").then((r) => r.json()).then((t) => { temel = t; cizdir(); });
  if (!kap) {
    tuval = h("canvas", { tabindex: 0, role: "application", "aria-label": "Harita. Ok tuşlarıyla gezin, artı ve eksi ile yakınlaşın." });
    const konum = h("div", { class: "konum" });
    let bas = null, oynadi = false;
    tuval.addEventListener("pointerdown", (o) => { tuval.setPointerCapture(o.pointerId); bas = [o.offsetX, o.offsetY]; oynadi = false; });
    tuval.addEventListener("pointermove", (o) => {
      if (bas && (oynadi || Math.hypot(o.offsetX - bas[0], o.offsetY - bas[1]) > 4)) {
        oynadi = true;
        const [e, l] = yer(tuval.clientWidth / 2 - (o.offsetX - bas[0]), tuval.clientHeight / 2 - (o.offsetY - bas[1])); bas = [o.offsetX, o.offsetY]; git(e, l, gorunum.zoom);
      }
      const [e, l] = yer(o.offsetX, o.offsetY), z = gorunum.zoom, x = pikselX(l, z), y = pikselY(e, z), t = karolar.get(`${z}/${Math.floor(x / 256)}/${Math.floor(y / 256)}`);
      konum.textContent = `${sayi(e, 4)}° K, ${sayi(l, 4)}° D` + (t?.z ? `, ${sayi(t.z[(Math.floor(y) % 256) * 256 + Math.floor(x) % 256])} m` : "");
    });
    tuval.addEventListener("pointerup", (o) => {
      const tik = bas && !oynadi; bas = null;
      if (!tik || mesgul) return;
      const [e, l] = yer(o.offsetX, o.offsetY);
      if (kip === "baraj") return gorunum.zoom < 9 ? u.bildir("Önce akarsular görünene dek yakınlaşın.", true) : barajKoy(e, l);
      if (kip === "santral") return santralKoy(e, l);
      const i = harita().barajlar.findIndex((d) => { const [x, y] = ekran(d.enlem, d.boylam); return Math.abs(x - o.offsetX) < 12 && o.offsetY > y - 22 && o.offsetY < y + 5; });
      if (i >= 0) barajSec(i);
    });
    tuval.addEventListener("pointercancel", () => { bas = null; });
    tuval.addEventListener("wheel", (o) => { o.preventDefault(); yakinlas(o.deltaY < 0 ? 1 : -1, o.offsetX, o.offsetY); }, { passive: false });
    tuval.addEventListener("keydown", (o) => {
      const d = { ArrowLeft: [-80, 0], ArrowRight: [80, 0], ArrowUp: [0, -80], ArrowDown: [0, 80] }[o.key];
      if (d) { o.preventDefault(); git(...yer(tuval.clientWidth / 2 + d[0], tuval.clientHeight / 2 + d[1]), gorunum.zoom); } else if (o.key === "+") yakinlas(1); else if (o.key === "-") yakinlas(-1);
    });
    kap = h("div", { class: "harita-kap" }, tuval, arama(), h("div", { class: "yakinlik" }, h("button", { "aria-label": "Yakınlaş", onclick: () => yakinlas(1) }, "+"), h("button", { "aria-label": "Uzaklaş", onclick: () => yakinlas(-1) }, "−")), konum);
    panel = h("div", { class: "harita-panel" });
    new ResizeObserver(cizdir).observe(kap);
  }
  panelCiz(); setTimeout(() => { cizdir(); nehirleriIste(); if (baraj() && !hazir()) barajSec(secili); }, 0);
  return [h("div", { class: "harita" }, kap, panel)];
}
