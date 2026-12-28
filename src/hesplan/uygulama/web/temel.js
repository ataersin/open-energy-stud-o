// Veri girişinin sırası, her ekranın durumu, eksik değer önerileri ve "Temel bilgiler" ekranı.
// Kurallar: docs/kararlar/0037-adim-adim-veri-girisi.md
import { h, sayi } from "./grafik.js";
import { BICIM, santralKur, yol } from "./baslangic.js";
import { akisiYaz, baslik, bilgi, boruOner, boyutla, debiOner, eskiBoruOnerisi, bulunan, dayanak, debiYaz, DEGER, guc, gucAl, hatKaybiOner, IZINLER, kart, not, olcu, olcekle, ort, ortaSeviye, REJIM, tesis, turetildi, yazildi } from "./ekranlar.js";
import { tuttur } from "./tasarimdenetimi.js";
import { kaynagi } from "./uniteler.js";
import { birimli, birimIkili, birimi, olcuDeger } from "./olcu.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const santral = (i = u.secili()) => u.proje().santraller[i], r4 = (x) => +x.toPrecision(4);
const TIP = { pelton: "Pelton", francis: "Francis", kaplan: "Kaplan", uskur: "Uskur", capraz: "Çapraz akışlı", ozel: "özel eğri" };

// ---- Sıra ve durum ----
const DIZI = ["temel", "hidroloji", "baraj", "suyolu", "turbin", "sebeke", "piyasa", "izin"];
export const dizi = () => yol() === "kur" ? DIZI : DIZI.slice(0, -1);  // çalışan santralin izinleri vardır
// Santral kurulmadan yalnız bu ekranlar açılır; ötekiler henüz olmayan bir santrali gösterirdi
const TASLAKTA = ["baslangic", "temel", "harita", "piyasa", "ptf", "ayarlar", "gecmis", "kilavuz"];
export const acikMi = (ekran) => !u.proje().taslak || TASLAKTA.includes(ekran);
export const DURUM_ADI = { tamam: "Tamam", kontrol: "Kontrol edin", eksik: "Eksik" };
const izinSayisi = (t) => { const l = IZINLER.flatMap((g) => g.isler); return [l.filter((x) => t.izin?.[x.id] === "tamam").length, l.length]; };
export function durum(ekran) {
  const p = u.proje();
  if (ekran === "piyasa") return !p.ptf || p.ptf.sentetik ? "eksik" : "tamam";
  if (p.taslak) return "eksik";
  const t = tesis();
  if (ekran === "izin") { const [n, hepsi] = izinSayisi(t); return n === hepsi ? "tamam" : n ? "kontrol" : "eksik"; }
  if (oneriler(ekran).some((o) => o.eksik)) return "eksik";
  return t.onay?.[ekran] ? "tamam" : "kontrol";
}

// [ad, birim, girildiği ekran]
const DEGERLER = {
  dusu_m: ["Düşü", "m", "turbin"], debi_m3s: ["Türbin debisi", "m³/s", "turbin"], akis_m3s: ["Ortalama akış", "m³/s", "hidroloji"], baraj_m: ["Baraj yüksekliği", "m", "baraj"], hacim_hm3: ["Göl hacmi", "hm³", "baraj"],
};
const tahminler = (ekran, i = u.secili()) => Object.entries(DEGERLER).filter(([, d]) => ekran === "temel" || d[2] === ekran).map(([k, d]) => [d[0], DEGER[k](i), d[1], bulunan(i, k)]).filter(([, , , x]) => x);
// Güç her zaman motorun hesabıdır; dayandığı düşü veya debi tahminse o da tahmindir
function gucKaynagi(i) {
  const yazilan = tesis(i).temel?.mw, mw = guc(santral(i)), d = dayanak(i, "dusu_m", "debi_m3s"), genel = "Hesap motorunun bulduğu güç. Değiştirirseniz türbin debisi buna göre ayarlanır.";
  if (yazilan && Math.abs(mw / yazilan - 1) < 0.005) return { kaynak: "hesap", neden: `Yazdığınız güç. ${genel}` };
  return { kaynak: d.tahmin ? "tahmin" : "hesap", neden: genel + d.metin };
}

