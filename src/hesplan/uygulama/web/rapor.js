// Rapor: seçilen ekranlar çizilir, içindeki değerler, tablolar ve grafikler kapaklı PDF'e veya Excel'e yazılır.
// Rapordaki sayı ekrandakinin aynısıdır; ayrı bir hesap yapılmaz. Kurallar: docs/kararlar/0048-belge-veri-ve-grafik.md
import { EKRANLAR } from "./baslangic.js";
import { guc, sonFizibilite } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { pngVerisi, svgMetni, tabloOku } from "./grafikarac.js";
import { birimIkili } from "./olcu.js";

let u, ekranCiz, htmlRapor, hazirlayan = "";
export function bagla(uygulama, cizici, eskiRapor) { u = uygulama; ekranCiz = cizici; htmlRapor = eskiRapor; }
const temiz = (el) => (el.innerText ?? el.textContent).replace(/\s+/g, " ").trim();
const gorunur = (el) => el.checkVisibility?.({ visibilityProperty: true }) ?? true;

const ISARET = { "✓": "Uygun: ", "✕": "Uygun değil: ", "!": "Dikkat: " }, isaretsiz = (m) => ISARET[m[0]] ? ISARET[m[0]] + m.slice(1).trim() : m;

// ---- Ekrandan içerik toplama ----
export async function topla(kok, cizilen = new Set()) {
  const parcalar = [], resimler = [], ekle = (p) => { parcalar.push(p); return p; };
  const deger = (r) => { const son = parcalar.at(-1); if (son?.tur === "degerler") son.satirlar.push(r); else ekle({ tur: "degerler", satirlar: [r] }); };
  const yeniMi = (svg) => { const m = svg.innerHTML; if (cizilen.has(m)) return false; cizilen.add(m); return true; };  // aynı çizim rapora bir kez girer
  const ortak = (a, b) => { let n = 0; while (n < a.length && a[n] === b[n]) n++; return n; };
  function gez(el) {
    if (el.nodeType !== 1 || !gorunur(el) || el.matches("button, .adim-cubugu, .tablo-arac, .oneri-serit, [data-raporsuz], .takvim, .damga, .grafik > .baslik, svg:not([viewBox]), input[type=file], script, dialog, h1")) return;
    if (el.matches(".grafik") && el.veri) {
      const svg = el.querySelector("svg"), v = el.veri;
      if (!yeniMi(svg)) return;
      const p = ekle({ tur: "resim", ad: v.baslik, tablo: v.tablo ? { ...v.tablo(), tip: v.tip, birim: v.birim } : null });
      const x = svgMetni(svg, v); resimler.push(pngVerisi(x).then((veri) => Object.assign(p, { veri, en: x.en, boy: x.boy, adli: true })));
      const n = el.querySelector(":scope > .not"); if (n) ekle({ tur: "not", metin: temiz(n) });
      return;
    }
    if (el.matches("svg[viewBox]")) {
      if (el.getBoundingClientRect().width < 60 || !yeniMi(el)) return;  // simge
      const ad = el.getAttribute("aria-label") ?? "", once = parcalar.at(-1);  // başlık zaten yazıldıysa resimde yinelenmez
      const adli = once?.tur === "baslik" && ortak(once.metin, ad) >= 8, p = ekle({ tur: "resim", ad }), x = svgMetni(el);
      return void resimler.push(pngVerisi(x).then((veri) => Object.assign(p, { veri, en: x.en, boy: x.boy, adli })));
    }
    if (el.matches("canvas")) return;
    if (el.matches("table")) { const t = tabloOku(el); if (t.satirlar.length) ekle({ tur: "tablo", baslik: t.baslik.some(Boolean) ? t.baslik : null, satirlar: t.satirlar }); return; }
    if (el.matches("h2, h3, summary")) { const m = temiz(el); if (m) ekle({ tur: "baslik", metin: m }); return; }
    if (el.matches(".alan")) {
      const g = el.querySelector("input, select, textarea"), ad = el.querySelector("label");
      if (!g || !ad) return;
      const x = g.tagName === "SELECT" ? g.selectedOptions[0]?.text ?? "" : g.type === "checkbox" ? (g.checked ? "Evet" : "Hayır") : g.value;
      return deger([temiz(ad), x === "" ? "yazılmadı" : x, el.querySelector(".birim") ? temiz(el.querySelector(".birim")) : ""]);
    }
    if (el.matches(".aylik")) return void ekle({ tur: "tablo", baslik: ["Ay", "Değer"], satirlar: [...el.querySelectorAll("label")].map((l) => [temiz(l), l.querySelector("input").value]) });
    if (el.matches("label.kutu")) { const g = el.querySelector("input"); return deger([temiz(el), g.checked ? "Evet" : "Hayır", ""]); }
    if (el.matches(".izin")) return deger([temiz(el.querySelector("b")), el.querySelector("select")?.selectedOptions[0]?.text ?? "", temiz(el.querySelector("small"))]);
    if (el.matches(".kpi > div")) { const b = el.querySelector("b"), birim = b.querySelector("small"), alt = el.querySelector("em"), m = temiz(b); return deger([temiz(el.querySelector("span")), birim ? m.slice(0, m.length - temiz(birim).length).trim() : m, [birim && temiz(birim), alt && temiz(alt)].filter(Boolean).join(". ")]); }
    if (el.matches(".olculer > div")) { const b = el.querySelector("b"), ad = el.querySelector("span"); if (b && ad) { const birim = temiz(el).replace(temiz(ad), "").replace(temiz(b), "").trim(); return deger([temiz(ad), temiz(b), birim]); } }
    if (el.matches("p, li, dt, dd, label")) { const m = temiz(el); if (m) ekle({ tur: el.matches(".bilgi") ? "uyari" : el.matches(".not") ? "not" : "metin", metin: el.matches("li") ? `- ${isaretsiz(m)}` : m }); return; }
    if (![...el.children].length || [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim().length > 1)) { const m = temiz(el); if (m) ekle({ tur: "metin", metin: m }); return; }
    for (const c of el.children) gez(c);
  }
  for (const c of [...kok.children]) gez(c);
  await Promise.all(resimler);
  // Arkasından içerik gelmeyen başlık yazılmaz
  return parcalar.filter((p, i) => p.tur !== "baslik" || (parcalar[i + 1] && parcalar[i + 1].tur !== "baslik"));
}
// Ekranın geç gelen parçaları durulana kadar bekler
async function durul(kok, enCok = 25000) {
  const son = Date.now() + enCok;
  let degisti = Date.now();
  const g = new MutationObserver(() => { degisti = Date.now(); });
  g.observe(kok, { childList: true, subtree: true, characterData: true });
  while (Date.now() < son && (Date.now() - degisti < 350 || u.surenVar())) await new Promise((t) => setTimeout(t, 60));
  g.disconnect();
}

