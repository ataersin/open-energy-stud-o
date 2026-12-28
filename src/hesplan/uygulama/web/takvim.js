// İşletme takvimi: hava ve PTF tahminiyle günlük, haftalık veya aylık plan. Kurallar: docs/kararlar/0009-isletme-takvimi.md
import { kuralAyari } from "./kotlar.js";
import { baslik, bilgi, debiYaz, dusuEgrisi, glofasHucresi, glofasTemizle, hesapGirdisi, kart, konular, not, olcu, seviye, tesis } from "./ekranlar.js";
import { ikon } from "./ikon.js";
import { neden } from "./neden.js";
import { aylar, cubuk, h, RENK, sayi, zamanGrafikleri } from "./grafik.js";
import { sayiUyarisi } from "./sayioku.js";
import { saatTablosu } from "./uniteler.js";
import { calismaTablosu, excelDugmesi, gunOzeti, gunTablosu, hazirla, planGrafikVerisi } from "./plantablo.js";
import { baglar } from "./topoloji.js";
import { birimli, birimIkili, birimi, carpani, basligi, olcuDeger } from "./olcu.js";

const GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"], KISA_GUN = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"], UFUK = [[1, "Günlük"], [3, "3 günlük"], [7, "Haftalık"], [30, "Aylık"]];
const sonuclar = new Map();
let acilan = null, u, saat = 19, secili = 0, hesapliyor = false;
export const bagla = (uygulama) => { u = uygulama; };
const ekle = (iso, g) => new Date(Date.parse(iso + "T00:00Z") + g * 864e5).toISOString().slice(0, 10);
const haftaGunu = (iso) => (new Date(iso + "T00:00Z").getUTCDay() + 6) % 7, kisa = (iso) => `${+iso.slice(8)} ${aylar[+iso.slice(5, 7) - 1]}`;
const debiBasamak = (g) => Math.max(...g.map((x) => x.gelen_m3s)) < 10 ? 2 : 1;
const para = (x) => { const y = x * carpani("TL"); return Math.abs(y) >= 1e6 ? `${sayi(y / 1e6, 1)} mn` : `${sayi(y / 1e3, Math.abs(y) < 1e4 ? 1 : 0)} bin`; };

const yarinki = () => ekle(u.acilis().bugun, 1);  // gün öncesi piyasasında yarın satılır
export const varsayilan = () => (tesis().isletme ??= { gun: 7, baslangic: yarinki(), hacim_hm3: u.proje().santraller[u.secili()].rezervuar.baslangic_hm3, gunluk: [] });
function ayar() {
  const yarin = yarinki(), i = varsayilan();
  if (acilan !== u.projeNo()) { acilan = u.projeNo(); if (i.baslangic < u.acilis().bugun) i.baslangic = yarin; }  // eski proje geçmiş günde açılmasın
  return i;
}
// Ölçüme göre ayarlanan modelin tahmini; model yeniden ayarlandıysa veya kötü çıktıysa kullanılmaz
// Model ayarlandığı (veya ilk kullanıldığı) yere bağlıdır: 5 km'den büyük yer değişikliğinde yeniden ayarlanana dek kullanılmaz
const modelBaskaYerin = (t) => { const m = t.akis_modeli?.konum, k = t.konum; return !!(m && k && (Math.abs(m.enlem - k.enlem) > 0.05 || Math.abs(m.boylam - k.boylam) > 0.05)); };
const modelKullanilir = (t) => t.akis_modeli && t.akis_modeli.karar !== "kullanma" && t.akis_modeli.enlem != null && !modelBaskaYerin(t);
export const modelTahmini = (a, t) => a.model && modelKullanilir(t) ? { tarih: a.model.tarih, orta: a.model.orta, az: a.model.az, cok: a.model.cok } : null;
export const yagisOrani = (a) => a.yagis ? { tarih: a.yagis.tarih, oran: a.yagis.oran, oran_az: a.yagis.oran_az, oran_cok: a.yagis.oran_cok } : null;
// Planın her gününde gerçekten kullanılan tahmin; motordaki su_tahmini ile aynı kural: [[ad, gün sayısı], ...]
function suGunleri(a, t) {
  const m = modelTahmini(a, t), hava = t.yagis_mm?.some((x) => x > 0) ? a.hava?.tarih : null, ilk = hava?.reduce((x, y) => x < y ? x : y), son = hava?.reduce((x, y) => x > y ? x : y), sayac = new Map();
  for (let i = 0; i < a.gun; i++) {
    const g = ekle(a.baslangic, i), ad = m?.tarih.includes(g) ? "model" : [a.yagis?.tarih.includes(g) ? "yagis" : hava && g >= ilk && g <= son && "hava", a.nehir?.tarih.includes(g) && "nehir"].filter(Boolean).join("+");
    sayac.set(ad, (sayac.get(ad) ?? 0) + 1);
  }
  return [...sayac];
}
const gunluYaz = (l, adi) => l.map(([k, n]) => l.length === 1 ? adi(k) : `${adi(k)} (${n} gün)`);
const suKaynaklari = (a, t) => {
  const l = suGunleri(a, t);
  return l.length === 1 && !l[0][0] ? [] : gunluYaz(l, (k) => ({ model: () => a.model.kaynak, hava: () => a.hava.kaynak, yagis: () => a.yagis.model_adi, "yagis+nehir": () => `${a.yagis.model_adi} ve ${a.nehir.kaynak}`, nehir: () => a.nehir.kaynak, "hava+nehir": () => `${a.hava.kaynak} ve ${a.nehir.kaynak}` }[k]?.() ?? "mevsim normali"));
};
const suOzeti = (a, t) => {
  const l = suGunleri(a, t), eksik = modelTahmini(a, t) && l.some(([k]) => k !== "model");
  return gunluYaz(l, (k) => ({ model: "ölçüme göre ayarlanmış akış modeli", hava: "hava tahmini", yagis: "yağmur ve kar modeli", "yagis+nehir": "yağmur ve kar modeli, akarsu tahmini", nehir: "akarsu tahmini", "hava+nehir": "hava ve akarsu tahmini" }[k] ?? "mevsim normali")).join(", ") + (eksik ? ". Ayarlanmış modelin tahmini bütün günleri görmüyor, yenileyin" : "");
};
export function girdi(i = u.secili()) {
  const g = hesapGirdisi(i), s = u.proje().santraller[i], t = tesis(i), a = { hacim_hm3: s.rezervuar.baslangic_hm3, ...(i === u.secili() ? ayar() : t.isletme) };
  return { ad: s.ad, gun: a.gun, baslangic: a.baslangic, akis_m3s: g.akis_m3s, can_suyu_orani: g.can_suyu_orani, santral: g.santral, rezervuar: g.rezervuar, baslangic_hm3: a.hacim_hm3, son_hacim_hm3: a.son_hacim_hm3 ?? null, kural: t.kural?.uygula ? kuralAyari(i) : null, dusu_egrisi: dusuEgrisi(i),
    yagis_normal_mm: t.yagis_mm ?? null, hava: a.hava ?? null, nehir: a.nehir ?? null, yagis_modeli: yagisOrani(a), model: modelTahmini(a, t), bugunku_akis_m3s: a.bugunku_akis ?? null, olcum_tarihi: a.baslangic, ptf: g.ptf, ortalama_fiyat_tl_mwh: g.ptf ? null : g.ortalama_fiyat_tl_mwh };
}
// Akarsudaki bütün santraller, seçili santralin takvimiyle
export function ortakGirdi() {
  const { gun, baslangic, ptf, ortalama_fiyat_tl_mwh } = girdi();
  return { gun: Math.min(gun, 7), baslangic, ptf, ortalama_fiyat_tl_mwh, baglantilar: baglar(u.proje()).map((b) => ({ ust: b.ust, alt: b.alt, ulasim_saat: Math.round(b.ulasim_saat) })), santraller: u.proje().santraller.map((_, i) => { const { ptf: _p, ...g } = girdi(i); return g; }) };
}
const anahtar = () => u.projeNo() + JSON.stringify(girdi());

