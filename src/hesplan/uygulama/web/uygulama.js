import { birikim, h, s as s$, sayi, sema, tornado, zamanGrafikleri } from "./grafik.js";
import * as baslangic from "./baslangic.js";
import * as ekranlar from "./ekranlar.js";
import { haritaEkrani } from "./harita.js";
import { ikon } from "./ikon.js";
import { kesit } from "./kesit.js";
import { neden } from "./neden.js";
import * as takvim from "./takvim.js";
import * as taskin from "./taskin.js";

const $ = (secici) => document.querySelector(secici);
const ANAHTAR = new URLSearchParams(location.search).get("a");
const MODEL = ["ad", "baslangic", "adim_saat", "fiyat_tl_mwh", "santraller"];
const MAVI = "#1a78a0", TURUNCU = "#c2510c", KOYU = "#10262e", MN = 1e6;
const SAYFA = 48;

let proje, acilis;
let gorunum = "genel", secili = 0, calisma = null, kiyas = null, saat = 0, veriSayfasi = 0;
let projeNo = 0, kayitli = "", kayitliAd = null, hesapliyor = false;
const gecmis = [], hataliAlanlar = new Map();

async function istek(islem, veri = {}) {
  let yanit;
  try {
    yanit = await fetch("/api/" + islem, { method: "POST", headers: { "X-Anahtar": ANAHTAR }, body: JSON.stringify(veri) });
  } catch { throw new Error("Uygulamayla bağlantı koptu. Pencereyi kapatıp yeniden açın."); }
  const sonuc = await yanit.json();
  if (!yanit.ok) throw new Error(sonuc.hata);
  return sonuc;
}
function bildir(metin, hata = false) { const f = $("footer"); f.textContent = metin; f.classList.toggle("hata", hata); }
const dene = (is) => async (...a) => { try { await is(...a); } catch (e) { bildir(e.message, true); } };
const modelMetni = (p) => JSON.stringify(MODEL.slice(1).map((k) => p[k]));  // proje adı sonucu değiştirmez
const seciliCalisma = () => proje.calismalar.find((c) => c.id === calisma);
const guncelMi = (c) => c && modelMetni(c.model) === modelMetni(proje);

// "1.234,5" ve "1234.5" okunur. Tek noktadan sonra tam üç basamak varsa nokta binlik ayırıcıdır.
export function sayiOku(metin) {
  let m = String(metin).trim().replace(/\s/g, "").replace("−", "-");
  if (m.includes(",")) m = m.replace(/\./g, "").replace(",", ".");
  else if (/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(m)) m = m.replace(/\./g, "");
  return /^-?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?$/i.test(m) ? Number(m) : NaN;
}
const sayiYaz = (x) => x == null ? "" : String(+x.toPrecision(12)).replace(".", ",");

// ---- Değişiklik, geri alma, otomatik kayıt ----
let otomatikSayac;
function degistir(is) {
  gecmis.push(JSON.stringify({ ...proje, calismalar: undefined }));
  if (gecmis.length > 40) gecmis.shift();
  is(proje);
  degisti();
}
function degisti() {
  clearTimeout(otomatikSayac);
  otomatikSayac = setTimeout(dene(() => istek("otomatik", { proje })), 1200);
  document.title = proje.ad + " - HES Planlayıcı";
  $("[data-is=geri]").disabled = !gecmis.length;
  durumYaz();
}
function geriAl() {
  if (!gecmis.length) return;
  proje = { ...JSON.parse(gecmis.pop()), calismalar: proje.calismalar };
  secili = Math.min(secili, proje.santraller.length - 1);
  ciz(); degisti();
}
function durumYaz() {
  if (hesapliyor) return;
  $("#calistir").disabled = hataliAlanlar.size > 0;
  if (hataliAlanlar.size) return bildir("Kırmızı kutulardaki değerleri düzeltin: " + [...hataliAlanlar.values()].join(", "), true);
  const c = seciliCalisma();
  if (!c) bildir("Model hazır. Sonuç için Çalıştır düğmesine basın.");
  else bildir(guncelMi(c) ? `Sonuçlar modelle aynı: ${c.ad}` : `Model, ${c.ad} sonucundan sonra değişti. Yeni sonuç için Çalıştır düğmesine basın.`);
}

// ---- Giriş kutuları ----
function sayiAlani({ ad, birim = "", deger, yaz, carpan = 1, bos = false, alt = -Infinity, ust = Infinity, tam = false, ipucu }) {
  const uyari = h("span", { class: "uyari", role: "alert" }), kimlik = "a-" + ad.replace(/[^a-zA-Z0-9çğıöşüÇĞİÖŞÜ]+/g, "-");
  const kutu = h("input", { id: kimlik, inputmode: "decimal", autocomplete: "off", value: deger == null ? "" : sayiYaz(deger / carpan) });
  kutu.addEventListener("change", () => {
    const metin = kutu.value.trim(), x = metin === "" && bos ? null : sayiOku(metin);
    let sorun = "";
    if (x !== null) {
      if (Number.isNaN(x)) sorun = "Sayı yazın, örneğin 12,5";
      else if (x < alt || x > ust) sorun = ust === Infinity ? `En az ${sayiYaz(alt)} olmalı` : `${sayiYaz(alt)} ile ${sayiYaz(ust)} arasında olmalı`;
      else if (tam && !Number.isInteger(x)) sorun = "Tam sayı yazın";
    }
    uyari.textContent = sorun; kutu.classList.toggle("hatali", !!sorun);
    if (sorun) { hataliAlanlar.set(kimlik, ad); durumYaz(); return; }
    hataliAlanlar.delete(kimlik);
    if (x !== null) kutu.value = sayiYaz(x);
    degistir(() => yaz(x === null ? null : +(x * carpan).toPrecision(12)));
  });
  return h("div", { class: "alan", title: ipucu }, h("label", { for: kimlik }, ad), kutu, h("span", { class: "birim" }, birim), uyari);
}
function soru(baslik, icerik, dugmeler) {
  const d = $("dialog");
  return new Promise((bitir) => {
    let cevap = null;
    const kapat = (v) => { cevap = v; d.close(); };
    d.replaceChildren(h("h2", {}, baslik), ...[icerik].flat().map((i) => typeof i === "function" ? i(kapat) : typeof i === "string" ? h("p", {}, i) : i),
      h("div", { class: "alt" }, dugmeler.map(([ad, v, ana]) => h("button", { class: ana ? "ana" : null, onclick: () => kapat(typeof v === "function" ? v() : v) }, ad))));
    d.onclose = () => bitir(cevap);
    d.showModal();
  });
}

// ---- Sol menü ----
const git = (g, once = () => {}) => () => { once(); gorunum = g; ciz(); $("main").scrollTop = 0; };
let digerAcik = false;
function agac() {
  const satir = (simge, metin, alt, etkin, is) => h("button", { class: "satir", "aria-current": etkin ? "true" : null, onclick: is }, ikon(simge), h("span", {}, metin), alt && h("small", {}, alt));
  const cok = proje.santraller.length > 1, sec = h("select", { id: "santral-sec", "aria-label": "Santral", onchange: () => { secili = +sec.value; ciz(); } }, proje.santraller.map((s, i) => h("option", { value: i, selected: i === secili }, `${i + 1}. ${s.ad}`)));
  const yol = baslangic.yol(), adimlar = baslangic.YOLLAR[yol].adimlar, kalan = Object.entries(baslangic.EKRANLAR).filter(([g]) => !adimlar.some(([x]) => x === g) && !(yol === "kur" && g === "genel"));
  const diger = h("details", { open: digerAcik || kalan.some(([g]) => g === gorunum) }, h("summary", {}, "Diğer ekranlar"), kalan.map(([g, ad]) => satir(g, ad, null, gorunum === g, git(g))));
  diger.firstChild.addEventListener("click", () => { digerAcik = !diger.open; });
  $("#govde > nav").replaceChildren(
    ...(cok ? [h("h2", {}, "Santral"), sec] : []),
    h("div", { class: "yol-secim", role: "group", "aria-label": "Yol" }, Object.entries(baslangic.YOLLAR).map(([k, y]) => h("button", { "aria-pressed": String(k === yol), onclick: () => { if (k !== yol) { degistir(() => { proje.yol = k; }); git(k === "kur" ? "genel" : "takvim")(); } } }, y.ad))),
    ...(yol === "kur" ? [satir("genel", "Genel bakış", null, gorunum === "genel" || gorunum === "sihirbaz", git("genel"))] : []),
    ...adimlar.map(([g, ad], i) => { const b = satir(g, ad, null, gorunum === g, git(g)); b.append(h("span", { class: "no" }, i + 1)); return b; }),
    diger,
    h("h2", {}, "Çalışmalar"),
    ...(proje.calismalar.length ? proje.calismalar.toReversed().map((c) => satir("sonuc", c.ad, `${sayi(c.sonuc.ozet.gelir_tl)} TL`, gorunum === "sonuc" && c.id === calisma, git("sonuc", () => { calisma = c.id; saat = 0; if (kiyas === c.id) kiyas = null; }))) : [h("p", { class: "not", style: "padding:0 10px" }, "Çalıştırınca sonuçlar burada birikir.")]),
    ...(proje.calismalar.length > 1 ? [satir("kiyas", "Karşılaştır", null, gorunum === "kiyas", git("kiyas"))] : []),
    h("h2", {}, "Kaskat"), h("button", { class: "sade", onclick: santralEkle }, "Aşağıya santral ekle"), ...(cok ? [h("button", { class: "sade", onclick: dene(santralSil) }, "Bu santrali sil")] : []),
  );
}
function santralEkle() {
  const son = proje.santraller.at(-1), n = proje.fiyat_tl_mwh.length;
  degistir(() => proje.santraller.push({
    ad: `Santral ${proje.santraller.length + 1}`, santral: JSON.parse(JSON.stringify(son.santral)), rezervuar: { ...son.rezervuar },
    giris_m3s: Array(n).fill(0), can_suyu_m3s: Array(n).fill(0),
    ulasim_saat: proje.adim_saat, gecmis_birakilan_m3s: son.giris_m3s[0],
  }));
  secili = proje.santraller.length - 1; gorunum = "genel"; ciz();
  bildir("Yeni santral, üsttekinin ölçüleriyle eklendi. Değerlerini düzenleyin; ara havzadan gelen su şimdilik sıfır.");
}

