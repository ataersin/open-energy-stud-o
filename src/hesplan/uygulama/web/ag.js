// Santral ağı: santralleri ve aralarındaki su yollarını sürükleyerek kurma, sonuçta aynı çizimin canlı hâli.
// Çizim modelin kendisini gösterir, ayrı kopya tutmaz. Kurallar: docs/kararlar/0039-havza-agi.md
import { h, s, sayi } from "./grafik.js";
import { baslik, debiYaz, guc, kart, not, ort, suyuYay, tesis } from "./ekranlar.js";
import { bag, bagla as suyuBagla, baglar, bagYaz, engel, yerlestir } from "./topoloji.js";
import { birimli, birimi, basligi } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const EN = 200, BOY = 104, ARA_X = 310, ARA_Y = 150, PAY = 40;
let bakis = null, bakisYeri = "", seciliYol = null;  // görünen alan {x, y, w, h}; seçili bağlantının üst santrali

const yerleri = (p) => { const oto = yerlestir(p); return p.santraller.map((_, i) => p.tesisler?.[i]?.sema_yeri ?? [oto[i][0] * ARA_X, oto[i][1] * ARA_Y]); };
const egriYol = ([x1, y1], [x2, y2]) => { const d = Math.max(40, Math.abs(x2 - x1) / 2); return `M${x1} ${y1}C${x1 + d} ${y1} ${x2 - d} ${y2} ${x2} ${y2}`; };
const cikis = ([x, y]) => [x + EN, y + 78], giris = ([x, y]) => [x, y + 48];
const kisa = (ad) => ad.length > 24 ? ad.slice(0, 23) + "…" : ad;
const kapsa = (yer) => { const xs = yer.map((a) => a[0]), ys = yer.map((a) => a[1]), x = Math.min(...xs) - PAY, y = Math.min(...ys) - PAY; return { x, y, w: Math.max(...xs) + EN + PAY - x, h: Math.max(...ys) + BOY + PAY - y }; };

