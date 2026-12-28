// Üst menü, araç çubuğu, klavye kısayolları ve komut arama. Hepsi aynı komut listesini kullanır.
import { EKRANLAR, ESKI_ADLAR } from "./baslangic.js";
import { h } from "./grafik.js";
import * as gunluk from "./gunluk.js";
import * as kilavuz from "./kilavuz.js";
import { ikon } from "./ikon.js";
import { AGAC, grupEkranlari } from "./kabuk.js";
import * as sekmeler from "./sekmeler.js";
import { acikMi } from "./temel.js";
import * as yenilikler from "./yenilikler.js";
import * as dil from "./dil.js";

const $ = (secici) => document.querySelector(secici);
const TEMALAR = { sistem: "Bilgisayarın ayarına uy", acik: "Açık tema", koyu: "Koyu tema" };
const KOYU = matchMedia("(prefers-color-scheme: dark)");
let u, tema = "sistem", tercihler = {};

const projede = () => u.gorunum() !== "baslangic", kurulu = () => projede() && !u.proje().taslak;
const hesap = (tur) => ({ ad: u.HESAPLAR[tur], is: () => u.hesapla(tur), acik: () => kurulu() && !u.surenVar() });
// kod: {ad, tus, is, acik, simge, secili}. acik yoksa komut her zaman kullanılabilir.
let KOMUTLAR = {};
function komutlariKur() {
  const i = u.isler;
  KOMUTLAR = {
    yeni: { ad: "Yeni çalışma", is: i.baslangic, simge: "yeni" },
    ac: { ad: "Proje aç", kisa: "Aç", tus: "Ctrl+O", is: i.ac, simge: "ac" },
    ornek: { ad: "Örnek proje aç", is: i.ornek },
    kaydet: { ad: "Kaydet", tus: "Ctrl+S", is: i.kaydet, acik: projede, simge: "kaydet" },
    paylas: { ad: "Projeyi tek dosya olarak paylaş", is: i.paylas, acik: kurulu },
    veriAl: { ad: "Excel veya CSV'den veri al", is: i.veriAl, acik: kurulu },
    rapor: { ad: "Rapor oluştur", kisa: "Rapor", tus: "Ctrl+P", is: i.rapor, acik: projede, simge: "rapor" },
    geri: { ad: "Geri al", tus: "Ctrl+Z", is: i.geri, acik: () => projede() && u.geriVar(), simge: "geri" },
    yinele: { ad: "Yinele", tus: "Ctrl+Y", is: i.yinele, acik: () => projede() && u.ileriVar(), simge: "yinele" },
    ara: { ad: "Komut veya ekran ara", tus: "Ctrl+K", is: komutAra },
    calistir: { ad: "Seçili hesabı çalıştır", kisa: "Hesabı başlat", tus: "F5", is: i.calistir, acik: () => projede() && !u.surenVar(), simge: "calistir" },
    durdur: { ad: "Süren hesabı durdur", kisa: "Hesabı kes", tus: "Shift+F5", is: i.durdur, acik: () => u.surenVar(), simge: "durdur" },
    gun1: hesap("gun1"), gun3: hesap("gun3"), gun7: hesap("gun7"), gun30: hesap("gun30"), optimize: hesap("optimizasyon"), karar: hesap("karar"), saatlik: hesap("saatlik"),
    toplu: { ad: "Bütün senaryoları çöz", is: () => u.topluCoz(u.proje().senaryolar), acik: () => kurulu() && !u.surenVar() },
    santralEkle: { ad: "En alta santral ekle", is: () => u.santralEkle(), acik: kurulu },
    santralSil: { ad: "Seçili santrali sil", is: () => u.santralSil(), acik: () => kurulu() && u.proje().santraller.length > 1 },
    yan: { ad: "İki ekranı yan yana göster", tus: "F6", is: sekmeler.yanDegistir, acik: kurulu, secili: sekmeler.yanAcik },
    gunluk: { ad: "İşlem kaydı", tus: "Ctrl+J", is: gunluk.degistir, acik: projede, secili: gunluk.acikMi },
    panel: { ad: "Denetim ve özellik paneli", tus: "Ctrl+B", is: () => $("#panel-dugme").click(), acik: kurulu, secili: () => $("#panel-dugme").getAttribute("aria-expanded") === "true" },
    ...Object.fromEntries(Object.entries(TEMALAR).map(([k, ad]) => [`tema-${k}`, { ad, is: () => temaSec(k), secili: () => tema === k }])),
    aciklama: { ad: "Açıklama yazıları", is: aciklamaDegistir, secili: () => tercihler.aciklama !== false },
    birimler: { ad: "Birimler ve dil", is: birimSec },
    yardim: { ad: "Bu ekranın kılavuzu", tus: "F1", is: () => kilavuz.ekranYardimi(u.gorunum()) },
    kisayollar: { ad: "Klavye kısayolları", is: kisayollar },
    surumNotlari: { ad: "Sürüm notları", is: yenilikler.notlar },
    guncelle: { ad: "Yeni sürüme bak", is: yenilikler.guncelle },
    hakkinda: { ad: "HES Planlayıcı hakkında", is: hakkinda },
  };
  for (const g of AGAC) for (const e of grupEkranlari(g)) KOMUTLAR["e-" + e] = { ad: EKRANLAR[e], grup: g.ad, eski: ESKI_ADLAR[e], is: () => u.git(e), acik: () => projede() && ekranEngeli(e) === null, secili: () => u.gorunum() === e };
}
export function ekranEngeli(ekran) {
  const p = u.proje();
  return !acikMi(ekran) ? "Santral henüz yok. Önce Temel bilgiler veya Harita ekranında modeli kurun." : ekran === "sonuc" && !p.calismalar.some((c) => c.senaryo === p.senaryo) ? "Önce Saatlik modeli çalıştırın" : ekran === "kiyas" && p.calismalar.length < 2 ? "En az iki simülasyon gerekir" : null;
}
const e = (...l) => l.map((x) => "e-" + x);
const MENULER = [
  ["Dosya", ["yeni", "ac", "ornek", "-", "kaydet", "e-gecmis", "-", "veriAl", "rapor", "paylas"]],
  ["Düzen", ["geri", "yinele", "-", "ara", "-", "e-ayarlar"]],
  ["Görünüm", ["yan", "panel", "gunluk", "aciklama", "-", "tema-acik", "tema-koyu", "tema-sistem", "-", "birimler"]],
  ["Model", [...e("genel", "temel", "harita", "ag"), "-", ...e("hidroloji", "yagmur", "mevsim", "suozellik"), "-", ...e("baraj", "suyolu", "turbin", "sebeke", "kotlar"), "-", ...e("piyasa", "izin"), "-", "santralEkle", "santralSil"]],
  ["Çalıştır", ["e-denetci", "-", "calistir", "durdur", "-", "gun1", "gun3", "gun7", "gun30", "optimize", "-", "karar", "saatlik", "toplu"]],
  ["Sonuçlar", [...e("takvim", "optimizasyon", "grafikler", "gunici", "fiyatriski", "sudegeri", "sonuc"), "-", ...e("fizibilite", "tasarim", "finans", "ekonomi"), "-", ...e("senaryolar", "kiyas", "tarama", "kosular"), "-", ...e("takip", "karne")]],
  ["Araçlar", [...e("ptf", "teklif", "gip"), "-", ...e("yagisakis", "taskin"), "-", ...e("govde", "denge", "turbinsecim", "turbinici", "dinamik"), "-", ...e("bugun", "bakim", "scada", "veri")]],
  ["Yardım", ["yardim", "e-kilavuz", "kisayollar", "surumNotlari", "guncelle", "-", "hakkinda"]],
];

