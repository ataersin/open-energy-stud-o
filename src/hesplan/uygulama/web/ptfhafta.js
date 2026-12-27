// Gelecek 7 günün PTF tahmini tablosu ve aynı fiyatlarla haftalık optimizasyon. Kurallar: docs/kararlar/0058-haftalik-piyasa.md
import { acilir, bilgi, debiYaz, kart, not, ort, tesis } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { sakla as karneyeSakla } from "./haftakarne.js";
import { birimi, birimli, olcuDeger } from "./olcu.js";
import { haftaGirdisi, MODLAR } from "./optimizasyon.js";
import { dosyaDugmesi, gunEkle, tarihYaz } from "./ptf.js";
import { varsayilan as planAyari } from "./takvim.js";
import { baglar } from "./topoloji.js";

const GUN = 7, KISA = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"], SAATLER = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, "0")}:00`);
let u, renk = "eminlik", pay = 300, adim = 30, hepsi = true, olcut = "mwh", bakilan = 0, calisan = null;
const DURUM = { kesin: "kesin", on: "ön fiyat" };
const tablolar = new Map(), planlar = new Map();
export const bagla = (uygulama) => { u = uygulama; };
const yuzde = (x) => `%${sayi(100 * x)}`, gunBasligi = (t) => `${KISA[new Date(t + "T00:00Z").getUTCDay()]} ${t.slice(8)}.${t.slice(5, 7)}`;
const sakla = (harita, k, v) => { if (harita.size > 8) harita.clear(); harita.set(k, v); return v; };
const secmeli = (ad, liste, secili, sec) => h("div", { class: "secmeli", role: "group", "aria-label": ad }, liste.map(([v, metin]) => h("button", { "aria-pressed": String(v === secili), onclick: () => { sec(v); u.ciz(); } }, metin)));
const csv = (ad, satirlar) => u.dene(async () => {
  const yaz = (x) => typeof x === "number" ? String(+x.toFixed(4)).replace(".", ",") : x ?? "";
  u.bildir(`Tablo yazıldı: ${(await u.istek("belge_yaz", { proje_adi: u.proje().ad, ad, metin: satirlar.map((s) => s.map(yaz).join(";")).join("\r\n") + "\r\n", goster: true })).dosya}`);
});

// Excel gibi: üstte günler, solda saatler. hucre(gün, saat): {deger, alt, stil, baslik}; dipler: [[ad, [gün başına yazı]], ...]
function gunSaat(id, gunler, hucre, dipler) {
  const td = (c) => h("td", { style: c.stil, title: c.baslik }, c.deger, c.alt != null && h("small", {}, c.alt));
  return h("div", { class: "tablo hafta-tablo", id }, h("table", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Saat"), gunler.map((t) => h("th", { scope: "col" }, gunBasligi(t))))),
    h("tbody", {}, SAATLER.map((s, i) => h("tr", {}, h("th", { scope: "row" }, s), gunler.map((_, g) => td(hucre(g, i)))))),
    h("tfoot", {}, dipler.map(([ad, l]) => h("tr", {}, h("th", { scope: "row" }, ad), l.map((x) => h("td", {}, x)))))));
}
// Yarıdan emin saat yeşil, yarıdan az emin saat turuncu; %50'de renksiz
const eminRengi = (e) => `background:rgba(${e >= 0.5 ? "46,140,87" : "209,94,20"},${(0.9 * Math.abs(e - 0.5)).toFixed(2)})`;
const fiyatRengi = (x, a, b) => { const o = b > a ? 2 * (x - a) / (b - a) - 1 : 0; return `background:rgba(${o > 0 ? "194,81,12" : "26,120,160"},${(0.38 * Math.abs(o)).toFixed(2)})`; };