// Bir ekranın önerileri. eksik: değer hiç yok; oto: "Eksikleri uygulama doldursun" bunu kendisi uygular
export function oneriler(ekran, i = u.secili()) {
  const s = santral(i), st = s.santral, m = st.makine, t = tesis(i), r = s.rezervuar, o = ort(t.akis_m3s), q = st.turbin_maks_m3s, L = [], ekle = (metin, ek = {}) => L.push({ metin, ...ek }), yeni = yol() === "kur";
  if (ekran === "hidroloji") {
    if (t.varsayim) ekle("Aylık akış yazılmadı; modeldeki kısa seriden çıkarıldı.", { eksik: true });
    if (t.konum && !t.yagis_mm) ekle("Yerin yağış ve sıcaklığından aylara dağılım bulunabilir. Yıllık ortalama aynı kalır.", { ad: "Yağıştan bul", is: () => yagistanDagit(i) });
    if (!t.konum && !t.rejim) ekle("Akışın aylara dağılımı genel bir biçim. Aşağıdan bölgeyi seçin veya haritadan yer seçin.");
    if (!t.olculmus && !t.varsayim) ekle("Akış bir tahmindir. Akım gözlem istasyonu verisi varsa aylık değerleri ondan yazın; sonucu en çok bu değer değiştirir.");
  } else if (ekran === "baraj") {
    if (r.maks_hm3 > o * 31.5) ekle(`Göl, bir yılda gelen sudan (${birimli(o * 31.536, "hm³", 1)}) büyük. Bu göl hiç dolmayabilir; hacmi veya yüksekliği denetleyin.`);
    if (r.maks_hm3 - r.min_hm3 < 1e-6) ekle("Kullanılabilir göl hacmi yok: santral geleni hemen çevirir, pahalı saati bekleyemez.");
    if (t.baraj.egri == null && !t.konum) ekle("Göl hacmi V biçimli vadi kabulüyle bulunur. Yer haritadan seçilirse gerçek arazi kullanılır.");
  } else if (ekran === "suyolu") {
    const cap = m?.boru_capi_m, v = cap && q / (m.boru_adedi ?? 1) / (Math.PI / 4 * cap ** 2), eski = eskiBoruOnerisi(i), oneri = t.boru_onerisi?.cap_m === cap;
    if (!cap && m?.boru_kaybi_m == null) ekle(yeni ? "Boru ölçüsü yok, hesapta boru kaybı sayılmıyor." : "Boru ölçüsü yok. Yazdığınız düşü net ise (kayıp düşülmüş) boş kalabilir.", { eksik: yeni, oto: yeni, ad: "Çap ve boyu öner", is: () => boruOner(i) });
    if (v > 7) ekle(`Borudaki su ${sayi(v, 1)} m/s ile çok hızlı: kayıp ve su darbesi büyür.`, { ad: "Çapı öner", is: () => boruOner(i) });
    if (eski) ekle(`Boru, türbin debisi ${birimli(eski.debi_m3s, "m³/s", 1)}, düşü ${sayi(eski.dusu_m, 1)} m ve boy ${sayi(eski.boy_m)} m iken önerildi. Bu değerler sonradan değişti.`, { ad: "Öneriyi yenile", is: () => boruOner(i) });
    else if (v < 1 && !oneri) ekle(`Borudaki su ${sayi(v, 1)} m/s ile yavaş: boru gereğinden pahalı olabilir.`, { ad: "Çapı öner", is: () => boruOner(i) });
  } else if (ekran === "turbin") {
    if (!m) ekle("Türbin seçilmedi. Hesap sabit verimle yapılır, ünite açma kapama kuralı yoktur.", { eksik: true, oto: true, ad: "Türbini öner", is: () => turbinOner(i) });
    if (m && !m.uniteler && !m.start_gideri_tl) ekle("Ünite açma kapama gideri sıfır: plan üniteleri gereğinden sık açar.", { eksik: true, oto: true, ad: "Gideri tahmin et", is: () => giderOner(i) });
    if (yeni && !m?.uniteler && (q > 3 * o || q < 0.7 * o)) ekle(`Türbin debisi ortalama akışın ${sayi(q / o, 1)} katı. ${q > o ? "Türbin yılın çoğunda boş kalır." : "Suyun çoğu savaktan akar."} Yeni santralde 1-2 kat alışılmıştır.`, { ad: "Kârlı debiyi bul", is: async () => { const r = await debiOner(i); if (r.debi_m3s === null) u.bildir("Denenen hiçbir debi bu fiyat ve maliyetle kâra geçmedi. Debi değiştirilmedi."); } });
  } else if (ekran === "sebeke") {
    const mw = guc(s), kv = mw > 40 ? 154 : 34.5;
    if (st.iletim_kaybi_orani == null) ekle("İletim kaybı yazılmadı, sıfır sayılıyor.", { eksik: true, oto: true, ad: "Kaybı hesapla", is: () => hatKaybiOner(i) });
    if (t.hat.kv < 100 !== kv < 100) ekle(`${birimli(mw, "MW", 0)} için genellikle ${sayi(kv, kv % 1 ? 1 : 0)} kV kullanılır.`, { ad: "Gerilimi değiştir", is: async () => { u.degistir(() => { t.hat.kv = kv; }); await hatKaybiOner(i); } });
    if (t.hat.km_tahmin && t.hat.km === t.hat.km_tahmin) ekle(`Hat uzunluğu ${sayi(t.hat.km)} km varsayıldı. Harita en yakın iletim hattını bulur.`, { ad: "Haritayı aç", is: () => u.git("harita") });
  } else if (ekran === "piyasa" && (!u.proje().ptf || u.proje().ptf.sentetik)) ekle("Fiyatlar örnektir. Gerçek PTF için EPİAŞ hesabınızla bağlanın veya fiyat listesini yapıştırın.", { eksik: true });
  return L;
}
async function yagistanDagit(i) {
  const t = tesis(i), a = await u.beklerken(iklimBicimi(t.konum));
  u.degistir(() => { t.akis_m3s = olcekle(a.bicim, ort(t.akis_m3s)); t.yagis_mm = a.yagis; delete t.rejim; delete t.sureklilik_m3s; delete t.gunluk_degisim; akisiYaz(i); });
}
async function iklimBicimi(konum) {  // yağış, akışın mevsimlere dağılımını verir; büyüklük ortalamaya uydurulur
  const k = await u.istek("iklim", konum), a = await u.istek("akis", { yagis_mm: k.yagis_mm, sicaklik: k.sicaklik, olcum_kotu: k.kot_m, hedef_kot: k.kot_m, enlem: konum.enlem, alan_km2: 1000 });
  return { bicim: a.debi_m3s, yagis: k.yagis_mm };
}
const kur = () => u.proje().fizibilite?.kur_tl_usd ?? 51.4;
async function giderOner(i) {
  const s = santral(i), m = s.santral.makine, { tl } = await u.beklerken(gucAl(s).then((mw) => u.istek("start_gideri", { unite_mw: Math.max(0.01, mw / (m.unite_sayisi ?? 1)), kur_tl_usd: kur() })));
  u.degistir(() => { m.start_gideri_tl = +tl.toPrecision(2); });
}
async function turbinOner(i) {
  const st = santral(i).santral, v = await u.beklerken(u.istek("tamamla", { yazilan: { debi_m3s: st.turbin_maks_m3s, dusu_m: st.net_dusu_m }, yeni: yol() === "kur", kur_tl_usd: kur() }));
  u.degistir(() => { st.makine = { turbin_tipi: v.turbin_tipi, unite_sayisi: v.unite_sayisi, en_az_calisma_saat: 3, en_az_durus_saat: 1, start_gideri_tl: v.start_gideri_tl }; });
}
export async function eksikleriDoldur() {
  const yapilan = [], bekle = u.bekci();
  for (const e of DIZI) for (;;) {  // bir öneri yenisini doğurabilir: önce türbin, sonra gideri
    const o = oneriler(e).find((x) => x.oto && !yapilan.includes(x.ad));
    if (!o) break;
    await bekle(o.is()); yapilan.push(o.ad);
  }
  await u.ciz();
  u.bildir(yapilan.length ? `Uygulama doldurdu: ${yapilan.join(", ")}. Değerler tahmindir, ekranlarından bakın.` : "Uygulamanın doldurabileceği eksik yok.");
}

