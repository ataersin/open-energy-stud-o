// Tasarım denetimi: yeni santralin borusu, türbini, savağı ve gövdesi birbirini tutuyor mu?
// Hesap tasarim_denetimi.py'de. Kurallar: docs/kararlar/0067-tasarim-denetimi.md
import { EKRANLAR, yol } from "./baslangic.js";
import { gucAl, hesapGirdisi, kart, not, tesis } from "./ekranlar.js";
import { h } from "./grafik.js";
import { taskinGirdisi } from "./taskin.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
function girdi(i) {
  const t = tesis(i), { olay, yuk, ...dinamik } = t.dinamik ?? {};
  return { hesap: hesapGirdisi(i), dinamik, govde: t.govde ?? {}, taskin: taskinGirdisi(i) };
}
export const satirlar = async (i = u.secili()) => (await u.istek("tasarim_denetimi", girdi(i))).satirlar;

// Uygunsuz ölçüleri değiştirir; yapılan değişikliklerin listesini döndürür
export async function tuttur(i = u.secili()) {
  const g = girdi(i), once = JSON.stringify(g), r = await u.istek("tasarim_tuttur", g);
  if (JSON.stringify(girdi(i)) !== once) throw new Error("Santral bu sırada değişti. Yeniden deneyin.");
  if (!r.degisen.length) return r.degisen;
  u.degistir((p) => {
    const t = tesis(i), m = p.santraller[i].santral.makine;
    if (r.makine.boru_capi_m) { m.boru_capi_m = r.makine.boru_capi_m; if (t.boru_onerisi) t.boru_onerisi.cap_m = m.boru_capi_m; }
    if (Object.keys(r.dinamik).length) { Object.assign(t.dinamik ??= {}, r.dinamik); (t.boru ??= {}).kapanma_s = r.dinamik.kapanma_s; }
    Object.assign(t.taskin, r.taskin); Object.assign(t.baraj, r.baraj);
    t.tasarim_notu = r.degisen;
  });
  await gucAl(u.proje().santraller[i]);
  return r.degisen;
}

const DURUM = { true: ["tamam", "Uygun"], false: ["eksik", "Uygun değil"], null: ["kontrol", "Hesaplanmadı"] };
export function denetimKarti() {
  if (yol() !== "kur" || u.proje().taslak) return null;
  const i = u.secili(), yer = h("div", {}, not("Denetleniyor"));
  satirlar(i).then((l) => {
    const kotu = l.filter((x) => x.tamam === false).length, eksik = l.filter((x) => x.tamam === null).length, notlar = tesis(i).tasarim_notu;
    yer.replaceChildren(...[
      h("p", { class: kotu || eksik ? "bilgi" : "bilgi iyi" }, kotu ? `${kotu} satır sınırın dışında. Bu hâliyle tasarım yapılabilir sayılmaz.` : eksik ? `${eksik} satır hesaplanamadı. Tasarımın uygun olup olmadığı bu girdilerle söylenemez.` : "Bakılan bütün satırlar sınırın içinde."),
      h("div", { class: "tablo" }, h("table", { id: "tasarim-denetimi" }, h("thead", {}, h("tr", {}, ["Neye bakıldı", "Bu tasarımda", "Sınır", "Sonuç", ""].map((x) => h("th", { class: "yazi" }, x)))), h("tbody", {}, l.map((x) => h("tr", { "data-tamam": String(x.tamam) }, h("td", { class: "yazi genis" }, x.ad, x.neden && h("small", { class: "not" }, ` ${x.neden}`)), h("td", { class: "yazi" }, x.deger), h("td", { class: "yazi" }, x.sinir), h("td", {}, h("span", { class: `durum-im ${DURUM[x.tamam][0]}` }, DURUM[x.tamam][1])), h("td", {}, h("button", { class: "sade", "aria-label": `${EKRANLAR[x.ekran]} ekranını aç`, onclick: () => u.git(x.ekran) }, "Aç"))))))),
      kotu > 0 && h("div", { class: "ust" }, h("button", { class: "ana", onclick: u.dene(async () => { const d = await u.beklerken(tuttur(i)); await u.ciz(); u.bildir(d.length ? `Değişti: ${d.join("; ")}.` : "Uygulama bu satırları kendisi düzeltemedi. Ölçüleri ekranlarından değiştirin."); }) }, "Uygunsuzları düzelt"), h("span", { class: "not" }, "Boru çapı, kapanma süresi, savak ve gövde ölçüsü değişir. Geri al ile dönülür.")),
      notlar?.length > 0 && h("details", {}, h("summary", {}, "Uygulamanın seçtiği ölçüler"), h("ul", {}, notlar.map((x) => h("li", {}, x)))),
      not("Bu bir ön tasarım denetimidir. Volanın ve savak kapaklarının bedeli yatırım tutarına katılmaz."),
    ].filter(Boolean));
  }).catch((e) => yer.replaceChildren(h("p", { class: "bilgi hata" }, e.message)));
  return kart("Tasarım denetimi", yer);
}