export const sonPlan = () => sonuclar.get(anahtar());
let sonGosterilen = null;  // girdi değişince "güncelliğini yitirdi" denebilsin: {yer, plan}
const planYeri = () => `${u.projeNo()}|${u.secili()}`, planAdi = (v) => `${v.gunler.length === 1 ? "24 saatlik plan" : `${v.gunler.length} günlük plan`}, ilk gün ${kisa(v.gunler[0].tarih)}`;
export function durum() {
  const k = anahtar(), v = sonuclar.get(k);
  if (v) { sonGosterilen = { yer: planYeri(), plan: v }; return { durum: "guncel", ad: planAdi(v), veri: v.sonuc, proje: v.proje, kaynaklar: v.kaynaklar }; }
  if (hesapliyor) return { durum: "suruyor" };
  if (hata?.k === k) return { durum: "hata", hata: hata.metin };
  if (sonGosterilen?.yer === planYeri()) return { durum: "eski", ad: planAdi(sonGosterilen.plan), veri: sonGosterilen.plan.sonuc, proje: sonGosterilen.plan.proje, kaynaklar: sonGosterilen.plan.kaynaklar };
  return { durum: "yok" };
}
export function veriKaynaklari() {
  const p = u.proje().ptf, a = ayar(), t = tesis();
  return [!p ? ["varsayim", "PTF", "Örnek günlük biçim, gerçek fiyat değil"] : p.sentetik ? ["sentetik", "PTF", "Uydurma fiyat geçmişinden tahmin"] : ["tahmin", "PTF", p.kaynak === "epias" ? "EPİAŞ geçmişinden tahmin; açıklanmış günler gerçek değerdir" : "Yüklediğiniz fiyat geçmişinden tahmin"],
    suKaynaklari(a, t).length ? ["tahmin", "Gelen su", suKaynaklari(a, t).join("; ")] : t.varsayim ? ["varsayim", "Gelen su", "Aylık akış yazılmadı, modeldeki değerden varsayıldı"] : ["varsayim", "Gelen su", "Yazdığınız aylık ortalamalar, mevsim normali sayıldı"],
    ...(a.bugunku_akis != null ? [["olcum", "Bugünkü akış", "Elle yazılan ölçüm"]] : []), ["girdi", "Göldeki su", "Elle yazılan başlangıç hacmi"]];
}
const denenen = new Set();  // hata veren girdi kendiliğinden yeniden denenmez
async function hesapla(k) {
  if (hesapliyor) return;
  hesapliyor = true; denenen.add(k); u.bildir("Simülasyon sürüyor");
  const kaynaklar = veriKaynaklari();  // hesap anındaki kaynaklar sonuçla saklanır
  try { sonuclar.set(k, { ...await u.istek("takvim", girdi()), kaynaklar }); secili = 0; hata = null; u.bildir("Simülasyon hazır."); }
  catch (e) { hata = { k, metin: e.message }; u.bildir(e.message, !e.durduruldu); }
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

// Yağmur ve kar modeli: son yılların havası NASA'dan, önümüzdeki günler `hava` tablosundan gelir (docs/kararlar/0041)
async function yagisModeli(a, t, hava) {
  const bugun = u.acilis().bugun, bas = ekle(bugun, -7), gun = 8 + Math.max(30, Math.round((Date.parse(a.baslangic) - Date.parse(bugun)) / 864e5) + a.gun);
  const v = await u.beklerken(u.istek("yagmur_kar", { ...t.konum, havza_kot_m: t.havza_kot_m ?? null, baslangic: bas, gun, hava }));
  return { ...v, hava_var: !!hava, model_adi: `Yağmur ve kar modeli, ${v.yil} yılın havası${!hava ? "" : !hava.elle ? " ve hava tahmini" : hava.elle.every(Boolean) ? " ve elle yazılan hava" : " ve elle düzeltilen hava tahmini"}, ${bugun}` };
}
// Tablo elle değişince model yeni havayla yeniden kurulur
async function elleDegisti(is) {
  const a = ayar(), t = tesis();
  u.degistir(() => { is(a, t); delete a.model; delete a.yagis; }); u.ciz();
  if (!t.konum) return;
  const once = JSON.stringify([a.hava, t.konum]), v = await yagisModeli(a, t, a.hava ?? null);
  if (JSON.stringify([a.hava, t.konum]) === once) { u.degistir(() => { a.yagis = v; }); u.ciz(); }
}
const ortala = (x) => x.reduce((a, b) => a + b, 0) / x.length;
// Yenilenemeyen tahminden yalnız elle yazılan günler kalır; eskiyen otomatik günler hesaba girmez
export function elleKalan(hava) {
  const sira = hava?.tarih.map((_, i) => i).filter((i) => hava.elle?.[i]) ?? [];
  return !sira.length ? null : { ...Object.fromEntries(Object.entries(hava).map(([k, v]) => [k, Array.isArray(v) ? sira.map((i) => v[i]) : v])), kaynak: "elle" };
}
export const havaAl = () => u.dene(havaCek);
// Yeri belli santralin havası günde bir kez kendiliğinden yenilenir; elle yazılan hava korunur
let otomatikDenenen = "";
export function otomatikHava() {
  const t = tesis(), a = t?.isletme, k = `${u.projeNo()}|${u.secili()}|${JSON.stringify(t?.konum)}|${u.acilis().bugun}`;
  if (!t?.konum || !u.acilis().otomatik_hava || otomatikDenenen === k || a?.hava_saatlik?.gun === u.acilis().bugun || a?.hava?.elle?.some(Boolean)) return;
  otomatikDenenen = k;
  const yer = JSON.stringify(t.konum);
  havaCek().catch((e) => { if (!e.gecis && JSON.stringify(t.konum) === yer) u.bildir(`Bugünün havası kendiliğinden alınamadı: ${e.message}`); });
}
async function havaCek() {
  const a = ayar(), t = tesis(), degis = (is) => { u.degistir(is); u.ciz(); };
  if (!t.konum) { acik = true; u.ciz(); throw new Error("Hava tahmini için santralin yeri gerekli. Hava ve akarsu bölümüne enlem ve boylamı yazın."); }
  u.bildir("Hava ve akarsu tahminleri alınıyor");
  const yer = JSON.stringify(t.konum), ortAkis = t.akis_m3s ? ortala(t.akis_m3s) : null;
  const [hava, nehir, saatlik] = await u.beklerken(Promise.allSettled([u.istek("hava", t.konum), u.istek("nehir", { ...t.konum, beklenen_m3s: ortAkis, hucre: glofasHucresi(t) }), u.istek("hava_saatlik", t.konum)]));
  const gelecek = hava.status === "fulfilled" ? hava.value : elleKalan(a.hava);
  let model = null, modelHatasi = "", yagis = null, yagisHatasi = "";
  try { yagis = await yagisModeli(a, t, gelecek); } catch (e) { if (e.gecis) throw e; yagisHatasi = e.message; }
  const ayarlanan = JSON.stringify(t.akis_modeli);
  if (modelKullanilir(t)) {  // model bugünden başlar, hava tahmini alınamadıysa geçmiş yılların havasıyla yürür
    const bas = u.acilis().bugun, gun = Math.max(31, Math.round((Date.parse(a.baslangic) - Date.parse(bas)) / 864e5) + a.gun);
    try { model = await u.beklerken(u.istek("akis_tahmin", { ...t.konum, modeli: t.akis_modeli, baslangic: bas, gun, hava: gelecek })); } catch (e) { if (e.gecis) throw e; modelHatasi = e.message; }
    if (JSON.stringify(t.akis_modeli) !== ayarlanan) throw new Error("Akış modeli bu sırada yeniden ayarlandı. Eski modelin tahmini alınmadı, yeniden deneyin.");
  }
  if (JSON.stringify(t.konum) !== yer) throw new Error("Santralin yeri bu sırada değişti. Eski yerin tahmini alınmadı, yeniden deneyin.");
  if (hava.status === "rejected" && nehir.status === "rejected" && !model && !yagis && saatlik.status === "rejected") {  // yenilenemeyen eski tahmin hesaba girmez
    degis(() => { for (const k of ["nehir", "yagis", "model", "hava", "hava_saatlik"]) delete a[k]; if (gelecek) a.hava = gelecek; });
    throw hava.reason;
  }
  degis(() => {
    if (hava.status === "fulfilled") { const v = hava.value; a.hava = { tarih: v.tarih, yagis_mm: v.yagis_mm, yagis_az_mm: v.yagis_az_mm, yagis_cok_mm: v.yagis_cok_mm, sicaklik: v.sicaklik, kot_m: v.kot_m, kaynak: `Open-Meteo, ${v.model_sayisi} hava modeli, ${u.acilis().bugun}` }; }
    else if (gelecek) a.hava = gelecek; else delete a.hava;
    if (nehir.status === "fulfilled") {
      const { hucre, gunluk_degisim, ...v } = nehir.value;
      if (hucre && ortAkis && !glofasHucresi(t)) { t.glofas_hucresi = { enlem: hucre.enlem, boylam: hucre.boylam, konum: { ...t.konum }, dayanak_m3s: ortAkis, akis_m3s: ortAkis }; if (gunluk_degisim) t.gunluk_degisim = gunluk_degisim; }
      a.nehir = { ...v, kaynak: `GloFAS, ${u.acilis().bugun}` };
    } else delete a.nehir;
    if (yagis) a.yagis = yagis; else delete a.yagis;
    if (saatlik.status === "fulfilled") a.hava_saatlik = { ...saatlik.value, gun: u.acilis().bugun }; else delete a.hava_saatlik;
    if (model) t.akis_modeli.konum ??= { ...t.konum };
    if (model) a.model = { ...model, kaynak: `Ölçüme göre ayarlanmış akış modeli, ${model.uye} yılın havası, ${u.acilis().bugun}${model.duzeltildi ? "" : ", hava düzeltmesiz"}` }; else delete a.model;
  });
  if (model || modelHatasi) return u.bildir(model ? "Akış, havzanın ölçümüne göre ayarlanmış modelle tahmin edildi." : `Ayarlanmış akış modeli kullanılamadı: ${modelHatasi}`, !model);
  if (modelBaskaYerin(t)) return u.bildir("Akış modeli başka bir yer için ayarlanmış, kullanılmadı. Akış modeli ekranında bu yerin ölçümüyle yeniden ayarlayın.", true);
  const eksik = hava.status === "rejected" && nehir.status === "rejected" && !yagis ? `Yalnız haftanın saatlik yağışı alındı. ${hava.reason.message}` : hava.status === "rejected" ? `${yagis ? "Yağmur ve kar modeli geçmiş yılların havasıyla kuruldu" : "Akarsu tahmini alındı"}, hava tahmini alınamadı. ${hava.reason.message}` : nehir.status === "rejected" ? `Hava tahmini alındı, akarsu tahmini alınamadı. ${nehir.reason.message}` : yagisHatasi ? `Hava ve akarsu tahmini alındı, yağmur ve kar modeli kurulamadı. ${yagisHatasi}` : null;
  u.bildir(eksik ?? "Tahminler alındı: 16 gün hava, 30 gün yağmur, kar ve akarsu.", !!eksik);
}


export function takvimEkrani() {
  const a = ayar(), t = tesis(), s = u.proje().santraller[u.secili()], r = s.rezervuar, k = anahtar(), sonuc = sonuclar.get(k), degis = (is) => { u.degistir(is); u.ciz(); }, ptf = u.proje().ptf;
  if (!sonuc && !hesapliyor && !denenen.has(k) && a.gun <= 7) hesapla(k);  // kısa dönem kendiliğinden hesaplanır
  const tarih = h("input", { type: "date", id: "t-bas", value: a.baslangic, onchange: () => { if (tarih.value) degis(() => { a.baslangic = tarih.value; }); } });
  const alan = (o, k2, ek) => u.sayiAlani({ ...ek, deger: o[k2], yaz: (x) => { if (x === null) delete o[k2]; else o[k2] = x; setTimeout(u.ciz, 0); } });
  const konumAlani = (k2, ad) => u.sayiAlani({ ad, birim: "°", alt: k2 === "enlem" ? 34 : 24, ust: k2 === "enlem" ? 44 : 46, bos: true, deger: t.konum?.[k2], yaz: (x) => { t.konum = { ...(t.konum ?? { enlem: 39, boylam: 35 }), [k2]: x ?? 39 }; for (const k3 of ["hava", "nehir", "yagis", "model", "hava_saatlik"]) delete a[k3]; delete t.havza_kot_m; glofasTemizle(t); setTimeout(u.ciz, 0); } });
  const doluluk = u.sayiAlani({ ad: "Göldeki su", birim: "hm³", alt: r.min_hm3, ust: r.maks_hm3, deger: Math.min(r.maks_hm3, Math.max(r.min_hm3, a.hacim_hm3)), yaz: (x) => { a.hacim_hm3 = x; setTimeout(u.ciz, 0); } });
  const amac = h("select", { id: "t-son", onchange: () => degis(() => { const v = amac.value; if (v === "hedef") return; if (v === "oto") delete a.son_hacim_hm3; else a.son_hacim_hm3 = v === "koru" ? a.hacim_hm3 : r.min_hm3; }) }, [["oto", "Mevsime göre"], ["koru", "Aynı kalsın"], ["bos", "Suyu kullan"], ...(a.son_hacim_hm3 > r.min_hm3 && a.son_hacim_hm3 !== a.hacim_hm3 ? [["hedef", `${birimli(a.son_hacim_hm3, "hm³", 1)} kalsın`]] : [])].map(([v, ad]) => h("option", { value: v, selected: v === (a.son_hacim_hm3 == null ? "oto" : a.son_hacim_hm3 <= r.min_hm3 ? "bos" : a.son_hacim_hm3 === a.hacim_hm3 ? "koru" : "hedef") }, ad)));
  const kaynak = (ad, metin, iyi, ...dugme) => h("div", { class: "kaynak" }, h("span", { class: `nokta ${iyi ? "iyi" : "orta"}` }), h("span", {}, h("b", {}, `${ad}: `), metin), ...dugme);
  const hava = h("details", { class: "kart", open: acik }, h("summary", {}, "Hava ve akarsu tahmini"), h("div", { class: "izgara" }, h("div", {}, konumAlani("enlem", "Enlem"), konumAlani("boylam", "Boylam"), !t.yagis_mm && u.sayiAlani({ ad: "Yıllık yağış", birim: "mm", alt: 1, ust: 5000, bos: true, deger: null, ipucu: "Yağışın akışa etkisi için gerekir. Haritadan seçilen yerde kendiliğinden gelir.", yaz: (x) => { if (x) t.yagis_mm = [1.35, 1.2, 1.2, 1.2, 1.1, 0.7, 0.35, 0.3, 0.5, 0.95, 1.4, 1.75].map((v) => +(v * x / 12).toFixed(1)); setTimeout(u.ciz, 0); } }),
        h("div", { class: "ust" }, h("button", { onclick: havaAl() }, "Tahmini al"), h("button", { onclick: u.dene(() => elleDegisti(() => { a.hava = { tarih: Array.from({ length: a.gun }, (_, i) => ekle(a.baslangic, i)), yagis_mm: Array.from({ length: a.gun }, (_, i) => t.yagis_mm ? +(t.yagis_mm[+ekle(a.baslangic, i).slice(5, 7) - 1] / 30).toFixed(1) : 0), sicaklik: Array(a.gun).fill(10), elle: Array(a.gun).fill(true), kaynak: "elle" }; })) }, "Kendim yazacağım"), (a.hava || a.nehir || a.model || a.yagis) && h("button", { class: "sade", onclick: () => degis(() => { delete a.hava; delete a.nehir; delete a.model; delete a.yagis; }) }, "Tahmini sil")),
        not(suKaynaklari(a, t).length ? `Kaynak: ${suKaynaklari(a, t).join("; ")}.` : "Tahmin yoksa gelen su mevsim normalinde sayılır. Hava tahmini 16, akarsu tahmini 30 gün ileriyi görür.")),
      a.hava && h("div", { class: "tablo hava uzun" }, h("table", {}, h("thead", {}, h("tr", {}, ["Gün", "Yağış mm", "Sıcaklık °C"].map((x) => h("th", {}, x)))), h("tbody", {}, a.hava.tarih.map((g, i) => g < a.baslangic ? null : h("tr", {}, h("td", {}, `${kisa(g)} ${GUNLER[haftaGunu(g)]}`), [["yagis_mm", false], ["sicaklik", true]].map(([k2, eksi]) => { const e = h("input", { value: a.hava[k2][i] == null ? "" : String(a.hava[k2][i]).replace(".", ","), "aria-label": `${kisa(g)} ${eksi ? "sıcaklık" : "yağış"}`, onchange: () => { const x = u.sayiOku(e.value); if (Number.isNaN(x) || (!eksi && x < 0)) return u.bildir("Değer değişmedi. " + sayiUyarisi(e.value, "Geçerli bir sayı yazın."), true); u.dene(() => elleDegisti(() => { a.hava[k2][i] = x; if (!eksi) for (const k3 of ["yagis_az_mm", "yagis_cok_mm"]) if (a.hava[k3]) a.hava[k3][i] = null; (a.hava.elle ??= a.hava.tarih.map(() => false))[i] = true; a.hava.kaynak = "elle düzeltildi"; }))(); } }); return h("td", {}, e); }))))))));
  hava.addEventListener("toggle", () => { acik = hava.open; });
  const etiket = !ptf ? ["varsayim", "Örnek fiyat"] : ptf.sentetik ? ["sentetik", "Sentetik fiyat"] : ["tahmin", "Fiyat tahmini"];
  const ust = baslik("takvim", `Üretim planı · ${a.gun === 1 ? "24 saat" : `${a.gun} gün`}`, h("div", { role: "group", "aria-label": "Süre", class: "secmeli" }, UFUK.map(([g, ad]) => h("button", { "aria-pressed": String(a.gun === g), onclick: () => hesaplat(g) }, ad))));
  ust.querySelector("h1").after(h("span", { class: `etiket ${etiket[0]}` }, etiket[1]));
  const sonucEkrani = sonuc ? plan(sonuc, s, a, degis) : [];
  return [ust, sonucEkrani[0],
    h("section", { class: "kart kosullar" }, h("div", { class: "kosul-alanlari" }, h("div", { class: "alan genis" }, h("label", { for: "t-bas" }, "İlk gün"), tarih), doluluk, alan(a, "bugunku_akis", { ad: "Ölçülen akış", birim: "m³/s", alt: 0, bos: true, ipucu: "Boşsa mevsim normali. Yazarsanız tahmin bu değerden başlar ve on günde normale yaklaşır." }), h("div", { class: "alan genis" }, h("label", { for: "t-son" }, "Dönem sonunda göl"), amac)),
      kaynak("Fiyat", !ptf ? "örnek biçim, gerçek PTF değil" : ptf.sentetik ? "uydurma geçmişten tahmin" : ptf.kaynak === "epias" ? "EPİAŞ geçmişinden; açıklanan günler gerçek, kalanı tahmin" : "yüklediğiniz PTF geçmişinden", ptf && !ptf.sentetik, h("button", { class: "sade", onclick: () => u.git("piyasa") }, ptf && !ptf.sentetik ? "Piyasa ekranı" : "Gerçek fiyatı al")),
      kaynak("Su", suOzeti(a, t), suKaynaklari(a, t).length, h("button", { class: "sade", onclick: havaAl() }, suKaynaklari(a, t).length ? "Tahmini yenile" : "Hava tahminini al"))),
    hesapliyor ? h("p", { class: "bilgi suruyor" }, a.gun > 7 ? "Hesaplanıyor. Aylık plan bir dakikayı bulabilir." : "Hesaplanıyor…") : sonuc ? null : hata?.k === k ? h("p", { class: "bilgi hata" }, hata.metin) : h("p", { class: "bilgi" }, "Bu plan henüz hesaplanmadı. Sol alttaki Çalıştır düğmesine basın."),
    ...sonucEkrani.slice(1), hava,
    a.gunluk.length > 0 && kart("Onaylanan günler", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Gün", "Üretim MWh", "Gelir TL", "Gün sonu hacim hm³"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, a.gunluk.toReversed().map((g) => h("tr", {}, h("td", {}, kisa(g.tarih)), h("td", {}, sayi(g.enerji_mwh, 1)), h("td", {}, olcuDeger(g.gelir_tl, "TL")), h("td", {}, olcuDeger(g.son_hacim_hm3, "hm³", 2)))))),
      not(`Toplam gelir ${birimli(a.gunluk.reduce((x, g) => x + g.gelir_tl, 0), "TL")}.`)))];
}

