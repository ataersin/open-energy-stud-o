// İşletme optimizasyonu: ünite kuralları, o günün arızaları, işletme türü ve 15-60 dakikalık plan. Kurallar: docs/kararlar/0057-optimizasyon.md
import { acilir, baslik, bilgi, debiYaz, hesapGirdisi, kart, not, seviye, tesis } from "./ekranlar.js";
import { aylar, egri, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { basligi, birimi, birimli, olcuDeger } from "./olcu.js";
import { girdi as planGirdisi, varsayilan as planAyari } from "./takvim.js";
import { saatlikAkis } from "./yagmur.js";

let u, zaman = null, calisan = null, seciliGun = 0;
const sonuclar = new Map(), kiyaslar = new Map(), uniteBilgisi = new Map();
export const bagla = (uygulama) => { u = uygulama; };
const iki = (x) => String(x).padStart(2, "0"), simdi = () => new Date(Date.now() + 3 * 36e5).toISOString().slice(0, 16), ekleGun = (iso, g) => new Date(Date.parse(iso.slice(0, 10) + "T00:00Z") + g * 864e5).toISOString().slice(0, 10);
const gunAdi = (iso) => `${+iso.slice(8, 10)} ${aylar[+iso.slice(5, 7) - 1]}`, saatAdi = (iso) => iso.slice(11, 16), saatYaz = (x) => `${sayi(x, Number.isInteger(+x.toFixed(2)) ? 0 : 2)} saat`;
const ADIMLAR = [15, 20, 30, 60], EN_COK_GUN = { 15: 2, 20: 3, 30: 7, 60: 7 };
export const MODLAR = {
  koruyucu: ["Koruyucu", "Makineyi yormaz.", ["Her ünite günde en çok 1 kez açılır", "Açılınca en az 4 saat çalışır, durunca en az 2 saat bekler", "Yalnız verimin iyi olduğu yüklerde çalışır (en iyisinin %95'i ve üstü)", "Açma kapama gideri kararda iki kat sayılır"]],
  dengeli: ["Dengeli", "Günlük işletme için.", ["Her ünite günde en çok 2 kez açılır", "Süreler, ünite kurallarında yazdığınız gibidir", "Ünitenin izin verdiğiniz bütün yüklerinde çalışabilir"]],
  agresif: ["Agresif", "Pahalı saatlerin peşinden gider.", ["Her ünite günde en çok 4 kez açılır", "Süreler, ünite kurallarında yazdığınız gibidir", "Ünitenin izin verdiğiniz bütün yüklerinde çalışabilir"]],
};

function ayar(i) {
  const a = (tesis(i).optimizasyon ??= {});
  a.adim_dk ??= 15; a.gun ??= 2; a.mod ??= "dengeli"; a.kurallar ??= []; a.bugun ??= [];
  a.gun = Math.min(a.gun, EN_COK_GUN[a.adim_dk]);
  zaman ??= simdi();
  return a;
}
function girdi(i = u.secili(), ek = {}) {
  const a = ayar(i), dolu = (o) => Object.fromEntries(Object.entries(o ?? {}).filter(([, v]) => v !== undefined));
  return { ...planGirdisi(i), optimizasyon: { zaman, adim_dk: a.adim_dk, gun: a.gun, mod: a.mod, baslatma: a.baslatma?.[a.mod] ?? null, en_cok_unite: a.en_cok_unite ?? null, kurallar: a.kurallar.map(dolu), bugun: a.bugun.map(dolu), ...ek } };
}
// Saatlik gelen su da anahtardadır: yağış veya toplanma süresi değişince eski plan gösterilmez
const anahtar = (g) => u.projeNo() + JSON.stringify(g);
async function uniteleriAl() {
  const s = hesapGirdisi().santral, k = JSON.stringify(s);
  if (!uniteBilgisi.has(k)) { const r = await u.istek("optimizasyon_uniteler", { santral: s }); if (uniteBilgisi.size > 30) uniteBilgisi.clear(); uniteBilgisi.set(k, r.uniteler); }
  return uniteBilgisi.get(k);
}
// Saatlik yağış varsa gelen su da saatliktir; alınamazsa günlük tahmin kullanılır
async function gonderilecek(i = u.secili(), ek = {}) {
  const g = girdi(i, ek);
  try { const s = await saatlikAkis(i); if (s) g.optimizasyon.saatlik = { zaman: s.zaman.map((z) => z.slice(0, 16)), gelen_m3s: s.gelen_m3s }; } catch { /* günlük su yeter */ }
  return g;
}
// Piyasa ekranı aynı kurallarla, kendi günü ve adımıyla çözer. Plan yarın başlar: "kaç saattir" bilgisi o ana taşınamaz
export const haftaGirdisi = (i, ek) => gonderilecek(i, { ...ek, bugun: girdi(i).optimizasyon.bugun.map(({ sure_saat, ...x }) => x) });
export const calistir = (tur) => u.dene(async () => {
  if (calisan) return;
  if (u.hataliMi()) throw new Error("Önce kırmızı kutuları düzeltin.");
  const bekle = u.bekci(), g = await bekle(gonderilecek()), k = anahtar(g), [islem, harita, metin] = tur === "plan" ? ["optimizasyon", sonuclar, "En kazançlı plan aranıyor"] : ["optimizasyon_kiyas", kiyaslar, "Üç işletme türü hesaplanıyor"];
  calisan = tur; u.bildir(metin); u.ciz();
  try { harita.set(k, await bekle(u.istek(islem, g))); if (tur === "plan") seciliGun = 0; u.bildir("Optimizasyon hazır."); }
  finally { calisan = null; if (u.gorunum() === "optimizasyon") u.ciz(); }
});

export async function ekran() {
  const a = ayar(), l = await uniteleriAl(), k = anahtar(await gonderilecek()), r = sonuclar.get(k), kiyas = kiyaslar.get(k);
  return [baslik("optimizasyon", "Optimizasyon", h("button", { disabled: !!calisan, onclick: calistir("kiyas") }, calisan === "kiyas" ? "Karşılaştırılıyor…" : "Üç türü karşılaştır"), h("button", { class: "ana", id: "opt-calistir", disabled: !!calisan, onclick: calistir("plan") }, calisan === "plan" ? "Aranıyor…" : "En iyi planı bul")),
    not("Tahmin edilen fiyat ve gelen suyla, hangi ünitenin saat kaçta başlayıp duracağını ve ne kadar su geçireceğini bulur. Aşağıda bugünün durumunu ve işletme türünü seçin, sonra En iyi planı bul düğmesine basın."),
    calisan ? h("p", { class: "bilgi suruyor" }, "Hesaplanıyor. Zor durumlarda bir dakikayı bulabilir.") : !r && sonuclar.size > 0 && bilgi("Girdiler değişti. Planı yeniden bulun."),
    kiyas && kiyasKarti(kiyas, a), ...(r ? sonucGorunumu(r) : []),
    h("div", { class: "izgara" }, zamanKarti(a), bugunKarti(a, l)), turKarti(a), await kuralOzeti(), kuralKarti(a, l)];
}

// ---- Girdiler ----
const ciz = () => setTimeout(u.ciz, 0), degis = (is) => { u.degistir(is); ciz(); };
function zamanKarti(a) {
  const p = planAyari(), r = u.proje().santraller[u.secili()].rezervuar, gun = h("input", { type: "date", id: "opt-gun", value: zaman.slice(0, 10) }), saat = h("input", { type: "time", id: "opt-saat", value: zaman.slice(11, 16), step: 300 });
  const yaz = () => { if (gun.value && saat.value) { zaman = `${gun.value}T${saat.value}`; ciz(); } };
  gun.onchange = yaz; saat.onchange = yaz;
  const grup = (ad, liste, secili, sec) => h("div", { class: "alan genis" }, h("label", {}, ad), h("div", { class: "secmeli", role: "group", "aria-label": ad }, liste.map(([v, metin]) => h("button", { "aria-pressed": String(v === secili), onclick: () => sec(v) }, metin))));
  const amac = h("select", { id: "opt-son", onchange: () => degis(() => { if (amac.value === "oto") delete p.son_hacim_hm3; else if (amac.value !== "hedef") p.son_hacim_hm3 = amac.value === "koru" ? p.hacim_hm3 : r.min_hm3; }) }, [["oto", "Mevsime göre"], ["koru", "Şimdiki kadar su kalsın"], ["bos", "Bütün suyu kullanabilir"], ...(p.son_hacim_hm3 > r.min_hm3 && p.son_hacim_hm3 !== p.hacim_hm3 ? [["hedef", `${birimli(p.son_hacim_hm3, "hm³", 1)} kalsın`]] : [])].map(([v, ad]) => h("option", { value: v, selected: v === (p.son_hacim_hm3 == null ? "oto" : p.son_hacim_hm3 <= r.min_hm3 ? "bos" : p.son_hacim_hm3 === p.hacim_hm3 ? "koru" : "hedef") }, ad)));
  return kart("1. Ne zaman başlasın?", h("div", { class: "alan genis" }, h("label", { for: "opt-gun" }, "Başlangıç günü"), gun), h("div", { class: "alan genis" }, h("label", { for: "opt-saat" }, "Başlangıç saati"), saat),
    h("div", { class: "ust" }, h("button", { class: "sade", onclick: () => { zaman = simdi(); ciz(); } }, "Şu an"), h("button", { class: "sade", onclick: () => { zaman = `${ekleGun(simdi(), 1)}T00:00`; ciz(); } }, "Yarın 00:00 (teklif için)")),
    grup("Zaman adımı", ADIMLAR.map((x) => [x, x === 60 ? "1 saat" : `${x} dk`]), a.adim_dk, (v) => degis(() => { a.adim_dk = v; a.gun = Math.min(a.gun, EN_COK_GUN[v]); })),
    grup("Kaç gün?", Array.from({ length: EN_COK_GUN[a.adim_dk] }, (_, i) => [i + 1, String(i + 1)]), a.gun, (v) => degis(() => { a.gun = v; })),
    not(`Üniteler bu adımlarda açılıp durabilir; örneğin 15 dakikada 12:30'da başlayıp 15:15'te durabilir. Plan son günün 24:00'ünde biter. ${a.adim_dk} dakikalık adımla en çok ${EN_COK_GUN[a.adim_dk]} gün çözülür. PTF saatliktir: aynı saatin adımlarında fiyat aynıdır.`),
    u.sayiAlani({ ad: "Göldeki su", birim: "hm³", onEk: "opt", alt: r.min_hm3, ust: r.maks_hm3, deger: Math.min(r.maks_hm3, Math.max(r.min_hm3, p.hacim_hm3)), yaz: (x) => { p.hacim_hm3 = x; ciz(); } }), h("div", { class: "alan genis" }, h("label", { for: "opt-son" }, "Plan bitince göl"), amac));
}
function bugunKarti(a, l) {
  const b = (i) => (a.bugun[i] ??= {}), kutu = (i, ad, etiket, secili, yaz, kapali) => { const e = h("input", { type: "checkbox", id: `opt-${ad}-${i}`, checked: secili, disabled: kapali, onchange: () => degis(() => yaz(e.checked)) }); return h("label", { class: "kutu" }, e, etiket); };
  const arizaSatiri = (i, x, j) => { const alan = (n, ad) => { const e = h("input", { type: "datetime-local", value: x[n], "aria-label": `${l[i].ad} arıza ${ad}`, onchange: () => { if (e.value) degis(() => { x[n] = e.value; }); } }); return e; }; return h("div", { class: "ariza" }, alan(0, "başlangıcı"), " - ", alan(1, "bitişi"), h("button", { class: "sade", onclick: () => degis(() => b(i).kapali.splice(j, 1)) }, "Kaldır")); };
  const hazir = l.filter((x) => x.hazir).length, birlikte = h("select", { id: "opt-birlikte", onchange: () => degis(() => { if (birlikte.value === "0") delete a.en_cok_unite; else a.en_cok_unite = +birlikte.value; }) }, [[0, "Sınır yok"], ...Array.from({ length: Math.max(0, hazir - 1) }, (_, i) => [i + 1, i ? `En çok ${i + 1} ünite` : "Aynı anda tek ünite"])].map(([v, ad]) => h("option", { value: v, selected: v === (a.en_cok_unite ?? 0) }, ad)));
  return kart("2. Üniteler şu an nasıl?", not("Arızalı veya bakımdaki üniteyi buradan çıkarın. Yalnız belli saatlerde kapalıysa saatlerini yazın."),
    l.map((x, i) => { const d = a.bugun[i] ?? {}, kullan = x.hazir && d.kullan !== false; return h("div", { class: "opt-unite" }, h("div", { class: "ust" }, h("b", {}, x.ad), kutu(i, "kullan", "Planda çalışabilir", kullan, (v) => { if (v) delete b(i).kullan; else b(i).kullan = false; }, !x.hazir), kullan && kutu(i, "calisiyor", "Şu an çalışıyor", !!d.calisiyor, (v) => { b(i).calisiyor = v; delete b(i).sure_saat; })),
      !x.hazir && not("Türbin ekranında bakımda veya arızalı işaretli."),
      kullan && [u.sayiAlani({ ad: d.calisiyor ? "Kaç saattir çalışıyor?" : "Kaç saattir duruyor?", birim: "saat", onEk: `opt${i}`, alt: 0, ust: 10000, bos: true, deger: d.sure_saat, ipucu: "Boş bırakılırsa en az süresini çoktan doldurduğu kabul edilir.", yaz: (v) => { if (v === null) delete b(i).sure_saat; else b(i).sure_saat = v; ciz(); } }),
        (d.kapali ?? []).map((y, j) => arizaSatiri(i, y, j)), h("button", { class: "sade", onclick: () => degis(() => (b(i).kapali ??= []).push([zaman, `${zaman.slice(0, 10)}T23:59`])) }, "Kapalı olacağı saat ekle")]); }),
    hazir > 1 && h("div", { class: "alan genis" }, h("label", { for: "opt-birlikte" }, "Birlikte çalışma"), birlikte));
}
function turKarti(a) {
  return kart("3. İşletme türü", h("div", { class: "turler", role: "radiogroup", "aria-label": "İşletme türü" }, Object.entries(MODLAR).map(([k, [ad, ozet, kurallar]]) => { const e = h("input", { type: "radio", name: "opt-mod", value: k, checked: a.mod === k, onchange: () => degis(() => { a.mod = k; }) }); return h("label", { class: "tur" + (a.mod === k ? " secili" : "") }, h("span", {}, e, h("b", {}, ad)), h("em", {}, ozet), h("ul", {}, kurallar.map((x) => h("li", {}, x)))); })),
    u.sayiAlani({ ad: "Günde izin verilen açılış", birim: "kez", onEk: "opt", alt: 0, ust: 24, tam: true, bos: true, deger: a.baslatma?.[a.mod], ipucu: "Her ünite için. Boş bırakılırsa seçtiğiniz türün sayısı kullanılır.", yaz: (x) => { a.baslatma ??= {}; if (x === null) delete a.baslatma[a.mod]; else a.baslatma[a.mod] = x; ciz(); } }),
    not("Kaydettiğiniz en az süreler hiçbir türde kısaltılmaz."));
}
async function kuralOzeti() {
  let r;
  try { r = await u.istek("optimizasyon_kurallari", girdi()); } catch (e) { return bilgi(e.message); }
  return acilir("opt-ozet", "Bu plana girecek kurallar", true, h("p", {}, `Plan ${gunAdi(r.bas)} ${saatAdi(r.bas)} ile başlar, ${r.adim_sayisi} adım sürer.${r.yuvarlandi ? " Başlangıç, seçtiğiniz zaman adımına yuvarlandı." : ""}`), r.son_uyari && bilgi(r.son_uyari),
    h("div", { class: "ikili dar" }, r.uniteler.map((x) => h("div", {}, h("b", {}, x.ad), h("ul", { class: "opt-kural" }, x.maddeler.map((m) => h("li", {}, m)))))), r.birlikte && h("p", {}, r.birlikte === 1 ? "Aynı anda tek ünite çalışır." : `Aynı anda en çok ${r.birlikte} ünite çalışır.`));
}

// ---- Kaydedilen ünite kuralları ----
const ara = (xs, ys, x) => { const i = xs.findIndex((v) => v >= x); return i <= 0 ? ys[i < 0 ? ys.length - 1 : 0] : ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1]); };
function kuralKarti(a, l) {
  const kural = (i) => (a.kurallar[i] ??= {});
  const biri = (x, i) => {
    const d = a.kurallar[i] ?? {}, b = x.bolge, alt = d.min_m3s ?? x.debi_min_m3s, ust = d.maks_m3s ?? x.debi_maks_m3s, mw = (q) => ara(b.debi_m3s, b.mw, q), debi = (p) => ara(b.mw, b.debi_m3s, p);
    const alan = (k, ad, birim, ek = {}) => u.sayiAlani({ ad, birim, onEk: `ok${i}`, alt: 0, bos: true, deger: d[k] ?? ek.varsayilan ?? null, ...ek, yaz: (v) => { if (v === null) delete kural(i)[k]; else kural(i)[k] = v; ciz(); } });
    const guc = (k, ad, q) => u.sayiAlani({ ad, birim: "MW", onEk: `ok${i}`, alt: b.mw[0] - 1e-6, ust: Math.max(...b.mw) + 1e-6, deger: +mw(q).toFixed(3), ipucu: "Güç yazarsanız debisi, ünitenin eğrisinden bulunur.", yaz: (v) => { kural(i)[k] = +Math.min(x.debi_maks_m3s, Math.max(x.debi_min_m3s, debi(v))).toFixed(3); ciz(); } });
    return h("div", { class: "opt-kurallar" }, h("h3", {}, `${x.ad}: ${birimli(x.etiket_mw, "MW", 1)}, en çok ${debiYaz(x.debi_maks_m3s)} ${birimi("m³/s")}`),
      h("div", { class: "ikili dar" },
        h("div", {}, h("h4", {}, "Ne kadar suyla çalışsın?"), alan("min_m3s", "En az debi", "m³/s", { varsayilan: x.debi_min_m3s, alt: x.debi_min_m3s, ust }), guc("min_m3s", "En az güç", alt), alan("maks_m3s", "En çok debi", "m³/s", { varsayilan: x.debi_maks_m3s, alt, ust: x.debi_maks_m3s }), guc("maks_m3s", "En çok güç", ust),
          h("p", { class: "secilen" }, "Mantıklı aralık: ", h("b", {}, `${debiYaz(b.alt_m3s)} - ${debiYaz(b.ust_m3s)} ${birimi("m³/s")} (${birimli(b.alt_mw, "MW", 1)} - ${birimli(b.ust_mw, "MW", 1)})`), `. Bu aralıkta her m³ su, en iyi noktanın en az %95'i kadar elektrik verir. En iyi nokta ${debiYaz(b.en_iyi_m3s)} ${birimi("m³/s")}. `, h("button", { class: "sade", onclick: () => degis(() => Object.assign(kural(i), { min_m3s: +b.alt_m3s.toFixed(2), maks_m3s: +b.ust_m3s.toFixed(2) })) }, "Bu aralığı kullan")),
          egri({ baslik: `${x.ad}: suya göre toplam verim`, birim: "%", xBirim: "m³/s", boy: 190, sifirdan: false, seriler: [{ ad: "Verim", renk: RENK.mavi, noktalar: b.debi_m3s.map((q, j) => [q, 100 * b.verim[j]]) }], dikey: [["En az", alt], ["En çok", ust]] })),
        h("div", {}, h("h4", {}, "Ne kadar süre çalışsın, dursun?"), alan("en_az_calisma_saat", "Açılınca en az çalışma", "saat", { varsayilan: x.en_az_calisma_saat, ust: 168 }), alan("en_cok_calisma_saat", "Aralıksız en çok çalışma", "saat", { alt: 0.25, ust: 1000, ipucu: "Boşsa sınır yok." }), alan("en_az_durus_saat", "Durunca en az bekleme", "saat", { varsayilan: x.en_az_durus_saat, ust: 168 }), alan("en_cok_durus_saat", "Aralıksız en çok duruş", "saat", { alt: 0.25, ust: 1000, ipucu: "Boşsa sınır yok. Arıza saatlerinde aranmaz." }),
          h("h4", {}, "Her açma kapamada kayıp"), alan("start_gideri_tl", "Bir açılışın gideri", "TL", { varsayilan: x.start_gideri_tl }), alan("durdurma_gideri_tl", "Bir durdurmanın gideri", "TL", { varsayilan: x.durdurma_gideri_tl }), alan("baslatma_su_m3", "Açılışta boşa giden su", "m³", { varsayilan: 0, ipucu: "Ünite şebekeye bağlanana kadar elektrik üretmeden geçen su. Örnek: 5 m³/s ile 3 dakika = 900 m³." }))),
      i === 0 && l.length > 1 && h("button", { onclick: () => degis(() => { a.kurallar = l.map(() => JSON.parse(JSON.stringify(a.kurallar[0] ?? {}))); }) }, `${x.ad} kurallarını bütün ünitelere uygula`));
  };
  return acilir("opt-kurallar", "Ünite kuralları (santralle birlikte kaydedilir)", false, not("Bir kez yazarsınız, sonraki optimizasyonlar bu kurallarla çalışır. Her santralin kuralları ayrıdır. Bu kurallar yalnız bu ekranda uygulanır."), l.map(biri));
}