// Veri ekranlarının başındaki şerit
export function oneriSeridi(ekran) {
  if (!dizi().includes(ekran) || ["temel", "izin"].includes(ekran) || u.proje().taslak) return null;
  const l = oneriler(ekran), dolan = tahminler(ekran), t = tesis(), onayli = t.onay?.[ekran];
  if (ekran === "piyasa" && !l.length) return null;
  return h("section", { class: "kart oneri", "aria-label": "Öneriler" },
    (dolan.length > 0 || l.length > 0) && h("ul", {}, dolan.map(([ad, x, birim, y]) => h("li", { class: "dolan" }, h("span", {}, h("b", {}, `${ad} ${birimli(x, birim, x < 10 ? 2 : 1)}: `), `uygulamanın ${y.kaynak === "tahmin" ? "tahmini" : "hesabı"}. ${y.neden}`))),
      l.map((o) => h("li", { class: o.eksik ? "eksik" : null }, h("span", {}, o.metin), o.is && h("button", { onclick: u.dene(async () => { await o.is(); u.ciz(); }) }, o.ad)))),
    ekran !== "piyasa" && h("div", { class: "ust" }, h("span", { class: "not" }, onayli ? "Bu ekranı kontrol ettiniz." : l.some((o) => o.eksik) ? "Eksik değer var." : "Değerler doğruysa işaretleyin; menüde tamam görünür."), h("button", { class: "sag" + (onayli ? " sade" : ""), "aria-pressed": String(!!onayli), onclick: () => { u.degistir(() => { (t.onay ??= {})[ekran] = !onayli; }); u.ciz(); } }, onayli ? "İşareti kaldır" : "Kontrol ettim")));
}

