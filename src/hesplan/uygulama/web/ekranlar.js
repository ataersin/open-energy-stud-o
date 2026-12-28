// Mühendislik ekranları: özet, hidroloji, baraj, su yolu, türbin, şebeke, izin, fizibilite, tasarım.
// Santralin hesapta kullanılan değerleri proje.santraller'de, buradaki ek bilgiler proje.tesisler'de durur.
// Kurallar ve kaynaklar: docs/kararlar/0008-fizibilite.md
import { izgaraTablo } from "./izgara.js";
import { aylar, birikim, cubuk, egri, h, isi, paylar, RENK, s as svg, sayi, tornado } from "./grafik.js";
import { aylikSeri } from "./harita.js";
import { ikon } from "./ikon.js";
import { kesit } from "./kesit.js";
import { riskKarti } from "./taskin.js";
import { sayiUyarisi } from "./sayioku.js";
import { debiVer, kaynagi } from "./uniteler.js";
import { altindakiler, kollar, ustundekiler } from "./topoloji.js";
import { denetimKarti } from "./tasarimdenetimi.js";
import { DURUM_ADI, dizi, eksikleriDoldur, oneriler, ozetSatirlari } from "./temel.js";
import { EKRANLAR } from "./baslangic.js";
import { birimli, birimIkili, birimi, basligi, olcuDeger } from "./olcu.js";

const MN = 1e6, DEPO_USSU = 2.5;  // V vadide hacim, derinliğin yaklaşık 2,5 üssüyle artar
let u;
export const bagla = (uygulama) => { u = uygulama; };
const p = () => u.proje(), sira = () => u.secili(), santral = () => p().santraller[sira()];
export const ort = (d) => d.reduce((a, b) => a + b, 0) / d.length, r4 = (x) => +x.toPrecision(4);
// Aylık akışın biçimini koruyup yıl ortalamasını değiştirir. Bütün aylar sıfırsa biçim yoktur, düz dağıtılır.
export const olcekle = (aylik, ortalama) => { const o = ort(aylik); return aylik.map((x) => +(o > 0 ? x / o * ortalama : ortalama).toPrecision(6)); };  // aylar 4 basamağa yuvarlanırsa yıl ortalaması yazılandan kayar
// Uzun ekranı konulara böler. Bütün konular sayfada durur, yalnız seçilen görünür; seçim ekran yenilenince korunur
const acikKonu = {};
export function konular(kimlik, liste) {
  liste = liste.map(([ad, ic]) => [ad, ic.flat().filter(Boolean)]).filter(([, ic]) => ic.length);
  if (!liste.some(([ad]) => ad === acikKonu[kimlik])) acikKonu[kimlik] = liste[0][0];
  const dugmeler = liste.map(([ad]) => h("button", { onclick: () => { acikKonu[kimlik] = ad; goster(); } }, ad)), kutular = liste.map(([ad, ic]) => h("div", { "data-konu": ad }, ic));
  const goster = () => liste.forEach(([ad], i) => { const secildi = ad === acikKonu[kimlik]; dugmeler[i].setAttribute("aria-pressed", String(secildi)); kutular[i].hidden = !secildi; });
  goster();
  return [h("div", { class: "secmeli konular", role: "group", "aria-label": "Konu" }, dugmeler), ...kutular];
}
export const olcu = (ad, deger, birim = "") => h("div", {}, h("span", {}, ad), h("b", {}, deger), " " + birim);
export const debiYaz = (q) => q === 0 ? "0" : olcuDeger(q, "m³/s", q < 0.1 ? 3 : q < 10 ? 2 : q < 100 ? 1 : 0);
export const kart = (baslik, ...ic) => h("section", { class: "kart" }, baslik && h("h2", {}, baslik), ...ic);
// Başlığına tıklanınca açılıp kapanan kart; durumu program açık kaldıkça hatırlanır
const kartHali = new Map();
export const acilir = (id, baslik, acik, ...ic) => {
  const d = h("details", { class: "kart acilir", id, open: kartHali.get(id) ?? acik, ontoggle: () => kartHali.set(id, d.open) }, h("summary", {}, h("h2", {}, baslik)), ...ic);
  return d;
};
export const not = (metin) => h("p", { class: "not" }, metin);
// Açıklama yazıları gizlense de görünen soluk yazı: hesabın geçerli olmadığı yeri söyler
export const sinirNotu = (metin) => h("p", { class: "not kalir" }, metin);
export const bilgi = (metin) => h("p", { class: "bilgi" }, metin);
export function baslik(simge, ad, ...sag) { return h("div", { class: "ust" }, h("h1", {}, ad), p().santraller.length > 1 && h("span", { class: "not" }, santral().ad), h("div", { class: "sag ust" }, ...sag)); }

// ---- Tesis bilgisi ----
export function tesis(i = sira()) {
  const pr = p(), s = pr.santraller[i], liste = (pr.tesisler ??= []);
  if (!liste[i]) {
    const H = Math.max(3, Math.min(100, Math.round(0.7 * s.santral.net_dusu_m)));
    liste[i] = {
      akis_m3s: aylikOrtalama(pr, i), can_orani: 0.1, varsayim: true,
      baraj: { tip: H > 60 ? "dolgu" : "beton", yukseklik_m: H, tepe_boyu_m: 4 * H, en_az_oran: 0.6, ek_dusu_m: 0 },
      hat: { kv: s.santral.turbin_maks_m3s * s.santral.net_dusu_m * 0.0088 > 40 ? 154 : 34.5, km: 10, km_tahmin: 10 }, izin: {},
    };
    liste[i].baraj.ek_dusu_m = r4(s.santral.net_dusu_m - ortaSeviye(i));
  }
  return liste[i];
}
function aylikOrtalama(pr, i) {
  const t = Array(12).fill(0), n = Array(12).fill(0), bas = Date.parse(pr.baslangic.slice(0, 16) + "Z"), uzunluk = pr.fiyat_tl_mwh.length, kaynaklar = [...ustundekiler(pr, i), i];
  for (let k = 0; k < uzunluk; k++) { const ay = new Date(bas + (k + 0.5) * pr.adim_saat * 36e5).getUTCMonth(); for (const j of kaynaklar) t[ay] += pr.santraller[j].giris_m3s[k]; n[ay]++; }
  const hepsi = t.reduce((a, b) => a + b, 0) / uzunluk;
  return t.map((x, ay) => r4(n[ay] ? x / n[ay] : hepsi));
}
const ara = (xs, ys, x) => { if (x <= xs[0]) return ys[0]; for (let i = 1; i < xs.length; i++) if (x <= xs[i]) return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1] || 1); return ys.at(-1); };
// Kot-hacim: haritadan gelen eğri veya V vadi kabulü. Seviye, dere yatağından metre.
function depo(i) {
  const b = tesisHam(i).baraj, r = p().santraller[i].rezervuar;
  if (b.egri) { const dere = b.dere_kotu_m, z = [0, ...b.egri.map((n) => n[0] - dere)], v = [0, ...b.egri.map((n) => n[1])]; return { hacim: (x) => ara(z, v, x), seviye: (x) => ara(v, z, x) }; }
  return { hacim: (x) => r.maks_hm3 * Math.max(0, x / b.yukseklik_m) ** DEPO_USSU, seviye: (x) => b.yukseklik_m * Math.max(0, x / (r.maks_hm3 || 1)) ** (1 / DEPO_USSU) };
}
const tesisHam = (i) => p().tesisler[i];
export function ortaSeviye(i) { const r = p().santraller[i].rezervuar; return depo(i).seviye((r.min_hm3 + r.maks_hm3) / 2); }
// Uygulamanın bulduğu değerler: t.tahmin[alan] = {deger, kaynak: "hesap" | "tahmin", neden}. Değer sonradan elle
// değiştiyse kayıt geçersizdir; uygulama kendisi değiştirirse kaydı yeniler.
export const DEGER = {
  dusu_m: (i) => p().santraller[i].santral.net_dusu_m, debi_m3s: (i) => p().santraller[i].santral.turbin_maks_m3s, akis_m3s: (i) => ort(tesis(i).akis_m3s),
  baraj_m: (i) => tesis(i).baraj.yukseklik_m, hacim_hm3: (i) => p().santraller[i].rezervuar.maks_hm3,
};
const DEGER_ADI = { dusu_m: "düşü", debi_m3s: "türbin debisi", akis_m3s: "ortalama akış", baraj_m: "baraj yüksekliği", hacim_hm3: "göl hacmi" };
// Elle yazılan alan, eski değerin aynısı veya yakını da olsa artık tahmin sayılmaz
export const yazildi = (i, k) => { delete tesis(i).tahmin?.[k]; };
const MODEL_ALANI = { net_dusu_m: "dusu_m", turbin_maks_m3s: "debi_m3s", maks_hm3: "hacim_hm3" };
export const bulunan = (i, k) => { const x = tesis(i).tahmin?.[k]; return x && Math.abs(DEGER[k](i) - x.deger) <= 0.002 * Math.abs(x.deger) ? x : null; };
// Dayanak: hesaba giren alanlardan tahmin olanlar; bunlardan çıkan değer de tahmindir
export const dayanak = (i, ...alanlar) => { const l = alanlar.filter((k) => bulunan(i, k)?.kaynak === "tahmin").map((k) => DEGER_ADI[k]); return { tahmin: l.length > 0, metin: l.length ? ` Dayandığı ${l.join(" ve ")} tahmindir.` : "" }; };
export function turetildi(i, k, neden, dayandigi = { tahmin: false, metin: "" }, kabul = false) { (tesis(i).tahmin ??= {})[k] = { deger: DEGER[k](i), kaynak: kabul || dayandigi.tahmin ? "tahmin" : "hesap", neden: neden + dayandigi.metin }; }
// Baraj ölçüsü değişince hacim ve düşü birlikte güncellenir. Yalnız degistir() içinde çağrılır.
export function boyutla(i, { yukseklik, oran, maks } = {}) {
  const s = p().santraller[i], b = tesis(i).baraj, r = s.rezervuar, yuv = (x) => +x.toPrecision(5);
  const eskiDusu = dayanak(i, "dusu_m");
  if (oran !== undefined) b.en_az_oran = oran;
  if (yukseklik !== undefined) { if (b.egri) r.maks_hm3 = yuv(depo(i).hacim(yukseklik)); else if (maks === undefined) r.maks_hm3 = yuv(r.maks_hm3 * (yukseklik / b.yukseklik_m) ** DEPO_USSU); b.yukseklik_m = yukseklik; }
  if (maks !== undefined) r.maks_hm3 = maks;
  r.min_hm3 = yuv(depo(i).hacim(b.yukseklik_m * b.en_az_oran)); r.baslangic_hm3 = yuv((r.min_hm3 + r.maks_hm3) / 2); delete r.son_min_hm3;
  s.santral.net_dusu_m = yuv(Math.max(0.5, ortaSeviye(i) + b.ek_dusu_m));
  if (yukseklik !== undefined && maks === undefined) turetildi(i, "hacim_hm3", b.egri ? "Baraj yüksekliğinden, haritadaki araziyle bulundu." : "Baraj yüksekliğinden, V biçimli vadi kabulüyle.", dayanak(i, "baraj_m"), !b.egri);
  const golden = dayanak(i, "baraj_m", "hacim_hm3");
  turetildi(i, "dusu_m", "Göl seviyesinden hesaplandı.", golden.tahmin ? golden : eskiDusu);
}
export function akisiYaz(i = sira()) {  // aylık akıştan modelin gelen su ve can suyu serileri
  delete tesis(i).varsayim;
  seriYaz(i); suyuYay(i);
}
// Serileri aylık akıştan yazılmış santralin izi. Gelen su veya can suyu elle ya da dosyadan değişince iz tutmaz.
export const seriIzi = (s) => { let k = 5381; for (const c of JSON.stringify([s.giris_m3s, s.can_suyu_m3s])) k = (k * 33 ^ c.charCodeAt(0)) >>> 0; return k; };
const ustAkisi = (i) => { const l = kollar(p(), i).map((j) => tesis(j).akis_m3s); return Array.from({ length: 12 }, (_, k) => l.reduce((a, x) => a + x[k], 0)); };
// Santralin akışını temsil eden GloFAS hücresi; yer veya ortalama akış (1,3 kattan çok) değiştiyse geçersizdir
export function glofasHucresi(t) {
  const g = t.glofas_hucresi;
  if (!g || !t.konum || !t.akis_m3s || g.konum.enlem !== t.konum.enlem || g.konum.boylam !== t.konum.boylam) return null;
  return Math.abs(Math.log(Math.max(1e-6, ort(t.akis_m3s)) / g.akis_m3s)) <= Math.log(1.3) ? { enlem: g.enlem, boylam: g.boylam } : null;
}
// Dosyadan alınan günlük ölçümün eğrisi, aylık akış o ölçümle aynı kaldıkça geçerlidir
export const olculmusEgri = (t) => !!t.sureklilik_m3s && !!t.sureklilik_olcumu && JSON.stringify(t.sureklilik_olcumu) === JSON.stringify(t.akis_m3s);
// Geçersiz hücreden gelen her şey (30 günlük tahmin, günlük oynaklık, süreklilik eğrisi) hesaptan çıkar
export function glofasTemizle(t) {
  // Eski projelerde hücre kaydı yoktur; o zaman verinin hangi yerden geldiği bilinmez ve ilk değişiklikte bırakılır
  const olculmus = olculmusEgri(t);
  if (glofasHucresi(t) || !(t.glofas_hucresi || t.gunluk_degisim || (t.sureklilik_m3s && !olculmus))) return;
  for (const k of ["glofas_hucresi", "gunluk_degisim", ...(olculmus ? [] : ["sureklilik_m3s", "sureklilik_olcumu"])]) delete t[k];
  if (t.isletme) delete t.isletme.nehir;
}
function seriYaz(i) {
  const pr = p(), t = tesis(i), a = t.akis_m3s, o = ort(a), ust = ustAkisi(i);
  pr.santraller[i].giris_m3s = aylikSeri(pr, a.map((q, k) => Math.max(0, q - ust[k])));
  pr.santraller[i].can_suyu_m3s = aylikSeri(pr, a.map((q) => Math.min(t.can_orani * o, 0.9 * q)));
  t.seri_izi = seriIzi(pr.santraller[i]);
  glofasTemizle(t);
}
// Üstteki akış veya bağlantı değişince alttakiler: yazılmış toplam akış ölçülmüş sayılır, kendi suyu yeniden ayrılır.
// Toplam, üstten gelenden az olamaz. Serisi aylık akıştan yazılmamış santralin (saatlik veri, CSV) serisine dokunulmaz.
export function suyuYay(i, kendisi = false) {
  for (const j of [...(kendisi ? [i] : []), ...altindakiler(p(), i)]) {
    const t = tesis(j);
    if (t.varsayim) { t.akis_m3s = aylikOrtalama(p(), j); continue; }
    const ust = ustAkisi(j), bagli = t.seri_izi === seriIzi(p().santraller[j]);
    t.akis_m3s = t.akis_m3s.map((q, k) => Math.max(q, r4(ust[k])));
    if (bagli) seriYaz(j);
  }
}
// Kurulu güç (MW) hesap motorundan gelir. gucAl değeri ister, guc son alınanı verir; alınamadıysa NaN döner.
const gucler = new Map(), netler = new Map(), gucAnahtari = (s) => JSON.stringify({ ...motorSantrali(s), iletim_kaybi_orani: 0 });
// Motora giden santral: türbin seçiliyse çıkıştaki dere de eklenir, su yükselince düşü azalır (0038)
export function motorSantrali(s = santral()) {
  const st = s.santral, i = p().santraller.indexOf(s);
  if (!st.makine || i < 0 || p().ayar?.sabit_dusu) return st;
  return { ...st, makine: { ...st.makine, dere: { ...dereYatagi(i), ortalama_m3s: r4(ort(tesis(i).akis_m3s)) } } };
}
export async function gucAl(s) {
  const k = gucAnahtari(s);
  const st = motorSantrali(s), kn = JSON.stringify(st);
  if (!gucler.has(k) || !netler.has(kn)) {
    const r = await u.istek("kurulu_guc", { santral: st }).catch(() => null);
    if (gucler.size > 200) gucler.clear();
    if (netler.size > 200) netler.clear();
    if (r) { gucler.set(k, r.mw); netler.set(kn, r.net_mw); }
  }
  return gucler.get(k) ?? NaN;
}
export const netGuc = (s) => netler.get(JSON.stringify(motorSantrali(s))) ?? NaN;  // iletim kaybından sonra, motordan
// Etiket gücü üreticinin yazdığı değerdir; hesaba girmez, yalnız modelin gücüyle karşılaştırılır
const ETIKET_FARKI = 0.05;
function etiketNotu(mw, etiket) {
  const fark = mw / etiket - 1;
  return etiket && Math.abs(fark) > ETIKET_FARKI ? bilgi(`Modelin gücü etiket gücünden %${sayi(100 * Math.abs(fark))} ${fark > 0 ? "yüksek" : "düşük"}. Düşüyü, türbin debisini ve verimi denetleyin.`) : "";
}
export const gucleriAl = () => Promise.all(p().santraller.map(gucAl));
export const guc = (s) => gucler.get(gucAnahtari(s)) ?? NaN;
export const fiz = () => (p().fizibilite ??= { kur_tl_usd: 51.4, gerceklesme_orani: 0.85, birim: {}, ekonomi: { omur_yil: 40, iskonto_orani: 0.08, insaat_yil: 3, vergi_orani: 0.25 } });
// Santralin çıkışındaki dere: Göl kotları ekranında yazılan değerler, yoksa debiden kestirim
export function dereYatagi(i = sira()) {
  const k = tesis(i).kural ?? {}, q = Math.max(p().santraller[i].santral.turbin_maks_m3s, ort(tesis(i).akis_m3s));
  return { genislik_m: k.dere_genisligi_m || Math.max(0.5, +(4.8 * Math.sqrt(q)).toFixed(1)), egim: k.dere_egimi || 0.005, manning: k.manning || 0.035 };
}
// Ayları elle yazılmış santralin bölgesi ilk kurulumdan bilinir
const bolgesi = (t) => t.rejim ?? (t.temel?.rejim === "duz" ? null : t.temel?.rejim) ?? null;
export function hesapGirdisi(i = sira()) {
  const pr = p(), s = pr.santraller[i], t = tesis(i), f = fiz();
  return {
    santral: motorSantrali(s), rezervuar: { min_hm3: s.rezervuar.min_hm3, maks_hm3: s.rezervuar.maks_hm3 }, akis_m3s: t.akis_m3s, sureklilik_m3s: t.sureklilik_m3s ?? null, can_suyu_orani: t.can_orani, yil_katlari: t.gecmis?.katlar ?? null,
    akis_degisim: t.gunluk_degisim ? { gunluk: t.gunluk_degisim } : { bolge: bolgesi(t) },
    baraj: { ...t.baraj, egri: t.baraj.egri?.filter((n) => n[0] <= t.baraj.dere_kotu_m + t.baraj.yukseklik_m + 1e-6) }, hat: t.hat, kur_tl_usd: f.kur_tl_usd, birim: f.birim, ekonomi: f.ekonomi, gerceklesme_orani: f.gerceklesme_orani, yatirim_tl: t.yatirim_tl ?? null, dusu_egrisi: dusuEgrisi(i), dere: dereYatagi(i),
    ptf: pr.ptf ?? null, ortalama_fiyat_tl_mwh: f.ortalama_fiyat_tl_mwh ?? (pr.ptf ? null : ort(pr.fiyat_tl_mwh)),
  };
}
export function kesitVerisi(i = sira(), ek = {}) {
  const s = p().santraller[i], t = tesis(i), b = t.baraj, m = s.santral.makine, d = depo(i);
  return { tip: b.tip, yukseklik_m: b.yukseklik_m, ek_dusu_m: b.ek_dusu_m, en_az_m: d.seviye(s.rezervuar.min_hm3), seviye_m: d.seviye(s.rezervuar.baslangic_hm3), dusu_m: s.santral.net_dusu_m, boru_boyu_m: m?.boru_boyu_m, boru_capi_m: m?.boru_capi_m, mw: guc(s), kv: t.hat.kv, km: t.hat.km, debi: 0.6, ...ek };
}
// Hacme göre düşü (boru kaybından önce): [[hm3, m], ...]. Gölde oynama payı yoksa null.
export function dusuEgrisi(i = sira()) {
  tesis(i);
  const r = p().santraller[i].rezervuar, d = depo(i), n = 30;
  if (r.maks_hm3 - r.min_hm3 < 1e-6) return null;
  const ek = p().santraller[i].santral.net_dusu_m - ortaSeviye(i);  // modeldeki düşü, göl orta seviyedeykendir
  const e = Array.from({ length: n + 1 }, (_, k) => { const v = r.min_hm3 + (r.maks_hm3 - r.min_hm3) * k / n; return [v, d.seviye(v) + ek]; });
  return e[0][1] > 0 ? e : null;
}
// Dere yatağından göl seviyesi: [[hm3, m], ...], dolu göle kadar
export function golEgrisi(i = sira()) { tesis(i); const v = p().santraller[i].rezervuar.maks_hm3, d = depo(i); return Array.from({ length: 21 }, (_, k) => [v * k / 20, d.seviye(v * k / 20)]); }
export const seviye = (i, hacim) => { tesis(i); return depo(i).seviye(hacim); };

