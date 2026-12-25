// Çalıştırma geçmişi: biten her hesabın zamanı, süresi ve başlıca sonuçları.
// Özet projeyle saklanır; girdilerin tam kopyası yalnız uygulama açıkken bellekte durur.
import { baslik, kart, not } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const EN_COK = 200, EN_COK_GIRDI = 60, MN = 1e6;
const TURLER = { takvim: "Üretim planı", fizibilite: "Kârlılık", tasarim: "Boyut taraması", calistir: "Simülasyon" };
// ad: [başlık, birim, basamak]
const OLCULER = { enerji_mwh: ["Üretim", "MWh", 0], gelir_mn: ["Gelir", "mn TL", 2], yatirim_mn: ["Yatırım", "mn TL", 0], npv_mn: ["NPV", "mn TL", 1], irr: ["İç verim", "%", 1], guc_mw: ["Güç", "MW", 1], son_hacim_hm3: ["Dönem sonu göl", "hm³", 2] };
const OZETLE = {
  takvim: (r) => ({ enerji_mwh: r.sonuc.ozet.enerji_mwh, gelir_mn: r.sonuc.ozet.gelir_tl / MN, son_hacim_hm3: r.gunler.at(-1).son_hacim_hm3 }),
  calistir: (r) => ({ enerji_mwh: r.ozet.enerji_mwh, gelir_mn: r.ozet.gelir_tl / MN }),
  fizibilite: (r) => ({ enerji_mwh: r.enerji_mwh, gelir_mn: r.gelir_tl / MN, yatirim_mn: r.yatirim_tl / MN, npv_mn: r.ekonomi.npv_tl / MN, irr: r.ekonomi.irr === null ? null : 100 * r.ekonomi.irr }),
  tasarim: (r) => r.en_iyi ? { guc_mw: r.en_iyi.guc_mw, enerji_mwh: r.en_iyi.enerji_mwh, yatirim_mn: r.en_iyi.yatirim_tl / MN, npv_mn: r.en_iyi.npv_tl / MN, irr: r.en_iyi.irr === null ? null : 100 * r.en_iyi.irr } : null,
};
const girdiler = new Map(), secilen = new Set();  // girdiler: koşu kimliği -> girdinin JSON metni

export const izlenir = (islem) => islem in OZETLE;
export function ekle(islem, veri, sonuc, sure_s, girdi) {
  const olcu = OZETLE[islem](sonuc);
  if (!olcu) return;
  const p = u.proje(), liste = p.kosular ??= [], senaryo = p.senaryolar.find((s) => s.id === p.senaryo);
  const k = { id: crypto.randomUUID(), zaman: new Date().toISOString(), tur: islem, santral: islem === "calistir" ? p.santraller.map((s) => s.ad).join(", ") : p.santraller[u.secili()].ad, ...(islem === "takvim" ? { gun: veri.gun, baslangic: veri.baslangic } : {}), senaryo: senaryo.ad, sure_s: +sure_s.toFixed(1), olcu, not: "" };
  liste.push(k); girdiler.set(k.id, girdi);
  if (liste.length > EN_COK) liste.splice(0, liste.length - EN_COK);
  if (girdiler.size > EN_COK_GIRDI) girdiler.delete(girdiler.keys().next().value);
}

