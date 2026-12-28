// Çalışma alanı: açık ekranların sekmeleri ve yan yana ikinci ekran.
import { AYNI_EKRAN, EKRANLAR } from "./baslangic.js";
import { h } from "./grafik.js";

const $ = (secici) => document.querySelector(secici);
const EN_COK = 9, YANDA_OLMAZ = ["baslangic", "harita"];  // harita tek bir tuvale çizer, iki yerde açılamaz
let u, ekranCiz, acik = [], yan = null, sonGorunum = null, sira = 0, sayac;

export function bagla(uygulama, cizici) { u = uygulama; ekranCiz = cizici; }
export function sifirla() { acik = []; yan = null; sonGorunum = null; }
export const yanAcik = () => yan !== null;

const yanaUygun = (e) => e && !YANDA_OLMAZ.includes(e);
export function yanDegistir() {
  if (yan) yan = null;
  else yan = acik.toReversed().find((e) => e !== u.gorunum() && yanaUygun(e)) ?? (u.gorunum() === "genel" ? "takvim" : "genel");
  u.ciz();
}
function kapat(ekran) {
  const i = acik.indexOf(ekran);
  acik = acik.filter((e) => e !== ekran);
  if (ekran === u.gorunum()) u.git(acik[Math.min(i, acik.length - 1)] ?? "genel"); else cubukCiz();
}
// Ana ekran değişince çağrılır
export function ziyaret(ekran) {
  if (yan === ekran) yan = yanaUygun(sonGorunum) && sonGorunum !== ekran ? sonGorunum : null;
  sonGorunum = ekran;
  // Aynı ekranın iki hâli (saatlik plan, ünite kurallı plan) tek sekmedir
  const asil = (e) => AYNI_EKRAN[e] ?? e, ayni = acik.findIndex((e) => e !== ekran && asil(e) === asil(ekran));
  if (ayni >= 0) acik[ayni] = ekran;
  if (EKRANLAR[ekran] && !acik.includes(ekran)) acik.push(ekran);
  while (acik.length > EN_COK) acik.splice(acik.findIndex((e) => e !== ekran), 1);
  cubukCiz();
}
function cubukCiz() {
  const cubuk = $("#sekmeler"), simdi = u.gorunum(), odak = cubuk.contains(document.activeElement) && document.activeElement.dataset.sekme;
  cubuk.hidden = simdi === "baslangic";
  const gez = (o) => { const d = { ArrowRight: 1, ArrowLeft: -1 }[o.key]; if (d) { o.preventDefault(); u.git(acik[(acik.indexOf(o.target.dataset.sekme) + d + acik.length) % acik.length]); } };
  cubuk.replaceChildren(h("div", { role: "tablist", "aria-label": "Açık ekranlar", onkeydown: gez }, acik.map((e) => h("div", { class: "sekme" + (e === simdi ? " secili" : ""), role: "presentation", onauxclick: (o) => { if (o.button === 1) kapat(e); } },
    h("button", { role: "tab", "data-sekme": e, "aria-selected": String(e === simdi), tabindex: e === simdi ? 0 : -1, onclick: () => u.git(e) }, EKRANLAR[e]),
    acik.length > 1 && h("button", { class: "kapat", tabindex: -1, "aria-label": `${EKRANLAR[e]} sekmesini kapat`, onclick: () => kapat(e) }, "✕")))),
  h("button", { id: "yan-dugme", "aria-pressed": String(!!yan), title: "İkinci ekranı yan yana aç veya kapat (F6)", onclick: yanDegistir }, "Yan yana"));
  if (odak) cubuk.querySelector(`[data-sekme=${simdi}]`)?.focus();
}

// Yandaki ekran ana ekranla birlikte yenilenir
export async function yanCiz() {
  clearTimeout(sayac);
  const no = ++sira, eski = $("#yan"), gosterilen = yan;
  if (!yan || u.gorunum() === "baslangic" || u.proje().taslak) return eski?.remove();
  let icerik;
  try { icerik = await ekranCiz(yan); } catch (e) { icerik = [h("p", { class: "bilgi hata" }, e.message)]; }
  if (no !== sira) return;
  const sec = h("select", { "aria-label": "Yandaki ekran", onchange: () => { yan = sec.value; if (yan === u.gorunum()) yan = null; u.ciz(); } },
    Object.entries(EKRANLAR).filter(([e]) => !YANDA_OLMAZ.includes(e) && e !== u.gorunum()).map(([e, ad]) => h("option", { value: e, selected: e === yan }, ad)));
  const kap = eski ?? h("main", { id: "yan", role: "region", "aria-label": "Yandaki ekran" });
  const kaydir = kap.dataset.ekran === gosterilen ? kap.scrollTop : 0;
  kap.dataset.ekran = gosterilen;
  kap.replaceChildren(h("div", { class: "yan-bas" }, sec, h("button", { class: "kapat", "aria-label": "Yandaki ekranı kapat", onclick: yanDegistir }, "✕")), ...icerik.flat().filter(Boolean));
  if (!eski) $("#paneller").append(kap);
  // İki ekranda aynı adlı kutu varsa yandakinin kimliği değişir; etiketler kendi kutusunu göstersin
  for (const el of kap.querySelectorAll("[id]")) {
    if (document.querySelectorAll(`#${CSS.escape(el.id)}`).length < 2) continue;
    const yeni = `${el.id}-yan`;
    for (const l of kap.querySelectorAll(`[for="${CSS.escape(el.id)}"]`)) l.setAttribute("for", yeni);
    el.id = yeni;
  }
  kap.scrollTop = kaydir;
}
// Arka planda biten hesap yandaki ekranı da değiştirebilir
export function yanYenile() { if (yan) { clearTimeout(sayac); sayac = setTimeout(yanCiz, 60); } }