// Veri ekranlarının altında bir önceki ve bir sonraki ekran
export function adimCubugu(ekran, adlar) {
  const d = dizi(), i = d.indexOf(ekran);
  if (i < 0) return null;
  const on = d[i - 1], ard = d[i + 1], kilitli = u.proje().taslak;
  return h("nav", { class: "adim-cubugu", "aria-label": "Veri girişi sırası" }, on ? h("button", { onclick: () => u.git(on) }, `Önceki: ${adlar[on]}`) : h("span", {}), h("span", { class: "not" }, `${i + 1} / ${d.length}`),
    ard ? h("button", { class: "ana", disabled: kilitli, title: kilitli ? "Önce modeli kurun" : null, onclick: () => u.git(ard) }, `Sonraki: ${adlar[ard]}`) : h("button", { class: "ana", disabled: kilitli, onclick: () => u.git("genel") }, "Bitti: Özet"));
}

// ---- Özet tablosu ----
export function ozetSatirlari() {
  const s = santral(), st = s.santral, m = st.makine, t = tesis(), r = s.rezervuar, p = u.proje(), o = ort(t.akis_m3s), [n, hepsi] = izinSayisi(t);
  const metin = {
    temel: `${birimli(guc(s), "MW", guc(s) < 10 ? 2 : 1)}, düşü ${sayi(st.net_dusu_m, 1)} m`,
    hidroloji: `Ortalama ${debiYaz(o)} ${birimi("m³/s")}, yılda ${birimli(o * 31.536, "hm³", o < 1 ? 1 : 0)}`,
    baraj: `${sayi(t.baraj.yukseklik_m, 0)} m ${t.baraj.tip === "beton" ? "beton" : "dolgu"} gövde, dolu göl ${birimli(r.maks_hm3, "hm³", r.maks_hm3 < 10 ? 2 : 0)}`,
    suyolu: m?.boru_capi_m ? `${m.boru_adedi > 1 ? `${m.boru_adedi} boru, ` : ""}${sayi(m.boru_capi_m, 2)} m çap, ${sayi(m.boru_boyu_m, 0)} m boy` : m?.boru_kaybi_m != null ? `Kayıp ${sayi(m.boru_kaybi_m, 1)} m` : "Yazılmadı",
    turbin: m ? `${m.uniteler ? `${m.uniteler.length} farklı ünite` : `${m.unite_sayisi ?? 1} ünite, ${TIP[m.turbin_tipi] ?? m.turbin_tipi}`}, türbin debisi ${birimli(st.turbin_maks_m3s, "m³/s", 1)}` : `Tip seçilmedi, türbin debisi ${birimli(st.turbin_maks_m3s, "m³/s", 1)}`,
    sebeke: `${sayi(t.hat.kv, t.hat.kv % 1 ? 1 : 0)} kV, ${sayi(t.hat.km, 1)} km${st.iletim_kaybi_orani == null ? "" : `, kayıp %${sayi(100 * st.iletim_kaybi_orani, 1)}`}`,
    piyasa: p.ptf && !p.ptf.sentetik ? `${sayi(p.ptf.fiyat_tl_mwh.length / 24)} günlük fiyat geçmişi` : "Örnek fiyat",
    izin: `${n} / ${hepsi} onaylandı`,
  };
  return dizi().map((e) => ({ ekran: e, metin: metin[e], durum: durum(e) }));
}