// Bir santral: göl, gövde, savak, cebri boru, türbin ve şebeke hattı
function dugum(ad, i, ek = {}) {
  const kirp = `ag-gol-${i}`, su = s("rect", { x: 8, width: 78, fill: "#1f6fb5", "clip-path": `url(#${kirp})` }), yazi = [0, 1].map((k) => s("text", { x: 112, y: 40 + 14 * k }));
  const boru = s("path", { d: "M84 58L128 84", fill: "none", stroke: "#1f6fb5" }), savak = s("path", { d: "M82 34C104 40 104 92 128 96H200", fill: "none", stroke: "#58a6d8", "stroke-width": 3, "stroke-dasharray": "5 4" });
  const g = s("g", { class: "ag-dugum", "data-dugum": i, ...ek },
    s("clipPath", { id: kirp }, s("path", { d: "M8 30H86V84L8 60Z" })), s("rect", { class: "cerceve", width: EN, height: BOY, rx: 7 }),
    s("path", { d: "M8 30H86V84L8 60Z", fill: "#dde8f2" }, s("title", {}, "Göl")), su, savak, boru,
    s("path", { d: "M80 26H90L104 88H80Z", fill: "#b9c3cf", stroke: "#7d8a99" }, s("title", {}, "Gövde ve savak")),
    s("circle", { cx: 134, cy: 82, r: 9, fill: "#fff", stroke: "#1d3f66", "stroke-width": 2 }, s("title", {}, "Türbin ve jeneratör")), s("path", { d: "M136 75l-5 8h4l-1 6 5-8h-4z", fill: "#c2510c" }),
    s("path", { d: "M143 78H200", fill: "none", stroke: "#1f6fb5", "stroke-width": 3 }),
    s("text", { class: "ad", x: 10, y: 19 }, kisa(ad)), ...yazi);
  const guncelle = ({ doluluk, debi, savak: q, yazilar }) => {
    const y = 84 - 54 * Math.min(1, Math.max(0, doluluk));
    su.setAttribute("y", y); su.setAttribute("height", 86 - y); boru.setAttribute("stroke-width", 2 + 5 * debi); boru.setAttribute("stroke", debi > 0 ? "#1f6fb5" : "#9fb3ba");
    savak.style.display = q > 1e-6 ? "" : "none"; yazi.forEach((t, k) => { t.textContent = yazilar[k] ?? ""; });
  };
  return { g, guncelle };
}
const okBasi = () => s("defs", {}, s("marker", { id: "ag-ok", viewBox: "0 0 10 10", refX: 9, refY: 5, markerUnits: "userSpaceOnUse", markerWidth: 16, markerHeight: 16, orient: "auto" }, s("path", { d: "M0 0L10 5L0 10Z", fill: "#1f6fb5" })));
const sureYaz = (b) => b.ulasim_saat ? `${sayi(b.ulasim_saat, b.ulasim_saat % 1 ? 2 : 0)} saat` : "hemen";
function yolCiz(b, yer) {
  const cizgi = s("path", { class: "ag-yol", "marker-end": "url(#ag-ok)" }), genis = s("path", { class: "ag-yol-tut" }), yazi = s("text", { "text-anchor": "middle" }, sureYaz(b));
  const g = s("g", { class: "ag-bag", "data-bag": b.ust }, genis, cizgi, yazi);
  const guncelle = () => { const a = cikis(yer[b.ust]), z = giris(yer[b.alt]), d = egriYol(a, z); cizgi.setAttribute("d", d); genis.setAttribute("d", d); yazi.setAttribute("x", (a[0] + z[0]) / 2); yazi.setAttribute("y", (a[1] + z[1]) / 2 + 4); };
  guncelle();
  return { g, guncelle, b };
}
// Sonuç ekranındaki canlı şema. durum(i): {doluluk 0-1, debi 0-1, savak, yazilar}
export function agSemasi(p, durum) {
  const oto = yerlestir(p), yer = p.santraller.map((_, i) => [oto[i][0] * ARA_X, oto[i][1] * ARA_Y]), d = p.santraller.map((x, i) => dugum(x.ad, i, { transform: `translate(${yer[i]})` })), k = kapsa(yer);
  const guncelle = (f) => d.forEach((x, i) => x.guncelle(f(i)));
  guncelle(durum);
  return { el: s("svg", { class: "ag ag-sonuc", viewBox: `${k.x} ${k.y} ${k.w} ${k.h}`, role: "img", "aria-label": "Santral ağı" }, okBasi(), baglar(p).map((b) => yolCiz(b, yer).g), d.map((x) => x.g)), guncelle };
}

