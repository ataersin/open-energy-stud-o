// Gelecek 7 günün PTF tahmini tablosu ve aynı fiyatlarla haftalık optimizasyon. Kurallar: docs/kararlar/0058-haftalik-piyasa.md
import { acilir, bilgi, debiYaz, kart, not, ort, tesis } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { sakla as karneyeSakla } from "./haftakarne.js";
import { birimi, birimli, olcuDeger } from "./olcu.js";
import { haftaGirdisi, MODLAR, suKaynagi, tabloPlani } from "./optimizasyon.js";
import { calismaTablosu, gunBasligi, gunOzeti, gunSaat, gunTablosu, SAATLER } from "./plantablo.js";
import { dosyaDugmesi, gunEkle, tarihYaz } from "./ptf.js";
import { varsayilan as planAyari } from "./takvim.js";
import { baglar } from "./topoloji.js";

const GUN = 7;
let u, renk = "eminlik", pay = 300, adim = 30, hepsi = true, bakilan = 0, bakilanGun = 0, calisan = null;
const DURUM = { kesin: "kesin", on: "ön fiyat" };
// Uydurma geçmişten gelen fiyata hiçbir yerde "kesin" denmez
const durumu = (p, g) => p.sentetik ? "uydurma" : DURUM[g.durum] ?? "tahmin";
const durumBasligi = { kesin: "Kesin PTF", "ön fiyat": "İlk fiyat", tahmin: "Tahmin", uydurma: "Uydurma" };
const tablolar = new Map(), planlar = new Map();
export const bagla = (uygulama) => { u = uygulama; };
const yuzde = (x) => `%${sayi(100 * x)}`;
const sakla = (harita, k, v) => { if (harita.size > 8) harita.clear(); harita.set(k, v); return v; };
const secmeli = (ad, liste, secili, sec) => h("div", { class: "secmeli", role: "group", "aria-label": ad }, liste.map(([v, metin]) => h("button", { "aria-pressed": String(v === secili), onclick: () => { sec(v); u.ciz(); } }, metin)));
const csv = (ad, satirlar) => u.dene(async () => {
  const yaz = (x) => typeof x === "number" ? String(+x.toFixed(4)).replace(".", ",") : x ?? "";
  u.bildir(`Tablo yazıldı: ${(await u.istek("belge_yaz", { proje_adi: u.proje().ad, ad, metin: satirlar.map((s) => s.map(yaz).join(";")).join("\r\n") + "\r\n", goster: true })).dosya}`);
});

// Yarıdan emin saat yeşil, yarıdan az emin saat turuncu; %50'de renksiz
const eminRengi = (e) => `background:rgba(${e >= 0.5 ? "46,140,87" : "209,94,20"},${(0.9 * Math.abs(e - 0.5)).toFixed(2)})`;
const fiyatRengi = (x, a, b) => { const o = b > a ? 2 * (x - a) / (b - a) - 1 : 0; return `background:rgba(${o > 0 ? "194,81,12" : "26,120,160"},${(0.38 * Math.abs(o)).toFixed(2)})`; };

