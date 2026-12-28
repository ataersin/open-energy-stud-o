import { birikim, h, RENK, s as s$, sayi, sema, tornado, zamanGrafikleri } from "./grafik.js";
import * as gecmisEkrani from "./gecmis.js";
import * as baslangic from "./baslangic.js";
import * as kabuk from "./kabuk.js";
import * as komutlar from "./komutlar.js";
import * as gunluk from "./gunluk.js";
import * as sekmeler from "./sekmeler.js";
import * as kosular from "./kosular.js";
import * as yenilikler from "./yenilikler.js";
import * as grafikarac from "./grafikarac.js";
import * as rapor from "./rapor.js";
import * as cizelge from "./cizelge.js";
import * as alanbilgi from "./alanbilgi.js";
import * as denetci from "./denetci.js";
import * as kilavuz from "./kilavuz.js";
import * as verial from "./verial.js";
import { izgaraTablo } from "./izgara.js";
import * as ekranlar from "./ekranlar.js";
import { haritaEkrani } from "./harita.js";
import { ikon } from "./ikon.js";
import { kesit } from "./kesit.js";
import { neden } from "./neden.js";
import { sayiOku, sayiUyarisi } from "./sayioku.js";
import * as ayarlar from "./ayarlar.js";
import * as ptf from "./ptf.js";
import * as yagmur from "./yagmur.js";
import * as mevsim from "./mevsim.js";
import * as fiyatriski from "./fiyatriski.js";
import * as takvim from "./takvim.js";
import * as plansecimi from "./plansecimi.js";
import * as suyolu from "./suyolu.js";
import * as finans from "./finans.js";
import * as suozellik from "./suozellik.js";
import * as gunici from "./gunici.js";
import * as dinamik from "./dinamik.js";
import * as masa from "./masa.js";
import * as gip from "./gip.js";
import * as denge from "./denge.js";
import * as govde from "./govde.js";
import * as turbinsecim from "./turbinsecim.js";
import * as scada from "./scada.js";
import * as karne from "./karne.js";
import * as bugun from "./bugun.js";
import * as haftakarne from "./haftakarne.js";
import * as kotlar from "./kotlar.js";
import * as sudegeri from "./sudegeri.js";
import * as yagisakis from "./yagisakis.js";
import * as piyasa from "./piyasa.js";
import * as ptfgun from "./ptfgun.js";
import * as ptfhafta from "./ptfhafta.js";
import * as plantablo from "./plantablo.js";
import * as optimizasyon from "./optimizasyon.js";
import * as formul from "./formul.js";
import * as senaryo from "./senaryo.js";
import * as tarama from "./tarama.js";
import * as ag from "./ag.js";
import * as topoloji from "./topoloji.js";
import * as uniteler from "./uniteler.js";
import * as temel from "./temel.js";
import * as taskin from "./taskin.js";
import * as tasarimdenetimi from "./tasarimdenetimi.js";
import * as olcum from "./olcu.js";
import { birimli, birimIkili, birimi, carpani, basligi, olcuDeger } from "./olcu.js";

const $ = (secici) => document.querySelector(secici);
const ANAHTAR = new URLSearchParams(location.search).get("a");
const MODEL = ["ad", "baslangic", "adim_saat", "fiyat_tl_mwh", "santraller"];
const { mavi: MAVI, turuncu: TURUNCU, koyu: KOYU } = RENK, MN = 1e6;
const SAYFA = 48;

let proje, acilis;
let gorunum = "genel", secili = 0, calisma = null, kiyas = null, saat = 0, veriSayfasi = 0;
let secimNo = 0;  // seçili santral her değiştiğinde artar
let gecisNo = 0;  // proje, senaryo değişince ve geri alınca artar; aynı yere dönülse de eski işler devam etmez
let projeNo = 0, kayitli = "", kayitliAd = null, kayitIzi = null, hesapliyor = false;
const gecmis = [], ileri = [], gecmisler = new Map(), hataliAlanlar = new Map();

// Uzun süren işlemler alt çubukta süresiyle görünür ve durdurulabilir
const UZUN = { takvim: "Üretim planı", fizibilite: "Kârlılık", tasarim: "Boyut taraması", calistir: "Simülasyon", deneme: "Simülasyon", fiyat_riski: "Fiyat riski", bakim: "Bakım zamanı", optimizasyon: "Optimizasyon", optimizasyon_ortak: "Ortak haftalık plan", optimizasyon_kiyas: "Tür karşılaştırması" };
const istek = (islem, veri = {}) => ["takvim", "fizibilite", "tasarim", "debi_onerisi", "fiyat_riski", "bakim", "optimizasyon", "optimizasyon_ortak", "optimizasyon_kiyas"].includes(islem) ? motorda(islem, veri) : gonder(islem, veri);
async function gonder(islem, veri) {
  let yanit;
  try {
    yanit = await fetch("/api/" + islem, { method: "POST", headers: { "X-Anahtar": ANAHTAR }, body: JSON.stringify(veri) });
  } catch { throw new Error("Uygulamayla bağlantı koptu. Pencereyi kapatıp yeniden açın."); }
  const sonuc = await yanit.json();
  if (!yanit.ok) throw Object.assign(new Error(sonuc.hata), { tur: sonuc.tur });
  return sonuc;
}
function durumMetni(metin, hata = false) { $("#durum").textContent = metin; $("footer").classList.toggle("hata", hata); }
let bildirimNo = 0;
function bildir(metin, hata = false) { bildirimNo++; durumMetni(metin, hata); gunluk.ekle(hata ? "hata" : "bilgi", metin); }
// Uzun bir isteği bekler. Bu sırada başka proje veya senaryo açıldıysa sonuç ona yazılmasın diye işi bırakır.
const beklerken = (soz) => bekci()(soz);
// Birkaç bekleyişli iş için: hepsi, bekçinin alındığı proje ve senaryoya göre denetlenir
function bekci() {
  const yer = gecisNo;
  return async (soz) => {
    const r = await soz;
    if (yer !== gecisNo) throw Object.assign(new Error("Bu sırada başka bir proje veya senaryo açıldı ya da geri alındı. İşlem bırakıldı, hiçbir şey değişmedi."), { gecis: true });  // gecis: bu hata yutulmaz
    return r;
  };
}
const dene = (is) => async (...a) => { try { await is(...a); } catch (e) { bildir(e.message, true); } };
const modelMetni = (p) => JSON.stringify(MODEL.slice(1).map((k) => p[k]));  // proje adı sonucu değiştirmez
const seciliCalisma = () => proje.calismalar.find((c) => c.id === calisma);
// Simülasyona giden model: projeye göl seviyesinden düşü eğrisi eklenir
function hesapModeli() {
  const m = JSON.parse(JSON.stringify(Object.fromEntries(MODEL.map((k) => [k, proje[k]]))));
  m.santraller.forEach((s, i) => { delete s.rezervuar.dusu_egrisi; const e = proje.ayar?.sabit_dusu ? null : ekranlar.dusuEgrisi(i); if (e) s.rezervuar.dusu_egrisi = e.map((n) => n.map((x) => +x.toPrecision(7))); s.santral = JSON.parse(JSON.stringify(ekranlar.motorSantrali(proje.santraller[i]))); });
  return m;
}
const etkinDisi = new WeakMap();  // açık olmayan senaryonun girdisi değişmez, model metni bir kez hesaplanır
// `is`i, o senaryo açıkmış gibi, girdinin ayrı bir kopyasında çalıştırır. Açık senaryodan hiçbir alan geçmez.
function senaryoda(s, is) {
  const acik = proje, sira = secili;
  proje = JSON.parse(JSON.stringify({ surum: acik.surum, ad: acik.ad, yol: acik.yol, ...(s.girdi ?? senaryo.ustGirdi(acik)) }));
  try { return is(proje); } finally { proje = acik; secili = sira; }
}
const senaryoModeli = (s) => s.girdi ? senaryoda(s, hesapModeli) : hesapModeli();
// Ekranların açılınca yazdığı varsayılanlar da yazılmış girdi; iki senaryo böyle karşılaştırılır
const tamGirdi = (s) => senaryoda(s, (p) => {
  ekranlar.fiz();
  p.santraller.forEach((_, i) => { secili = i; ekranlar.tesis(i); for (const m of [takvim, taskin, scada, masa, gunici]) m.varsayilan(); });
  return senaryo.ustGirdi(p);
});
function senaryoMetni(s) {
  if (!s.girdi) return modelMetni(hesapModeli());
  if (!etkinDisi.has(s.girdi)) etkinDisi.set(s.girdi, modelMetni(senaryoModeli(s)));
  return etkinDisi.get(s.girdi);
}
// Sonuç neden güncel değil: "" güncel, "model", "motor", "kunyesiz" veya "degismis"
function eskilik(c) {
  if (c.degismis) return "degismis";
  if (modelMetni(c.model) !== senaryoMetni(senaryo.bul(c.senaryo))) return "model";
  if (c.sonuc.kunye?.ozet_surumu !== acilis.ozet_surumu) return "kunyesiz";
  return JSON.stringify(c.sonuc.kunye.motor) === JSON.stringify(acilis.motor) ? "" : "motor";
}
const guncelMi = (c) => c && !eskilik(c);

const sayiYaz = (x) => x == null ? "" : String(+x.toPrecision(12)).replace(".", ",");

// ---- Değişiklik, geri alma, otomatik kayıt ----
let otomatikSayac;
let degisimNo = 0;  // kullanıcının her girdi değişikliğinde artar; ekranların kendi doldurduğu varsayımlar sayılmaz
const girdiHali = (p = proje) => JSON.stringify({ ...p, calismalar: undefined, senaryolar: undefined, senaryo: undefined, kosular: undefined, haftalar: undefined });
function degistir(is) {
  gecmis.push(girdiHali()); ileri.length = 0; degisimNo++;
  if (gecmis.length > 100) gecmis.shift();
  is(proje);
  degisti();
}
function degisti() {
  clearTimeout(otomatikSayac);
  otomatikSayac = setTimeout(dene(() => istek("otomatik", { proje })), 1200);
  document.title = proje.ad + " - HES Planlayıcı";
  komutlar.aracCiz();
  durumYaz();
}
const geriAl = () => gecmisteGez(gecmis, ileri), yinele = () => gecmisteGez(ileri, gecmis);
function gecmisteGez(kaynak, hedef) {
  if (!kaynak.length) return;
  hedef.push(girdiHali()); degisimNo++;
  const { calismalar, senaryolar, senaryo: acik, kosular: gecen, haftalar } = proje, onceki = proje;
  gecisNo++;
  proje = { ...JSON.parse(kaynak.pop()), calismalar, senaryolar, senaryo: acik, ...(gecen ? { kosular: gecen } : {}), ...(haftalar ? { haftalar } : {}) };
  haftakarne.kimlikTasi(onceki);
  secili = Math.min(secili, proje.santraller.length - 1);
  ciz(); degisti();
}
function durumYaz(bildirimKalsin = false) {
  if (hesapliyor) return;
  $("#calistir").disabled = hataliAlanlar.size > 0;
  if (hataliAlanlar.size) return durumMetni("Kırmızı kutulardaki değerleri düzeltin: " + [...hataliAlanlar.values()].join(", "), true);
  if (bildirimKalsin) return;
  const c = seciliCalisma();
  if (!SAATLIK.includes(gorunum)) return durumMetni("Değişiklikler bu bilgisayarda kendiliğinden saklanır.");
  if (!c) durumMetni("Saatlik model hazır. Sonuç için Çalıştır düğmesine basın.");
  else durumMetni(guncelMi(c) ? `Sonuçlar modelle aynı: ${c.ad}` : `${c.ad} güncel değil: ${senaryo.eskiNedeni(c)}. Yeni sonuç için Çalıştır düğmesine basın.`);
}
function senaryoyaGec(id) {
  if (id === proje.senaryo) return;
  if (hataliAlanlar.size) { agac(); throw new Error("Önce kırmızı kutulardaki değerleri düzeltin."); }
  gecisNo++;
  gecmisler.set(proje.senaryo, [gecmis.splice(0), ileri.splice(0)]);
  senaryo.yerDegistir(id);
  const [once, sonra] = gecmisler.get(id) ?? [[], []]; gecmis.push(...once); ileri.push(...sonra);
  secili = Math.min(secili, proje.santraller.length - 1); veriSayfasi = 0; kiyas = null; saat = 0;
  calisma = senaryo.gosterilen()?.id ?? null;
  if (gorunum === "sonuc" && !calisma) gorunum = "senaryolar";
  ciz(); degisti();
}

