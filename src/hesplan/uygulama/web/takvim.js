// İşletme takvimi: hava ve PTF tahminiyle günlük, haftalık veya aylık plan. Kurallar: docs/kararlar/0009-isletme-takvimi.md
import { kuralAyari } from "./kotlar.js";
import { baslik, bilgi, debiYaz, dusuEgrisi, hesapGirdisi, kart, not, olcu, seviye, tesis } from "./ekranlar.js";
import { neden } from "./neden.js";
import { aylar, cubuk, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { sayiUyarisi } from "./sayioku.js";

const GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"], KISA_GUN = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"], UFUK = [[1, "Günlük"], [3, "3 günlük"], [7, "Haftalık"], [30, "Aylık"]];
const sonuclar = new Map();
let acilan = null, u, saat = 19, secili = 0, hesapliyor = false;
export const bagla = (uygulama) => { u = uygulama; };
const ekle = (iso, g) => new Date(Date.parse(iso + "T00:00Z") + g * 864e5).toISOString().slice(0, 10);
const haftaGunu = (iso) => (new Date(iso + "T00:00Z").getUTCDay() + 6) % 7, kisa = (iso) => `${+iso.slice(8)} ${aylar[+iso.slice(5, 7) - 1]}`;
const debiBasamak = (g) => Math.max(...g.map((x) => x.gelen_m3s)) < 10 ? 2 : 1;
const para = (x) => Math.abs(x) >= 1e6 ? `${sayi(x / 1e6, 1)} mn` : `${sayi(x / 1e3)} bin`;

function ayar() {
  const s = u.proje().santraller[u.secili()], t = tesis();
  const yarin = ekle(u.acilis().bugun, 1), i = (t.isletme ??= { gun: 7, baslangic: yarin, hacim_hm3: s.rezervuar.baslangic_hm3, gunluk: [] });  // gün öncesi piyasasında yarın satılır
  if (acilan !== u.projeNo()) { acilan = u.projeNo(); if (i.baslangic < u.acilis().bugun) i.baslangic = yarin; }  // eski proje geçmiş günde açılmasın
  return i;
}
function girdi(i = u.secili()) {
  const g = hesapGirdisi(i), s = u.proje().santraller[i], t = tesis(i), a = { hacim_hm3: s.rezervuar.baslangic_hm3, ...(i === u.secili() ? ayar() : t.isletme) };
  return { ad: s.ad, gun: a.gun, baslangic: a.baslangic, akis_m3s: g.akis_m3s, can_suyu_orani: g.can_suyu_orani, santral: s.santral, rezervuar: g.rezervuar, baslangic_hm3: a.hacim_hm3, son_hacim_hm3: a.son_hacim_hm3 ?? null, kural: t.kural?.uygula ? kuralAyari(i) : null, dusu_egrisi: dusuEgrisi(i),
    yagis_normal_mm: t.yagis_mm ?? null, hava: a.hava ?? null, nehir: a.nehir ?? null, bugunku_akis_m3s: a.bugunku_akis ?? null, ptf: g.ptf, ortalama_fiyat_tl_mwh: g.ptf ? null : g.ortalama_fiyat_tl_mwh };
}
// Akarsudaki bütün santraller, seçili santralin takvimiyle
export function ortakGirdi() {
  const { gun, baslangic, ptf, ortalama_fiyat_tl_mwh } = girdi();
  return { gun: Math.min(gun, 7), baslangic, ptf, ortalama_fiyat_tl_mwh, santraller: u.proje().santraller.map((s, i) => { const { ptf: _, ...g } = girdi(i); return i ? { ...g, ulasim_saat: Math.round(s.ulasim_saat ?? 0) } : g; }) };
}
const anahtar = () => u.projeNo() + JSON.stringify(girdi());