// ---- Model ekranı ----
const TURBINLER = [["", "Basit: sabit verim, aç kapa kuralı yok"], ["francis", "Francis"], ["kaplan", "Kaplan"], ["uskur", "Sabit kanatlı pervane"], ["pelton", "Pelton"], ["capraz", "Çapraz akışlı (Banki)"], ["ozel", "Kendi verim eğrim"], ["sabit", "Sabit verim, aç kapa kuralı var"]];
const turbinAdi = (t) => TURBINLER.find(([k]) => k === (t.makine?.turbin_tipi ?? ""))[1];
function verimCizimi(b) {
  const EN = 300, boy = 120, x = (v) => 34 + v * (EN - 44), alt = Math.max(0, Math.floor(Math.min(...b.verim) * 10 - 1e-9) / 10), y = (v) => 8 + (1 - v) / (1 - alt) * (boy - 30);
  return s$("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Yüke göre verim", style: "max-width:360px" },
    [alt, (1 + alt) / 2, 1].map((v) => [s$("line", { class: "cizgi", x1: 34, x2: EN - 10, y1: y(v), y2: y(v) }), s$("text", { x: 30, y: y(v) + 4, "text-anchor": "end" }, sayi(100 * v))]).flat(),
    [0, 0.25, 0.5, 0.75, 1].map((v) => s$("text", { x: x(v), y: boy - 6, "text-anchor": v === 1 ? "end" : "middle" }, `%${100 * v}`)),
    s$("polyline", { points: b.yuk.map((u, i) => `${x(u).toFixed(1)},${y(b.verim[i]).toFixed(1)}`).join(" "), fill: "none", stroke: MAVI, "stroke-width": 2 }));
}
function makineKarti(t, bildirGuc) {
  const m = t.makine, sonuc = h("div", {}), tip = h("select", { id: "turbin-tipi" }, TURBINLER.map(([k, a]) => h("option", { value: k, selected: k === (m?.turbin_tipi ?? "") }, a)));
  let sira = 0;
  const yenile = async () => {
    if (!m) return;
    const no = ++sira;
    try {
      const b = await istek("makine", { santral: t });
      if (no !== sira) return;
      bildirGuc(b.guc_mw);
      const [a, u] = b.dusu_araligi_m ?? [0, Infinity], uygun = t.net_dusu_m >= a && t.net_dusu_m <= u;
      sonuc.replaceChildren(h("p", { class: "not", style: "margin-top:10px" }, `Ünite yüküne göre toplam verim (%). Bir ünite %${sayi(100 * b.en_az_debi_orani)} yükün altında çalışmaz.`), verimCizimi(b),
        h("p", { class: "not" }, `Tam debide boru kaybı ${sayi(b.boru_kaybi_m, 2)} m, güç ${sayi(b.guc_mw, 1)} MW.`),
        ...(uygun ? [] : [h("p", { class: "bilgi" }, `Bu türbin tipi genellikle ${sayi(a)}-${sayi(u)} m düşüde kullanılır. Modeldeki düşü ${sayi(t.net_dusu_m, 1)} m.`)]));
    } catch (e) { if (no === sira) sonuc.replaceChildren(h("p", { class: "bilgi hata" }, e.message)); }
  };
  tip.addEventListener("change", () => {
    degistir(() => {
      if (!tip.value) delete t.makine;
      else {
        const { en_az_debi_orani, verim_egrisi, jet_sayisi, ...kalan } = m ?? { unite_sayisi: 1, en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: 0 };
        t.makine = { ...kalan, turbin_tipi: tip.value, ...(tip.value === "ozel" ? { verim_egrisi: verim_egrisi ?? [[0.4, 0.75], [0.6, 0.86], [0.8, 0.9], [1, 0.88]] } : {}) };
      }
    });
    ciz();
  });
  const alan = (k, ek) => sayiAlani({ alt: 0, ...ek, deger: m[k] ?? { en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: 0, unite_sayisi: 1 }[k], yaz: (x) => { if (x === null) delete m[k]; else m[k] = x; yenile(); } });
  const egri = m?.turbin_tipi === "ozel" && h("textarea", { id: "verim-egrisi", rows: 5, spellcheck: "false" }, m.verim_egrisi.map((n) => n.map((v) => sayiYaz(+(100 * v).toPrecision(8))).join("  ")).join("\n"));
  if (egri) egri.addEventListener("change", () => {
    const n = egri.value.trim().split("\n").map((r) => r.trim().split(/[\s;]+/).map((v) => sayiOku(v) / 100));
    if (n.some((r) => r.length !== 2 || r.some(Number.isNaN))) return bildir("Verim eğrisi değişmedi: her satıra yük ve verim yüzdesi yazın, örneğin 80 90.", true);
    degistir(() => { m.verim_egrisi = n; }); yenile();
  });
  yenile();
  return h("section", { class: "kart" }, h("h2", {}, "Türbin ve ünite işletmesi"),
    h("div", { class: "alan genis" }, h("label", { for: "turbin-tipi" }, "Türbin tipi"), tip),
    ...(!m ? [h("p", { class: "not" }, "Tip seçince verim eğrisi, boru kaybı ve ünite açma kapama kuralları hesaba katılır.")] : [
      alan("unite_sayisi", { ad: "Ünite sayısı", birim: "adet", alt: 1, ust: 12, tam: true }),
      m.turbin_tipi === "pelton" && alan("jet_sayisi", { ad: "Jet sayısı", birim: "adet", alt: 1, ust: 6, tam: true, bos: true }),
      alan("en_az_calisma_saat", { ad: "Açılınca en az çalışma", birim: "saat" }), alan("en_az_durus_saat", { ad: "Durunca en az bekleme", birim: "saat" }),
      alan("start_gideri_tl", { ad: "Bir açılışın gideri", birim: "TL" }),
      alan("en_az_debi_orani", { ad: "En az yük", birim: "%", carpan: 0.01, ust: 100, bos: true, ipucu: "Boş bırakılırsa türbin tipinin değeri kullanılır." }),
      alan("bastaki_unite", { ad: "Dönem başında çalışan", birim: "ünite", ust: 12, tam: true, bos: true }),
      egri && h("div", { class: "alan genis" }, h("label", { for: "verim-egrisi" }, "Yük % ve verim %, her satıra bir nokta"), egri), sonuc]));
}
function boruKarti(t) {
  const m = t.makine;
  const alan = (k, ek) => sayiAlani({ alt: 0, bos: true, ...ek, deger: m[k], yaz: (x) => { if (x === null) delete m[k]; else m[k] = x; } });
  const captan = m.boru_capi_m != null, sec = h("select", { id: "boru-yolu" }, h("option", { value: "", selected: !captan }, "Kaybı kendim yazarım"), h("option", { value: "1", selected: captan }, "Çap ve boydan hesapla"));
  sec.addEventListener("change", () => { degistir(() => { if (sec.value) { delete m.boru_kaybi_m; Object.assign(m, { boru_capi_m: +Math.sqrt(4 * t.turbin_maks_m3s / Math.PI / 4).toFixed(1) || 0.5, boru_boyu_m: 200 }); } else { delete m.boru_capi_m; delete m.boru_boyu_m; delete m.boru_puruzlulugu_mm; } }); ciz(); });
  const sonra = (el) => { el.querySelector("input").addEventListener("change", () => setTimeout(ciz, 0)); return el; };
  return h("section", { class: "kart" }, h("h2", {}, "Cebri boru"),
    h("div", { class: "alan genis" }, h("label", { for: "boru-yolu" }, "Boru kaybı"), sec),
    ...(captan ? [sonra(alan("boru_capi_m", { ad: "Boru çapı", birim: "m", alt: 0.1, bos: false })), sonra(alan("boru_boyu_m", { ad: "Boru boyu", birim: "m", alt: 1, bos: false })), sonra(alan("boru_puruzlulugu_mm", { ad: "Pürüzlülük", birim: "mm", alt: 0.001 })), h("p", { class: "not" }, "Pürüzlülük boşsa 0,1 mm alınır (kaynaklı çelik). Dirsek ve vana kayıpları dahil değildir.")]
      : [sonra(alan("boru_kaybi_m", { ad: "Tam debide kayıp", birim: "m" })), h("p", { class: "not" }, "Boş bırakılırsa kayıp yok sayılır.")]),
    h("p", { class: "not" }, "Kayıp yazılınca Santral kutusundaki düşü, boru kaybından önceki düşü olmalıdır. Kayıp debinin karesiyle artar."));
}
function ustSantral() {
  const s = proje.santraller[secili];
  if (!secili) return null;
  return h("section", { class: "kart" }, h("h2", {}, "Üst santralden gelen su"),
    sayiAlani({ ad: "Suyun ulaşım süresi", birim: "saat", alt: 0, deger: s.ulasim_saat, yaz: (x) => { s.ulasim_saat = x; if (Array.isArray(s.gecmis_birakilan_m3s)) s.gecmis_birakilan_m3s = s.gecmis_birakilan_m3s.at(-1) ?? 0; } }),
    Array.isArray(s.gecmis_birakilan_m3s) ? h("p", { class: "not" }, "Dönemden önce bırakılan debi, dosyada adım adım verilmiş.")
      : sayiAlani({ ad: "Dönemden önce bırakılan", birim: "m³/s", alt: 0, deger: s.gecmis_birakilan_m3s ?? 0, yaz: (x) => { s.gecmis_birakilan_m3s = x; } }),
    h("p", { class: "not" }, `${proje.santraller[secili - 1].ad} dönem başlamadan önce bu debiyi bırakmış sayılır; bu su ilk saatlerde buraya ulaşır.`));
}
async function santralSil() {
  const s = proje.santraller[secili];
  if (await soru("Santral silinsin mi?", `${s.ad} ve saatlik verisi modelden çıkar. Geri al düğmesiyle dönebilirsiniz.`, [["Vazgeç", false], ["Santrali sil", true, true]])) {
    degistir(() => { proje.santraller.splice(secili, 1); proje.tesisler?.splice(secili, 1); if (secili === 0) { delete proje.santraller[0].ulasim_saat; delete proje.santraller[0].gecmis_birakilan_m3s; } });
    secili = Math.max(0, secili - 1); ciz();
  }
}

