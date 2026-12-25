// Ağır arazi hesapları ekranı dondurmasın diye ayrı iş parçacığında yapılır.
import * as A from "./arazi.js";

let yakin = null, genis = null;  // seçili barajın ayrıntılı ağı ve yağış alanının sığdığı ağ
let orta = null, sinir = null;   // ayrıntılı ağa sığmayan göl için geniş ağ; sinir: onun suyunu aldığı bir üst ağ
const golu = (k, seviye) => { const eksen = A.eksen(k.yatak, k.c, seviye); return { ...A.gol(k.yatak, k.akis, k.havza.maske, k.c, seviye, eksen), eksen }; };

// Ağlar kabadan inceye verilir; her biri suyun giriş çıkışını bir üsttekinden öğrenir.
// Akarsu çizimi ile baraj hesabı çoğu zaman aynı ağları ister; son hesaplananlar saklanır.
const hazir = new Map(), EN_COK_AG = 4;
function akislar(aglar) {
  let ust = null, ad = "";
  return aglar.map((ag) => {
    ad += `/${ag.zoom} ${ag.x0} ${ag.y0} ${ag.en} ${ag.boy}`;
    ust = hazir.get(ad) ?? A.suYolu(ag, ust);
    hazir.delete(ad); hazir.set(ad, ust);
    if (hazir.size > EN_COK_AG) hazir.delete(hazir.keys().next().value);
    return ust;
  });
}

