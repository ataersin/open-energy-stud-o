// Üretim planı ekranının ayar satırı: süre, zaman adımı ve ünite kuralları. Kurallar: docs/kararlar/0069-tek-plan-ekrani.md
import { h } from "./grafik.js";
import * as optimizasyon from "./optimizasyon.js";
import * as takvim from "./takvim.js";

let u;
export const bagla = (uygulama) => { u = uygulama; };
const SURELER = [[1, "Günlük"], [3, "3 günlük"], [7, "Haftalık"], [30, "Aylık"]], ADIMLAR = [15, 20, 30, 60];
const ertesi = (gun) => new Date(Date.parse(gun + "T00:00Z") + 864e5).toISOString().slice(0, 10);
const degis = (is) => { u.degistir(is); u.ciz(); };

// Süre ve başlangıç korunur; kurallı plan bu adımla o kadar uzağı çözemiyorsa süre kısalır ve söylenir
async function kurallariAc(adim) {
  const p = takvim.varsayilan(), gun = Math.min(p.gun, optimizasyon.EN_COK_GUN[adim]);
  u.degistir(() => { Object.assign(optimizasyon.ayar(), { adim_dk: adim, gun }); });
  optimizasyon.basla(p.baslangic);
  await u.git("optimizasyon");
  if (gun < p.gun) u.bildir(`Ünite kurallarıyla, ${adim} dakikalık adımda en çok ${gun} gün çözülür. Süre ${gun} güne indi.`);
}
// Kuralsız plan gece yarısı başlar ve dört süreden biriyle çözülür
async function kurallariKapat() {
  const a = optimizasyon.ayar(), bas = optimizasyon.baslangic(), gun = SURELER.find(([g]) => g >= a.gun)[0], ilk = bas.endsWith("T00:00") ? bas.slice(0, 10) : ertesi(bas.slice(0, 10));
  u.degistir(() => { Object.assign(takvim.varsayilan(), { gun, baslangic: ilk }); });
  await u.git("takvim");
  if (gun !== a.gun || !bas.startsWith(ilk)) u.bildir(`Ünite kuralları olmadan plan ${ilk.split("-").reverse().join(".")} 00:00'da başlar ve ${gun} gün sürer.`);
}
export function planSecimi(kuralli) {
  const a = kuralli ? optimizasyon.ayar() : { gun: takvim.varsayilan().gun, adim_dk: 60 }, enCok = kuralli ? optimizasyon.EN_COK_GUN[a.adim_dk] : 30;
  const grup = (ad, liste) => h("div", { class: "plan-ayar" }, h("span", {}, ad), h("div", { class: "secmeli", role: "group", "aria-label": ad }, liste.map(([metin, secili, sec, kapali]) => h("button", { "aria-pressed": String(secili), disabled: !!kapali, title: kapali || null, onclick: sec }, metin))));
  const sureler = SURELER.some(([g]) => g === a.gun) ? SURELER : [...SURELER, [a.gun, `${a.gun} günlük`]].sort((x, y) => x[0] - y[0]);
  return h("div", { class: "plan-secimi" },
    grup("Süre", sureler.map(([g, ad]) => [ad, g === a.gun, kuralli ? () => degis(() => { a.gun = g; }) : () => takvim.hesaplat(g), g > enCok && `Ünite kurallarıyla bu adımda en çok ${enCok} gün çözülür`])),
    grup("Zaman adımı", ADIMLAR.map((x) => [x === 60 ? "1 saat" : `${x} dk`, x === a.adim_dk, kuralli ? () => degis(() => { a.adim_dk = x; a.gun = Math.min(a.gun, optimizasyon.EN_COK_GUN[x]); }) : u.dene(() => x === 60 ? null : kurallariAc(x))])),
    grup("Ünite kuralları", [["Kuralsız", !kuralli, u.dene(() => kuralli ? kurallariKapat() : null)], ["Kurallı", kuralli, u.dene(() => kuralli ? null : kurallariAc(60))]]),
    kuralli && h("p", { class: "not" }, `Arıza, günlük açılış sınırı ve ünite kuralları uygulanır. Bu adımda en çok ${enCok} gün çözülür; aylık plan için Kuralsız seçin.`));
}