const zaman = (z) => new Date(z).toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const adi = (k) => k.tur === "takvim" ? `${TURLER.takvim}, ${k.gun === 1 ? "24 saat" : `${k.gun} gün`}` : TURLER[k.tur];
const yaz = (k, o) => k.olcu[o] == null ? "" : sayi(k.olcu[o], OLCULER[o][2]);
export function ekran() {
  const liste = (u.proje().kosular ?? []).toReversed(), sutunlar = Object.keys(OLCULER).filter((o) => liste.some((k) => k.olcu[o] != null));
  for (const id of secilen) if (!liste.some((k) => k.id === id)) secilen.delete(id);
  const kiyas = h("div", { id: "kosu-kiyas" }), kiyasDugme = h("button", { disabled: secilen.size !== 2, onclick: u.dene(() => karsilastir(liste.filter((k) => secilen.has(k.id)).toReversed(), kiyas)) }, "Seçilen ikisini karşılaştır");
  const satir = (k) => {
    const kutu = h("input", { type: "checkbox", checked: secilen.has(k.id), "aria-label": `${adi(k)}, ${zaman(k.zaman)} seç`, onchange: () => { if (kutu.checked) secilen.add(k.id); else secilen.delete(k.id); kiyasDugme.disabled = secilen.size !== 2; } });
    const notu = h("input", { value: k.not, maxlength: 80, placeholder: "Not", "aria-label": `${adi(k)}, ${zaman(k.zaman)} notu`, onchange: () => { k.not = notu.value.trim(); u.degisti(); } });
    return h("tr", {}, h("td", {}, kutu), h("td", { class: "yazi" }, zaman(k.zaman)), h("td", { class: "yazi" }, adi(k)), h("td", { class: "yazi" }, k.santral), h("td", { class: "yazi" }, k.senaryo), sutunlar.map((o) => h("td", {}, yaz(k, o))), h("td", {}, `${sayi(k.sure_s, 1)} sn`), h("td", { class: "yazi" }, notu),
      h("td", {}, girdiler.has(k.id) && h("button", { class: "sade", onclick: u.dene(() => u.girdiyeDon(girdiler.get(k.id), `${adi(k)}, ${zaman(k.zaman)}`)) }, "Girdilerine dön")));
  };
  return [baslik("gunici", "Çalıştırma geçmişi", kiyasDugme),
    not("Biten her hesap buraya yazılır ve projeyle saklanır. Uygulama açıkken yapılan hesapların girdilerine dönülebilir; kapattıktan sonra yalnız sonuç özeti kalır."), kiyas,
    kart(null, liste.length ? h("div", { class: "tablo" }, h("table", { id: "kosular" }, h("thead", {}, h("tr", {}, h("th", {}), ["Zaman", "Hesap", "Santral", "Senaryo"].map((x) => h("th", { class: "yazi" }, x)), sutunlar.map((o) => h("th", {}, `${OLCULER[o][0]} ${OLCULER[o][1]}`)), h("th", {}, "Süre"), h("th", { class: "yazi" }, "Not"), h("th", {}))), h("tbody", {}, liste.map(satir)))) : not("Henüz hesap yapılmadı. Çalıştır düğmesine basın."))];
}
async function karsilastir([a, b], yer) {
  const olculer = Object.keys(OLCULER).filter((o) => a.olcu[o] != null || b.olcu[o] != null), ga = girdiler.get(a.id), gb = girdiler.get(b.id);
  const fark = (o) => { if (a.olcu[o] == null || b.olcu[o] == null) return ["", ""]; const d = b.olcu[o] - a.olcu[o]; return [`${d > 0 ? "+" : ""}${sayi(d, OLCULER[o][2])}`, OLCULER[o][1] !== "%" && Math.abs(a.olcu[o]) > 1e-9 ? `%${sayi(100 * d / Math.abs(a.olcu[o]), 1)}` : ""]; };
  const farklar = ga && gb ? await u.istek("senaryo_farki", { once: JSON.parse(ga), sonra: JSON.parse(gb) }) : null;
  yer.replaceChildren(kart("Karşılaştırma", h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["", `${adi(a)}, ${zaman(a.zaman)}`, `${adi(b)}, ${zaman(b.zaman)}`, "Fark", "Oran"].map((x) => h("th", {}, x)))), h("tbody", {}, olculer.map((o) => h("tr", {}, h("td", {}, `${OLCULER[o][0]} (${OLCULER[o][1]})`), h("td", {}, yaz(a, o)), h("td", {}, yaz(b, o)), fark(o).map((x) => h("td", {}, x))))))),
    h("h3", {}, "Farklı girdiler"), !farklar ? not("Bu çalıştırmalardan birinin girdileri bellekte yok, yalnız sonuçları karşılaştırıldı.") : farklar.length ? h("div", { class: "tablo" }, h("table", {}, h("thead", {}, h("tr", {}, ["Yer", "Girdi", "Önce", "Sonra", "Birim"].map((x, i) => h("th", { class: i < 2 ? "yazi" : null }, x)))), h("tbody", {}, farklar.map((f) => h("tr", {}, h("td", { class: "yazi" }, f.yer), h("td", { class: "yazi" }, f.ad), h("td", {}, f.once), h("td", {}, f.sonra), h("td", {}, f.birim)))))) : not("Girdileri aynı.")));
}

// Senaryoların plan ve kârlılık sonuçları yan yana: her senaryonun aynı türdeki son çalıştırması
export function planKiyasi(senaryolar) {
  const liste = (u.proje().kosular ?? []).filter((k) => k.tur !== "calistir" && k.santral === u.proje().santraller[u.secili()].ad), turler = [...new Set(liste.map(adi))];
  const bolum = turler.map((tur) => { const son = senaryolar.map((s) => liste.findLast((k) => adi(k) === tur && k.senaryo === s)); return [tur, son]; }).filter(([, son]) => son.filter(Boolean).length > 1);
  if (!bolum.length) return kart("Plan ve kârlılık sonuçları", not("Senaryoları açıp aynı hesabı çalıştırın (örneğin Kârlılık). Sonuçları burada yan yana görünür."));
  return kart("Plan ve kârlılık sonuçları", h("div", { class: "tablo" }, h("table", { id: "plan-kiyasi" }, h("thead", {}, h("tr", {}, h("th", { class: "yazi" }, "Sonuç"), senaryolar.map((s) => h("th", {}, s)))), h("tbody", {}, bolum.flatMap(([tur, son]) => [
    h("tr", { class: "ara" }, h("td", { class: "yazi" }, h("b", {}, tur)), son.map((k) => h("td", {}, k ? zaman(k.zaman) : "yapılmadı"))),
    ...Object.keys(OLCULER).filter((o) => son.some((k) => k?.olcu[o] != null)).map((o) => { const ilk = son[0]?.olcu[o]; return h("tr", {}, h("td", { class: "yazi" }, `${OLCULER[o][0]} (${OLCULER[o][1]})`), son.map((k, i) => { const x = k?.olcu[o], f = i && x != null && ilk != null && OLCULER[o][1] !== "%" && Math.abs(ilk) > 1e-9 ? 100 * (x - ilk) / Math.abs(ilk) : null; return h("td", {}, k ? yaz(k, o) : "", f !== null && Math.abs(f) >= 0.05 && h("small", {}, ` ${f > 0 ? "+" : "−"}%${sayi(Math.abs(f), 1)}`)); })); })])))),
    not("Her senaryonun o türdeki son çalıştırmasıdır. Sonradan değiştirilen girdiler için hesabı yineleyin; yüzdeler ilk senaryoya göredir."));
}