// Yük, rüzgâr ve güneş tahmininin tabloda nasıl kullanıldığı
function ekVeri(t) {
  const x = t.ileri, fark = x && ` Geçmiş denemelerde bu, hatayı ${birimli(x.onsuz, "TL/MWh")} yerine ${birimli(x.mae, "TL/MWh")} yaptı.`;
  const eksik = t.ileri_eksik?.length ? " Rüzgâr ve güneşin sonraki günleri henüz kullanılamıyor: ne kadar tuttuklarını ölçmek için eski tahminlerden en az 42 gün gerekli." : x?.eksik_deneme ? ` ${sayi(x.eksik_deneme)} denemede eski tahminler yetmediği için sonraki günlerin rüzgârı ve güneşi kullanılamadı.` : "";
  if (x?.secildi) return `Tüketim, rüzgâr ve güneş tahmini yalnız yarın için değil, bilindiği kadar sonraki günler için de kullanıldı. Yarından sonraki tüketim, geçen haftanın aynı gününden bulunur; uzak günün rüzgârı ve güneşi, geçmişte tuttuğu kadar hesaba katılır.${fark}${eksik}`;
  if (!t.kullanilan_ek.some((k) => ["yuk", "ruzgar", "gunes"].includes(k))) return "Tüketim, rüzgâr ve güneş tahmini yok; yalnız fiyat geçmişine bakıldı. EPİAŞ hesabı bağlanınca bunlar da gelir.";
  return `Yarın için tüketim, rüzgâr ve güneş tahmini de kullanıldı. ${x ? "Bunların 7 günlük hâli de denendi ama sizin fiyat geçmişinizde işe yaramadı; bu yüzden sonraki günlerde yalnız fiyat geçmişine bakılır." : "Sonraki günlerde bunlar bilinmediği için yalnız fiyat geçmişine bakılır; bu yüzden eminlik azalır."}${eksik}`;
}
async function tabloAl(p, ilk) {
  const k = JSON.stringify([p, ilk]);
  return tablolar.get(k) ?? sakla(tablolar, k, await u.istek("ptf_tablosu", { ptf: p, ilk, gun: GUN }));
}
function tahminKarti(p, v) {
  const G = v.gunler, t = v.tahmin, tarih = G.map((g) => g.tarih), hep = G.flatMap((g) => g.fiyat), enAz = Math.min(...hep), enCok = Math.max(...hep), eminlikVar = G.some((g) => g.eminlik), eminlik = (g, s) => g.eminlik?.[pay][s] ?? null, renkli = eminlikVar ? renk : "fiyat";
  const hucre = (d, s) => {
    const g = G[d], x = g.fiyat[s], e = eminlik(g, s);
    return { deger: olcuDeger(x, "TL/MWh"), alt: DURUM[g.durum] ?? (e === null || renkli === "fiyat" ? null : yuzde(e)), stil: renkli === "fiyat" ? fiyatRengi(x, enAz, enCok) : e === null ? null : eminRengi(e), baslik: `${gunBasligi(g.tarih)} ${SAATLER[s]}: ${birimli(x, "TL/MWh")}` + (g.p10 ? `. Geçmiş denemelere göre onda sekiz ${birimli(g.p10[s], "TL/MWh")} ile ${birimli(g.p90[s], "TL/MWh")} arası` : { kesin: ", açıklanan fiyat", on: ", ilk açıklanan fiyat; itiraz süresi bitene kadar değişebilir" }[g.durum] ?? "") };
  };
  const dip = [["Ortalama", G.map((g) => olcuDeger(ort(g.fiyat), "TL/MWh"))], ...(renkli === "eminlik" ? [["Eminlik", G.map((g) => DURUM[g.durum] ?? yuzde(ort(g.eminlik[pay])))], ["Denemede yanılma", G.map((g) => g.eminlik ? `± ${olcuDeger(g.yanilma, "TL/MWh")}` : "")]] : [])];
  const indir = csv(`ptf-haftalik-${tarih[0]}.csv`, [[`PTF, TL/MWh${p.sentetik ? " (uydurma geçmişten)" : ""}`], ["Saat", ...tarih.map(tarihYaz)], ["Fiyat türü", ...G.map((g) => DURUM[g.durum] ?? "tahmin")], ...SAATLER.map((s, i) => [s, ...G.map((g) => g.fiyat[i])]), ...(eminlikVar ? [[], [`Tahminî eminlik, %: geçmiş denemelerde gerçek fiyatın ${pay} TL/MWh veya daha yakın çıkma payı. Türkiye fiyatlarıyla sınanmadı.`], ...SAATLER.map((s, i) => [s, ...G.map((g) => { const e = eminlik(g, i); return e === null ? DURUM[g.durum] : 100 * e; })])] : [])]);
  const ozel = G.filter((g) => g.tur !== "Normal gün");
  return kart(`Gelecek 7 günün PTF tahmini, ${birimi("TL/MWh")}`,
    h("div", { class: "ust hafta-ayar" }, eminlikVar && h("label", {}, "Renk ", secmeli("Tablonun rengi", [["eminlik", "Ne kadar eminiz?"], ["fiyat", "Ucuz ve pahalı"]], renk, (x) => { renk = x; })), eminlikVar && h("label", {}, "Kabul edilen yanılma ", secmeli("Kabul edilen yanılma", [100, 200, 300, 500].map((x) => [x, `${olcuDeger(x, "TL/MWh")} ${birimi("TL/MWh").split("/")[0]}`]), pay, (x) => { pay = x; })), h("button", { onclick: indir }, "Excel dosyası (CSV)")),
    gunSaat("ptf-hafta", tarih, hucre, dip),
    renkli === "fiyat" ? not("Mavi ucuz, turuncu pahalı saattir.") : not(`Hücredeki küçük yüzde eminliktir: geçmiş denemelere göre gerçek fiyatın bu tahmine ${birimli(pay, "TL/MWh")} veya daha yakın çıkma payı. Yaklaşık bir sayıdır, Türkiye fiyatlarıyla sınanmadı. Yeşil daha emin, turuncu daha az emin olduğumuz saattir. Hücrenin üstünde durunca olası aralık görünür.`),
    !eminlikVar && t && bilgi("Geçmiş kısa olduğu için tahminin ne kadar güvenilir olduğu ölçülemedi."),
    G.some((g) => g.durum === "on") && bilgi("Yarının fiyatı açıklandı ama kesinleşmedi: itiraz süresi bitene kadar değişebilir. Kesinleşince EPİAŞ'tan yeniden güncelleyin."),
    ozel.length > 0 && bilgi(`Bu hafta: ${ozel.map((g) => `${gunBasligi(g.tarih)} ${g.tur.toLocaleLowerCase("tr")}`).join(", ")}. Tahmin bunu hesaba katar.`),
    v.eski_gun > 0 && bilgi(`Elimizdeki son fiyat ${tarihYaz(v.son_bilinen)} gününün. Aradaki günler de tahmin edildi; fiyatları güncellerseniz tahmin iyileşir.`),
    t && h("details", { id: "ptf-hafta-nasil" }, h("summary", {}, "Bu fiyatlar nasıl hesaplandı?"), h("ol", {},
      h("li", {}, `${tarihYaz(v.son_bilinen)} gününe kadarki ${sayi(p.fiyat_tl_mwh.length / 24)} günün saatlik PTF'sine bakıldı${p.sentetik ? " (uydurma geçmiş)" : ""}.`),
      h("li", {}, t.deneme_sayisi ? `Geçmişten ${t.deneme_sayisi} hafta seçildi. Her biri, sonrası bilinmiyormuş gibi tahmin edildi ve gerçek fiyatla karşılaştırıldı.` : "Geçmiş, deneme yapmaya yetmedi."),
      h("li", {}, `Yöntem: ${t.yontem}. ${t.secim === "deneme" ? "Bu denemelerde en az yanılan yöntemdir. " : ""}${t.mae == null ? "" : `Haftanın bütününde bir saatte ortalama ${birimli(t.mae, "TL/MWh")} yanıldı${t.basit_mae > t.mae ? `; eski günü kopyalamak ${birimli(t.basit_mae, "TL/MWh")} yanılıyordu` : ""}.`}`),
      h("li", {}, ekVeri(t)))),
    h("div", { class: "ust", style: "margin-top:8px" }, h("button", { onclick: () => u.git("karne") }, "Tahmin karnesi"), h("button", { onclick: () => u.git("ptf") }, "Tahmin ayarları ve ayrıntısı")));
}