// ---- Sonuç ----
function kiyasKarti(v, a) {
  const iyi = Math.max(...v.turler.filter((x) => !x.hata).map((x) => x.gelir_tl));
  return kart("Üç işletme türünün karşılaştırması", h("div", { class: "tablo", id: "opt-kiyas" }, h("table", {}, h("thead", {}, h("tr", {}, ["Tür", "Gelir TL", "En iyiden farkı TL", "Üretim MWh", "Açılış", "Satış fiyatı TL/MWh", "Bitişte göl hm³"].map((x) => h("th", {}, basligi(x))))),
    h("tbody", {}, v.turler.map((x) => h("tr", { class: x.mod === a.mod ? "secili" : null }, h("td", {}, x.ad), x.hata ? h("td", { colspan: 6 }, x.hata) : [olcuDeger(x.gelir_tl, "TL"), x.gelir_tl === iyi ? "0" : olcuDeger(x.gelir_tl - iyi, "TL"), sayi(x.mwh, 1), sayi(x.baslatma), x.satis_ptf == null ? "" : olcuDeger(x.satis_ptf, "TL/MWh"), olcuDeger(x.hacim_hm3, "hm³", 2)].map((y) => h("td", {}, y))))))), not("Aynı su ve fiyatla hesaplandı. Fark küçükse az açma kapama yapan tür makine için daha iyidir."));
}
function programi(r) {
  return r.unite_adlari.map((ad) => {
    const parcalar = [], l = r.olaylar.filter((x) => x.unite === ad), ilk = r.adimlar[0].uniteler_m3s[r.unite_adlari.indexOf(ad)] > 0;
    let bas = ilk ? r.bas : null, once = !!ilk && !(l[0]?.tur === "basla" && l[0].zaman === r.adimlar[0].zaman);
    for (const x of l) { if (x.tur === "basla") { bas = x.zaman; once = false; } else if (bas) { parcalar.push([bas, x.zaman, once]); bas = null; } }
    if (bas) parcalar.push([bas, null, once]);
    return [ad, parcalar];
  });
}
function sonucGorunumu(r) {
  const o = r.ozet, kpi = (ad, deger, birim, alt) => h("div", {}, h("span", {}, ad), h("b", {}, deger, " ", h("small", {}, birim)), h("em", {}, alt)), dk = r.adim_dk;
  seciliGun = Math.min(seciliGun, r.gunler.length - 1);
  const g = r.gunler[seciliGun].tarih, gunun = (d) => d.filter((x) => x.zaman.startsWith(g)), i0 = r.adimlar.findIndex((x) => x.zaman.startsWith(g)), adimlar = gunun(r.adimlar);
  const satir = (x, ad, ek = []) => [ad, olcuDeger(x.ptf, "TL/MWh"), debiYaz(x.gelen_m3s), debiYaz(x.turbin_m3s), ...ek, sayi(x.mw, 2), sayi(x.mwh, 2), olcuDeger(x.gelir_tl, "TL"), olcuDeger(x.hacim_hm3, "hm³", 3)];
  const tablo = (id, bas, satirlar, uzun) => h("div", { class: "tablo" + (uzun ? " uzun" : ""), id }, h("table", {}, h("thead", {}, h("tr", {}, bas.map((x) => h("th", {}, basligi(x))))), h("tbody", {}, satirlar)));
  const bitis = (z) => { const t = new Date(Date.parse(z.slice(0, 16) + "Z") + dk * 6e4).toISOString(); return t.slice(11, 16) === "00:00" ? "24:00" : t.slice(11, 16); };
  const indir = u.dene(async () => {
    const s = (x) => typeof x === "number" ? String(+x.toFixed(4)).replace(".", ",") : x, basSatir = ["Gün", "Başlangıç", "Bitiş", "PTF TL/MWh", "Gelen su m³/s", "Türbin debisi m³/s", ...r.unite_adlari.map((x) => `${x} m³/s`), ...r.unite_adlari.map((x) => `${x} MW`), "Savak m³/s", "Güç MW", "Üretim MWh", "Gelir TL", "Göl hm³"];
    const d = await u.istek("belge_yaz", { proje_adi: u.proje().ad, ad: `optimizasyon-${r.bas.slice(0, 10)}-${dk}dk.csv`, metin: [basSatir, ...r.adimlar.map((x) => [x.zaman.slice(0, 10), saatAdi(x.zaman), bitis(x.zaman), x.ptf, x.gelen_m3s, x.turbin_m3s, ...x.uniteler_m3s, ...x.uniteler_mw, x.savak_m3s, x.mw, x.mwh, x.gelir_tl, x.hacim_hm3])].map((x) => x.map(s).join(";")).join("\r\n") + "\r\n", goster: true });
    u.bildir(`Tablo yazıldı: ${d.dosya}`);
  });
  const renkler = [RENK.mavi, RENK.koyu, RENK.turuncu, "#4f8a3d", "#8a5aa8", "#2b8f8a"], basamak = Math.max(...r.adimlar.map((x) => x.turbin_m3s)) < 10 ? 2 : 1;
  return [h("section", { class: "kart", id: "opt-sonuc" }, h("div", { class: "ust" }, h("h2", {}, `${r.mod} plan: ${gunAdi(r.bas)} ${saatAdi(r.bas)} ile başlar`), h("div", { class: "sag ust" }, h("button", { onclick: indir }, "Excel dosyası (CSV)"))),
    h("div", { class: "kpi" }, kpi("Gelir", olcuDeger(o.gelir_tl, "TL"), birimi("TL"), o.ac_kapa_gideri_tl > 0 ? `Açma kapama gideri ${birimli(o.ac_kapa_gideri_tl, "TL")} düşüldü` : "Bu fiyat tahminiyle"), kpi("Üretim", sayi(o.mwh, 1), "MWh", `${saatYaz(o.calisma_saat)} çalışma`), kpi("Türbinden geçen su", olcuDeger(o.su_hm3, "hm³", 3), birimi("hm³"), o.savak_hm3 > 1e-6 ? `Savaktan ve açılışta ${birimli(o.savak_hm3, "hm³", 3)}` : "Savaklanan su yok"), kpi("Ortalama satış fiyatı", o.satis_ptf == null ? "Üretim yok" : olcuDeger(o.satis_ptf, "TL/MWh"), o.satis_ptf == null ? "" : birimi("TL/MWh"), o.fiyat_ustunlugu == null ? "" : `Dönemin ortalama PTF'sinden %${sayi(100 * Math.abs(o.fiyat_ustunlugu), 1)} ${o.fiyat_ustunlugu >= 0 ? "yüksek" : "düşük"}`), kpi("Ünite açılışı", sayi(o.baslatma), "kez", `Göl ${birimli(o.ilk_hacim_hm3, "hm³", 2)} ile başlar, ${birimli(o.hacim_hm3, "hm³", 2)} ile biter`)),
    h("h3", {}, "Saat kaçta ne yapılacak?"), h("ul", { class: "opt-program", id: "opt-program" }, programi(r).map(([ad, l]) => h("li", {}, h("b", {}, ad), l.length ? l.map(([b, s, once]) => h("span", {}, `${gunAdi(b)} ${once ? "zaten çalışıyor" : `${saatAdi(b)} başla`}, ${s ? `${s.slice(0, 10) === b.slice(0, 10) ? "" : gunAdi(s) + " "}${saatAdi(s)} dur` : "plan sonuna kadar çalış"}`)) : h("span", {}, "Bu planda hiç çalışmaz")))),
    r.uyari && bilgi(r.uyari), not(`Fiyat: ${r.fiyat_kaynagi}. Gelen su: ${r.su_kaynagi}. ${o.cozum_farki == null ? "Plan bütün kurallarla ayrıca denetlendi." : `Plan bütün kurallarla ayrıca denetlendi; bu fiyat ve suyla olabilecek en iyi gelire uzaklığı en çok %${sayi(100 * o.cozum_farki, 2)}.`} Gerçek gelir, fiyat ve su tahmini tutmadığı kadar değişir.`)),
  kart("Gün gün", tablo("opt-gunler", ["Gün", "Ortalama PTF TL/MWh", "Satış fiyatı TL/MWh", "Çalışma", "Geçen su hm³", "Üretim MWh", "Gelir TL", "Gün sonu göl hm³"], [...r.gunler.map((x, i) => h("tr", { class: i === seciliGun ? "secili" : null }, h("td", {}, h("button", { class: "sade", onclick: () => { seciliGun = i; u.ciz(); } }, gunAdi(x.tarih))), [olcuDeger(x.ptf, "TL/MWh"), x.satis_ptf == null ? "" : olcuDeger(x.satis_ptf, "TL/MWh"), saatYaz(x.calisma_saat), olcuDeger(x.su_hm3, "hm³", 3), sayi(x.mwh, 1), olcuDeger(x.gelir_tl, "TL"), olcuDeger(x.hacim_hm3, "hm³", 2)].map((y) => h("td", {}, y)))),
    r.gunler.length > 1 && h("tr", {}, [h("b", {}, "Toplam"), olcuDeger(o.ptf, "TL/MWh"), o.satis_ptf == null ? "" : olcuDeger(o.satis_ptf, "TL/MWh"), saatYaz(o.calisma_saat), olcuDeger(o.su_hm3, "hm³", 3), sayi(o.mwh, 1), olcuDeger(o.gelir_tl, "TL"), olcuDeger(o.hacim_hm3, "hm³", 2)].map((y) => h("td", {}, y)))]), r.gunler.length > 1 && not("Saatlerini görmek için güne basın.")),
  kart(`${gunAdi(g)}: saat saat`, zamanGrafikleri(adimlar.map((x) => saatAdi(x.zaman)), [
    { ad: "PTF", birim: "TL/MWh", basamak: 0, boy: 120, seriler: [{ ad: "PTF", renk: RENK.turuncu, veri: adimlar.map((x) => x.ptf) }] },
    { ad: "Ünitelerin gücü", birim: "MW", basamak: 2, boy: 160, seriler: r.unite_adlari.map((ad, k) => ({ ad, renk: renkler[k % renkler.length], veri: adimlar.map((x) => x.uniteler_mw[k]) })) },
    { ad: "Su", birim: "m³/s", basamak, boy: 130, seriler: [{ ad: "Türbinden geçen", renk: RENK.koyu, veri: adimlar.map((x) => x.turbin_m3s) }, { ad: "Gelen", renk: "#2b8f8a", veri: adimlar.map((x) => x.gelen_m3s) }] },
    { ad: "Göl seviyesi", birim: "m", basamak: 2, boy: 100, seriler: [{ ad: "Göl seviyesi", renk: "#17635f", veri: adimlar.map((x) => seviye(u.secili(), x.hacim_hm3)) }] }]).el,
    tablo("opt-saatler", ["Saat", "PTF TL/MWh", "Gelen su m³/s", "Türbin debisi m³/s", "Çalışma", "Ortalama güç MW", "Üretim MWh", "Gelir TL", "Göl hm³"], gunun(r.saatler).map((x) => h("tr", { class: x.turbin_m3s > 0 ? "calisir" : null }, satir(x, saatAdi(x.zaman).slice(0, 3) + "00", [x.calisma_saat ? `${sayi(60 * x.calisma_saat)} dk` : ""]).map((y) => h("td", {}, y))))),
    dk < 60 && h("details", { id: "opt-adim-ac" }, h("summary", {}, `${dk} dakikalık adımlar ve ünite ünite`), tablo("opt-adimlar", ["Başlangıç", "Bitiş", "PTF TL/MWh", ...r.unite_adlari.map((x) => `${x} m³/s`), ...r.unite_adlari.map((x) => `${x} MW`), "Üretim MWh", "Gelir TL"], adimlar.map((x, i) => { const once = r.adimlar[i0 + i - 1]; return h("tr", { class: once && x.uniteler_m3s.some((q, k) => (q > 0) !== (once.uniteler_m3s[k] > 0)) ? "secili" : null }, [saatAdi(x.zaman), bitis(x.zaman), olcuDeger(x.ptf, "TL/MWh"), ...x.uniteler_m3s.map((q) => q ? debiYaz(q) : ""), ...x.uniteler_mw.map((q) => q ? sayi(q, 2) : ""), sayi(x.mwh, 2), olcuDeger(x.gelir_tl, "TL")].map((y) => h("td", {}, y))); }), true), not("İşaretli satırda bir ünite açılır veya durur.")))];
}