export const sonPlan = () => sonuclar.get(anahtar());
const denenen = new Set();  // hata veren girdi kendiliğinden yeniden denenmez
async function hesapla(k) {
  if (hesapliyor) return;
  hesapliyor = true; denenen.add(k); u.bildir("Simülasyon sürüyor");
  try { sonuclar.set(k, await u.istek("takvim", girdi())); secili = 0; hata = null; u.bildir("Simülasyon hazır."); }
  catch (e) { hata = { k, metin: e.message }; u.bildir(e.message, true); }
  finally { hesapliyor = false; }
  if (["takvim", "teklif"].includes(u.gorunum())) u.ciz(); else u.agac();
}
export async function hesaplat(gun) {
  if (gun && ayar().gun !== gun) u.degistir(() => { ayar().gun = gun; });
  const k = anahtar();
  if (sonuclar.has(k)) return u.ciz();
  const is = hesapla(k); u.ciz(); await is;
}
let hata = null, acik = false;

export function takvimEkrani() {
  const a = ayar(), t = tesis(), s = u.proje().santraller[u.secili()], r = s.rezervuar, k = anahtar(), sonuc = sonuclar.get(k), degis = (is) => { u.degistir(is); u.ciz(); }, ptf = u.proje().ptf;
  if (!sonuc && !hesapliyor && !denenen.has(k) && a.gun <= 7) hesapla(k);  // kısa dönem kendiliğinden hesaplanır
  const havaAl = u.dene(async () => {
    if (!t.konum) { acik = true; u.ciz(); throw new Error("Hava tahmini için santralin yeri gerekli. Hava ve akarsu bölümüne enlem ve boylamı yazın."); }
    u.bildir("Hava ve akarsu tahminleri alınıyor");
    const [hava, nehir] = await Promise.allSettled([u.istek("hava", t.konum), u.istek("nehir", t.konum)]);
    if (hava.status === "rejected" && nehir.status === "rejected") throw hava.reason;
    degis(() => {
      if (hava.status === "fulfilled") { const v = hava.value; a.hava = { tarih: v.tarih, yagis_mm: v.yagis_mm, yagis_az_mm: v.yagis_az_mm, yagis_cok_mm: v.yagis_cok_mm, sicaklik: v.sicaklik, kaynak: `Open-Meteo, ${v.model_sayisi} hava modeli, ${u.acilis().bugun}` }; }
      if (nehir.status === "fulfilled") a.nehir = { ...nehir.value, kaynak: `GloFAS, ${u.acilis().bugun}` };
    });
    const eksik = hava.status === "rejected" ? `Akarsu tahmini alındı, hava tahmini alınamadı. ${hava.reason.message}` : nehir.status === "rejected" ? `Hava tahmini alındı, akarsu tahmini alınamadı. ${nehir.reason.message}` : null;
    u.bildir(eksik ?? "Tahminler alındı: 16 gün hava, 30 gün akarsu.", !!eksik);
  });
  const tarih = h("input", { type: "date", id: "t-bas", value: a.baslangic, onchange: () => { if (tarih.value) degis(() => { a.baslangic = tarih.value; }); } });
  const alan = (o, k2, ek) => u.sayiAlani({ ...ek, deger: o[k2], yaz: (x) => { if (x === null) delete o[k2]; else o[k2] = x; setTimeout(u.ciz, 0); } });
  const konumAlani = (k2, ad) => u.sayiAlani({ ad, birim: "°", alt: k2 === "enlem" ? 34 : 24, ust: k2 === "enlem" ? 44 : 46, bos: true, deger: t.konum?.[k2], yaz: (x) => { t.konum = { ...(t.konum ?? { enlem: 39, boylam: 35 }), [k2]: x ?? 39 }; setTimeout(u.ciz, 0); } });
  const doluluk = u.sayiAlani({ ad: "Göldeki su", birim: "hm³", alt: r.min_hm3, ust: r.maks_hm3, deger: Math.min(r.maks_hm3, Math.max(r.min_hm3, a.hacim_hm3)), yaz: (x) => { a.hacim_hm3 = x; setTimeout(u.ciz, 0); } });
  const amac = h("select", { id: "t-son", onchange: () => degis(() => { const v = amac.value; if (v === "hedef") return; if (v === "oto") delete a.son_hacim_hm3; else a.son_hacim_hm3 = v === "koru" ? a.hacim_hm3 : r.min_hm3; }) }, [["oto", "Mevsime göre"], ["koru", "Aynı kalsın"], ["bos", "Suyu kullan"], ...(a.son_hacim_hm3 > r.min_hm3 && a.son_hacim_hm3 !== a.hacim_hm3 ? [["hedef", `${sayi(a.son_hacim_hm3, 1)} hm³ kalsın`]] : [])].map(([v, ad]) => h("option", { value: v, selected: v === (a.son_hacim_hm3 == null ? "oto" : a.son_hacim_hm3 <= r.min_hm3 ? "bos" : a.son_hacim_hm3 === a.hacim_hm3 ? "koru" : "hedef") }, ad)));
  const kaynak = (ad, metin, iyi, ...dugme) => h("div", { class: "kaynak" }, h("span", { class: `nokta ${iyi ? "iyi" : "orta"}` }), h("span", {}, h("b", {}, `${ad}: `), metin), ...dugme);
  const hava = h("details", { class: "kart", open: acik }, h("summary", {}, "Hava ve akarsu tahmini"), h("div", { class: "izgara" }, h("div", {}, konumAlani("enlem", "Enlem"), konumAlani("boylam", "Boylam"), !t.yagis_mm && u.sayiAlani({ ad: "Yıllık yağış", birim: "mm", alt: 1, ust: 5000, bos: true, deger: null, ipucu: "Yağışın akışa etkisi için gerekir. Haritadan seçilen yerde kendiliğinden gelir.", yaz: (x) => { if (x) t.yagis_mm = [1.35, 1.2, 1.2, 1.2, 1.1, 0.7, 0.35, 0.3, 0.5, 0.95, 1.4, 1.75].map((v) => +(v * x / 12).toFixed(1)); setTimeout(u.ciz, 0); } }),
        h("div", { class: "ust" }, h("button", { onclick: havaAl }, "Tahmini al"), h("button", { onclick: () => degis(() => { a.hava = { tarih: Array.from({ length: a.gun }, (_, i) => ekle(a.baslangic, i)), yagis_mm: Array.from({ length: a.gun }, (_, i) => t.yagis_mm ? +(t.yagis_mm[+ekle(a.baslangic, i).slice(5, 7) - 1] / 30).toFixed(1) : 0), sicaklik: Array(a.gun).fill(10), kaynak: "elle" }; }) }, "Kendim yazacağım"), (a.hava || a.nehir) && h("button", { class: "sade", onclick: () => degis(() => { delete a.hava; delete a.nehir; }) }, "Tahmini sil")),
        not(a.hava || a.nehir ? `Kaynak: ${[a.hava?.kaynak, a.nehir?.kaynak].filter(Boolean).join("; ")}.` : "Tahmin yoksa gelen su mevsim normalinde sayılır. Hava tahmini 16, akarsu tahmini 30 gün ileriyi görür.")),
      a.hava && h("div", { class: "tablo hava uzun" }, h("table", {}, h("thead", {}, h("tr", {}, ["Gün", "Yağış mm", "Sıcaklık °C"].map((x) => h("th", {}, x)))), h("tbody", {}, a.hava.tarih.map((g, i) => g < a.baslangic ? null : h("tr", {}, h("td", {}, `${kisa(g)} ${GUNLER[haftaGunu(g)]}`), [["yagis_mm", false], ["sicaklik", true]].map(([k2, eksi]) => { const e = h("input", { value: a.hava[k2][i] == null ? "" : String(a.hava[k2][i]).replace(".", ","), "aria-label": `${kisa(g)} ${eksi ? "sıcaklık" : "yağış"}`, onchange: () => { const x = u.sayiOku(e.value); if (Number.isNaN(x) || (!eksi && x < 0)) return u.bildir("Değer değişmedi. " + sayiUyarisi(e.value, "Geçerli bir sayı yazın."), true); degis(() => { a.hava[k2][i] = x; if (!eksi) for (const k3 of ["yagis_az_mm", "yagis_cok_mm"]) if (a.hava[k3]) a.hava[k3][i] = null; a.hava.kaynak = "elle düzeltildi"; }); } }); return h("td", {}, e); }))))))));
  hava.addEventListener("toggle", () => { acik = hava.open; });
  return [baslik("takvim", "Simülasyon", h("div", { role: "group", "aria-label": "Süre", class: "secmeli" }, UFUK.map(([g, ad]) => h("button", { "aria-pressed": String(a.gun === g), onclick: () => hesaplat(g) }, ad)))),
    h("section", { class: "kart kosullar" }, h("div", { class: "kosul-alanlari" }, h("div", { class: "alan genis" }, h("label", { for: "t-bas" }, "İlk gün"), tarih), doluluk, alan(a, "bugunku_akis", { ad: "Ölçülen akış", birim: "m³/s", alt: 0, bos: true, ipucu: "Boşsa mevsim normali. Yazarsanız tahmin bu değerden başlar ve on günde normale yaklaşır." }), h("div", { class: "alan genis" }, h("label", { for: "t-son" }, "Dönem sonunda göl"), amac)),
      kaynak("Fiyat", !ptf ? "örnek biçim, gerçek PTF değil" : ptf.sentetik ? "uydurma geçmişten tahmin" : ptf.kaynak === "epias" ? "EPİAŞ geçmişinden; açıklanan günler gerçek, kalanı tahmin" : "yüklediğiniz PTF geçmişinden", ptf && !ptf.sentetik, h("button", { class: "sade", onclick: () => u.git("piyasa") }, ptf && !ptf.sentetik ? "Piyasa ekranı" : "Gerçek fiyatı al")),
      kaynak("Su", a.hava || a.nehir ? "hava ve akarsu tahmini" : "mevsim normali", a.hava || a.nehir, h("button", { class: "sade", onclick: havaAl }, a.hava || a.nehir ? "Tahmini yenile" : "Hava tahminini al"))),
    hesapliyor ? h("p", { class: "bilgi suruyor" }, a.gun > 7 ? "Hesaplanıyor. Aylık plan bir dakikayı bulabilir." : "Hesaplanıyor…") : sonuc ? null : hata?.k === k ? h("p", { class: "bilgi hata" }, hata.metin) : h("div", { class: "ust", style: "margin-top:14px" }, h("button", { class: "ana", onclick: () => hesaplat() }, `${UFUK.find(([g]) => g === a.gun)[1]} simüle et`)),
    ...(sonuc ? plan(sonuc, s, a, degis) : []), hava,
    a.gunluk.length > 0 && kart("Onaylanan günler", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Gün", "Üretim MWh", "Gelir TL", "Gün sonu hacim hm³"].map((x) => h("th", {}, x)))), h("tbody", {}, a.gunluk.toReversed().map((g) => h("tr", {}, h("td", {}, kisa(g.tarih)), h("td", {}, sayi(g.enerji_mwh, 1)), h("td", {}, sayi(g.gelir_tl)), h("td", {}, sayi(g.son_hacim_hm3, 2)))))),
      not(`Toplam gelir ${sayi(a.gunluk.reduce((x, g) => x + g.gelir_tl, 0))} TL.`)))];
}