// ---- Ortak giriş parçaları ----
const alan = (o, k, ek, sonra = () => u.ciz()) => u.sayiAlani({ ...ek, deger: o[k], yaz: (x) => { if (x === null) delete o[k]; else o[k] = x; if (MODEL_ALANI[k]) yazildi(sira(), MODEL_ALANI[k]); setTimeout(sonra, 0); } });
export function secim(ad, deger, secenekler, yaz) {
  const id = "s-" + ad.replace(/[^\p{L}\p{N}]+/gu, "-"), el = h("select", { id, onchange: () => { u.degistir(() => yaz(secenekler[el.selectedIndex][0])); u.ciz(); } }, secenekler.map(([k, a]) => h("option", { selected: k === deger }, a)));
  return h("div", { class: "alan genis" }, h("label", { for: id }, ad), el);
}
// Excel'den kopyalanan 12 değer ilk kutuya yapıştırılabilir
export function aylikAlan(ad, dizi, sonra, eksi = false) {
  const yapistir = u.dene((o) => {
    const m = o.clipboardData.getData("text/plain").trim().split(/[\t\r\n]+/);
    if (m.length < 2) return;
    o.preventDefault();
    const x = m.map(u.sayiOku), k = x.findIndex((v) => !(v >= (eksi ? -60 : 0)));
    if (x.length !== 12 || k >= 0) throw new Error(`Yapıştırılmadı: ${x.length !== 12 ? `12 ay gerekir, ${x.length} değer var` : `"${m[k]}" uygun bir sayı değil`}.`);
    u.degistir(() => { x.forEach((v, a) => { dizi[a] = v; }); sonra(); }); u.ciz();
  });
  return h("div", { class: "aylik", onpaste: yapistir }, dizi.map((x, k) => {
    const e = h("input", { id: `ay-${ad}-${k}`, value: String(r4(x)).replace(".", ","), inputmode: "decimal", "aria-label": `${aylar[k]} ${ad}` });
    e.addEventListener("change", () => { const v = u.sayiOku(e.value); if (!(v >= (eksi ? -60 : 0))) { const uyari = sayiUyarisi(e.value, `${eksi ? "Geçerli" : "Sıfır veya daha büyük"} bir sayı yazın.`); e.value = String(r4(dizi[k])).replace(".", ","); return u.bildir(`Değer değişmedi. ${uyari}`, true); } u.degistir(() => { dizi[k] = v; sonra(); }); u.ciz(); });
    return h("label", {}, aylar[k], e);
  }));
}
// Bölgelerin uydurma ama tipik yıl biçimleri; her birinin ortalaması 1. Ölçüm değildir.
export const REJIM = {
  ege: ["Ege ve Akdeniz kıyısı", [2, 2.1, 1.7, 1.3, 0.9, 0.6, 0.4, 0.3, 0.3, 0.4, 0.6, 1.4]], toros: ["Toroslar, karlı Akdeniz", [1.5, 1.6, 1.8, 1.8, 1.4, 0.9, 0.6, 0.4, 0.4, 0.4, 0.5, 0.7]],
  marmara: ["Marmara", [1.8, 1.9, 1.7, 1.3, 0.9, 0.6, 0.4, 0.3, 0.3, 0.5, 0.8, 1.5]], ic: ["İç Anadolu", [0.9, 1.2, 2, 2.4, 1.7, 0.9, 0.5, 0.3, 0.3, 0.4, 0.6, 0.8]],
  batikara: ["Batı ve Orta Karadeniz", [1.3, 1.4, 1.8, 1.7, 1.1, 0.8, 0.5, 0.4, 0.5, 0.7, 0.8, 1]], dogukara: ["Doğu Karadeniz", [0.6, 0.6, 1, 1.7, 2.1, 1.7, 1, 0.6, 0.6, 0.7, 0.7, 0.7]],
  dogu: ["Doğu Anadolu, kar erimesi", [0.45, 0.5, 1.1, 2.5, 2.9, 1.6, 0.7, 0.4, 0.35, 0.45, 0.5, 0.55]], guneydogu: ["Güneydoğu Anadolu", [1.1, 1.4, 2.1, 2.4, 1.8, 0.8, 0.4, 0.3, 0.3, 0.3, 0.4, 0.7]], duz: ["Yıl boyunca aynı", Array(12).fill(1)],
};
function akisAlani(i) {
  const t = tesis(i), rejim = h("select", { id: "rejim" }, h("option", { value: "", selected: !REJIM[t.rejim] }, "Bölge seçin"), Object.entries(REJIM).map(([k, [a]]) => h("option", { value: k, selected: k === t.rejim }, a))), kutu = h("input", { id: "yil-ort", inputmode: "decimal", value: String(r4(ort(t.akis_m3s))).replace(".", ",") });
  // Bölge veya ortalama değişince aylar hemen yenilenir; bölge seçili değilse ayların şimdiki biçimi korunur
  const uygula = (elle) => { const x = u.sayiOku(kutu.value); if (!(x > 0)) return u.bildir(sayiUyarisi(kutu.value, "Yıllık ortalama akışı pozitif bir sayı olarak yazın."), true); const k = rejim.value; u.degistir(() => { if (k) { t.rejim = k; delete t.gunluk_degisim; } t.akis_m3s = olcekle(k ? REJIM[k][1] : t.akis_m3s, x); delete t.sureklilik_m3s; if (elle) yazildi(i, "akis_m3s"); akisiYaz(i); }); u.ciz(); if (k) u.bildir(`Aylık akış yenilendi: ${REJIM[k][0]}, ortalama ${debiYaz(x)} ${birimi("m³/s")}.`); };
  rejim.addEventListener("change", () => { if (rejim.value) uygula(false); }); kutu.addEventListener("change", () => uygula(true));
  return [h("div", { class: "alan" }, h("label", { for: "yil-ort" }, "Yıllık ortalama akış"), kutu, h("span", { class: "birim" }, "m³/s")), h("div", { class: "alan genis" }, h("label", { for: "rejim" }, "Aylara dağılım"), rejim),
    not("Bölge seçince yıllık ortalama, o bölgenin tipik yılına göre aylara dağılır. Ölçülmüş aylık akım varsa aşağıya doğrudan yazın, m³/s:"), aylikAlan("akış", t.akis_m3s, () => { delete t.sureklilik_m3s; delete t.rejim; yazildi(i, "akis_m3s"); akisiYaz(i); })];
}
function barajAlanlari(i) {
  const t = tesis(i), b = t.baraj, r = p().santraller[i].rezervuar, ustSinir = b.egri ? r4(b.egri.at(-1)[0] - b.dere_kotu_m) : 350;
  const a = (ek, deger, yaz) => u.sayiAlani({ ...ek, deger, yaz: (x) => { yaz(x); setTimeout(u.ciz, 0); } });
  return [secim("Gövde tipi", b.tip, [["beton", "Beton ağırlık"], ["dolgu", "Toprak veya kaya dolgu"]], (v) => { b.tip = v; }),
    a({ ad: "Baraj yüksekliği", birim: "m", alt: 1, ust: ustSinir, ipucu: b.egri_kaynagi ? "Göl eğrisinin en yüksek kotuyla sınırlıdır." : b.egri ? "Haritada bulunan göl eğrisiyle sınırlıdır. Daha yükseği için haritadaki sürgüyü kullanıp yeniden aktarın." : "" }, b.yukseklik_m, (x) => { yazildi(i, "baraj_m"); boyutla(i, { yukseklik: x }); }),
    a({ ad: "Tepe uzunluğu", birim: "m", alt: 1 }, b.tepe_boyu_m, (x) => { b.tepe_boyu_m = x; }),
    !b.egri && a({ ad: "Göl hacmi (dolu)", birim: "hm³", alt: 0.0001 }, r.maks_hm3, (x) => { yazildi(i, "hacim_hm3"); boyutla(i, { maks: x }); }),
    a({ ad: "En az işletme seviyesi", birim: "%", carpan: 0.01, alt: 1, ust: 99, ipucu: "Baraj yüksekliğine oranı. Altındaki su türbine verilmez." }, b.en_az_oran, (x) => boyutla(i, { oran: x })),
    a({ ad: "Santral dereden ne kadar aşağıda", birim: "m", alt: 0, ipucu: "Baraj yerindeki dere yatağı ile santral kuyruk suyu arasındaki kot farkı. Santral baraj dibindeyse sıfır yazın." }, Math.max(0, b.ek_dusu_m), (x) => { b.ek_dusu_m = x; boyutla(i); })];
}
const depoYorumu = (r, t) => { const oran = (r.maks_hm3 - r.min_hm3) / (ort(t.akis_m3s) * 31.536 || 1), gun = oran * 365; return `Kullanılan hacim yıllık akışın %${sayi(100 * oran, oran < 0.1 ? 1 : 0)} kadarı, ortalama akışın ${sayi(gun, gun < 10 ? 1 : 0)} günlük suyu. ` + (gun < 0.5 ? "Bu, nehir tipi santrale yakındır." : gun < 10 ? "Gün içinde pahalı saatleri beklemeye yeter, mevsimi taşımaz." : gun < 90 ? "Haftalar arasında su taşır." : "Bahar suyunu yaza taşıyabilir."); };

