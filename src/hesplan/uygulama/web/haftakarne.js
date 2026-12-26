// Haftalık planın karnesi: plan yapıldığı gün saklanır, hafta bitince gerçek fiyatla yeniden hesaplanır. Kurallar: docs/kararlar/0060-haftalik-karne.md
import { bilgi, kart, not, olcu, ort } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";
import { karneEkrani } from "./karne.js";
import { basligi, birimIkili, birimli, olcuDeger } from "./olcu.js";
import { gunEkle, tarihYaz } from "./ptf.js";
import { gunBul, trGunu } from "./ptfgun.js";

const EN_COK = 8, GUN = 7, KISA = ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"];
let u, secili = null, calisan = null;
const sonuclar = new Map();
export const bagla = (uygulama) => { u = uygulama; };
const gunAdi = (t) => `${KISA[new Date(t + "T00:00Z").getUTCDay()]} ${t.slice(8)}.${t.slice(5, 7)}`, ilkGun = (x) => x.kayit.bas.slice(0, 10), yuzde = (x) => `%${sayi(100 * x, 1)}`;

// Aynı santralin aynı günden başlayan planı bir kez saklanır; o gün başlamadan yapılan son plan geçerlidir
export function sakla(ad, kayit) {
  const p = u.proje(), l = p.haftalar ??= [], kalan = l.filter((x) => x.ad !== ad || ilkGun(x) !== kayit.bas.slice(0, 10)), ayni = kalan.filter((x) => x.ad === ad);
  p.haftalar = [...kalan.filter((x) => x.ad !== ad), ...ayni.slice(-(EN_COK - 1)), { ad, yapildi: new Date().toISOString(), kayit }];
  u.kayitDegisti();
}

// Kesinleşen fiyat; ön fiyat ve uydurma geçmiş sayılmaz
const gercekFiyat = (g) => { const p = u.proje().ptf; return !p || p.sentetik || p.on_gun === g ? null : gunBul(p, g); };
function girdi(x) {
  const ilk = ilkGun(x), gunler = Array.from({ length: GUN }, (_, i) => gunEkle(ilk, i)), i = u.proje().santraller.findIndex((s) => s.ad === x.ad), gunluk = u.proje().tesisler?.[i]?.isletme?.gunluk ?? [];
  return { kayit: x.kayit, ptf: gunler.map(gercekFiyat), onceki_ptf: gunler.map((g) => gercekFiyat(gunEkle(g, -GUN))), uretim_mw: gunler.map((g) => gunluk.find((d) => d.tarih === g)?.gercek_mw ?? null) };
}
// Son günün fiyatı bir gün önce açıklanır: haftanın bittiğine takvim de bakar
const sureDoldu = (x) => gunEkle(ilkGun(x), GUN) <= trGunu(), biten = (x, g = girdi(x)) => sureDoldu(x) && g.ptf.every(Boolean);
export const bitenHaftalar = () => (u.proje().haftalar ?? []).filter((x) => biten(x));
function hesapla(k, g, x) {
  if (calisan) return;
  calisan = k;
  setTimeout(u.dene(async () => {
    try { sonuclar.set(k, await u.istek("hafta_karnesi", g)); if (sonuclar.size > 20) sonuclar.delete(sonuclar.keys().next().value); if (biten(x, g)) u.bildir(`${x.ad}: haftanın karnesi hazır.`); }
    catch (e) { if (!e.gecis && !e.durduruldu) sonuclar.set(k, { hata: e.message }); }
    finally { calisan = null; if (u.gorunum() === "karne") await u.ciz(); }
  }), 0);
}

