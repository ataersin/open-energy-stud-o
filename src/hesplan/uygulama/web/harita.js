// Harita ekranı: araziyi gösterir, baraj kurdurur, bulunanları santral modeline çevirir.
// Kurallar: docs/kararlar/0007-harita.md
import { alanOrnekleri, boylamOf, enlemOf, kabartma, pikselBoyu, pikselX, pikselY } from "./arazi.js";
import { h, sayi } from "./grafik.js";
import { golKarti, dolumGirdisi } from "./gol.js";
import * as katman from "./katman.js";
import { ucBoyut } from "./uc_boyut.js";
import { sayiUyarisi } from "./sayioku.js";
import { seriIzi, varsayilanYerelK } from "./ekranlar.js";
import { birimli, birimi, basligi, olcuDeger } from "./olcu.js";

const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const EN_AZ_ZOOM = 5, EN_COK_ZOOM = 14, SU_HIZI = 1.5;  // m/s, taşkın dışı akarsu hızı kabulü
const DUZEYLER = [[8, 3], [10, 2], [13, 2]];  // [yakınlık, karo yarıçapı]: yaklaşık 800, 150 ve 19 km genişlik
const KAYNAK = "Yükseklik: AWS Terrain Tiles (SRTM, EU-DEM, Copernicus). Yer adları: GeoNames, CC BY 4.0. Sınır ve nehirler: Natural Earth. Akarsular, göller, hatlar ve barajlar: © OpenStreetMap katkıcıları (ODbL), ilk ikisi ve barajlar Overture Maps üzerinden.";

let u;  // uygulama.js'in verdikleri: anahtar, proje(), istek, degistir, bildir, sayiAlani, soru, git
let isci, isNo = 0, temel = null;
const bekleyen = new Map(), karolar = new Map(), karoIsci = [], karoBekleyen = new Map();
const PAY = 320;  // zemin tuvalinin ekrandan taşan payı, piksel
let zemin = null, zeminEski = true, zeminZamani = 0;  // {c, x, y, zoom, w, b, o}: gezerken kaydırılan hazır resim
let su = null;  // kurulumla gelen akarsular ve göller; yoksa null
let mevcut = null, mevcutSecili = null;  // Türkiye'deki barajlar
const gorunum = { enlem: 39, boylam: 35.2, zoom: 6 };
let tuval = null, kap = null, panel = null, kip = "gez", secili = 0, nehirler = null, nehirSayac = 0, cizimBekliyor = false, uc = null, mesgul = "";
let olcum = [];  // uzaklık ölçerken basılan noktalar, [enlem, boylam]
let gecici = {};  // seçili barajın çizim katmanları: {anahtar, yakin, genis, gol}

