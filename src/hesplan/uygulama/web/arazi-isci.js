// Ağır arazi hesapları ekranı dondurmasın diye ayrı iş parçacığında yapılır.
import * as A from "./arazi.js";

let yakin = null, genis = null;  // seçili barajın ayrıntılı ağı ve yağış alanının sığdığı ağ

// Ağlar kabadan inceye verilir; her biri suyun giriş çıkışını bir üsttekinden öğrenir.
function akislar(aglar) {
  let ust = null;
  return aglar.map((ag) => {
    const s = ust && A.sinirdan(ag, ust), akis = A.akisYonu(ag, s?.cikis);
    ust = { ag, akis, alan: A.birikenAlan(ag, akis, s?.ek) };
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
    const k = akislar(aglar), ince = k.at(-1), c = A.akarsuyaOturt(ince.ag, ince.alan, x, y, yaricap), hedef = ince.alan[c];
    yakin = { ...ince, c, havza: A.yagisAlani(ince.ag, ince.akis, c) };
    genis = yakin;
    const X = ince.ag.x0 + c % ince.ag.en + 0.5, Y = ince.ag.y0 + Math.floor(c / ince.ag.en) + 0.5;
    let sira = k.length - 1;
    while (genis.havza.kenarda && sira > 0) {
      const g = k[--sira], o = 2 ** (g.ag.zoom - ince.ag.zoom), h = A.akarsuyaOturt(g.ag, g.alan, Math.floor(X * o - g.ag.x0), Math.floor(Y * o - g.ag.y0), 4, hedef);
      genis = { ...g, c: h, havza: A.yagisAlani(g.ag, g.akis, h) };
    }
    return { x: c % ince.ag.en, y: Math.floor(c / ince.ag.en), kot: ince.ag.z[c], sira, alan_km2: genis.havza.alan_km2, ortalama_m: genis.havza.ortalama_m, kenarda: genis.havza.kenarda, maske: genis.havza.maske, biriken: hedef };
  },
  gol({ yukseklik }) {
    const { ag, akis, c, havza } = yakin, dere = ag.z[c], e = A.eksen(ag, c, dere + yukseklik), g = A.gol(ag, akis, havza.maske, c, dere + yukseklik, e);
    const egri = [];
    for (let k = 1; k <= 20; k++) { const s = dere + yukseklik * k / 20, r = k === 20 ? g : A.gol(ag, akis, havza.maske, c, s, e); egri.push([s, r.hacim_hm3, r.alan_km2]); }
    return { ...g, egri, eksen: e };
  },
  // Barajın altındaki akarsuda, tıklanan yere en yakın nokta
  asagi({ x, y }) {
    const { ag, akis, c } = yakin, { yol } = A.asagiya(ag, akis, c, 40_000);
    let en = 0, uzak = Infinity, m = 0, boy = 0;
    yol.forEach((h, i) => {
      const a = h % ag.en, b = Math.floor(h / ag.en);
      if (i) m += A.satirBoyu(ag, b) * Math.hypot(a - yol[i - 1] % ag.en, b - Math.floor(yol[i - 1] / ag.en));
      const d = Math.hypot(a - x, b - y);
      if (d < uzak) { uzak = d; en = h; boy = m; }
    });
    const a = en % ag.en, b = Math.floor(en / ag.en);
    return { x: a, y: b, kot: Math.min(ag.z[en], ag.z[c]), akarsu_m: boy, kus_ucusu_m: A.satirBoyu(ag, b) * Math.hypot(a - c % ag.en, b - Math.floor(c / ag.en)), piksel: uzak };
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
