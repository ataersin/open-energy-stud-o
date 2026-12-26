// İngilizce görünüm. Ekranlar Türkçe yazılır; seçilirse sayfadaki yazılar en.json sözlüğüyle çevrilir.
// Sözlükte olmayan yazı Türkçe kalır, yarım cümle çevrilmez. Kurallar: docs/kararlar/0050-birim-ve-dil.md
const NITELIK = ["title", "aria-label", "placeholder"], SAYI = /\d+(?:[.,:]\d+)*/g, HARF = /[A-Za-zÇĞİÖŞÜçğıöşü]/;
const AYLAR = { Oca: "Jan", Şub: "Feb", Mar: "Mar", Nis: "Apr", May: "May", Haz: "Jun", Tem: "Jul", Ağu: "Aug", Eyl: "Sep", Eki: "Oct", Kas: "Nov", Ara: "Dec" }, GUNLER = { Pzt: "Mon", Sal: "Tue", Çar: "Wed", Per: "Thu", Cum: "Fri", Cmt: "Sat", Paz: "Sun" };
const BIRIM = /^(.+?)(,? ?\(?(?:m³\/s|L\/s|hm³|bin m³|kW|MW|MWh|GWh|GWh\/yıl|(?:mn |milyon |bin )?(?:TL|USD)(?:\/MWh)?|m|km|%)\)?)$/;
const birimCevir = (b) => b.replace("bin m³", "thousand m³").replace(/\b(mn|milyon) /, "million ").replace(/\bbin /, "thousand ").replace("/yıl", "/year");
const EKLER = [[/^(.+) nedir$/, (x) => `What is ${x}?`], [/^(.+) durumu$/, (x) => `${x}: status`], [/^(.+) sekmesini kapat$/, (x) => `Close ${x} tab`], [/^(.+) ekranını aç$/, (x) => `Open the ${x} screen`], [/^(.+): hepsi onaylandı$/, (x) => `${x}: all approved`],
  [/^Sonraki: (.+)$/, (x) => `Next: ${x}`], [/^Önceki: (.+)$/, (x) => `Previous: ${x}`], [/^(.+) birimi$/, (x) => `${x} unit`]];
let sozluk = null, izleyici = null;
const asil = new WeakMap();  // düğüm -> { tr, en } veya öğe -> { nitelik: { tr, en } }

function tam(metin) {
  const sayilar = metin.match(SAYI) ?? [], c = sozluk[metin] ?? sozluk[metin.replace(SAYI, "#")];
  let i = 0;
  return c?.replace(/#/g, () => sayilar[i++] ?? "#");
}
function parca(metin) {
  if (!HARF.test(metin)) return metin;
  const c = tam(metin);
  if (c !== undefined) return c;
  const ay = /^(\d+ )?([A-ZÇĞİÖŞÜ][a-zçğıöşü]{2})( [A-ZÇ][a-zçğıöşü]{2})?$/.exec(metin);
  if (ay && AYLAR[ay[2]] && (!ay[3] || GUNLER[ay[3].trim()])) return `${ay[1] ?? ""}${AYLAR[ay[2]]}${ay[3] ? " " + GUNLER[ay[3].trim()] : ""}`;
  const ayli = /^([A-ZÇĞİÖŞÜ][a-zçğıöşü]{2}) (akış|hava sıcaklığı|yağış)$/.exec(metin);
  if (ayli && AYLAR[ayli[1]]) return `${AYLAR[ayli[1]]} ${{ akış: "flow", "hava sıcaklığı": "air temperature", yağış: "precipitation" }[ayli[2]]}`;
  if (GUNLER[metin]) return GUNLER[metin];
  for (const [desen, yaz] of EKLER) { const m = desen.exec(metin), x = m && parca(m[1]); if (x && x !== m[1]) return yaz(x); }
  if (/^[-−+–]?[\d.,]+ ?(?:m³\/s|L\/s|hm³|bin m³|kW|MW|MWh|GWh|GWh\/yıl|(?:mn |milyon |bin )?(?:TL|USD)(?:\/MWh)?|m|km|mm|kV|°C|%)$/.test(metin) || /^(?:(?:mn|milyon|bin) (?:TL|USD|m³)|GWh\/yıl)$/.test(metin)) return birimCevir(metin);
  const b = BIRIM.exec(metin), ad = b && parca(b[1]);
  return ad && ad !== b[1] ? ad + birimCevir(b[2]) : undefined;
}
// Bütün yazı, olmazsa ayraçlara bölünmüş hâli; parçalardan biri çevrilemezse yazı olduğu gibi kalır
export function cevir(metin) {
  const [, on, oz, son] = /^(\s*)([\s\S]*?)(\s*)$/.exec(metin), sade = oz.replace(/\s+/g, " ");
  if (!sade || !HARF.test(sade)) return metin;
  const c = parca(sade);
  if (c !== undefined) return on + c + son;
  for (const ayrac of [/(\. )/, /( · )/, /(: ?)/, /( - )/, /(, )/, /( \()(?=.*\)$)/]) {
    const l = sade.split(ayrac);
    if (l.length < 2) continue;
    const y = l.map((x, i) => { if (i % 2 || !HARF.test(x)) return x; const kapali = ayrac.source.includes("\\()") && x.endsWith(")"), p = parca(kapali ? x.slice(0, -1) : x); return p === undefined ? undefined : p + (kapali ? ")" : ""); });
    if (!y.includes(undefined)) return on + y.join("") + son;
  }
  return metin;
}
const haricMi = (el) => !el || el.closest("script,style,textarea,[data-ceviri=hayir]");
function yazi(n) {
  const k = asil.get(n);
  if (k?.en === n.data || haricMi(n.parentElement)) return;
  const en = cevir(n.data);
  if (en !== n.data) { asil.set(n, { tr: n.data, en }); n.data = en; }
}
function nitelikler(el) {
  for (const a of NITELIK) {
    const x = el.getAttribute(a), k = asil.get(el) ?? {};
    if (!x || k[a]?.en === x) continue;
    const en = cevir(x);
    if (en !== x) { asil.set(el, { ...k, [a]: { tr: x, en } }); el.setAttribute(a, en); }
  }
}
function gez(kok, is, isEl) {
  if (kok.nodeType === Node.TEXT_NODE) return is(kok);
  if (kok.nodeType !== Node.ELEMENT_NODE) return;
  isEl(kok);
  const w = document.createTreeWalker(kok, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  while (w.nextNode()) (w.currentNode.nodeType === Node.TEXT_NODE ? is : isEl)(w.currentNode);
}
const geri = (n) => { const k = asil.get(n); if (k?.en === n.data) n.data = k.tr; };
const geriNitelik = (el) => { const k = asil.get(el); for (const a of NITELIK) if (k?.[a] && el.getAttribute(a) === k[a].en) el.setAttribute(a, k[a].tr); };

export async function sec(dil) {
  if ((dil === "en") === !!izleyici) return;
  document.documentElement.lang = dil;
  if (dil !== "en") { izleyici.disconnect(); izleyici = null; return gez(document.body, geri, geriNitelik); }
  sozluk ??= await (await fetch("en.json")).json();
  izleyici = new MutationObserver((l) => {
    for (const m of l) if (m.type === "childList") m.addedNodes.forEach((n) => gez(n, yazi, nitelikler)); else if (m.type === "characterData") yazi(m.target); else nitelikler(m.target);
  });
  gez(document.body, yazi, nitelikler);
  izleyici.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: NITELIK });
}