// ---- Düzenleme ----
async function yoluDegistir(ust, alt) {  // alt: null ise su modelin dışına akar
  const p = u.proje(), eski = bag(p, ust);
  if ((eski?.alt ?? null) === alt) return;
  const e = alt === null ? null : engel(p, ust, alt);
  if (e) { await u.ciz(); return u.bildir(e, true); }
  p.santraller.forEach((_, i) => tesis(i));  // toplam akışlar bağlantı değişmeden önce bilinsin
  u.degistir(() => { suyuBagla(p, ust, alt, eski ? {} : { gecmis_birakilan_m3s: +ort(tesis(ust).akis_m3s).toPrecision(5) }); if (eski) suyuYay(eski.alt, true); if (alt !== null) suyuYay(alt, true); });
  seciliYol = alt === null ? null : ust; await u.ciz();
  u.bildir(alt === null ? `${p.santraller[ust].ad} suyunu artık modelin dışına bırakıyor.` : `${p.santraller[ust].ad} suyunu ${p.santraller[alt].ad} gölüne bırakıyor. Suyun ulaşım süresini yazın.`);
}
function cizim(p) {
  const yer = yerleri(p), secili = u.secili(), dugumler = p.santraller.map((x, i) => {
    const d = dugum(x.ad, i, { class: `ag-dugum${i === secili && seciliYol === null ? " secili" : ""}`, transform: `translate(${yer[i]})`, tabindex: 0, role: "button", "aria-label": x.ad, "aria-pressed": String(i === secili && seciliYol === null), onkeydown: (o) => { if (o.key === "Enter" || o.key === " ") { o.preventDefault(); sec(i); } } }), r = x.rezervuar;
    d.guncelle({ doluluk: r.baslangic_hm3 / (r.maks_hm3 || 1), debi: 0.6, savak: 1, yazilar: [`${birimli(guc(x), "MW", 1)}`, `${sayi(x.santral.net_dusu_m, 1)} m düşü`] });
    d.g.append(s("circle", { class: "ag-cikis", "data-cikis": i, cx: EN, cy: 78, r: 8 }, s("title", {}, "Suyu başka bir santrale bağlamak için sürükleyin")));
    return d;
  }), yollar = baglar(p).map((b) => yolCiz(b, yer)), lastik = s("path", { class: "ag-lastik" });
  for (const y of yollar) if (y.b.ust === seciliYol) y.g.classList.add("secili");
  const svg = s("svg", { class: "ag", role: "group", "aria-label": "Santral ağı" }, okBasi(), yollar.map((y) => y.g), dugumler.map((d) => d.g), lastik);
  const kutu = () => svg.setAttribute("viewBox", `${bakis.x} ${bakis.y} ${bakis.w} ${bakis.h}`), nokta = (o) => { const m = svg.getScreenCTM().inverse(), q = new DOMPoint(o.clientX, o.clientY).matrixTransform(m); return [q.x, q.y]; };
  const buyut = (k, [cx, cy] = [bakis.x + bakis.w / 2, bakis.y + bakis.h / 2]) => { const w = Math.min(8000, Math.max(250, bakis.w * k)), o = w / bakis.w; bakis = { x: cx - (cx - bakis.x) * o, y: cy - (cy - bakis.y) * o, w, h: bakis.h * o }; kutu(); };
  const sigdir = () => { const k = kapsa(yer), w = Math.max(k.w, 700), y = Math.max(k.h, 300); bakis = { x: k.x - (w - k.w) / 2, y: k.y - (y - k.h) / 2, w, h: y }; };
  function sec(i) { seciliYol = null; u.santralSec(i); }
  if (!bakis || bakisYeri !== `${u.projeNo()}|${p.santraller.length}`) { sigdir(); bakisYeri = `${u.projeNo()}|${p.santraller.length}`; }
  kutu();

  let is = null;  // süren sürükleme: {tur: "tasi" | "bagla" | "kaydir", ...}
  svg.addEventListener("pointerdown", (o) => {
    if (o.button) return;
    const c = o.target.closest("[data-cikis]"), b = o.target.closest("[data-bag]"), d = o.target.closest("[data-dugum]"), q = nokta(o);
    is = c ? { tur: "bagla", i: +c.dataset.cikis } : d ? { tur: "tasi", i: +d.dataset.dugum, bas: [...yer[+d.dataset.dugum]] } : { tur: "kaydir", bag: b && +b.dataset.bag, bakis: { ...bakis } };
    Object.assign(is, { q, ekran: [o.clientX, o.clientY], oynadi: false });
    svg.setPointerCapture(o.pointerId);
  });
  svg.addEventListener("pointermove", (o) => {
    if (!is) return;
    if (!is.oynadi && Math.hypot(o.clientX - is.ekran[0], o.clientY - is.ekran[1]) < 4) return;
    is.oynadi = true;
    const q = nokta(o);
    if (is.tur === "tasi") {
      yer[is.i] = [Math.round((is.bas[0] + q[0] - is.q[0]) / 10) * 10, Math.round((is.bas[1] + q[1] - is.q[1]) / 10) * 10];
      dugumler[is.i].g.setAttribute("transform", `translate(${yer[is.i]})`); yollar.forEach((y) => y.guncelle());
    } else if (is.tur === "bagla") {
      lastik.setAttribute("d", egriYol(cikis(yer[is.i]), q));
      const ustu = hedef(o); dugumler.forEach((d, j) => { d.g.classList.toggle("olur", j === ustu && !engel(p, is.i, j)); d.g.classList.toggle("olmaz", j === ustu && j !== is.i && !!engel(p, is.i, j)); });
    } else { const r = is.bakis.w / svg.getBoundingClientRect().width; bakis = { ...is.bakis, x: is.bakis.x - (o.clientX - is.ekran[0]) * r, y: is.bakis.y - (o.clientY - is.ekran[1]) * r }; kutu(); }
  });
  const hedef = (o) => { const e = document.elementsFromPoint(o.clientX, o.clientY).map((x) => x.closest?.("[data-dugum]")).find(Boolean); return e ? +e.dataset.dugum : null; };
  svg.addEventListener("pointerup", (o) => {
    const x = is; is = null;
    if (!x) return;
    if (!x.oynadi) { if (x.tur !== "kaydir") return sec(x.i); if (x.bag !== null) { seciliYol = x.bag; u.ciz(); } return; }
    if (x.tur === "tasi") { u.degistir(() => { yer.forEach((y, i) => { tesis(i).sema_yeri = y; }); }); return u.ciz(); }
    if (x.tur === "bagla") { const j = hedef(o); lastik.removeAttribute("d"); if (j !== null && j !== x.i) yoluDegistir(x.i, j); else u.ciz(); }
  });
  svg.addEventListener("pointercancel", () => { is = null; u.ciz(); });
  svg.addEventListener("wheel", (o) => { o.preventDefault(); buyut(o.deltaY > 0 ? 1.15 : 1 / 1.15, nokta(o)); }, { passive: false });
  return { svg, buyut, sigdir: () => { sigdir(); kutu(); } };
}
const yolAlanlari = (p, b) => [
  u.sayiAlani({ ad: "Suyun ulaşım süresi", birim: "saat", alt: 0, deger: b.ulasim_saat, ipucu: `Hesap adımının (${sayi(p.adim_saat, 2)} saat) katı olmalı.`, yaz: (x) => { bagYaz(p, b.ust, "ulasim_saat", x); setTimeout(u.ciz, 0); } }),
  Array.isArray(b.gecmis_birakilan_m3s) ? not("Dönemden önce bırakılan debi, dosyada adım adım verilmiş.") : u.sayiAlani({ ad: "Dönemden önce bırakılan", birim: "m³/s", alt: 0, deger: b.gecmis_birakilan_m3s, ipucu: `${p.santraller[b.ust].ad} dönem başlamadan önce bu debiyi bırakmış sayılır; bu su ilk saatlerde ulaşır.`, yaz: (x) => { bagYaz(p, b.ust, "gecmis_birakilan_m3s", x); } })];