// ---- Bölüm seçimi ----
const GRUPLAR = [
  ["Tesis", ["genel", "temel", "ag", "baraj", "kotlar", "govde", "suyolu", "turbin", "turbinsecim", "sebeke"]],
  ["Su", ["hidroloji", "yagmur", "mevsim", "taskin"]],
  ["Piyasa ve üretim", ["ptf", "takvim", "optimizasyon", "fiyatriski", "grafikler", "gunici", "sudegeri"]],
  ["Yatırım", ["fizibilite", "tasarim", "finans", "ekonomi", "izin"]],
  ["Karşılaştırma", ["kiyas", "tarama", "kosular"]],
];
function onerilen() {
  const s = new Set(["genel", "baraj", "suyolu", "turbin", "hidroloji"]);
  if (u.sonPlan()) { s.add("takvim"); s.add("grafikler"); }
  if (sonFizibilite(u.secili())) { s.add("fizibilite"); s.add("izin"); }
  if (u.proje().calismalar.length > 1) s.add("kiyas");
  return s;
}
let sonSecim = null;
export async function raporAc() {
  if (u.proje().taslak) return u.git("genel");
  const secili = sonSecim ?? onerilen(), kutular = new Map(), kapali = (e) => (e === "kiyas" && u.proje().calismalar.length < 2) || (e === "grafikler" && !u.sonPlan());
  const kutu = (e) => { const el = h("input", { type: "checkbox", checked: secili.has(e) && !kapali(e), disabled: kapali(e) }); kutular.set(e, el); return h("label", { class: "kutu" }, el, h("span", {}, EKRANLAR[e])); };
  const pdf = h("input", { type: "checkbox", checked: true }), xlsx = h("input", { type: "checkbox", checked: true }), kisi = h("input", { id: "r-kisi", value: hazirlayan, maxlength: 80 }), alt = h("input", { id: "r-alt", maxlength: 120, value: u.calismaTuru?.() === "kur" ? "Ön fizibilite raporu" : "Üretim planlama raporu" });
  const secim = await u.soru("Rapor hazırla", [
    h("div", { class: "rapor-ust" }, h("div", { class: "alan genis" }, h("label", { for: "r-alt" }, "Alt başlık"), alt), h("div", { class: "alan genis" }, h("label", { for: "r-kisi" }, "Hazırlayan (isteğe bağlı)"), kisi),
      h("div", { class: "ust" }, h("label", { class: "kutu" }, pdf, h("span", {}, "PDF")), h("label", { class: "kutu" }, xlsx, h("span", {}, "Excel")))),
    h("div", { class: "rapor-bolumler" }, GRUPLAR.map(([ad, l]) => h("fieldset", {}, h("legend", {}, ad), l.filter((e) => EKRANLAR[e]).map(kutu))))],
    [["Vazgeç", null], ["Yalnız saatlik model raporu", "html"], ["Raporu yaz", () => ({ ekranlar: [...kutular].filter(([, el]) => el.checked).map(([e]) => e), bicimler: [pdf.checked && "pdf", xlsx.checked && "xlsx"].filter(Boolean), alt: alt.value.trim(), kisi: kisi.value.trim() }), true]]);
  if (secim === "html") return htmlRapor();
  if (!secim) return;
  if (!secim.ekranlar.length || !secim.bicimler.length) throw new Error("Rapor yazılmadı: en az bir bölüm ve bir dosya biçimi seçin.");
  sonSecim = new Set(secim.ekranlar); hazirlayan = secim.kisi;
  await yaz(secim);
}
async function yaz({ ekranlar, bicimler, alt, kisi }) {
  const hal = u.baglamNo;  // sayaç hep artar: başka santrale geçip geri dönmek de görülür
  const p = u.proje(), basta = hal(), kap = h("div", { class: "rapor-kap", "aria-hidden": "true", inert: true }), bolumler = [], cizilen = new Set();
  document.body.append(kap);
  try {
    for (const [k, e] of ekranlar.entries()) {
      u.durumYaz(`Rapor hazırlanıyor: ${EKRANLAR[e]} (${k + 1} / ${ekranlar.length})`);
      kap.replaceChildren(...(await ekranCiz(e)).flat().filter(Boolean));
      await durul(kap);
      const parcalar = await topla(kap, cizilen);
      if (basta !== hal()) throw new Error("Rapor yazılmadı: hazırlanırken santral, senaryo veya bir girdi değişti. Yeniden deneyin.");
      if (parcalar.length) bolumler.push({ ad: EKRANLAR[e], parcalar });
    }
  } finally { kap.remove(); }
  const s = p.santraller[u.secili()], m = u.acilis().motor, plan = u.sonPlan(), f = sonFizibilite(u.secili()), senaryo = p.senaryolar.find((x) => x.id === p.senaryo), l = u.veriKaynaklari?.() ?? [];
  const ozet = [["Kurulu güç", ...birimIkili(guc(s), "MW", 1)], ["Net düşü", sayi(s.santral.net_dusu_m, 1), "m"], ["Türbin debisi", ...birimIkili(s.santral.turbin_maks_m3s, "m³/s", 1)]];
  if (plan) ozet.push([`Plan üretimi, ${plan.gunler.length} gün`, sayi(plan.sonuc.ozet.enerji_mwh), "MWh"], [`Plan geliri, ${plan.gunler.length} gün`, ...birimIkili(plan.sonuc.ozet.gelir_tl / 1e6, "milyon TL", 2)]);
  if (f) ozet.push(["Yıllık üretim", sayi(f.enerji_mwh / 1000, 1), "GWh"], ["Yatırım", ...birimIkili(f.yatirim_tl / 1e6, "milyon TL")], ["Net bugünkü değer", ...birimIkili(f.ekonomi.npv_tl / 1e6, "milyon TL")]);
  const kunye = [["Senaryo", senaryo.ad], ["Santral", s.ad], ["Hesap motoru", `${m.surum}, parmak izi ${m.parmak_izi}`], ["Çözücü", m.cozucu], ...l.map(([, ad, aciklama]) => [ad, aciklama])];
  const belge = { baslik: p.ad, alt_baslik: alt, hazirlayan: kisi, tarih: new Date().toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" }), kunye, ozet, bolumler };
  u.durumYaz("Rapor dosyaya yazılıyor");
  const r = await u.istek("belge", { belge, bicimler, proje_adi: p.ad, ad: "Rapor", senaryo: p.senaryolar.length > 1 ? senaryo.ad : null, goster: true });
  u.bildir(`Rapor yazıldı: ${r.dosyalar.join(", ")}`);
}