// ---- Giriş kutuları ----
function sayiAlani({ ad, birim: ana = "", deger, yaz, carpan: anaCarpan = 1, bos = false, alt: anaAlt = -Infinity, ust: anaUst = Infinity, tam = false, ipucu, onEk = "a", kaydetme = false }) {  // kaydetme: değer projeye değil yalnız ekrana ait
  const kat = carpani(ana), birim = birimi(ana), carpan = anaCarpan / kat, yuvarla = (x) => kat === 1 || !Number.isFinite(x) ? x : +x.toPrecision(6), alt = yuvarla(anaAlt * kat), ust = yuvarla(anaUst * kat);  // kutu seçilen birimle, değer hep ana birimle
  const uyari = h("span", { class: "uyari", role: "alert" }), kimlik = onEk + "-" + ad.replace(/[^a-zA-Z0-9çğıöşüÇĞİÖŞÜ]+/g, "-");
  const kutu = h("input", { id: kimlik, inputmode: "decimal", autocomplete: "off", value: deger == null ? "" : sayiYaz(yuvarla(deger / carpan)) });
  kutu.addEventListener("change", () => {
    const metin = kutu.value.trim(), x = metin === "" && bos ? null : sayiOku(metin);
    let sorun = "";
    if (x !== null) {
      if (Number.isNaN(x)) sorun = sayiUyarisi(metin, "Sayı yazın, örneğin 12,5");
      else if (x < alt || x > ust) sorun = ust === Infinity ? `En az ${sayiYaz(alt)} olmalı` : `${sayiYaz(alt)} ile ${sayiYaz(ust)} arasında olmalı`;
      else if (tam && !Number.isInteger(x)) sorun = "Tam sayı yazın";
    }
    uyari.textContent = sorun; kutu.classList.toggle("hatali", !!sorun);
    if (sorun) { hataliAlanlar.set(kimlik, ad); durumYaz(); return; }
    hataliAlanlar.delete(kimlik);
    if (x !== null) kutu.value = sayiYaz(x);
    const v = x === null ? null : +(x * carpan).toPrecision(12);
    if (kaydetme) yaz(v); else degistir(() => yaz(v));
  });
  const aralik = h("span", { class: "aralik" }), aralikYaz = () => { const x = sayiOku(kutu.value.trim()); aralik.textContent = kutu.classList.contains("hatali") || Number.isNaN(x) ? "" : alanbilgi.aralikDisi(ad, ana, x / kat); };
  kutu.addEventListener("change", aralikYaz); aralikYaz();
  return h("div", { class: "alan" }, h("label", { for: kimlik }, ad), alanbilgi.soruDugmesi(ad, ana, ipucu), kutu, h("span", { class: "birim" }, birim), uyari, aralik);
}
function soru(baslik, icerik, dugmeler) {
  const d = $("dialog");
  return new Promise((bitir) => {
    let cevap = null;
    const kapat = (v) => { cevap = v; d.close(); };
    d.replaceChildren(h("h2", {}, baslik), ...[icerik].flat().map((i) => typeof i === "function" ? i(kapat) : typeof i === "string" ? h("p", {}, i) : i),
      h("div", { class: "alt" }, dugmeler.map(([ad, v, ana]) => h("button", { class: ana ? "ana" : null, onclick: () => kapat(typeof v === "function" ? v() : v) }, ad))));
    d.onclose = () => bitir(cevap);
    d.showModal();
  });
}

// ---- Sol menü ----
const git = (g, once = () => {}) => () => {
  once();
  const acik = temel.acikMi(g); gorunum = acik ? g : "temel";
  const bitti = ciz(); $("main").scrollTop = 0;
  if (!acik) bitti.then(() => bildir("Santral henüz yok. Önce bildiğiniz değerleri yazıp modeli kurun."));
};
const SAATLIK = ["veri", "sonuc", "senaryolar", "kiyas", "tarama", "ekonomi"];  // saatlik veriyi olduğu gibi çözen uzman ekranları
function agac() {
  kabuk.agacCiz(); kabuk.panelCiz(); sekmeler.yanYenile();
}
// Çalıştırma geçmişinden seçilen girdiler; geri alınabilir bir değişikliktir
async function girdiyeDon(metin, ad) {
  const { calismalar, senaryolar, senaryo: acik, kosular: gecen, haftalar, ad: projeAdi } = proje, onceki = proje;
  degistir(() => { proje = { ...JSON.parse(metin), ad: projeAdi, calismalar, senaryolar, senaryo: acik, kosular: gecen, ...(haftalar ? { haftalar } : {}) }; haftakarne.kimlikTasi(onceki); });
  gecisNo++; secili = Math.min(secili, proje.santraller.length - 1);
  await ciz(); bildir(`${ad} girdilerine dönüldü. Geri al ile önceki hâle dönebilirsiniz.`);
}
// Sol alttaki kutu: seçilen hesap tek düğmeyle çalışır. Seçilmediyse açık ekranın hesabı önerilir.
const HESAPLAR = { gun1: "Günlük plan", gun3: "3 günlük plan", gun7: "Haftalık plan", gun30: "Aylık plan", optimizasyon: "Optimizasyon (ünite kurallarıyla)", karar: "Kârlılık (yatırım)", saatlik: "Saatlik model" };
let secilenHesap = null;  // {tur, yer}: yer, seçimin yapıldığı ekran
const ekraninHesabi = () => SAATLIK.includes(gorunum) ? "saatlik" : gorunum === "optimizasyon" ? "optimizasyon" : gorunum === "takvim" ? `gun${takvim.varsayilan().gun}` : ["fizibilite", "tasarim", "finans"].includes(gorunum) ? "karar" : null;
const hesapTuru = () => (secilenHesap?.yer === gorunum ? null : ekraninHesabi()) ?? secilenHesap?.tur ?? (baslangic.yol() === "kur" ? "karar" : "gun1");
const hesapSec = (tur) => { secilenHesap = { tur, yer: gorunum }; };
// Ekrandaki planın durumu: sağ panel ve durum çubuğu bunu gösterir
function sonucDurumu() {
  if (!SAATLIK.includes(gorunum)) return takvim.durum();
  const c = seciliCalisma(), ad = c?.ad;
  if (hesapliyor) return { durum: "suruyor" };
  const hata = cozumHatasi(senaryo.etkin());
  if (hata) return { durum: "hata", hata };
  return c ? { durum: guncelMi(c) ? "guncel" : "eski", neden: senaryo.eskiNedeni(c), degisen: planDisiFark(c), ad, zaman: c.zaman, veri: c.sonuc, proje: c.model, kaynaklar: c.sonuc.kunye?.kaynaklar ?? [] } : { durum: "yok" };
}
function veriKaynaklari() {
  if (!SAATLIK.includes(gorunum)) return takvim.veriKaynaklari();
  return seriKaynaklari(proje);
}
// Serinin nereden geldiği, geldiği andaki iziyle saklanır; seri sonradan değişirse bu da yazılır
const iz = (x) => { let k = 5381; for (const c of JSON.stringify(x)) k = (k * 33 ^ c.charCodeAt(0)) >>> 0; return k; };
const suSerileri = (p) => p.santraller.map((s) => s.giris_m3s);
function kaynakYaz(alan, tur, ad) { proje.seri_kaynagi = { ...proje.seri_kaynagi, [alan]: { tur, ad, iz: iz(alan === "fiyat" ? proje.fiyat_tl_mwh : suSerileri(proje)) } }; }
function seriKaynaklari(p) {
  const satir = (alan, ad, seri) => { const k = p.seri_kaynagi?.[alan]; return !k ? ["girdi", ad, "Saatlik model tablosundaki seri"] : [k.tur, ad, k.ad + (k.iz === iz(seri) ? "" : ", sonra modelde değiştirildi")]; };
  return [satir("fiyat", "Fiyat", p.fiyat_tl_mwh), satir("su", "Gelen su", suSerileri(p))];
}
async function anaIslem() {
  if (hataliAlanlar.size) return durumYaz();
  const tur = hesapTuru();
  if (secilenHesap) secilenHesap.yer = null;
  if (proje.taslak) return git("genel")();  // Temel bilgilere döner, nedenini söyler
  if (tur === "saatlik") return calistir();
  if (tur === "karar") return git("fizibilite")();
  if (tur === "optimizasyon") { git("optimizasyon")(); return optimizasyon.calistir("plan")(); }
  if (gorunum !== "takvim") git("takvim")();
  await takvim.hesaplat(+tur.slice(3));
}
// yanKol: seçili santralin üstüne yeni bir kol; yoksa seçili kolun en altına
async function santralEkle(yanKol = false) {
  const n = proje.fiyat_tl_mwh.length, i = secili, sifir = () => Array(n).fill(0), son = yanKol ? i : topoloji.altindakiler(proje, i).at(-1) ?? i, ornek = proje.santraller[son], tek = !yanKol && !topoloji.kollu(proje), yeni = proje.santraller.length;
  degistir(() => {
    if (yanKol) topoloji.cevir(proje);
    const gelen = [...topoloji.ustundekiler(proje, son), son].reduce((a, j) => a + proje.santraller[j].giris_m3s[0], 0);
    proje.santraller.push({
      ad: `Santral ${yeni + 1}`, santral: JSON.parse(JSON.stringify(ornek.santral)), rezervuar: { ...ornek.rezervuar },
      giris_m3s: sifir(), can_suyu_m3s: sifir(),
      ...(tek ? { ulasim_saat: proje.adim_saat, gecmis_birakilan_m3s: +gelen.toPrecision(5) } : { kimlik: topoloji.yeniKimlik(proje), bosaltim: null }),
    });
    if (yanKol) topoloji.bagla(proje, yeni, i);
    else if (!tek) topoloji.bagla(proje, son, yeni, { gecmis_birakilan_m3s: +gelen.toPrecision(5) });
  });
  secili = yeni; secimNo++; if (gorunum !== "ag") gorunum = "genel"; await ciz();
  bildir(yanKol ? `${proje.santraller[yeni].ad}, ${proje.santraller[i].ad} santralinin üstüne yeni bir kol olarak eklendi. Suyu şimdilik sıfır; Gelen su ekranında yazın.` : "Yeni santral, üsttekinin ölçüleriyle eklendi. Değerlerini düzenleyin; ara havzadan gelen su şimdilik sıfır.");
}

