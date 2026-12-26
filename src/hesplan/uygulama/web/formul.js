// Sağ paneldeki formül kartları: denklem, seçili saatte plandaki girdiler ve sonuç, kaynak ve test.
// Sayı üretmez; değerler motordan (hesplan/formuller.py) gelir. Kurallar: docs/kararlar/0032-formul-kayitlari.md
import { bilgi, not } from "./ekranlar.js";
import { h, sayi } from "./grafik.js";

let u, canli = null;
const saatler = new WeakMap(), izler = new WeakMap(), aciklar = new Set(["HES-GUC-01", "HES-GUC-02"]);  // sonuç kaydı → seçili adım, hesap izleri
export function bagla(uygulama) { u = uygulama; }

const TUR = { olcum: "Ölçüm", tahmin: "Tahmin", varsayim: "Varsayım", sentetik: "Sentetik", girdi: "Girdi", hesap: "Hesap", sabit: "Sabit" };
const deger = (x) => x == null ? "kullanılmadı" : x === 0 ? "0" : Math.abs(x) < 1e-3 ? x.toPrecision(3).replace(".", ",") : sayi(x, Math.max(0, 5 - String(Math.trunc(Math.abs(x))).length)).replace(/(,\d*?)0+$/, "$1").replace(/,$/, "");
export const simge = (x) => x.split(/_(\p{L}+)/u).map((p, j) => j % 2 ? h("sub", {}, p) : p);  // Q_g: alt simge
const enKazancli = (g) => g.reduce((a, x, k) => x > g[a] ? k : a, 0);
const kaynakTuru = (tur, kaynaklar) => tur === "fiyat" ? kaynaklar.find((k) => ["Fiyat", "PTF"].includes(k[1]))?.[0] ?? "girdi" : tur === "su" ? kaynaklar.find((k) => k[1].startsWith("Gelen su"))?.[0] ?? "girdi" : tur;

function kart(k, satir, kaynaklar) {
  const [ad, , birim] = k.sonuc;
  const el = h("details", { class: "formul", id: `f-${k.kimlik}`, open: aciklar.has(k.kimlik), ontoggle: () => { if (el.open) aciklar.add(k.kimlik); else aciklar.delete(k.kimlik); } },
    h("summary", {}, h("b", {}, k.ad), satir && h("span", { class: "deger" }, simge(ad), ` = ${deger(satir.sonuc)} ${birim}`)),
    h("code", {}, simge(satir?.denklem ?? k.denklem)),
    satir && h("table", {}, h("tbody", {}, k.degiskenler.map(([s, ad, b, tur], j) => { const t = kaynakTuru(tur, kaynaklar); return h("tr", {}, h("td", {}, simge(s)), h("td", {}, ad), h("td", {}, `${deger(satir.degerler[j])} ${satir.degerler[j] == null ? "" : b}`), h("td", {}, h("span", { class: `etiket ${t}` }, TUR[t]))); }))),
    satir && h("p", { class: satir.tutuyor ? "tutar" : "bilgi hata" }, satir.yerine === null ? `Plandaki değer ${deger(satir.sonuc)} ${birim}.` : satir.tutuyor ? `Plandaki değer ${deger(satir.sonuc)} ${birim}. Sayılar yerine konunca aynısı çıkıyor.` : `Plandaki değer ${deger(satir.sonuc)}, sayılar yerine konunca ${deger(satir.yerine)} ${birim} çıkıyor. Tutmuyor; kayıt değişmiş veya başka sürümle hesaplanmış olabilir.`),
    satir?.not && h("p", {}, satir.not),
    h("small", {}, k.gecerlilik), h("small", {}, `Kaynak: ${k.kaynak}. docs/kararlar/${k.belge}`), h("small", { class: "yer" }, `${k.kimlik}: ${k.islevler.join(", ")}`),
    h("small", {}, `Bağımsız test: ${k.testler.map((t) => t.split("::")[1]).join("; ")}`));
  return el;
}

export function formulSekmesi() {
  const s = u.sonuc(), kayitlar = u.acilis().formuller, aciklama = not("Yalnız hesap motorunun gerçekten kullandığı formüller yazılır. Öbür konuların formülleri kendi ekranlarındadır.");
  canli = null;
  if (!s.veri || !s.proje) return [h("h2", {}, "Planın formülleri"), bilgi("Plan hesaplanınca her formülün girdileri ve sonucu burada sayılarla görünür."), kayitlar.map((k) => kart(k, null, [])), aciklama];
  const i = Math.min(u.secili(), s.veri.santraller.length - 1), r = s.veri.santraller[i], kutu = h("div", { id: "formul-kartlari" }), zaman = h("b", {}), motorIzi = s.veri.kunye?.motor?.parmak_izi;
  const surgu = h("input", { type: "range", id: "formul-saat", min: 0, max: r.guc.length - 1, "aria-label": "Formüllerin saati", oninput: () => sec(+surgu.value) });
  let sayac;
  const goster = (iz) => {
    const satirlar = new Map(iz.satirlar.map((x) => [x.kimlik, x])), yok = kayitlar.filter((k) => !satirlar.has(k.kimlik));
    kutu.replaceChildren(...kayitlar.filter((k) => satirlar.has(k.kimlik)).map((k) => kart(k, satirlar.get(k.kimlik), s.kaynaklar)),
      ...(yok.length ? [h("details", { class: "formul-yok" }, h("summary", {}, `Bu saatte kullanılmayan formüller (${yok.length})`), yok.map((k) => kart(k, null, [])))] : []));
  };
  function sec(t) {
    saatler.set(s.veri, t); surgu.value = t; zaman.textContent = s.veri.zaman[t]; clearTimeout(sayac);
    if (!izler.has(s.veri)) izler.set(s.veri, new Map());
    const saklanan = izler.get(s.veri), anahtar = `${i}/${t}`;
    if (saklanan.has(anahtar)) return goster(saklanan.get(anahtar));
    sayac = setTimeout(async () => {
      try { const iz = await u.istek("hesap_izi", { proje: s.proje, sonuc: s.veri, santral: i, adim: t }); saklanan.set(anahtar, iz); if (+surgu.value === t) goster(iz); }
      catch (e) { kutu.replaceChildren(h("p", { class: "bilgi hata" }, `Formüllerin sayıları alınamadı: ${e.message}`)); }
    }, 120);
  }
  canli = { veri: s.veri, sec };
  sec(Math.min(saatler.get(s.veri) ?? enKazancli(r.gelir), r.guc.length - 1));
  return [h("h2", {}, "Planın formülleri"), s.durum === "eski" && bilgi("Sayılar ekrandaki eski sonuca aittir."),
    motorIzi !== u.acilis().motor.parmak_izi && h("p", { class: "bilgi", id: "formul-motor" }, `${motorIzi ? "Bu kayıt başka bir hesap motoru sürümüyle çözüldü." : "Bu kaydın hangi motorla çözüldüğü yazılmamış."} Kartlar mevcut motorla geriye dönük kontroldür, orijinal hesabın izi değildir.`), h("div", { class: "formul-saat" }, h("span", {}, `${r.ad}, `, zaman), surgu), kutu, aciklama];
}
// Sonuç ekranında seçilen saat paneldeki formüllere de geçer
export function saatSec(veri, t) {
  if (canli?.veri === veri && document.getElementById("formul-saat")) canli.sec(t); else saatler.set(veri, t);
}
