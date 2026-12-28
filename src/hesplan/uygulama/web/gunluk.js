// Alt panel: işlem kaydı. Uygulamanın yazdığı iletileri zamanıyla saklar, uyarı ve hataları ayırır.
import { h } from "./grafik.js";

const $ = (secici) => document.querySelector(secici);
const EN_COK = 500, TURLER = { bilgi: "Bilgi", uyari: "Uyarı", hata: "Hata" };
const kayitlar = [];
let u, acik = false, suzgec = "hepsi", gorulmeyen = 0;

export function bagla(uygulama) {
  u = uygulama;
  $("#gunluk-dugme").addEventListener("click", degistir);
}
export function ekle(tur, metin) {
  const son = kayitlar.at(-1);
  if (son?.metin === metin && son.tur === tur) { son.kez++; son.zaman = new Date(); } else kayitlar.push({ tur, metin, zaman: new Date(), kez: 1 });
  if (kayitlar.length > EN_COK) kayitlar.shift();
  if (tur !== "bilgi" && !acik) gorulmeyen++;
  ciz();
}
export const acikMi = () => acik;
export function ac(deger) { acik = deger; if (acik) gorulmeyen = 0; ciz(); }
// Tercihler tıklama sırasıyla yazılır: arka arkaya iki değişiklikte son söylenen kalır
let sira = Promise.resolve();
export function tercihGonder(ad, deger) { const is = sira.then(() => u.istek("tercih_yaz", { ad, deger })); sira = is.catch(() => {}); return is; }
export function degistir() { ac(!acik); tercihGonder("gunluk", acik).catch(() => {}); }

const saat = (z) => z.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const satirMetni = (k) => `${saat(k.zaman)}\t${TURLER[k.tur]}\t${k.metin}`;
function ciz() {
  const dugme = $("#gunluk-dugme"), kutu = $("#gunluk");
  dugme.setAttribute("aria-expanded", String(acik)); dugme.dataset.sayi = gorulmeyen || "";
  kutu.hidden = !acik || u?.gorunum() === "baslangic";
  if (kutu.hidden) return kutu.replaceChildren();
  const liste = kayitlar.filter((k) => suzgec === "hepsi" || k.tur !== "bilgi"), sayi = kayitlar.filter((k) => k.tur !== "bilgi").length;
  const sec = (k, ad) => h("button", { "aria-pressed": String(suzgec === k), onclick: () => { suzgec = k; ciz(); } }, ad);
  const satirlar = h("div", { class: "gunluk-liste", role: "log", tabindex: 0 }, liste.length ? liste.map((k) => h("div", { class: `gunluk-${k.tur}` }, h("time", {}, saat(k.zaman)), h("b", {}, TURLER[k.tur]), h("span", {}, k.metin + (k.kez > 1 ? ` (${k.kez} kez)` : "")))) : h("p", { class: "not" }, "Uyarı veya hata yok."));
  kutu.replaceChildren(h("div", { class: "gunluk-bas" }, h("div", { class: "secmeli", role: "group", "aria-label": "Süzgeç" }, sec("hepsi", "İşlem kaydı"), sec("sorun", `Uyarı ve hatalar (${sayi})`)),
    h("button", { class: "sade", onclick: () => navigator.clipboard.writeText(liste.map(satirMetni).join("\n")).then(() => u.bildir("İşlem kaydı panoya kopyalandı."), () => u.bildir("Panoya kopyalanamadı.", true)) }, "Kopyala"),
    h("button", { class: "sade", onclick: () => { kayitlar.length = 0; ciz(); } }, "Temizle"),
    h("button", { class: "kapat", "aria-label": "İşlem kaydını kapat", onclick: degistir }, "✕")), satirlar);
  satirlar.scrollTop = satirlar.scrollHeight;
}
export const yenile = ciz;