function plan(v, s, a, degis) {
  const g = v.gunler, o = v.sonuc.ozet, enCok = Math.max(1, ...g.map((x) => x.gelir_tl)), sn = v.sonuc.santraller[0], kap = h("div", {});
  secili = Math.min(secili, g.length - 1);
  const saatler = (x) => x.araliklar.length ? x.araliklar.map(([b, c]) => `${String(b).padStart(2, "0")}-${String(c).padStart(2, "0")}`).join(", ") : "çalışmaz";
  const kutular = g.map((x, i) => {
    const t = Math.max(0, x.gelir_tl) / enCok, renk = [[233, 241, 244], [18, 94, 128]].reduce((p, c) => p.map((q, j) => Math.round(q + (c[j] - q) * t)));
    return h("button", { class: "gun" + (t > 0.5 ? " koyu" : ""), style: `background:rgb(${renk})`, "aria-pressed": "false", onclick: () => sec(i), "aria-label": `${kisa(x.tarih)}, gelir ${sayi(x.gelir_tl)} TL, çalışma ${saatler(x)}` },
      h("span", { class: "ustsatir" }, h("span", {}, kisa(x.tarih)), h("span", {}, x.yagis_mm != null ? `${sayi(x.yagis_mm, x.yagis_mm < 10 ? 1 : 0)} mm` : "")), h("b", {}, x.gelir_tl ? `${para(x.gelir_tl)} TL` : "0 TL"),
      h("span", { class: "serit", "aria-hidden": "true" }, Array.from({ length: 24 }, (_, k) => h("i", { class: x.araliklar.some(([b, c]) => k >= b && k < c) ? "acik" : null }))), h("small", {}, `PTF ${sayi(x.fiyat_tl_mwh)}`), h("small", {}, `Su ${debiYaz(x.gelen_m3s)} m³/s`));
  });
  const gunluk = h("div", {}), aciklama = h("div", { class: "neden", "aria-live": "polite" });
  const acikla = (k) => { saat = k; const m = s.santral.makine; aciklama.replaceChildren(...neden({ saat: 24 * secili + k, fiyat: v.sonuc.fiyat, santral: sn, qmaks: s.santral.turbin_maks_m3s, enAzCalisma: m ? m.en_az_calisma_saat ?? 3 : 0, ad: (j) => `${kisa(ekle(g[0].tarih, Math.floor(j / 24)))} ${String(j % 24).padStart(2, "0")}:00` })); };
  function sec(i) {
    secili = i; kutular.forEach((b, j) => b.setAttribute("aria-pressed", String(j === i)));
    const x = g[i], d = (dizi) => dizi.slice(24 * i, 24 * i + 24);
    gunluk.replaceChildren(h("h2", {}, `${kisa(x.tarih)} ${GUNLER[haftaGunu(x.tarih)]}, saat saat`), h("p", {}, `Çalışma saatleri: ${saatler(x)}. Üretim ${sayi(x.enerji_mwh, 1)} MWh, gün sonunda göl ${sayi(x.son_hacim_hm3, 2)} hm³ (dereden ${sayi(seviye(u.secili(), x.son_hacim_hm3), 1)} m).`),
      zamanGrafikleri(Array.from({ length: 24 }, (_, k) => `${String(k).padStart(2, "0")}:00`), [{ ad: "PTF", birim: "TL/MWh", basamak: 0, boy: 120, seriler: [{ ad: "PTF", renk: RENK.koyu, veri: d(v.sonuc.fiyat) }] }, { ad: "Güç", birim: "MW", boy: 130, seriler: [{ ad: "Güç", renk: RENK.mavi, veri: d(sn.guc) }] }, { ad: "Göl seviyesi", birim: "m", basamak: 1, boy: 110, seriler: [{ ad: "Göl seviyesi", renk: RENK.mavi, veri: d(sn.hacim).map((x) => seviye(u.secili(), x)) }] }], { secili: saat, secim: acikla }).el, aciklama);
    acikla(saat);
  }
  sec(secili);
  const bos = g.length > 1 ? haftaGunu(g[0].tarih) : 0;
  kap.append(kart(null, h("div", { class: "olculer" }, olcu("Beklenen gelir", sayi(o.gelir_tl), "TL"), olcu("Üretim", sayi(o.enerji_mwh, 1), "MWh"), olcu("Depolamanın kazandırdığı", v.sonuc.duz.ihlal ? "yok" : sayi(o.gelir_tl - v.sonuc.duz.gelir_tl), v.sonuc.duz.ihlal ? "" : "TL"), olcu("Dönem sonu göl", sayi(g.at(-1).son_hacim_hm3, 2), "hm³")),
    v.sonuc.sabit_dusu_plani_tl != null && not(`Düşü göl seviyesiyle değişir (${sayi(Math.min(...sn.dusu), 1)} - ${sayi(Math.max(...sn.dusu), 1)} m). ` + (o.gelir_tl - v.sonuc.sabit_dusu_plani_tl > 1 ? `Gölü yüksek tutmayı da hesaba katmak ${sayi(o.gelir_tl - v.sonuc.sabit_dusu_plani_tl)} TL kazandırdı.` : "Bu dönemde seviye farkı planı değiştirmedi.")),
    v.aralik && h("div", { class: "aralik" }, h("b", {}, "Su tahmini şaşarsa"), h("span", {}, `Az su: ${sayi(v.aralik.az.gelir_tl)} TL, ${sayi(v.aralik.az.enerji_mwh, 1)} MWh`), h("span", {}, `Çok su: ${sayi(v.aralik.cok.gelir_tl)} TL, ${sayi(v.aralik.cok.enerji_mwh, 1)} MWh`)),
    v.uyari && bilgi(v.uyari),
    g.length > 1 && h("div", { class: "takvim" }, GUNLER.map((x) => h("span", { class: "gunadi" }, x)), Array.from({ length: bos }, () => h("span", {})), kutular), g.length > 1 && not("Koyu gün daha çok kazandırır. Turuncu çizgi, santralin çalıştığı saatlerdir. Ayrıntı için güne basın."),
    h("div", { class: "ust", style: "margin-top:12px" }, h("button", { onclick: () => degis(() => { const x = g[0]; a.gunluk = [...a.gunluk.filter((y) => y.tarih !== x.tarih), { tarih: x.tarih, enerji_mwh: x.enerji_mwh, gelir_tl: x.gelir_tl, son_hacim_hm3: x.son_hacim_hm3, plan_mw: sn.guc.slice(0, 24).map((y) => +y.toFixed(3)), plan_fiyat: v.sonuc.fiyat.slice(0, 24) }]; a.baslangic = ekle(x.tarih, 1); a.hacim_hm3 = +x.son_hacim_hm3.toFixed(5); delete a.bugunku_akis; if (a.son_hacim_hm3 > s.rezervuar.min_hm3) a.son_hacim_hm3 = a.hacim_hm3; }) }, `${kisa(g[0].tarih)} gününü onayla, ertesi güne geç`))), kart(null, gunluk));
  if (g.length > 1) {
    const ad = g.map((x) => String(+x.tarih.slice(8)));
    kap.append(h("div", { class: "ikili" }, kart(null, cubuk({ baslik: "Günlük gelir", birim: "bin TL", etiketler: ad, seriler: [{ ad: "Gelir", renk: RENK.mavi, veri: g.map((x) => x.gelir_tl / 1e3) }] })), kart(null, cubuk({ baslik: "Günlük ortalama PTF", birim: "TL/MWh", etiketler: ad, seriler: [{ ad: "PTF", renk: RENK.koyu, veri: g.map((x) => x.fiyat_tl_mwh) }] })),
      kart(null, zamanGrafikleri(g.map((x) => kisa(x.tarih)), [{ ad: "Gelen su tahmini", birim: "m³/s", basamak: debiBasamak(g), boy: 210, bant: v.aralik ? { ad: "az ve çok su", alt: g.map((x) => x.gelen_az_m3s), ust: g.map((x) => x.gelen_cok_m3s) } : null, seriler: [{ ad: "Beklenen", renk: RENK.mavi, veri: g.map((x) => x.gelen_m3s) }] }], { en: 480 }).el, not(`Kaynak: ${v.su_kaynagi}.`)), kart(null, cubuk({ baslik: "Gün sonu göl hacmi", birim: "hm³", basamak: 2, etiketler: ad, seriler: [{ ad: "Hacim", renk: RENK.mavi, veri: g.map((x) => x.son_hacim_hm3) }], cizgi: ["en az", s.rezervuar.min_hm3] })))),
    kap.append(kart("Gün gün tablo", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Gün", "Yağış mm", "Sıcaklık °C", "Gelen su m³/s", "PTF TL/MWh", "Çalışma saatleri", "Üretim MWh", "Gelir TL", "Göl hm³"].map((x) => h("th", {}, x)))), h("tbody", {}, g.map((x) => h("tr", {}, h("td", {}, `${kisa(x.tarih)} ${KISA_GUN[haftaGunu(x.tarih)]}`), h("td", {}, x.yagis_mm == null ? "normal" : sayi(x.yagis_mm, 1)), h("td", {}, x.sicaklik == null ? "-" : sayi(x.sicaklik, 1)), h("td", {}, debiYaz(x.gelen_m3s)), h("td", {}, sayi(x.fiyat_tl_mwh)), h("td", {}, saatler(x)), h("td", {}, sayi(x.enerji_mwh, 1)), h("td", {}, sayi(x.gelir_tl)), h("td", {}, sayi(x.son_hacim_hm3, 2)))))))));
  }
  return [kap, not(`Fiyat kaynağı: ${v.fiyat_kaynagi}. Gelir, tahminler tutarsa elde edilir; gerçek yağış ve fiyat farklı olacaktır. Her gün yeni tahminle yeniden hesaplayın.`)];
}