// ---- Temel bilgiler ----
// [alan, ad, birim, açıklama]
const ALANLAR = [
  ["mw", "Kurulu güç", "MW", "Santralin üretebileceği en büyük güç."], ["dusu_m", "Düşü", "m", "Suyun göl yüzeyinden türbin çıkışına indiği yükseklik."], ["debi_m3s", "Türbin debisi", "m³/s", "Bütün türbinlerden aynı anda geçebilen en çok su."],
  ["akis_m3s", "Ortalama akış", "m³/s", "Akarsuyun yıl ortalaması."], ["baraj_m", "Baraj yüksekliği", "m", "Dere yatağından gövdenin tepesine."], ["hacim_hm3", "Göl hacmi (dolu)", "hm³", "Bir hm³ bir milyon m³ sudur."], ["alan_km2", "Göl alanı (dolu)", "km²", "Hacmi bilmiyorsanız alan yeter."],
];
const taslak = () => (tesis().temel ??= { ad: yol() === "kur" ? "Yeni HES" : "Santralim" });
export async function temelEkrani() {
  const p = u.proje();
  return p.taslak ? taslakEkrani() : modelEkrani();
}
function satir([k, ad, birim, aciklama], deger, tahmin, yaz, harita) {
  const el = u.sayiAlani({ ad, birim, alt: 0.0001, bos: true, ipucu: aciklama, onEk: "tb", deger, yaz }), kutu = el.querySelector("input");
  if (deger == null && tahmin) kutu.placeholder = olcuDeger(tahmin.deger, birim, tahmin.deger < 1 ? 3 : tahmin.deger < 100 ? 2 : 0);
  const kaynak = deger != null ? harita ? ["harita", "Haritadan"] : ["siz", "Sizin"] : tahmin ? [tahmin.kaynak, { hesap: "Hesaplandı", tahmin: "Tahmin" }[tahmin.kaynak]] : ["yok", "Boş"];
  return h("div", { class: "temel-satir", "data-alan": k }, el, h("span", { class: `etiket ${kaynak[0]}` }, kaynak[1]), h("small", {}, deger == null && tahmin ? tahmin.neden : aciklama));
}
const bolgeSecimi = (deger, yaz) => { const el = h("select", { id: "tb-bolge", onchange: () => yaz(el.value) }, h("option", { value: "", selected: !deger }, "Bilmiyorum"), Object.entries(REJIM).map(([k, [ad]]) => h("option", { value: k, selected: k === deger }, ad))); return h("div", { class: "alan genis" }, h("label", { for: "tb-bolge" }, "Bölge"), el); };
const konumAlani = (t, k, ad, alt, ust) => u.sayiAlani({ ad, birim: "°", alt, ust, bos: true, onEk: "tb", deger: t[k], yaz: (x) => { if (x === null) delete t[k]; else t[k] = x; setTimeout(u.ciz, 0); } });