// ---- Haftalık optimizasyon ----
const OLCUT = { mwh: ["Üretim", "MWh", (x) => x.mwh, (v) => sayi(v, v < 10 ? 1 : 0)], debi: ["Geçen su", "m³/s", (x) => x.turbin_m3s, debiYaz], gelir: ["Gelir", "TL", (x) => x.gelir_tl, (v) => olcuDeger(v, "TL")], hacim: ["Göldeki su", "hm³", (x) => x.hacim_hm3, (v) => olcuDeger(v, "hm³", 2)] };
// Aynı akarsuda bağlı santralin suyu öbürünün kararına bağlıdır; onlar birlikte planlanır. Her küme bir kez çözülür
function kumeler() {
  const p = u.proje(), l = baglar(p), kume = p.santraller.map((_, i) => i);
  for (let n = 0; n < kume.length; n++) for (const b of l) kume[b.ust] = kume[b.alt] = Math.min(kume[b.ust], kume[b.alt]);
  const hepsiL = [...new Set(kume)].map((k) => p.santraller.map((_, i) => i).filter((i) => kume[i] === k));
  return hepsi ? hepsiL : hepsiL.filter((k) => k.includes(u.secili()));
}
const adlari = (k) => k.map((i) => u.proje().santraller[i].ad).join(", ");
function girdiler(ilk) {
  const yollar = baglar(u.proje());
  return Promise.all(kumeler().map(async (k) => ({ k, ad: adlari(k), g: await Promise.all(k.map((i) => haftaGirdisi(i, { zaman: `${ilk}T00:00`, adim_dk: adim, gun: GUN }))), baglantilar: yollar.filter((b) => k.includes(b.ust)).map((b) => ({ ust: k.indexOf(b.ust), alt: k.indexOf(b.alt), ulasim_saat: b.ulasim_saat })) })));
}
const sakli = (g) => ({ ...g, optimizasyon: { ...g.optimizasyon, sakla: true } });
// Bir kümenin planı: santral başına satır; ortak planda ilk satır, tek tek planlamayla farkı da taşır
async function kumeyiCoz(x) {
  const satir = ({ karne_kaydi, ...r }, n) => ({ i: x.k[n], ad: u.proje().santraller[x.k[n]].ad, r, karne_kaydi });
  if (x.k.length === 1) return [satir(await u.istek("optimizasyon", sakli(x.g[0])), 0)];
  const { santraller, ...ortak } = await u.istek("optimizasyon_ortak", { santraller: x.g.map(sakli), baglantilar: x.baglantilar });
  return santraller.map((r, n) => ({ ...satir(r, n), ...(n ? {} : { ortak: { ...ortak, adlar: x.ad } }) }));
}
const anahtar = (l) => u.projeNo() + JSON.stringify(l);
const calistir = (ilk) => u.dene(async () => {
  if (calisan) return;
  if (u.hataliMi()) throw new Error("Önce kırmızı kutuları düzeltin.");
  const bekle = u.bekci(), l = await bekle(girdiler(ilk)), k = anahtar(l), sonuc = [];
  try {
    for (const [n, x] of l.entries()) {
      calisan = `${x.ad} için en kazançlı ${x.k.length > 1 ? "ortak " : ""}hafta aranıyor (${n + 1} / ${l.length})`; u.bildir(calisan); if (u.gorunum() === "piyasa") await bekle(u.ciz());
      try { sonuc.push(...await bekle(kumeyiCoz(x))); } catch (e) { if (e.gecis || e.durduruldu || l.length === 1) throw e; sonuc.push({ i: x.k[0], ad: x.ad, hata: e.message }); }
    }
    sakla(planlar, k, sonuc.map(({ karne_kaydi, ...y }) => y)); bakilan = 0;
    if (!u.proje().ptf.sentetik) for (const x of sonuc) if (x.karne_kaydi) karneyeSakla(x.i, x.karne_kaydi);
    u.bildir("Haftalık plan hazır.");
  } finally { calisan = null; if (u.gorunum() === "piyasa") await u.ciz(); }
});
function planTablosu(r) {
  const [ad, birim, al, yaz] = OLCUT[olcut], bul = new Map(r.saatler.map((x) => [x.zaman.slice(0, 13), x])), tarih = r.gunler.map((g) => g.tarih), degerler = r.saatler.map(al), a = olcut === "hacim" ? Math.min(...degerler) : 0, b = Math.max(...degerler), dk = (x) => x.calisma_saat > 0 && x.calisma_saat < 1 - 1e-9 ? `${sayi(60 * x.calisma_saat)} dk` : null;
  const hucre = (d, s) => {
    const x = bul.get(`${tarih[d]}T${SAATLER[s].slice(0, 2)}`), v = al(x), bos = olcut !== "hacim" && !(x.turbin_m3s > 0);
    return { deger: bos ? "" : yaz(v), alt: dk(x), stil: bos || !(b > a) ? null : `background:rgba(26,120,160,${(0.08 + 0.42 * Math.max(0, (v - a) / (b - a))).toFixed(2)})`, baslik: `${gunBasligi(tarih[d])} ${SAATLER[s]}: PTF ${birimli(x.ptf, "TL/MWh")}, ` + (x.turbin_m3s > 0 ? `${debiYaz(x.turbin_m3s)} ${birimi("m³/s")}, ${sayi(x.mwh, 2)} MWh, ${birimli(x.gelir_tl, "TL")}` : "çalışmıyor") };
  };
  return [h("div", { class: "ust hafta-ayar" }, secmeli("Tabloda ne görünsün?", Object.entries(OLCUT).map(([k, [x]]) => [k, x]), olcut, (x) => { olcut = x; }), h("button", { onclick: csv(`haftalik-plan-${tarih[0]}.csv`, [["Gün", "Saat", "PTF TL/MWh", "Türbin debisi m³/s", "Çalışma saat", "Üretim MWh", "Gelir TL", "Göl hm³"], ...r.saatler.map((x) => [x.zaman.slice(0, 10), x.zaman.slice(11, 16), x.ptf, x.turbin_m3s, x.calisma_saat, x.mwh, x.gelir_tl, x.hacim_hm3])]) }, "Excel dosyası (CSV)")),
    gunSaat("plan-hafta", tarih, hucre, [["Ortalama PTF", r.gunler.map((g) => olcuDeger(g.ptf, "TL/MWh"))], ["Satış fiyatı", r.gunler.map((g) => g.satis_ptf == null ? "" : olcuDeger(g.satis_ptf, "TL/MWh"))], ["Çalışma, saat", r.gunler.map((g) => sayi(g.calisma_saat, 1))], ["Geçen su, " + birimi("hm³"), r.gunler.map((g) => olcuDeger(g.su_hm3, "hm³", 3))], ["Üretim, MWh", r.gunler.map((g) => sayi(g.mwh, 1))], ["Gelir, " + birimi("TL"), r.gunler.map((g) => olcuDeger(g.gelir_tl, "TL"))], ["Gün sonu göl, " + birimi("hm³"), r.gunler.map((g) => olcuDeger(g.hacim_hm3, "hm³", 2))]]),
    not(`${ad}, ${birimi(birim)}. Boş hücrede santral durur. Hücrenin üstünde durunca o saatin fiyatı, debisi ve geliri görünür. Saatin yalnız bir bölümünde çalışıyorsa süresi altında yazar.`)];
}
function planOzellikleri(x) {
  const r = x.r, o = r.ozet, madde = (ad, deger) => h("li", {}, h("b", {}, ad + ": "), deger);
  return h("div", { id: "plan-ozellik" }, h("h3", {}, "Bu optimizasyonun özellikleri"), h("div", { class: "ikili dar" }, h("ul", {},
    madde("İşletme türü", `${r.mod}. ${MODLAR[Object.keys(MODLAR).find((k) => MODLAR[k][0] === r.mod)]?.[1] ?? ""}`), madde("Zaman adımı", `${r.adim_dk} dakika`), madde("Göl", `${birimli(o.ilk_hacim_hm3, "hm³", 2)} ile başlar, ${birimli(o.hacim_hm3, "hm³", 2)} ile biter`),
    madde("Ünite açılışı", `${sayi(o.baslatma)} kez, açma kapama gideri ${birimli(o.ac_kapa_gideri_tl, "TL")}`), madde("Savaktan giden", o.savak_hm3 > 1e-6 ? birimli(o.savak_hm3, "hm³", 3) : "yok"), madde("Plan başında üniteler", "Optimizasyon ekranında çalışıyor işaretliyse çalışıyor, değilse duruyor sayıldı; en az süresini doldurduğu varsayıldı"), madde("Fiyat", r.fiyat_kaynagi), madde("Gelen su", r.ustten ? `${r.su_kaynagi}; ${r.ustten.join(", ")} planında bırakılan su da eklendi` : r.su_kaynagi), o.cozum_farki != null && madde("En iyi gelire uzaklık", `en çok %${sayi(100 * o.cozum_farki, 2)}`)),
    h("div", {}, r.kurallar.map((k) => h("div", {}, h("b", {}, k.ad), h("ul", { class: "opt-kural" }, k.maddeler.map((m) => h("li", {}, m))))))),
    r.son_uyari && bilgi(r.son_uyari), not("Gelir, tahmin edilen fiyat ve suyla bulundu; gerçek gelir tahminin tutmadığı kadar değişir."));
}
// Ortak plan ne kazandırdı? Karşılaştırma: her santral yalnız kendi gelirini yükseltir
function ortakNotu({ adlar, gelir_tl: a, ayri_tl: b, ayri_secildi: ayri, ayri_sure_bitti: sure, cozum_farki: fark }) {
  const metin = sure ? "Karşılaştırma için tek tek plan süre içinde bulunamadı." : b === null ? "Santraller tek tek planlansaydı alttaki, üstten gelen suyla kurallarına uyamıyordu." : ayri ? "Süre içinde tek tek planlamadan daha iyi bir ortak plan bulunamadı; tek tek plan kullanıldı. 1 saatlik adımla yeniden deneyebilirsiniz." : b - a >= 1 ? `Santraller tek tek planlansaydı gelir ${birimli(b - a, "TL")} fazla olurdu, ama üniteler daha çok açılıp kapanırdı; seçtiğiniz işletme türü bunu istemiyor.` : a - b < 1 ? "Santraller tek tek planlansaydı gelir aynı olurdu." : `Santraller tek tek planlansaydı gelir ${birimli(a - b, "TL")} (%${sayi(100 * (a - b) / Math.abs(b), 2)}) az olurdu.`;
  return h("p", { class: "bilgi", "data-ortak": "" }, h("b", {}, `${adlar} birlikte planlandı: ${birimli(a, "TL")}. `), metin, fark === null ? "" : ` Bundan iyisi varsa en çok %${sayi(100 * fark, 2)} fazladır.`);
}
function planSonucu(l) {
  const iyi = l.filter((x) => x.r), x = iyi[Math.min(bakilan, iyi.length - 1)], top = (f) => iyi.reduce((a, y) => a + f(y.r.ozet), 0);
  return h("div", { id: "hafta-plan" }, l.filter((y) => y.hata).map((y) => bilgi(`${y.ad}: ${y.hata}`)),
    iyi.filter((y) => y.ortak).map((y) => ortakNotu(y.ortak)),
    iyi.length > 0 && h("div", { class: "tablo", id: "hafta-santral" }, h("table", {}, h("thead", {}, h("tr", {}, ["Santral", `Gelir ${birimi("TL")}`, "Üretim MWh", `Geçen su ${birimi("hm³")}`, `Satış fiyatı ${birimi("TL/MWh")}`, "Çalışma, saat"].map((y) => h("th", {}, y)))), h("tbody", {},
      iyi.map((y, n) => { const o = y.r.ozet; return h("tr", { class: y === x && iyi.length > 1 ? "secili" : null }, h("td", {}, iyi.length > 1 ? h("button", { class: "sade", onclick: () => { bakilan = n; u.ciz(); } }, y.ad) : y.ad), [olcuDeger(o.gelir_tl, "TL"), sayi(o.mwh, 1), olcuDeger(o.su_hm3, "hm³", 3), o.satis_ptf == null ? "" : olcuDeger(o.satis_ptf, "TL/MWh"), sayi(o.calisma_saat, 1)].map((z) => h("td", {}, z))); }),
      iyi.length > 1 && h("tr", {}, [h("b", {}, "Toplam"), olcuDeger(top((o) => o.gelir_tl), "TL"), sayi(top((o) => o.mwh), 1), olcuDeger(top((o) => o.su_hm3), "hm³", 3), "", ""].map((z) => h("td", {}, z)))))),
    x && [iyi.length > 1 && h("h3", {}, x.ad), ...planTablosu(x.r), planOzellikleri(x)]);
}
async function planKarti(ilk) {
  const l = kumeler(), tek = u.proje().santraller.length === 1, bagli = l.filter((k) => k.length > 1), a = (tesis().optimizasyon ??= {}), p = planAyari(), rez = u.proje().santraller[u.secili()].rezervuar;
  let sonuc = null, hata = null;
  if (l.length) try { sonuc = planlar.get(anahtar(await girdiler(ilk))); } catch (e) { hata = e.message; }
  const mod = a.mod ?? "dengeli", eski = !sonuc && planlar.size > 0;
  return kart("Bu fiyatlarla haftalık optimizasyon", not(`${gunBasligi(ilk)} 00:00'dan başlayarak 7 gün boyunca hangi saatte ne kadar üretileceğini bulur: göl sınırlarını aşmadan, suyu pahalı saatlere saklar.`),
    h("div", { class: "ust hafta-ayar" }, !tek && secmeli("Hangi santraller?", [[true, "Bütün santraller"], [false, `Yalnız ${u.proje().santraller[u.secili()].ad}`]], hepsi, (x) => { hepsi = x; }),
      h("label", {}, "Zaman adımı ", secmeli("Zaman adımı", [[30, "30 dakika"], [60, "1 saat"]], adim, (x) => { adim = x; })),
      h("label", {}, "İşletme türü ", secmeli("İşletme türü", Object.entries(MODLAR).map(([k, [ad]]) => [k, ad]), mod, (x) => u.degistir(() => { for (const i of l.flat()) (tesis(i).optimizasyon ??= {}).mod = x; })))),
    u.sayiAlani({ ad: tek ? "Plan başında göldeki su" : `${u.proje().santraller[u.secili()].ad}: plan başında göldeki su`, birim: "hm³", onEk: "hafta", alt: rez.min_hm3, ust: rez.maks_hm3, deger: Math.min(rez.maks_hm3, Math.max(rez.min_hm3, p.hacim_hm3)), yaz: (x) => { p.hacim_hm3 = x; setTimeout(u.ciz, 0); } }),
    h("div", { class: "ust", style: "margin:8px 0" }, h("button", { class: "ana", id: "hafta-calistir", disabled: !!calisan || !l.length, onclick: calistir(ilk) }, calisan ? "Aranıyor…" : "Haftayı optimize et"), h("button", { onclick: () => u.git("optimizasyon") }, "Ünite kuralları, arıza ve ayrıntı")),
    bagli.map((k) => bilgi(`${adlari(k)} aynı akarsuda birbirine bağlı: üsttekinin bıraktığı su, yolda geçen süreden sonra alttakine gelir. Bu yüzden birlikte planlanırlar. Ayrı akarsulardaysa bağlantıyı Santral ağı ekranında kaldırın.`)),
    calisan && h("p", { class: "bilgi suruyor" }, `${calisan}. Zor durumlarda santral başına bir dakikayı, ortak planda birkaç dakikayı bulabilir.`), hata && h("p", { class: "bilgi hata" }, hata), !calisan && eski && bilgi("Girdiler değişti. Haftayı yeniden optimize edin."), sonuc && planSonucu(sonuc), sonuc && !u.proje().ptf.sentetik && h("p", { class: "not" }, "Bu plan saklandı. Hafta bitince gerçek fiyatla karşılaştırılır: ", h("button", { class: "sade", onclick: () => u.git("karne") }, "Haftalık karne")));
}

