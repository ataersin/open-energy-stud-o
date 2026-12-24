// Yazılan sayıyı okur. Kural: docs/kararlar/0027-guven-duzeltmeleri.md
const temiz = (metin) => String(metin).trim().replace(/\s/g, "").replace("−", "-");

// Tek nokta ve ardından üç basamak: 12.345 hem 12345 hem 12,345 olabilir
export const belirsiz = (metin) => /^-?[1-9]\d{0,2}\.\d{3}$/.test(temiz(metin));

// "1.234,5", "1,234.5", "1.234.567" ve "1234.5" okunur. Belirsiz veya bozuk yazı NaN verir.
export function sayiOku(metin) {
  let m = temiz(metin);
  if (belirsiz(m)) return NaN;
  if (/^-?[1-9]\d{0,2}(\.\d{3})+,\d*$/.test(m) || /^-?[1-9]\d{0,2}(\.\d{3}){2,}$/.test(m)) m = m.replace(/\./g, "");
  else if (/^-?[1-9]\d{0,2}(,\d{3})+\.\d*$/.test(m) || /^-?[1-9]\d{0,2}(,\d{3}){2,}$/.test(m)) m = m.replace(/,/g, "");
  m = m.replace(",", ".");
  return /^-?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?$/i.test(m) && Number.isFinite(Number(m)) ? Number(m) : NaN;
}

// Okunamayan yazı için kullanıcıya gösterilecek açıklama
export function sayiUyarisi(metin, yoksa) {
  const m = temiz(metin);
  return belirsiz(m) ? `${m} iki türlü okunabilir: ${m.replace(".", "")} veya ${m.replace(".", ",")} yazın.` : yoksa;
}