// ---- Özet ----
export function genelEkrani() {
  const i = sira(), s = santral(), st = s.santral, t = tesis(), r = s.rezervuar, f = sonFizibilite(i), l = ozetSatirlari(), say = (d) => l.filter((x) => x.durum === d).length;
  const ad = h("input", { id: "g-ad", value: s.ad, maxlength: 60, onchange: () => { u.degistir(() => { s.ad = ad.value.trim() || s.ad; }); u.ciz(); } });
  const dolabilir = dizi().some((e) => oneriler(e).some((o) => o.oto));
  return [h("div", { class: "ust" }, h("h1", {}, s.ad)),
    h("div", { class: "olculer" }, olcu("Hesaplanan en büyük güç", ...birimIkili(guc(s), "MW", guc(s) < 10 ? 2 : 1)), t.etiket_mw && olcu("Etiket gücü", ...birimIkili(t.etiket_mw, "MW", 1)), olcu("Ortalama akış", debiYaz(ort(t.akis_m3s)), birimi("m³/s")), olcu("Düşü", sayi(st.net_dusu_m, 1), "m"), olcu("Göl hacmi", ...birimIkili(r.maks_hm3, "hm³", r.maks_hm3 < 10 ? 2 : 0)), f && olcu("NPV", ...birimIkili(f.ekonomi.npv_tl / MN, "milyon TL"))),
    denetimKarti(),
    h("div", { class: "ozet" }, h("section", { class: "kart" }, h("div", { class: "ust" }, h("h2", {}, "Verilerin durumu"), h("span", { class: "not sag" }, `${say("tamam")} tamam, ${say("kontrol")} kontrol edilecek, ${say("eksik")} eksik`)),
      h("div", { class: "tablo" }, h("table", { id: "veri-durumu" }, h("tbody", {}, l.map((x) => h("tr", { "data-ekran": x.ekran }, h("td", {}, EKRANLAR[x.ekran]), h("td", {}, x.metin), h("td", {}, h("span", { class: `durum-im ${x.durum}` }, DURUM_ADI[x.durum])), h("td", {}, h("button", { class: "sade", "aria-label": `${EKRANLAR[x.ekran]} ekranını aç`, onclick: () => u.git(x.ekran) }, "Aç"))))))),
      dolabilir && h("div", { class: "ust" }, h("button", { class: "ana", onclick: u.dene(eksikleriDoldur) }, "Eksikleri uygulama doldursun"), h("span", { class: "not" }, "Boru, türbin, açma gideri ve iletim kaybı gibi hesaplanabilen eksikler dolar.")),
      not("Veriler hazırsa sol alttan hesabı seçip Çalıştır düğmesine basın.")),
    h("section", { class: "kart resim" }, kesit(kesitVerisi()).el, h("div", { class: "alan genis" }, h("label", { for: "g-ad" }, "Santralin adı"), ad), not(depoYorumu(r, t))))];
}

// Boru ve tünelin ekonomik ölçüsü (0061). secenek: listeden seçilen; yoksa uygulamanın önerisi yazılır
const TIP_SEC = (dusu) => dusu > 300 ? "pelton" : dusu > 35 ? "francis" : "kaplan";
export const suYoluBoyu = (m) => (m?.boru_boyu_m ?? 0) + (m?.isale_boyu_m ?? 0);
export function varsayilanYerelK() { const y = u.acilis().yerel_kayip; return +(y.giris[1].keskin + 2 * y.dirsek[1] + y.vana[1]).toPrecision(6); }  // keskin ağız, iki dirsek, bir vana
const boruTemeli = (i) => {  // boru hiç yazılmadıysa boyu ve yerel kaybı kabul edilir
  const t = tesis(i), st = p().santraller[i].santral, m = st.makine;
  return { en_az_calisma_saat: 3, en_az_durus_saat: 1, unite_sayisi: 2, turbin_tipi: TIP_SEC(st.net_dusu_m), boru_boyu_m: Math.max(30, Math.round(t.baraj.yukseklik_m + 8 * Math.max(0, t.baraj.ek_dusu_m))), yerel_kayip_k: varsayilanYerelK(), ...m };
};
export async function boruSecenekleri(i = sira()) {
  const g = hesapGirdisi(i);
  return u.istek("boru_onerisi", { ...g, santral: { ...g.santral, makine: { ...g.santral.makine, ...boruTemeli(i) } } });
}
export function boruYaz(i, x, r) {
  const t = tesis(i), st = p().santraller[i].santral, m = { ...boruTemeli(i), ...x.makine };
  for (const k of Object.keys(m)) if (m[k] === null) delete m[k];
  delete m.boru_kaybi_m; st.makine = m;
  t.boru_onerisi = { debi_m3s: r.debi_m3s, dusu_m: st.net_dusu_m, boy_m: suYoluBoyu(m), cap_m: m.boru_capi_m, adet: m.boru_adedi, aralik_m: x.aralik_m };
}
export async function boruOner(i = sira()) {
  const once = JSON.stringify(p().santraller[i].santral), r = await boruSecenekleri(i);
  if (JSON.stringify(p().santraller[i]?.santral) !== once) throw new Error("Santral bu sırada değişti. Boruyu yeniden önerin.");
  u.degistir(() => boruYaz(i, r.secilen, r));
  await gucAl(p().santraller[i]); u.ciz();
  return r;
}
// Boru uygulamanın önerisiyse ve dayandığı debi, düşü veya boy sonradan değiştiyse önerinin eski hâli; yoksa null
export function eskiBoruOnerisi(i = sira()) {
  const o = tesis(i).boru_onerisi, st = p().santraller[i].santral, m = st.makine;
  if (!o || !m || m.boru_capi_m !== o.cap_m || (m.boru_adedi ?? 1) !== o.adet) return null;
  return [[st.turbin_maks_m3s, o.debi_m3s], [st.net_dusu_m, o.dusu_m], [suYoluBoyu(m), o.boy_m]].some(([a, b]) => Math.abs(a / b - 1) > 0.03) ? o : null;
}
// Türbin debisini kâra göre seçer: doğal akış aynı kalır. Hiçbir debi kâra geçmiyorsa debiye dokunmaz
export async function debiOner(i = sira()) {
  const once = JSON.stringify(p().santraller[i].santral), g = hesapGirdisi(i), r = await u.istek("debi_onerisi", { ...g, santral: { ...g.santral, makine: { ...g.santral.makine, ...boruTemeli(i) } } });
  if (JSON.stringify(p().santraller[i]?.santral) !== once) throw new Error("Santral bu sırada değişti. Yeniden deneyin.");
  if (r.debi_m3s === null) return r;
  u.degistir(() => { debiVer(p().santraller[i].santral, r.debi_m3s); turetildi(i, "debi_m3s", `Denenen debiler içinde en kârlısı: ortalama akışın ${sayi(r.kat, 2)} katı.`, dayanak(i, "akis_m3s"), true); });
  await boruOner(i);
  return r;
}