const calistir = (kod) => { const k = KOMUTLAR[kod]; if (k && (!k.acik || k.acik())) u.dene(k.is)(); };
export function bagla(uygulama) {
  u = uygulama; komutlariKur();
  $("#menuler").replaceChildren(...MENULER.map(([ad], i) => h("button", { role: "menuitem", "aria-haspopup": "menu", "aria-expanded": "false", tabindex: i ? -1 : 0, onclick: () => (acikMenu === i ? menuKapat() : menuAc(i)), onpointerenter: () => { if (acikMenu !== null && acikMenu !== i) menuAc(i); } }, ad)));
  $("#menuler").addEventListener("keydown", menuTusu);
  $("#komut-ac").addEventListener("click", komutAra);
  $("#basa-don").addEventListener("click", () => calistir("yeni"));
  $("#araclar").replaceChildren(...["yeni", "ac", "kaydet", "-", "geri", "yinele", "-", "calistir", "durdur", "-", "rapor"].map((kod) => {
    if (kod === "-") return h("i", { class: "ayrac" });
    const k = KOMUTLAR[kod];
    return h("button", { "data-is": kod, "aria-label": k.kisa ?? k.ad, title: k.ad + (k.tus ? ` (${k.tus})` : ""), onclick: () => calistir(kod) }, ikon(k.simge));
  }));
  addEventListener("pointerdown", (o) => { if (acikMenu !== null && !o.target.closest("#menuler")) menuKapat(); });
  addEventListener("keydown", kisayol);
  KOYU.addEventListener("change", temaUygula);
}
export function aracCiz() {
  if (!u) return;
  for (const d of document.querySelectorAll("#araclar [data-is]")) { const k = KOMUTLAR[d.dataset.is]; d.disabled = !!k.acik && !k.acik(); }
}