// ---- Model ekranı ----
const TURBINLER = [["", "Basit: sabit verim, aç kapa kuralı yok"], ["francis", "Francis"], ["kaplan", "Kaplan"], ["uskur", "Sabit kanatlı pervane"], ["pelton", "Pelton"], ["capraz", "Çapraz akışlı (Banki)"], ["ozel", "Kendi verim eğrim"], ["sabit", "Sabit verim, aç kapa kuralı var"]];
const turbinAdi = (t) => TURBINLER.find(([k]) => k === (t.makine?.turbin_tipi ?? ""))[1];
function verimCizimi(b) {
  const EN = 300, boy = 120, x = (v) => 34 + v * (EN - 44), alt = Math.max(0, Math.floor(Math.min(...b.verim) * 10 - 1e-9) / 10), y = (v) => 8 + (1 - v) / (1 - alt) * (boy - 30);
  return s$("svg", { viewBox: `0 0 ${EN} ${boy}`, role: "img", "aria-label": "Yüke göre verim", style: "max-width:360px" },
    [alt, (1 + alt) / 2, 1].map((v) => [s$("line", { class: "cizgi", x1: 34, x2: EN - 10, y1: y(v), y2: y(v) }), s$("text", { x: 30, y: y(v) + 4, "text-anchor": "end" }, sayi(100 * v))]).flat(),
    [0, 0.25, 0.5, 0.75, 1].map((v) => s$("text", { x: x(v), y: boy - 6, "text-anchor": v === 1 ? "end" : "middle" }, `%${100 * v}`)),
    s$("polyline", { points: b.yuk.map((u, i) => `${x(u).toFixed(1)},${y(b.verim[i]).toFixed(1)}`).join(" "), fill: "none", stroke: MAVI, "stroke-width": 2 }));
}
function makineKarti(t, bildirGuc) {
  const m = t.makine, sonuc = h("div", {}), tip = h("select", { id: "turbin-tipi" }, TURBINLER.map(([k, a]) => h("option", { value: k, selected: k === (m?.turbin_tipi ?? "") }, a)));
  const farkli = m?.uniteler;
  let sira = 0;
  const yenile = async () => {
    if (!m) return;
    const no = ++sira;
    try {
      const b = await istek("makine", { santral: ekranlar.motorSantrali(proje.santraller[secili]) });
      if (no !== sira) return;
      bildirGuc(b.kurulu_guc_mw, b.net_guc_mw);
      if (farkli) uniteler.gucleriYaz(b.uniteler);
      const [a, u] = b.dusu_araligi_m ?? [0, Infinity], uygun = t.net_dusu_m >= a && t.net_dusu_m <= u;
      if (!b.verim.length) return sonuc.replaceChildren(h("p", { class: "bilgi" }, "Modeldeki düşüde hiçbir ünite çalışmıyor: hepsi bakımda, arızalı veya düşü sınırlarının dışında. Plan üretim yapmaz, suyu savaklar. Göl seviyesi düşüyü sınırların içine getirirse üniteler yine çalışır."));
      sonuc.replaceChildren(h("p", { class: "not", style: "margin-top:10px" }, farkli ? `Santralin yüküne göre ulaşılan en yüksek toplam verim (%). %${sayi(100 * b.en_az_debi_orani)} yükün altında hiçbir ünite çalışmaz.` : `Ünite yüküne göre toplam verim (%). Bir ünite %${sayi(100 * b.en_az_debi_orani)} yükün altında çalışmaz.`), verimCizimi(b),
        h("p", { class: "not" }, `Tam debide boru kaybı ${sayi(b.boru_kaybi_m, 2)} m, kuyruksuyunun yükselmesi ${sayi(b.kuyruk_yukselmesi_m, 2)} m, tam debide şebekeye verilen güç ${birimli(b.guc_mw, "MW", 1)}.${farkli ? ` Ünite etiketlerinin toplamı ${birimli(b.etiket_mw, "MW", 1)}.` : ""}`),
        ...(uygun ? [] : [h("p", { class: "bilgi" }, `Bu türbin tipi genellikle ${sayi(a)}-${sayi(u)} m düşüde kullanılır. Modeldeki düşü ${sayi(t.net_dusu_m, 1)} m.`)]));
    } catch (e) { if (no === sira) sonuc.replaceChildren(h("p", { class: "bilgi hata" }, e.message)); }
  };
  tip.addEventListener("change", () => {
    degistir(() => {
      if (!tip.value) delete t.makine;
      else {
        const { en_az_debi_orani, verim_egrisi, jet_sayisi, ...kalan } = m ?? { unite_sayisi: 1, en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: 0 };
        t.makine = { ...kalan, turbin_tipi: tip.value, ...(tip.value === "ozel" ? { verim_egrisi: verim_egrisi ?? [[0.4, 0.75], [0.6, 0.86], [0.8, 0.9], [1, 0.88]] } : {}) };
      }
    });
    ciz();
  });
  const alan = (k, ek) => sayiAlani({ alt: 0, ...ek, deger: m[k] ?? { en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: 0, unite_sayisi: 1 }[k], yaz: (x) => { if (x === null) delete m[k]; else m[k] = x; yenile(); } });
  const egri = m?.turbin_tipi === "ozel" && izgaraTablo({ ad: "Verim eğrisi", dene, satirlar: m.verim_egrisi, sutunlar: [{ ad: "Yük", birim: "%", carpan: 0.01 }, { ad: "Verim", birim: "%", carpan: 0.01 }],
    yaz: (n) => {
      if (n.some(([a, b], k) => a < 0 || a > 1 || b < 0 || b > 1 || (k && a <= n[k - 1][0]))) throw new Error("Verim eğrisi değişmedi: yük her satırda artmalı, yük ve verim %0-100 arasında olmalı.");
      degistir(() => { m.verim_egrisi = n; }); yenile();
    } });
  // Açılış gideri tahmini: ünite gücünden (docs/kararlar/0036). Yazılan değer bundan farklıysa tek düğmeyle alınır.
  const giderNotu = h("p", { class: "not" });
  if (m && !farkli) ekranlar.gucAl(proje.santraller[secili]).then((mw) => istek("start_gideri", { unite_mw: mw / (m.unite_sayisi ?? 1), kur_tl_usd: ekranlar.fiz().kur_tl_usd })).then(({ tl }) => {
    const x = +tl.toPrecision(2), ayni = m.start_gideri_tl === x;
    giderNotu.replaceChildren(ayni ? "Uygulamanın tahmini (yarısı ile bir buçuk katı arasında olabilir). Bakım kaydınız varsa onu yazın." : `Uygulamanın tahmini ${birimli(x, "TL")}. `, ...(ayni ? [] : [h("button", { class: "sade", onclick: () => { degistir(() => { m.start_gideri_tl = x; }); ciz(); } }, "Tahmini kullan")]));
  }).catch(() => {});
  const rampa = m && alan("rampa_m3s_saat", { ad: "Debi saatte en çok ne kadar değişsin", birim: "m³/s", alt: 0.001, bos: true, ipucu: "Aşağıdaki derede su aniden yükselip çekilmesin diye. Boşsa sınır yoktur. Açılan ünite en az debisine hemen geçebilir." });
  if (farkli) { setTimeout(yenile, 0); return h("div", {}, uniteler.girisKarti(t, sonuc, yenile), h("section", { class: "kart" }, rampa)); }
  yenile();
  return h("section", { class: "kart" }, h("h2", {}, "Türbin ve ünite işletmesi"),
    h("div", { class: "alan genis" }, h("label", { for: "turbin-tipi" }, "Türbin tipi"), tip),
    ...(!m ? [h("p", { class: "not" }, "Tip seçince verim eğrisi, boru kaybı ve ünite açma kapama kuralları hesaba katılır.")] : [
      alan("unite_sayisi", { ad: "Ünite sayısı", birim: "adet", alt: 1, ust: 12, tam: true }),
      m.turbin_tipi === "pelton" && alan("jet_sayisi", { ad: "Jet sayısı", birim: "adet", alt: 1, ust: 6, tam: true, bos: true }),
      alan("en_az_calisma_saat", { ad: "Açılınca en az çalışma", birim: "saat" }), alan("en_az_durus_saat", { ad: "Durunca en az bekleme", birim: "saat" }),
      alan("start_gideri_tl", { ad: "Bir açılışın gideri", birim: "TL", ipucu: "Ünitenin bir kez açılıp durmasının aşınma, bakım ve boşa giden su karşılığı." }), giderNotu,
      alan("en_az_debi_orani", { ad: "En az yük", birim: "%", carpan: 0.01, ust: 100, bos: true, ipucu: "Boş bırakılırsa türbin tipinin değeri kullanılır." }),
      rampa, alan("bastaki_unite", { ad: "Dönem başında çalışan", birim: "ünite", ust: 12, tam: true, bos: true }),
      h("button", { onclick: () => { degistir(() => uniteler.ayir(t)); ciz(); } }, "Üniteleri tek tek yaz"),
      egri && h("div", {}, h("h3", {}, "Verim eğrisi"), egri), h("button", { class: "sade", onclick: dene(() => verial.ac("verim")) }, "Verim eğrisini Excel'den al"), sonuc]));
}
const ustSantral = () => ag.gelenYollar(secili);
async function santralSil() {
  const s = proje.santraller[secili];
  if (await soru("Santral silinsin mi?", `${s.ad} ve saatlik verisi modelden çıkar. Geri al düğmesiyle dönebilirsiniz.`, [["Vazgeç", false], ["Santrali sil", true, true]])) {
    proje.santraller.forEach((_, i) => ekranlar.tesis(i));
    degistir(() => {
      const alt = topoloji.bag(proje, secili)?.alt;
      topoloji.sil(proje, secili);
      if (alt !== undefined) ekranlar.suyuYay(alt - (alt > secili), true);
    });
    secili = Math.max(0, secili - 1); ciz();
  }
}