// ---- Hidroloji ----
const akisGrafigi = (t) => cubuk({ baslik: "Aylık ortalama akış", birim: "m³/s", basamak: ort(t.akis_m3s) < 10 ? 2 : 1, seriler: [{ ad: "Akış", renk: RENK.mavi, veri: t.akis_m3s }], cizgi: ["yıl ortalaması", ort(t.akis_m3s)] });
function sureklilik(dizi, debi, not2) {
  const n = dizi.length - 1, oran = (x) => dizi[Math.round(x * n)];
  return egri({ baslik: "Debi süreklilik eğrisi", birim: "m³/s", xBirim: "% zaman", xBasamak: 0, basamak: dizi[Math.round(n / 2)] < 10 ? 2 : 1, seriler: [{ ad: "Debi", renk: RENK.mavi, alan: true, noktalar: dizi.map((q, k) => [100 * k / n, q]) }], yatay: debi ? [["türbin debisi", debi]] : [], dikey: [["%95 güvenilir", 95]], not: `Bu eğri, derede en az şu kadar suyun yılın yüzde kaçında aktığını gösterir. Burada yılın yarısında en az ${debiYaz(oran(0.5))}, onda dokuzunda en az ${debiYaz(oran(0.9))} ${birimi("m³/s")} akar.${debi ? ` Türbin debisi ${debiYaz(debi)} ${birimi("m³/s")}; gelen su yılın yaklaşık %${sayi(100 * dizi.filter((q) => q >= debi).length / dizi.length)} kadarında buna yeter.` : ""} ${not2}` });
}
export const aylikSureklilik = (t) => t.sureklilik_m3s ?? t.akis_m3s.toSorted((a, b) => b - a);
// Akışın nereden geldiği; sayılar haritadaki baraj kaydındandır
// Santralde kullanılan aylık akışın kaynağı; değerler aktarımdan sonra değiştiyse elle yazılmış sayılır
function akisKaynagi(t) {
  const z = t.akis_izi, ayni = z && z.akis_m3s.every((q, k) => Math.abs(q - t.akis_m3s[k]) <= 1e-6 * Math.max(1, q));
  return ayni ? z.kaynak : "elle";
}
function akisNasil(d, t) {
  const a = d?.akis, tur = akisKaynagi(t), adim = (b, m) => h("li", {}, h("b", {}, b + " "), m), kat = t.akis_izi?.katsayi, kayip = tur !== "elle" && t.gol_kaybi_m3s;
  const ad = { dsi: "Haritadaki yerden, DSİ'nin havza ortalamasıyla tahmin edildi", turc: "Haritadaki yerden, yalnız yağış ve sıcaklıkla (Turc) tahmin edildi", glofas: "GloFAS modelinin son 10 yıl ortalaması kullanılıyor", elle: "Elle yazıldı. Yani yukarıdaki 12 aylık sayıyı uygulama bulmadı: siz yazdınız, örnek projeden geldi veya haritadan geldikten sonra değiştirildi. Uygulama bu sayıları olduğu gibi kullanır" }[tur];
  const say = tur === "dsi" && a;  // sayılar yalnız kullanılan hesap buysa gösterilir
  return kart("Gelen su nasıl bulunuyor?", h("p", { id: "akis-kaynak" }, h("b", {}, "Bu santralde: "), `${ad}${["dsi", "turc"].includes(tur) && t.akis_izi.yagis === "elle" ? "; yağış ve sıcaklık elle yazıldı" : ""}${tur !== "elle" && kat !== 1 ? `, %${sayi(100 * kat)} düzeltmeyle` : ""}.`),
    tur === "elle" && not("Uygulamanın kendi bulmasını istiyorsanız Harita ekranında santralin yerini seçip Modele aktar düğmesine basın. O zaman aşağıdaki adımlar çalışır ve 12 ay kendiliğinden dolar."),
    h("p", {}, h("b", {}, "İki ayrı bilgi vardır. "), "Haritada yer seçtiğiniz anda uzun yılların ortalaması, ay ay bulunur: o dereden olağan bir ocakta, olağan bir nisanda ne kadar su geçtiği. Bu haftanın gerçek yağışı ayrıdır: yer belli olunca bugünden 7 gün sonrasına kadar saat saat alınır ve gelen su ona göre düzeltilir. ", h("button", { class: "sade", onclick: () => u.git("yagmur") }, "Bu haftanın yağışı ve gelen suyu")),
    not("Haritadan yer seçince uygulama aylık ortalamayı şöyle bulur:"), h("ol", { id: "akis-nasil" },
      adim("Yağış alanını ölçer.", `Seçtiğiniz noktaya suyu akan bütün arazi, uydu yükseklik verisinden bulunur.${say ? ` Burada ${sayi(d.alan_km2, d.alan_km2 < 100 ? 1 : 0)} km².` : ""}`),
      adim("Yılda kaç mm su aktığını bulur.", `DSİ'nin 25 havza için yayımladığı ortalama akış temel alınır. Yağış alanı çevresinden yağışlı veya yüksekse artırılır, kurak veya alçaksa azaltılır.${say && a.havza ? ` Burada yılda ${sayi(a.akis_mm)} mm (en yakın havza ${a.havza.havza}).` : ""}`),
      adim("Aylara dağıtır.", "Aylık yağış ve sıcaklıkla kışın kar biriktirilir, ilkbaharda eritilir; toprağın tuttuğu ve buharlaşan su düşülür. Yağış ve sıcaklık NASA POWER'ın uzun yıllar ortalamasıdır."),
      adim("GloFAS ile karşılaştırır.", `Avrupa'nın akarsu modelidir. Çevredeki dokuz hücreden debisi bu hesaba en yakın olan alınır; bu yüzden iki sayının yakın çıkması tek başına kanıt değildir.${say && d.glofas ? ` GloFAS ${debiYaz(d.glofas.ortalama_m3s)}, bu hesap ${debiYaz(a.ortalama_m3s)} ${birimi("m³/s")} veriyor.` : ""}`),
      kayip && adim("Gölün kaybını düşer.", `Göl yüzeyinden buharlaşan su, yılda ortalama ${debiYaz(Math.max(0, ort(kayip)))} ${birimi("m³/s")}, haritadan aktarılırken gelen sudan çıkarıldı.`),
      adim("Günlere dağıtır.", "Fizibilitede taşkınlı ve kurak günler, GloFAS'ta günlük debinin ay içinde ne kadar oynadığına göre üretilir. Önümüzdeki 30 gün için Yağmur ve kar ekranına bakın.")),
    say && a.havza && !a.havza.kot_kat && not("Bu santral eski yöntemle, yalnız barajın olduğu nokta için hesaplandı. Eski yöntemde 85 istasyonun yalnız 42'sinde gerçek akış, hesabın 0,6 ile 1,6 katı arasındaydı. Haritada barajı yeniden kurarsanız yeni yöntem kullanılır."),
    not("Yeni yöntem ne kadar güvenilir? Yayımlanmış ölçümü olan 90 istasyonda, yalnız yıllık ortalama akış karşılaştırıldı; aylar denenmedi. 75'inde gerçek akış, hesabın 0,4 ile 1,6 katı arasında çıktı; yarısında yanılma en çok 1,4 kattı. Bu aralık ve yükseklik düzeltmesi aynı istasyonlara bakılarak sonradan seçildi, yeni bir yerde aynı başarının garantisi değildir. Ölçülen akış çoğu yerde hesaptan biraz azdır, çünkü sulamaya ve şehirlere alınan suyu hesap bilmez. Kuru iç bölgelerde (Çorum, Yozgat) gerçek akış hesabın altıda birine kadar inebilir, kaynakların beslediği vadilerde çok üstüne çıkabilir. Elinizde ölçüm varsa aylık değerleri elle yazın veya Akış modeli ekranına yükleyin."));
}
export function hidrolojiEkrani() {
  const i = sira(), t = tesis(), o = ort(t.akis_m3s), d = p().harita?.barajlar.find((x) => x.ad === santral().ad), sirali = t.akis_m3s.toSorted((a, b) => a - b);
  return [baslik("hidroloji", "Su ve hidroloji", h("button", { onclick: () => u.git("harita") }, "Haritayı aç")),
    h("div", { class: "olculer" }, olcu("Ortalama akış", debiYaz(o), birimi("m³/s")), olcu("Yılda gelen su", ...birimIkili(o * 31.536, "hm³", o < 1 ? 1 : 0)), olcu("En kurak ay", debiYaz(sirali[0]), birimi("m³/s")), olcu("En bol ay", debiYaz(sirali[11]), birimi("m³/s")), d && olcu("Yağış alanı", sayi(d.alan_km2), "km²")),
    h("div", { class: "ikili" }, kart(null, akisGrafigi(t)), kart(null, sureklilik(aylikSureklilik(t), santral().santral.turbin_maks_m3s, olculmusEgri(t) ? "Dosyadan alınan günlük ölçümlerden." : t.sureklilik_m3s ? "GloFAS modelinin günlük debilerinden." : "Aylık ortalamalardan çizildi; günlük taşkın ve kuraklıklar görünmez, gerçek eğri daha diktir.")),
      t.yagis_mm && kart(null, cubuk({ baslik: "Aylık yağış", birim: "mm", seriler: [{ ad: "Yağış", renk: RENK.mavi, veri: t.yagis_mm }] }))),
    h("div", { class: "izgara" }, kart("Akış girişi", ...akisAlani(i)), kart("Can suyu", alan(t, "can_orani", { ad: "Can suyu, ortalamanın", birim: "%", carpan: 0.01, alt: 0, ust: 100 }, () => { akisiYaz(i); u.ciz(); }),
      not(`Dereye her zaman bırakılan su: ${debiYaz(t.can_orani * o)} ${birimi("m³/s")}. DSİ uygulamasında en az son on yıl ortalamasının %10'u istenir; akış bundan azsa gelen suyun tamamı bırakılır. Ekolojik değerlendirme daha fazlasını isteyebilir.`)),
      akisNasil(d, t), kart("Sahada ne yapılır?", not("Akım gözlem istasyonu kurulur, en az on yıllık akım serisi komşu istasyonla uzatılır, taşkın debisi (100 ve 10.000 yıllık) ve sediment hesaplanır. Bu uygulamadaki tahmin, bu ölçümlerin yerine geçmez.")))];
}

// ---- Baraj ve rezervuar ----
function kotHacim(i) {
  const s = p().santraller[i], b = tesis(i).baraj, d = depo(i), n = Array.from({ length: 41 }, (_, k) => b.yukseklik_m * k / 40);
  return egri({ baslik: "Seviyeye göre göl hacmi", birim: "hm³", xBirim: "m", basamak: s.rezervuar.maks_hm3 < 10 ? 2 : 1, seriler: [{ ad: "Hacim", renk: RENK.mavi, alan: true, noktalar: n.map((z) => [z, d.hacim(z)]) }], dikey: [["en az seviye", b.yukseklik_m * b.en_az_oran]], not: b.egri_kaynagi === "dosya" ? "Dosyadan alınan kot, hacim ve alan eğrisi." : b.egri_kaynagi === "elle" ? "Elle düzeltilen kot, hacim ve alan eğrisi." : b.egri ? "Haritadaki araziden ölçüldü." : "V biçimli vadi kabulü. Haritadan aktarınca gerçek arazi kullanılır." });
}
// Kot, hacim ve alan tablosu: elle düzeltilir, Excel'den yapıştırılır. İlk satır boş göldür.
function egriKarti(i) {
  const b = tesis(i).baraj, al = h("button", { onclick: u.dene(() => u.veriAl("gol")) }, "Excel'den al");
  if (!b.egri) return h("div", { class: "ust", style: "margin-top:8px" }, al, h("button", { onclick: () => { u.degistir(() => { const d = depo(i), z = Array.from({ length: 6 }, (_, k) => b.yukseklik_m * (k + 1) / 5); b.dere_kotu_m ??= 0; b.egri = z.map((x) => [r4(b.dere_kotu_m + x), r4(d.hacim(x)), r4((d.hacim(x * 1.01) - d.hacim(x * 0.99)) / (0.02 * x))]); b.egri_kaynagi = "elle"; }); u.ciz(); } }, "Eğriyi kendim yazarım"));
  return h("details", { class: "egri-tablo" }, h("summary", {}, "Kot, hacim ve alan tablosu"), izgaraTablo({ ad: "Kot, hacim ve alan", dene: u.dene, enAz: 3, sutunlar: [{ ad: "Kot", birim: "m" }, { ad: "Hacim", birim: "hm³" }, { ad: "Alan", birim: "km²" }], satirlar: [[b.dere_kotu_m, 0, 0], ...b.egri],
    yaz: (n) => {
      if (n[0][1] !== 0) throw new Error("Eğri değişmedi: ilk satır boş gölün kotudur, hacmi 0 olmalı.");
      if (n.some((r, k) => k && !(r[0] > n[k - 1][0] && r[1] > n[k - 1][1])) || n.some((r) => r[2] < 0)) throw new Error("Eğri değişmedi: kot ve hacim her satırda artmalı, alan negatif olmamalı.");
      u.degistir(() => { b.dere_kotu_m = n[0][0]; b.egri = n.slice(1); b.egri_kaynagi = "elle"; boyutla(i, { yukseklik: Math.min(b.yukseklik_m, n.at(-1)[0] - n[0][0]) }); }); setTimeout(u.ciz, 0);
    } }), al);
}
export const govdeHacmi = (b) => b.tepe_boyu_m * (b.tip === "beton" ? (b.taban_orani || 0.8) / 2 * b.yukseklik_m ** 2 / 3 + 3 * b.yukseklik_m : ((b.memba_egimi || 1.9) + (b.mansap_egimi || 1.6)) / 2 * b.yukseklik_m ** 2 / 3 + 4 * b.yukseklik_m);
export function barajEkrani() {
  const i = sira(), s = santral(), t = tesis(), b = t.baraj, r = s.rezervuar, birim = { ...u.acilis().birim, ...fiz().birim }, st = s.santral;
  const para = (tip) => Array.from({ length: 20 }, (_, k) => { const H = b.yukseklik_m * (0.3 + 0.7 * k / 19 * 1.3); return [H, govdeHacmi({ ...b, tip, yukseklik_m: H, tepe_boyu_m: b.tepe_boyu_m * H / b.yukseklik_m }) * birim[tip + "_usd_m3"] / MN]; });
  return [baslik("baraj", "Baraj ve göl", h("button", { onclick: () => u.git("govde") }, "Gövde sağlam mı?"), h("button", { onclick: () => u.git("harita") }, "Haritada göster")), h("div", { style: "margin-top:12px" }, kesit(kesitVerisi()).el),
    h("div", { class: "izgara" }, kart("Gövde", ...barajAlanlari(i), not(`Gövde hacmi yaklaşık ${sayi(govdeHacmi(b) / 1000)} bin m³. ${depoYorumu(r, t)}`)),
      kart("Rezervuar", alan(r, "min_hm3", { ad: "En az hacim", birim: "hm³", alt: 0 }), alan(r, "maks_hm3", { ad: "En çok hacim", birim: "hm³", alt: 0 }), alan(r, "baslangic_hm3", { ad: "Başlangıç hacmi", birim: "hm³", alt: 0 }), alan(r, "son_min_hm3", { ad: "Plan bitince gölde kalacak en az su", birim: "hm³", alt: 0, bos: true, ipucu: "Dönem, planın kapsadığı süredir: 24 saat, hafta veya ay." }), not("Bu değer olmazsa plan, sonrasını düşünmeden bütün suyu harcar. Boş bırakılırsa plan, gölü başladığı kadar dolu bırakır.")),
      kart("Savak ve can suyu", alan(st, "savak_maks_m3s", { ad: "Savak kapasitesi", birim: "m³/s", alt: 0, bos: true }), not("Savaktan bir saniyede en çok kaç metreküp su atılabileceğidir. Su, göl dolu seviyeyi geçince savağa çıkar; ne kadar yükselirse o kadar çok akar. Kapasite, izin verilen en yüksek seviyedeki akıştır. Boş bırakılırsa sınırsız sayılır."), h("button", { onclick: () => u.git("taskin") }, "Savak hesabı ve taşkın"),
        secim("Can suyu", st.can_suyu_yolu ?? "baypas", [["baypas", "Türbinden geçmez"], ["turbin", "Türbinden geçebilir"]], (v) => { st.can_suyu_yolu = v; })), u.ustSantral?.()),
    h("div", { class: "ikili" }, kart(null, kotHacim(i), egriKarti(i)), kart(null, egri({ baslik: "Yüksekliğe göre gövde maliyeti", birim: "milyon USD", xBirim: "m", seriler: [{ ad: "Beton ağırlık", renk: RENK.mavi, noktalar: para("beton") }, { ad: "Dolgu", renk: RENK.turuncu, noktalar: para("dolgu") }], dikey: [["şimdiki yükseklik", b.yukseklik_m]], not: "Yalnız gövde; dolusavak, batardo ve temel iyileştirme ayrıdır. Dolguda dolusavak ayrı bir yapı olduğu için fark göründüğünden azdır." })))];
}

