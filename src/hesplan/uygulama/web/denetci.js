// Model denetimi: bütün santrallerin girdileri tek listede denetlenir; her satır ilgili ekrana götürür.
// Kurallar: docs/kararlar/0049-kilavuz-ve-denetim.md
import { aralikDisi } from "./alanbilgi.js";
import { EKRANLAR, yol } from "./baslangic.js";
import { kollar } from "./topoloji.js";
import { baslik, bilgi, guc, gucAl, kart, not, olcu, ort, tesis } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { dizi, oneriler } from "./temel.js";
import { satirlar } from "./tasarimdenetimi.js";
import { birimli } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const DERECE = { hata: ["Hata", "eksik"], uyari: ["Uyarı", "kontrol"], bilgi: ["Bilgi", "bilgi"] };
const SIRA = Object.keys(DERECE);

function santralDenetle(i, ekle) {
  const s = u.proje().santraller[i], st = s.santral, m = st.makine, r = s.rezervuar, t = tesis(i), o = ort(t.akis_m3s), q = st.turbin_maks_m3s;
  const e = 1e-9 * Math.max(1, r.maks_hm3), hata = (ekran, metin) => ekle("hata", i, ekran, metin), uyari = (ekran, metin) => ekle("uyari", i, ekran, metin);
  // Hesabı durduran çelişkiler
  if (r.min_hm3 > r.maks_hm3 + e) hata("baraj", `En az göl hacmi (${birimli(r.min_hm3, "hm³", 2)}) en çok hacimden (${birimli(r.maks_hm3, "hm³", 2)}) büyük.`);
  else if (r.baslangic_hm3 < r.min_hm3 - e || r.baslangic_hm3 > r.maks_hm3 + e) hata("baraj", `Başlangıç hacmi (${birimli(r.baslangic_hm3, "hm³", 2)}) en az ve en çok hacmin (${birimli(r.min_hm3, "hm³", 2)} - ${birimli(r.maks_hm3, "hm³", 2)}) dışında.`);
  if (r.son_min_hm3 > r.maks_hm3 + e) hata("baraj", "Plan bitince gölde kalacak su, gölün alabildiğinden çok.");
  if (!(o > 0)) {  // göldeki su veya üst santralden gelen su varsa üretim yine olur
    const kaynak = [kollar(u.proje(), i).length > 0 && "üst santralden gelen", r.baslangic_hm3 > r.min_hm3 + e && "gölde duran"].filter(Boolean);
    if (kaynak.length) uyari("hidroloji", `Yerel gelen su sıfır: üretim yalnız ${kaynak.join(" ve ")} suyla yapılır. Kârlılık ve yıllık üretim için gelen suyu yazın.`);
    else hata("hidroloji", "Gelen su sıfır; gölde kullanılabilir su ve üst santral da yok: santral üretim yapamaz.");
  }
  for (const [k, x] of (m?.uniteler ?? []).entries()) if (x.min_m3s > x.maks_m3s) hata("turbin", `${k + 1}. ünitenin en az debisi en çok debisinden büyük.`);
  // Birbirini tutmayan değerler
  const mw = guc(s);
  if (t.etiket_mw && mw > 0 && Math.abs(t.etiket_mw / mw - 1) > 0.1) uyari("turbin", `Etiket gücü ${birimli(t.etiket_mw, "MW", 1)}, model ${birimli(mw, "MW", 1)} buluyor. Debi, düşü veya verimden biri yanlış olabilir.`);
  const tip = m && !m.uniteler && u.acilis().turbinler.find((x) => x[3] === m.turbin_tipi);
  if (tip && (st.net_dusu_m < tip[1] || st.net_dusu_m > tip[2])) uyari("turbin", `${tip[0]} türbin alışılmış olarak ${sayi(tip[1])} - ${sayi(tip[2])} m düşüde kullanılır; burada ${sayi(st.net_dusu_m, 1)} m.`);
  const egri = m?.verim_egrisi; if (egri?.some(([, x]) => x > 0.96)) uyari("turbin", "Verim eğrisinde %96'nın üstünde değer var. Türbin verimi bu kadar yüksek olmaz.");
  const kaybi = m?.boru_kaybi_m; if (kaybi > 0.2 * st.net_dusu_m) uyari("suyolu", `Boru kaybı düşünün %${sayi(100 * kaybi / st.net_dusu_m)} kadarı. Çap büyütülmeli veya kayıp denetlenmeli.`);
  if (t.can_orani > 0.6) uyari("hidroloji", `Can suyu ortalama akışın %${sayi(100 * t.can_orani)} kadarı: suyun çoğu türbine girmez.`);
  const [az, cok] = [Math.min(...t.akis_m3s), Math.max(...t.akis_m3s)]; if (o > 0 && cok > 30 * Math.max(az, 1e-6)) uyari("hidroloji", "En bol ay en kurak ayın 30 katından çok su getiriyor. Aylık değerleri denetleyin.");
  if (r.maks_hm3 - r.min_hm3 > 1e-6 && (r.maks_hm3 - r.min_hm3) / (q * 0.0036) < 1) ekle("bilgi", i, "baraj", "Kullanılabilir göl hacmi, tam yükte bir saatten az yetiyor: santral nehir tipi gibi çalışır.");
  // Alışılmış aralıklar: "?" yardımındaki sınırlarla aynı
  for (const [ekran, ad, birim, x] of [
    ["turbin", "Düşü", "m", st.net_dusu_m], ["turbin", "Türbin debisi", "m³/s", q], ["turbin", "En yüksek verim", "%", 100 * st.verim], ["turbin", "Ünite sayısı", "adet", m?.uniteler?.length ?? m?.unite_sayisi],
    ["baraj", "Baraj yüksekliği", "m", t.baraj.yukseklik_m], ["baraj", "Tepe uzunluğu", "m", t.baraj.tepe_boyu_m], ["suyolu", "Boru çapı", "m", m?.boru_capi_m], ["suyolu", "Boru boyu", "m", m?.boru_boyu_m], ["suyolu", "Pürüzlülük", "mm", m?.boru_puruzlulugu_mm],
    ["sebeke", "Hat uzunluğu", "km", t.hat.km], ["sebeke", "İletim kaybı", "%", st.iletim_kaybi_orani == null ? null : 100 * st.iletim_kaybi_orani], ["hidroloji", "Ortalama akış", "m³/s", o],
  ]) { const d = x == null ? "" : aralikDisi(ad, birim, x); if (d) uyari(ekran, `${ad} ${sayi(x, x < 10 ? 2 : 1)} ${birim}. ${d}.`); }
  // Ekranların kendi önerileri: eksik değer uyarı, kalanı bilgi
  for (const ekran of dizi().filter((x) => !["temel", "izin", "piyasa"].includes(x))) for (const x of oneriler(ekran, i)) ekle(x.eksik ? "uyari" : "bilgi", i, ekran, x.metin, x);
}
export async function denetle() {
  const p = u.proje(), l = [], ekle = (derece, santral, ekran, metin, is) => { if (!l.some((x) => x.santral === santral && x.metin === metin)) l.push({ derece, santral, ekran, metin, is: is?.is, ad: is?.ad }); };
  if (p.taslak) { ekle("hata", null, "temel", "Santral henüz kurulmadı. Temel bilgileri yazıp modeli kurun."); return l; }
  for (const x of u.hataliAlanlar?.() ?? []) ekle("hata", null, u.gorunum(), `Kutudaki değer geçersiz: ${x}.`);
  for (let i = 0; i < p.santraller.length; i++) {
    santralDenetle(i, ekle);
    try { await gucAl(p.santraller[i]); } catch (e) { ekle("hata", i, "turbin", `Hesap motoru bu santrali kabul etmiyor: ${e.message}`); continue; }
    if (yol() === "kur") for (const x of await satirlar(i).catch(() => [])) if (x.tamam !== true) ekle("uyari", i, x.ekran, x.tamam === null ? `${x.ad}: hesaplanamadı. ${x.neden}` : `${x.ad}: ${x.deger}, sınır ${x.sinir}. ${x.neden}`);
  }
  for (const x of oneriler("piyasa")) ekle("uyari", null, "piyasa", x.metin);
  const adlar = p.santraller.map((s) => s.ad); if (new Set(adlar).size < adlar.length) ekle("uyari", null, "ag", "Aynı adlı iki santral var. Sonuçları ayırt edebilmek için adlarını değiştirin.");
  return l.sort((a, b) => SIRA.indexOf(a.derece) - SIRA.indexOf(b.derece) || (a.santral ?? -1) - (b.santral ?? -1));
}
export const say = (l) => SIRA.map((d) => l.filter((x) => x.derece === d).length);