// ---- Menü ----
let acikMenu = null;
const baslar = () => [...$("#menuler").querySelectorAll(":scope > button")];
function menuKapat(odakla = false) {
  if (acikMenu === null) return;
  const b = baslar()[acikMenu]; acikMenu = null;
  b.setAttribute("aria-expanded", "false"); $("#acik-menu")?.remove();
  if (odakla) b.focus();
}
function menuAc(i, ilkineGit = false) {
  menuKapat(); acikMenu = i;
  const b = baslar()[i];
  baslar().forEach((x, j) => { x.tabIndex = j === i ? 0 : -1; });
  b.setAttribute("aria-expanded", "true");
  const liste = h("div", { id: "acik-menu", role: "menu", "aria-label": MENULER[i][0], style: `left:${b.offsetLeft}px` }, MENULER[i][1].map((kod) => {
    if (kod === "-") return h("hr", { role: "separator" });
    const k = KOMUTLAR[kod], secili = k.secili?.();
    return h("button", { role: k.secili ? "menuitemcheckbox" : "menuitem", "aria-checked": k.secili ? String(!!secili) : null, "data-komut": kod, tabindex: -1, disabled: !!k.acik && !k.acik(), onclick: () => { menuKapat(); calistir(kod); } }, h("span", {}, k.ad), k.tus && h("kbd", {}, k.tus));
  }));
  $("#menuler").append(liste);
  if (ilkineGit) liste.querySelector("button:not(:disabled)")?.focus(); else b.focus();
}
function menuTusu(o) {
  const n = MENULER.length, simdi = acikMenu ?? baslar().indexOf(document.activeElement), l = [...($("#acik-menu")?.querySelectorAll("button:not(:disabled)") ?? [])], k = l.indexOf(document.activeElement);
  const yan = { ArrowRight: 1, ArrowLeft: -1 }[o.key], dikey = { ArrowDown: 1, ArrowUp: -1 }[o.key];
  if (yan) { const i = (simdi + yan + n) % n; if (acikMenu !== null) menuAc(i, k >= 0); else baslar()[i].focus(); }
  else if (dikey) { if (acikMenu === null) menuAc(simdi, true); else l[k < 0 && dikey < 0 ? l.length - 1 : (k + dikey + l.length) % l.length]?.focus(); }
  else if (o.key === "Escape" && acikMenu !== null) menuKapat(true);
  else if (o.key === "Tab") return menuKapat();
  else return;
  o.preventDefault(); o.stopPropagation();
}