// ---- Türbin ----
function turbinSecimi(dusu) {
  const liste = u.acilis().turbinler, EN = 520, sol = 170, x = (v) => sol + Math.log10(v) / Math.log10(2000) * (EN - sol - 20), boy = 48 + 28 * liste.length;
  return h("div", { class: "grafik" }, h("div", { class: "baslik" }, h("b", {}, "Düşüye uygun türbinler"), h("span", { class: "not", style: "margin:0" }, "m")),
    svg("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Türbin tiplerinin düşü aralıkları" }, [2, 5, 10, 50, 100, 500, 1000].map((v) => [svg("line", { class: "cizgi", x1: x(v), x2: x(v), y1: 20, y2: boy - 22 }), svg("text", { x: x(v), y: boy - 6, "text-anchor": "middle" }, sayi(v))]).flat(),
      liste.map(([ad, a, b], k) => { const uygun = dusu >= a && dusu <= b; return [svg("text", { x: sol - 10, y: 38 + 28 * k, "text-anchor": "end", style: `font-size:13px;fill:var(--yazi);${uygun ? "font-weight:600" : ""}` }, ad), svg("rect", { x: x(a), y: 25 + 28 * k, width: x(b) - x(a), height: 18, rx: 3, fill: uygun ? RENK.mavi : "#c3d0d5" })]; }).flat(),
      svg("line", { x1: x(dusu), x2: x(dusu), y1: 16, y2: boy - 22, stroke: RENK.turuncu, "stroke-width": 2 }), svg("text", { x: x(dusu), y: 12, "text-anchor": dusu > 900 ? "end" : "middle", class: "kalin" }, `düşü ${sayi(dusu)} m`)));
}
export function turbinEkrani() {
  const s = santral(), t = s.santral, tt = tesis(), o = ort(tt.akis_m3s), gucYeri = h("b", {}, olcuDeger(guc(s), "MW", 1)), netYeri = h("b", {}, olcuDeger(netGuc(s), "MW", 1)), etiketYeri = h("div", {}, etiketNotu(guc(s), tt.etiket_mw));
  return [baslik("turbin", "Türbin ve jeneratör", h("button", { onclick: () => u.git("turbinsecim") }, "Türbin seçimi ve verim tepesi")),
    h("div", { class: "olculer" }, h("div", {}, h("span", {}, "Hesaplanan en büyük güç"), gucYeri, ` ${birimi("MW")}`), h("div", {}, h("span", {}, "Hesaplanan en büyük net güç"), netYeri, ` ${birimi("MW")}`), tt.etiket_mw && olcu("Etiket gücü", ...birimIkili(tt.etiket_mw, "MW", 1)), olcu("Türbin debisi / ortalama akış", sayi(t.turbin_maks_m3s / (o || 1), 1), "kat"), olcu("Dolu göl tam yükte", sayi((s.rezervuar.maks_hm3 - s.rezervuar.min_hm3) * 1e6 / 3600 / t.turbin_maks_m3s, 1), "saat yeter")),
    h("div", { class: "izgara" }, kart("Santral",
      alan(t, "net_dusu_m", { ad: t.makine ? "Düşü (boru kaybından önce)" : "Net düşü", birim: "m", alt: 0.01 }, () => { tt.baraj.ek_dusu_m = r4(t.net_dusu_m - ortaSeviye(sira())); u.ciz(); }),
      ...(t.makine?.uniteler ? [kaynagi(t, false)] : [alan(t, "verim", { ad: "En yüksek verim", birim: "%", carpan: 0.01, alt: 0.1, ust: 100 }), alan(t, "turbin_maks_m3s", { ad: "En büyük türbin debisi", birim: "m³/s", alt: 0.001 })]),
      alan(tt, "etiket_mw", { ad: "Etiket gücü (üreticinin yazdığı)", birim: "MW", alt: 0.001, bos: true }), etiketYeri, not("Etiket gücü hesaba girmez, modelin bulduğu güçle karşılaştırılır. Düşü, baraj yüksekliği değişince kendiliğinden güncellenir.")),
      u.makineKarti(t, (mw, net) => { gucYeri.textContent = olcuDeger(mw, "MW", 1); netYeri.textContent = olcuDeger(net, "MW", 1); etiketYeri.replaceChildren(etiketNotu(mw, tt.etiket_mw)); })),
    h("div", { class: "ikili" }, kart(null, turbinSecimi(t.net_dusu_m)), kart(null, sureklilik(aylikSureklilik(tt), t.turbin_maks_m3s, "Türbin debisi eğrinin ne kadar üstündeyse, tam güçte o kadar az çalışır.")))];
}

// ---- Şebeke ----
const hatKaybi = (mw, km, kv) => (kv < 100 ? 0.12 : kv < 300 ? 0.06 : 0.03) * km * mw * 1e6 / (kv * 1e3 * 0.95) ** 2;
async function hatKaybiYaz(i) {
  const s = p().santraller[i], t = tesis(i), kayip = hatKaybi(await gucAl(s), t.hat.km, t.hat.kv);
  if (Number.isFinite(kayip)) s.santral.iletim_kaybi_orani = +Math.min(0.5, kayip).toPrecision(3);
}
export async function hatKaybiOner(i) {
  await u.beklerken(gucAl(p().santraller[i]));
  const s = p().santraller[i], t = tesis(i), kayip = hatKaybi(guc(s), t.hat.km, t.hat.kv);
  if (Number.isFinite(kayip)) u.degistir(() => { s.santral.iletim_kaybi_orani = +Math.min(0.5, kayip).toPrecision(3); });
}
function hatAlanlari(i) {
  const t = tesis(i), guncelle = async () => { await hatKaybiYaz(i); u.ciz(); };
  return [u.sayiAlani({ ad: "Bağlantı gerilimi", birim: "kV", alt: 1, ust: 400, deger: t.hat.kv, yaz: (x) => { t.hat.kv = x; setTimeout(guncelle, 0); } }), u.sayiAlani({ ad: "Hat uzunluğu", birim: "km", alt: 0, deger: t.hat.km, yaz: (x) => { t.hat.km = x; setTimeout(guncelle, 0); } })];
}
export function sebekeEkrani() {
  const i = sira(), s = santral(), t = tesis(), mw = guc(s), maks = Math.max(20, 2 * mw), n = Array.from({ length: 31 }, (_, k) => maks * k / 30);
  const cizgi = (kv) => n.map((g) => [g, Math.min(30, 100 * hatKaybi(g, t.hat.km, kv))]);
  return [baslik("sebeke", "Şebeke bağlantısı", h("button", { onclick: () => u.git("harita") }, "Haritada en yakın hattı bul")),
    h("div", { class: "olculer" }, olcu("Güç", ...birimIkili(mw, "MW", 1)), olcu("Tam güçte kayıp", "%" + sayi(100 * Math.min(0.5, hatKaybi(mw, t.hat.km, t.hat.kv)), 2)), olcu("Hat maliyeti", ...birimIkili(t.hat.km * (fiz().birim.hat_usd_km ?? u.acilis().birim.hat_usd_km) * fiz().kur_tl_usd / MN, "milyon TL"))),
    h("div", { class: "ikili" }, kart("Bağlantı", ...hatAlanlari(i), alan(s.santral, "iletim_kaybi_orani", { ad: "Hesapta kullanılan kayıp", birim: "%", carpan: 0.01, alt: 0, ust: 99, bos: true }),
      not("PTF ülkenin her yerinde aynıdır. Konum geliri, iletim kaybı ve hat maliyetiyle etkiler. Hattın boş kapasitesi olup olmadığını yalnız TEİAŞ veya dağıtım şirketi söyler.")),
      kart(null, egri({ baslik: "Güce göre iletim kaybı", birim: "%", xBirim: "MW", xBasamak: 0, basamak: 2, seriler: [{ ad: "34,5 kV", renk: RENK.turuncu, noktalar: cizgi(34.5) }, { ad: "154 kV", renk: RENK.mavi, noktalar: cizgi(154) }], dikey: [["santral gücü", mw]], not: `${sayi(t.hat.km, 1)} km hat için. %30 üstü kesildi.` })))];
}

// ---- İzin ve çevre ----
export const IZINLER = [
  { ad: "Başvurudan önce", isler: [
    { id: "saha", ad: "Yer seçimi ve ön etüt", not: "Harita, akış tahmini, ön fizibilite. Bu uygulamanın ilk ekranları." },
    { id: "sirket", ad: "Şirket ve sermaye", not: "Anonim veya limited şirket. Asgari sermaye, yatırımın %5'i kadar." },
    { id: "dsi", ad: "DSİ su kullanım hakkı başvurusu", not: "Aynı yere birden çok başvuru olursa DSİ seçim yapar." }] },
  { ad: "Önlisans dönemi (24 ay, en çok 36 ay)", isler: [
    { id: "onlisans", ad: "EPDK önlisansı", not: "Teminat mektubu, yatırımın en çok %5'i." },
    { id: "akim", ad: "Akım ölçümü ve hidroloji raporu", not: "Uzun yıllar akım serisi, taşkın ve sediment." },
    { id: "jeoloji", ad: "Jeoloji ve sondaj", not: "Baraj temeli, geçirimlilik, heyelan, deprem, malzeme ocakları." },
    { id: "fizibilite", ad: "DSİ fizibilite raporu", not: "Teslim ve inceleme için ayrı süreler var." },
    { id: "ced", ad: "ÇED kararı", not: "Önlisanstan sonra 90 gün içinde başvurulur. Halkın katılımı toplantısı yapılır." },
    { id: "arazi", ad: "Arazi ve kamulaştırma", not: "Göl alanı, boru güzergahı, yol ve hat için mülkiyet, orman ve mera izinleri." },
    { id: "imar", ad: "İmar planı", not: "Tesis alanının plana işlenmesi." },
    { id: "baglanti", ad: "Bağlantı ve sistem kullanımı", not: "TEİAŞ veya dağıtım şirketinden bağlantı görüşü ve anlaşma." },
    { id: "askeri", ad: "Askeri yasak bölge görüşü", not: "Özellikle sınır illerinde erken sorulmalı." },
    { id: "onproje", ad: "Ön proje onayı", not: "Elektromekanik ve yapı projeleri." },
    { id: "skha", ad: "Su Kullanım Hakkı Anlaşması", not: "DSİ ile imzalanır; can suyu ve bedeller burada yazılır." }] },
  { ad: "Lisans ve inşaat", isler: [
    { id: "lisans", ad: "Üretim lisansı", not: "En çok 49 yıl. Teminat en çok %10, sermaye yatırımın %20'si." },
    { id: "finans", ad: "Finansman", not: "Banka teknik danışmanı, akım ve fiyat için kötümser senaryo ister." },
    { id: "ekipman", ad: "Türbin ve jeneratör siparişi", not: "İmalat uzun sürer; inşaatla birlikte planlanır." },
    { id: "insaat", ad: "İnşaat", not: "Derivasyon, gövde, boru, santral, hat." },
    { id: "kabul", ad: "Su tutma ve geçici kabul", not: "Baraj güvenliği izni, testler, Bakanlık kabulü." }] },
  { ad: "İşletme", isler: [
    { id: "piyasa", ad: "Piyasa kaydı ve günlük teklif", not: "Gün öncesi piyasasına her gün saatlik teklif verilir. YEKDEM seçimi yılda bir yapılır." },
    { id: "ekip", ad: "İşletme ve bakım ekibi", not: "Yıllık bakım, kurak döneme denk getirilir." },
    { id: "izleme", ad: "Can suyu ve baraj izleme", not: "Can suyu ölçümü DSİ'ye iletilir. Sızıntı, oturma ve sediment izlenir." },
    { id: "rapor", ad: "Yıllık bildirim ve bedeller", not: "EPDK bildirimleri, DSİ hizmet ve kaynak katkı bedelleri." }] },
];
export function izinEkrani() {
  const t = tesis(), s = santral(), r = s.rezervuar, f = sonFizibilite(sira()), yat = f?.yatirim_tl, durum = [["", "Başlamadı"], ["suruyor", "Sürüyor"], ["tamam", "Tamam"], ["sorun", "Sorun var"]], hepsi = IZINLER.flatMap((g) => g.isler), say = (d) => hepsi.filter((x) => (t.izin[x.id] ?? "") === d).length;
  const insaat = 12 * (fiz().ekonomi.insaat_yil ?? 3), isler = [["Şirket, ön etüt, DSİ başvurusu", 0, 8], ["Önlisans", 8, 24], ["Hidroloji ve jeoloji", 8, 12], ["Fizibilite ve ön proje", 14, 10], ["ÇED", 10, 12], ["Arazi ve imar", 14, 18], ["Bağlantı anlaşması", 16, 12], ["Üretim lisansı ve finansman", 30, 6], ["İnşaat", 36, insaat], ["Test ve kabul", 36 + insaat - 2, 4]];
  const son = Math.ceil((38 + insaat) / 12) * 12, EN = 900, sol = 230, x = (a) => sol + a / son * (EN - sol - 10), boy = 26 * isler.length + 30;
  const ced = [], tamMi = (g) => g.isler.every((x2) => t.izin[x2.id] === "tamam");
  if (r.maks_hm3 >= 10) ced.push("Göl hacmi 10 hm³ ve üzeri: ÇED raporu gerekir (Ek-1)."); else if (r.maks_hm3 >= 1) ced.push("Göl hacmi 1 ile 10 hm³ arasında: ön inceleme listesindedir (Ek-2)."); else ced.push("Göl hacmi 1 hm³'ün altında: depolama eşiği aşılmıyor.");
  if (t.hat.kv >= 154 && t.hat.km >= 15) ced.push("154 kV ve 15 km üzeri hat: hat için de ÇED raporu gerekir (Ek-1)."); else if (t.hat.kv >= 154 && t.hat.km >= 5) ced.push("154 kV ve 5 km üzeri hat: ön inceleme listesindedir (Ek-2).");
  const tumu = say("tamam") === hepsi.length;
  return [baslik("izin", "İzin ve çevre", h("button", { onclick: () => { u.degistir(() => { for (const x2 of hepsi) t.izin[x2.id] = tumu ? "" : "tamam"; }); u.ciz(); } }, tumu ? "Bütün işaretleri kaldır" : "Bütün izinler onaylandı")),
    h("div", { class: "olculer" }, olcu("Tamam", `${say("tamam")} / ${hepsi.length}`), olcu("Sürüyor", String(say("suruyor"))), olcu("Sorunlu", String(say("sorun"))), yat && olcu("Önlisans teminatı en çok", ...birimIkili(0.05 * yat / MN, "milyon TL")), yat && olcu("Lisans sermayesi", ...birimIkili(0.2 * yat / MN, "milyon TL"))),
    kart("Yaklaşık takvim, ay", svg("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Yaklaşık proje takvimi" }, Array.from({ length: son / 12 + 1 }, (_, k) => [svg("line", { class: "cizgi", x1: x(12 * k), x2: x(12 * k), y1: 4, y2: boy - 20 }), svg("text", { x: x(12 * k), y: boy - 5, "text-anchor": k * 12 === son ? "end" : "middle" }, `${12 * k}`)]).flat(),
      isler.map(([ad, bas, sure], k) => [svg("text", { x: sol - 10, y: 21 + 26 * k, "text-anchor": "end", style: "font-size:13px;fill:var(--yazi)" }, ad), svg("rect", { x: x(bas), y: 8 + 26 * k, width: x(bas + sure) - x(bas), height: 17, rx: 3, fill: k >= 8 ? RENK.turuncu : RENK.mavi })]).flat()), not("Süreler tipik kabuldür. Mavi: izin ve proje. Turuncu: inşaat ve kabul.")),
    kart("ÇED ön kontrolü", ...ced.map((c) => h("p", {}, c)), not("Eşikler 2022 yönetmeliğinin eklerinden alındı; sonraki değişiklikler doğrulanmadı. Başvurudan önce güncel metni ve kurulu güç eşiğini kontrol edin.")),
    ...IZINLER.map((g) => kart(null, h("div", { class: "ust" }, h("h2", {}, g.ad), h("button", { class: "sag", "aria-label": `${g.ad}: ${tamMi(g) ? "işaretleri kaldır" : "hepsi onaylandı"}`, onclick: () => { const d = tamMi(g) ? "" : "tamam"; u.degistir(() => { for (const x2 of g.isler) t.izin[x2.id] = d; }); u.ciz(); } }, tamMi(g) ? "İşaretleri kaldır" : "Hepsi onaylandı")), ...g.isler.map((x2) => {
      const el = h("select", { "aria-label": `${x2.ad} durumu`, onchange: () => { u.degistir(() => { t.izin[x2.id] = durum[el.selectedIndex][0]; }); u.ciz(); } }, durum.map(([k, a]) => h("option", { selected: k === (t.izin[x2.id] ?? "") }, a)));
      return h("div", { class: "izin" }, h("div", {}, h("b", {}, x2.ad), h("small", {}, x2.not)), el);
    }))), not("Bu liste yol göstericidir, hukuki görüş değildir. Kaynaklar uygulamanın karar belgelerinde yazılıdır.")];
}