// Yalnız görünüm örneği: proje verisine, tahmin motoruna veya planlamaya aktarılmaz.
export function ornekHaftaKarti() {
  const tarih = Array.from({ length: 7 }, (_, d) => gunEkle("2026-01-05", d));
  const profil = [1400, 1300, 1200, 1100, 1150, 1400, 1750, 2200, 2600, 2350, 1900, 1600, 1450, 1500, 1750, 2000, 2450, 3000, 3300, 3400, 3100, 2650, 2100, 1750];
  const fiyat = tarih.map((_, d) => profil.map((x) => x + [0, 80, 160, 40, 120, -150, -250][d]));
  const hep = fiyat.flat(), enAz = Math.min(...hep), enCok = Math.max(...hep);
  return kart(`Örnek veri: 7 günlük PTF tablosu, ${birimi("TL/MWh")}`,
    bilgi("Tamamen sentetik ekran örneği; gerçek PTF veya tahmin değildir. Projeye kaydedilmez, optimizasyonda kullanılmaz. Geçmiş fiyat yüklendiğinde yerini hesaplanan tablo alır."),
    gunSaat("ptf-ornek-hafta", tarih, (d, s) => {
      const x = fiyat[d][s];
      return { deger: olcuDeger(x, "TL/MWh"), alt: "Örnek veri", sinif: "d-ornek", stil: fiyatRengi(x, enAz, enCok), baslik: `Örnek veri, gerçek PTF değil: ${birimli(x, "TL/MWh")}` };
    }, [["Fiyat türü", tarih.map(() => "Örnek veri")], ["Ortalama", fiyat.map((g) => olcuDeger(ort(g), "TL/MWh"))]], { sade: true }),  // örnek fiyat dışa aktarılmasın
    not("Mavi ucuz, turuncu pahalı örnek saattir."));
}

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
function tahminKarti(p, v, ptfEkraninda) {
  const G = v.gunler, t = v.tahmin, tarih = G.map((g) => g.tarih), hep = G.flatMap((g) => g.fiyat), enAz = Math.min(...hep), enCok = Math.max(...hep), eminlikVar = G.some((g) => g.eminlik), eminlik = (g, s) => g.eminlik?.[pay][s] ?? null, renkli = eminlikVar ? renk : "fiyat";
  const hucre = (d, s) => {
    const g = G[d], x = g.fiyat[s], e = eminlik(g, s);
    return { deger: olcuDeger(x, "TL/MWh"), alt: e === null || renkli === "fiyat" ? durumu(p, g) : yuzde(e), sinif: `d-${g.durum}`, stil: renkli === "fiyat" ? fiyatRengi(x, enAz, enCok) : e === null ? null : eminRengi(e), baslik: `${gunBasligi(g.tarih)} ${SAATLER[s]}: ${birimli(x, "TL/MWh")}` + (g.p10 ? `. Geçmiş denemelere göre onda sekiz ${birimli(g.p10[s], "TL/MWh")} ile ${birimli(g.p90[s], "TL/MWh")} arası` : { kesin: p.sentetik ? ", uydurma fiyat" : ", açıklanan fiyat", on: ", ilk açıklanan fiyat; itiraz süresi bitene kadar değişebilir" }[g.durum] ?? "") };
  };
  const dip = [["Fiyat türü", G.map((g) => durumBasligi[durumu(p, g)])], ["Ortalama", G.map((g) => olcuDeger(ort(g.fiyat), "TL/MWh"))], ...(renkli === "eminlik" ? [["Eminlik", G.map((g) => g.eminlik ? yuzde(ort(g.eminlik[pay])) : "")], ["Denemede yanılma", G.map((g) => g.eminlik ? `± ${olcuDeger(g.yanilma, "TL/MWh")}` : "")]] : [])];
  const indir = csv(`ptf-haftalik-${tarih[0]}.csv`, [[`PTF, TL/MWh${p.sentetik ? " (uydurma geçmişten)" : ""}`], ["Saat", ...tarih.map(tarihYaz)], ["Fiyat türü", ...G.map((g) => durumu(p, g))], ...SAATLER.map((s, i) => [s, ...G.map((g) => g.fiyat[i])]), ...(eminlikVar ? [[], [`Tahminî eminlik, %: geçmiş denemelerde gerçek fiyatın ${pay} TL/MWh veya daha yakın çıkma payı. Türkiye fiyatlarıyla sınanmadı.`], ...SAATLER.map((s, i) => [s, ...G.map((g) => { const e = eminlik(g, i); return e === null ? durumu(p, g) : 100 * e; })])] : [])]);
  const ozel = G.filter((g) => g.tur !== "Normal gün");
  return kart(`Gelecek 7 günün PTF tahmini, ${birimi("TL/MWh")}`,
    h("div", { class: "ust hafta-ayar" }, eminlikVar && h("label", {}, "Renk ", secmeli("Tablonun rengi", [["eminlik", "Ne kadar eminiz?"], ["fiyat", "Ucuz ve pahalı"]], renk, (x) => { renk = x; })), eminlikVar && h("label", {}, "Kabul edilen yanılma ", secmeli("Kabul edilen yanılma", [100, 200, 300, 500].map((x) => [x, `${olcuDeger(x, "TL/MWh")} ${birimi("TL/MWh").split("/")[0]}`]), pay, (x) => { pay = x; })), h("button", { onclick: indir }, "Excel dosyası (CSV)")),
    gunSaat("ptf-hafta", tarih, hucre, dip),
    renkli === "fiyat" ? not("Mavi ucuz, turuncu pahalı saattir.") : not(`Hücredeki küçük yüzde eminliktir: geçmiş denemelere göre gerçek fiyatın bu tahmine ${birimli(pay, "TL/MWh")} veya daha yakın çıkma payı. Yaklaşık bir sayıdır, Türkiye fiyatlarıyla sınanmadı. Yeşil daha emin, turuncu daha az emin olduğumuz saattir. Hücrenin üstünde durunca olası aralık görünür.`),
    !eminlikVar && t && bilgi("Geçmiş kısa olduğu için tahminin ne kadar güvenilir olduğu ölçülemedi."),
    G.some((g) => g.durum === "on") && bilgi("Yarının fiyatı açıklandı ama kesinleşmedi: itiraz süresi bitene kadar değişebilir. Kesinleşince EPİAŞ'tan yeniden güncelleyin."),
    ozel.length > 0 && bilgi(`Bu hafta: ${ozel.map((g) => `${gunBasligi(g.tarih)} ${g.tur.toLocaleLowerCase("tr")}`).join(", ")}. Tahmin bunu hesaba katar.`),
    v.eski_gun > 0 && bilgi(`Elimizdeki son fiyat ${tarihYaz(v.son_bilinen)} gününün. Aradaki günler de tahmin edildi; fiyatları güncellerseniz tahmin iyileşir.`),
    t && h("details", { id: "ptf-hafta-nasil", open: !!ptfEkraninda }, h("summary", {}, "Bu fiyatlar nasıl hesaplandı?"), h("ol", {},
      h("li", {}, `${tarihYaz(v.son_bilinen)} gününe kadarki ${sayi(p.fiyat_tl_mwh.length / 24)} günün saatlik PTF'sine bakıldı${p.sentetik ? " (uydurma geçmiş)" : ""}.`),
      h("li", {}, t.deneme_sayisi ? `Geçmişten ${t.deneme_sayisi} hafta seçildi. Her biri, sonrası bilinmiyormuş gibi tahmin edildi ve gerçek fiyatla karşılaştırıldı.` : "Geçmiş, deneme yapmaya yetmedi."),
      h("li", {}, `Yöntem: ${t.yontem}. ${t.secim === "deneme" ? "Bu denemelerde en az yanılan yöntemdir. " : ""}${t.mae == null ? "" : `Haftanın bütününde bir saatte ortalama ${birimli(t.mae, "TL/MWh")} yanıldı${t.basit_mae > t.mae ? `; eski günü kopyalamak ${birimli(t.basit_mae, "TL/MWh")} yanılıyordu` : ""}.`}`),
      h("li", {}, ekVeri(t)))),
    h("div", { class: "ust", style: "margin-top:8px" }, h("button", { onclick: () => u.git("karne") }, "Tahmin karnesi"), ptfEkraninda ? h("button", { onclick: () => u.git("piyasa") }, "Bu fiyatlarla haftalık plan") : h("button", { onclick: () => u.git("ptf") }, "Tahmin ayarları ve ayrıntısı")));
}