// ---- Veri ekranı ----
function sutunlar() {
  const cok = proje.santraller.length > 1;
  return [{ ad: "Fiyat", birim: "TL/MWh", dizi: () => proje.fiyat_tl_mwh, eksi: true },
    ...proje.santraller.flatMap((s, i) => [
      { ad: (cok ? s.ad + ": " : "") + (topoloji.kollar(proje, i).length ? "ara havza" : "gelen su"), birim: "m³/s", dizi: () => proje.santraller[i].giris_m3s },
      { ad: (cok ? s.ad + ": " : "") + "can suyu", birim: "m³/s", dizi: () => proje.santraller[i].can_suyu_m3s }])];
}
const tumDiziler = () => sutunlar().map((k) => k.dizi());
function uzunlukVer(n) { for (const d of tumDiziler()) { const son = d.at(-1) ?? 0; while (d.length < n) d.push(son); d.length = n; } }
let zamanMetni = "", zamanlar = [];
async function veriEkrani() {
  const kunye = [proje.baslangic, proje.adim_saat, proje.fiyat_tl_mwh.length];
  if (zamanMetni !== kunye.join()) { zamanlar = await istek("zamanlar", { baslangic: kunye[0], adim_saat: kunye[1], adet: kunye[2] }); zamanMetni = kunye.join(); }
  const n = zamanlar.length, k = sutunlar(), sayfalar = Math.ceil(n / SAYFA);
  veriSayfasi = Math.min(veriSayfasi, sayfalar - 1);
  const bas = veriSayfasi * SAYFA, govde = h("tbody", {});
  for (let i = bas; i < Math.min(n, bas + SAYFA); i++) govde.append(h("tr", {}, h("td", {}, zamanlar[i]),
    k.map((s, j) => h("td", {}, h("input", { value: sayiYaz(s.dizi()[i]), "data-i": i, "data-j": j, "aria-label": `${s.ad}, ${zamanlar[i]}`, inputmode: "decimal" })))));
  govde.addEventListener("change", (o) => {
    const { i, j } = o.target.dataset, x = sayiOku(o.target.value), kotu = Number.isNaN(x) || (x < 0 && !k[j].eksi);
    o.target.classList.toggle("hatali", kotu);
    o.target.title = kotu ? sayiUyarisi(o.target.value, "Geçerli bir sayı yazın.") : "";
    if (kotu) { hataliAlanlar.set(`${i}-${j}`, `${k[j].ad} (${zamanlar[i]})`); return durumYaz(); }
    hataliAlanlar.delete(`${i}-${j}`);
    degistir(() => { k[j].dizi()[i] = x; }); grafikler();
  });
  govde.addEventListener("keydown", (o) => {
    const yon = { ArrowDown: 1, Enter: 1, ArrowUp: -1 }[o.key];
    if (yon) { o.preventDefault(); govde.querySelector(`[data-i="${+o.target.dataset.i + yon}"][data-j="${o.target.dataset.j}"]`)?.focus(); }
  });
  govde.addEventListener("focusin", (o) => o.target.select?.());
  govde.addEventListener("paste", dene((o) => yapistir(o, k)));
  const grafik = h("div", {});
  const grafikler = () => {
    const eksen = zamanlar.map((z) => z.slice(0, 5) + z.slice(10));
    grafik.replaceChildren(zamanGrafikleri(eksen, [
      { ad: "Fiyat", birim: "TL/MWh", basamak: 0, boy: 130, seriler: [{ ad: "Fiyat", renk: MAVI, veri: proje.fiyat_tl_mwh }] },
      ...proje.santraller.map((s, i) => ({ ad: `${s.ad}: ${topoloji.kollar(proje, i).length ? "ara havzadan gelen su" : "gelen su"} ve can suyu`, birim: "m³/s", boy: 130, seriler: [{ ad: "Gelen", renk: MAVI, veri: s.giris_m3s }, { ad: "Can suyu", renk: TURUNCU, veri: s.can_suyu_m3s }] })),
    ]).el);
  };
  grafikler();
  const sayfa = (d) => () => { veriSayfasi += d; ciz(); };
  const dosya = h("input", { type: "file", accept: ".csv,text/csv", hidden: true, onchange: dene(async () => { if (dosya.files[0]) await csvAl(await dosya.files[0].text()); }) });
  return [
    h("div", { class: "ust" }, h("h1", {}, "Saatlik su ve fiyat"),
      h("button", { class: "sag", onclick: dene(donemSor) }, "Dönemi değiştir"), h("button", { onclick: dene(() => doldur(k)) }, "Sütunu doldur"),
      h("button", { onclick: () => dosya.click() }, "CSV dosyasından al"), dosya, h("button", { onclick: dene(() => verial.ac("saatlik")) }, "Excel'den al")),
    h("p", { class: "not" }, "Excel'den yapıştırmak için sayıları kopyalayın, aşağıda ilk hücreye tıklayıp Ctrl+V'ye basın. Birden çok sütun birlikte yapıştırılabilir."),
    h("div", { class: "kart" }, grafik),
    h("div", { class: "kart" },
      sayfalar > 1 && h("div", { class: "ust", style: "margin-bottom:8px" }, h("button", { disabled: !veriSayfasi, onclick: sayfa(-1) }, "Önceki"), h("span", {}, `${bas + 1}-${Math.min(n, bas + SAYFA)} / ${sayi(n)} adım`), h("button", { disabled: veriSayfasi >= sayfalar - 1, onclick: sayfa(1) }, "Sonraki")),
      h("div", { class: "tablo veri" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Zaman"), k.map((s) => h("th", {}, `${s.ad} (${s.birim})`)))), govde))),
  ];
}
async function yapistir(olay, k) {
  const metin = olay.clipboardData.getData("text/plain").replace(/\r/g, "").replace(/\n$/, "");
  if (!/[\n\t]/.test(metin)) return;
  olay.preventDefault();
  const i0 = +olay.target.dataset.i, j0 = +olay.target.dataset.j, satirlar = metin.split("\n").map((s) => s.split("\t"));
  const degerler = satirlar.map((s, a) => s.map((m, b) => {
    const x = sayiOku(m), sutun = k[j0 + b];
    if (!sutun) throw new Error("Yapıştırılan veri tablodan geniş. Zaman sütununu kopyalamadığınızdan emin olun.");
    if (Number.isNaN(x) || (x < 0 && !sutun.eksi)) throw new Error(`Yapıştırılmadı: ${a + 1}. satır, ${sutun.ad}. ${sayiUyarisi(m, `"${m}" uygun bir sayı değil.`)}`);
    return x;
  }));
  const gereken = i0 + degerler.length, n = proje.fiyat_tl_mwh.length;
  let uzat = false;
  if (gereken > n) {
    const c = await soru("Dönem uzatılsın mı?", `Yapıştırılan veri ${sayi(gereken)} adım istiyor, tabloda ${sayi(n)} adım var. Uzatılırsa öbür sütunlar son değerleriyle devam eder.`,
      [["Vazgeç", null], ["Sığanı yapıştır", "kes"], ["Dönemi uzat", "uzat", true]]);
    if (!c) return;
    uzat = c === "uzat";
  }
  degistir(() => { if (uzat) uzunlukVer(gereken); degerler.forEach((s, a) => s.forEach((x, b) => { const d = k[j0 + b].dizi(); if (i0 + a < d.length) d[i0 + a] = x; })); });
  await ciz(); bildir(`${sayi(degerler.length)} satır yapıştırıldı.`);
}
// Dosyanın dönemi modelden farklıysa dosyada olmayan seriler ancak kullanıcı isterse değişir
async function donemOnayi({ n, adim, baslangic }, alinan) {  // adim ve baslangic bilinmiyorsa modelinki kalır
  const eski = proje.fiyat_tl_mwh.length, oburleri = sutunlar().filter((k) => !alinan.some((d) => d === k.dizi()));
  const yeniAdim = !!adim && Math.abs(adim - proje.adim_saat) > 1e-6, kaydi = !!baslangic && Math.abs(kosular.an(baslangic) - kosular.an(proje.baslangic)) > 1000;
  if (!oburleri.length || (n === eski && !yeniAdim && !kaydi)) return true;
  const tarih = (t) => new Date(kosular.an(t)).toLocaleString("tr-TR", { timeZone: "Europe/Istanbul", dateStyle: "short", timeStyle: "short" });
  return await soru("Dosyanın dönemi modelden farklı", [`Dosyada ${sayi(n)} adım, modelde ${sayi(eski)} adım var. Dosyadan alınmayan seriler: ${oburleri.map((k) => k.ad).join(", ")}.`,
    kaydi && `Başlangıç ${tarih(proje.baslangic)} yerine ${tarih(baslangic)} olur. Alınmayan serilerin sayıları aynı kalır, yalnız yeni tarihlere ait sayılır.`,
    yeniAdim && `Adım ${sayiYaz(proje.adim_saat)} saat yerine ${sayiYaz(adim)} saat olur. Alınmayan serilerdeki her sayı artık bu süreyi anlatır; toplam su ve gelir değişir.`,
    n > eski && `Devam ederseniz bu serilerin eksik ${sayi(n - eski)} adımı son değerleriyle doldurulur. Doldurulan değerler ölçüm değildir.`, n < eski && `Devam ederseniz bu serilerin son ${sayi(eski - n)} adımı silinir.`].filter(Boolean),
    [["Vazgeç", false], ["Dönemi değiştir", true, true]]) === true;
}
const donemNotu = (n, eski) => n === eski ? "" : n > eski ? `; dönem uzatıldı, dosyada olmayan serilerin ${sayi(eski)}. adımdan sonrası son değerle dolduruldu` : "; dönem kısaltıldı";
async function csvAl(metin) {
  const v = await istek("csv", { metin }), n = v.fiyat_tl_mwh.length;
  let hedef = 0;
  if (proje.santraller.length > 1) {
    hedef = await soru("Hangi santralin verisi?", ["Dosyadaki fiyat ve dönem bütün proje için kullanılır.", (kapat) => h("div", { class: "liste" }, proje.santraller.map((s, i) => h("button", { onclick: () => kapat(i) }, s.ad)))], [["Vazgeç", null]]);
    if (hedef === null) return;
  }
  const eski = proje.fiyat_tl_mwh.length, hs = proje.santraller[hedef];
  if (!await donemOnayi({ n, adim: v.adim_saat, baslangic: v.baslangic }, [proje.fiyat_tl_mwh, hs.giris_m3s, hs.can_suyu_m3s])) return;
  degistir(() => {
    if (n !== eski) uzunlukVer(n);
    Object.assign(proje, { baslangic: v.baslangic, adim_saat: v.adim_saat, fiyat_tl_mwh: v.fiyat_tl_mwh });
    Object.assign(proje.santraller[hedef], { giris_m3s: v.giris_m3s, can_suyu_m3s: v.can_suyu_m3s });
    if (proje.tesisler?.[hedef]) delete proje.tesisler[hedef].seri_izi;  // artık dosyanın serisi; aylık akıştan yeniden yazılmaz
    kaynakYaz("fiyat", "girdi", "CSV dosyası"); kaynakYaz("su", "girdi", `CSV dosyası${proje.santraller.length > 1 ? ` (${proje.santraller[hedef].ad})${donemNotu(n, eski)}` : ""}`);
  });
  veriSayfasi = 0; await ciz();
  bildir(`${sayi(n)} adım okundu.` + (n !== eski && proje.santraller.length > 1 ? " Dönem değişti; öbür santrallerin verisi buna göre kesildi veya son değerle uzatıldı, kontrol edin." : ""), n !== eski && proje.santraller.length > 1);
}
// Excel'den gelen saatlik sütunlar; yalnız degistir() içinde çağrılır
function dosyaSerisiYaz({ fiyat, giris, can, adim, baslangic }) {
  const n = (fiyat ?? giris ?? can).length, eski = proje.fiyat_tl_mwh.length;
  if (n !== eski) uzunlukVer(n);
  if (adim) Object.assign(proje, { adim_saat: adim, baslangic: `${baslangic}+03:00` });
  if (fiyat) { proje.fiyat_tl_mwh = fiyat; kaynakYaz("fiyat", "girdi", "Excel dosyası"); }
  if (giris) proje.santraller[secili].giris_m3s = giris;
  if (can) proje.santraller[secili].can_suyu_m3s = can;
  if (giris || can) { if (proje.tesisler?.[secili]) delete proje.tesisler[secili].seri_izi; kaynakYaz("su", "girdi", `Excel dosyası${proje.santraller.length > 1 ? ` (${proje.santraller[secili].ad})` : ""}${donemNotu(n, eski)}`); }
  veriSayfasi = 0;
}
async function donemSor() {
  const tarih = h("input", { type: "datetime-local", value: proje.baslangic.slice(0, 16), id: "d-bas" });
  const adim = h("select", { id: "d-adim" }, [[0.25, "15 dakika"], [0.5, "30 dakika"], [1, "1 saat"], [2, "2 saat"], [3, "3 saat"], [4, "4 saat"], [6, "6 saat"], [12, "12 saat"], [24, "1 gün"]].map(([v, a]) => h("option", { value: v, selected: v === proje.adim_saat }, a)));
  const adet = h("input", { id: "d-adet", inputmode: "numeric", value: proje.fiyat_tl_mwh.length });
  const satir = (ad, el) => h("div", { class: "alan genis" }, h("label", { for: el.id }, ad), el);
  const c = await soru("Dönemi değiştir", [satir("Başlangıç", tarih), satir("Adım süresi", adim), satir("Adım sayısı", adet), h("p", { class: "not" }, "Dönem uzarsa her sütun son değeriyle devam eder, kısalırsa sondan kesilir. Adım süresi değişince sayılar aynı kalır, yalnız zamanları değişir.")],
    [["Vazgeç", null], ["Uygula", () => ({ b: tarih.value, a: Number(adim.value), n: Number(adet.value.replace(/[.\s]/g, "")) }), true]]);
  if (!c) return;
  if (!c.b || !Number.isInteger(c.n) || c.n < 1 || c.n > 40000) throw new Error("Dönem değişmedi: başlangıç tarihi ve 1 ile 40.000 arasında bir adım sayısı yazın.");
  degistir(() => { proje.baslangic = c.b.slice(0, 16) + "+03:00"; proje.adim_saat = c.a; uzunlukVer(c.n); });
  await ciz();
}
async function doldur(k) {
  const sutun = h("select", { id: "s-sutun" }, k.map((s, j) => h("option", { value: j }, s.ad))), deger = h("input", { id: "s-deger", inputmode: "decimal" });
  const c = await soru("Sütunu tek değerle doldur", [h("div", { class: "alan genis" }, h("label", { for: "s-sutun" }, "Sütun"), sutun), h("div", { class: "alan genis" }, h("label", { for: "s-deger" }, "Değer"), deger)],
    [["Vazgeç", null], ["Doldur", () => ({ j: +sutun.value, x: sayiOku(deger.value), metin: deger.value }), true]]);
  if (!c) return;
  if (Number.isNaN(c.x) || (c.x < 0 && !k[c.j].eksi)) throw new Error("Sütun değişmedi. " + sayiUyarisi(c.metin, "Geçerli bir sayı yazın."));
  degistir(() => k[c.j].dizi().fill(c.x)); await ciz();
}

// kaynak: serinin bir bölümü tahminse türü ve dağılımı; künyede ve raporda yazar
async function fiyatiKullan(baslangic, fiyat, ad, kaynak) {
  const n = proje.fiyat_tl_mwh.length;
  if (proje.adim_saat !== 1 && !await soru("Model saatlik olsun mu?", `Fiyatlar saatlik, model ise ${sayiYaz(proje.adim_saat)} saatlik adımlarla kurulu. Devam ederseniz adım 1 saat olur; su verisindeki sayılar aynı kalır, yalnız zamanları değişir.`, [["Vazgeç", false], ["Saatlik yap", true, true]])) return;
  degistir(() => { proje.adim_saat = 1; uzunlukVer(fiyat.length); proje.baslangic = baslangic.slice(0, 10) + "T00:00+03:00"; proje.fiyat_tl_mwh = [...fiyat]; kaynakYaz("fiyat", proje.ptf?.sentetik ? "sentetik" : kaynak?.tur ?? (ad === "Tahmin" ? "tahmin" : "girdi"), kaynak?.ad ?? (ad === "Tahmin" ? "PTF tahmini" : `Yüklenen PTF geçmişi: ${ad.toLocaleLowerCase("tr")}`)); });
  gorunum = "veri"; veriSayfasi = 0; await ciz();
  bildir(`${ad} modele yazıldı: ${sayi(fiyat.length)} saat.` + (fiyat.length > n ? " Su serileri son değerleriyle uzatıldı, kontrol edin." : fiyat.length < n ? " Su serileri bu döneme göre kısaldı." : ""));
}
// ---- Simülasyon ----
const hatalar = new Map();  // çözülemeyen senaryo: {model, metin}. Eski sonucun yerine geçmez, yanında gösterilir
const cozumHatasi = (s) => { const x = hatalar.get(s.id); return x && x.model === senaryoMetni(s) ? x.metin : null; };
class Durduruldu extends Error { constructor() { super("Hesap durduruldu. Önceki sonuçlar değişmedi."); this.durduruldu = true; } }
const surenler = new Map();  // süren hesaplar: kimlik -> {ad, basla, durdur, biten, toplam}
const durdur = () => surenler.forEach((x) => x.durdur());
let ilerleme = null;  // toplu çözüm: {toplam, biten, simdi}
// s: hesabın ait olduğu senaryo. hal: kuyrukta bekleyen işin, modeliyle aynı anda alınmış girdi kopyası ve senaryo adı
async function motorda(islem, veri, s = senaryo.etkin(), hal = null) {
  const is = crypto.randomUUID();
  let kes;
  const kesildi = new Promise((_, r) => { kes = r; });
  surenler.set(is, { ad: UZUN[islem], basla: Date.now(), durdur: () => { istek("iptal", { is }).catch(() => {}); kes(new Durduruldu()); } }); surenCiz();
  const hedef = projeNo, basla = performance.now(), izle = kosular.izlenir(islem), girdi = izle && (hal?.girdi ?? girdiHali(s.girdi ?? proje)), kim = izle && kosular.kimlik(islem, veri, hal?.ad ?? s.ad);
  try {
    const sonuc = await Promise.race([gonder(islem, { ...veri, is }), kesildi]);
    if (hedef === projeNo && izle) { kosular.ekle(islem, veri, sonuc, (performance.now() - basla) / 1000, girdi, kim); degisti(); }
    return sonuc;
  } finally { surenler.delete(is); surenCiz(); }
}
let surenSayac = null;
function surenCiz() {
  const kutu = $("#ilerleme"), cubuk = $("#ilerleme progress"), var_ = surenler.size > 0 || !!ilerleme;
  kutu.hidden = !var_; $("#durdur").hidden = !var_ && !hesapliyor; komutlar.aracCiz();
  if (!var_) { clearInterval(surenSayac); surenSayac = null; return; }
  surenSayac ??= setInterval(() => {
    surenCiz();
    for (const [is, x] of surenler) if ([UZUN.tasarim, UZUN.fiyat_riski, UZUN.bakim].includes(x.ad)) gonder("is_durumu", { is }).then((d) => Object.assign(x, d), () => {});
  }, 1000);
  const x = [...surenler.values()].at(-1), { biten, toplam } = ilerleme ?? x;
  if (toplam) { cubuk.max = toplam; cubuk.value = biten; } else cubuk.removeAttribute("value");
  $("#ilerleme span").textContent = [x?.ad, toplam && `${biten} / ${toplam}`, x && `${Math.round((Date.now() - x.basla) / 1000)} sn`].filter(Boolean).join(", ");
}
const cozumGirdisi = (s) => { const p = s.girdi ?? proje; return { model: senaryoModeli(s), kaynaklar: seriKaynaklari(p), ekonomi: JSON.parse(JSON.stringify(p.ekonomi ?? null)), hal: { girdi: girdiHali(p), ad: s.ad } }; };
const simulasyon = ({ model, kaynaklar, ekonomi, hal }, s) => motorda("calistir", { proje: { ...model, ekonomi }, kaynaklar }, s, hal);
function calismaEkle(s, model, sonuc) {
  const no = Math.max(0, ...proje.calismalar.map((c) => c.id)) + 1, c = { id: no, ad: `Simülasyon ${no}`, zaman: new Date().toISOString(), senaryo: s.id, model, sonuc };
  senaryo.dondur(model); senaryo.dondur(sonuc);
  proje.calismalar.push(c);
  return c;
}
const guncelSonuc = (s) => proje.calismalar.findLast((c) => c.senaryo === s.id && guncelMi(c));
// Planı değiştirmeyen ama kayıtta duran girdiler: ekonomi ve serilerin kaynağı. Değişmişse yeni kayıt gerekir.
function planDisiFark(c) {
  const p = senaryo.bul(c.senaryo).girdi ?? proje, farkli = (x, y) => JSON.stringify(x ?? null) !== JSON.stringify(y ?? null);
  return [farkli(c.sonuc.ekonomi?.girdi, p.ekonomi) && "ekonomi girdileri", farkli(c.sonuc.kunye?.kaynaklar, seriKaynaklari(p)) && "veri kaynağı"].filter(Boolean);
}
const tamGuncel = (s) => proje.calismalar.findLast((c) => c.senaryo === s.id && guncelMi(c) && !planDisiFark(c).length);
function hesapBasladi(var_) { hesapliyor = var_; $("#calistir").disabled = var_ || hataliAlanlar.size > 0; surenCiz(); }
async function calistir() {
  if (hesapliyor || hataliAlanlar.size) return;
  if (proje.taslak) return git("genel")();
  const s = senaryo.etkin(), ayni = tamGuncel(s);
  if (ayni) { calisma = ayni.id; gorunum = "sonuc"; await ciz(); return bildir(`Bu modelin simülasyonu yapılmış: ${ayni.ad}`); }
  const basla = Date.now(), girdi = cozumGirdisi(s), { model } = girdi, hedef = projeNo;
  hatalar.delete(s.id); hesapBasladi(true); kabuk.panelCiz();
  const say = setInterval(() => durumMetni(`Simülasyon sürüyor, ${Math.round((Date.now() - basla) / 1000)} saniye oldu`), 1000);
  bildir("Simülasyon sürüyor");
  try {
    const sonuc = await simulasyon(girdi, s);
    if (hedef !== projeNo || !proje.senaryolar.includes(s)) return;  // hesap sürerken başka proje açılmış veya senaryo silinmiş
    const c = calismaEkle(s, model, sonuc);
    hesapBasladi(false);
    if (proje.senaryo === s.id) { kiyas = null; calisma = c.id; saat = enKazancli(sonuc); gorunum = "sonuc"; }
    await ciz(); $("main").scrollTop = 0; degisti();
    bildir(`${s.ad}: simülasyon ${sayi(sonuc.sure_s, 1)} saniyede bitti.`);
  } catch (e) {
    hesapBasladi(false);
    if (e instanceof Durduruldu) { agac(); return bildir(e.message); }
    if (hedef === projeNo) hatalar.set(s.id, { model: modelMetni(model), metin: e.message });
    agac(); bildir(e.message, true);
    await soru("Plan yapılamadı", e.message, [["Tamam", null, true]]);
  } finally { clearInterval(say); hesapBasladi(false); }
}
// Tarama denemeleri: her biri bitince sonuc(sıra, değer, hata) çağrılır. Durdurulursa true döner.
async function denemeler(liste, sonuc) {
  if (hesapliyor || hataliAlanlar.size) throw new Error("Önce süren hesabın bitmesini bekleyin veya kırmızı kutuları düzeltin.");
  const hedef = yerNo(); let durdu = false;
  hesapBasladi(true); ilerleme = { toplam: liste.length, biten: 0, simdi: null }; await ciz();
  for (const [i, veri] of liste.entries()) {
    try { sonuc(i, await motorda("deneme", veri), null); } catch (e) { if (e instanceof Durduruldu) { durdu = true; break; } sonuc(i, null, { metin: e.message, tur: e.tur ?? "teknik" }); }
    ilerleme.biten++;
    const cubuk = $("#tr-ilerleme"); if (cubuk) { cubuk.value = ilerleme.biten; cubuk.nextSibling.textContent = `${ilerleme.biten} / ${liste.length} bitti`; }
    if (hedef !== yerNo()) { durdu = true; break; }  // başka proje veya senaryo açıldı
  }
  const biten = ilerleme.biten; ilerleme = null; hesapBasladi(false); kabuk.panelCiz();
  bildir(durdu ? `Hesap durduruldu, ${biten} / ${liste.length} deneme bitmişti.` : `${biten} deneme bitti.`);
  return durdu;
}
// Seçilen senaryoları sırayla çözer. Girdiler başta alınır; biri çözülemezse öbürleri sürer.
async function topluCoz(liste) {
  if (hesapliyor || hataliAlanlar.size) return;
  const isler = liste.filter((s) => !tamGuncel(s)).map((s) => [s, cozumGirdisi(s)]), hedef = projeNo;
  if (!isler.length) {  // girdi eski hâline dönmüşse gösterilen eski kayıttan güncel olana geçilir
    if (calisma !== null && eskilik(seciliCalisma())) { calisma = senaryo.gosterilen()?.id ?? null; await ciz(); }
    return bildir("Seçilen senaryoların sonuçları güncel.");
  }
  let hatali = 0, durdu = null;
  hesapBasladi(true); ilerleme = { toplam: isler.length, biten: 0, simdi: null };
  for (const [s, girdi] of isler) {
    const { model } = girdi;
    ilerleme.simdi = s.id; hatalar.delete(s.id);
    bildir(`${ilerleme.biten + 1} / ${isler.length}: ${s.ad} çözülüyor`); if (gorunum === "senaryolar") await ciz();
    try { const sonuc = await simulasyon(girdi, s); if (hedef === projeNo && proje.senaryolar.includes(s)) calismaEkle(s, model, sonuc); }
    catch (e) { if (e instanceof Durduruldu) { durdu = e; break; } hatali++; if (hedef === projeNo) hatalar.set(s.id, { model: modelMetni(model), metin: e.message }); }
    if (hedef !== projeNo) break;
    ilerleme.biten++;
  }
  const biten = ilerleme.biten; ilerleme = null; hesapBasladi(false);
  if (hedef !== projeNo) return;
  calisma = senaryo.gosterilen()?.id ?? null; kiyas = null;
  degisti(); await ciz();
  bildir(durdu ? `${durdu.message} ${biten} / ${isler.length} senaryo çözülmüştü.` : `${isler.length - hatali} senaryo çözüldü.${hatali ? ` ${hatali} senaryo çözülemedi, nedeni tabloda.` : ""}`, hatali > 0);
}
const enKazancli = (r) => { let en = 0, t = 0; r.zaman.forEach((_, i) => { const g = r.santraller.reduce((a, s) => a + s.gelir[i], 0); if (g > en) { en = g; t = i; } }); return t; };

// ---- Sonuç ekranı ----
const olcu = (ad, deger, birim) => h("div", {}, h("span", {}, ad), h("b", {}, deger), " " + birim);
function sonucEkrani() {
  const c = seciliCalisma();
  if (!c) return [h("h1", {}, "Sonuç yok"), h("p", {}, "Önce Çalıştır düğmesine basın.")];
  const r = c.sonuc, o = r.ozet, cok = r.santraller.length > 1, k = proje.calismalar.find((x) => x.id === kiyas);
  const cumleler = [];
  if (r.duz.ihlal) cumleler.push(`Suyu bekletmeden türbinlemek bu modelde sınırlara uymuyor (${r.duz.ihlal}).`);
  else cumleler.push(`Suyu bekletmeden türbinlemeye göre ${birimli(o.gelir_tl - r.duz.gelir_tl, "TL")} fazla${r.duz.gelir_tl > 0 ? ` (%${sayi(100 * (o.gelir_tl / r.duz.gelir_tl - 1), 1)})` : ""}.`);
  if (cok) cumleler.push(r.ayri_gelir_tl === null ? "Santraller ayrı ayrı planlansaydı alttaki kendi sınırlarına uyamazdı." : `Santralleri ayrı ayrı planlamaya göre ${birimli(Math.max(0, o.gelir_tl - r.ayri_gelir_tl), "TL")} fazla.`);
  if (r.ust_sinir_tl) cumleler.push(`Bu kurallarla en iyi plandan en çok %${sayi(100 * (r.ust_sinir_tl - o.gelir_tl) / Math.max(1, Math.abs(r.ust_sinir_tl)), 2)} uzakta.`);
  if (r.sabit_dusu_plani_tl != null && o.gelir_tl - r.sabit_dusu_plani_tl > 0.0005 * Math.abs(o.gelir_tl)) cumleler.push(`Göl seviyesini hesaba katmak ${birimli(o.gelir_tl - r.sabit_dusu_plani_tl, "TL")} kazandırdı.`);
  const uniteli = r.santraller.some((s) => s.unite);
  const ad = h("input", { value: c.ad, "aria-label": "Çalışma adı", maxlength: 60, style: "font-size:21px;font-weight:600;border:1px solid transparent;background:none;padding:2px 4px;margin-left:-5px;border-radius:4px;width:340px" });
  ad.addEventListener("change", () => { c.ad = ad.value.trim() || c.ad; degisti(); agac(); });
  const kayitlar = senaryo.sonuclari(), kayitSec = h("select", { "aria-label": "Gösterilen simülasyon", onchange: () => calismaSec(+kayitSec.value) }, kayitlar.toReversed().map((x) => h("option", { value: x.id, selected: x === c }, x.ad + (guncelMi(x) ? "" : " (eski)"))));
  const secenek = h("select", { "aria-label": "Karşılaştırılacak çalışma", onchange: () => { kiyas = Number(secenek.value) || null; ciz(); } },
    h("option", { value: "" }, "Yalnız bu çalışma"), proje.calismalar.filter((x) => x !== c).map((x) => h("option", { value: x.id, selected: x.id === kiyas }, `${senaryo.sonucAdi(x)} ile üst üste çiz`)));

  const kesitDurumu = () => {  // tek santralde ayrıntılı kesit, kaskatta akarsu şeması
    const x = r.santraller[0], q = x.turbin[saat] / c.model.santraller[0].santral.turbin_maks_m3s;
    return ekranlar.kesitVerisi(0, { seviye_m: ekranlar.seviye(0, x.hacim[saat]), debi: q, savak: x.savak[saat] > 1e-6, yazi: [`${birimli(x.guc[saat], "MW", 1)}`, `${birimli(x.hacim[saat], "hm³", 2)}`] });
  };
  const anlik = !cok && proje.santraller.length === 1 ? (() => { const k2 = kesit(kesitDurumu()); return { el: k2.el, guncelle: () => k2.guncelle(kesitDurumu()) }; })() : topoloji.kollu(c.model) ? ag.agSemasi(c.model, (i) => durum(i)) : sema(r.santraller.map((s) => s.ad), (i) => durum(i));
  function durum(i) {
    const s = r.santraller[i], qmaks = c.model.santraller[i].santral.turbin_maks_m3s;
    return { doluluk: (s.hacim[saat]) / (s.maks_hacim || 1), debi: s.turbin[saat] / qmaks, savak: s.savak[saat],
      yazilar: [`${birimli(s.guc[saat], "MW", 1)}`, `${birimli(s.hacim[saat], "hm³", 2)}`] };
  }
  const zaman = h("b", {}), kontrol = h("div", {}), nedenKutu = h("div", { class: "neden" });
  const surgu = h("input", { type: "range", min: 0, max: r.zaman.length - 1, "aria-label": "Zaman", oninput: () => { sec(+surgu.value); grafik.imlec(saat); } });
  const cift = (i, alan) => {
    const seriler = [{ ad: c.ad, renk: MAVI, veri: r.santraller[i][alan], ...(alan === "hacim" ? { ilk: r.santraller[i].ilk_hacim } : {}) }];
    const d = k?.sonuc.santraller[i];
    if (d && k.sonuc.zaman.length === r.zaman.length) seriler.push({ ad: k.ad, renk: TURUNCU, veri: d[alan], ...(alan === "hacim" ? { ilk: d.ilk_hacim } : {}) });
    return seriler;
  };
  const grafik = zamanGrafikleri(r.zaman, [
    { ad: "Fiyat", birim: "TL/MWh", basamak: 0, boy: 125, seriler: [{ ad: "Fiyat", renk: KOYU, veri: r.fiyat }] },
    ...r.santraller.flatMap((s, i) => [
      { ad: cok ? `${s.ad}: güç` : "Güç", birim: "MW", seriler: cift(i, "guc") },
      { ad: cok ? `${s.ad}: rezervuar hacmi` : "Rezervuar hacmi", birim: "hm³", basamak: 3, sinirlar: [["en az", s.min_hacim], ["en çok", s.maks_hacim]], seriler: cift(i, "hacim") },
      ...(s.dusu && Math.max(...s.dusu) - Math.min(...s.dusu) > 0.01 ? [{ ad: cok ? `${s.ad}: düşü` : "Düşü", birim: "m", basamak: 1, boy: 100, sinirlar: [], seriler: cift(i, "dusu").filter((d) => d.veri) }] : []),
      ...(s.unite ? [{ ad: cok ? `${s.ad}: çalışan ünite` : "Çalışan ünite", birim: "adet", basamak: 0, boy: 90, seriler: cift(i, "unite").filter((d) => d.veri) }] : []),
      ...(s.savak.some((x) => x > 1e-6) ? [{ ad: cok ? `${s.ad}: savak` : "Savak", birim: "m³/s", boy: 110, seriler: cift(i, "savak") }] : []),
    ]),
  ], { secili: saat, secim: (i) => { surgu.value = i; sec(i); } });
  function sec(i) {
    saat = i; anlik.guncelle(durum); formul.saatSec(r, i);
    zaman.textContent = `${r.zaman[i]}, fiyat ${birimli(r.fiyat[i], "TL/MWh")}`;
    kontrol.replaceChildren(...r.santraller.map((s, j) => elleKontrol(c, s, j, i)));
    nedenKutu.replaceChildren(...r.santraller.flatMap((s, j) => { const m = c.model.santraller[j].santral; return [cok && h("b", {}, s.ad), ...neden({ saat: i, fiyat: r.fiyat, santral: s, qmaks: m.turbin_maks_m3s, enAzCalisma: m.makine ? (m.makine.en_az_calisma_saat ?? 3) / c.model.adim_saat : 0, ad: (k) => r.zaman[k] })].filter(Boolean); }));
  }
  saat = Math.min(saat, r.zaman.length - 1); surgu.value = saat; sec(saat);
  return [
    h("div", { class: "ust" }, ad, h("div", { class: "sag ust" }, kayitlar.length > 1 && kayitSec, proje.calismalar.length > 1 && secenek,
      eskilik(c) === "model" && h("button", { onclick: () => { degistir(() => Object.assign(proje, JSON.parse(JSON.stringify(c.model)))); secili = 0; gorunum = "genel"; ciz(); } }, "Bu çalışmanın modeline dön"),
      h("button", { class: "sade", onclick: async () => { if (await soru("Çalışma silinsin mi?", `${c.ad} sonucu projeden çıkar. Bu işlem geri alınamaz, ama aynı model yeniden hesaplanabilir.`, [["Vazgeç", false], ["Çalışmayı sil", true, true]])) { proje.calismalar = proje.calismalar.filter((x) => x !== c); calisma = senaryo.sonuclari().at(-1)?.id ?? null; kiyas = null; gorunum = calisma ? "sonuc" : "genel"; ciz(); degisti(); } } }, "Sil"))),
    h("div", { class: "olculer" }, olcu("Gelir", ...birimIkili(o.gelir_tl, "TL")), olcu("Enerji", sayi(o.enerji_mwh, 1), "MWh"), olcu("Savaklanan su", ...birimIkili(o.savak_hm3, "hm³", 3)),
      cok ? olcu("Sonda yoldaki su", ...birimIkili(o.yolda_son_hm3, "hm³", 3)) : olcu("Son hacim", ...birimIkili(r.santraller[0].ozet.son_hacim_hm3, "hm³", 3)),
      uniteli && olcu("Ünite açma", sayi(o.start_sayisi), "kez"), o.start_gideri_tl > 0 && olcu("Start gideri", ...birimIkili(o.start_gideri_tl, "TL"))),
    h("p", {}, cumleler.join(" ")),
    h("div", { class: "kart" }, h("div", { class: "ust" }, zaman), anlik.el, surgu),
    h("div", { class: "kart" }, grafik.el, nedenKutu),
    k && k.sonuc.zaman.length !== r.zaman.length && h("p", { class: "bilgi" }, `${k.ad} farklı uzunlukta olduğu için üst üste çizilemedi.`),
    h("section", { class: "kart" }, h("h2", {}, "Seçili saati elle kontrol edin"), kontrol),
    cok && santralTablosu(r),
    h("p", { class: "not" }, "Fiyatın önceden bilindiği varsayılır, bu yüzden gelir bir üst sınırdır. " + (r.santraller.some((s) => s.dusu) ? "Düşü her saat göl seviyesine göre hesaplanır." : "Düşü sabittir.") + (uniteli ? " Gelir, start gideri düşülmüş gelirdir." : "") + " Araştırma ve eğitim içindir."),
  ];
}
function elleKontrol(c, s, j, i) {
  const m = c.model.santraller[j], dt = c.model.adim_saat, q = s.turbin[i], onceki = i ? s.hacim[i - 1] : s.ilk_hacim;
  const dusu = s.dusu?.[i] ?? m.santral.net_dusu_m, verim = s.verim?.[i] ?? m.santral.verim * (1 - (m.santral.iletim_kaybi_orani ?? 0));
  const start = s.unite_debi ? uniteler.gider(m.santral.makine, s, i) : s.unite ? Math.max(0, s.unite[i] - (i ? s.unite[i - 1] : m.santral.makine.bastaki_unite ?? 0)) * (m.santral.makine.start_gideri_tl ?? 0) : 0;
  const giren = s.giris[i] + s.ustten[i], can = m.santral.can_suyu_yolu === "turbin" ? 0 : m.can_suyu_m3s[i];
  // Formül ana birimlerle yazılır ki elle yapılınca tutsun; seçili birim sonda ayrı eşitliktir
  const son = (x, birim, b) => `${sayi(x, b)} ${birim}${birimi(birim) === birim ? "" : ` (${birimli(x, birim, b)})`}`;
  return h("div", { style: "margin-bottom:10px" }, h("b", {}, s.ad),
    h("div", {}, `Güç: 9,81 × ${sayi(q, 2)} × ${s.dusu ? sayi(dusu, 2) : sayiYaz(dusu)} × ${s.unite ? sayi(verim, 4) : sayiYaz(+verim.toPrecision(6))} / 1000 = ${son(s.guc[i], "MW", 2)}${s.unite ? `, ${s.unite[i]} ünite` : ""}`),
    h("div", {}, `Gelir: ${sayi(s.guc[i], 2)} MW × ${sayiYaz(dt)} saat × ${sayi(c.sonuc.fiyat[i], 2)} TL/MWh${start ? ` − ${sayi(start)} TL ${s.unite_debi ? "açma ve durdurma" : "start"} gideri` : ""} = ${son(s.gelir[i], "TL", 0)}`),
    h("div", {}, `Hacim: ${sayi(onceki, 4)} + 0,0036 × ${sayiYaz(dt)} × (${sayi(giren, 2)} − ${sayi(q, 2)} − ${sayi(s.savak[i], 2)}${can ? ` − ${sayi(can, 2)}` : ""}) = ${son(s.hacim[i], "hm³", 4)}`), uniteler.saatTablosu(s, i));
}
const santralTablosu = (r) => h("section", { class: "kart" }, h("h2", {}, "Santrallere göre"), h("div", { class: "tablo" }, h("table", {},
  h("thead", {}, h("tr", {}, ["Santral", "Gelir TL", "Enerji MWh", "Savak hm³", "Son hacim hm³"].map((b) => h("th", {}, basligi(b))))),
  h("tbody", {}, r.santraller.map((s) => h("tr", {}, h("td", {}, s.ad), h("td", {}, olcuDeger(s.ozet.gelir_tl, "TL")), h("td", {}, sayi(s.ozet.enerji_mwh, 1)), h("td", {}, olcuDeger(s.ozet.savak_hm3, "hm³", 3)), h("td", {}, olcuDeger(s.ozet.son_hacim_hm3, "hm³", 3))))))));

// ---- Ekonomi ekranı ----
function ekonomiEkrani() {
  const c = guncelMi(seciliCalisma()) ? seciliCalisma() : guncelSonuc(senaryo.etkin()) ?? seciliCalisma();
  if (!proje.ekonomi) return [h("h1", {}, "Ayrıntılı ekonomi"), h("p", {}, "Yatırım, gider ve vergi girdilerinden NPV, IRR, LCOE ve geri ödeme süresini hesaplar."),
    h("button", { class: "ana", onclick: async () => {
      const mw = proje.santraller.reduce((a, s) => a + ekranlar.guc(s), 0), yil = proje.fiyat_tl_mwh.length * proje.adim_saat >= 8760;
      degistir(() => { proje.ekonomi = { yatirim_tl: [Math.round(mw * 40) * MN + (proje.harita?.baglanti_tl ?? 0)], omur_yil: 40, iskonto_orani: 0.08, sabit_gider_tl_yil: Math.round(mw) * MN, vergi_orani: 0.25, gelir_gerceklesme_orani: 0.85, ...(yil ? {} : { yila_olcekle: false }) }; });
      await ciz(); bildir("Başlangıç değerleri uydurmadır, kendi değerlerinizi yazın.");
    } }, "Ekonomik analiz ekle")];
  const e = proje.ekonomi, sonuc = h("div", {});
  let sayac, sira = 0;
  const hesapla = async () => {
    const no = ++sira;
    if (!c) return sonuc.replaceChildren(h("p", { class: "bilgi" }, "Gelir için önce Çalıştır düğmesine basın."));
    try { const r = await istek("ekonomi", { proje: { ...c.model, ad: proje.ad, ekonomi: e } }); if (no === sira) sonuc.replaceChildren(...ekonomiSonucu(r, c)); }
    catch (x) { if (no === sira) sonuc.replaceChildren(h("p", { class: "bilgi hata" }, x.message)); }
  };
  const alan = (k, ek) => sayiAlani({ alt: 0, ...ek, deger: e[k], yaz: (x) => { if (x === null) delete e[k]; else e[k] = x; clearTimeout(sayac); sayac = setTimeout(hesapla, 200); } });
  const yatirim = [0, 1, 2].map((i) => sayiAlani({ ad: `Yatırım, ${i}. yıl`, birim: "mn TL", carpan: MN, alt: 0, bos: i > 0, deger: e.yatirim_tl[i],
    yaz: (x) => { const d = [0, 1, 2].map((j) => j === i ? x ?? 0 : e.yatirim_tl[j] ?? 0); while (d.length > 1 && !d.at(-1)) d.pop(); e.yatirim_tl = e.yatirim_tl.length > 3 ? [...d, ...e.yatirim_tl.slice(3)] : d; hesapla(); } }));
  const yen = e.yenileme_tl?.[0] ?? [null, null], yenYaz = (i) => (x) => { yen[i] = x; if (yen[0] && yen[1]) e.yenileme_tl = [[yen[0], yen[1]], ...(e.yenileme_tl ?? []).slice(1)]; else if ((e.yenileme_tl?.length ?? 0) <= 1) delete e.yenileme_tl; hesapla(); };
  const kisaDonem = (c?.model.fiyat_tl_mwh.length ?? proje.fiyat_tl_mwh.length) * (c?.model.adim_saat ?? proje.adim_saat) < 8760;
  const olcekle = h("input", { type: "checkbox", checked: e.yila_olcekle === true, onchange: () => { degistir(() => { e.yila_olcekle = olcekle.checked; }); hesapla(); } });
  hesapla();
  return [h("h1", {}, "Ayrıntılı ekonomi"),
    h("p", { class: "not" }, "Tutarlar bugünün parasıyla ve enflasyonsuz yazılır; iskonto oranı da reeldir."),
    c && !guncelMi(c) && h("p", { class: "bilgi" }, `Model ${c.ad} sonucundan sonra değişti. Aşağıdaki gelir hâlâ ${c.ad} sonucundan geliyor; yenilemek için Çalıştır düğmesine basın.`),
    h("div", { style: "display:flex;flex-wrap:wrap;gap:14px;align-items:flex-start" },
      h("section", { class: "kart", style: "flex:1 1 330px;max-width:430px" }, h("h2", {}, "Girdiler"), ...yatirim,
        alan("omur_yil", { ad: "İşletme süresi", birim: "yıl", alt: 1, ust: 200, tam: true }), alan("iskonto_orani", { ad: "Reel iskonto oranı", birim: "%", carpan: 0.01, ust: 100 }),
        alan("gelir_gerceklesme_orani", { ad: "Gelir gerçekleşme oranı", birim: "%", carpan: 0.01, alt: 1, ust: 100, ipucu: "Plan fiyatı önceden bilir. Gerçekte bu gelirin ne kadarına ulaşılacağı sizin varsayımınızdır." }),
        alan("sabit_gider_tl_yil", { ad: "Yıllık sabit gider", birim: "mn TL", carpan: MN }), alan("degisken_gider_tl_mwh", { ad: "Değişken gider", birim: "TL/MWh", bos: true }),
        alan("vergi_orani", { ad: "Vergi oranı", birim: "%", carpan: 0.01, ust: 99, bos: true }), alan("amortisman_yil", { ad: "Amortisman süresi", birim: "yıl", alt: 1, tam: true, bos: true }), alan("hurda_tl", { ad: "Hurda değeri", birim: "mn TL", carpan: MN, bos: true }),
        sayiAlani({ ad: "Yenileme yılı", birim: "yıl", alt: 1, tam: true, bos: true, deger: yen[0], yaz: yenYaz(0) }), sayiAlani({ ad: "Yenileme tutarı", birim: "mn TL", carpan: MN, alt: 0, bos: true, deger: yen[1], yaz: yenYaz(1) }),
        kisaDonem && h("label", { class: "kutu" }, olcekle, h("span", {}, "Bir yıldan kısa dönemin sonucunu bir yıla oranla. Mevsimleri temsil etmeyebilir."))),
      h("div", { style: "flex:3 1 480px;min-width:0" }, sonuc))];
}
function ekonomiSonucu(r, c) {
  const a = r.ana, yil = (x) => x === null ? "ödemiyor" : sayi(x, 1), duz = r.duz_npv_tl;
  let toplam = 0;
  const seri = a.net_tl.map((x) => (toplam += x) / MN);
  return [
    h("section", { class: "kart" }, h("h2", {}, a.npv_tl > 0 ? "Proje bu girdilerle değer yaratıyor" : "Proje bu girdilerle değer yaratmıyor"),
      h("div", { class: "olculer" }, olcu("NPV", ...birimIkili(a.npv_tl / MN, "milyon TL", 1)), olcu("IRR", a.irr === null ? "yok" : "%" + sayi(100 * a.irr, 1), ""), olcu("LCOE", a.lcoe_tl_mwh === null ? "yok" : birimli(a.lcoe_tl_mwh, "TL/MWh")), olcu("Geri ödeme", yil(a.geri_odeme_yil), a.geri_odeme_yil === null ? "" : "yıl")),
      h("p", { class: "not" }, `Gelir ${c.ad} sonucundan: yılda ${sayi(r.yillik_enerji_mwh / 1000, 1)} GWh, ortalama ${birimli(r.ortalama_fiyat_tl_mwh, "TL/MWh")}. ` + (duz === null ? "" : `Suyu bekletmeden işletmede NPV ${birimli(duz / MN, "milyon TL", 1)}.`)),
      [...r.notlar, a.irr_notu].filter(Boolean).map((n) => h("p", { class: "not" }, n))),
    h("section", { class: "kart" }, h("h2", {}, `Birikimli nakit akışı, ${birimi("milyon TL")}`), birikim(seri)),
    h("section", { class: "kart" }, h("h2", {}, "Hangi girdi sonucu en çok oynatıyor?"), h("p", { class: "not aciklama" }, `Her girdi tek başına değişince NPV, ${birimi("milyon TL")}. `, h("i", { style: "background:#c2510c" }), "%20 azalınca  ", h("i", { style: "background:#1a78a0" }), "%20 artınca"), tornado(r.duyarlilik, a.npv_tl)),
    h("details", { class: "kart" }, h("summary", {}, `Yıl yıl nakit akışı, ${birimi("milyon TL")}`), h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Yıl", "Yatırım", "Gelir", "Gider", "Yenileme", "Vergi", "Hurda", "Net"].map((b) => h("th", {}, b)))),
      h("tbody", {}, a.yillar.map((y, i) => h("tr", {}, h("td", {}, `${y.yil}`), [y.yatirim_tl, y.gelir_tl, y.isletme_tl, y.yenileme_tl, y.vergi_tl, y.hurda_tl, a.net_tl[i]].map((x) => h("td", {}, olcuDeger(x / MN, "milyon TL", 1))))))))),
  ];
}

// ---- Proje dosyaları ----
function projeyiAc(p, ad = null, yeni = false, iz = null) {
  projeNo++; gecisNo++; proje = p; sekmeler.sifirla(); kayitliAd = ad; kayitIzi = iz; gecmis.length = 0; ileri.length = 0; gecmisler.clear(); hatalar.clear();
  for (const c of p.calismalar) { senaryo.dondur(c.model); senaryo.dondur(c.sonuc); }
  p.senaryolar[0].zaman ??= yeni ? new Date().toISOString() : null;
  secili = 0; veriSayfasi = 0; kiyas = null; calisma = senaryo.gosterilen()?.id ?? null; saat = calisma ? enKazancli(seciliCalisma().sonuc) : 0;
  gorunum = p.taslak ? "temel" : "genel"; secilenHesap = null; kayitli = ad ? kayitMetni() : "";
  $("#proje-adi").value = p.ad; ciz(); degisti();
}
const kayitMetni = () => JSON.stringify({ ...proje, kosular: undefined });  // yalnız geçmişe satır eklenmesi kaydedilmemiş değişiklik sayılmaz
async function kaybolmasin() {
  if (kayitMetni() === kayitli || (!anlamli(proje) && !gecmis.length)) return true;
  const c = await soru("Değişiklikler kaydedilsin mi?", `${proje.ad} projesinde kaydedilmemiş değişiklikler var.`, [["Vazgeç", null], ["Kaydetmeden devam et", "at"], ["Kaydet", "kaydet", true]]);
  return c === "at" || (c === "kaydet" && await kaydet());
}
async function kaydet() {
  const ayni = kayitliAd === proje.ad;
  let r = await istek("kaydet", { proje, uzerine_yaz: ayni, iz: ayni ? kayitIzi : null });
  if (r.var) {
    if (!await soru("Üzerine yazılsın mı?", r.degisti ? `${r.ad} dosyası siz açtıktan sonra başka bir pencerede veya bilgisayarda değişmiş. Üzerine yazarsanız o hâli Geçmiş ve yedek ekranında kalır.` : `${r.ad} adında kayıtlı bir proje var. Ayrı saklamak için vazgeçip proje adını değiştirin. Üzerine yazarsanız eski hâli geçmişte kalır.`, [["Vazgeç", false], ["Üzerine yaz", true, true]])) return false;
    r = await istek("kaydet", { proje, uzerine_yaz: true });
  }
  kayitliAd = proje.ad; kayitIzi = r.iz; kayitli = kayitMetni(); if (gorunum === "gecmis") await ciz(); bildir(`Kaydedildi: ${r.yol}`);
  return true;
}
async function kayitliyiAc(ad) { const r = await istek("ac", { ad }); projeyiAc(r.proje, r.proje.ad, false, r.iz); }
async function projeSec(yeni) {
  const kayitlar = yeni ? [] : await istek("projeler");
  const dosya = h("input", { type: "file", accept: ".json,application/json", hidden: true });
  const secim = await soru(yeni ? "Örnek proje" : "Proje aç", [
    ...(yeni ? [] : [h("b", {}, "Kayıtlı projeler"), (kapat) => h("div", { class: "liste" }, kayitlar.length ? kayitlar.map((k) => h("button", { onclick: () => kapat({ ac: k.ad }) }, k.ad)) : h("p", { class: "not" }, "Henüz kayıtlı proje yok."))]),
    h("b", {}, "Örnekler"), (kapat) => h("div", { class: "liste" }, acilis.ornekler.map((o) => h("button", { onclick: () => kapat({ ornek: o.kod }) }, o.ad))),
    h("p", { class: "not" }, "Örneklerdeki bütün veriler sentetiktir."), dosya,
    (kapat) => { dosya.onchange = () => kapat({ dosya: dosya.files[0] }); return yeni ? "" : h("button", { class: "sade", onclick: () => dosya.click() }, "Başka bir klasörden proje dosyası aç"); },
  ], [["Vazgeç", null]]);
  if (!secim || !await kaybolmasin()) return;
  if (secim.ornek) projeyiAc(await istek("ornek", { kod: secim.ornek }), null, true);
  else if (secim.ac) await kayitliyiAc(secim.ac);
  else await dosyadanAc(secim.dosya);
}
async function dosyadanAc(dosya) {
  let p;
  try { p = JSON.parse(await dosya.text()); } catch { throw new Error("Seçilen dosya bir HES Planlayıcı projesi değil."); }
  projeyiAc(await istek("denetle", { proje: p }));
}
// Eski hâl ekranda açılır, dosyaya dokunulmaz; kullanıcı kaydedince şimdiki kayıt geçmişe geçer
async function eskiHaliAc(no, ad) {
  if (!await kaybolmasin()) return;
  const iz = kayitIzi, kayit = kayitliAd, p = await istek("gecmis_ac", { ad: kayit, no });
  p.ad = kayit; projeyiAc(p, kayit, false, iz); kayitli = ""; await ciz();
  bildir(`${ad} hâli açıldı. Dosya henüz değişmedi; bu hâlle devam etmek için Kaydet düğmesine basın, şimdiki kayıt geçmişte kalır.`);
}
async function paylas() {
  const sonuclar = h("input", { type: "checkbox", checked: true }), fiyatlar = h("input", { type: "checkbox" }), kutu = (el, ad, aciklama) => h("label", { class: "kutu" }, el, h("span", {}, ad, h("small", { class: "not", style: "display:block" }, aciklama)));
  const secim = await soru("Projeyi paylaş", [h("p", {}, "Proje tek dosyaya yazılır. Alan kişi dosyayı uygulamanın penceresine sürükleyip açar."), kutu(sonuclar, "Sonuçlar da gitsin", "Simülasyonlar ve çalıştırma geçmişi"), kutu(fiyatlar, "Fiyat geçmişi de gitsin", "Yüklediğiniz veya EPİAŞ'tan aldığınız PTF. Saatlik modeldeki fiyatlar her durumda kalır."), h("p", { class: "not" }, "SCADA cihaz adresleri hiçbir zaman dosyaya girmez. Santralin adı ve yeri girer.")],
    [["Vazgeç", null], ["Dosyayı yaz", () => ({ sonuclar: sonuclar.checked, fiyatlar: fiyatlar.checked }), true]]);
  if (!secim) return;
  const r = await istek("paylas", { proje, ...secim });
  bildir(`Paylaşılacak dosya yazıldı (${sayi(Math.max(1, r.bayt / 1000))} KB): ${r.yol}`);
}
const raporAdi = () => proje.ad + (proje.senaryolar.length > 1 ? ` - ${senaryo.etkin().ad}` : "");  // senaryoların raporu birbirini silmesin
async function raporCikar() {
  if (hataliAlanlar.size) return durumYaz();
  if (proje.taslak) return git("genel")();  // santral henüz yok, bellekteki örnek raporlanmasın
  if (baslangic.yol() === "kur" && !SAATLIK.includes(gorunum) && gorunum !== "takvim") {
    git("fizibilite")(); bildir("Fizibilite raporu hazırlanıyor");
    for (let i = 0; i < 600 && !ekranlar.sonFizibilite(secili) && !document.querySelector("main .hata"); i++) await new Promise((t) => setTimeout(t, 100));
    if (!ekranlar.sonFizibilite(secili)) return bildir("Rapor yazılmadı: önce ekrandaki hatayı düzeltin.", true);
    return bildir(`Fizibilite raporu yazıldı: ${await masa.fizibiliteRaporu()}. Tarayıcıda açıp yazdırabilir veya PDF olarak kaydedebilirsiniz.`);
  }
  const plan = takvim.sonPlan();
  if (plan && !SAATLIK.includes(gorunum)) {
    bildir("Rapor hazırlanıyor");
    const r = await istek("disa_aktar", { proje: { ...plan.proje, ad: `${raporAdi()} ${plan.gunler[0].tarih} ${plan.gunler.length} gün` }, kayit: { senaryo: senaryo.etkin().ad, kaynaklar: plan.kaynaklar }, goster: true });
    return bildir(`Planın raporu ve Excel dosyası yazıldı: ${r.klasor}`);
  }
  // Rapor tek bir kayda dayanır: girdi, ekonomi veya veri kaynağı değiştiyse önce yeni kayıt alınır
  if (!tamGuncel(senaryo.etkin())) { await calistir(); if (!tamGuncel(senaryo.etkin())) return; }
  bildir("Rapor hazırlanıyor");
  const c = tamGuncel(senaryo.etkin()), kayit = { ad: c.ad, zaman: new Date(c.zaman).toLocaleString("tr-TR"), senaryo: senaryo.etkin().ad, gelir_tl: c.sonuc.ozet.gelir_tl, kunye: c.sonuc.kunye, kaynaklar: c.sonuc.kunye.kaynaklar };
  const r = await istek("disa_aktar", { proje: { ...c.model, ekonomi: c.sonuc.ekonomi?.girdi ?? null, ad: raporAdi() }, kayit, goster: true });
  bildir(`Rapor ve Excel dosyaları yazıldı: ${r.klasor}`);
}

const haritaCiz = () => haritaEkrani({ bekci, anahtar: ANAHTAR, projeNo: yerNo(), proje: () => proje, istek, degistir: (is) => { degistir(is); ekranlar.gucleriAl().then(agac); }, bildir, dene, sayiAlani, sayiOku, soru, isletmeyeAl: dene(baslangic.isletmeyeAl), git: (g) => { secili = 0; git(g)(); } });
const sifirla = () => { secili = 0; $("#proje-adi").value = proje.ad; };
let devamEdilecek = null;
async function yeniYol(yol, ekran) {
  if (!await kaybolmasin()) return false;
  projeyiAc({ ...JSON.parse(JSON.stringify(acilis.yeni)), yol, taslak: true }, null, true);
  git(ekran)();
  return true;
}
function baslangicaDon() { devamEdilecek = anlamli(proje) ? proje : null; gorunum = "baslangic"; ciz(); }
const anlamli = (p) => p && (p.calismalar.length > 0 || p.senaryolar.length > 1 || p.harita || p.ptf || p.tesisler?.some((t) => t.temel && Object.keys(t.temel).length > 1) || p.ad !== acilis.yeni.ad || modelMetni(p) !== modelMetni(acilis.yeni));
const santralSec = (i) => { secili = i; secimNo++; ciz(); };
const calismaSec = (id) => { calisma = id; saat = 0; if (kiyas === id) kiyas = null; git("sonuc")(); };
const yerNo = () => `${projeNo}/${proje.senaryo}`;  // ekranların sonuçları proje ve senaryoya göre saklanır
export const ortak = { kayitDegisti: degisti, eskiHaliAc, kayitliAd: () => kayitliAd, kaydet, beklerken, bekci, hataliMi: () => hataliAlanlar.size > 0, hataliAlanlar: () => [...hataliAlanlar.values()], sonuc: sonucDurumu, veriKaynaklari, calisma: seciliCalisma, guncelMi, santralSec, calismaSec, santralEkle, santralSil: dene(santralSil), epiasKarti: () => piyasa.epiasKarti(), sonPlan: () => takvim.sonPlan(), ortakGirdi: () => takvim.ortakGirdi(), simuleEt: (g) => { git("takvim")(); takvim.hesaplat(g); }, fiyatiKullan, modelVerisi: () => Object.fromEntries(MODEL.map((k) => [k, proje[k]])), projeNo: yerNo, senaryoyaGec, eskilik, planDisiFark, tamGirdi, senaryoMetni, cozumHatasi, topluCoz, denemeler, model: hesapModeli, modelMetni: () => modelMetni(hesapModeli()), senaryoAdi: () => senaryo.etkin().ad, ilerleme: () => ilerleme, degisti, proje: () => proje, secili: () => secili, gorunum: () => gorunum, acilis: () => acilis, istek, degistir, bildir, dene, sayiAlani, sayiOku, soru, ciz: () => ciz(), agac, git: (g) => git(g)(), calistir: dene(calistir), sifirla, yeniYol, projeSec, projeAc: async (ad) => { if (await kaybolmasin()) await kayitliyiAc(ad); }, sonProje: () => devamEdilecek, devam: () => git(proje.taslak ? "temel" : "genel")(), HESAPLAR, hesapTuru, hesapSec, makineKarti, ustSantral, TURBINLER, turbinAdi };
ekranlar.bagla(ortak); plansecimi.bagla(ortak); ptfgun.bagla(ortak); ptfhafta.bagla(ortak); plantablo.bagla(ortak); optimizasyon.bagla(ortak); mevsim.bagla(ortak); fiyatriski.bagla(ortak); temel.bagla(ortak); formul.bagla(ortak); kabuk.bagla(ortak); takvim.bagla(ortak); taskin.bagla(ortak); suyolu.bagla(ortak); finans.bagla(ortak); suozellik.bagla(ortak); gunici.bagla(ortak); dinamik.bagla(ortak); masa.bagla(ortak); gip.bagla(ortak); kotlar.bagla(ortak); karne.bagla(ortak); haftakarne.bagla(ortak); bugun.bagla(ortak); scada.bagla(ortak); govde.bagla(ortak); turbinsecim.bagla(ortak); denge.bagla(ortak); sudegeri.bagla(ortak); yagisakis.bagla(ortak); gecmisEkrani.bagla(ortak); piyasa.bagla(ortak); ayarlar.bagla(ortak); ptf.bagla(ortak); yagmur.bagla(ortak); senaryo.bagla(ortak); tarama.bagla(ortak); uniteler.bagla(ortak); ag.bagla(ortak); baslangic.bagla(ortak);

export const CIZIMLER = { bugun: bugun.ekran, optimizasyon: optimizasyon.ekran, fiyatriski: fiyatriski.ekran, mevsim: mevsim.ekran, turbinsecim: turbinsecim.ekran, denetci: denetci.ekran, kilavuz: kilavuz.ekran, kosular: kosular.ekran, grafikler: cizelge.ekran, gecmis: gecmisEkrani.ekran, baslangic: baslangic.baslangicEkrani, genel: ekranlar.genelEkrani, temel: temel.temelEkrani, hidroloji: ekranlar.hidrolojiEkrani, yagisakis: yagisakis.yagisAkisEkrani, baraj: ekranlar.barajEkrani, suyolu: suyolu.suyoluEkrani, finans: finans.finansEkrani, suozellik: suozellik.suOzellikEkrani, gunici: gunici.gunIciEkrani, dinamik: dinamik.dinamikEkrani, teklif: masa.teklifEkrani, gip: gip.gipEkrani, kotlar: kotlar.kotlarEkrani, karne: haftakarne.ekran, scada: scada.scadaEkrani, govde: govde.govdeEkrani, denge: denge.dengeEkrani, sudegeri: sudegeri.suDegeriEkrani, takip: masa.takipEkrani, bakim: masa.bakimEkrani, turbinici: dinamik.turbinIciEkrani, ayarlar: ayarlar.ayarlarEkrani, turbin: ekranlar.turbinEkrani, sebeke: ekranlar.sebekeEkrani, izin: ekranlar.izinEkrani, fizibilite: ekranlar.fizibiliteEkrani, tasarim: ekranlar.tasarimEkrani, takvim: takvim.takvimEkrani, piyasa: piyasa.piyasaEkrani, taskin: taskin.taskinEkrani, veri: veriEkrani, ptf: ptf.ptfEkrani, yagmur: yagmur.yagmurEkrani, harita: haritaCiz, ag: ag.agEkrani, ekonomi: ekonomiEkrani, sonuc: sonucEkrani, senaryolar: senaryo.senaryolarEkrani, kiyas: senaryo.kiyasEkrani, tarama: tarama.taramaEkrani };
let cizSirasi = 0;
async function ciz() {
  if (!temel.acikMi(gorunum)) gorunum = "temel";  // geri al, santral kurulmadan önceki hâle dönebilir
  const no = ++cizSirasi, ilkBildirim = bildirimNo;  // çizim sürerken gelen "Kaydedildi" gibi bir bildirim silinmez
  if (gorunum !== "baslangic") await ekranlar.gucleriAl();
  if (no !== cizSirasi) return;
  hataliAlanlar.clear();  // ekran geçerli değerlerle yeniden çizilir
  agac(); sekmeler.ziyaret(gorunum);
  document.body.classList.toggle("acilis", gorunum === "baslangic");
  const ekran = CIZIMLER[gorunum];
  const icerik = await ekran();
  if (no !== cizSirasi) return;
  const odak = document.activeElement?.closest("main") && document.activeElement.id;  // sekme tuşuyla ilerlerken yer kaybolmasın
  const parcalar = icerik.flat().filter(Boolean), serit = temel.oneriSeridi(gorunum);
  if (serit) parcalar.splice(1, 0, serit);  // başlığın hemen altında
  $("main").replaceChildren(...parcalar, ...[temel.adimCubugu(gorunum, baslangic.EKRANLAR)].filter(Boolean)); if (gorunum === "baslangic") durumMetni("Hazır"); else durumYaz(bildirimNo !== ilkBildirim);
  kabuk.panelCiz(); sekmeler.yanCiz();
  if (gorunum !== "baslangic") takvim.otomatikHava();
  if (odak) { const el = document.getElementById(odak); el?.focus({ preventScroll: true }); el?.select?.(); }
}

Object.assign(ortak, {
  isler: { baslangic: baslangicaDon, ac: () => projeSec(false), ornek: () => projeSec(true), kaydet, paylas, geri: geriAl, yinele, rapor: rapor.raporAc, veriAl: () => verial.ac(), calistir: anaIslem, durdur },
  hesapla: (tur) => { hesapSec(tur); return anaIslem(); },
  geriVar: () => gecmis.length > 0, ileriVar: () => ileri.length > 0, surenVar: () => surenler.size > 0 || hesapliyor,
});
Object.assign(ortak, { seriYaz: dosyaSerisiYaz, donemOnayi, baglamNo: () => `${gecisNo}-${secimNo}-${degisimNo}`, yerNo, veriAl: verial.ac, calismaTuru: baslangic.yol, girdiyeDon, durumYaz: durumMetni, otomatikKaydet: () => istek("otomatik", { proje }), tercih: komutlar.tercih, tercihYaz: komutlar.tercihYaz });
olcum.bagla(komutlar.tercih, () => proje.fizibilite?.kur_tl_usd ?? 51.4);
komutlar.bagla(ortak); gunluk.bagla(ortak); kosular.bagla(ortak); yenilikler.bagla(ortak); grafikarac.bagla(ortak); cizelge.bagla(ortak); verial.bagla(ortak); denetci.bagla(ortak); tasarimdenetimi.bagla(ortak); kilavuz.bagla(ortak); alanbilgi.bagla(ortak);
// Raporda ve yandaki ekranda PTF ayrıntısı sonradan gelmez, bitince çizilir
const tamCiz = (ekran) => ekran === "ptf" ? ptf.ptfEkrani({ tam: true }) : CIZIMLER[ekran]();
rapor.bagla(ortak, tamCiz, dene(raporCikar));
grafikarac.tablolariIzle($("#orta"));
sekmeler.bagla(ortak, tamCiz);
// Proje dosyası pencereye sürüklenerek açılır
addEventListener("dragover", (o) => { if (o.dataTransfer?.types.includes("Files")) o.preventDefault(); });
addEventListener("drop", (o) => {
  const dosya = o.dataTransfer?.files[0];
  if (!dosya || o.target.closest?.("dialog")) return;
  o.preventDefault(); dene(async () => { if (await kaybolmasin()) await dosyadanAc(dosya); })();
});
$("#calistir").addEventListener("click", dene(anaIslem));
$("#durdur").addEventListener("click", durdur);
$("#proje-adi").addEventListener("change", (o) => { const ad = o.target.value.trim(); if (ad) degistir(() => { proje.ad = ad; }); else o.target.value = proje.ad; });
setInterval(() => istek("nabiz").catch(() => {}), 60000);
acilis = await istek("acilis");
await komutlar.tercihleriAl();
gunluk.ekle("bilgi", `HES Planlayıcı ${acilis.motor.surum} açıldı. Çözücü ${acilis.motor.cozucu}. Projeler: ${acilis.klasor}`);
projeyiAc(acilis.son ?? JSON.parse(JSON.stringify(acilis.yeni)), null, !acilis.son);
baslangicaDon();
document.body.dataset.hazir = "1";
yenilikler.sessizBak();