// ---- Kısayollar ----
const tusAdi = (o) => [o.ctrlKey || o.metaKey ? "Ctrl" : null, o.shiftKey ? "Shift" : null, o.key.length === 1 ? o.key.toLocaleUpperCase("en") : o.key].filter(Boolean).join("+");
const TUSLAR = { "Ctrl+Enter": "calistir", "Ctrl+Shift+Z": "yinele" };
function kisayol(o) {
  if ($("dialog").open || o.altKey) return;
  const tus = tusAdi(o), kod = TUSLAR[tus] ?? Object.keys(KOMUTLAR).find((k) => KOMUTLAR[k].tus === tus);
  if (!kod) return;
  // Kutuda henüz bitmemiş bir yazı varsa Ctrl+Z yazıyı geri alır, modeli değil
  const kutu = document.activeElement;
  if (["geri", "yinele"].includes(kod) && kutu?.matches("input, textarea") && kutu.dataset.yaziliyor) return;
  o.preventDefault(); menuKapat();
  if (kutu !== document.body && kutu?.matches("input, textarea, select")) kutu.blur();
  calistir(kod);
}
addEventListener("input", (o) => { o.target.dataset.yaziliyor = "1"; }, true);
addEventListener("change", (o) => { delete o.target.dataset.yaziliyor; }, true);

// ---- Komut arama ----
const sade = (x) => x.toLocaleLowerCase("tr").replace(/[ıişçöüğ]/g, (c) => ({ ı: "i", i: "i", ş: "s", ç: "c", ö: "o", ü: "u", ğ: "g" }[c]));
function komutAra() {
  const d = $("dialog"), kutu = h("input", { type: "search", placeholder: "Komut veya ekran adı yazın", "aria-label": "Komut ara", autocomplete: "off", role: "combobox", "aria-expanded": "true", "aria-controls": "komut-liste" }), liste = h("div", { id: "komut-liste", role: "listbox", "aria-label": "Komutlar" });
  let bulunan = [], sira = 0;
  const calis = (kod) => { d.close(); calistir(kod); };
  const isaretle = () => { [...liste.children].forEach((x, i) => { x.setAttribute("aria-selected", String(i === sira)); if (i === sira) x.scrollIntoView({ block: "nearest" }); }); };
  const suz = () => {
    const parca = sade(kutu.value.trim()).split(/\s+/).filter(Boolean);
    bulunan = Object.entries(KOMUTLAR).filter(([kod, k]) => kod !== "ara" && (!k.acik || k.acik()) && parca.every((x) => sade(`${k.ad} ${k.grup ?? ""} ${k.eski ?? ""}`).includes(x)));
    if (parca.length) bulunan.sort(([, a], [, b]) => sade(b.ad).startsWith(parca[0]) - sade(a.ad).startsWith(parca[0]));
    sira = 0;
    liste.replaceChildren(...(bulunan.length ? bulunan.map(([kod, k]) => h("button", { role: "option", tabindex: -1, onclick: () => calis(kod) }, h("span", {}, k.ad), h("small", {}, k.grup ?? "", k.eski && [" · ", "eski adı: ", h("span", {}, k.eski)]), k.tus && h("kbd", {}, k.tus))) : [h("p", { class: "not" }, "Bu adda komut veya ekran yok.")]));
    isaretle();
  };
  kutu.addEventListener("input", suz);
  kutu.addEventListener("keydown", (o) => {
    const yon = { ArrowDown: 1, ArrowUp: -1 }[o.key];
    if (yon && bulunan.length) { o.preventDefault(); sira = (sira + yon + bulunan.length) % bulunan.length; isaretle(); }
    if (o.key === "Enter" && bulunan[sira]) { o.preventDefault(); calis(bulunan[sira][0]); }
  });
  d.replaceChildren(kutu, liste); d.classList.add("komut-arama");
  d.onclose = () => d.classList.remove("komut-arama");
  suz(); d.showModal(); kutu.focus();
}