// ---- Haftalık optimizasyon ----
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
    sakla(planlar, k, sonuc.map(({ karne_kaydi, ...y }) => y)); bakilan = bakilanGun = 0;
    if (!u.proje().ptf.sentetik) for (const x of sonuc) if (x.karne_kaydi) karneyeSakla(x.i, x.karne_kaydi);
    u.bildir("Haftalık plan hazır.");
  } finally { calisan = null; if (u.gorunum() === "piyasa") await u.ciz(); }
});
function planTablosu(x) {
  const p = tabloPlani(x.r, x.i), dk = x.r.adim_dk, ac = { secili: bakilanGun, sec: (d) => { bakilanGun = d; Promise.resolve(u.ciz()).then(() => document.getElementById("plan-gun")?.scrollIntoView({ block: "start", behavior: "smooth" })); } };
  return [calismaTablosu(p, "plan-hafta", ac), h("h3", {}, "Gün gün özet"), gunOzeti(p, "plan-gunler", ac),
    h("div", { id: "plan-gun" }, h("h3", {}, `${gunBasligi(p.gunler[bakilanGun].tarih)}: saat saat`), gunTablosu(p, bakilanGun, "plan-saatler"),
      dk < 60 && h("details", { id: "plan-adim-ac" }, h("summary", {}, `${dk} dakikalık adımlar ve ünite ünite`), gunTablosu(p, bakilanGun, "plan-adimlar", { adim: true }), not("İşaretli satırda bir ünite açılır veya durur.")))];
}
function planOzellikleri(x) {
  const r = x.r, o = r.ozet, madde = (ad, deger) => h("li", {}, h("b", {}, ad + ": "), deger);
  return h("div", { id: "plan-ozellik" }, h("h3", {}, "Bu optimizasyonun özellikleri"), h("div", { class: "ikili dar" }, h("ul", {},
    madde("İşletme türü", `${r.mod}. ${MODLAR[Object.keys(MODLAR).find((k) => MODLAR[k][0] === r.mod)]?.[1] ?? ""}`), madde("Zaman adımı", `${r.adim_dk} dakika`), madde("Göl", `${birimli(o.ilk_hacim_hm3, "hm³", 2)} ile başlar, ${birimli(o.hacim_hm3, "hm³", 2)} ile biter`),
    madde("Ünite açılışı", `${sayi(o.baslatma)} kez, açma kapama gideri ${birimli(o.ac_kapa_gideri_tl, "TL")}`), madde("Savaktan giden", o.savak_hm3 > 1e-6 ? birimli(o.savak_hm3, "hm³", 3) : "yok"), madde("Plan başında üniteler", "Optimizasyon ekranında çalışıyor işaretliyse çalışıyor, değilse duruyor sayıldı; en az süresini doldurduğu varsayıldı"), madde("Fiyat", r.fiyat_kaynagi), madde("Gelen su", suKaynagi(r)), o.cozum_farki != null && madde("En iyi gelire uzaklık", `en çok %${sayi(100 * o.cozum_farki, 2)}`)),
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
    x && [iyi.length > 1 && h("h3", {}, x.ad), ...planTablosu(x), planOzellikleri(x)]);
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

// 7 günlük seri karışıktır: içinde tahmin varsa kaynağı tahmindir, kaç saatinin ne olduğu yazılır
export function haftaKaynagi(p, v) {
  const n = (d) => 24 * v.gunler.filter((g) => g.durum === d).length, saat = [["kesin", "kesin PTF"], ["on", "ilk fiyat"], ["tahmin", "tahmin"]].filter(([d]) => n(d)).map(([d, ad]) => `${n(d)} saat ${ad}`).join(", ");
  return p.sentetik ? { tur: "sentetik", ad: "Uydurma geçmişten 7 günlük PTF" } : { tur: n("tahmin") ? "tahmin" : "girdi", ad: `7 günlük PTF: ${saat}` };
}
// PTF tahmini ekranının ilk bölümü: Piyasa ekranındaki tablonun kendisi. Döner: tablo veya null, kart
export async function haftaTahmini(p, ilk) {
  try { const v = await tabloAl(p, ilk); return { v, kart: tahminKarti(p, v, true) }; } catch (e) { return { v: null, kart: kart("Gelecek 7 günün PTF tahmini", h("p", { class: "bilgi hata" }, e.message)) }; }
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