const isler = {
  nehir({ aglar, esik_km2 }) {
    const { ag, akis, alan } = akislar(aglar).at(-1), parca = [];
    for (let c = 0; c < alan.length; c++) {
      const h = akis.alici[c];
      if (alan[c] < esik_km2 || h < 0 || ag.z[c] <= 0) continue;
      parca.push(c % ag.en, Math.floor(c / ag.en), h % ag.en, Math.floor(h / ag.en), alan[c]);
    }
    return Float32Array.from(parca);
  },
  // x, y: en ince ağdaki piksel. Yağış alanı, kenara dayanmadığı en ince ağda bulunur.
  baraj({ aglar, x, y, yaricap }) {
    const k = akislar(aglar), ince = k.at(-1), yatak = A.yatakKotu(ince.ag, ince.akis, ince.alan), ilk = A.akarsuyaOturt(ince.ag, ince.alan, x, y, yaricap);
    const acik = A.acikYatak(ince.ag, ince.akis, ince.alan, yatak, ilk), c = acik < 0 ? ilk : acik, hedef = ince.alan[c];
    yakin = { ...ince, yatak: { ...ince.ag, z: yatak }, c, havza: A.yagisAlani(ince.ag, ince.akis, c) };
    genis = yakin; orta = null;
    sinir = { ...k.at(-2), hedef, X: ince.ag.x0 + c % ince.ag.en + 0.5, Y: ince.ag.y0 + Math.floor(c / ince.ag.en) + 0.5 };
    const X = ince.ag.x0 + c % ince.ag.en + 0.5, Y = ince.ag.y0 + Math.floor(c / ince.ag.en) + 0.5;
    let sira = k.length - 1;
    while (genis.havza.kenarda && sira > 0) {
      const g = k[--sira], o = 2 ** (g.ag.zoom - ince.ag.zoom), h = A.akarsuyaOturt(g.ag, g.alan, Math.floor(X * o - g.ag.x0), Math.floor(Y * o - g.ag.y0), 4, hedef);
      genis = { ...g, c: h, havza: A.yagisAlani(g.ag, g.akis, h) };
    }
    return { x: c % ince.ag.en, y: Math.floor(c / ince.ag.en), kot: yatak[c], yatakGizli: acik < 0, sira, alan_km2: genis.havza.alan_km2, ortalama_m: genis.havza.ortalama_m, kenarda: genis.havza.kenarda, maske: genis.havza.maske, biriken: hedef };
  },
  // Göl ayrıntılı ağın dışına taşınca kullanılacak, daha geniş ve daha kaba ağ
  golAgi({ ag }) {
    const { akis, alan } = A.suYolu(ag, sinir), o = 2 ** (ag.zoom - yakin.ag.zoom);
    const c = A.akarsuyaOturt(ag, alan, Math.floor(sinir.X * o - ag.x0), Math.floor(sinir.Y * o - ag.y0), 4, sinir.hedef);
    orta = { ag, yatak: { ...ag, z: A.yatakKotu(ag, akis, alan) }, akis, c, havza: A.yagisAlani(ag, akis, c) };
    return true;
  },
  // genisAg: göl geniş ağda hesaplandı. Baraj ekseni ve tepe boyu her zaman ayrıntılı ağdan gelir.
  gol({ yukseklik }) {
    const dere = yakin.yatak.z[yakin.c], seviye = dere + yukseklik;
    let k = yakin, g = golu(yakin, seviye);
    const eksen = g.eksen;
    if (g.kenarda && orta) { const g2 = golu(orta, seviye); if (g2.eksen && g2.hacim_hm3 > g.hacim_hm3) { k = orta; g = g2; } }
    const egri = [];
    for (let i = 1; i <= 20; i++) { const s = dere + yukseklik * i / 20, r = i === 20 ? g : A.gol(k.yatak, k.akis, k.havza.maske, k.c, s, A.eksen(k.yatak, k.c, s)); egri.push([s, r.hacim_hm3, r.alan_km2]); }
    // Küçük seviyede başka eksen seçilince eğri geri gidebilir; su yükselirken hacim azalmaz
    for (let i = 1; i < 20; i++) for (const s of [1, 2]) egri[i][s] = Math.max(egri[i][s], egri[i - 1][s]);
    return { ...g, dere, egri, eksen, genisAg: k === orta, golEkseni: g.eksen, x: k.c % k.ag.en, y: Math.floor(k.c / k.ag.en) };
  },
  // Aynı ağda, gölün ara seviyedeki görünümü
  golSeviye({ seviye, genisAg }) { return golu(genisAg ? orta : yakin, seviye).maske; },
  // Barajın altındaki akarsuda, tıklanan yere en yakın nokta
  asagi({ x, y }) {
    const { ag, yatak, akis, c } = yakin, { yol } = A.asagiya(ag, akis, c, 40_000);
    let en = 0, uzak = Infinity, m = 0, boy = 0;
    yol.forEach((h, i) => {
      const a = h % ag.en, b = Math.floor(h / ag.en);
      if (i) m += A.satirBoyu(ag, b) * Math.hypot(a - yol[i - 1] % ag.en, b - Math.floor(yol[i - 1] / ag.en));
      const d = Math.hypot(a - x, b - y);
      if (d < uzak) { uzak = d; en = h; boy = m; }
    });
    const a = en % ag.en, b = Math.floor(en / ag.en);
    return { x: a, y: b, kot: Math.min(yatak.z[en], yatak.z[c]), akarsu_m: boy, kus_ucusu_m: A.satirBoyu(ag, b) * Math.hypot(a - c % ag.en, b - Math.floor(c / ag.en)), piksel: uzak };
  },
  // Üst barajın suyu bu baraja geliyor mu; geliyorsa akarsu boyunca kaç metre
  ustten({ x, y }) {
    const { ag, akis, c, havza } = genis;
    if (x < 0 || y < 0 || x >= ag.en || y >= ag.boy) return null;
    let bas = -1;
    for (let b = Math.max(0, y - 2); b <= Math.min(ag.boy - 1, y + 2) && bas < 0; b++) for (let a = Math.max(0, x - 2); a <= Math.min(ag.en - 1, x + 2); a++) if (havza.maske[b * ag.en + a]) { bas = b * ag.en + a; break; }
    if (bas < 0) return null;
    let m = 0;
    for (let h = bas; h !== c && akis.alici[h] >= 0;) { const n = akis.alici[h], ya = Math.floor(h / ag.en), yb = Math.floor(n / ag.en); m += A.satirBoyu(ag, ya) * Math.hypot(n % ag.en - h % ag.en, yb - ya); h = n; }
    return m;
  },
};
onmessage = ({ data }) => {
  try { postMessage({ no: data.no, sonuc: isler[data.is](data) }); } catch (e) { postMessage({ no: data.no, hata: e.message }); }
};