// Hesabın saatlik serileri, sonuç tablolarının beklediği adımlar olarak
export function tabloPlani(v, santral = 0) {
  const x = v.sonuc.santraller[santral], pr = u.proje(), ad = pr.santraller[u.secili()].ad, sen = pr.senaryolar?.find((y) => y.id === pr.senaryo)?.ad, ilk = v.gunler[0].tarih;
  return hazirla({ dosya: `Üretim planı ${ilk} ${v.gunler.length} gün - ${ad}${sen ? ` - ${sen}` : ""}`,
    kunye: [["Santral", ad], ["Senaryo", sen], ["Dönem", `${ilk}, ${v.gunler.length} gün`], ["Zaman adımı", `${60 * v.sonuc.adim_saat} dakika`], ["Fiyat kaynağı", v.fiyat_kaynagi], ["Su kaynağı", v.su_kaynagi]].filter(([, y]) => y),
    saat: v.sonuc.adim_saat, ilk_hacim: x.ilk_hacim, adlar: x.unite_guc ? x.unite_adlari : null, kota: (y) => seviye(u.secili(), y),
    adimlar: x.guc.map((mw, t) => ({ zaman: `${v.gunler[Math.floor(t / 24)].tarih}T${String(t % 24).padStart(2, "0")}:00`, ptf: v.sonuc.fiyat[t], gelen_m3s: x.giris[t], turbin_m3s: x.turbin[t], savak_m3s: x.savak[t], can_m3s: x.can_ayri[t], mw, gelir_tl: x.gelir[t], gider_tl: x.gider[t], acilis: x.acilis[t], hacim_hm3: x.hacim[t], uniteler_mw: x.unite_guc?.[t], calisan: x.unite?.[t] })) });
}
function plan(v, s, a, degis) {
  const g = v.gunler, o = v.sonuc.ozet, enCok = Math.max(1, ...g.map((x) => x.gelir_tl)), sn = v.sonuc.santraller[0], kap = h("div", {});
  secili = Math.min(secili, g.length - 1);
  const saatler = (x) => x.araliklar.length ? x.araliklar.map(([b, c]) => `${String(b).padStart(2, "0")}-${String(c).padStart(2, "0")}`).join(", ") : "çalışmaz";
  const kutular = g.map((x, i) => {
    const t = Math.max(0, x.gelir_tl) / enCok, renk = [[233, 241, 244], [18, 94, 128]].reduce((p, c) => p.map((q, j) => Math.round(q + (c[j] - q) * t)));
    return h("button", { class: "gun" + (t > 0.5 ? " koyu" : ""), style: `background:rgb(${renk})`, "aria-pressed": "false", onclick: () => sec(i), "aria-label": `${kisa(x.tarih)}, gelir ${birimli(x.gelir_tl, "TL")}, çalışma ${saatler(x)}` },
      h("span", { class: "ustsatir" }, h("span", {}, kisa(x.tarih)), h("span", {}, x.yagis_mm != null ? `${sayi(x.yagis_mm, x.yagis_mm < 10 ? 1 : 0)} mm` : "")), h("b", {}, x.gelir_tl ? `${para(x.gelir_tl)} ${birimi("TL")}` : `0 ${birimi("TL")}`),
      h("span", { class: "serit", "aria-hidden": "true" }, Array.from({ length: 24 }, (_, k) => h("i", { class: x.araliklar.some(([b, c]) => k >= b && k < c) ? "acik" : null }))), h("small", {}, `PTF ${olcuDeger(x.fiyat_tl_mwh, "TL/MWh")}`), h("small", {}, `Su ${debiYaz(x.gelen_m3s)} ${birimi("m³/s")}`));
  });
  const p = tabloPlani(v), tablolar = h("div", {}), gunluk = h("div", {}), saatlik = h("div", {}), aciklama = h("div", { class: "neden", "aria-live": "polite" });
  // Ana grafik ve çalışma tablosu aynı saatlik sonuçlardan beslenir.
  const gv = planGrafikVerisi(p), ilkSecim = Math.min(gv.zaman.length - 1, secili * 24 + saat);
  const zamanOku = h("output", { id: "plan-grafik-zaman" }, gv.zaman[ilkSecim]);
  const aralik = h("input", { type: "range", min: 0, max: gv.zaman.length - 1, value: ilkSecim, step: 1, "aria-label": "Grafik saati", oninput: () => anaGrafikSec(+aralik.value) });
  function grafikOku(i) { zamanOku.textContent = gv.zaman[i]; aralik.value = i; aralik.setAttribute("aria-valuetext", gv.zaman[i]); }
  const anaGrafik = zamanGrafikleri(gv.zaman, [
    { ad: "PTF", birim: "TL/MWh", boy: 100, basamak: 0, seriler: [{ ad: "PTF", renk: RENK.turuncu, veri: gv.ptf }] },
    { ad: "Güç", birim: "MW", boy: 100, basamak: 1, seriler: [{ ad: "Güç", renk: RENK.mavi, dolgu: true, veri: gv.guc }] },
    { ad: "Göl seviyesi", birim: "m", boy: 100, basamak: 2, sinirlar: [], seriler: [{ ad: "Göl seviyesi", renk: "#17635f", veri: gv.gol }] },
  ], { secili: ilkSecim, secim: grafikOku });
  function anaGrafikSec(i) { anaGrafik.imlec(i); grafikOku(i); }
  grafikOku(ilkSecim);
  const grafikKart = h("section", { id: "plan-ana-grafik", class: "kart plan-ana-grafik", "aria-label": "Üretim planı zaman grafiği" },
    h("div", { class: "ust" }, h("h2", {}, "Dönem planı"), h("span", { class: "not" }, "Göl ekseni veri aralığına göre ölçeklenir; sıfırdan başlamayabilir."), zamanOku),
    anaGrafik.el, aralik);
  const acikla = (k) => { saat = k; saatlik.querySelectorAll("tbody tr").forEach((e) => e.classList.toggle("secili", +e.dataset.sira === k)); const m = s.santral.makine; aciklama.replaceChildren(...neden({ saat: 24 * secili + k, fiyat: v.sonuc.fiyat, santral: sn, qmaks: s.santral.turbin_maks_m3s, enAzCalisma: m ? m.en_az_calisma_saat ?? 3 : 0, ad: (j) => `${kisa(ekle(g[0].tarih, Math.floor(j / 24)))} ${String(j % 24).padStart(2, "0")}:00` }), saatTablosu(sn, 24 * secili + k) ?? ""); };
  function sec(i) {
    secili = i; kutular.forEach((b, j) => b.setAttribute("aria-pressed", String(j === i)));
    const x = g[i], d = (dizi) => dizi.slice(24 * i, 24 * i + 24);
    const ss = (k) => `${String(k).padStart(2, "0")}:00`;
    const grafik = zamanGrafikleri(Array.from({ length: 24 }, (_, k) => ss(k)), [{ ad: "Güç", birim: "MW", boy: 140, seriler: [{ ad: "Güç", renk: RENK.mavi, dolgu: true, veri: d(sn.guc) }] }, { ad: "PTF", birim: "TL/MWh", basamak: 0, boy: 120, seriler: [{ ad: "PTF", renk: RENK.turuncu, veri: d(v.sonuc.fiyat) }] }, { ad: "Gelen su", birim: "m³/s", basamak: 1, boy: 95, seriler: [{ ad: "Gelen su", renk: "#2b8f8a", dolgu: true, veri: d(sn.giris) }] }, { ad: "Göl seviyesi", birim: "m", basamak: 1, boy: 110, seriler: [{ ad: "Göl seviyesi", renk: "#17635f", veri: d(sn.hacim).map((y) => seviye(u.secili(), y)) }] }], { secili: saat, secim: acikla });
    gunluk.replaceChildren(h("div", { class: "ust" }, h("h2", {}, `${kisa(x.tarih)} ${GUNLER[haftaGunu(x.tarih)]}, saat saat`), g.length === 1 && h("div", { class: "sag ust" }, excelDugmesi(p))), h("p", {}, `Çalışma saatleri: ${saatler(x)}. Üretim ${sayi(x.enerji_mwh, 1)} MWh, gün sonunda göl ${birimli(x.son_hacim_hm3, "hm³", 2)} (dereden ${sayi(seviye(u.secili(), x.son_hacim_hm3), 1)} m).`),
      grafik.el, aciklama, saatlik);
    saatlik.replaceChildren(gunTablosu(p, i, "gun-tablosu", { secili: saat, sec: (k) => { grafik.imlec(k); acikla(k); } }));
    if (g.length > 1) tablolar.replaceChildren(calismaTablosu(p, "calisma-tablosu", { secili: i, sec: git }), h("h3", {}, "Gün gün özet"), gunOzeti(p, "gun-ozeti", { secili: i, sec: git }));
    acikla(saat);
  }
  // Tablodan seçilen günün ayrıntısı aşağıda açılır
  const git = (i, k) => { if (k != null) saat = k; sec(i); anaGrafikSec(i * 24 + saat); gunluk.scrollIntoView({ block: "start", behavior: "smooth" }); };
  sec(secili);
  const bos = g.length > 1 ? haftaGunu(g[0].tarih) : 0;
  const kpi = (simge, ad, deger, birim, alt) => h("div", {}, ikon(simge), h("span", {}, ad), h("b", {}, deger, " ", h("small", {}, birim)), alt && h("em", {}, alt));
  const sonHacim = g.at(-1).son_hacim_hm3, can = v.proje.santraller[0].can_suyu_m3s, canSonuc = v.sonuc.denetim.maddeler.find((m) => m.ad === "Can suyu").durum === "gecti";
  // İlk günün kararı: yarın piyasaya bildirilecek olan budur
  const ilk = g[0], calisan = [...Array(24).keys()].filter((q) => sn.turbin[q] > 1e-6), agirlikli = ilk.enerji_mwh > 0 ? ilk.gelir_tl / ilk.enerji_mwh : 0, gunGol = ilk.son_hacim_hm3 - a.hacim_hm3;
  const onayla = h("button", { onclick: () => degis(() => { const x = g[0]; a.gunluk = [...a.gunluk.filter((y) => y.tarih !== x.tarih), { tarih: x.tarih, enerji_mwh: x.enerji_mwh, gelir_tl: x.gelir_tl, son_hacim_hm3: x.son_hacim_hm3, plan_mw: sn.guc.slice(0, 24).map((y) => +y.toFixed(3)), plan_fiyat: v.sonuc.fiyat.slice(0, 24) }]; a.baslangic = ekle(x.tarih, 1); a.hacim_hm3 = +x.son_hacim_hm3.toFixed(5); delete a.bugunku_akis; if (a.son_hacim_hm3 > s.rezervuar.min_hm3) a.son_hacim_hm3 = a.hacim_hm3; }) }, `${kisa(g[0].tarih)} gününü onayla, ertesi güne geç`);
  if (g.length > 1) kap.append(kart(g.length === 7 ? "Haftanın çalışma tablosu" : `${g.length} günün çalışma tablosu`, tablolar));
  kap.append(h("section", { class: "kart gunun-karari", id: "gunun-karari" }, h("div", {}, h("span", { class: "not" }, `${kisa(ilk.tarih)} ${GUNLER[haftaGunu(ilk.tarih)]} için karar`),
      h("h2", {}, !calisan.length ? "Santrali çalıştırmayın, suyu biriktirin." : calisan.length === 24 ? "Santrali bütün gün çalıştırın." : `Santrali ${ilk.araliklar.map(([b, c]) => `${String(b).padStart(2, "0")}:00 - ${String(c).padStart(2, "0")}:00`).join(" ve ")} arasında çalıştırın.`),
      h("p", {}, `${calisan.length ? `${sayi(ilk.enerji_mwh, 1)} MWh üretir, ${birimli(ilk.gelir_tl, "TL")} getirir. Elektriği ortalama ${birimli(agirlikli, "TL/MWh")}'ye satar; günün ortalaması ${sayi(ilk.fiyat_tl_mwh)}.` : `Fiyat (${birimli(ilk.fiyat_tl_mwh, "TL/MWh")}) suyu bugün kullanmaya değmiyor.`} Göl gün sonunda ${birimli(Math.abs(gunGol), "hm³", 2)} ${gunGol >= 0 ? "artar" : "azalır"}.`),
      h("p", { class: "not" }, "Bu plan saatliktir. Arızalı ünite, günlük açılış sınırı ve 15-60 dakikalık başlama saatleri için: ", h("button", { class: "sade", id: "plan-optimize", onclick: () => u.git("optimizasyon") }, "ünite kurallarıyla optimize et"))), onayla));
  kap.append(h("div", { class: "kpi" }, kpi("enerji", "Üretim", sayi(o.enerji_mwh, 1), "MWh", `En yüksek ${birimli(Math.max(...sn.guc), "MW", 1)}`), kpi("finans", "Beklenen gelir", ...(o.gelir_tl >= 1e6 ? birimIkili(o.gelir_tl / 1e6, "mn TL", 2) : birimIkili(o.gelir_tl, "TL")), v.sonuc.duz.ihlal ? null : `Depolama ${birimli(o.gelir_tl - v.sonuc.duz.gelir_tl, "TL")} kazandırdı`),
      kpi("gol", "Dönem sonu göl", `%${sayi(100 * sonHacim / s.rezervuar.maks_hm3)}`, "dolu", `${birimli(sonHacim, "hm³", 2)} / ${birimli(s.rezervuar.maks_hm3, "hm³", 2)}`), kpi("damla", "Can suyu", canSonuc ? "✓" : "✕", canSonuc ? "bırakılıyor" : "eksik", `Her saat en az ${debiYaz(Math.min(...can))} ${birimi("m³/s")}`)),
    kart(null,
    v.sonuc.sabit_dusu_plani_tl != null && not(`Düşü göl seviyesiyle değişir (${sayi(Math.min(...sn.dusu), 1)} - ${sayi(Math.max(...sn.dusu), 1)} m). ` + (o.gelir_tl - v.sonuc.sabit_dusu_plani_tl > 1 ? `Gölü yüksek tutmayı da hesaba katmak ${birimli(o.gelir_tl - v.sonuc.sabit_dusu_plani_tl, "TL")} kazandırdı.` : "Bu dönemde seviye farkı planı değiştirmedi.")),
    v.aralik && h("div", { class: "aralik" }, h("b", {}, "Su tahmini şaşarsa"), h("span", {}, `Az su: ${birimli(v.aralik.az.gelir_tl, "TL")}, ${sayi(v.aralik.az.enerji_mwh, 1)} MWh`), h("span", {}, `Çok su: ${birimli(v.aralik.cok.gelir_tl, "TL")}, ${sayi(v.aralik.cok.enerji_mwh, 1)} MWh`)),
    v.uyari && bilgi(v.uyari),
    v.sonuc.yaklasik && bilgi("Ünite kararı süre sınırında durdu. Plan bütün kurallara uyar ama yaklaşıktır; biraz daha kazançlısı bulunabilir."),
    ));
  if (g.length > 1) {
    const ad = g.map((x) => String(+x.tarih.slice(8)));
    kap.append(...konular("plan", [["Takvim", [kart(null, h("div", { class: "takvim" }, GUNLER.map((x) => h("span", { class: "gunadi" }, x)), Array.from({ length: bos }, () => h("span", {})), kutular), not("Koyu gün daha çok kazandırır. Turuncu çizgi, santralin çalıştığı saatlerdir. Ayrıntı için güne basın."))]],
      ["Yağış ve gelen su", [kart("Yağış ve gelen su", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Gün", "Yağış mm", "Sıcaklık °C", "Gelen su m³/s", "Ortalama PTF TL/MWh"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, g.map((x) => h("tr", {}, h("td", {}, `${kisa(x.tarih)} ${KISA_GUN[haftaGunu(x.tarih)]}`), h("td", {}, x.yagis_mm == null ? "normal" : sayi(x.yagis_mm, 1)), h("td", {}, x.sicaklik == null ? "-" : sayi(x.sicaklik, 1)), h("td", {}, debiYaz(x.gelen_m3s)), h("td", {}, olcuDeger(x.fiyat_tl_mwh, "TL/MWh"))))))))]],
      ["Grafikler", [h("div", { class: "ikili" }, kart(null, cubuk({ baslik: "Günlük gelir", birim: "bin TL", etiketler: ad, seriler: [{ ad: "Gelir", renk: RENK.mavi, veri: g.map((x) => x.gelir_tl / 1e3) }] })), kart(null, cubuk({ baslik: "Günlük ortalama PTF", birim: "TL/MWh", etiketler: ad, seriler: [{ ad: "PTF", renk: RENK.koyu, veri: g.map((x) => x.fiyat_tl_mwh) }] })),
      kart(null, zamanGrafikleri(g.map((x) => kisa(x.tarih)), [{ ad: "Gelen su tahmini", birim: "m³/s", basamak: debiBasamak(g), boy: 210, bant: v.aralik ? { ad: "az ve çok su", alt: g.map((x) => x.gelen_az_m3s), ust: g.map((x) => x.gelen_cok_m3s) } : null, seriler: [{ ad: "Beklenen", renk: RENK.mavi, veri: g.map((x) => x.gelen_m3s) }] }], { en: 480 }).el, not(`Kaynak: ${v.su_kaynagi}.`)), kart(null, cubuk({ baslik: "Gün sonu göl hacmi", birim: "hm³", basamak: 2, etiketler: ad, seriler: [{ ad: "Hacim", renk: RENK.mavi, veri: g.map((x) => x.son_hacim_hm3) }], cizgi: ["en az", s.rezervuar.min_hm3] })))]]]));
  }
  kap.append(kart(null, gunluk));
  return [grafikKart, kap, not(`Fiyat kaynağı: ${v.fiyat_kaynagi}. Gelir, tahminler tutarsa elde edilir; gerçek yağış ve fiyat farklı olacaktır. Her gün yeni tahminle yeniden hesaplayın.`)];
}