// ---- Fizibilite ----
const sonuclar = new Map(), anahtar = (i) => u.projeNo() + JSON.stringify(hesapGirdisi(i));
export const sonFizibilite = (i) => sonuclar.get(anahtar(i));
const KARARLAR = { iyi: ["✓", "Evet, mantıklı görünüyor"], orta: ["!", "Sınırda, riskli"], kotu: ["✕", "Bu haliyle mantıklı değil"] };
const kararVer = (r) => r.ekonomi.npv_tl <= 0 ? "kotu" : r.tornado.every(([, a]) => a > 0) ? "iyi" : "orta";
function sinamalar(r, t) {
  const isk = fiz().ekonomi.iskonto_orani, L = [], ekle = (d, m) => L.push([d, m]), e = r.ekonomi;
  ekle(e.npv_tl > 0 ? "iyi" : "kotu", `Net bugünkü değer ${birimli(e.npv_tl / MN, "milyon TL")}.`);
  ekle(e.irr !== null && e.irr > isk ? "iyi" : "kotu", e.irr === null ? "İç verim oranı bulunamadı." : `İç verim %${sayi(100 * e.irr, 1)}, istenen en az %${sayi(100 * isk, 1)}.`);
  for (const [ad, a] of r.tornado) ekle(a > 0 ? "iyi" : e.npv_tl > 0 ? "orta" : "kotu", `${ad} kötüye giderse NPV ${birimli(a / MN, "milyon TL")}.`);
  ekle(r.kapasite_faktoru > 0.3 ? "iyi" : r.kapasite_faktoru > 0.15 ? "orta" : "kotu", `Santral yıl boyunca gücünün ortalama %${sayi(100 * r.kapasite_faktoru)} kadarını üretir. 2024'te açılan santrallerin dünya ortalaması %48.`);
  if (r.savak_yetmeyen_kat) ekle("orta", `Akışı ortalamanın ${sayi(r.savak_yetmeyen_kat, 2)} katı olan bir yılda savak fazla suyu geçirmeye yetmiyor; bu haliyle o yıl güvenle işletilemez. Akışın iyiye gittiği durumun NPV'si bu yüzden gerçek bir sonuç değil, yaklaşık bir sayıdır.`);
  ekle(r.savak_orani < 0.05 ? "iyi" : r.savak_orani < 0.25 ? "orta" : "kotu", `Gelen suyun %${sayi(100 * r.savak_orani)} kadarı türbine giremeden savaktan akar.`);
  ekle(r.yatirim_usd_kw > 700 && r.yatirim_usd_kw < 4000 ? "iyi" : "orta", `Yatırım ${sayi(r.yatirim_usd_kw)} USD/kW. Dünya ortalaması 2024'te 2.267 USD/kW.`);
  ekle(t.olculmus ? "iyi" : "orta", t.olculmus ? "Akış ölçüme dayanıyor." : "Akış tahmindir. Karar için en az on yıllık akım ölçümü gerekir.");
  if (Object.values(t.izin).includes("sorun")) ekle("kotu", "İzin listesinde sorunlu iş var.");
  return L;
}
// Gerçek fiyat veya elle yazılmış ortalama yoksa kârlılık sonucu örnek fiyata dayanır; bu, sonuçtan önce söylenir
const ornekFiyatUyarisi = () => fiz().ortalama_fiyat_tl_mwh != null || (p().ptf && !p().ptf.sentetik) ? null : h("div", { class: "bilgi hata", id: "ornek-fiyat" }, h("p", {}, h("b", {}, "Bu sonuç örnek fiyata dayanıyor. "), p().ptf ? "PTF geçmişi uydurma." : `Ortalama ${birimli(ort(p().fiyat_tl_mwh), "TL/MWh")} kullanıldı; gerçek fiyat bundan çok farklı olabilir.`, " Karar vermeden önce beklediğiniz ortalama satış fiyatını yazın veya EPİAŞ hesabınızı bağlayın."),
  u.sayiAlani({ ad: "Beklenen ortalama satış fiyatı", birim: "TL/MWh", onEk: "uyari", alt: 0, bos: true, deger: null, yaz: (x) => { if (x !== null) fiz().ortalama_fiyat_tl_mwh = x; setTimeout(u.ciz, 0); } }), h("button", { onclick: () => u.git("piyasa") }, "EPİAŞ'tan gerçek fiyat al"));