// ilk: yarın
export async function haftaKartlari(ilk) {
  const p = u.proje().ptf;
  if (!p) return [kart("Gelecek 7 günün PTF tahmini", h("p", {}, "Tahmin için geçmiş fiyat gerekir. EPİAŞ hesabınızı bağlayın, EPİAŞ dosyası seçin veya denemek için uydurma geçmiş kullanın."), h("div", { class: "ust" }, dosyaDugmesi("EPİAŞ dosyası seç"), h("button", { id: "hafta-ornek", onclick: u.dene(async () => { const v = await u.istek("ptf_ornek"); u.degistir((x) => { x.ptf = { ilk_gun: v.ilk_gun, fiyat_tl_mwh: v.fiyat_tl_mwh, etken: v.etken, sentetik: true }; }); await u.ciz(); }) }, "Uydurma geçmişle dene")))];
  let v;
  try { v = await tabloAl(p, ilk); } catch (e) { return [kart("Gelecek 7 günün PTF tahmini", h("p", { class: "bilgi hata" }, e.message))]; }
  return [p.sentetik && bilgi("Aşağıdaki fiyatlar uydurma geçmişten gelir, gerçek PTF tahmini değildir."), tahminKarti(p, v), await planKarti(ilk)];
}

// Gerçekleşen fiyatların kısa özeti. v: epias_goster (31 gün), seri: PTF boşsa dosyadan doldurulmuş
export function gerceklesen(v) {
  const n = v.gunler.length, ay = v.bugun.gun.slice(0, 7), ayBasi = v.gunler.findIndex((g) => g.startsWith(ay)), S = v.seriler, dilim = [["Dün", n - 2, n - 1], ["Bugün", n - 1, n], ["Son 7 gün", n - 7, n], ["Bu ay", ayBasi, n]];
  const ortala = (d) => { const l = d.filter((x) => x != null); return l.length ? olcuDeger(ort(l), "TL/MWh") : "yok"; }, satir = [["ptf", "PTF", "gün öncesi"], ["gip", "GİP", "gün içi ortalaması"], ["smf", "SMF", "dengeleme"]].filter(([k]) => S[k].some((x) => x != null));
  if (!satir.length) return null;
  return kart(`Gerçekleşen ortalama fiyatlar, ${birimi("TL/MWh")}`, h("div", { class: "tablo", id: "gerceklesen" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, ""), dilim.map(([ad]) => h("th", {}, ad)))), h("tbody", {}, satir.map(([k, ad, ek]) => h("tr", {}, h("td", {}, h("b", {}, ad), ` ${ek}`), dilim.map(([, a, b]) => h("td", {}, ortala(S[k].slice(24 * a, 24 * b))))))))));
}
export const yarin = (bugun) => gunEkle(bugun, 1);