const isle = (is, veri) => new Promise((ok, olmaz) => {
  if (!isci) {
    isci = new Worker("arazi-isci.js", { type: "module" });
    isci.onmessage = ({ data }) => { const b = bekleyen.get(data.no); bekleyen.delete(data.no); if (data.hata) b?.[1](new Error("Arazi hesabı yapılamadı: " + data.hata)); else b?.[0](data.sonuc); };
    // İş parçacığı çökerse (bellek yetmezliği gibi) bekleyen hesap sonsuza kadar beklemesin
    isci.onerror = () => { isci.terminate(); isci = null; for (const [no, [, hata]] of bekleyen) { bekleyen.delete(no); hata(new Error("Arazi hesabı yarıda kaldı, yeniden deneyin.")); } };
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
    if (!karoIsci.length) for (let i = 0; i < 2; i++) { const isci2 = new Worker("karo-isci.js", { type: "module" }); isci2.onmessage = ({ data }) => { const b = karoBekleyen.get(data.k); karoBekleyen.delete(data.k); if (data.hata) b?.[1](new Error("Karo çözülemedi: " + data.hata)); else b?.[0](data); }; karoIsci.push(isci2); }
    const yanit = await fetch("/karo/" + k, { headers: { "X-Anahtar": u.anahtar } });
    if (!yanit.ok) throw new Error(await yanit.text() || "Yükseklik verisi alınamadı");
    const resim = await yanit.blob(), c = await new Promise((ok, olmaz) => { karoBekleyen.set(k, [ok, olmaz]); karoIsci[(x + y) % karoIsci.length].postMessage({ k, resim, zoom: z, x, y }); });
    t.z = c.z; t.resim = c.boya; zeminEski = true;
    cizdir();
    return c.z;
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
// Çizgiler bir kez dünya karesine (0-1) çevrilir; her karede yalnız çarpma yapılır.
function hazirla2(liste) {
  return (liste ?? []).map((c) => {
    const n = new Float64Array(c.length), k = [Infinity, Infinity, -Infinity, -Infinity];
    for (let i = 0; i < c.length; i += 2) { const x = n[i] = pikselX(c[i], 0) / 256, y = n[i + 1] = pikselY(c[i + 1], 0) / 256; if (x < k[0]) k[0] = x; if (y < k[1]) k[1] = y; if (x > k[2]) k[2] = x; if (y > k[3]) k[3] = y; }
    return { n, k };
  });
}
// akarsular.json: ilk nokta, sonra farklar, 0,00001 derece. Dünya karesine çevrilir, kutusu bulunur.
function suHazirla(v) {
  const coz = (d) => { let x = 0, y = 0; const c = new Float64Array(d.length); for (let i = 0; i < d.length; i += 2) { c[i] = (x += d[i]) / 1e5; c[i + 1] = (y += d[i + 1]) / 1e5; } return c; };
  const akarsu = hazirla2(v.akarsu.map((a) => coz(a[2]))), boylar = new Map();
  akarsu.forEach((c, i) => {
    let boy = 0; for (let j = 2; j < c.n.length; j += 2) boy += Math.hypot(c.n[j] - c.n[j - 2], c.n[j + 1] - c.n[j - 1]);
    Object.assign(c, { ad: v.akarsu[i][0], irmak: !!v.akarsu[i][1], boy });
    if (c.ad) boylar.set(c.ad, (boylar.get(c.ad) ?? 0) + boy);
  });
  for (const c of akarsu) c.toplam = c.ad ? boylar.get(c.ad) : c.boy;  // aynı adlı parçaların boyu, dünya genişliğine oran
  const uzun = 4e-5;  // yaklaşık 1.250 km: bundan uzunu aynı adlı ayrı derelerdir
  for (const c of akarsu) if (c.toplam > uzun * 3) c.toplam = Math.min(c.toplam, 20 * c.boy);
  return { akarsu, gol: v.gol.map(([ad, alan, halkalar]) => ({ ad, alan, parca: hazirla2(halkalar.map(coz)) })) };
}
// Zemin: arazi, sınırlar, akarsular ve adlar. Ekrandan geniş çizilir; harita kayarken yeniden çizilmez.
function zeminCiz(w0, b0, o, sx0, sy0) {
  const z = gorunum.zoom, w = w0 + 2 * PAY, b = b0 + 2 * PAY, sx = Math.round(sx0 - PAY), sy = Math.round(sy0 - PAY);
  const c0 = zemin?.c ?? document.createElement("canvas");
  if (c0.width !== Math.round(w * o) || c0.height !== Math.round(b * o)) { c0.width = Math.round(w * o); c0.height = Math.round(b * o); }
  const g = c0.getContext("2d", { alpha: false });
  zemin = { c: c0, x: sx, y: sy, zoom: z, w, b, o }; zeminEski = false; zeminZamani = performance.now();
  g.setTransform(o, 0, 0, o, 0, 0); g.fillStyle = katman.acik.kabartma ? "#cfdadd" : "#f4f5f2"; g.fillRect(0, 0, w, b);
  const karoAl = [];
  for (let y = Math.floor(sy / 256); y <= (sy + b) / 256; y++) for (let x = Math.floor(sx / 256); x <= (sx + w) / 256; x++) {
    const t = karo(z, x, y), a = x * 256 - sx, c = y * 256 - sy;
    if (t) karoAl.push([t, a, c]);
    if (!katman.acik.kabartma) continue;
    if (t?.resim) g.drawImage(t.resim, a, c);
    else for (let k = 1; k < 5; k++) {  // inene dek üst düzeyin karosu büyütülür
      const n = 2 ** (z - k), X = (((x >> k) % n) + n) % n, ust = karolar.get(`${z - k}/${X}/${y >> k}`);
      if (!ust?.resim) continue;
      const boy = 256 >> k; g.drawImage(ust.resim, (x - ((x >> k) << k)) * boy, (y - ((y >> k) << k)) * boy, boy, boy, a, c, 256, 256); break;
    }
  }
  const S = 256 * 2 ** z, cizgiler = (liste, renk, kalin, kesik = []) => {
    g.strokeStyle = renk; g.lineWidth = kalin; g.setLineDash(kesik); g.beginPath();
    for (const { n, k } of liste) {
      if (k[2] * S < sx || k[0] * S > sx + w || k[3] * S < sy || k[1] * S > sy + b) continue;
      let ox = -9, oy = -9;
      for (let i = 0; i < n.length; i += 2) { const x = n[i] * S - sx, y = n[i + 1] * S - sy; if (!i) g.moveTo(x, y); else if (i < n.length - 2 && Math.abs(x - ox) + Math.abs(y - oy) < 1.5) continue; else g.lineTo(x, y); ox = x; oy = y; }
    }
    g.stroke(); g.setLineDash([]);
  };
  g.lineJoin = g.lineCap = "round";
  const resim = (k) => { if (!k) return; const s = 2 ** (z - k.ag.zoom); g.imageSmoothingEnabled = s < 1; g.drawImage(k.c, k.ag.x0 * s - sx, k.ag.y0 * s - sy, k.ag.en * s, k.ag.boy * s); g.imageSmoothingEnabled = true; };
  if (katman.acik.esyukselti) for (const [t, a, c] of karoAl) katman.esCiz(g, t, a, c, z);
  resim(gecici.havzaResmi);
  if (temel) {
    const t = (temel.cizgi ??= { nehir: hazirla2(temel.nehir), gol: hazirla2(temel.gol), sinir: hazirla2(temel.sinir), ulke: hazirla2(temel.ulke) });
    if (z < 9 && !su && katman.acik.akarsu) { cizgiler(t.nehir, "#2f86ad", z < 7 ? 1 : 1.6); cizgiler(t.gol, "#2f86ad", 1); }
    if (z < 11 && katman.acik.sinir) cizgiler(t.sinir, "#5b4b4bb0", 1, [5, 4]);
    if (katman.acik.sinir) cizgiler(t.ulke, "#4a3a3a", 1.4);
  }
  if (nehirler && katman.acik.akarsu && z >= dereYakinligi()) {
    const s = 2 ** (z - nehirler.zoom), p = nehirler.parca, gruplar = [[], [], [], []], ax = nehirler.x0 + 0.5, ay = nehirler.y0 + 0.5;
    for (let i = 0; i < p.length; i += 5) {
      const x = (ax + p[i]) * s - sx, y = (ay + p[i + 1]) * s - sy;
      if (x < -20 || y < -20 || x > w + 20 || y > b + 20) continue;
      gruplar[Math.min(3, Math.floor(Math.log10(p[i + 4] / nehirler.esik) / 0.7))].push(x, y, (ax + p[i + 2]) * s - sx, (ay + p[i + 3]) * s - sy);
    }
    gruplar.forEach((q, k) => { g.strokeStyle = su ? "#1f7ba6a0" : "#1f7ba6"; g.lineWidth = (su ? [0.8, 1, 1.2, 1.2] : [0.8, 1.5, 2.6, 4])[k]; g.beginPath(); for (let i = 0; i < q.length; i += 4) { g.moveTo(q[i], q[i + 1]); g.lineTo(q[i + 2], q[i + 3]); } g.stroke(); });
  }
  if (su && katman.acik.akarsu) suCiz(g, S, sx, sy, w, b, z, cizgiler);
  resim(gecici.golResmi);
  const yerinde = (e, l) => [pikselX(l, z) - sx, pikselY(e, z) - sy], kutular = katman.acik.adlar ? adlar(g, w, b, z, yerinde) : [];
  if (su && z >= 8 && katman.acik.adlar && katman.acik.akarsu) suAdlari(g, S, sx, sy, w, b, z, kutular);
  if (mevcut && katman.acik.barajlar) mevcutCiz(g, w, b, z, yerinde, kutular);
}
const dereYakinligi = () => su ? 12 : 9;  // yükseklikten hesaplanan küçük dereler bu yakınlıktan sonra
const SU_RENGI = "#1769aa";
// Bu yakınlıkta gösterilecek akarsular; uzaktan yalnız uzun ırmaklar görünür. Boy sınırı ekranda yaklaşık 60 piksel.
const gorunur = (c, z) => z >= 11 || (z >= 9 ? c.irmak : c.irmak && !!c.ad && c.toplam * 256 * 2 ** z > 45);
const kutuda = (k, S, sx, sy, w, b) => !(k[2] * S < sx || k[0] * S > sx + w || k[3] * S < sy || k[1] * S > sy + b);
function suCiz(g, S, sx, sy, w, b, z, cizgiler) {
  const liste = su.akarsu.filter((c) => gorunur(c, z) && kutuda(c.k, S, sx, sy, w, b)), buyuk = (c) => c.irmak && c.toplam > 3e-3;
  if (z >= 9) cizgiler(liste, "#ffffffb0", z < 11 ? 3.4 : 5);  // arazinin üstünde seçilsin diye açık kenar
  cizgiler(liste.filter((c) => !c.irmak), SU_RENGI, 1.3); cizgiler(liste.filter((c) => c.irmak && !buyuk(c)), SU_RENGI, z < 9 ? 1.1 : z < 11 ? 1.7 : 2.6); cizgiler(liste.filter(buyuk), SU_RENGI, z < 7 ? 1.4 : z < 9 ? 2.1 : z < 11 ? 2.8 : 4);
  g.fillStyle = "#4f9fd0"; g.strokeStyle = SU_RENGI; g.lineWidth = 0.8; g.beginPath();
  for (const { parca, alan } of su.gol) { if (alan * 4 ** z < 9e4) continue; for (const { n, k } of parca) { if (!kutuda(k, S, sx, sy, w, b)) continue; for (let i = 0; i < n.length; i += 2) if (i) g.lineTo(n[i] * S - sx, n[i + 1] * S - sy); else g.moveTo(n[i] * S - sx, n[i + 1] * S - sy); g.closePath(); } }
  g.fill(); if (z >= 9) g.stroke();
}
// Akarsu adı, ekrandaki en uzun parçasının ortasına ve akış yönüne yazılır
function suAdlari(g, S, sx, sy, w, b, z, kutular) {
  const en = new Map();
  for (const c of su.akarsu) if (c.ad && gorunur(c, z) && kutuda(c.k, S, sx, sy, w, b) && c.boy * S > 50 && !(en.get(c.ad)?.boy > c.boy)) en.set(c.ad, c);
  g.save(); g.font = 'italic 600 12.5px "Segoe UI", system-ui, sans-serif'; g.textAlign = "center"; g.lineWidth = 3.5; g.strokeStyle = "#fffffff0"; g.fillStyle = "#0d4f86";
  for (const c of [...en.values()].sort((x, y) => y.toplam - x.toplam).slice(0, 60)) {
    const r = c.ad.length * 3.4, ic = [];  // ekranın içinde kalan noktalar
    for (let i = 0; i < c.n.length; i += 2) { const x = c.n[i] * S - sx, y = c.n[i + 1] * S - sy; if (x > r + PAY / 2 && y > 12 + PAY / 2 && x < w - r - PAY / 2 && y < b - 12 - PAY / 2) ic.push(i); }
    if (!ic.length) continue;
    const m = ic[ic.length >> 1], a = Math.max(0, m - 6), e = Math.min(c.n.length - 2, m + 6), x = c.n[m] * S - sx, y = c.n[m + 1] * S - sy;
    const k = [x - r, y - 16, x + r, y + 6];
    if (kutular.some((d) => k[0] < d[2] + 4 && k[2] > d[0] - 4 && k[1] < d[3] + 2 && k[3] > d[1] - 2)) continue;
    kutular.push(k);
    let aci = Math.atan2(c.n[e + 1] - c.n[a + 1], c.n[e] - c.n[a]); if (Math.abs(aci) > Math.PI / 2) aci += Math.PI;
    g.save(); g.translate(x, y); g.rotate(aci); g.strokeText(c.ad, 0, -5); g.fillText(c.ad, 0, -5); g.restore();
  }
  g.restore();
}
const onemli = (b) => b[4] >= 50 || b[5] >= 90 || b[6] >= 10;
function mevcutCiz(g, w, b, z, yerinde, kutular) {
  const r0 = z < 7 ? 2.5 : z < 9 ? 3.5 : 5;
  for (const kayit of mevcut.barajlar) {
    const [ad, e, l, tur] = kayit;
    if (z < 8 && !onemli(kayit)) continue;  // uzaktan yalnız büyükler; hepsi yakınlaşınca
    if (!ad && z < 10) continue;  // adsız bentler yalnız yakında görünür
    const [x, y] = yerinde(e, l), r = ad ? r0 : 3;
    if (x < -20 || y < -20 || x > w + 20 || y > b + 20) continue;
    g.fillStyle = "#6b3fa0"; g.strokeStyle = "#fff"; g.lineWidth = z < 7 ? 0.7 : 1.3;
    g.beginPath(); if (tur === "hes") g.arc(x, y, r, 0, 7); else g.rect(x - r, y - r, 2 * r, 2 * r); g.fill(); g.stroke();
    if (z < 9 || !ad || !katman.acik.adlar) continue;
    const en = ad.length * 6.6, k = [x + r + 3, y - 8, x + r + 5 + en, y + 7];
    if (kutular.some((d) => k[0] < d[2] + 4 && k[2] > d[0] - 4 && k[1] < d[3] + 2 && k[3] > d[1] - 2)) continue;
    kutular.push(k); yazi(g, ad, x + r + 4, y + 4, "12px", "left", "#4b2878");
  }
}
function ciz() {
  if (!tuval?.isConnected || !tuval.clientWidth) return;
  const w = tuval.clientWidth, b = tuval.clientHeight, o = Math.min(2, devicePixelRatio || 1), g = tuval.getContext("2d", { alpha: false }), z = gorunum.zoom;
  if (tuval.width !== Math.round(w * o) || tuval.height !== Math.round(b * o)) { tuval.width = Math.round(w * o); tuval.height = Math.round(b * o); }
  const sx = pikselX(gorunum.boylam, z) - w / 2, sy = pikselY(gorunum.enlem, z) - b / 2;
  const uygun = zemin && zemin.zoom === z && zemin.o === o && zemin.w === w + 2 * PAY && zemin.b === b + 2 * PAY && sx >= zemin.x && sy >= zemin.y && sx + w <= zemin.x + zemin.w && sy + b <= zemin.y + zemin.b;
  // Yeni karolar geldikçe zemin saniyede en çok sekiz kez yenilenir
  if (!uygun || (zeminEski && performance.now() - zeminZamani > 120)) zeminCiz(w, b, o, sx, sy); else if (zeminEski) setTimeout(cizdir, 120);
  g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(zemin.c, Math.round((zemin.x - sx) * o), Math.round((zemin.y - sy) * o));
  g.setTransform(o, 0, 0, o, 0, 0); g.lineJoin = g.lineCap = "round";
  if (katman.acik.ag) katman.agCiz(g, w, b, sx, sy, z, yazi);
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
  katman.olcumCiz(g, olcum, ekran, uzaklik, yazi); katman.olcekCiz(g, b, pikselBoyu(gorunum.enlem, z), yazi);
}
function yazi(g, metin, x, y, font, hiza, renk = "#10262e") { g.font = font + ' "Segoe UI", system-ui, sans-serif'; g.textAlign = hiza; g.strokeStyle = "#fffffff0"; g.lineWidth = 3.5; g.strokeText(metin, x, y); g.fillStyle = renk; g.fillText(metin, x, y); }
function adlar(g, w, b, z, yerinde) {
  const kutular = [];
  if (!temel) return kutular;
  const sigar = (x, y, en) => { const k = [x - en / 2, y - 14, x + en / 2, y + 4]; if (k[0] < 0 || k[2] > w || k[1] < 0 || k[3] > b || kutular.some((d) => k[0] < d[2] + 6 && k[2] > d[0] - 6 && k[1] < d[3] + 3 && k[3] > d[1] - 3)) return false; kutular.push(k); return true; };
  const koy = (ad, enlem, boylam, font, en, nokta) => {
    const [x, y] = yerinde(enlem, boylam);
    if (x < 0 || y < 0 || x > w || y > b || !sigar(x, y - (nokta ? 6 : 0), ad.length * en)) return;
    if (nokta) { g.fillStyle = "#10262e"; g.beginPath(); g.arc(x, y, 2.2, 0, 7); g.fill(); }
    yazi(g, ad, x, y - (nokta ? 6 : 0), font, "center");
  };
  if (z < 10) for (const [ad, e, l] of temel.iller) koy(ad, e, l, z < 7 ? "12px" : "600 14px", z < 7 ? 6.5 : 8);
  if (z >= 9) for (const [ad, e, l] of temel.yerler) koy(ad, e, l, "13px", 7, true);
  return kutular;
}
function nehirleriIste() {
  clearTimeout(nehirSayac);
  if (gorunum.zoom < dereYakinligi()) return;
  nehirSayac = setTimeout(async () => {
    if (mesgul) return nehirleriIste();  // baraj hesabı önce biter, akarsular onu bekletmez
    const zoom = Math.min(12, gorunum.zoom - 1), x = Math.floor(pikselX(gorunum.boylam, zoom) / 256), y = Math.floor(pikselY(gorunum.enlem, zoom) / 256), anahtar = `${zoom}/${x}/${y}`;
    if (nehirler?.anahtar === anahtar) return;
    try {
      const { enlem, boylam } = gorunum, aglar = await Promise.all([[Math.max(6, zoom - 3), 2], [zoom, 2]].map(([a, r]) => agYukle(enlem, boylam, a, r))), ag = aglar[1], esik = 350 * (pikselBoyu(gorunum.enlem, zoom) / 1000) ** 2, parca = await isle("nehir", { aglar, esik_km2: esik });
      nehirler = { anahtar, zoom, x0: ag.x0, y0: ag.y0, esik, parca }; zeminEski = true; cizdir();
    } catch { /* karo hatası altta yazılır; harita gezilmeye devam eder */ }
  }, 450);
}
function git(enlem, boylam, zoom) { Object.assign(gorunum, { enlem: Math.max(-80, Math.min(80, enlem)), boylam, zoom: Math.max(EN_AZ_ZOOM, Math.min(EN_COK_ZOOM, zoom)) }); cizdir(); nehirleriIste(); yakinlariYenile(); }
// Paneldeki "en yakın barajlar" harita durunca yenilenir
let yakinSayac = 0;
function yakinlariYenile() { clearTimeout(yakinSayac); if (mevcut && !baraj()) yakinSayac = setTimeout(() => { if (panel?.isConnected && !panel.contains(document.activeElement)) panelCiz(); }, 400); }
function yakinlas(d, px = tuval.clientWidth / 2, py = tuval.clientHeight / 2) {
  const z = Math.max(EN_AZ_ZOOM, Math.min(EN_COK_ZOOM, gorunum.zoom + d));
  if (z === gorunum.zoom) return;
  const [e, l] = yer(px, py); gorunum.zoom = z;
  const [x, y] = ekran(e, l), [e2, l2] = yer(tuval.clientWidth / 2 + x - px, tuval.clientHeight / 2 + y - py);
  git(e2, l2, z);
}

// ---- Baraj ----
// is(bekle): her uzun adım bekle(...) ile beklenir; bu sırada başka proje veya senaryo açılırsa iş bırakılır
async function mesgulken(metin, is) {
  if (mesgul) return;
  mesgul = metin; panelCiz(); u.bildir(metin);
  try { u.bildir(await is(u.bekci()) || "Hazır."); } catch (e) { u.bildir(e.message, true); } finally { mesgul = ""; zeminEski = true; panelCiz(); cizdir(); }
}
// Seçili barajın çevresini üç ölçekte yükler ve yağış alanını bulur.
// Aynı yer için süren hesap varsa ikincisi başlatılmaz
let hazirlanan = null;
function hazirla(enlem, boylam, oturtma) {
  const anahtar = anahtarOf(enlem, boylam), is = `${anahtar} ${oturtma}`;
  if (gecici.anahtar === anahtar) return gecici;
  if (hazirlanan?.is !== is) {
    const soz = havzaBul(enlem, boylam, oturtma).finally(() => { if (hazirlanan?.soz === soz) hazirlanan = null; });
    hazirlanan = { is, soz };
  }
  return hazirlanan.soz;
}
async function havzaBul(enlem, boylam, oturtma) {
  const aglar = await Promise.all(DUZEYLER.map(([zoom, r]) => agYukle(enlem, boylam, zoom, r))), ag = aglar.at(-1), [x, y] = agPiksel(ag, enlem, boylam);
  const b = await isle("baraj", { aglar, x, y, yaricap: oturtma }), genisAg = aglar[b.sira], [e, l] = agYer(ag, b.x, b.y);
  gecici = { anahtar: anahtarOf(e, l), enlem: e, boylam: l, baraj: b, yakinAg: ag, genisAg, havzaResmi: maskeResmi(genisAg, b.maske, [240, 180, 41, 80]) };
  return gecici;
}
const GOL_AGI = [11, 3];  // ayrıntılı ağa (19 km) sığmayan göl için: 58 m hücre, 100 km genişlik
const golMaskesi = (ag, maske) => maskeResmi(ag, maske, [20, 110, 170, 205]);
// genis: göl ayrıntılı ağdan taşarsa daha geniş ağ indirilip orada hesaplanır
async function golHesapla(yukseklik, genis = true) {
  const G = gecici;
  let g = await isle("gol", { yukseklik });
  if (genis && g.kenarda && !G.golAgi) {
    const ag = await agYukle(G.enlem, G.boylam, ...GOL_AGI);
    if (gecici !== G) throw new Error("Bu sırada başka bir baraj seçildi, göl hesabı bırakıldı.");
    await isle("golAgi", { ag }); G.golAgi = ag; g = await isle("gol", { yukseklik });
  }
  G.gol = g; G.golAg = g.genisAg ? G.golAgi : G.yakinAg; G.golResmi = golMaskesi(G.golAg, g.maske);
  const e = g.eksen && [g.eksen.a, g.eksen.b].map(([x, y]) => agYer(G.yakinAg, x, y));
  return { yukseklik_m: yukseklik, dere_kotu_m: g.dere, egri: g.egri, gol_tasti: g.kenarda, kret_m: g.eksen?.boy_m ?? null, eksen: e ?? null, gol_hucre_m: pikselBoyu(G.enlem, G.golAg.zoom) };
}
// Dolu gölün yerine ara seviyedeki gölü çizer; null dolu göle döner
async function golSeviyesi(d, kot) {
  if (!hazir()) { await hazirla(d.enlem, d.boylam, 1); await golHesapla(d.yukseklik_m); }
  const G = gecici, maske = kot === null ? G.gol.maske : await isle("golSeviye", { seviye: kot, genisAg: G.gol.genisAg });
  if (gecici === G) { G.golResmi = golMaskesi(G.golAg, maske); cizdir(); }
}
const KAYITTAN_SU = 0.8;   // kayıttaki yükseklik temeldendir; dere yatağından su yüzeyine kadar olan kısmı (0043)
const EN_COK_ILK_M = 60;
// Yeni baraj, gerçek bir barajın yüksekliğini ancak o baraj seçiliyken veya tam onun üstüne konunca alır
const ayniYer = 0.25, seciliYer = 1.5;  // km
export function kayitliBaraj(barajlar, secili, enlem, boylam) {
  const yakin = (liste, km) => liste.filter((b) => b?.[5]).map((b) => [uzaklik(b[1], b[2], enlem, boylam), b]).filter(([x]) => x < km).sort((a, b) => a[0] - b[0])[0]?.[1];
  return yakin(secili ?? [], seciliYer) ?? yakin(barajlar.filter((b) => b[3] === "baraj"), ayniYer);
}
// Yağış alanının içine yayılmış yerler, [enlem, boylam]: akış tek noktadan değil bütün alandan bulunur (0045)
const havzaNoktalari = (g) => alanOrnekleri(g.genisAg, g.baraj.maske).map(([x, y]) => agYer(g.genisAg, x, y).map((a) => +a.toFixed(3)));
const havzaOrtasi = (d) => d.havza_noktalari?.length ? { enlem: ort2(d.havza_noktalari, 0), boylam: ort2(d.havza_noktalari, 1) } : { enlem: d.enlem, boylam: d.boylam };
const ort2 = (n, k) => n.reduce((a, x) => a + x[k], 0) / n.length;
const barajKoy = async (enlem, boylam) => { await mesgulken("Yağış alanı ve göl hesaplanıyor", async (bekle) => {
  gecici = {};
  const g = await bekle(hazirla(enlem, boylam, Math.round(Math.min(48, Math.max(8, 9 * 2 ** (13 - gorunum.zoom)))))), no = harita().barajlar.length + 1;
  // Küçük başlar: göl bir yıllık suyun onda birini geçmez, vadi kapanır (docs/kararlar/0007-harita.md)
  let gol = await bekle(golHesapla(EN_COK_ILK_M, false)), { m } = await bekle(u.istek("ilk_yukseklik", { egri: gol.egri, dere_kotu_m: g.baraj.kot, alan_km2: g.baraj.alan_km2, en_cok_m: EN_COK_ILK_M, enlem: g.enlem, boylam: g.boylam }));
  if (m < EN_COK_ILK_M) gol = await bekle(golHesapla(m));
  const kayitli = kayitliBaraj(mevcut?.barajlar ?? [], mevcutSecili && [mevcutSecili, esi(mevcutSecili)], g.enlem, g.boylam);
  if (kayitli) { m = Math.max(5, Math.round(KAYITTAN_SU * kayitli[5])); gol = await bekle(golHesapla(m)); }
  while (!kayitli && (!gol.kret_m || gol.gol_tasti) && m > 5) { m = Math.max(5, Math.round(0.7 * m)); gol = await bekle(golHesapla(m, false)); }
  yaz((p) => p.barajlar.push({ ad: `Baraj ${no}`, enlem: g.enlem, boylam: g.boylam, dere_kotu_m: g.baraj.kot, alan_km2: g.baraj.alan_km2, ortalama_kot_m: g.baraj.ortalama_m, havza_noktalari: havzaNoktalari(g), alan_eksik: g.baraj.kenarda, ...(g.baraj.yatakGizli ? { yatak_gizli: true } : {}), cozunurluk_m: pikselBoyu(g.enlem, g.genisAg.zoom), en_az_oran: 0.6, santral: null, ...gol }));
  secili = harita().barajlar.length - 1; kip = "gez"; yeni = true; mevcutSecili = null;
  if (kayitli && (!gol.kret_m || gol.gol_tasti)) kayitUyarisi = `Kayıttaki ${sayi(kayitli[5])} m yükseklik (su derinliği yaklaşık ${sayi(m)} m) bu noktada araziye uymuyor: ${golSorunu(gol)} Yüksekliği azaltın veya baraj yerini kaydırın.`;
}); if (yeni) { yeni = false; await iklimAl(); if (kayitUyarisi) { u.bildir(kayitUyarisi, true); kayitUyarisi = ""; } } };
let kayitUyarisi = "", yeni = false;  // yer yeni konduysa yağış ve akış kendiliğinden alınır
const barajSec = (i) => { ucKapat(); secili = i; const d = baraj(); if (!d) return panelCiz(); gorunum.enlem = d.enlem; gorunum.boylam = d.boylam; if (gorunum.zoom < 11) gorunum.zoom = 12; nehirleriIste(); return mesgulken("Baraj yükleniyor", async () => { await hazirla(d.enlem, d.boylam, 1); await golHesapla(d.yukseklik_m); }); };
const santralKoy = (enlem, boylam) => mesgulken("Santral yeri bulunuyor", async (bekle) => {
  const d = baraj(); await bekle(hazirla(d.enlem, d.boylam, 1));
  const ag = gecici.yakinAg, [x, y] = agPiksel(ag, enlem, boylam), s = await bekle(isle("asagi", { x, y }));
  if (s.piksel > 60) throw new Error("Santral, barajın altındaki akarsuya yakın olmalı. Dereye daha yakın bir yer seçin.");
  const [e, l] = agYer(ag, s.x, s.y);
  yaz(() => { d.santral = { enlem: e, boylam: l, kot_m: s.kot, akarsu_m: s.akarsu_m, boru_m: s.kus_ucusu_m }; delete d.hat; }); kip = "gez";
});

// Barajın modele giden sayıları
const araDeger = (egri, sutun, x, sonuc) => { let o = [egri[0][0] - (egri[1]?.[0] - egri[0][0] || 1), 0, 0]; for (const n of egri) { if (x <= n[sutun]) return o[sonuc] + (n[sonuc] - o[sonuc]) * (x - o[sutun]) / (n[sutun] - o[sutun] || 1); o = n; } return o[sonuc]; };
function boyutlar(d) {
  const maks = d.dere_kotu_m + d.yukseklik_m, enAz = d.dere_kotu_m + d.yukseklik_m * d.en_az_oran, hacim = d.egri.at(-1)[1], enAzHacim = araDeger(d.egri, 0, enAz, 1);
  const orta = araDeger(d.egri, 1, (hacim + enAzHacim) / 2, 0), alt = d.santral?.kot_m ?? d.dere_kotu_m, akis = d.akis ? secilenAkis(d) : null, ort = akis ? akis.reduce((a, b) => a + b, 0) / 12 : null;
  const dusu = orta - alt, debi = d.turbin_debisi_m3s ?? (ort ? +(1.5 * ort).toPrecision(3) : null);
  return { maks, enAz, hacim, enAzHacim, dusu, akis, ort, debi, mw: debi ? 9.81 * debi * dusu * 0.9 / 1000 : null };
}
const baglanti = (d) => (d.hat?.uzaklik_km ?? 0) * (harita().hat_tl_km ?? 0);
const debiYaz = (q) => olcuDeger(q, "m³/s", q < 0.1 ? 3 : q < 10 ? 2 : q < 100 ? 1 : 0);
const secilenAkis = (d) => (d.akis_kaynagi === "glofas" && d.glofas ? d.glofas.debi_m3s : d.akis.debi_m3s).map((q) => q * (d.akis_katsayisi ?? 1));
const tipSec = (dusu) => dusu > 300 ? "pelton" : dusu > 35 ? "francis" : "kaplan";
// Yükseklik düzeltmesi yalnız 50 km'lik hücre verisi içindir; elle yazılan yağışta kullanıcı seçer
const hucreMi = (i) => i.hucre ?? i.kaynak !== "elle";
async function akisHesapla(d, bekle = u.bekci()) {
  const { yagis_mm, sicaklik, kot_m } = d.iklim;
  const akis = await bekle(u.istek("akis", { yagis_mm, sicaklik, olcum_kotu: kot_m, hedef_kot: d.ortalama_kot_m, enlem: d.enlem, boylam: d.boylam, alan_km2: d.alan_km2, ...(d.havza_noktalari?.length ? { havza_noktalari: d.havza_noktalari, hucre_yagisi: hucreMi(d.iklim) } : {}) }));
  yaz(() => { d.akis = akis; });
}
const iklimAl = () => mesgulken("Uzun yıllar yağış ve sıcaklığı alınıyor", async (bekle) => {
  const d = baraj(), iklim = await bekle(u.istek("iklim", havzaOrtasi(d)));
  yaz(() => { d.iklim = { ...iklim, kaynak: "NASA POWER", hucre: true }; });
  await akisHesapla(d, bekle);
  await glofasAl(d, bekle);
});
async function glofasAl(d, bekle) {
  const dayanak_m3s = d.akis.ortalama_m3s, g = await bekle(u.istek("model_debisi", { enlem: d.enlem, boylam: d.boylam, beklenen_m3s: dayanak_m3s }).catch((e) => ({ hata: e.message })));
  yaz(() => { if (g.hata) { delete d.glofas; d.glofas_hata = g.hata; } else { d.glofas = { ...g, dayanak_m3s }; delete d.glofas_hata; } });
}
// Yağış elle değişip hesap 1,3 kattan çok oynarsa eski debiye göre seçilen GloFAS hücresi bırakılır, yeniden seçilir
async function glofasDenetle(d) {
  if (!d.glofas || Math.abs(Math.log(Math.max(1e-6, d.akis.ortalama_m3s) / Math.max(1e-6, d.glofas.dayanak_m3s ?? 0))) <= Math.log(1.3)) return;
  yaz(() => { delete d.glofas; });
  await mesgulken("GloFAS yeniden karşılaştırılıyor", (bekle) => glofasAl(d, bekle));
}
// Tam güçteki kayıp oranı; havza.py'deki hat_kaybi ile aynı kural
const hatKaybi = (mw, km, kv) => (kv < 100 ? 0.12 : kv < 300 ? 0.06 : 0.03) * km * mw * 1e6 / (kv * 1e3 * 0.95) ** 2;
const hatBul = () => mesgulken("Yakındaki iletim hatları aranıyor", async (bekle) => {
  const d = baraj(), b = boyutlar(d), s = d.santral ?? d, r = await bekle(u.istek("hat", { enlem: s.enlem, boylam: s.boylam, guc_mw: b.mw ?? 10 }));
  if (!r.hatlar.length) throw new Error(`${r.yaricap_km} km içinde, gerilimi yazılı bir hat bulunamadı. Uzaklığı elle yazabilirsiniz.`);
  yaz(() => { d.hatlar = r.hatlar; d.hat = r.hatlar.find((x) => x.onerilen) ?? r.hatlar[0]; });
});

// Aylık değerlerden modelin zaman adımlarına: ay ortalarındaki değerler arasında doğrusal
export function aylikSeri(p, akis) {
  const bas = Date.parse(p.baslangic.slice(0, 16) + "Z");
  return Array.from({ length: p.fiyat_tl_mwh.length }, (_, i) => {
    const t = new Date(bas + (i + 0.5) * p.adim_saat * 36e5), ay = t.getUTCMonth(), gun = new Date(Date.UTC(t.getUTCFullYear(), ay + 1, 0)).getUTCDate(), k = ay + (t.getUTCDate() - 1 + t.getUTCHours() / 24) / gun - 0.5, a = Math.floor(k), f = k - a;
    return +(akis[(a + 12) % 12] * (1 - f) + akis[(a + 1) % 12] * f).toPrecision(5);
  });
}
// Göl incelenen alandan taşıyorsa veya vadi kapanmıyorsa hacim ve gövde boyu gerçek değildir
const golSorunu = (d) => d.gol_tasti ? "Göl incelenen alanın dışına taşıyor." : !d.kret_m ? "Vadi bu yükseklikte kapanmıyor." : "";
async function modeleAktar(bekle) {
  const girdi = JSON.stringify(harita().barajlar);
  const liste = harita().barajlar.map((d) => ({ d, b: boyutlar(d) })).sort((a, b) => a.d.alan_km2 - b.d.alan_km2);
  const eksik = liste.find(({ b }) => !b.akis);
  if (eksik) throw new Error(`${eksik.d.ad}: önce akışı tahmin edin veya aylık yağışı yazın.`);
  const kotu = liste.find(({ b }) => b.dusu <= 1 || b.hacim <= 0);
  if (kotu) throw new Error(`${kotu.d.ad}: düşü veya göl hacmi çok küçük. Baraj yüksekliğini artırın.`);
  const uymayan = liste.find(({ d }) => golSorunu(d));
  if (uymayan) throw new Error(`${uymayan.d.ad}: ${golSorunu(uymayan.d)} Hacim ve gövde boyu bilinmeden model kurulmaz. Yüksekliği azaltın veya baraj yerini kaydırın.`);
  const p = u.proje(), yol = [];
  for (let i = 1; i < liste.length; i++) {
    gecici = {};
    const alt = liste[i].d, ust = liste[i - 1].d;
    await bekle(hazirla(alt.enlem, alt.boylam, 1));
    const [x, y] = agPiksel(gecici.genisAg, ust.enlem, ust.boylam), m = await bekle(isle("ustten", { x, y }));
    if (m === null) throw new Error(`${ust.ad} suyunu ${alt.ad} barajına vermiyor. Model tek akarsu üzerindeki barajları destekler; ayrı kollardaki barajlar için ayrı proje açın.`);
    yol.push(m);
    const ustKot = ust.santral?.kot_m ?? ust.dere_kotu_m, fark = liste[i].b.maks - ustKot;
    if (fark > 5) throw new Error(`${alt.ad} gölü, ${ust.ad} santralini ${sayi(fark)} m su altında bırakıyor. ${alt.ad} yüksekliğini azaltın veya barajları ayırın.`);
  }
  if (!p.taslak && !await bekle(u.soru("Model haritadan kurulsun mu?", "Şimdiki santrallerin yerine haritadaki barajlar yazılır. Fiyat ve dönem aynı kalır. Geri al düğmesiyle dönebilirsiniz.", [["Vazgeç", false], ["Modeli kur", true, true]]))) return;
  const gider = await bekle(Promise.all(liste.map(({ b }) => u.istek("start_gideri", { unite_mw: Math.max(0.01, b.mw / 2), kur_tl_usd: p.fizibilite?.kur_tl_usd ?? 51.4 }))));  // iki ünite
  const kayiplar = await bekle(Promise.all(liste.map(({ d, b }) => { const g = dolumGirdisi(d, b); return g ? u.istek("gol_dolum", g).then((r) => r.net_kayip_m3s) : Array(12).fill(0); })));
  // Göllerin buharlaşma kaybı gelen sudan düşülür; alt baraja üsttekilerin kaybı da yansır
  const net = liste.map(({ b }, i) => b.akis.map((x, k) => Math.max(0, x - kayiplar.slice(0, i + 1).reduce((t, v) => t + v[k], 0))));
  const yolBoyu = ({ d, b }) => Math.round(d.santral ? Math.max(d.santral.boru_m, b.maks - d.santral.kot_m) : 1.3 * d.yukseklik_m), f = p.fizibilite ?? {}, sade = (m) => Object.fromEntries(Object.entries(m).filter(([k, x]) => x !== null && k !== "boru_kaybi_m"));
  const makineler = liste.map((x) => ({ turbin_tipi: tipSec(x.b.dusu), unite_sayisi: 2, en_az_calisma_saat: 3, en_az_durus_saat: 1, boru_boyu_m: yolBoyu(x), yerel_kayip_k: varsayilanYerelK() }));
  const borular = await bekle(Promise.all(liste.map(({ b }, i) => u.istek("boru_onerisi", {
    santral: { net_dusu_m: b.dusu, verim: 0.9, turbin_maks_m3s: b.debi, makine: makineler[i] }, rezervuar: { min_hm3: b.enAzHacim, maks_hm3: b.hacim }, akis_m3s: net[i], can_suyu_orani: 0.1, kur_tl_usd: f.kur_tl_usd ?? 51.4, birim: f.birim, ekonomi: f.ekonomi,
    ptf: p.ptf ?? null, ortalama_fiyat_tl_mwh: f.ortalama_fiyat_tl_mwh ?? (p.ptf ? null : p.fiyat_tl_mwh.reduce((a, x) => a + x, 0) / p.fiyat_tl_mwh.length) }))));
  if (JSON.stringify(harita().barajlar) !== girdi) throw new Error("Haritadaki değerler bu sırada değişti. Yeniden aktarın.");
  const n = p.fiyat_tl_mwh.length, dt = p.adim_saat, r3 = (x) => +x.toPrecision(5), seri = (akis) => aylikSeri(p, akis);
  u.degistir((q) => {
    let onceki = 0;
    q.santraller = liste.map(({ d, b }, i) => {
      const ara = net[i].map((x, k) => Math.max(0, x - (i ? net[i - 1][k] : 0))), can = net[i].map((x) => Math.min(0.1 * b.ort, 0.9 * x));
      // Kısa dönemde baraj, akışın ortalamanın altında kalan kısmını depodan karşılar; dolu depo en az 120 gün yeter
      const giris = seri(ara), T = n * dt * 0.0036, bas0 = (b.enAzHacim + b.hacim) / 2, gelen = giris.reduce((x, y) => x + y, 0) / n, ortAra = ara.reduce((x, y) => x + y, 0) / 12;
      const cekis = n * dt > 7000 ? 0 : Math.min(Math.max(0, ortAra - gelen) * T, (bas0 - b.enAzHacim) * n * dt / 2880);
      const s = {
        ad: d.ad,
        santral: { net_dusu_m: r3(b.dusu), verim: 0.9, turbin_maks_m3s: b.debi, ...(d.hat ? { iletim_kaybi_orani: +Math.min(0.5, d.hat.kayip_orani).toPrecision(3) } : {}),
          makine: { ...makineler[i], start_gideri_tl: +gider[i].tl.toPrecision(2), ...sade(borular[i].secilen.makine) } },
        rezervuar: { min_hm3: r3(b.enAzHacim), maks_hm3: r3(b.hacim), baslangic_hm3: r3(bas0), son_min_hm3: r3(bas0 - Math.max(0, cekis)) },
        giris_m3s: giris, can_suyu_m3s: seri(can),
      };
      if (i) { s.ulasim_saat = Math.round(yol[i - 1] / SU_HIZI / 3600 / dt) * dt; s.gecmis_birakilan_m3s = r3(onceki); }
      onceki = b.ort;
      return s;
    });
    q.tesisler = liste.map(({ d, b }, i) => ({
      boru_onerisi: { debi_m3s: b.debi, dusu_m: q.santraller[i].santral.net_dusu_m, boy_m: makineler[i].boru_boyu_m, cap_m: borular[i].secilen.cap_m, adet: borular[i].secilen.boru_adedi, aralik_m: borular[i].secilen.aralik_m },
      ...(q.tesisler?.[i] ? { izin: q.tesisler[i].izin } : { izin: {} }), akis_m3s: net[i].map(r3), akis_izi: { kaynak: d.akis_kaynagi === "glofas" && d.glofas ? "glofas" : d.akis.havza ? "dsi" : "turc", yagis: d.iklim?.kaynak === "elle" ? "elle" : "nasa", katsayi: d.akis_katsayisi ?? 1, akis_m3s: net[i].map(r3) },
      ...(kayiplar[i].some(Boolean) ? { gol_kaybi_m3s: kayiplar[i].map((x) => +x.toPrecision(3)) } : {}),
      ...(d.glofas?.hucre ? { glofas_hucresi: { enlem: d.glofas.hucre.enlem, boylam: d.glofas.hucre.boylam, konum: { enlem: d.enlem, boylam: d.boylam }, dayanak_m3s: d.glofas.dayanak_m3s ?? null, akis_m3s: net[i].reduce((x, y) => x + y, 0) / 12 } } : {}), seri_izi: seriIzi(q.santraller[i]), can_orani: 0.1, yagis_mm: d.iklim?.yagis_mm ?? null, ...(d.iklim ? { hava_c: d.iklim.sicaklik } : {}), konum: { enlem: d.enlem, boylam: d.boylam }, ...(d.ortalama_kot_m != null && !d.alan_eksik ? { havza_kot_m: Math.round(d.ortalama_kot_m) } : {}),
      ...(d.akis_kaynagi === "glofas" && d.glofas?.sureklilik_m3s ? { sureklilik_m3s: d.glofas.sureklilik_m3s.map((x) => x * (d.akis_katsayisi ?? 1)) } : {}),
      ...(d.glofas?.gunluk_degisim ? { gunluk_degisim: d.glofas.gunluk_degisim } : {}),
      baraj: { tip: d.kret_m && d.kret_m < 4 * d.yukseklik_m ? "beton" : "dolgu", yukseklik_m: d.yukseklik_m, tepe_boyu_m: Math.round(d.kret_m), en_az_oran: d.en_az_oran, ek_dusu_m: r3(d.dere_kotu_m - (d.santral?.kot_m ?? d.dere_kotu_m)), egri: d.egri, dere_kotu_m: d.dere_kotu_m },
      hat: d.hat ? { kv: d.hat.kv, km: r3(d.hat.uzaklik_km) } : { kv: b.mw > 40 ? 154 : 34.5, km: 10, km_tahmin: 10 },
    }));
    q.harita.aktarildi = true; delete q.taslak;
    const tl = liste.reduce((t, { d }) => t + baglanti(d), 0);
    if (q.ekonomi) q.ekonomi.yatirim_tl[0] = Math.max(0, q.ekonomi.yatirim_tl[0] - (q.harita.baglanti_tl ?? 0)) + tl;
    q.harita.baglanti_tl = tl;
  });
  u.git("genel");
  return `${liste.length} santral modele yazıldı. Değerler yaklaşıktır. Eksik ve tahmin değerler Özet ekranında.`;
}

// ---- Panel ----
let kaydirSayac;
function olcBitir() { kip = "gez"; olcum = []; panelCiz(); cizdir(); u.bildir("Ölçüm kapatıldı."); }
function panelCiz() {
  if (!panel) return;
  const d = baraj(), liste = harita().barajlar, islet = u.proje().yol === "islet";
  kap.classList.toggle("nisan", kip !== "gez"); kap.querySelector(".olc-dugme").setAttribute("aria-pressed", String(kip === "olc")); if (kip !== "olc") olcum = [];
  const kur = h("button", { class: liste.length ? null : "ana", disabled: !!mesgul, "aria-pressed": kip === "baraj", onclick: () => { kip = kip === "baraj" ? "gez" : "baraj"; panelCiz(); u.bildir(kip === "baraj" ? "Baraj kurmak için haritada bir akarsuya tıklayın." : "Hazır."); } }, kip === "baraj" ? "Vazgeç" : "Baraj kur");
  const parca = [h("div", { class: "ust" }, h("h1", {}, "Harita"), h("div", { class: "sag ust" }, !islet && kur, liste.length > 0 && h("button", { class: "ana", disabled: !!mesgul, onclick: () => mesgulken("Model hazırlanıyor", modeleAktar) }, "Modele aktar")))];
  if (mesgul) parca.push(h("p", { class: "bilgi" }, mesgul + "…"));
  else if (kip === "baraj") parca.push(h("p", { class: "bilgi" }, gorunum.zoom < 10 ? "Akarsuları görmek için yakınlaşın, sonra akarsuya tıklayın." : "Haritada akarsuyun üstüne tıklayın."));
  else if (kip === "santral") parca.push(h("p", { class: "bilgi" }, "Barajın aşağısında, akarsu üzerinde santralin yerine tıklayın."));
  if (islet && kip === "gez" && !mesgul) parca.push(h("p", { class: "not" }, "Santralinizin adını arayın veya haritadaki mor işarete tıklayın; sonra işletme modeline alın."));
  else if (!liste.length && kip === "gez") parca.push(h("p", { class: "not" }, "Bir yer arayın veya haritada gezin. Baraj kurunca yağış alanı, göl hacmi, düşü ve yaklaşık akış bulunur; sonra tek düğmeyle modele aktarılır."));
  if (liste.length > 1) parca.push(h("div", { class: "alan genis" }, h("label", { for: "h-secim" }, "Seçili baraj"), h("select", { id: "h-secim", disabled: !!mesgul, onchange: (o) => barajSec(+o.target.value) }, liste.map((x, i) => h("option", { value: i, selected: i === secili }, x.ad)))));
  if (mevcutSecili || islet) parca.push(mevcutPaneli(d));
  if (d) parca.push(...barajPaneli(d));
  if (!mevcutSecili && !islet) parca.push(mevcutPaneli(d));
  parca.push(h("p", { class: "not", style: "font-size:12.5px;margin-top:16px" }, KAYNAK));
  const yerinde = panel.scrollTop;
  panel.replaceChildren(...parca.filter(Boolean)); panel.scrollTop = yerinde;
}
const uzaklik = (e1, l1, e2, l2) => { const r = Math.PI / 180, a = Math.sin((e2 - e1) * r / 2) ** 2 + Math.cos(e1 * r) * Math.cos(e2 * r) * Math.sin((l2 - l1) * r / 2) ** 2; return 12742 * Math.asin(Math.sqrt(a)); };
const adi = (b) => b[0] ?? (b[3] === "hes" ? "Adsız HES" : "Adsız baraj");
const tanim = (b) => (b[3] === "hes" ? "HES" : "Baraj") + (b[4] ? `, ${birimli(b[4], "MW", 1)}` : "") + (b[5] ? `, ${sayi(b[5])} m yüksek` : "");
// Kayıtta yazan değerler ve uygulamanın bunlardan tahmini; kayıt başına bir kez hesaplanır
const tamamlanan = new Map();
export const bilinenler = (b, es) => ({ mw: b[4] ?? es?.[4] ?? null, baraj_m: b[5] ?? es?.[5] ?? null, alan_km2: b[6] ?? es?.[6] ?? null });
function bilgiTablosu(b) {
  const v = bilinenler(b, esi(b)), t = tamamlanan.get(b);
  if (!t && v.mw) { tamamlanan.set(b, {}); u.istek("tamamla", { yazilan: v, yeni: false, kur_tl_usd: u.proje().fizibilite?.kur_tl_usd ?? 51.4 }).then((r) => { tamamlanan.set(b, r.alanlar); panelCiz(); }).catch(() => {}); }
  const satir = ([k, ad, birim]) => { const x = v[k], y = t?.[k]?.deger; return x == null && y == null ? null : h("tr", {}, h("td", {}, ad), h("td", {}, `${sayi(x ?? y, (x ?? y) < 10 ? 1 : 0)} ${birim}`), h("td", {}, h("span", { class: `etiket ${x == null ? "tahmin" : "olcum"}` }, x == null ? "Tahmin" : "Kayıt"))); };
  const l = [["mw", "Kurulu güç", "MW"], ["baraj_m", "Baraj yüksekliği", "m"], ["alan_km2", "Göl alanı", "km²"], ["hacim_hm3", "Göl hacmi", "hm³"], ["dusu_m", "Net düşü", "m"], ["debi_m3s", "Türbin debisi", "m³/s"], ["akis_m3s", "Ortalama akış", "m³/s"]].map(satir).filter(Boolean);
  return [l.length ? h("table", {}, h("tbody", {}, l)) : h("p", { class: "not" }, "Açık kayıtta bu tesisin ölçüsü yok."), h("p", { class: "not" }, v.mw ? "Kayıt: açık haritadan. Tahmin: kayıttaki değerlerden uygulamanın hesabı; bildiğinizi modele alırken düzeltin." : "Gücü kayıtta olmadığı için kalanı tahmin edilmedi. Modele alırken gücü yazın.")];
}
// Santralin barajı veya barajın santrali ayrı kayıttır: 3 km içindeki en yakın öbür tür kayıt
const esi = (b) => mevcut.barajlar.reduce((a, x) => { if (x[3] === b[3]) return a; const m = uzaklik(b[1], b[2], x[1], x[2]) + (x[0] ? 0 : 1); return m < a[0] ? [m, x] : a; }, [3, null])[1];
const mevcutAl = () => mesgulken("Türkiye'deki barajlar indiriliyor, ilk seferde bir dakika sürebilir", async () => { mevcut = await u.istek("barajlar"); return `${sayi(mevcut.barajlar.length)} baraj ve HES haritada.`; });
function mevcutPaneli(d) {
  if (!mevcut) return h("section", { class: "kart" }, h("h2", {}, "Türkiye'deki barajlar"), h("p", { class: "not" }, "Baraj listesi bu kurulumda yok. OpenStreetMap'ten bir kez iner, sonra internetsiz açılır."), h("button", { disabled: !!mesgul, onclick: () => mevcutAl() }, "Barajları göster"));
  const merkez = d ?? gorunum, yakin = mevcut.barajlar.filter((b) => b[0]).map((b) => [uzaklik(merkez.enlem, merkez.boylam, b[1], b[2]), b]).sort((a, b) => a[0] - b[0]).slice(0, 6), kutu = h("input", { type: "checkbox", checked: katman.acik.barajlar, onchange: () => { katman.acik.barajlar = kutu.checked; zeminEski = true; cizdir(); } });
  return h("section", { class: "kart" }, h("h2", {}, "Türkiye'deki barajlar"), h("label", { class: "kutu" }, kutu, h("span", {}, h("i", { class: "baraj-isareti" }), `Haritada göster (${sayi(mevcut.barajlar.length)} kayıt)`)),
    d && yakin[0]?.[0] < 2 && h("p", { class: "bilgi" }, `${yakin[0][1][0]} yalnız ${sayi(yakin[0][0], 1)} km uzakta. Burada mevcut bir tesis olabilir.`),
    mevcutSecili && h("div", { class: "secilen" }, h("b", {}, adi(mevcutSecili)), bilgiTablosu(mevcutSecili), h("button", { class: "ana", onclick: () => u.isletmeyeAl(mevcutSecili, esi(mevcutSecili)) }, "Bu tesisi modele al")),
    h("p", { class: "not" }, d ? "Seçili baraja en yakın olanlar:" : "Harita ortasına en yakın olanlar:"),
    h("table", {}, h("tbody", {}, yakin.map(([km, b]) => h("tr", {}, h("td", { style: "white-space:normal" }, h("button", { class: "sade", onclick: () => { mevcutSecili = b; git(b[1], b[2], Math.max(12, gorunum.zoom)); panelCiz(); } }, b[0])), h("td", {}, b[4] ? `${birimli(b[4], "MW", 1)}` : b[3] === "hes" ? "HES" : "baraj"), h("td", {}, `${sayi(km)} km`))))),
    h("p", { class: "not" }, `OpenStreetMap, ${mevcut.tarih}. Gönüllülerin girdiği veridir; eksik veya eski kayıt olabilir.`));
}
function barajPaneli(d) {
  const b = boyutlar(d), satir = (ad, deger) => h("tr", {}, h("td", { style: "white-space:normal" }, ad), h("td", {}, deger)), kapali = !!mesgul;
  const ad = h("input", { id: "h-ad", value: d.ad, maxlength: 60, onchange: () => { yaz(() => { d.ad = ad.value.trim() || d.ad; }); panelCiz(); cizdir(); } });
  const deger = h("b", {}, `${d.yukseklik_m} m`), surgu = h("input", { type: "range", min: 5, max: 250, step: 1, value: d.yukseklik_m, disabled: kapali, "aria-label": "Baraj yüksekliği", oninput: () => {
    deger.textContent = `${surgu.value} m`; clearTimeout(kaydirSayac);
    kaydirSayac = setTimeout(async () => { const bekle = u.bekci(); try { await bekle(hazirla(d.enlem, d.boylam, 1)); const g = await bekle(golHesapla(+surgu.value)); yaz(() => Object.assign(d, g)); zeminEski = true; panelCiz(); cizdir(); if (uc) ucGoster(); } catch (e) { u.bildir(e.message, true); } }, 250);
  } });
  const alan = (k, ek) => u.sayiAlani({ ...ek, deger: d[k], yaz: (x) => { if (x === null) delete d[k]; else d[k] = x; setTimeout(panelCiz, 0); } });
  const parca = [
    h("section", { class: "kart" }, h("div", { class: "alan genis" }, h("label", { for: "h-ad" }, "Ad"), ad),
      h("div", { class: "ust" }, h("span", {}, "Baraj yüksekliği"), h("span", { class: "sag" }, deger)), surgu,
      alan("en_az_oran", { ad: "En az işletme seviyesi", birim: "%", carpan: 0.01, alt: 1, ust: 99, ipucu: "Baraj yüksekliğine oranı. Altındaki su türbine verilmez." }),
      h("table", {}, h("tbody", {}, satir("Dere kotu", `${sayi(d.dere_kotu_m)} m`), satir("Göl hacmi", `${birimli(b.hacim, "hm³", b.hacim < 10 ? 2 : 0)}`), satir("Kullanılan hacim", `${birimli(b.hacim - b.enAzHacim, "hm³", b.hacim < 10 ? 2 : 0)}`), satir("Göl alanı", `${sayi(d.egri.at(-1)[2], 2)} km²`), satir("Baraj tepe uzunluğu", d.kret_m ? `${sayi(d.kret_m)} m` : "vadi kapanmıyor"), satir("Yağış alanı", `${sayi(d.alan_km2, d.alan_km2 < 100 ? 1 : 0)} km²`), satir("Havza ortalama kotu", `${sayi(d.ortalama_kot_m)} m`), satir("Ortalama düşü", `${sayi(b.dusu, 1)} m`))),
      d.gol_tasti && h("p", { class: "bilgi" }, "Göl, hesaplanan alanın dışına taşıyor; hacim gerçekte daha büyüktür. Yüksekliği azaltın."),
      !d.kret_m && h("p", { class: "bilgi" }, "Bu yükseklikte vadinin iki yanı 3 km içinde kapanmıyor. Yüksekliği azaltın veya daha dar bir yer seçin."),
      d.yatak_gizli && h("p", { class: "bilgi" }, "Yükseklik verisi bu boğazda akarsu yatağını göstermiyor. Baraj tepe uzunluğu ve göl hacmi güvenilir değil; barajı 1-2 km yukarı veya aşağı kaydırın."),
      d.alan_eksik && h("p", { class: "bilgi" }, "Yağış alanı hesaplanan en geniş alanın dışına taşıyor; gerçek alan daha büyüktür."),
      h("div", { class: "ust", style: "margin-top:10px" }, h("button", { disabled: kapali, onclick: () => ucGoster(true) }, "3B göster"),
        h("button", { disabled: kapali, onclick: () => { kip = "santral"; panelCiz(); u.bildir("Santralin yeri için barajın aşağısında akarsuya tıklayın."); } }, "Santral yerini seç"),
        d.santral && h("button", { class: "sade", onclick: () => { yaz(() => { d.santral = null; }); panelCiz(); cizdir(); } }, "Santrali baraj dibine al"),
        h("button", { class: "sade", disabled: kapali, onclick: () => { yaz((p) => p.barajlar.splice(secili, 1)); secili = Math.max(0, secili - 1); gecici = {}; zeminEski = true; ucKapat(); panelCiz(); cizdir(); } }, "Barajı sil")),
      d.santral ? h("p", { class: "not" }, `Santral ${sayi(d.santral.akarsu_m)} m aşağıda, ${sayi(d.santral.kot_m)} m kotunda. Boru kuş uçuşu ${sayi(d.santral.boru_m)} m alındı.`) : h("p", { class: "not" }, "Santral baraj dibinde sayılıyor.")),
    h("section", { class: "kart" }, h("h2", {}, "Yağış ve akış"),
      h("div", { class: "ust" }, h("button", { class: d.akis ? null : "ana", disabled: kapali, onclick: iklimAl }, d.iklim ? "Yağışı yeniden al" : "Yağıştan akışı tahmin et"),
        !d.iklim && h("button", { onclick: u.dene(async () => { yaz(() => { d.iklim = { yagis_mm: Array(12).fill(50), sicaklik: [0, 1, 5, 10, 14, 18, 22, 22, 17, 12, 6, 2], kot_m: d.ortalama_kot_m, kaynak: "elle", hucre: false }; }); await akisHesapla(d); panelCiz(); }) }, "Yağışı kendim yazarım")),
      ...(d.akis ? akisBolumu(d, b) : [h("p", { class: "not" }, "İnternetten uzun yıllar ortalaması alınır veya aylık yağışı siz yazarsınız.")])),
  ];
  parca.splice(1, 0, golKarti(u, d, b, { kapali, araDeger, yaz, yenile: panelCiz, ciz: (kot) => golSeviyesi(d, kot) }));
  if (d.akis) parca.push(h("section", { class: "kart" }, h("h2", {}, "Türbin büyüklüğü"),
    h("p", { class: "not" }, "Türbinden aynı anda en çok geçebilecek su. Büyürse güç artar ama yatırım da artar."),
    u.sayiAlani({ ad: "Türbin debisi", birim: "m³/s", alt: 0.001, bos: true, deger: b.debi, yaz: (x) => { if (x === null) delete d.turbin_debisi_m3s; else d.turbin_debisi_m3s = x; setTimeout(panelCiz, 0); } }),
    h("p", { class: "not" }, `Başlangıç değeri ortalama akışın 1,5 katıdır. Bu debiyle yaklaşık ${birimli(b.mw, "MW", b.mw < 1 ? 3 : 1)}.`), b.mw < 0.1 && h("p", { class: "bilgi" }, "Bu dere bir HES için çok küçük. Aşağıda, daha kalın çizilen bir akarsuyu deneyin veya düşüyü artırmak için santrali daha aşağıya koyun.")),
  h("section", { class: "kart" }, h("h2", {}, "Şebekeye bağlantı"),
    h("p", { class: "not" }, "Üretilen elektrik en yakın iletim hattına ulaştırılır. Hat uzadıkça hem yolda kaybolan elektrik hem yatırım artar. Bilmiyorsanız atlayın; 10 km varsayılır."),
    h("div", { class: "ust" }, h("button", { disabled: kapali, onclick: hatBul }, "En yakın iletim hattını bul"),
      !d.hat && h("button", { onclick: () => { const kv = b.mw > 40 ? 154 : 34.5; yaz(() => { d.hat = { kv, uzaklik_km: 10, kayip_orani: hatKaybi(b.mw, 10, kv), elle: true }; }); panelCiz(); } }, "Uzaklığı kendim yazarım")),
    ...(d.hat?.elle ? [["uzaklik_km", "Hatta uzaklık", "km", 0], ["kv", "Hat gerilimi", "kV", 1]].map(([k, ad, birim, alt]) => u.sayiAlani({ ad, birim, alt, deger: d.hat[k], yaz: (x) => { d.hat[k] = x; d.hat.kayip_orani = hatKaybi(b.mw, d.hat.uzaklik_km, d.hat.kv); setTimeout(panelCiz, 0); } })) : []),
    d.hat?.elle && h("p", { class: "not" }, `Tam güçte kayıp yaklaşık %${sayi(100 * d.hat.kayip_orani, 2)}.`),
    d.hatlar && h("table", {}, h("thead", {}, h("tr", {}, ["Gerilim", "Uzaklık", "Kayıp"].map((x) => h("th", {}, x)))), h("tbody", {}, d.hatlar.slice(0, 5).map((x) => h("tr", { class: d.hat?.kv === x.kv ? "secili" : null }, h("td", {}, h("button", { class: "sade", onclick: () => { yaz(() => { d.hat = x; }); panelCiz(); cizdir(); } }, `${sayi(x.kv, x.kv % 1 ? 1 : 0)} kV`)), h("td", {}, `${sayi(x.uzaklik_km, 1)} km`), h("td", {}, `%${sayi(100 * x.kayip_orani, 2)}`))))),
    d.hat && u.sayiAlani({ ad: "Hat birim maliyeti", birim: "mn TL/km", carpan: 1e6, alt: 0, bos: true, deger: harita().hat_tl_km, ipucu: "Güncel birim fiyatı siz yazın. Bütün barajlar için aynıdır ve modele aktarınca yatırıma eklenir.", yaz: (x) => { if (x === null) delete harita().hat_tl_km; else harita().hat_tl_km = x; setTimeout(panelCiz, 0); } }),
    d.hat && harita().hat_tl_km > 0 && h("p", { class: "not" }, `Bağlantı maliyeti yaklaşık ${birimli(baglanti(d) / 1e6, "milyon TL", 1)}.`),
    h("p", { class: "not" }, "PTF ülkenin her yerinde aynıdır; konum geliri iletim kaybı ve bağlantı maliyetiyle etkiler. Uzaklık kuş uçuşudur, bağlantı izni ve hat kapasitesi bilinmez.")));
  return parca;
}
function akisBolumu(d, b) {
  const { iklim: i, akis: a } = d, hucre = (dizi, k, eksi) => { const e = h("input", { value: String(+dizi[k].toFixed(1)).replace(".", ","), "aria-label": `${AYLAR[k]} ${eksi ? "sıcaklık" : "yağış"}`, onchange: u.dene(async () => { const x = u.sayiOku(e.value); if (Number.isNaN(x) || (!eksi && x < 0)) { const uyari = sayiUyarisi(e.value, "Geçerli bir sayı yazın."); panelCiz(); throw new Error("Değer değişmedi. " + uyari); } yaz(() => { dizi[k] = x; i.kaynak = "elle"; }); await akisHesapla(d); await glofasDenetle(d); panelCiz(); }) }); return h("td", {}, e); };
  const kat = d.akis_katsayisi ?? 1, alt = kat * a.ortalama_m3s * (a.alt_kat ?? 0.6), ust = kat * a.ortalama_m3s * (a.ust_kat ?? 1.4), oran = d.glofas ? d.glofas.ortalama_m3s / a.ortalama_m3s : null, enCok = Math.max(...b.akis);
  const sec = h("select", { id: "h-kaynak", onchange: () => { yaz(() => { d.akis_kaynagi = sec.value; }); panelCiz(); } }, h("option", { value: "yagis" }, a.havza ? "DSİ havza akışından" : "Yağıştan tahmin"), h("option", { value: "glofas", selected: d.akis_kaynagi === "glofas" }, "GloFAS modeli"));
  return [
    h("div", { class: "olculer" }, h("div", {}, h("span", {}, "Ortalama akış"), h("b", {}, debiYaz(b.ort)), ` ${birimi("m³/s")}`), h("div", {}, h("span", {}, d.akis_kaynagi === "glofas" && d.glofas ? `${a.havza ? "DSİ" : "Turc"} hesabının aralığı` : "Olabileceği aralık"), h("b", {}, `${debiYaz(alt)}-${debiYaz(ust)}`), ` ${birimi("m³/s")}`)),
    a.havza ? h("p", { class: "not" }, `Yağış alanı ${sayi(d.alan_km2, d.alan_km2 < 100 ? 1 : 0)} km² x yılda ${sayi(a.akis_mm)} mm akış. DSİ'nin yayımladığı havza ortalamalarından buraya ${sayi(a.havza.havza_mm)} mm düşüyor (en yakını ${a.havza.havza}); yağış ve sıcaklığa göre ${sayi(a.havza.yerel_kat, 2)} ile çarpıldı.${a.havza.kot_kat && a.havza.hucre_yagisi ? ` Yağış alanı, yağışın alındığı 50 km'lik hücrelerden ${sayi(Math.abs(a.havza.kot_farki_m))} m ${a.havza.kot_farki_m >= 0 ? "yüksek" : "alçak"}; bunun için ${sayi(a.havza.kot_kat, 2)} ile çarpıldı.` : ""}${a.havza.ic_oran < 1 ? ` Alanın %${sayi(100 * (1 - a.havza.ic_oran))} kadarı Türkiye dışında; orası için DSİ değeri olmadığından yalnız yağıştan hesap kullanıldı.` : ""} Yalnız yağıştan hesap ${sayi(a.turc_mm)} mm verirdi. Aylara dağılım yağış ve kardan (${i.kaynak}).`) : h("p", { class: "not" }, `Yıllık yağış ${sayi(a.yagis_mm)} mm, bunun %${sayi(100 * a.akis_orani)} kadarı akışa geçiyor. Kaynak: ${i.kaynak}.`),
    a.havza && !a.havza.kot_kat && h("p", { class: "not", id: "eski-akis" }, "Bu kayıt eski yöntemle, yalnız barajın olduğu nokta için hesaplandı. Bütün yağış alanıyla hesaplamak için haritada barajı yeniden kurun."),
    i.kaynak === "elle" && a.havza?.kot_kat && (() => {
      const kutu = h("input", { type: "checkbox", id: "h-hucre", checked: hucreMi(i), disabled: !!mesgul, onchange: u.dene(async () => { yaz(() => { i.hucre = kutu.checked; }); await akisHesapla(d); await glofasDenetle(d); panelCiz(); }) });
      return h("label", { class: "kutu" }, kutu, h("span", {}, `Yazdığım yağış 50 km'lik hücre verisidir (NASA gibi). İşaretliyken ${sayi(Math.abs(a.havza.kot_farki_m))} m'lik yükseklik farkı için akış düzeltilir; yağış alanının kendi ölçümünü yazdıysanız işareti kaldırın.`));
    })(),
    a.yagistan_cok && h("p", { class: "bilgi" }, `Hesaplanan akış (${sayi(a.akis_mm)} mm) yıllık yağıştan (${sayi(a.yagis_mm)} mm) çok. Ya yağış düşük, ya da dere dışarıdan besleniyor. Yağışı denetleyin veya akışı elle yazın.`),
    h("p", { class: "not" }, "Ölçülmüş akım varsa her zaman onu kullanın. Büyük kaynakların beslediği kireçtaşı vadilerinde (Toroslar, Munzur) gerçek akış bu aralığın çok üstünde olabilir."),
    d.glofas && h("p", { class: oran > 3 || oran < 1 / 3 ? "bilgi" : "not" }, `Karşılaştırma: GloFAS modeli ${birimli(d.glofas.ortalama_m3s, "m³/s", 2)} veriyor (${d.glofas.yillar}).${d.glofas.hucre?.tasindi ? " Çevredeki dokuz hücreden, debisi bu hesaba en yakın komşu seçildi; aynı akarsu olduğu kesin değildir ve yakınlık kısmen bu seçimden gelir." : ""}` + (oran > 3 || oran < 1 / 3 ? " İkisi çok farklı; 5 km'lik hücre başka bir akarsuya denk gelmiş olabilir." : "")),
    d.glofas_hata && h("p", { class: "not" }, d.glofas_hata),
    d.glofas && h("div", { class: "alan genis" }, h("label", { for: "h-kaynak" }, "Kullanılacak akış"), sec),
    u.sayiAlani({ ad: "Akış düzeltmesi", birim: "%", carpan: 0.01, alt: 1, ust: 1000, deger: d.akis_katsayisi ?? 1, ipucu: "Komşu bir ölçüm istasyonuna göre akışı artırın veya azaltın.", yaz: (x) => { d.akis_katsayisi = x; setTimeout(panelCiz, 0); } }),
    h("div", { class: "tablo veri aylar" }, h("table", {}, h("thead", {}, h("tr", {}, ["Ay", "Yağış mm", "Sıcaklık °C", "Akış m³/s"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, AYLAR.map((ay, k) => h("tr", {}, h("td", {}, ay), hucre(i.yagis_mm, k, false), hucre(i.sicaklik, k, true), h("td", { class: "cubuk", style: `background:linear-gradient(90deg,#cfe4ec ${100 * b.akis[k] / (enCok || 1)}%,transparent 0)` }, olcuDeger(b.akis[k], "m³/s", enCok < 0.5 ? 3 : enCok < 10 ? 2 : 1))))))),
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
  const kutu = h("div", { class: "uc" }, h("button", { class: "uc-kapat", onclick: ucKapat }, "Haritaya dön")), ag = gecici.golAg;
  kap.append(kutu);
  try {
    uc = ucBoyut(kutu, { ag, gol: { ...gecici.gol, eksen: gecici.gol.golEkseni }, baraj: [gecici.gol.x, gecici.gol.y], dere: d.dere_kotu_m, seviye: d.dere_kotu_m + d.yukseklik_m, santral: d.santral && [...agPiksel(ag, d.santral.enlem, d.santral.boylam), d.santral.kot_m], hucre: pikselBoyu(d.enlem, ag.zoom), dolgu: !(d.kret_m && d.kret_m < 4 * d.yukseklik_m), aci });
  } catch (e) { ucKapat(); u.bildir(e.message, true); }
}

// ---- Ekran ----
const sade = (s) => s.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i");
function arama() {
  const sonuc = h("div", { class: "arama-sonuc" }), kutu = h("input", { type: "search", placeholder: "İl, ilçe, köy veya baraj ara", "aria-label": "Yer ara", autocomplete: "off" });
  const bul = () => { const q = sade(kutu.value.trim()); return q.length < 2 || !temel ? [] : [...temel.iller.map((i) => [...i, "il"]), ...temel.yerler].filter(([a]) => sade(a).startsWith(q)).slice(0, 6).concat((mevcut?.barajlar ?? []).filter(([a]) => a && sade(a).includes(q)).slice(0, 6).map((b) => [b[0], b[1], b[2], b[3] === "hes" ? "HES" : "baraj", b])); };
  const sec = ([ad, e, l, il, b]) => { kutu.value = ad; sonuc.replaceChildren(); if (b) { mevcutSecili = b; katman.acik.barajlar = true; } git(e, l, il === "il" ? 9 : 12); if (b) panelCiz(); };
  kutu.addEventListener("input", () => sonuc.replaceChildren(...bul().map((s) => h("button", { onclick: () => sec(s) }, s[0], h("small", {}, " " + s[3])))));
  kutu.addEventListener("keydown", (o) => { if (o.key === "Enter") { const s = bul()[0]; if (s) sec(s); } if (o.key === "Escape") sonuc.replaceChildren(); });
  return h("div", { class: "arama" }, kutu, sonuc);
}
let acikProje = null;
export function haritaEkrani(uygulama) {
  u = uygulama;
  if (acikProje !== u.projeNo) { acikProje = u.projeNo; ucKapat(); gecici = {}; zeminEski = true; secili = 0; kip = "gez"; const d = baraj(); if (d) Object.assign(gorunum, { enlem: d.enlem, boylam: d.boylam, zoom: 12 }); }
  secili = Math.min(secili, Math.max(0, harita().barajlar.length - 1));
  if (!mevcut) u.istek("barajlar", { kayitli: true }).then((m) => { if (m) { mevcut = m; zeminEski = true; panelCiz(); cizdir(); } }).catch(() => {});
  if (!su) fetch("akarsular.json").then((r) => r.json()).then((v) => { if (v) { su = suHazirla(v); zeminEski = true; cizdir(); } }).catch(() => {});
  if (!temel) fetch("turkiye.json").then((r) => r.json()).then((t) => { temel = t; zeminEski = true; cizdir(); });
  if (!kap) {
    tuval = h("canvas", { tabindex: 0, role: "application", "aria-label": "Harita. Ok tuşlarıyla gezin, artı ve eksi ile yakınlaşın." });
    const konum = h("div", { class: "konum" });
    let bas = null, oynadi = false, teker = 0, tekerZamani = 0;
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
      if (kip === "olc") { olcum.push([e, l]); return cizdir(); }
      const i = harita().barajlar.findIndex((d) => { const [x, y] = ekran(d.enlem, d.boylam); return Math.abs(x - o.offsetX) < 12 && o.offsetY > y - 22 && o.offsetY < y + 5; });
      if (i >= 0) return barajSec(i);
      if (!mevcut || !katman.acik.barajlar) return;
      const [, b] = mevcut.barajlar.reduce((a, x) => { const [px, py] = ekran(x[1], x[2]), m = Math.hypot(px - o.offsetX, py - o.offsetY) + (x[0] ? 0 : gorunum.zoom < 10 ? 99 : 3); return m < a[0] ? [m, x] : a; }, [12, null]);
      if (b) { mevcutSecili = b; panelCiz(); u.bildir(`${adi(b)}: ${tanim(b)}`); }
    });
    tuval.addEventListener("pointercancel", () => { bas = null; });
    tuval.addEventListener("wheel", (o) => {  // dokunmatik yüzey çok sayıda küçük olay yollar; toplanıp basamak basamak yakınlaşılır
      o.preventDefault(); const simdi = performance.now(), adim = o.deltaMode ? 40 * o.deltaY : o.deltaY;
      if (simdi - tekerZamani > 250 || adim * teker < 0) teker = 0;
      teker += adim; tekerZamani = simdi;
      if (Math.abs(teker) >= 60) { yakinlas(teker < 0 ? 1 : -1, o.offsetX, o.offsetY); teker = 0; }
    }, { passive: false });
    tuval.addEventListener("keydown", (o) => {
      if (o.key === "Escape" && kip === "olc") return olcBitir();
      const d = { ArrowLeft: [-80, 0], ArrowRight: [80, 0], ArrowUp: [0, -80], ArrowDown: [0, 80] }[o.key];
      if (d) { o.preventDefault(); git(...yer(tuval.clientWidth / 2 + d[0], tuval.clientHeight / 2 + d[1]), gorunum.zoom); } else if (o.key === "+") yakinlas(1); else if (o.key === "-") yakinlas(-1);
    });
    kap = h("div", { class: "harita-kap" }, tuval, arama(), ...katman.katmanDugmesi(() => { zeminEski = true; cizdir(); panelCiz(); }), h("button", { class: "olc-dugme", title: "Haritada uzaklık ölç", onclick: () => { if (kip === "olc") return olcBitir(); kip = "olc"; olcum = []; panelCiz(); u.bildir("Noktalara sırayla basın; toplam uzaklık haritada yazar. Bitirmek için Escape."); } }, "Ölç"), h("div", { class: "yakinlik" }, h("button", { "aria-label": "Yakınlaş", onclick: () => yakinlas(1) }, "+"), h("button", { "aria-label": "Uzaklaş", onclick: () => yakinlas(-1) }, "−")), konum);
    panel = h("div", { class: "harita-panel" });
    new ResizeObserver(cizdir).observe(kap);
  }
  panelCiz(); setTimeout(() => { cizdir(); nehirleriIste(); if (baraj() && !hazir()) barajSec(secili); }, 0);
  return [h("div", { class: "harita" }, kap, panel)];
}