// ---- Tema ve tercihler ----
function temaUygula() { document.documentElement.dataset.tema = tema === "sistem" ? (KOYU.matches ? "koyu" : "acik") : tema; }
async function temaSec(k) { tema = k; temaUygula(); await gunluk.tercihGonder("tema", k); }
export const tercih = (ad) => tercihler[ad];
export async function tercihYaz(ad, deger) { tercihler = await gunluk.tercihGonder(ad, deger); }
export async function tercihleriAl() {
  const t = await u.istek("tercihler");
  tercihler = t; tema = t.tema; temaUygula(); aciklamaUygula(); gunluk.ac(t.gunluk); await dil.sec(t.dil);
}

// Bilenler için: ekranlardaki soluk açıklama paragrafları gizlenir; uyarılar, tablolar ve değerler kalır
function aciklamaUygula() { document.documentElement.toggleAttribute("data-aciklamasiz", tercihler.aciklama === false); }
async function aciklamaDegistir() { await tercihYaz("aciklama", tercihler.aciklama === false); aciklamaUygula(); }

// ---- Birimler ve dil ----
const BIRIMLER = {
  debi: ["Debi", { m3s: "m³/s", ls: "L/s" }], hacim: ["Göl hacmi", { hm3: "hm³ (milyon m³)", binm3: "bin m³" }], guc: ["Güç", { mw: "MW", kw: "kW" }], para: ["Para", { tl: "TL", usd: "ABD doları (USD)" }], dil: ["Dil", { tr: "Türkçe", en: "English" }],
};
async function birimSec() {
  const sec = Object.entries(BIRIMLER).map(([k, [ad, l]]) => [k, ad, h("select", { id: `birim-${k}` }, Object.entries(l).map(([v, x]) => h("option", { value: v, selected: tercihler[k] === v }, x)))]);
  const y = await u.soru("Birimler ve dil", [h("p", { class: "not" }, "Yalnız ekrandaki sayılar ve raporlar değişir; hesap ve proje dosyası hep m³/s, hm³, MW ve TL ile çalışır. Dolar, projedeki sabit kurla çevrilir. Piyasa teklif tabloları ve veri dosyaları TL ve MW kalır."),
    h("p", { class: "not" }, "İngilizcede menüler, alan adları, tablolar ve grafikler çevrilir; uzun açıklamalar Türkçe kalır. Sayılar iki dilde de 1.234,5 biçimindedir (nokta binlik, virgül ondalık)."),
    ...sec.map(([k, ad, el]) => h("div", { class: "alan genis" }, h("label", { for: `birim-${k}` }, ad), el))], [["Vazgeç", null], ["Uygula", () => Object.fromEntries(sec.map(([k, , el]) => [k, el.value])), true]]);
  if (!y) return;
  for (const [k, v] of Object.entries(y)) if (tercihler[k] !== v) await tercihYaz(k, v);
  await dil.sec(tercihler.dil);
  await u.ciz();
}

// ---- Yardım ----
function kisayollar() {
  const l = Object.values(KOMUTLAR).filter((k) => k.tus);
  return u.soru("Klavye kısayolları", h("table", { class: "kisayollar" }, h("tbody", {}, l.map((k) => h("tr", {}, h("td", {}, k.ad), h("td", {}, h("kbd", {}, k.tus)))))), [["Tamam", null, true]]);
}
function hakkinda() {
  const m = u.acilis().motor, y = u.acilis().yapi;
  return u.soru("HES Planlayıcı", [`Sürüm ${m.surum}${y ? `, yapı ${y.no} (${y.tarih})` : ""}, hesap motoru ${m.parmak_izi}, çözücü ${m.cozucu}.`, "Hidroelektrik santralin üretim planı, boyutlandırması ve kârlılığı için araştırma ve eğitim yazılımıdır. Sonuçlar onaylı proje hesabının yerini tutmaz.", `Projeler ve raporlar: ${u.acilis().klasor}`], [["Tamam", null, true]]);
}