const yazilanlar = (t) => Object.fromEntries(ALANLAR.map(([k]) => [k, t[k] ?? null]));
async function taslakEkrani() {
  const t = taslak(), yeni = yol() === "kur", yazilan = yazilanlar(t);
  let v = null, sorun = "";
  if (t.mw || t.debi_m3s || t.akis_m3s) { try { v = await u.istek("tamamla", { yazilan, yeni, kur_tl_usd: kur() }); } catch (e) { sorun = e.message; } }
  const ad = h("input", { id: "tb-ad", value: t.ad ?? "", maxlength: 60, onchange: () => { u.degistir(() => { t.ad = ad.value.trim() || t.ad; }); } });
  const yaz = (k) => (x) => { t.haritadan = t.haritadan?.filter((y) => y !== k); if (x === null) delete t[k]; else t[k] = x; setTimeout(u.ciz, 0); };
  // Ekrandaki öneri eski girdiden kalmış olabilir: basıldığı andaki değerlerle yeniden hesaplanır
  const kur2 = u.dene(async () => {
    if (u.hataliMi()) return;
    const girdi = JSON.stringify(t), bekle = u.bekci(), w = await bekle(u.istek("tamamla", { yazilan: yazilanlar(t), yeni, kur_tl_usd: kur() }));
    if (JSON.stringify(t) !== girdi || !u.proje().taslak) throw new Error("Değerler bu sırada değişti. Modeli kur düğmesine yeniden basın.");
    await modeliKur(t, w, bekle);
  });
  return [baslik("genel", "Temel bilgiler", h("button", { onclick: () => u.git("harita") }, "Haritadan yer seç")),
    h("p", {}, "Bildiğiniz değerleri yazın, bilmediklerinizi boş bırakın. Güç, türbin debisi veya ortalama akıştan biri yeter; kalanını uygulama hesaplar veya tahmin eder. Hepsini sonraki ekranlarda düzeltebilirsiniz."),
    h("div", { class: "izgara temel" }, kart("Santral", h("div", { class: "alan genis" }, h("label", { for: "tb-ad" }, "Ad"), ad), ...ALANLAR.map((a) => satir(a, t[a[0]] ?? null, v?.alanlar[a[0]], yaz(a[0]), t.haritadan?.includes(a[0])))),
      h("div", {}, kart("Nerede? (isteğe bağlı)", bolgeSecimi(t.rejim, (x) => { u.degistir(() => { if (x) t.rejim = x; else delete t.rejim; }); u.ciz(); }), konumAlani(t, "enlem", "Enlem", 34, 44), konumAlani(t, "boylam", "Boylam", 24, 46), not(t.enlem && t.boylam ? "Model kurulurken bu noktanın yağış ve sıcaklığı alınır; akış aylara buna göre dağıtılır." : "Akışın aylara dağılımı bölgenin tipik yılından alınır. Enlem ve boylam yazılırsa o yerin yağışı kullanılır.")),
        kart("Modeli kur", sorun ? bilgi(sorun) : !v ? not("Önce güç, türbin debisi veya ortalama akışı yazın.") : [
          h("div", { class: "olculer" }, olcu("Güç", ...birimIkili(v.alanlar.mw.deger, "MW", 1)), olcu("Türbin", `${v.unite_sayisi} x ${TIP[v.turbin_tipi]}`), olcu("Bir açılışın gideri", ...birimIkili(v.start_gideri_tl, "TL"))), ...v.uyarilar.map(bilgi)],
          h("button", { class: "ana buyuk", disabled: !v, onclick: kur2 }, "Modeli kur"), v && not("Boş bıraktıklarınız soldaki gri değerlerle doldurulur ve tahmin diye işaretlenir."))))];
}
async function modeliKur(t, v, bekle) {
  const yeni = yol() === "kur", a = Object.fromEntries(Object.entries(v.alanlar).map(([k, x]) => [k, x.deger])), konum = t.enlem && t.boylam ? { enlem: t.enlem, boylam: t.boylam } : null;
  let bicim = REJIM[t.rejim]?.[1] ?? BICIM, yagis = null, uyari = "";
  if (konum) {
    u.bildir("Yerin yağış ve sıcaklık ortalaması alınıyor");
    const girdi = JSON.stringify(t), k = await bekle(iklimBicimi(konum).catch(() => null));
    if (JSON.stringify(t) !== girdi || !u.proje().taslak) throw new Error("Değerler bu sırada değişti. Modeli kur düğmesine yeniden basın.");
    if (k) ({ bicim, yagis } = k); else uyari = " Yağış verisi alınamadı; aylara dağılım bölgenin tipik biçimidir.";
  }
  u.degistir((p) => {
    const x = santralKur({ ad: t.ad, mw: a.mw, dusu: a.dusu_m, debi: a.debi_m3s, hacim: a.hacim_hm3, akis: a.akis_m3s, yukseklik: a.baraj_m, bicim, yagis, konum, turbin: v.turbin_tipi, unite: v.unite_sayisi, gider: v.start_gideri_tl, boruBoyu: t.boru_boyu_m }, p);
    Object.assign(x.tesis, { temel: t, tahmin: Object.fromEntries(Object.entries(v.alanlar).filter(([k, y]) => y.kaynak !== "siz" && DEGERLER[k])), ...(t.rejim && !yagis ? { rejim: t.rejim } : {}) });
    if (t.mw && !yeni) x.tesis.etiket_mw = t.mw;
    p.santraller = [x.santral]; p.tesisler = [x.tesis]; delete p.taslak;
    if (p.ad === "Yeni proje") p.ad = t.ad;
  });
  u.sifirla();
  let debiNotu = "", yazilmadi = true;
  if (yeni) {
    await bekle(boruOner(0));
    if (t.mw && !t.debi_m3s) for (let n = 0; n < 3; n++) {  // debi değişince boru, boru değişince debi yenilenir
      yazilmadi = await gucuTuttur(0, t.mw, bekle);
      if (!yazilmadi || !eskiBoruOnerisi(0)) break;
      await bekle(boruOner(0));
    }
    if (!t.mw && !t.debi_m3s) {
      u.bildir("Kârlı türbin debisi aranıyor");
      const r = await bekle(debiOner(0)), fiyat = birimli(r.ortalama_fiyat_tl_mwh, "TL/MWh");
      debiNotu = r.debi_m3s === null ? ` Denenen hiçbir türbin debisi ${fiyat} fiyatla kâra geçmedi; ortalama akışın 1,5 katı bırakıldı.` : ` Türbin debisi ${fiyat} fiyatla en kârlı değere, ortalama akışın ${sayi(r.kat, 2)} katına getirildi.`;
    }
  }
  let tasarimNotu = "";
  if (yeni) {
    u.bildir("Boru, savak ve gövde birbirine uyduruluyor");
    const d = await bekle(tuttur(0));
    if (d.length) tasarimNotu = ` ${d.length} ölçü tasarım denetiminden geçsin diye değiştirildi; listesi Özet ekranında.`;
    if (yazilmadi && t.mw && !t.debi_m3s) await gucuTuttur(0, t.mw, bekle);  // geniş boru az kaybettirir
  }
  await hatKaybiOner(u.secili());
  await u.ciz();
  u.bildir(`${t.ad} kuruldu. Menüde "Kontrol edin" yazan ekranlara sırayla bakın.${debiNotu}${tasarimNotu}${uyari}`, !!uyari);
}
// İstenen güç, boru kaybı ve kuyruksuyundan sonra da çıksın diye türbin debisini düzeltir. Bu sırada değer yazıldıysa false
async function gucuTuttur(i, hedef, bekle) {
  for (let n = 0; n < 2; n++) {
    const s = santral(i), kayit = tesis(i).tahmin?.debi_m3s, girdi = JSON.stringify(s.santral), mw = await bekle(gucAl(s));
    // Güç eski girdiyle hesaplandı: bu sırada santralin herhangi bir değeri yazıldıysa debiye dokunulmaz
    if (santral(i) !== s || JSON.stringify(s.santral) !== girdi || !kayit || tesis(i).tahmin?.debi_m3s !== kayit) return false;
    if (mw > 0) kayit.deger = s.santral.turbin_maks_m3s = r4(s.santral.turbin_maks_m3s * hedef / mw);
  }
  return true;
}