// Kârlılığın dayandığı fiyat, sonuçtan önce: ne kadar, nereden, hangi tarihler
function fiyatDayanagi() {
  const x = p().ptf, elle = fiz().ortalama_fiyat_tl_mwh, gun = x && x.fiyat_tl_mwh.length / 24;
  if (elle == null && (!x || x.sentetik)) return null;  // örnek fiyat uyarısı aşağıda
  const son = x && new Date(Date.parse(x.ilk_gun.slice(0, 10) + "T00:00Z") + (gun - 1) * 864e5).toISOString().slice(0, 10), tarih = (t) => t.slice(0, 10).split("-").reverse().join(".");
  return h("p", { class: "not", id: "fiyat-dayanagi" }, elle != null ? `Fiyat: yazdığınız ortalama, ${birimli(elle, "TL/MWh")}.` : `Fiyat: PTF geçmişi, ${tarih(x.ilk_gun)} ile ${tarih(son)} arası, ortalama ${birimli(ort(x.fiyat_tl_mwh), "TL/MWh")}.`, " Bütün işletme süresi boyunca bugünkü parayla aynı kalır sayılır.");
}
export function fizibiliteEkrani() {
  const i = sira(), t = tesis(), f = fiz(), k = anahtar(i), yer = h("div", {}), hazir = sonuclar.get(k);
  const bas = (r) => yer.replaceChildren(...fizibiliteSonucu(r, t).filter(Boolean));
  if (hazir) bas(hazir);
  else { yer.append(kart(null, h("p", {}, "Bir yıl, üç saatlik adımlarla hesaplanıyor…"))); u.istek("fizibilite", hesapGirdisi(i)).then((r) => { sonuclar.set(k, r); if (u.gorunum() === "fizibilite" && anahtar(i) === k && !u.hataliMi()) u.ciz(); else bas(r); u.agac(); }, (e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message))); }
  const OLCEKLI = ["elektromekanik_usd_kw", "santral_yapisi_usd_kw", "hat_usd_km", "sabit_usd"];  // yazılmazsa santralin boyutuna göre
  const ek = f.ekonomi, b = f.birim, v = u.acilis().birim, birim = (ad, anahtar2, br, ek2 = {}) => u.sayiAlani({ ad, birim: br, alt: 0, bos: true, ...ek2, deger: b[anahtar2] ?? (OLCEKLI.includes(anahtar2) ? null : v[anahtar2]), yaz: (x) => { if (x === null) delete b[anahtar2]; else b[anahtar2] = x; setTimeout(u.ciz, 0); } });
  const olculmus = h("input", { type: "checkbox", checked: !!t.olculmus, onchange: () => { u.degistir(() => { t.olculmus = olculmus.checked; }); u.ciz(); } });
  return [baslik("fizibilite", "Kârlılık: bu santral yapılmalı mı?", h("button", { onclick: () => u.git("tasarim") }, "Daha iyi boyut ara")), fiyatDayanagi(), t.varsayim && bilgi("Akış ve baraj bilgileri henüz başlangıç varsayımı. Sonucu yorumlamadan önce onları girin."), ornekFiyatUyarisi(), yer,
    h("h2", { class: "bolum" }, "Hesapta kullanılan değerler"), h("div", { class: "izgara" }, kart("Fiyat ve para", alan(f, "ortalama_fiyat_tl_mwh", { ad: "Ortalama satış fiyatı", birim: "TL/MWh", alt: 0, bos: true }), not(p().ptf ? "Boşsa PTF geçmişinin ay ve saat ortalamaları kullanılır. Yazarsanız aynı biçim bu ortalamaya ölçeklenir." : `PTF geçmişi yok. Boşsa ${birimli(ort(p().fiyat_tl_mwh), "TL/MWh")} kullanılır; gün içindeki iniş çıkış örnek biçimdir.`),
      alan(f, "gerceklesme_orani", { ad: "Gelirin gerçekleşen payı", birim: "%", carpan: 0.01, alt: 1, ust: 100, ipucu: "Hesap fiyatı ve suyu önceden bilir. Gerçekte bu gelirin bir kısmı kaçar." }), alan(f, "kur_tl_usd", { ad: "Dolar kuru", birim: "TL/USD", alt: 0.01 }), not("Başlangıç değeri TCMB'nin 21.12.2026 satış kurudur (yuvarlanmış)."),
      alan(ek, "iskonto_orani", { ad: "İskonto oranı (enflasyondan arındırılmış)", birim: "%", carpan: 0.01, alt: 0, ust: 50 }), alan(ek, "omur_yil", { ad: "İşletme süresi", birim: "yıl", alt: 1, ust: 100, tam: true }), alan(ek, "vergi_orani", { ad: "Kurumlar vergisi", birim: "%", carpan: 0.01, alt: 0, ust: 99 }), secim("İnşaat süresi", ek.insaat_yil, [[1, "1 yıl"], [2, "2 yıl"], [3, "3 yıl"]], (x) => { ek.insaat_yil = x; }),
      h("label", { class: "kutu" }, olculmus, h("span", {}, "Akış, ölçülmüş akım verisine dayanıyor"))),
      kart("Birim maliyetler (varsayım)", birim("Beton gövde", "beton_usd_m3", "USD/m³"), birim("Dolgu gövde", "dolgu_usd_m3", "USD/m³"), birim("Çelik boru", "celik_usd_kg", "USD/kg"), birim("Tünel, kazı hacmine göre", "tunel_usd_m3", "USD/m³"), birim("Türbin ve jeneratör", "elektromekanik_usd_kw", "USD/kW"), birim("Santral yapısı", "santral_yapisi_usd_kw", "USD/kW"), birim("İletim hattı", "hat_usd_km", "bin $/km", { carpan: 1000 }), birim("Yol ve şantiye", "sabit_usd", "mn USD", { carpan: MN }), birim("Proje, arazi, beklenmeyen", "diger_orani", "%", { carpan: 0.01 }), birim("Yıllık işletme gideri", "isletme_orani", "%", { carpan: 0.01 }), hazir && h("p", { class: "not", id: "olcekli-birim" }, `Boş bırakılan dört maliyet santralin gücüne, düşüsüne, ünite sayısına ve hat gerilimine göre hesaplanır. Şimdi kullanılan: türbin ve jeneratör ${sayi(hazir.birim.elektromekanik_usd_kw)} USD/kW, santral yapısı ${sayi(hazir.birim.santral_yapisi_usd_kw)} USD/kW, hat ${sayi(hazir.birim.hat_usd_km / 1000)} bin USD/km, yol ve şantiye ${sayi(hazir.birim.sabit_usd / MN, 2)} milyon USD.`),
        u.sayiAlani({ ad: "Yatırım teklifi varsa", birim: "mn TL", carpan: MN, alt: 0, bos: true, deger: t.yatirim_tl, yaz: (x) => { if (x === null) delete t.yatirim_tl; else t.yatirim_tl = x; setTimeout(u.ciz, 0); } }), not("Teklif yazılırsa kalem kalem hesap yerine o kullanılır."))),
    p().santraller.length > 1 && not("Her santral tek başına değerlendirilir. Üstteki barajın suyu düzenlemesi alttaki santrale fayda olarak yazılmaz.")];
}
function fizibiliteSonucu(r, t) {
  const k = kararVer(r), e = r.ekonomi, a = r.aylik, gun = r.hacim_gun, s = santral();
  let toplam = 0;
  const birikimli = e.net_tl.map((x) => (toplam += x) / MN), simge = { iyi: "✓", orta: "!", kotu: "✕" };
  const neden = k === "iyi" ? "Bu kabullerle para kazandırıyor ve tek başına akış, fiyat veya maliyet kötüye gitse de artıda kalıyor." : k === "orta" ? "Beklenen değerlerle para kazandırıyor, ama aşağıdaki durumlardan biri gerçekleşirse zarara dönüyor." : "Beklenen değerlerle yatırımını ve istenen kazancı karşılamıyor. En kârlı boyut ekranı daha uygun bir boyut arayabilir.";
  return [kart(null, h("div", { class: "karar" }, h("div", { class: `damga ${k}`, "aria-hidden": "true" }, KARARLAR[k][0]), h("div", {}, h("h2", {}, KARARLAR[k][1]), h("p", { style: "margin:0" }, neden))),
    h("div", { class: "olculer" }, olcu("Yıllık gelir", ...birimIkili(r.gelir_tl / MN, "milyon TL")), olcu("Yıllık üretim", sayi(r.enerji_mwh / 1000, 1), "GWh"), olcu("Yatırım", ...birimIkili(r.yatirim_tl / MN, "milyon TL")), olcu("NPV", ...birimIkili(e.npv_tl / MN, "milyon TL")), olcu("IRR", e.irr === null ? "yok" : "%" + sayi(100 * e.irr, 1)), olcu("Geri ödeme", e.geri_odeme_yil === null ? "ödemiyor" : sayi(e.geri_odeme_yil, 1), e.geri_odeme_yil === null ? "" : "yıl"), olcu("Üretim maliyeti", e.lcoe_tl_mwh === null ? "yok" : birimli(e.lcoe_tl_mwh, "TL/MWh"))),
    h("ul", { class: "sinama" }, sinamalar(r, t).map(([d, m]) => h("li", {}, h("b", { class: d, "aria-label": { iyi: "olumlu", orta: "dikkat", kotu: "olumsuz" }[d] }, simge[d]), h("span", {}, m)))),
    not(`Fiyat: ${r.fiyat_kaynagi}; yıl ortalaması ${birimli(r.ortalama_fiyat_tl_mwh, "TL/MWh")}. Bu bir ön değerlendirmedir; yatırım kararı için saha ölçümü ve fizibilite raporu gerekir.`),
      not(`Üretim ve gelir; kurak, normal ve sulu yılların ortalamasıdır. ${bolgesi(t) === "duz" && !t.gunluk_degisim ? "Akış yıl boyunca aynı kabul edildi." : `Aylık akış günlere eşit dağılmaz: taşkın günlerinde fazla su savaktan akar, kurak günlerde türbin az çalışır. Bu iniş çıkış ${t.gunluk_degisim ? "GloFAS modelinin bu yerdeki günlük debilerinden" : bolgesi(t) ? "bölgedeki akarsulardan" : "Türkiye'deki akarsuların ortasından; bölgeyi Akış ekranında seçerseniz iyileşir"}.`}`)),
    ...konular("karlilik", [
      ["Para", [h("div", { class: "ikili" }, kart(null, cubuk({ baslik: "Aylık gelir", birim: "milyon TL", basamak: 1, seriler: [{ ad: "Gelir", renk: RENK.mavi, veri: a.gelir_tl.map((x) => x / MN) }] })), kart("Birikimli nakit akışı, " + birimi("milyon TL"), birikim(birikimli), not(`Yatırım ${fiz().ekonomi.insaat_yil} yılda harcanır, sonra ${fiz().ekonomi.omur_yil} yıl gelir gelir. Değerler bugünün parasıyladır.`)),
        kart(null, paylar({ baslik: "Yatırım kalemleri", birim: "milyon TL", satirlar: r.maliyet.map(([ad, x]) => [ad, x / MN]) }), t.yatirim_tl != null && not("Hesapta bu kalemler yerine yazdığınız teklif kullanıldı.")), ...karlilikKartlari(r))]],
      ["Risk", [kart("Ne ters giderse proje batar? NPV, " + birimi("milyon TL"), h("p", { class: "not aciklama" }, h("i", { style: "background:var(--g-turuncu)" }), "kötüye giderse  ", h("i", { style: "background:var(--g-mavi)" }), "iyiye giderse"), tornado(r.tornado, e.npv_tl), not("Akış satırı, işletme süresindeki bütün yıllar %40 daha az veya daha çok su getirirse ne olacağını gösterir.")), riskKarti()]],
      ["Su ve üretim", [h("div", { class: "ikili" }, kart(null, cubuk({ baslik: "Aylık üretim", birim: "GWh", basamak: 1, seriler: [{ ad: "Üretim", renk: RENK.mavi, veri: a.enerji_mwh.map((x) => x / 1000) }] })), kart(null, cubuk({ baslik: "Aylık gelen ve savaklanan su", birim: "hm³", basamak: 1, seriler: [{ ad: "Gelen", renk: RENK.mavi, veri: a.gelen_hm3 }, { ad: "Savaklanan", renk: RENK.turuncu, veri: a.savak_hm3 }] })),
        kart(null, egri({ baslik: "Normal bir yılda göl hacmi", birim: "hm³", xBirim: "gün", xBasamak: 0, seriler: [{ ad: "Hacim", renk: RENK.mavi, alan: true, noktalar: gun.map((v, n) => [n + 1, v]) }], yatay: [["en çok", s.rezervuar.maks_hm3], ["en az", s.rezervuar.min_hm3]] })), kart(null, sureklilik(r.sureklilik_m3s, s.santral.turbin_maks_m3s, t.sureklilik_m3s ? "GloFAS günlük debilerinden." : "Aylık akışa bölgenin olağan taşkın ve kurak günleri eklenerek hesaplandı.")),
        kart(null, egri({ baslik: "Ortalama bir günde güç", birim: "MW", xBirim: "saat", xBasamak: 0, boy: 180, seriler: [{ ad: "Güç", renk: RENK.mavi, alan: true, noktalar: r.saatlik_guc_mw.map((v, n) => [n, v]) }] }), egri({ baslik: "Aynı günde fiyat", birim: "TL/MWh", xBirim: "saat", xBasamak: 0, basamak: 0, boy: 180, seriler: [{ ad: "Fiyat", renk: RENK.koyu, noktalar: r.saatlik_fiyat.map((v, n) => [n, v]) }] })),
        kart(null, egri({ baslik: "Suyun değeri: fiyat kaçı geçince üretmeli?", birim: "TL/MWh", xBirim: "gün", xBasamak: 0, basamak: 0, seriler: [{ ad: "Eşik fiyat", renk: RENK.turuncu, noktalar: r.esik_tl_mwh.map((v, n) => [n + 1, v]) }], yatay: [["yılın ortalama fiyatı", r.ortalama_fiyat_tl_mwh]], not: "Fiyat eşiğin altındaysa suyu gölde tutmak daha kârlıdır. Eşik sıfıra yakınsa su boldur, her saat üretmek gerekir." }),
      r.seviye_kazanci > 0.001 && not(`Plan göl seviyesini de gözetir: su yüksekten düşünce aynı su daha çok elektrik verir. Bunu gözetmeyen plana göre gelir %${sayi(100 * r.seviye_kazanci, 1)} fazladır.`))),
        h("details", { class: "kart" }, h("summary", {}, "Aylık tablo"), h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Ay", "Gelen su hm³", "Savak hm³", "Ay sonu hacim hm³", "Üretim GWh", "Gelir milyon TL"].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, aylar.map((ay, n) => h("tr", {}, h("td", {}, ay), [olcuDeger(a.gelen_hm3[n], "hm³", 1), olcuDeger(a.savak_hm3[n], "hm³", 1), olcuDeger(a.hacim_hm3[n], "hm³", 1), sayi(a.enerji_mwh[n] / 1000, 2), olcuDeger(a.gelir_tl[n] / MN, "milyon TL", 1)].map((x) => h("td", {}, x))))))))]]])];
}

// Başabaş noktaları, 1 MWh'nin parası nereye gidiyor, istenen kazanç arttıkça NPV
function karlilikKartlari(r) {
  const k = r.karlilik, b = k.basabas, m = k.mwh_tl, satis = r.gelir_tl / r.enerji_mwh, fark = (x) => x >= 1 ? `%${sayi(100 * (x - 1))} artsa` : `%${sayi(100 * (1 - x))} azalsa`, kar = r.ekonomi.npv_tl > 0;
  if (!m) return [];
  const satir = [b.fiyat_tl_mwh !== null && `Satış fiyatı ortalama ${birimli(b.fiyat_tl_mwh, "TL/MWh")} ${kar ? "olana kadar düşse" : "olsa"} proje başa baş kalır. Şimdiki hesap ${birimli(satis, "TL/MWh")}.`, b.yatirim_kati !== null && `Yatırım ${fark(b.yatirim_kati)} başa baş kalır: en çok ${birimli(b.yatirim_kati * r.yatirim_tl / MN, "milyon TL")}.`, b.uretim_kati !== null && `Yıllık üretim ${fark(b.uretim_kati)} başa baş kalır: ${sayi(b.uretim_kati * r.enerji_mwh / 1000, 1)} GWh.`].filter(Boolean);
  const kurus = [["İşletme gideri", m.isletme], ["Yatırımın geri dönüşü", m.yatirim], ["Vergi", m.vergi], ...(m.kar >= 0 ? [["Size kalan ek kazanç", m.kar]] : [])];
  return [kart("Nereye kadar dayanır?", h("ul", {}, satir.map((x) => h("li", {}, x))), h("div", { class: "olculer" }, olcu("Yatırılan 1 TL'ye ek kazanç", sayi(k.karlilik_endeksi, 2), "TL"), olcu("Yıla yayılmış ek kazanç", ...birimIkili(k.yillik_es_kar_tl / MN, "milyon TL", 1))), not("Ek kazanç, istediğiniz iskonto oranındaki getirinin üstünde kalan paradır. Diğer değerler sabit tutulur.")),
    kart(null, paylar({ baslik: `Satılan 1 MWh'nin ${birimli(m.satis, "TL")}'si nereye gidiyor?`, birim: "TL/MWh", satirlar: kurus }), m.kar < 0 && not(`Gelir bu kalemleri karşılamıyor: MWh başına ${birimli(-m.kar, "TL")} açık var.`)),
    kart(null, egri({ baslik: "İstediğiniz kazanç oranı arttıkça NPV", birim: "milyon TL", xBirim: "% yıllık, enflasyondan arındırılmış", xBasamak: 0, basamak: 0, sifirdan: false, seriler: [{ ad: "NPV", renk: RENK.mavi, noktalar: k.iskonto_egrisi.map(([x, y]) => [100 * x, y / MN]) }], yatay: [["başabaş", 0]], dikey: [["şimdiki oran", 100 * fiz().ekonomi.iskonto_orani]], not: "Eğrinin sıfırı kestiği oran IRR'dir." }))];
}

// ---- Tasarım ----
const tasarimlar = new Map();
let tasariyor = false;
const yerler = new Map();
let yerAriyor = false;
// Yere göre öneri: her yükseklikte en iyi güç ve gövde tipi
function yerKarti(i) {
  const k = anahtar(i), r = yerler.get(k), t = tesis(i), s = p().santraller[i], b = t.baraj;
  const ara = u.dene(async () => { if (yerAriyor) return; yerAriyor = true; u.bildir("Bu yer için yükseklikler deneniyor, yarım dakika ile bir dakika sürer"); u.ciz(); try { yerler.set(k, await u.istek("tasarim", { ...hesapGirdisi(i), yer: true })); u.bildir("Yer önerisi hazır."); } finally { yerAriyor = false; if (u.gorunum() === "tasarim") u.ciz(); } });
  const arazi = b.egri ? `Göl hacmi, haritada seçtiğiniz yerin yükseklik verisinden (dere kotu ${sayi(b.dere_kotu_m)} m).` : "Haritadan yer seçilmediği için V biçimli vadi varsayılıyor. Gerçek arazi için haritadan yer seçin.";
  const dugme = h("button", { class: "ana", disabled: yerAriyor, onclick: ara }, yerAriyor ? "Deneniyor…" : r ? "Yeniden dene" : "Bu yere göre öner");
  if (!r) return kart("Buraya nasıl bir baraj yapılır?", h("p", {}, "Farklı baraj yükseklikleri için göl hacmi, düşü, en iyi güç, gövde tipi ve kâr hesaplanır."), not(arazi), dugme);
  const y = r.yer, e = y.reduce((a, x) => x.npv_tl > a.npv_tl ? x : a), dar = b.tepe_boyu_m / b.yukseklik_m, sinirda = e === y.at(-1) && b.egri;
  const uygula = async (x) => { u.degistir(() => { b.tepe_boyu_m = r4(b.tepe_boyu_m * x.yukseklik_m / b.yukseklik_m); b.tip = x.tip; boyutla(i, { yukseklik: r4(x.yukseklik_m) }); debiVer(s.santral, x.debi_m3s); turetildi(i, "debi_m3s", TARAMA, dayanak(i, "akis_m3s")); turetildi(i, "baraj_m", TARAMA, dayanak(i, "akis_m3s")); if (x.cap_m && s.santral.makine) s.santral.makine.boru_capi_m = r4(x.cap_m); }); if (s.santral.iletim_kaybi_orani != null) await hatKaybiYaz(i); u.git("fizibilite"); };
  return kart("Buraya nasıl bir baraj yapılır?", h("p", {}, h("b", {}, `${sayi(e.yukseklik_m)} m yüksek ${e.tip === "beton" ? "beton" : "dolgu"} baraj, ${birimli(e.guc_mw, "MW", 1)}. `), e.npv_tl > 0 ? `Denenenlerin en kârlısı: NPV ${birimli(e.npv_tl / MN, "milyon TL")}.` : `Denenen hiçbir yükseklik kâra geçmiyor. En az zararlısı bu: ${birimli(e.npv_tl / MN, "milyon TL")}.`),
    h("div", { class: "ikili" }, egri({ baslik: "Baraj yüksekliğine göre NPV", birim: "milyon TL", xBirim: "m", xBasamak: 0, basamak: 0, sifirdan: false, seriler: [{ ad: "NPV", renk: RENK.mavi, noktalar: y.map((x) => [x.yukseklik_m, x.npv_tl / MN]) }], isaret: [["en iyi", e.yukseklik_m, e.npv_tl / MN, RENK.turuncu]] }), egri({ baslik: "Yükseklik arttıkça göl", birim: "hm³", xBirim: "m", xBasamak: 0, basamak: 1, seriler: [{ ad: "Toplam hacim", renk: RENK.koyu, noktalar: y.map((x) => [x.yukseklik_m, x.hacim_hm3]) }, { ad: "Kullanılabilen", renk: RENK.mavi, noktalar: y.map((x) => [x.yukseklik_m, x.aktif_hm3]) }] })),
    h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Yükseklik m", "Gövde", "Göl hm³", "Türbin debisi m³/s", "Güç MW", "Üretim GWh/yıl", "Yatırım mn TL", "NPV mn TL", ""].map((x) => h("th", {}, basligi(x))))), h("tbody", {}, y.map((x) => h("tr", { class: x === e ? "secili" : null }, [sayi(x.yukseklik_m), x.tip === "beton" ? "Beton" : "Dolgu", olcuDeger(x.hacim_hm3, "hm³", 1), debiYaz(x.debi_m3s), olcuDeger(x.guc_mw, "MW", 1), sayi(x.enerji_mwh / 1000, 1), olcuDeger(x.yatirim_tl / MN, "mn TL"), olcuDeger(x.npv_tl / MN, "mn TL"), h("button", { onclick: () => uygula(x) }, "Bunu kullan")].map((v) => h("td", {}, v))))))),
    not(`${arazi} Vadi ${dar < 3 ? "dar: kayası sağlamsa kemer baraj da incelenmeli" : dar < 6 ? "orta genişlikte" : "geniş: dolgu gövde genellikle daha ucuzdur"} (tepe boyu yüksekliğin ${sayi(dar, 1)} katı). Gövde tipi yalnız maliyete göre seçilir; zemin ve malzeme etüdü gerekir.${sinirda ? " En iyi yükseklik denenen en yüksek değer; daha yükseğini görmek için haritada baraj yüksekliğini artırın." : ""}`), dugme);
}
const TARAMA = "En kârlı boyut taramasında bulundu.";
export function tasarimEkrani() {
  const i = sira(), k = anahtar(i), r = tasarimlar.get(k), s = santral(), m = s.santral.makine;
  const hesapla = u.dene(async () => {
    if (tasariyor) return;
    tasariyor = true; u.bildir("Boyutlar deneniyor, yarım dakika ile bir dakika sürer"); u.ciz();
    try { tasarimlar.set(k, await u.istek("tasarim", hesapGirdisi(i))); u.bildir("Tarama bitti."); } finally { tasariyor = false; if (u.gorunum() === "tasarim") u.ciz(); }
  });
  const ust = baslik("tasarim", "En kârlı boyut", h("button", { class: "ana", disabled: tasariyor, onclick: hesapla }, tasariyor ? "Deneniyor…" : r ? "Yeniden dene" : "Boyutları dene"));
  if (!r) return [ust, yerKarti(i), ornekFiyatUyarisi(), h("p", {}, "Türbin debisi, boru çapı ve baraj yüksekliği için onlarca boyut denenir. Her biri için bir yıllık üretim, maliyet ve kâr hesaplanır; en yüksek net bugünkü değeri veren boyut bulunur."), !m?.boru_boyu_m && bilgi("Boru boyu yazılmadığı için çap denenmeyecek. Su yolu ekranında çap ve boy girin.")];
  const n = r.noktalar, e = r.en_iyi, o = r.simdiki, simdiQ = s.santral.turbin_maks_m3s, ayniQ = n.filter((x) => x.debi_m3s === simdiQ && x.cap_m).sort((a, b) => a.cap_m - b.cap_m), debiler = [...new Set(n.map((x) => x.debi_m3s))], zarf = debiler.map((q) => n.filter((x) => x.debi_m3s === q).reduce((a, b) => b.npv_tl > a.npv_tl ? b : a));
  const uygula = async (x) => { u.degistir(() => { debiVer(s.santral, x.debi_m3s); turetildi(i, "debi_m3s", TARAMA, dayanak(i, "akis_m3s")); if (x.cap_m && m) m.boru_capi_m = r4(x.cap_m); if (m && !m.uniteler && x.unite_sayisi) m.unite_sayisi = x.unite_sayisi; }); if (s.santral.iletim_kaybi_orani != null) await hatKaybiYaz(i); u.git("fizibilite"); };
  const hizlar = [7, 6, 5, 4, 3, 2, 1.5], hucre = debiler.map((q) => hizlar.map((v) => { const x = n.filter((y) => y.debi_m3s === q && y.cap_m).reduce((a, b) => !a || Math.abs(Math.log(b.hiz_m_s / v)) < Math.abs(Math.log(a.hiz_m_s / v)) ? b : a, null); return x && { deger: x.npv_tl / MN, nokta: x, isaret: x.debi_m3s === e.debi_m3s && x.cap_m === e.cap_m, metin: `Debi ${debiYaz(q)} ${birimi("m³/s")}, çap ${sayi(x.cap_m, 2)} m, ${birimli(x.guc_mw, "MW", 1)}: NPV ${birimli(x.npv_tl / MN, "milyon TL")}` }; }));
  const fark = o ? e.npv_tl - o.npv_tl : null, y = r.yukseklik, yEn = y.length && y.reduce((a, b) => b.npv_tl > a.npv_tl ? b : a);
  return [ust, yerKarti(i), ornekFiyatUyarisi(), kart(e.npv_tl > 0 ? "En kârlı boyut" : "Bu kabullerle yapmamak daha iyi", e.npv_tl <= 0 && h("p", { id: "yapma" }, "Denenen her boyut zarar ediyor; yapmamanın değeri sıfırdır. Aşağıdaki, zararı en az olan boyuttur ve bir yatırım önerisi değildir."), h("div", { class: "olculer" }, olcu("Türbin debisi", debiYaz(e.debi_m3s), birimi("m³/s")), e.cap_m && olcu(e.boru_adedi > 1 ? `Boru çapı (${e.boru_adedi} boru)` : "Boru çapı", sayi(e.cap_m, 2), "m"), e.unite_sayisi && olcu("Ünite", sayi(e.unite_sayisi)), olcu("Kurulu güç", ...birimIkili(e.guc_mw, "MW", 1)), olcu("Üretim", sayi(e.enerji_mwh / 1000, 1), "GWh/yıl"), olcu("NPV", ...birimIkili(e.npv_tl / MN, "milyon TL")), e.irr !== null && olcu("IRR", "%" + sayi(100 * e.irr, 1))),
    h("p", {}, fark === null ? "" : !r.simdiki_uyar ? "Şimdiki su yolu sınırı aşıyor (hız boruda 7 m/s, tünelde 5 m/s; kayıp düşünün %10'u); bu yüzden öneriye alınmadı." : fark < 1e5 ? "Şimdiki boyut, denenenlerin en iyisi." : `Şimdiki boyuttan ${birimli(fark / MN, "milyon TL")} daha iyi.`),
    r.uniteler.length > 1 && not(`Ünite sayısına göre NPV, milyon TL: ${r.uniteler.map((x) => `${x.unite_sayisi} ünite ${sayi(x.npv_tl / MN)}`).join(", ")}.`), (fark > 1e5 || fark !== null && !r.simdiki_uyar) && h("button", { class: "ana", onclick: () => uygula(e) }, "Bu boyutu modele yaz")),
    h("div", { class: "ikili" }, ayniQ.length > 2 && kart(null, egri({ baslik: "Boru çapına göre NPV", birim: "milyon TL", xBirim: "m", xBasamak: 2, basamak: 0, sifirdan: false, seriler: [{ ad: "NPV", renk: RENK.mavi, noktalar: ayniQ.map((x) => [x.cap_m, x.npv_tl / MN]) }], isaret: o?.cap_m ? [["şimdiki", o.cap_m, o.npv_tl / MN, RENK.turuncu]] : [], not: `Türbin debisi ${debiYaz(simdiQ)} ${birimi("m³/s")} iken. Küçük çap kaybettirir, büyük çap pahalıdır.` })),
      kart(null, egri({ baslik: "Kurulu güce göre NPV", birim: "milyon TL", xBirim: "MW", basamak: 0, sifirdan: false, seriler: [{ ad: "NPV", renk: RENK.mavi, noktalar: zarf.map((x) => [x.guc_mw, x.npv_tl / MN]).sort((a, b) => a[0] - b[0]) }], isaret: [...(o ? [["şimdiki", o.guc_mw, o.npv_tl / MN, RENK.turuncu]] : []), ["en iyi", e.guc_mw, e.npv_tl / MN, RENK.mavi]], not: "Her güçte en iyi boru çapıyla." })),
      y.length > 2 && kart(null, egri({ baslik: "Baraj yüksekliğine göre NPV", birim: "milyon TL", xBirim: "m", xBasamak: 0, basamak: 0, sifirdan: false, seriler: [{ ad: "NPV", renk: RENK.mavi, noktalar: y.map((x) => [x.yukseklik_m, x.npv_tl / MN]) }], isaret: [["en iyi", yEn.yukseklik_m, yEn.npv_tl / MN, RENK.mavi]], not: "Şimdiki debiyle. Boru o yükseklikte hız veya kayıp sınırını aşıyorsa genişletilir. Hacim ve düşü haritadaki araziden, tepe uzunluğu yükseklikle orantılı." }), Math.abs(yEn.yukseklik_m - tesis(i).baraj.yukseklik_m) > 0.5 && h("button", { onclick: () => { u.degistir(() => { const b = tesis(i).baraj; b.tepe_boyu_m = r4(b.tepe_boyu_m * yEn.yukseklik_m / b.yukseklik_m); boyutla(i, { yukseklik: r4(yEn.yukseklik_m) }); if (yEn.cap_m && m) m.boru_capi_m = r4(yEn.cap_m); }); u.git("fizibilite"); } }, `Yüksekliği ${sayi(yEn.yukseklik_m)} m yap`))),
    m?.boru_boyu_m && kart(null, isi({ baslik: "Debi ve borudaki su hızına göre NPV", birim: "milyon TL", etiket: "debi \\ hız", satirlar: debiler.map((q) => `${debiYaz(q)} ${birimi("m³/s")}`), sutunlar: hizlar.map((v) => `${sayi(v, v % 1 ? 1 : 0)} m/s`), hucreler: hucre, sec: (c) => uygula(c.nokta) }), not("Mavi kazandırır, turuncu kaybettirir. Çerçeveli kutu en iyisidir. Bir kutuya basınca o boyut modele yazılır. Tarama yaklaşıktır: her debide su planı tek çapla çözülür, kutulardaki sayılar biraz farklı çıkabilir. En iyi dört aday ve şimdiki boyut yeniden, tam olarak hesaplanır; en iyisi yalnız bunların arasından seçilir.")),
    not("Türbin debisi değişince türbin tipi ve ünite sayısını yeniden kontrol edin.")];
}