function gelirKarti(r) {
  const g = r.gelir, kopya = g.kopya_tl === null ? null : g.plan_tl - g.kopya_tl;
  return [h("div", { class: "olculer", id: "hafta-karne-gelir" }, olcu("Planın beklediği gelir", ...birimIkili(g.beklenen_tl, "TL")), olcu("Aynı planın gerçek fiyatla geliri", ...birimIkili(g.plan_tl, "TL")), g.en_iyi_tl !== null && [olcu("Fiyat önceden bilinseydi", ...birimIkili(g.en_iyi_tl, "TL")), olcu("Kaçan gelir", ...birimIkili(g.kacan_tl, "TL"))], g.uretim_tl !== null && olcu("Gerçek üretimin geliri", ...birimIkili(g.uretim_tl, "TL"))),
    h("p", {}, g.yakalanan === null ? "" : `Plan, bu haftadan alınabilecek gelirin ${yuzde(g.yakalanan)} kadarını getirirdi. `, kopya === null ? "" : Math.abs(kopya) < 1 ? "Geçen haftanın fiyatını kopyalamak aynı geliri verirdi." : kopya > 0 ? `Geçen haftanın fiyatını kopyalayarak yapılan plandan ${birimli(kopya, "TL")} fazla.` : `Geçen haftanın fiyatını kopyalayarak yapılan plan ${birimli(-kopya, "TL")} daha fazla getirirdi.`),
    g.en_iyi_tl === null ? bilgi("Gerçek fiyatla karşılaştırılacak plan süre içinde bulunamadı. Kaçan gelir bu yüzden bilinmiyor.") : not([g.aralik === null ? "Fiyat önceden bilinseydi sayısı, bulunan en iyi plandır; daha iyisi olmadığı kanıtlanmadı." : `Bulunan en iyi plandan daha iyisi varsa en çok ${yuzde(g.aralik)} fazla getirir.`, g.fazla_su_hm3 > 0.005 && `O plan gölde sizinkinden ${birimli(g.fazla_su_hm3, "hm³", 2)} fazla su da bırakır; bu suyun değeri kaçan gelire eklenmedi.`].filter(Boolean).join(" "))];
}
function gunTablosu(r) {
  const tl = (x) => x === null ? "" : olcuDeger(x, "TL"), fy = (x) => x === null ? "" : olcuDeger(x, "TL/MWh"), uretim = r.gunler.some((x) => x.uretim_tl !== null);
  const bas = ["Gün", "Tahmin TL/MWh", "Gerçek TL/MWh", "Yanılma TL/MWh", "Bilinen", "Plan MWh", "Beklenen TL", "Gerçekte TL", ...(uretim ? ["Üretilen MWh", "Satılan TL"] : [])];
  return h("div", { class: "tablo", id: "hafta-karne-gun" }, h("table", {}, h("thead", {}, h("tr", {}, bas.map((x) => h("th", {}, basligi(x))))), h("tbody", {}, r.gunler.map((x) => h("tr", {}, [gunAdi(x.tarih), fy(ort(x.tahmin)), x.gercek ? fy(ort(x.gercek)) : "bekleniyor", fy(x.mae), x.pahali === null ? "" : sayi(x.pahali), sayi(x.plan_mwh, 1), tl(x.plan_tl), tl(x.gercek_tl), ...(uretim ? [x.uretim_mwh === null ? "" : sayi(x.uretim_mwh, 1), tl(x.uretim_tl)] : [])].map((y) => h("td", {}, y)))))));
}
export function haftaKarti() {
  const l = (u.proje().haftalar ?? []).toSorted((a, b) => a.kayit.bas < b.kayit.bas ? 1 : -1), ad = "Haftalık planın karnesi";
  if (!l.length) return kart(ad, h("p", {}, "Piyasa fiyatları ekranında haftayı optimize edince plan burada saklanır. Hafta bitince gerçek fiyatla karşılaştırılır: tahmin ne kadar tuttu, ne kadar gelir kaçtı?"), h("div", { class: "ust" }, h("button", { class: "ana", onclick: () => u.git("piyasa") }, "Haftayı optimize etmeye git")));
  const no = (x) => `${x.ad}|${x.kayit.bas}`, varsayilan = l.find((x) => x.ad === u.proje().santraller[u.secili()].ad && biten(x)) ?? l.find((x) => biten(x)) ?? l[0], x = l.find((y) => no(y) === secili) ?? varsayilan;
  const g = girdi(x), k = JSON.stringify([u.projeNo(), no(x), x.yapildi, g.ptf, g.onceki_ptf, g.uretim_mw, sureDoldu(x)]), r = sonuclar.get(k), ilk = ilkGun(x), bekleyen = g.ptf.filter((d) => !d).length;
  if (!r) hesapla(k, g, x);
  const sec = h("select", { id: "hafta-karne-sec", onchange: () => { secili = sec.value; u.ciz(); } }, l.map((y) => h("option", { value: no(y), selected: y === x }, `${tarihYaz(ilkGun(y))} haftası, ${y.ad}${biten(y) ? "" : " (sürüyor)"}`)));
  return kart(ad, h("div", { class: "ust" }, h("label", { for: "hafta-karne-sec" }, "Plan"), sec, not(`Plan ${new Date(x.yapildi).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" })} yapıldı.`)),
    !r ? h("p", { class: "bilgi suruyor" }, "Karne hesaplanıyor. Biten haftada en iyi plan da arandığı için bir dakikayı bulabilir.") : r.hata ? h("p", { class: "bilgi hata" }, r.hata) : [
      r.gelir ? gelirKarti(r) : !bekleyen ? bilgi(`Bütün fiyatlar açıklandı, ama hafta ${tarihYaz(gunEkle(ilk, GUN - 1))} gecesi bitiyor. Kaçan gelir ertesi gün hesaplanır.`) : bilgi(`${tarihYaz(ilk)} ile ${tarihYaz(gunEkle(ilk, GUN - 1))} arasındaki 7 günün ${sayi(bekleyen)} gününde kesin fiyat yok. Kaçan gelir, bütün günlerin fiyatı gelince hesaplanır; EPİAŞ'tan güncelleyin veya dosya seçin.`),
      r.ozet.gun > 0 && h("p", {}, `Fiyat tahmini bir saatte ortalama ${birimli(r.ozet.mae, "TL/MWh")} yanıldı${Math.abs(r.ozet.sapma) > 0.2 * r.ozet.mae ? ` ve genelde ${r.ozet.sapma > 0 ? "yüksek" : "düşük"} kaldı` : ""}. Günün en pahalı 8 saatinden ortalama ${sayi(r.ozet.pahali, 1)} tanesini bildi.`),
      gunTablosu(r), not("Tahmin ve gerçek, günün ortalama fiyatıdır. Bilinen: en pahalı 8 saatten kaçının doğru tahmin edildiği. Beklenen ve gerçekte: planlanan üretimin tahmin edilen ve gerçek fiyatla satışı.")],
    h("details", {}, h("summary", {}, "Kaçan gelir nasıl hesaplanır?"), h("p", {}, "Üç plan aynı gerçek fiyatla satılır: sizin planınız, geçen haftanın fiyatını kopyalayarak yapılan plan ve gerçek fiyatı önceden bilen plan. Üçü de aynı suyu kullanır, göle aynı seviyede başlar, en az aynı seviyede bitirir ve aynı ünite kurallarına uyar. Kaçan gelir, en iyi plan ile sizin planınızın farkıdır; fiyatı kimse önceden bilemeyeceği için sıfıra inmesi beklenmez."), not("Gelen su, planda beklenen sudur. Haftalık gelirden açma kapama gideri düşülür, günlük satışlardan düşülmez. Dengesizlik bedeli bu hesapta yoktur; o, Plan ve gerçek ekranındadır.")));
}
export function ekran() {
  const [ust, ...kalan] = karneEkrani();
  return [ust, haftaKarti(), h("h2", { class: "bolum" }, "Günlük fiyat tahmininin karnesi"), ...kalan];
}