// ---- Veri ekranı ----
function sutunlar() {
  const cok = proje.santraller.length > 1;
  return [{ ad: "Fiyat", birim: "TL/MWh", dizi: () => proje.fiyat_tl_mwh, eksi: true },
    ...proje.santraller.flatMap((s, i) => [
      { ad: (cok ? s.ad + ": " : "") + (i ? "ara havza" : "gelen su"), birim: "m³/s", dizi: () => proje.santraller[i].giris_m3s },
      { ad: (cok ? s.ad + ": " : "") + "can suyu", birim: "m³/s", dizi: () => proje.santraller[i].can_suyu_m3s }])];
}
const tumDiziler = () => sutunlar().map((k) => k.dizi());
function uzunlukVer(n) { for (const d of tumDiziler()) { const son = d.at(-1) ?? 0; while (d.length < n) d.push(son); d.length = n; } }
let zamanMetni = "", zamanlar = [];
async function veriEkrani() {
  const kunye = [proje.baslangic, proje.adim_saat, proje.fiyat_tl_mwh.length];
  if (zamanMetni !== kunye.join()) { zamanlar = await istek("zamanlar", { baslangic: kunye[0], adim_saat: kunye[1], adet: kunye[2] }); zamanMetni = kunye.join(); }
  const n = zamanlar.length, k = sutunlar(), sayfalar = Math.ceil(n / SAYFA);
  veriSayfasi = Math.min(veriSayfasi, sayfalar - 1);
  const bas = veriSayfasi * SAYFA, govde = h("tbody", {});
  for (let i = bas; i < Math.min(n, bas + SAYFA); i++) govde.append(h("tr", {}, h("td", {}, zamanlar[i]),
    k.map((s, j) => h("td", {}, h("input", { value: sayiYaz(s.dizi()[i]), "data-i": i, "data-j": j, "aria-label": `${s.ad}, ${zamanlar[i]}`, inputmode: "decimal" })))));
  govde.addEventListener("change", (o) => {
    const { i, j } = o.target.dataset, x = sayiOku(o.target.value), kotu = Number.isNaN(x) || (x < 0 && !k[j].eksi);
    o.target.classList.toggle("hatali", kotu);
    if (kotu) { hataliAlanlar.set(`${i}-${j}`, `${k[j].ad} (${zamanlar[i]})`); return durumYaz(); }
    hataliAlanlar.delete(`${i}-${j}`);
    degistir(() => { k[j].dizi()[i] = x; }); grafikler();
  });
  govde.addEventListener("keydown", (o) => {
    const yon = { ArrowDown: 1, Enter: 1, ArrowUp: -1 }[o.key];
    if (yon) { o.preventDefault(); govde.querySelector(`[data-i="${+o.target.dataset.i + yon}"][data-j="${o.target.dataset.j}"]`)?.focus(); }
  });
  govde.addEventListener("focusin", (o) => o.target.select?.());
  govde.addEventListener("paste", dene((o) => yapistir(o, k)));
  const grafik = h("div", {});
  const grafikler = () => {
    const eksen = zamanlar.map((z) => z.slice(0, 5) + z.slice(10));
    grafik.replaceChildren(zamanGrafikleri(eksen, [
      { ad: "Fiyat", birim: "TL/MWh", basamak: 0, boy: 130, seriler: [{ ad: "Fiyat", renk: MAVI, veri: proje.fiyat_tl_mwh }] },
      ...proje.santraller.map((s, i) => ({ ad: `${s.ad}: ${i ? "ara havzadan gelen su" : "gelen su"} ve can suyu`, birim: "m³/s", boy: 130, seriler: [{ ad: "Gelen", renk: MAVI, veri: s.giris_m3s }, { ad: "Can suyu", renk: TURUNCU, veri: s.can_suyu_m3s }] })),
    ]).el);
  };
  grafikler();
  const sayfa = (d) => () => { veriSayfasi += d; ciz(); };
  const dosya = h("input", { type: "file", accept: ".csv,text/csv", hidden: true, onchange: dene(async () => { if (dosya.files[0]) await csvAl(await dosya.files[0].text()); }) });
  return [
    h("div", { class: "ust" }, h("h1", {}, "Su ve fiyat verisi"),
      h("button", { class: "sag", onclick: dene(donemSor) }, "Dönemi değiştir"), h("button", { onclick: dene(() => doldur(k)) }, "Sütunu doldur"),
      h("button", { onclick: () => dosya.click() }, "CSV dosyasından al"), dosya),
    h("p", { class: "not" }, "Excel'den yapıştırmak için sayıları kopyalayın, aşağıda ilk hücreye tıklayıp Ctrl+V'ye basın. Birden çok sütun birlikte yapıştırılabilir."),
    h("div", { class: "kart" }, grafik),
    h("div", { class: "kart" },
      sayfalar > 1 && h("div", { class: "ust", style: "margin-bottom:8px" }, h("button", { disabled: !veriSayfasi, onclick: sayfa(-1) }, "Önceki"), h("span", {}, `${bas + 1}-${Math.min(n, bas + SAYFA)} / ${sayi(n)} adım`), h("button", { disabled: veriSayfasi >= sayfalar - 1, onclick: sayfa(1) }, "Sonraki")),
      h("div", { class: "tablo veri" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Zaman"), k.map((s) => h("th", {}, `${s.ad} (${s.birim})`)))), govde))),
  ];
}
async function yapistir(olay, k) {
  const metin = olay.clipboardData.getData("text/plain").replace(/\r/g, "").replace(/\n$/, "");
  if (!/[\n\t]/.test(metin)) return;
  olay.preventDefault();
  const i0 = +olay.target.dataset.i, j0 = +olay.target.dataset.j, satirlar = metin.split("\n").map((s) => s.split("\t"));
  const degerler = satirlar.map((s, a) => s.map((m, b) => {
    const x = sayiOku(m), sutun = k[j0 + b];
    if (!sutun) throw new Error("Yapıştırılan veri tablodan geniş. Zaman sütununu kopyalamadığınızdan emin olun.");
    if (Number.isNaN(x) || (x < 0 && !sutun.eksi)) throw new Error(`Yapıştırılmadı: ${a + 1}. satırdaki "${m}" ${sutun.ad} için uygun bir sayı değil.`);
    return x;
  }));
  const gereken = i0 + degerler.length, n = proje.fiyat_tl_mwh.length;
  let uzat = false;
  if (gereken > n) {
    const c = await soru("Dönem uzatılsın mı?", `Yapıştırılan veri ${sayi(gereken)} adım istiyor, tabloda ${sayi(n)} adım var. Uzatılırsa öbür sütunlar son değerleriyle devam eder.`,
      [["Vazgeç", null], ["Sığanı yapıştır", "kes"], ["Dönemi uzat", "uzat", true]]);
    if (!c) return;
    uzat = c === "uzat";
  }
  degistir(() => { if (uzat) uzunlukVer(gereken); degerler.forEach((s, a) => s.forEach((x, b) => { const d = k[j0 + b].dizi(); if (i0 + a < d.length) d[i0 + a] = x; })); });
  await ciz(); bildir(`${sayi(degerler.length)} satır yapıştırıldı.`);
}
async function csvAl(metin) {
  const v = await istek("csv", { metin }), n = v.fiyat_tl_mwh.length;
  let hedef = 0;
  if (proje.santraller.length > 1) {
    hedef = await soru("Hangi santralin verisi?", ["Dosyadaki fiyat ve dönem bütün proje için kullanılır.", (kapat) => h("div", { class: "liste" }, proje.santraller.map((s, i) => h("button", { onclick: () => kapat(i) }, s.ad)))], [["Vazgeç", null]]);
    if (hedef === null) return;
  }
  const eski = proje.fiyat_tl_mwh.length;
  degistir(() => {
    if (n !== eski) uzunlukVer(n);
    Object.assign(proje, { baslangic: v.baslangic, adim_saat: v.adim_saat, fiyat_tl_mwh: v.fiyat_tl_mwh });
    Object.assign(proje.santraller[hedef], { giris_m3s: v.giris_m3s, can_suyu_m3s: v.can_suyu_m3s });
  });
  veriSayfasi = 0; await ciz();
  bildir(`${sayi(n)} adım okundu.` + (n !== eski && proje.santraller.length > 1 ? " Dönem değişti; öbür santrallerin verisi buna göre kesildi veya son değerle uzatıldı, kontrol edin." : ""), n !== eski && proje.santraller.length > 1);
}
async function donemSor() {
  const tarih = h("input", { type: "datetime-local", value: proje.baslangic.slice(0, 16), id: "d-bas" });
  const adim = h("select", { id: "d-adim" }, [[0.25, "15 dakika"], [0.5, "30 dakika"], [1, "1 saat"], [2, "2 saat"], [3, "3 saat"], [4, "4 saat"], [6, "6 saat"], [12, "12 saat"], [24, "1 gün"]].map(([v, a]) => h("option", { value: v, selected: v === proje.adim_saat }, a)));
  const adet = h("input", { id: "d-adet", inputmode: "numeric", value: proje.fiyat_tl_mwh.length });
  const satir = (ad, el) => h("div", { class: "alan genis" }, h("label", { for: el.id }, ad), el);
  const c = await soru("Dönemi değiştir", [satir("Başlangıç", tarih), satir("Adım süresi", adim), satir("Adım sayısı", adet), h("p", { class: "not" }, "Dönem uzarsa her sütun son değeriyle devam eder, kısalırsa sondan kesilir. Adım süresi değişince sayılar aynı kalır, yalnız zamanları değişir.")],
    [["Vazgeç", null], ["Uygula", () => ({ b: tarih.value, a: Number(adim.value), n: sayiOku(adet.value) }), true]]);
  if (!c) return;
  if (!c.b || !Number.isInteger(c.n) || c.n < 1 || c.n > 40000) throw new Error("Dönem değişmedi: başlangıç tarihi ve 1 ile 40.000 arasında bir adım sayısı yazın.");
  degistir(() => { proje.baslangic = c.b.slice(0, 16) + "+03:00"; proje.adim_saat = c.a; uzunlukVer(c.n); });
  await ciz();
}
async function doldur(k) {
  const sutun = h("select", { id: "s-sutun" }, k.map((s, j) => h("option", { value: j }, s.ad))), deger = h("input", { id: "s-deger", inputmode: "decimal" });
  const c = await soru("Sütunu tek değerle doldur", [h("div", { class: "alan genis" }, h("label", { for: "s-sutun" }, "Sütun"), sutun), h("div", { class: "alan genis" }, h("label", { for: "s-deger" }, "Değer"), deger)],
    [["Vazgeç", null], ["Doldur", () => ({ j: +sutun.value, x: sayiOku(deger.value) }), true]]);
  if (!c) return;
  if (Number.isNaN(c.x) || (c.x < 0 && !k[c.j].eksi)) throw new Error("Sütun değişmedi: geçerli bir sayı yazın.");
  degistir(() => k[c.j].dizi().fill(c.x)); await ciz();
}

// ---- PTF ekranı ----
const UFUKLAR = [[1, "Yarın (1 gün)"], [7, "1 hafta"], [30, "1 ay"], [365, "1 yıl"]];
let ptfUfuk = 1, ptfSonuc = null, ptfAnahtar = "";
const tarihYaz = (t) => `${t.slice(8, 10)}.${t.slice(5, 7)}.${t.slice(0, 4)}`;
const gunEkle = (iso, g) => new Date(Date.parse(iso.slice(0, 10) + "T00:00Z") + g * 864e5).toISOString().slice(0, 10);
async function fiyatiKullan(baslangic, fiyat, ad) {
  const n = proje.fiyat_tl_mwh.length;
  if (proje.adim_saat !== 1 && !await soru("Model saatlik olsun mu?", `Fiyatlar saatlik, model ise ${sayiYaz(proje.adim_saat)} saatlik adımlarla kurulu. Devam ederseniz adım 1 saat olur; su verisindeki sayılar aynı kalır, yalnız zamanları değişir.`, [["Vazgeç", false], ["Saatlik yap", true, true]])) return;
  degistir(() => { proje.adim_saat = 1; uzunlukVer(fiyat.length); proje.baslangic = baslangic.slice(0, 10) + "T00:00+03:00"; proje.fiyat_tl_mwh = [...fiyat]; });
  gorunum = "veri"; veriSayfasi = 0; await ciz();
  bildir(`${ad} modele yazıldı: ${sayi(fiyat.length)} saat.` + (fiyat.length > n ? " Su serileri son değerleriyle uzatıldı, kontrol edin." : fiyat.length < n ? " Su serileri bu döneme göre kısaldı." : ""));
}
async function ptfAl(v) {
  degistir(() => { proje.ptf = { ilk_gun: v.ilk_gun, fiyat_tl_mwh: v.fiyat_tl_mwh, ...(v.sentetik ? { sentetik: true } : {}) }; });
  await ciz(); bildir([`${sayi(v.fiyat_tl_mwh.length / 24)} günlük fiyat alındı.`, ...v.notlar].join(" "));
}
async function ptfEkrani() {
  const p = proje.ptf, metin = h("textarea", { id: "ptf-metin", rows: 6, spellcheck: "false", style: "width:100%;font:inherit;padding:8px", placeholder: "01.12.2026  00:00  2.500,00" });
  const bas = h("input", { type: "date", id: "ptf-bas" });
  const dosya = h("input", { type: "file", accept: ".csv,.txt,text/csv,text/plain", hidden: true, onchange: dene(async () => { if (dosya.files[0]) await ptfAl(await istek("ptf_oku", { metin: await dosya.files[0].text() })); }) });
  const giris = h("div", {},
    h("p", { class: "not" }, "EPİAŞ Şeffaflık Platformu'nda Piyasa Takas Fiyatı tablosunu Excel olarak indirin; tarih, saat ve TL fiyat sütunlarını kopyalayıp buraya yapıştırın. Yalnız fiyat sütununu yapıştırırsanız ilk günün tarihini de seçin. Bir yıldan uzun geçmiş, uzun dönem tahminini iyileştirir."),
    metin, h("div", { class: "ust", style: "margin-top:8px" }, h("label", { for: "ptf-bas" }, "İlk gün (yalnız fiyat yapıştırıldıysa)"), bas,
      h("button", { class: "ana", onclick: dene(async () => ptfAl(await istek("ptf_oku", { metin: metin.value, baslangic: bas.value || null }))) }, "Geçmişi al"),
      h("button", { onclick: () => dosya.click() }, "CSV dosyasından al"), dosya,
      h("button", { class: "sade", onclick: dene(async () => ptfAl(await istek("ptf_ornek"))) }, "Denemek için uydurma geçmiş kullan")));
  if (!p) return [h("h1", {}, "PTF tahmini"), h("p", {}, "Geçmiş fiyatlardan yarının, haftanın, ayın veya yılın saatlik fiyatını tahmin eder; planı bu fiyata göre yaparsınız."), h("section", { class: "kart" }, h("h2", {}, "Geçmiş fiyatlar"), giris)];
  const gun = p.fiyat_tl_mwh.length / 24, sonGun = gunEkle(p.ilk_gun, gun - 1), anahtar = `${projeNo} ${ptfUfuk} ${p.ilk_gun} ${p.fiyat_tl_mwh.length} ${p.fiyat_tl_mwh.reduce((a, b) => a + b, 0)}`;
  let hata = null;
  if (ptfAnahtar !== anahtar) { ptfSonuc = null; try { ptfSonuc = await istek("ptf_tahmin", { ptf: p, gun: ptfUfuk }); ptfAnahtar = anahtar; } catch (e) { hata = e.message; } }
  const r = ptfSonuc, ufuk = h("select", { id: "ptf-ufuk", onchange: () => { ptfUfuk = +ufuk.value; ciz(); } }, UFUKLAR.map(([v, a]) => h("option", { value: v, selected: v === ptfUfuk }, a)));
  const kopya = (g) => dene(() => fiyatiKullan(gunEkle(p.ilk_gun, gun), p.fiyat_tl_mwh.slice(-24 * g), g === 1 ? "Son günün fiyatı" : "Son haftanın fiyatı"));
  const oran = h("div", {});
  const cizim = () => {
    const once = Math.min(gun, ptfUfuk <= 7 ? 7 : 28) * 24, gecmisF = p.fiyat_tl_mwh.slice(-once), n = r.tahmin.length, zaman = [];
    for (let i = 0; i < once + n; i++) { const g = gunEkle(p.ilk_gun, gun - once / 24 + Math.floor(i / 24)); zaman.push(`${g.slice(8)}.${g.slice(5, 7)} ${String(i % 24).padStart(2, "0")}:00`); }
    if (ptfUfuk > 14) {  // aylarca saatlik çizgi okunmaz; günlük ortalama çizilir
      const gunluk = (d) => Array.from({ length: d.length / 24 }, (_, i) => d.slice(24 * i, 24 * i + 24).reduce((a, b) => a + b, 0) / 24), o = once / 24;
      return zamanGrafikleri(zaman.filter((_, i) => i % 24 === 0).map((z) => z.slice(0, 5)), [{ ad: "Günlük ortalama fiyat", birim: "TL/MWh", basamak: 0, boy: 220, seriler: [{ ad: "Geçmiş", renk: KOYU, veri: gunluk(gecmisF) }, { ad: "Tahmin", renk: MAVI, veri: [...Array(o).fill(NaN), ...gunluk(r.tahmin)] }] }], { secili: o }).el;
    }
    const bosluk = Array(once).fill(NaN), dizi = (d) => [...bosluk, ...d];
    return zamanGrafikleri(zaman, [{ ad: "Saatlik fiyat", birim: "TL/MWh", basamak: 0, boy: 220, seriler: [{ ad: "Geçmiş", renk: KOYU, veri: gecmisF }, { ad: "Tahmin", renk: MAVI, veri: dizi(r.tahmin) },
      ...(r.p10 ? [{ ad: "%10 alt", renk: "#8fb8c8", veri: dizi(r.p10) }, { ad: "%90 üst", renk: "#e0a98a", veri: dizi(r.p90) }] : [])] }], { secili: once }).el;
  };
  return [h("div", { class: "ust" }, h("h1", {}, "PTF tahmini"), h("div", { class: "sag ust" }, h("label", { for: "ptf-ufuk" }, "Tahmin süresi"), ufuk, r && h("button", { class: "ana", onclick: dene(() => fiyatiKullan(r.baslangic, r.tahmin, "Tahmin")) }, "Tahmini modelde kullan"))),
    h("p", { class: "not" }, `Geçmiş: ${tarihYaz(p.ilk_gun)} - ${tarihYaz(sonGun)}, ${sayi(gun)} gün.` + (p.sentetik ? " Bu geçmiş uydurmadır, gerçek PTF değildir." : "")),
    hata && h("p", { class: "bilgi hata" }, hata),
    r && h("section", { class: "kart" },
      h("div", { class: "olculer" }, olcu("Ortalama tahmin", sayi(r.tahmin.reduce((a, b) => a + b, 0) / r.tahmin.length), "TL/MWh"),
        r.mae !== null && olcu("Ortalama hata", sayi(r.mae), "TL/MWh"), r.mae_orani !== null && olcu("Ortalama fiyata göre hata", "%" + sayi(100 * r.mae_orani, 1), "")),
      cizim(),
      h("p", { class: "not" }, `Yöntem: ${r.yontem}. ` + (r.deneme_sayisi ? `Hata, geçmişte ${r.deneme_sayisi} ayrı günden yapılan denemelerden bulundu; ${ptfUfuk <= 14 ? "gerçek fiyat, denemelerin yaklaşık onda sekizinde alt ve üst çizgi arasındaydı." : "saatlik fiyat içindir."}` : "Geçmiş kısa olduğu için hata payı ölçülemedi.")),
      ptfUfuk > 14 && h("p", { class: "bilgi" }, `Uzun dönem tahmini saatlik iniş çıkışı değil, ortalamayı verir. Bu yüzden gerçek gelir fırsatı olduğundan düşük görünebilir.${gun < 365 ? " Geçmiş bir yıldan kısa olduğu için mevsim etkisi de yok." : ""}`)),
    r && h("div", { class: "izgara" },
      h("section", { class: "kart tablo" }, h("h2", {}, r.ortalamalar.birim === "Ay" ? "Aylık ortalamalar" : r.ortalamalar.birim === "Hafta" ? "Haftalık ortalamalar" : "Günlük ortalamalar"),
        h("table", {}, h("thead", {}, h("tr", {}, [r.ortalamalar.birim, "Ortalama", "Ucuz saat", "Pahalı saat"].map((b) => h("th", {}, b)))), h("tbody", {}, r.ortalamalar.satirlar.map(([a, ...d]) => h("tr", {}, h("td", {}, a), d.map((x) => h("td", {}, sayi(x)))))))),
      r.yontemler.length > 0 && h("section", { class: "kart tablo" }, h("h2", {}, "Denenen yöntemler"), h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Yöntem"), h("th", {}, "Ortalama hata"))), h("tbody", {}, r.yontemler.map(([a, x]) => h("tr", { class: a === r.yontem ? "secili" : null }, h("td", { style: "white-space:normal" }, a), h("td", {}, sayi(x)))))))),
    h("section", { class: "kart" }, h("h2", {}, "Tahmin yerine gerçekleşen fiyatı kopyala"), h("div", { class: "ust" }, h("button", { onclick: kopya(1) }, "Son günü kopyala"), gun >= 7 && h("button", { onclick: kopya(7) }, "Son haftayı kopyala"))),
    h("section", { class: "kart" }, h("h2", {}, "Tahminle çalışmak ne kadar gelir kaybettirir?"), h("p", { class: "not" }, "Son 14 gün için, bir gün önceden yapılan tahminle plan kurulur ve gerçek fiyatla satılır. Sonuç, fiyatı önceden bilen planla karşılaştırılır. Modelin ilk 24 saatindeki su kullanılır."),
      h("button", { onclick: dene(async () => {
        oran.replaceChildren(h("p", { class: "not" }, "Hesaplanıyor"));
        try {
          const o = await istek("ptf_oran", { ptf: p, proje: Object.fromEntries(MODEL.map((k) => [k, proje[k]])) });
          oran.replaceChildren(h("p", {}, `Tahminle yapılan plan, fiyatı bilen planın gelirinin %${sayi(100 * o.oran, 1)} kadarını getirdi (${o.gun} gün).`),
            proje.ekonomi ? h("button", { onclick: () => { degistir(() => { proje.ekonomi.gelir_gerceklesme_orani = Math.max(0.01, +o.oran.toFixed(3)); }); bildir("Gelir gerçekleşme oranı ekonomik analize yazıldı."); } }, "Bu oranı ekonomik analizde kullan") : "");
        } catch (e) { oran.replaceChildren(h("p", { class: "bilgi hata" }, e.message)); }
      }) }, "Son 14 günde dene"), oran),
    h("details", { class: "kart" }, h("summary", {}, "Geçmiş fiyatları değiştir"), giris)];
}

// ---- Çalıştırma ----
async function calistir() {
  if (hesapliyor || hataliAlanlar.size) return;
  const ayni = proje.calismalar.find(guncelMi);
  if (ayni) { calisma = ayni.id; gorunum = "sonuc"; await ciz(); return bildir(`Bu model daha önce çalıştırılmış: ${ayni.ad}`); }
  hesapliyor = true;
  const dugme = $("#calistir"), basla = Date.now(), model = JSON.parse(JSON.stringify(Object.fromEntries(MODEL.map((k) => [k, proje[k]])))), hedef = projeNo;
  dugme.disabled = true;
  const say = setInterval(() => bildir(`Plan hesaplanıyor, ${Math.round((Date.now() - basla) / 1000)} saniye oldu`), 1000);
  bildir("Plan hesaplanıyor");
  try {
    const sonuc = await istek("calistir", { proje: model });
    if (hedef !== projeNo) return;  // hesap sürerken başka proje açılmış
    const no = Math.max(0, ...proje.calismalar.map((c) => c.id)) + 1;
    proje.calismalar.push({ id: no, ad: `Çalışma ${no}`, zaman: new Date().toISOString(), model, sonuc });
    kiyas = null; calisma = no; saat = enKazancli(sonuc); gorunum = "sonuc";
    hesapliyor = false; await ciz(); $("main").scrollTop = 0; degisti();
    bildir(`Plan ${sayi(sonuc.sure_s, 1)} saniyede bulundu.`);
  } catch (e) {
    hesapliyor = false; bildir(e.message, true);
    await soru("Plan yapılamadı", e.message, [["Tamam", null, true]]);
  } finally { clearInterval(say); hesapliyor = false; dugme.disabled = hataliAlanlar.size > 0; }
}
const enKazancli = (r) => { let en = 0, t = 0; r.zaman.forEach((_, i) => { const g = r.santraller.reduce((a, s) => a + s.gelir[i], 0); if (g > en) { en = g; t = i; } }); return t; };

// ---- Sonuç ekranı ----
const olcu = (ad, deger, birim) => h("div", {}, h("span", {}, ad), h("b", {}, deger), " " + birim);
function sonucEkrani() {
  const c = seciliCalisma();
  if (!c) return [h("h1", {}, "Sonuç yok"), h("p", {}, "Önce modeli çalıştırın.")];
  const r = c.sonuc, o = r.ozet, cok = r.santraller.length > 1, k = proje.calismalar.find((x) => x.id === kiyas);
  const cumleler = [];
  if (r.duz.ihlal) cumleler.push(`Suyu bekletmeden türbinlemek bu modelde sınırlara uymuyor (${r.duz.ihlal}).`);
  else cumleler.push(`Suyu bekletmeden türbinlemeye göre ${sayi(o.gelir_tl - r.duz.gelir_tl)} TL fazla${r.duz.gelir_tl > 0 ? ` (%${sayi(100 * (o.gelir_tl / r.duz.gelir_tl - 1), 1)})` : ""}.`);
  if (cok) cumleler.push(r.ayri_gelir_tl === null ? "Santraller ayrı ayrı planlansaydı alttaki kendi sınırlarına uyamazdı." : `Santralleri ayrı ayrı planlamaya göre ${sayi(Math.max(0, o.gelir_tl - r.ayri_gelir_tl))} TL fazla.`);
  if (r.ust_sinir_tl) cumleler.push(`Bu kurallarla en iyi plandan en çok %${sayi(100 * (r.ust_sinir_tl - o.gelir_tl) / Math.max(1, Math.abs(r.ust_sinir_tl)), 2)} uzakta.`);
  const uniteli = r.santraller.some((s) => s.unite);
  const ad = h("input", { value: c.ad, "aria-label": "Çalışma adı", maxlength: 60, style: "font-size:21px;font-weight:600;border:1px solid transparent;background:none;padding:2px 4px;margin-left:-5px;border-radius:4px;width:340px" });
  ad.addEventListener("change", () => { c.ad = ad.value.trim() || c.ad; degisti(); agac(); });
  const secenek = h("select", { "aria-label": "Karşılaştırılacak çalışma", onchange: () => { kiyas = Number(secenek.value) || null; ciz(); } },
    h("option", { value: "" }, "Yalnız bu çalışma"), proje.calismalar.filter((x) => x !== c).map((x) => h("option", { value: x.id, selected: x.id === kiyas }, `${x.ad} ile üst üste çiz`)));

  const kesitDurumu = () => {  // tek santralde ayrıntılı kesit, kaskatta akarsu şeması
    const x = r.santraller[0], q = x.turbin[saat] / c.model.santraller[0].santral.turbin_maks_m3s;
    return ekranlar.kesitVerisi(0, { seviye_m: ekranlar.seviye(0, x.hacim[saat]), debi: q, savak: x.savak[saat] > 1e-6, yazi: [`${sayi(x.guc[saat], 1)} MW`, `${sayi(x.hacim[saat], 2)} hm³`] });
  };
  const anlik = !cok && proje.santraller.length === 1 ? (() => { const k2 = kesit(kesitDurumu()); return { el: k2.el, guncelle: () => k2.guncelle(kesitDurumu()) }; })() : sema(r.santraller.map((s) => s.ad), (i) => durum(i));
  function durum(i) {
    const s = r.santraller[i], qmaks = c.model.santraller[i].santral.turbin_maks_m3s;
    return { doluluk: (s.hacim[saat]) / (s.maks_hacim || 1), debi: s.turbin[saat] / qmaks, savak: s.savak[saat],
      yazilar: [`${sayi(s.guc[saat], 1)} MW`, `${sayi(s.hacim[saat], 2)} hm³`] };
  }
  const zaman = h("b", {}), kontrol = h("div", {}), nedenKutu = h("div", { class: "neden" });
  const surgu = h("input", { type: "range", min: 0, max: r.zaman.length - 1, "aria-label": "Zaman", oninput: () => { sec(+surgu.value); grafik.imlec(saat); } });
  const cift = (i, alan) => {
    const seriler = [{ ad: c.ad, renk: MAVI, veri: r.santraller[i][alan], ...(alan === "hacim" ? { ilk: r.santraller[i].ilk_hacim } : {}) }];
    const d = k?.sonuc.santraller[i];
    if (d && k.sonuc.zaman.length === r.zaman.length) seriler.push({ ad: k.ad, renk: TURUNCU, veri: d[alan], ...(alan === "hacim" ? { ilk: d.ilk_hacim } : {}) });
    return seriler;
  };
  const grafik = zamanGrafikleri(r.zaman, [
    { ad: "Fiyat", birim: "TL/MWh", basamak: 0, boy: 125, seriler: [{ ad: "Fiyat", renk: KOYU, veri: r.fiyat }] },
    ...r.santraller.flatMap((s, i) => [
      { ad: cok ? `${s.ad}: güç` : "Güç", birim: "MW", seriler: cift(i, "guc") },
      { ad: cok ? `${s.ad}: rezervuar hacmi` : "Rezervuar hacmi", birim: "hm³", basamak: 3, sinirlar: [["en az", s.min_hacim], ["en çok", s.maks_hacim]], seriler: cift(i, "hacim") },
      ...(s.unite ? [{ ad: cok ? `${s.ad}: çalışan ünite` : "Çalışan ünite", birim: "adet", basamak: 0, boy: 90, seriler: cift(i, "unite").filter((d) => d.veri) }] : []),
      ...(s.savak.some((x) => x > 1e-6) ? [{ ad: cok ? `${s.ad}: savak` : "Savak", birim: "m³/s", boy: 110, seriler: cift(i, "savak") }] : []),
    ]),
  ], { secili: saat, secim: (i) => { surgu.value = i; sec(i); } });
  function sec(i) {
    saat = i; anlik.guncelle(durum);
    zaman.textContent = `${r.zaman[i]}, fiyat ${sayi(r.fiyat[i])} TL/MWh`;
    kontrol.replaceChildren(...r.santraller.map((s, j) => elleKontrol(c, s, j, i)));
    nedenKutu.replaceChildren(...r.santraller.flatMap((s, j) => { const m = c.model.santraller[j].santral; return [cok && h("b", {}, s.ad), ...neden({ saat: i, fiyat: r.fiyat, santral: s, qmaks: m.turbin_maks_m3s, enAzCalisma: m.makine ? (m.makine.en_az_calisma_saat ?? 3) / c.model.adim_saat : 0, ad: (k) => r.zaman[k] })].filter(Boolean); }));
  }
  saat = Math.min(saat, r.zaman.length - 1); surgu.value = saat; sec(saat);
  return [
    h("div", { class: "ust" }, ad, h("div", { class: "sag ust" }, proje.calismalar.length > 1 && secenek,
      !guncelMi(c) && h("button", { onclick: () => { degistir(() => Object.assign(proje, JSON.parse(JSON.stringify(c.model)))); secili = 0; gorunum = "genel"; ciz(); } }, "Bu çalışmanın modeline dön"),
      h("button", { class: "sade", onclick: async () => { if (await soru("Çalışma silinsin mi?", `${c.ad} sonucu projeden çıkar. Bu işlem geri alınamaz, ama aynı model yeniden çalıştırılabilir.`, [["Vazgeç", false], ["Çalışmayı sil", true, true]])) { proje.calismalar = proje.calismalar.filter((x) => x !== c); calisma = proje.calismalar.at(-1)?.id ?? null; kiyas = null; gorunum = calisma ? "sonuc" : "genel"; ciz(); degisti(); } } }, "Sil"))),
    h("div", { class: "olculer" }, olcu("Gelir", sayi(o.gelir_tl), "TL"), olcu("Enerji", sayi(o.enerji_mwh, 1), "MWh"), olcu("Savaklanan su", sayi(o.savak_hm3, 3), "hm³"),
      cok ? olcu("Sonda yoldaki su", sayi(o.yolda_son_hm3, 3), "hm³") : olcu("Son hacim", sayi(r.santraller[0].ozet.son_hacim_hm3, 3), "hm³"),
      uniteli && olcu("Ünite açma", sayi(o.start_sayisi), "kez"), o.start_gideri_tl > 0 && olcu("Start gideri", sayi(o.start_gideri_tl), "TL")),
    h("p", {}, cumleler.join(" ")),
    h("div", { class: "kart" }, h("div", { class: "ust" }, zaman), anlik.el, surgu),
    h("div", { class: "kart" }, grafik.el, nedenKutu),
    k && k.sonuc.zaman.length !== r.zaman.length && h("p", { class: "bilgi" }, `${k.ad} farklı uzunlukta olduğu için üst üste çizilemedi.`),
    h("section", { class: "kart" }, h("h2", {}, "Seçili saati elle kontrol edin"), kontrol),
    cok && santralTablosu(r),
    h("p", { class: "not" }, "Fiyatın önceden bilindiği varsayılır, bu yüzden gelir bir üst sınırdır. " + (uniteli ? "Gelir, start gideri düşülmüş gelirdir. Düşü, rezervuar seviyesiyle değişmez." : "Net düşü ve verim sabittir.") + " Araştırma ve eğitim içindir."),
  ];
}
function elleKontrol(c, s, j, i) {
  const m = c.model.santraller[j], dt = c.model.adim_saat, q = s.turbin[i], onceki = i ? s.hacim[i - 1] : s.ilk_hacim;
  const dusu = s.dusu?.[i] ?? m.santral.net_dusu_m, verim = s.verim?.[i] ?? m.santral.verim * (1 - (m.santral.iletim_kaybi_orani ?? 0));
  const start = s.unite ? Math.max(0, s.unite[i] - (i ? s.unite[i - 1] : m.santral.makine.bastaki_unite ?? 0)) * (m.santral.makine.start_gideri_tl ?? 0) : 0;
  const giren = s.giris[i] + s.ustten[i], can = m.santral.can_suyu_yolu === "turbin" ? 0 : m.can_suyu_m3s[i];
  return h("div", { style: "margin-bottom:10px" }, h("b", {}, s.ad),
    h("div", {}, `Güç: 9,81 × ${sayi(q, 2)} × ${s.unite ? sayi(dusu, 2) : sayiYaz(dusu)} × ${s.unite ? sayi(verim, 4) : sayiYaz(+verim.toPrecision(6))} / 1000 = ${sayi(s.guc[i], 2)} MW${s.unite ? `, ${s.unite[i]} ünite` : ""}`),
    h("div", {}, `Gelir: ${sayi(s.guc[i], 2)} MW × ${sayiYaz(dt)} saat × ${sayi(c.sonuc.fiyat[i], 2)} TL/MWh${start ? ` − ${sayi(start)} TL start gideri` : ""} = ${sayi(s.gelir[i])} TL`),
    h("div", {}, `Hacim: ${sayi(onceki, 4)} + 0,0036 × ${sayiYaz(dt)} × (${sayi(giren, 2)} − ${sayi(q, 2)} − ${sayi(s.savak[i], 2)}${can ? ` − ${sayi(can, 2)}` : ""}) = ${sayi(s.hacim[i], 4)} hm³`));
}
const santralTablosu = (r) => h("section", { class: "kart" }, h("h2", {}, "Santrallere göre"), h("div", { class: "tablo" }, h("table", {},
  h("thead", {}, h("tr", {}, ["Santral", "Gelir TL", "Enerji MWh", "Savak hm³", "Son hacim hm³"].map((b) => h("th", {}, b)))),
  h("tbody", {}, r.santraller.map((s) => h("tr", {}, h("td", {}, s.ad), h("td", {}, sayi(s.ozet.gelir_tl)), h("td", {}, sayi(s.ozet.enerji_mwh, 1)), h("td", {}, sayi(s.ozet.savak_hm3, 3)), h("td", {}, sayi(s.ozet.son_hacim_hm3, 3))))))));

// ---- Karşılaştırma ----
const npvler = new Map();
function kiyasEkrani() {
  const liste = proje.calismalar, girdi = (ad, al) => [ad, liste.map((c) => al(c.model))];
  const enCok = Math.max(...liste.map((c) => c.model.santraller.length)), girdiler = [
    girdi("Adım sayısı", (m) => sayi(m.fiyat_tl_mwh.length)), girdi("Adım süresi (saat)", (m) => sayiYaz(m.adim_saat)), girdi("Ortalama fiyat (TL/MWh)", (m) => sayi(m.fiyat_tl_mwh.reduce((a, b) => a + b, 0) / m.fiyat_tl_mwh.length, 1))];
  for (let i = 0; i < enCok; i++) {
    const al = (f) => (m) => { const s = m.santraller[i]; return s ? f(s) : "yok"; }, on = enCok > 1 ? `${i + 1}. santral: ` : "", ort = (d) => sayi(d.reduce((a, b) => a + b, 0) / d.length, 2);
    girdiler.push(girdi(on + "net düşü (m)", al((s) => sayiYaz(s.santral.net_dusu_m))), girdi(on + "verim (%)", al((s) => sayiYaz(s.santral.verim * 100))), girdi(on + "iletim kaybı (%)", al((s) => sayiYaz(100 * (s.santral.iletim_kaybi_orani ?? 0)))), girdi(on + "türbin debisi (m³/s)", al((s) => sayiYaz(s.santral.turbin_maks_m3s))),
      girdi(on + "türbin tipi", al((s) => turbinAdi(s.santral))), ...[["unite_sayisi", "ünite sayısı"], ["en_az_calisma_saat", "en az çalışma (saat)"], ["en_az_durus_saat", "en az duruş (saat)"], ["start_gideri_tl", "start gideri (TL)"], ["en_az_debi_orani", "en az yük"], ["boru_kaybi_m", "boru kaybı (m)"], ["boru_capi_m", "boru çapı (m)"], ["boru_boyu_m", "boru boyu (m)"]].map(([k, a]) => girdi(on + a, al((s) => sayiYaz(s.santral.makine?.[k]) || "-"))), girdi(on + "savak kapasitesi (m³/s)", al((s) => s.santral.savak_maks_m3s == null ? "sınırsız" : sayiYaz(s.santral.savak_maks_m3s))), girdi(on + "can suyu yolu", al((s) => s.santral.can_suyu_yolu === "turbin" ? "türbin" : "baypas")),
      girdi(on + "hacim, en az / en çok (hm³)", al((s) => `${sayiYaz(s.rezervuar.min_hm3)} / ${sayiYaz(s.rezervuar.maks_hm3)}`)), girdi(on + "hacim, başta / sonda en az (hm³)", al((s) => `${sayiYaz(s.rezervuar.baslangic_hm3)} / ${sayiYaz(s.rezervuar.son_min_hm3 ?? s.rezervuar.baslangic_hm3)}`)),
      girdi(on + "ortalama gelen su (m³/s)", al((s) => ort(s.giris_m3s))), girdi(on + "ortalama can suyu (m³/s)", al((s) => ort(s.can_suyu_m3s))), ...(i ? [girdi(on + "ulaşım süresi (saat)", al((s) => sayiYaz(s.ulasim_saat ?? 0)))] : []));
  }
  const farkli = girdiler.filter(([, d]) => new Set(d).size > 1), npv = h("tr", {}, h("td", {}, "NPV (milyon TL)"), liste.map(() => h("td", {}, "")));
  if (proje.ekonomi) dene(async () => {
    for (const [i, c] of liste.entries()) {
      const anahtar = c.id + JSON.stringify(proje.ekonomi) + modelMetni(c.model);
      if (!npvler.has(anahtar)) { npv.children[i + 1].textContent = "hesaplanıyor"; npvler.set(anahtar, await istek("ekonomi", { proje: { ...c.model, ekonomi: proje.ekonomi } }).then((e) => sayi(e.ana.npv_tl / MN, 1), () => "hesaplanamadı")); }
      npv.children[i + 1].textContent = npvler.get(anahtar);
    }
  })();
  const satir = (ad, f) => h("tr", {}, h("td", {}, ad), liste.map((c) => h("td", {}, f(c.sonuc))));
  return [h("h1", {}, "Çalışmaları karşılaştır"),
    h("div", { class: "kart tablo" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Sonuç"), liste.map((c) => h("th", {}, c.ad)))), h("tbody", {},
      satir("Gelir (TL)", (r) => sayi(r.ozet.gelir_tl)), satir("Enerji (MWh)", (r) => sayi(r.ozet.enerji_mwh, 1)), satir("Ortalama satış fiyatı (TL/MWh)", (r) => r.ozet.enerji_mwh > 0 ? sayi(r.ozet.gelir_tl / r.ozet.enerji_mwh) : "yok"), satir("Savaklanan su (hm³)", (r) => sayi(r.ozet.savak_hm3, 3)),
      satir("Düz işletmeye göre (TL)", (r) => r.duz.ihlal ? "sınırlara uymuyor" : "+" + sayi(r.ozet.gelir_tl - r.duz.gelir_tl)), proje.ekonomi && npv))),
    h("div", { class: "kart tablo" }, h("h2", {}, "Farklı girdiler"), farkli.length ? h("table", {}, h("tbody", {}, farkli.map(([ad, d]) => h("tr", {}, h("td", {}, ad), d.map((x) => h("td", {}, x)))))) : h("p", {}, "Tablodaki özet girdiler aynı. Fark, saatlik verinin dağılımında veya santral adlarında.")),
    proje.ekonomi && h("p", { class: "not" }, "NPV, bütün çalışmalarda aynı ekonomik girdilerle hesaplanır. Modeldeki değişiklik yatırımı da artırıyorsa (örneğin daha büyük türbin) bu fark NPV'ye girmez.")];
}

// ---- Ekonomi ekranı ----
function ekonomiEkrani() {
  const c = guncelMi(seciliCalisma()) ? seciliCalisma() : proje.calismalar.find(guncelMi) ?? seciliCalisma() ?? proje.calismalar.at(-1);
  if (!proje.ekonomi) return [h("h1", {}, "Ekonomik analiz"), h("p", {}, "Yatırım, gider ve vergi girdilerinden NPV, IRR, LCOE ve geri ödeme süresini hesaplar."),
    h("button", { class: "ana", onclick: () => {
      const mw = proje.santraller.reduce((a, s) => a + ekranlar.guc(s), 0), yil = proje.fiyat_tl_mwh.length * proje.adim_saat >= 8760;
      degistir(() => { proje.ekonomi = { yatirim_tl: [Math.round(mw * 40) * MN + (proje.harita?.baglanti_tl ?? 0)], omur_yil: 40, iskonto_orani: 0.08, sabit_gider_tl_yil: Math.round(mw) * MN, vergi_orani: 0.25, gelir_gerceklesme_orani: 0.85, ...(yil ? {} : { yila_olcekle: false }) }; });
      ciz(); bildir("Başlangıç değerleri uydurmadır, kendi değerlerinizi yazın.");
    } }, "Ekonomik analiz ekle")];
  const e = proje.ekonomi, sonuc = h("div", {});
  let sayac, sira = 0;
  const hesapla = async () => {
    const no = ++sira;
    if (!c) return sonuc.replaceChildren(h("p", { class: "bilgi" }, "Gelir için önce modeli çalıştırın."));
    try { const r = await istek("ekonomi", { proje: { ...c.model, ad: proje.ad, ekonomi: e } }); if (no === sira) sonuc.replaceChildren(...ekonomiSonucu(r, c)); }
    catch (x) { if (no === sira) sonuc.replaceChildren(h("p", { class: "bilgi hata" }, x.message)); }
  };
  const alan = (k, ek) => sayiAlani({ alt: 0, ...ek, deger: e[k], yaz: (x) => { if (x === null) delete e[k]; else e[k] = x; clearTimeout(sayac); sayac = setTimeout(hesapla, 200); } });
  const yatirim = [0, 1, 2].map((i) => sayiAlani({ ad: `Yatırım, ${i}. yıl`, birim: "mn TL", carpan: MN, alt: 0, bos: i > 0, deger: e.yatirim_tl[i],
    yaz: (x) => { const d = [0, 1, 2].map((j) => j === i ? x ?? 0 : e.yatirim_tl[j] ?? 0); while (d.length > 1 && !d.at(-1)) d.pop(); e.yatirim_tl = e.yatirim_tl.length > 3 ? [...d, ...e.yatirim_tl.slice(3)] : d; hesapla(); } }));
  const yen = e.yenileme_tl?.[0] ?? [null, null], yenYaz = (i) => (x) => { yen[i] = x; if (yen[0] && yen[1]) e.yenileme_tl = [[yen[0], yen[1]], ...(e.yenileme_tl ?? []).slice(1)]; else if ((e.yenileme_tl?.length ?? 0) <= 1) delete e.yenileme_tl; hesapla(); };
  const kisaDonem = (c?.model.fiyat_tl_mwh.length ?? proje.fiyat_tl_mwh.length) * (c?.model.adim_saat ?? proje.adim_saat) < 8760;
  const olcekle = h("input", { type: "checkbox", checked: e.yila_olcekle === true, onchange: () => { degistir(() => { e.yila_olcekle = olcekle.checked; }); hesapla(); } });
  hesapla();
  return [h("h1", {}, "Ekonomik analiz"),
    h("p", { class: "not" }, "Tutarlar bugünün parasıyla ve enflasyonsuz yazılır; iskonto oranı da reeldir."),
    c && !guncelMi(c) && h("p", { class: "bilgi" }, `Model ${c.ad} sonucundan sonra değişti. Aşağıdaki gelir hâlâ ${c.ad} sonucundan geliyor; yenilemek için Çalıştır düğmesine basın.`),
    h("div", { style: "display:flex;flex-wrap:wrap;gap:14px;align-items:flex-start" },
      h("section", { class: "kart", style: "flex:1 1 330px;max-width:430px" }, h("h2", {}, "Girdiler"), ...yatirim,
        alan("omur_yil", { ad: "İşletme süresi", birim: "yıl", alt: 1, ust: 200, tam: true }), alan("iskonto_orani", { ad: "Reel iskonto oranı", birim: "%", carpan: 0.01, ust: 100 }),
        alan("gelir_gerceklesme_orani", { ad: "Gelir gerçekleşme oranı", birim: "%", carpan: 0.01, alt: 1, ust: 100, ipucu: "Plan fiyatı önceden bilir. Gerçekte bu gelirin ne kadarına ulaşılacağı sizin varsayımınızdır." }),
        alan("sabit_gider_tl_yil", { ad: "Yıllık sabit gider", birim: "mn TL", carpan: MN }), alan("degisken_gider_tl_mwh", { ad: "Değişken gider", birim: "TL/MWh", bos: true }),
        alan("vergi_orani", { ad: "Vergi oranı", birim: "%", carpan: 0.01, ust: 99, bos: true }), alan("amortisman_yil", { ad: "Amortisman süresi", birim: "yıl", alt: 1, tam: true, bos: true }), alan("hurda_tl", { ad: "Hurda değeri", birim: "mn TL", carpan: MN, bos: true }),
        sayiAlani({ ad: "Yenileme yılı", birim: "yıl", alt: 1, tam: true, bos: true, deger: yen[0], yaz: yenYaz(0) }), sayiAlani({ ad: "Yenileme tutarı", birim: "mn TL", carpan: MN, alt: 0, bos: true, deger: yen[1], yaz: yenYaz(1) }),
        kisaDonem && h("label", { class: "kutu" }, olcekle, h("span", {}, "Bir yıldan kısa dönemin sonucunu bir yıla oranla. Mevsimleri temsil etmeyebilir."))),
      h("div", { style: "flex:3 1 480px;min-width:0" }, sonuc))];
}
function ekonomiSonucu(r, c) {
  const a = r.ana, yil = (x) => x === null ? "ödemiyor" : sayi(x, 1), duz = r.duz_npv_tl;
  let toplam = 0;
  const seri = a.net_tl.map((x) => (toplam += x) / MN);
  return [
    h("section", { class: "kart" }, h("h2", {}, a.npv_tl > 0 ? "Proje bu girdilerle değer yaratıyor" : "Proje bu girdilerle değer yaratmıyor"),
      h("div", { class: "olculer" }, olcu("NPV", sayi(a.npv_tl / MN, 1), "milyon TL"), olcu("IRR", a.irr === null ? "yok" : "%" + sayi(100 * a.irr, 1), ""), olcu("LCOE", a.lcoe_tl_mwh === null ? "yok" : sayi(a.lcoe_tl_mwh), "TL/MWh"), olcu("Geri ödeme", yil(a.geri_odeme_yil), a.geri_odeme_yil === null ? "" : "yıl")),
      h("p", { class: "not" }, `Gelir ${c.ad} sonucundan: yılda ${sayi(r.yillik_enerji_mwh / 1000, 1)} GWh, ortalama ${sayi(r.ortalama_fiyat_tl_mwh)} TL/MWh. ` + (duz === null ? "" : `Suyu bekletmeden işletmede NPV ${sayi(duz / MN, 1)} milyon TL.`)),
      [...r.notlar, a.irr_notu].filter(Boolean).map((n) => h("p", { class: "not" }, n))),
    h("section", { class: "kart" }, h("h2", {}, "Birikimli nakit akışı, milyon TL"), birikim(seri)),
    h("section", { class: "kart" }, h("h2", {}, "Hangi girdi sonucu en çok oynatıyor?"), h("p", { class: "not aciklama" }, "Her girdi tek başına değişince NPV, milyon TL. ", h("i", { style: "background:#c2510c" }), "%20 azalınca  ", h("i", { style: "background:#1a78a0" }), "%20 artınca"), tornado(r.duyarlilik, a.npv_tl)),
    h("details", { class: "kart" }, h("summary", {}, "Yıl yıl nakit akışı, milyon TL"), h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Yıl", "Yatırım", "Gelir", "Gider", "Yenileme", "Vergi", "Hurda", "Net"].map((b) => h("th", {}, b)))),
      h("tbody", {}, a.yillar.map((y, i) => h("tr", {}, h("td", {}, `${y.yil}`), [y.yatirim_tl, y.gelir_tl, y.isletme_tl, y.yenileme_tl, y.vergi_tl, y.hurda_tl, a.net_tl[i]].map((x) => h("td", {}, sayi(x / MN, 1))))))))),
  ];
}

// ---- Proje dosyaları ----
function projeyiAc(p, ad = null) {
  projeNo++; proje = p; kayitliAd = ad; gecmis.length = 0; npvler.clear();
  secili = 0; veriSayfasi = 0; kiyas = null; calisma = p.calismalar.at(-1)?.id ?? null; saat = calisma ? enKazancli(seciliCalisma().sonuc) : 0;
  gorunum = calisma ? "sonuc" : p.yol === "islet" ? "takvim" : "genel"; kayitli = ad ? JSON.stringify(p) : "";
  $("#proje-adi").value = p.ad; ciz(); degisti();
}
async function kaybolmasin() {
  if (JSON.stringify(proje) === kayitli || (!anlamli(proje) && !gecmis.length)) return true;
  const c = await soru("Değişiklikler kaydedilsin mi?", `${proje.ad} projesinde kaydedilmemiş değişiklikler var.`, [["Vazgeç", null], ["Kaydetmeden devam et", "at"], ["Kaydet", "kaydet", true]]);
  return c === "at" || (c === "kaydet" && await kaydet());
}
async function kaydet() {
  let r = await istek("kaydet", { proje, uzerine_yaz: kayitliAd === proje.ad });
  if (r.var) {
    if (!await soru("Üzerine yazılsın mı?", `${r.ad} adında kayıtlı bir proje var. Ayrı saklamak için vazgeçip proje adını değiştirin.`, [["Vazgeç", false], ["Üzerine yaz", true, true]])) return false;
    r = await istek("kaydet", { proje, uzerine_yaz: true });
  }
  kayitliAd = proje.ad; kayitli = JSON.stringify(proje); bildir(`Kaydedildi: ${r.yol}`);
  return true;
}
async function projeSec(yeni) {
  const kayitlar = yeni ? [] : await istek("projeler");
  const dosya = h("input", { type: "file", accept: ".json,application/json", hidden: true });
  const secim = await soru(yeni ? "Örnek proje" : "Proje aç", [
    ...(yeni ? [] : [h("b", {}, "Kayıtlı projeler"), (kapat) => h("div", { class: "liste" }, kayitlar.length ? kayitlar.map((k) => h("button", { onclick: () => kapat({ ac: k.ad }) }, k.ad)) : h("p", { class: "not" }, "Henüz kayıtlı proje yok."))]),
    h("b", {}, "Örnekler"), (kapat) => h("div", { class: "liste" }, acilis.ornekler.map((o) => h("button", { onclick: () => kapat({ ornek: o.kod }) }, o.ad))),
    h("p", { class: "not" }, "Örneklerdeki bütün veriler sentetiktir."), dosya,
    (kapat) => { dosya.onchange = () => kapat({ dosya: dosya.files[0] }); return yeni ? "" : h("button", { class: "sade", onclick: () => dosya.click() }, "Başka bir klasörden proje dosyası aç"); },
  ], [["Vazgeç", null]]);
  if (!secim || !await kaybolmasin()) return;
  if (secim.ornek) projeyiAc(await istek("ornek", { kod: secim.ornek }));
  else if (secim.ac) { const p = await istek("ac", { ad: secim.ac }); projeyiAc(p, p.ad); }
  else {
    let p;
    try { p = JSON.parse(await secim.dosya.text()); } catch { throw new Error("Seçilen dosya bir HES Planlayıcı projesi değil."); }
    projeyiAc(await istek("denetle", { proje: p }));
  }
}
async function raporCikar() {
  if (hataliAlanlar.size) return durumYaz();
  if (!proje.calismalar.some(guncelMi)) { await calistir(); if (!proje.calismalar.some(guncelMi)) return; }
  bildir("Rapor hazırlanıyor");
  const r = await istek("disa_aktar", { proje: { ...proje, calismalar: [] }, goster: true });
  bildir(`Rapor ve Excel dosyaları yazıldı: ${r.klasor}`);
}

const haritaCiz = () => haritaEkrani({ anahtar: ANAHTAR, projeNo, proje: () => proje, istek, degistir: (is) => { degistir(is); agac(); }, bildir, dene, sayiAlani, sayiOku, soru, isletmeyeAl: dene(baslangic.isletmeyeAl), git: (g) => { secili = 0; git(g)(); } });
const sifirla = () => { secili = 0; $("#proje-adi").value = proje.ad; };
let devamEdilecek = null;
async function yeniYol(yol, ekran) {
  if (!await kaybolmasin()) return false;
  projeyiAc({ ...JSON.parse(JSON.stringify(acilis.yeni)), yol });
  if (ekran === "sihirbaz") ekranlar.sihirbazAc(); else git(ekran)();
  return true;
}
function baslangicaDon() { devamEdilecek = anlamli(proje) ? proje : null; gorunum = "baslangic"; ciz(); }
const anlamli = (p) => p && (p.calismalar.length > 0 || p.harita || p.ptf || p.ad !== acilis.yeni.ad || modelMetni(p) !== modelMetni(acilis.yeni));
const ortak = { projeNo: () => projeNo, proje: () => proje, secili: () => secili, gorunum: () => gorunum, acilis: () => acilis, istek, degistir, bildir, dene, sayiAlani, sayiOku, soru, ciz: () => ciz(), agac, git: (g) => git(g)(), calistir: dene(calistir), sifirla, yeniYol, projeSec, sonProje: () => devamEdilecek, devam: () => { gorunum = calisma ? "sonuc" : proje.yol === "islet" ? "takvim" : "genel"; ciz(); }, makineKarti, boruKarti, ustSantral, TURBINLER, turbinAdi };
ekranlar.bagla(ortak); takvim.bagla(ortak); taskin.bagla(ortak); baslangic.bagla(ortak);

let cizSirasi = 0;
async function ciz() {
  const no = ++cizSirasi;
  hataliAlanlar.clear();  // ekran geçerli değerlerle yeniden çizilir
  agac();
  document.body.classList.toggle("acilis", gorunum === "baslangic");
  const ekran = { baslangic: baslangic.baslangicEkrani, genel: ekranlar.genelEkrani, sihirbaz: ekranlar.sihirbazEkrani, hidroloji: ekranlar.hidrolojiEkrani, baraj: ekranlar.barajEkrani, suyolu: ekranlar.suyoluEkrani, turbin: ekranlar.turbinEkrani, sebeke: ekranlar.sebekeEkrani, izin: ekranlar.izinEkrani, fizibilite: ekranlar.fizibiliteEkrani, tasarim: ekranlar.tasarimEkrani, takvim: takvim.takvimEkrani, taskin: taskin.taskinEkrani, veri: veriEkrani, ptf: ptfEkrani, harita: haritaCiz, ekonomi: ekonomiEkrani, sonuc: sonucEkrani, kiyas: kiyasEkrani }[gorunum];
  const icerik = await ekran();
  if (no !== cizSirasi) return;
  const odak = document.activeElement?.closest("main") && document.activeElement.id;  // sekme tuşuyla ilerlerken yer kaybolmasın
  $("main").replaceChildren(...icerik.flat().filter(Boolean), ...[gorunum !== "harita" && baslangic.adimCubugu(gorunum)].filter(Boolean)); if (gorunum === "baslangic") bildir("Araştırma ve eğitim içindir."); else durumYaz();
  if (odak) { const el = document.getElementById(odak); el?.focus({ preventScroll: true }); el?.select?.(); }
}

const isler = { baslangic: baslangicaDon, yeni: baslangicaDon, ac: () => projeSec(false), kaydet, geri: geriAl, rapor: raporCikar };
for (const d of document.querySelectorAll("[data-is]")) d.addEventListener("click", dene(isler[d.dataset.is]));
$("#calistir").addEventListener("click", dene(calistir));
$("#proje-adi").addEventListener("change", (o) => { const ad = o.target.value.trim(); if (ad) degistir(() => { proje.ad = ad; }); else o.target.value = proje.ad; });
addEventListener("keydown", (o) => {
  if (!o.ctrlKey || $("dialog").open || gorunum === "baslangic") return;
  const is = { s: kaydet, Enter: calistir }[o.key];
  if (is) { o.preventDefault(); document.activeElement?.blur(); dene(is)(); }
});
setInterval(() => istek("nabiz").catch(() => {}), 60000);
acilis = await istek("acilis");
projeyiAc(acilis.son ?? JSON.parse(JSON.stringify(acilis.yeni)));
baslangicaDon();
document.body.dataset.hazir = "1";