// Kurulmuş modelde aynı alanlar doğrudan modeli değiştirir
function modelEkrani() {
  const i = u.secili(), s = santral(), st = s.santral, t = tesis(), farkli = st.makine?.uniteler, ciz = () => setTimeout(u.ciz, 0);
  const ad = h("input", { id: "tb-ad", value: s.ad, maxlength: 60, onchange: () => { u.degistir(() => { s.ad = ad.value.trim() || s.ad; }); u.ciz(); } });
  const yaz = {
    mw: (x) => { st.turbin_maks_m3s = r4(st.turbin_maks_m3s * x / guc(s)); (t.temel ??= {}).mw = x; turetildi(i, "debi_m3s", "Yazdığınız güç ve düşüden hesaplandı.", dayanak(i, "dusu_m")); u.dene(async () => { await gucuTuttur(i, x, u.bekci()); u.ciz(); })(); }, dusu_m: (x) => { st.net_dusu_m = x; t.baraj.ek_dusu_m = r4(x - ortaSeviye(i)); }, debi_m3s: (x) => { st.turbin_maks_m3s = x; },
    akis_m3s: (x) => { t.akis_m3s = olcekle(t.akis_m3s, x); delete t.sureklilik_m3s; akisiYaz(i); }, baraj_m: (x) => boyutla(i, { yukseklik: x }), hacim_hm3: (x) => boyutla(i, { maks: x }),
  };
  const gizli = [...(farkli ? ["mw", "debi_m3s"] : []), ...(t.baraj.egri ? ["hacim_hm3"] : []), "alan_km2"];
  const satirlar = ALANLAR.filter(([k]) => !gizli.includes(k)).map((a) => {
    const k = a[0], x = k === "mw" ? guc(s) : DEGER[k](i), th = k === "mw" ? gucKaynagi(i) : bulunan(i, k), ust = k === "baraj_m" && t.baraj.egri ? r4(t.baraj.egri.at(-1)[0] - t.baraj.dere_kotu_m) : Infinity;
    const el = u.sayiAlani({ ad: a[1], birim: a[2], alt: 0.0001, ust, ipucu: a[3], onEk: "tb", deger: r4(x), yaz: (y) => { yazildi(i, k); yaz[k](y); ciz(); } });
    return h("div", { class: "temel-satir", "data-alan": k }, el, h("span", { class: `etiket ${th?.kaynak ?? "siz"}` }, th ? { tahmin: "Tahmin", hesap: "Hesaplandı" }[th.kaynak] : "Yazıldı"), h("small", {}, th?.neden ?? a[3]));
  });
  const onayli = t.onay?.temel;
  return [baslik("genel", "Temel bilgiler", h("button", { onclick: () => u.git("harita") }, "Haritayı aç")),
    h("p", {}, "Bu değerler modelin kendisidir; burada değişince bütün ekranlarda değişir."),
    h("div", { class: "izgara temel" }, kart("Santral", h("div", { class: "alan genis" }, h("label", { for: "tb-ad" }, "Ad"), ad), farkli && kaynagi(st), ...satirlar, t.baraj.egri && not("Göl hacmi haritadaki araziden bulunur; baraj yüksekliğini değiştirin.")),
      kart("Sırada ne var?", not("Aşağıdaki Sonraki düğmesi veri ekranlarını sırayla açar. Özet ekranı hangi verinin eksik, hangisinin tahmin olduğunu gösterir."), h("div", { class: "ust" }, h("button", { onclick: () => u.git("genel") }, "Özeti aç"), h("button", { "aria-pressed": String(!!onayli), onclick: () => { u.degistir(() => { (t.onay ??= {}).temel = !onayli; }); u.ciz(); } }, onayli ? "Kontrol edildi, kaldır" : "Kontrol ettim"))))];
}
