// "Neden bu karar?": seçili saatin kararını plandaki sayılardan açıklar. Yeni hesap yapmaz.
import { h, sayi } from "./grafik.js";
import { birimli } from "./olcu.js";

const TL = (x) => `${birimli(x, "TL/MWh")}`;
// Bu saatte bir miktar su daha tutulsa hangi saate kadar taşınabilir? Göl dolunca biter.
function tasinabilir(hacim, maks, i) { let j = i; while (j < hacim.length && hacim[j] < maks * (1 - 1e-5)) j++; return j; }

export function nedenMetni({ saat: i, fiyat, santral: s, qmaks, enAzCalisma = 0, ad }) {
  const q = s.turbin, v = s.hacim, n = q.length, calisir = (k) => q[k] > 1e-6, dolu = v[i] >= s.maks_hacim * (1 - 1e-5), p = fiyat[i];
  const onceki = i ? v[i - 1] : s.ilk_hacim, bos = v[i] <= s.min_hacim + 1e-5 * s.maks_hacim, son = Math.min(n - 1, tasinabilir(v, s.maks_hacim, i)), sonra = Array.from({ length: Math.max(0, son - i) }, (_, k) => i + 1 + k);
  const enIyi = (liste) => liste.reduce((a, k) => a === null || fiyat[k] > fiyat[a] ? k : a, null);
  if (!calisir(i)) {
    const k = enIyi(sonra.filter(calisir));
    if (p <= 0) return ["Santral duruyor.", `Fiyat ${TL(p)}; üretim para kazandırmaz.`];
    if (k !== null && fiyat[k] > p) return ["Santral duruyor, su bekletiliyor.", `Şimdi fiyat ${TL(p)}. Aynı su ${ad(k)} saatinde ${TL(fiyat[k])} fiyatla satılacak.`];
    if (bos && onceki <= s.min_hacim + 1e-5 * s.maks_hacim) return ["Santral duruyor.", "Göl en az işletme seviyesinde; türbine verilecek su yok."];
    if (k === null) return ["Santral duruyor.", "Kalan su, dönem sonunda istenen göl hacmi için tutuluyor."];
    return ["Santral duruyor.", enAzCalisma > 1 ? `Fiyat düşük değil (${TL(p)}), ama ünite açılınca en az ${sayi(enAzCalisma)} saat çalışmalı. Bu saat için açmak planın gelirini artırmıyor.` : "Bu saatte su kullanmak planın gelirini artırmıyor."];
  }
  const yuk = q[i] / qmaks, bas = yuk > 0.995 ? "Santral tam güçte çalışıyor." : `Santral %${sayi(100 * yuk)} yükte çalışıyor.`;
  if (s.savak[i] > 1e-6) return [bas, "Göl dolu ve su savaktan da taşıyor. Türbine giren her damla kazançtır."];
  if (dolu) return [bas, `Göl dolu. Fiyat ${TL(p)} olsa da bekletilen su savaktan boşa akardı.`];
  const k = enIyi(sonra.filter((x) => !calisir(x)));
  if (k !== null && fiyat[k] > p * 1.001) {
    let a = i, b = i; while (a > 0 && calisir(a - 1)) a--; while (b < n - 1 && calisir(b + 1)) b++;
    return [bas, enAzCalisma > 1 && b - a + 1 <= enAzCalisma + 0.01 ? `Fiyat ${TL(p)}. Ünite bir kez açılınca en az ${sayi(enAzCalisma)} saat çalışır; bu saat ${ad(a)} - ${ad(b)} çalışmasının parçası.` : `Fiyat ${TL(p)}. ${ad(k)} saatinde fiyat daha yüksek görünse de ünite kuralları, göl seviyesi ve dönem sonu hacmi birlikte bu planı daha kazançlı yapıyor.`];
  }
  const sira = fiyat.filter((x) => x >= p).length / n;
  return [bas, `Fiyat ${TL(p)}, dönemin en pahalı %${sayi(Math.max(1, 100 * sira))} saati içinde. ` + (k !== null ? `Su bekletilseydi, kalan boş saatlerin en iyisi ${ad(k)} saatinde ${TL(fiyat[k])} olurdu.` : "Bu suyu daha pahalıya satacak boş bir saat kalmıyor.")];
}
export function neden(g) { const [b, m] = nedenMetni(g); return [h("b", {}, `Neden? ${b}`), h("p", {}, m)]; }
