// Gün gün saatlik PTF ve piyasanın günlük saatleri. Kurallar: docs/kararlar/0055-ptf-tahmini.md
import { h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { acilir, not, olcu, ort } from "./ekranlar.js";
import { birimli, birimIkili } from "./olcu.js";
import { gunEkle, tarihYaz } from "./ptf.js";

let u, baskaGun = "";
export const bagla = (uygulama) => { u = uygulama; };
const saatler = Array.from({ length: 24 }, (_, k) => `${String(k).padStart(2, "0")}:00`), acik = new Set(["dun", "bugun", "yarin"]);
const tam = (d) => !!d && d.length === 24 && !d.includes(null);

// ---- Yarının fiyatı ne zaman belli olur? ----
// [başlangıç dakikası, bitiş, ad, açıklama, santralin işi]
const GOP = [
  [0, 750, "Yarın için teklif verilir", "00:00-12:30", "Santral, yarının 24 saati için hangi fiyattan ne kadar satacağını bildirir. Bunun için yarının PTF tahmini gerekir."],
  [750, 810, "Teklifler kapandı, fiyat hesaplanıyor", "12:30-13:30", "13:00'e kadar teklifler doğrulanır. Artık yarının teklifi değiştirilemez."],
  [810, 840, "İlk fiyat belli, itiraz süresi", "13:30-14:00", "EPİAŞ yarının kesinleşmemiş PTF'sini yayımlar; 13:50'ye kadar itiraz edilebilir."],
  [840, 1080, "Yarının PTF'si kesinleşti", "14:00'ten sonra", "Kabul edilen teklifler o saatin PTF'sinden satılmıştır. Plan artık gerçek fiyatla kurulur."],
  [1080, 1440, "Yarın için gün içi piyasası açık", "18:00'den sonra", "GİP'te fazla veya eksik üretim, teslim saatinden bir saat öncesine kadar alınıp satılır."],
];
export const trGunu = () => new Date(Date.now() + 3 * 36e5).toISOString().slice(0, 10);
export const trSaati = () => { const t = new Date(Date.now() + 3 * 36e5); return t.getUTCHours() * 60 + t.getUTCMinutes(); };
export function gopDurumu(simdi = trSaati()) {
  const kalan = (son) => { const d = son - simdi; return `${d >= 60 ? `${Math.floor(d / 60)} saat ` : ""}${d % 60} dakika`; };
  return simdi < 750 ? `Yarının teklifi için ${kalan(750)} kaldı.` : simdi < 810 ? `İlk fiyatın yayımlanmasına ${kalan(810)} kaldı.` : simdi < 840 ? `Kesin fiyata ${kalan(840)} kaldı.` : "Yarının fiyatı açıklanmış olmalı.";
}
export function saatKarti(simdi = trSaati()) {
  const i = GOP.findIndex(([a, b]) => simdi >= a && simdi < b);
  return acilir("piyasa-saatleri", "Yarının fiyatı ne zaman belli olur?", false, h("p", {}, h("b", {}, gopDurumu(simdi)), ` Türkiye saatiyle ${String(Math.floor(simdi / 60)).padStart(2, "0")}:${String(simdi % 60).padStart(2, "0")}.`),
    h("ol", { class: "piyasa-saatleri" }, GOP.map(([, , ad, saat, is], k) => h("li", { class: k === i ? "su-an" : k < i ? "gecti" : null, "aria-current": k === i ? "step" : null }, h("b", {}, saat), h("div", {}, h("strong", {}, ad), h("p", { class: "not" }, is))))),
    not("Gerçek zamanda: santral planından sapınca fark dengesizlik olarak ödenir. TEİAŞ, dengeleme güç piyasasında (DGP) santrale üretimi artır veya azalt talimatı verebilir. Saatler EPİAŞ'ın gün öncesi piyasası duyurusundandır; EPİAŞ o gün gecikme bildirebilir."));
}

// ---- Dün, bugün, yarın ----
export const gunBul = (p, g) => { if (!p) return null; const i = Math.round((Date.parse(g) - Date.parse(p.ilk_gun.slice(0, 10))) / 864e5), d = p.fiyat_tl_mwh; return i >= 0 && 24 * i + 24 <= d.length ? d.slice(24 * i, 24 * i + 24) : null; };
// v: epias_goster; p: uydurma olmayan geçmiş veya null; yarin: { veri, durum, bant }
export function gunKarti(v, p, yarin, dugmeler) {
  const bak = (g) => { const i = v.gunler.indexOf(g), d = i < 0 ? null : v.seriler.ptf.slice(24 * i, 24 * i + 24); return tam(d) ? d : gunBul(p, g); };
  const hafta = gunEkle(v.yarin.gun, -7), secenek = [["dun", "Dün", v.dun.gun, bak(v.dun.gun), RENK.soluk], ["bugun", "Bugün", v.bugun.gun, tam(v.bugun.fiyat) ? v.bugun.fiyat : bak(v.bugun.gun), RENK.koyu],
    ["yarin", yarin.durum === "tahmin" ? "Yarın (tahmin)" : "Yarın", v.yarin.gun, yarin.veri, RENK.mavi], ["hafta", "Yarından bir hafta önce", hafta, bak(hafta), RENK.turuncu], ["gip", "Bugün, GİP ortalaması", v.bugun.gun, tam(v.bugun.gip) ? v.bugun.gip : null, "#4f8a3d"],
    ...(baskaGun ? [["baska", tarihYaz(baskaGun), baskaGun, bak(baskaGun), "#8a5aa8"]] : [])];
  if (!secenek.slice(0, 3).some((x) => x[3])) return null;
  const etiket = { kesin: ["iyi", "Yarın açıklandı"], on: ["orta", "Yarın açıklandı, itiraz süresi bitmedi"], tahmin: ["mavi", "Yarın henüz açıklanmadı, tahmin"] }[yarin.durum] ?? ["orta", "Yarın bilinmiyor"];
  const secili = secenek.filter(([k, , , d]) => d && acik.has(k));
  const tarih = h("input", { type: "date", id: "ptf-baska-gun", value: baskaGun, max: v.yarin.gun, "aria-label": "Başka gün ekle", onchange: () => { baskaGun = tarih.value; acik.add("baska"); if (baskaGun && !bak(baskaGun)) u.bildir("Bu günün fiyatı elimizde yok.", true); u.ciz(); } });
  const sec = h("div", { class: "ust", role: "group", "aria-label": "Gösterilen günler" }, secenek.map(([k, ad, g, d, renk]) => h("button", { class: "seri-sec", disabled: !d, title: d ? tarihYaz(g) : "Fiyatı yok", "aria-pressed": String(!!d && acik.has(k)), onclick: () => { if (!acik.delete(k)) acik.add(k); u.ciz(); } }, h("i", { style: `background:${renk}` }), ad)), h("label", { class: "not", for: "ptf-baska-gun" }, "Başka gün"), tarih);
  const uc = (d) => { const s = d.map((x, i) => [x, i]).sort((a, b) => a[0] - b[0]); return [s[0], s[23]]; };
  const kutu = ([, ad, g, d]) => h("div", { class: "gun-ozet" }, h("b", {}, `${ad}, ${tarihYaz(g)}`), h("div", { class: "olculer" }, olcu("Ortalama", ...birimIkili(ort(d), "TL/MWh")), olcu("En pahalı saat", saatler[uc(d)[1][1]], birimli(uc(d)[1][0], "TL")), olcu("En ucuz saat", saatler[uc(d)[0][1]], birimli(uc(d)[0][0], "TL"))));
  return acilir("ptf-gunler", "Dün, bugün ve yarın: saatlik PTF", false, h("p", {}, h("span", { class: `rozet ${etiket[0]}` }, etiket[1])), sec,
    secili.length ? [h("div", { class: "gun-ozetleri" }, secili.map(kutu)),
      zamanGrafikleri(saatler, [{ ad: "Saatlik fiyat", birim: "TL/MWh", basamak: 0, boy: 250, bant: acik.has("yarin") ? yarin.bant : null, seriler: secili.map(([, ad, , veri, renk]) => ({ ad, renk, veri })) }]).el,
      h("details", {}, h("summary", {}, "Saat saat tablo"), h("div", { class: "tablo", id: "ptf-gun-tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Saat", ...secili.map(([, ad, g]) => `${ad} ${g.slice(8)}.${g.slice(5, 7)}`)].map((x) => h("th", {}, x)))), h("tbody", {}, saatler.map((s, i) => h("tr", {}, h("td", {}, s), secili.map(([, , , d]) => h("td", {}, sayi(d[i]))))))))),
    ] : not("Göstermek için yukarıdan gün seçin."), ...dugmeler);
}