export async function ekran() {
  const l = await denetle(), [hata, uyari, bilgi_] = say(l), cok = u.proje().santraller.length > 1;
  const satir = (x) => h("tr", { "data-derece": x.derece }, h("td", {}, h("span", { class: `durum-im ${DERECE[x.derece][1]}` }, DERECE[x.derece][0])), cok && h("td", {}, x.santral === null ? "Proje" : u.proje().santraller[x.santral].ad), h("td", { class: "yazi" }, EKRANLAR[x.ekran]), h("td", { class: "yazi genis" }, x.metin),
    h("td", {}, h("div", { class: "ust" }, x.is && h("button", { onclick: u.dene(async () => { if (x.santral !== null) u.santralSec(x.santral); await x.is(); await u.ciz(); }) }, x.ad), h("button", { class: "sade", onclick: () => { if (x.santral !== null) u.santralSec(x.santral); u.git(x.ekran); } }, "Ekrana git"))));
  return [baslik("denetim", "Model denetimi", h("button", { onclick: () => u.ciz() }, "Yeniden denetle")),
    h("div", { class: "olculer" }, olcu("Hata", String(hata)), olcu("Uyarı", String(uyari)), olcu("Bilgi", String(bilgi_))),
    hata ? bilgi("Hatalar düzeltilmeden hesap ya çalışmaz ya da yanlış olur.") : not(uyari ? "Hesap çalışır. Uyarılar sonucu etkileyebilir; her birine bir kez bakın." : "Hata veya uyarı yok."),
    l.length > 0 && kart(null, h("div", { class: "tablo" }, h("table", { id: "denetim-listesi" }, h("thead", {}, h("tr", {}, ["Derece", cok && "Santral", "Ekran", "Bulgu", ""].filter((x) => x !== false).map((x) => h("th", { class: "yazi" }, x)))), h("tbody", {}, l.map(satir))))),
    not("Denetim girdilerin birbirini tutup tutmadığına ve alışılmış aralıklara bakar. Aralık dışındaki değer yanlış olmak zorunda değildir; girdilerin ölçüme uygunluğunu denetlemez.")];
}
