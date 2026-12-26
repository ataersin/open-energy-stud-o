// Hücreleri düzenlenen küçük tablo: ok tuşları, Excel'den çok hücreli yapıştırma, satır ekleme ve silme.
import { h } from "./grafik.js";
import { sayiOku, sayiUyarisi } from "./sayioku.js";

// sutunlar: [{ad, birim, carpan}]; satirlar: [[sayı]]; yaz(satirlar) yeni değerleri alır, hata atarsa tablo eski hâline döner
export function izgaraTablo({ ad, sutunlar, satirlar, yaz, enAz = 2, sabit = false, dene }) {
  let veri = satirlar.map((r) => r.map((x, k) => x / (sutunlar[k].carpan ?? 1)));
  const govde = h("tbody", {}), metin = (x) => x === null ? "" : String(+x.toPrecision(8)).replace(".", ","), kutu = (i, j) => govde.rows[i]?.cells[j]?.querySelector("input");
  const kaydet = dene((yeni) => {
    if (yeni.some((r) => r.includes(null))) { veri = yeni; return; }  // yarım satır tamamlanınca yazılır
    try { yaz(yeni.map((r) => r.map((x, k) => +(x * (sutunlar[k].carpan ?? 1)).toPrecision(12)))); veri = yeni; } finally { ciz(); }
  });
  const oku = (m, i, j) => { const x = sayiOku(m); if (Number.isNaN(x)) throw new Error(`${i + 1}. satır, ${sutunlar[j].ad}: ${sayiUyarisi(m, `"${m}" bir sayı değil.`)}`); return x; };
  function ciz() {
    govde.replaceChildren(...veri.map((r, i) => h("tr", {}, r.map((x, j) => h("td", {}, h("input", { inputmode: "decimal", value: metin(x), "aria-label": `${i + 1}. satır ${sutunlar[j].ad}`, "data-i": i, "data-j": j }))),
      !sabit && h("td", {}, h("button", { type: "button", class: "sade", disabled: veri.length <= enAz, "aria-label": `${i + 1}. satırı sil`, onclick: () => kaydet(veri.filter((_, k) => k !== i)) }, "✕")))));
  }
  govde.addEventListener("change", dene((o) => { const { i, j } = o.target.dataset; let x; try { x = oku(o.target.value, +i, +j); } catch (e) { o.target.value = metin(veri[i][j]); throw e; } kaydet(veri.map((r, a) => a === +i ? r.map((y, b) => b === +j ? x : y) : r)); }));
  govde.addEventListener("focusin", (o) => o.target.select?.());
  govde.addEventListener("keydown", (o) => {
    const { i, j } = o.target.dataset ?? {}, d = { ArrowUp: [-1, 0], ArrowDown: [1, 0], Enter: [1, 0] }[o.key];
    if (i === undefined || !d) return;
    o.preventDefault(); const yeri = [+i + d[0], +j + d[1]]; o.target.blur(); kutu(...yeri)?.focus();
  });
  govde.addEventListener("paste", dene((o) => {
    const m = o.clipboardData.getData("text/plain").replace(/\r/g, "").replace(/\n$/, "");
    if (!/[\n\t]/.test(m)) return;
    o.preventDefault();
    const i0 = +o.target.dataset.i, j0 = +o.target.dataset.j, yeni = veri.map((r) => [...r]);
    m.split("\n").forEach((s, a) => s.split("\t").forEach((x, b) => {
      if (j0 + b >= sutunlar.length) throw new Error("Yapıştırılan veri tablodan geniş.");
      if (i0 + a >= yeni.length) { if (sabit) throw new Error(`Bu tablo ${veri.length} satırdır.`); yeni.push(sutunlar.map(() => null)); }
      yeni[i0 + a][j0 + b] = oku(x, i0 + a, j0 + b);
    }));
    kaydet(yeni); if (yeni.some((r) => r.includes(null))) ciz();
  }));
  ciz();
  return h("div", { class: "izgara-tablo", role: "group", "aria-label": ad }, h("table", {}, h("thead", {}, h("tr", {}, sutunlar.map((x) => h("th", {}, x.birim ? `${x.ad} (${x.birim})` : x.ad)), !sabit && h("th", {}))), govde),
    !sabit && h("button", { type: "button", class: "sade", onclick: () => { veri = [...veri, sutunlar.map(() => null)]; ciz(); kutu(veri.length - 1, 0).focus(); } }, "Satır ekle"));
}