// Santral ekranlarında: bu santrale gelen su yolları
export function gelenYollar(i) {
  const p = u.proje(), l = baglar(p).filter((b) => b.alt === i);
  return l.length ? h("section", { class: "kart" }, h("h2", {}, "Üst santralden gelen su"), ...l.flatMap((b) => [l.length > 1 && h("h3", {}, p.santraller[b.ust].ad), ...yolAlanlari(p, b)]), not("Bu su, üst santral dönem başlamadan önce bıraktığı için ilk saatlerde buraya ulaşır.")) : null;
}
function ozellikler(p) {
  if (seciliYol !== null && bag(p, seciliYol)) {
    const b = bag(p, seciliYol);
    return kart("Su yolu", h("p", {}, h("b", {}, p.santraller[b.ust].ad), " suyunu ", h("b", {}, p.santraller[b.alt].ad), " gölüne bırakıyor."), ...yolAlanlari(p, b), not("Türbinden geçen, savaklanan ve can suyu olarak bırakılan suyun hepsi bu yoldan gider. Yolda kayıp sayılmaz."), h("button", { onclick: () => yoluDegistir(b.ust, null) }, "Bağlantıyı kaldır"));
  }
  const i = u.secili(), x = p.santraller[i], b = bag(p, i), t = tesis(i), kendi = ort(x.giris_m3s), ust = baglar(p).filter((y) => y.alt === i).map((y) => p.santraller[y.ust].ad);
  const sec = h("select", { id: "ag-hedef", onchange: () => yoluDegistir(i, sec.value === "" ? null : +sec.value) }, h("option", { value: "", selected: !b }, "Akarsuya, modelin dışına"), p.santraller.map((y, j) => j !== i && !engel(p, i, j) && h("option", { value: j, selected: b?.alt === j }, y.ad)));
  const parca = (ad, deger, ekran) => h("li", {}, h("button", { class: "sade", onclick: () => u.git(ekran) }, ad), h("span", {}, deger));
  return kart(x.ad, h("div", { class: "alan genis" }, h("label", { for: "ag-hedef" }, "Suyunu nereye bırakıyor?"), sec), ...(b ? yolAlanlari(p, b) : []),
    h("ul", { class: "ag-parcalar" }, parca("Gövde ve göl", `${birimli(x.rezervuar.maks_hm3, "hm³", 2)}`, "baraj"), parca("Cebri boru", x.santral.makine?.boru_capi_m ? `${sayi(x.santral.makine.boru_capi_m, 2)} m çap` : "yazılmadı", "suyolu"), parca("Türbin ve jeneratör", `${debiYaz(x.santral.turbin_maks_m3s)} ${birimi("m³/s")}, ${birimli(guc(x), "MW", 1)}`, "turbin"), parca("Şebeke bağlantısı", `${sayi(t.hat.kv, 1)} kV, ${sayi(t.hat.km, 1)} km`, "sebeke"), parca("Kendi havzasından gelen su", `dönemde ${debiYaz(kendi)} ${birimi("m³/s")}`, "hidroloji")),
    ust.length > 0 && not(`Ayrıca ${ust.join(" ve ")} ${ust.length > 1 ? "santrallerinin" : "santralinin"} bıraktığı su gelir. Yılın toplam ortalaması ${debiYaz(ort(t.akis_m3s))} ${birimi("m³/s")}.`),
    h("div", { class: "ust" }, h("button", { onclick: () => u.santralEkle(true) }, "Üstüne yan kol ekle"), h("button", { onclick: () => u.santralEkle() }, "En alta santral ekle"), p.santraller.length > 1 && h("button", { class: "sade", onclick: () => u.santralSil() }, "Santrali sil")));
}
// Bütün santraller tek bakışta; satıra basınca santral seçilir
function santralTablosu(p) {
  if (p.santraller.length < 2) return null;
  const satir = (x, i) => h("tr", { class: i === u.secili() ? "secili" : null }, h("td", {}, h("button", { class: "sade", onclick: () => { seciliYol = null; u.santralSec(i); } }, x.ad)), h("td", {}, sayi(guc(x), 1)), h("td", {}, sayi(x.santral.net_dusu_m, 1)), h("td", {}, debiYaz(x.santral.turbin_maks_m3s)), h("td", {}, sayi(x.rezervuar.maks_hm3, 2)), h("td", {}, debiYaz(ort(tesis(i).akis_m3s))), h("td", { class: "yazi" }, p.santraller[bag(p, i)?.alt]?.ad ?? "modelin dışına"));
  return kart("Bütün santraller", h("div", { class: "tablo" }, h("table", { id: "ag-tablo" }, h("thead", {}, h("tr", {}, ["Santral", "Güç MW", "Düşü m", "Türbin m³/s", "Göl hm³", "Yıllık ortalama su m³/s", "Suyunu bıraktığı yer"].map((ad, i) => h("th", { class: i === 6 ? "yazi" : null }, basligi(ad))))), h("tbody", {}, p.santraller.map(satir)))));
}
export function agEkrani() {
  const p = u.proje();
  p.santraller.forEach((_, i) => tesis(i));
  if (seciliYol !== null && !bag(p, seciliYol)) seciliYol = null;
  const c = cizim(p);
  return [baslik("genel", "Santral ağı"),
    h("div", { class: "ag-masa" },
    h("section", { class: "kart ag-kart" }, h("div", { class: "ust" }, h("div", { class: "secmeli" }, h("button", { "aria-label": "Yakınlaştır", onclick: () => c.buyut(1 / 1.25) }, "+"), h("button", { "aria-label": "Uzaklaştır", onclick: () => c.buyut(1.25) }, "−"), h("button", { onclick: c.sigdir }, "Sığdır")), h("button", { onclick: () => { u.degistir(() => p.tesisler.forEach((t) => { delete t.sema_yeri; })); bakis = null; u.ciz(); } }, "Kendiliğinden diz")), c.svg,
      not("Su soldan sağa akar. Santrali sürükleyip taşıyın. Sağ kenarındaki daireyi başka bir santralin üstüne sürükleyince suyunu ona bırakır. Hesap bu çizimdeki bağlantıları kullanır.")),
    h("div", {}, ozellikler(p))),
    santralTablosu(p),
    not("Birden çok kol bir santralde birleşebilir. Bir santralin suyunu iki yere ayırması, kendi üstüne dönen su yolu ve pompalı depolama desteklenmez.")];
}
