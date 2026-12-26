// Yükseklik ağından akarsu, yağış alanı ve göl hesabı. Tarayıcıya bağlı değildir; tests/test_arazi.py dener.
// Kurallar: docs/kararlar/0007-harita.md
// Ağ: { z: Float32Array (m), en, boy, zoom, x0, y0 } ; x0, y0: sol üst hücrenin dünya pikseli (Web Mercator)

const YARICAP = 6378137;
export const pikselX = (boylam, zoom) => (boylam + 180) / 360 * 256 * 2 ** zoom;
export const pikselY = (enlem, zoom) => { const s = Math.sin(enlem * Math.PI / 180); return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * 256 * 2 ** zoom; };
export const boylamOf = (x, zoom) => x / (256 * 2 ** zoom) * 360 - 180;
export const enlemOf = (y, zoom) => Math.atan(Math.sinh(Math.PI * (1 - 2 * y / (256 * 2 ** zoom)))) * 180 / Math.PI;
// Bir pikselin yerdeki kenarı, m
export const pikselBoyu = (enlem, zoom) => 2 * Math.PI * YARICAP * Math.cos(enlem * Math.PI / 180) / (256 * 2 ** zoom);
export const satirBoyu = (ag, satir) => pikselBoyu(enlemOf(ag.y0 + satir + 0.5, ag.zoom), ag.zoom);

const DX = [1, 1, 0, -1, -1, -1, 0, 1], DY = [0, 1, 1, 1, 0, -1, -1, -1];

// Çukurları doldurur (priority-flood) ve her hücrenin suyunu hangi komşuya verdiğini bulur.
// sira: alttan yukarıya; her hücrenin alıcısı sirada kendisinden öncedir. Çıkış hücrelerinin alıcısı yoktur (-1).
// cikis: suyun ağdan çıkabildiği hücreler (sinirdan, kapaliHavzalar). Verilmezse bütün kenar çıkıştır.
export function akisYonu(ag, cikis = null) {
  const { z, en, boy } = ag, n = en * boy;
  const dolu = new Float32Array(n), kaynak = new Int32Array(n).fill(-1), sira = new Int32Array(n), gorulen = new Uint8Array(n);
  // İkili yığın: (dolmuş yükseklik, gerçek yükseklik, giriş sırası). İkincisi, dolan çukurda suyun yamaçtan
  // değil vadinin en alçak yerinden geçmesini sağlar.
  const yigin = new Int32Array(n + 1), no = new Uint32Array(n);
  let adet = 0, sayac = 0, k = 0;
  const once = (a, b) => dolu[a] !== dolu[b] ? dolu[a] < dolu[b] : z[a] !== z[b] ? z[a] < z[b] : no[a] < no[b];
  const ekle = (c) => {
    no[c] = sayac++;
    let i = ++adet;
    while (i > 1) { const u = i >> 1; if (!once(c, yigin[u])) break; yigin[i] = yigin[u]; i = u; }
    yigin[i] = c;
  };
  const cikar = () => {
    const ilk = yigin[1], son = yigin[adet--];
    let i = 1;
    for (;;) {
      let c = 2 * i;
      if (c > adet) break;
      if (c < adet && once(yigin[c + 1], yigin[c])) c++;
      if (!once(yigin[c], son)) break;
      yigin[i] = yigin[c]; i = c;
    }
    yigin[i] = son;
    return ilk;
  };
  const kenar = (c) => { if (!gorulen[c] && (!cikis || cikis[c])) { gorulen[c] = 1; dolu[c] = z[c]; ekle(c); } };
  for (let x = 0; x < en; x++) { kenar(x); kenar((boy - 1) * en + x); }
  for (let y = 0; y < boy; y++) { kenar(y * en); kenar(y * en + en - 1); }
  if (cikis) for (let c = 0; c < n; c++) if (cikis[c]) kenar(c);  // kapalı havzanın dibi ağın içindedir
  while (adet) {
    const c = cikar(), x = c % en, y = (c - x) / en;
    sira[k++] = c;
    for (let d = 0; d < 8; d++) {
      const a = x + DX[d], b = y + DY[d];
      if (a < 0 || b < 0 || a >= en || b >= boy) continue;
      const m = b * en + a;
      if (gorulen[m]) continue;
      gorulen[m] = 1; dolu[m] = Math.max(z[m], dolu[c]); kaynak[m] = c; ekle(m);
    }
  }
  // En dik iniş; düzlükte ve dolan çukurda suyun taşma yolu izlenir
  const alici = kaynak;
  for (let y = 1; y < boy - 1; y++) for (let x = 1; x < en - 1; x++) {
    const c = y * en + x;
    let enDik = 0, hedef = -1;
    for (let d = 0; d < 8; d++) {
      const m = c + DY[d] * en + DX[d], egim = (dolu[c] - dolu[m]) / (d & 1 ? Math.SQRT2 : 1);
      if (egim > enDik) { enDik = egim; hedef = m; }
    }
    if (hedef >= 0) alici[c] = hedef;
  }
  return { dolu, alici, sira };
}

// Yalnız ayrıntılı ağa bakılırsa, vadideki bir engel (yükseklik hatası, var olan baraj) akarsuyu girdiği kenardan
// geri çıkarır. Bu yüzden suyun hangi kenardan girip çıktığı, daha geniş ve kaba bir ağın akışından alınır.
export function sinirdan(ag, ust) {
  const k = 2 ** (ust.ag.zoom - ag.zoom), U = ust.ag, { en, boy } = ag, cikis = new Uint8Array(en * boy), giren = new Map(), bellek = new Map();
  // Kaba hücrenin ince ağdaki yeri; içerideyse kenara uzaklığı artı, dışarıdaysa eksi (kaba hücre sayısı)
  const ic = (c) => { const x = (U.x0 + c % U.en + 0.5) - ag.x0 * k, y = (U.y0 + Math.floor(c / U.en) + 0.5) - ag.y0 * k; return Math.min(x, y, en * k - x, boy * k - y); };
  const derin = Math.min(15, en * k / 6, boy * k / 6);
  const cikar = (c) => {
    if (bellek.has(c)) return bellek.get(c);
    let h = c, sonuc = true;
    for (let i = 0; i < 2000; i++) {
      const n = ust.akis.alici[h];
      if (n < 0) break;
      h = n;
      if (ic(h) > derin) { sonuc = false; break; }  // dışarı çıksa da ağa geri dönen akarsu burada çıkmış sayılmaz
    }
    bellek.set(c, sonuc);
    return sonuc;
  };
  let enAlcak = -1;
  const kenar = (x, y) => {
    const a = Math.floor((ag.x0 + x + 0.5) * k - U.x0), b = Math.floor((ag.y0 + y + 0.5) * k - U.y0), c = y * en + x;
    if (enAlcak < 0 || ag.z[c] < ag.z[enAlcak]) enAlcak = c;
    if (a < 0 || b < 0 || a >= U.en || b >= U.boy || cikar(b * U.en + a)) { cikis[c] = 1; return; }
    // İçeri akan kaba hücreye dışarıdan gelen su, o hücredeki en alçak kenar noktasından girer
    const u = b * U.en + a, g = giren.get(u);
    if (g === undefined || ag.z[c] < ag.z[g]) giren.set(u, c);
  };
  for (let x = 0; x < en; x++) { kenar(x, 0); kenar(x, boy - 1); }
  for (let y = 1; y < boy - 1; y++) { kenar(0, y); kenar(en - 1, y); }
  if (!cikis.includes(1)) cikis[enAlcak] = 1;
  return { cikis, giren: [...giren], derinlik: ic };
}

// Suyu denize ulaşmayan havzaların en alçak yerleri: [enlem, boylam]. Çukur doldurma, bu havzaları taşırıp yandaki nehre
// bağlar; Tuz Gölü ve Konya Ovası Kızılırmak'ın alanını 45.000 km2'den çok büyütüyordu. Bu noktalarda su ağdan çıkar.
const KAPALI = [
  [38.72, 33.38], [37.5, 33.75], [38.52, 31.42], [38.6, 42.85], [37.72, 30.17], [37.83, 29.87], [37.7, 45.3],
];
function kapaliHavzalar(ag, cikis) {
  const { en, boy } = ag, s = cikis ?? new Uint8Array(en * boy);
  if (!cikis) { for (let x = 0; x < en; x++) s[x] = s[(boy - 1) * en + x] = 1; for (let y = 0; y < boy; y++) s[y * en] = s[y * en + en - 1] = 1; }
  for (const [e, b] of KAPALI) {
    const x = Math.floor(pikselX(b, ag.zoom) - ag.x0), y = Math.floor(pikselY(e, ag.zoom) - ag.y0);
    if (x > 0 && y > 0 && x < en - 1 && y < boy - 1) s[y * en + x] = 1;
  }
  return s;
}

// İnce ağın akışı ve toplama alanları; ust: bir üstteki kaba ağın aynı sonucu.
// Dışarıdan gelen su, kaba ağın toplama alanından içeride zaten bulunan su çıkarılarak bulunur. Kenar boyunca kıvrılan
// akarsu ağa birden çok kez girer; çıkarma yapılmazsa her girişte bütün havzası yeniden sayılır.
export function suYolu(ag, ust = null) {
  if (!ust) { const akis = akisYonu(ag, kapaliHavzalar(ag, null)); return { ag, akis, alan: birikenAlan(ag, akis) }; }
  const s = sinirdan(ag, ust), akis = akisYonu(ag, kapaliHavzalar(ag, s.cikis)), U = ust.ag, k = 2 ** (U.zoom - ag.zoom), girisi = new Int32Array(U.en * U.boy).fill(-1), kabaKm2 = new Float64Array(U.boy);
  for (let y = 0; y < U.boy; y++) kabaKm2[y] = (satirBoyu(U, y) / 1000) ** 2;
  for (const [u, c] of s.giren) girisi[u] = c;
  const kaba = (c) => Math.floor((ag.y0 + Math.floor(c / ag.en) + 0.5) * k - U.y0) * U.en + Math.floor((ag.x0 + c % ag.en + 0.5) * k - U.x0);
  const icinde = Uint8Array.from({ length: U.en * U.boy }, (_, c) => s.derinlik(c) >= 0 ? 1 : 0), cikislar = [];
  s.cikis.forEach((v, c) => { if (v && akis.alici[c] < 0) cikislar.push([c, kaba(c)]); });
  let ek = [], alan = null;
  for (let tur = 0; tur < 6; tur++) {
    alan = birikenAlan(ag, akis, ek);
    if (tur && !s.giren.length) break;
    const cikan = new Float64Array(U.en * U.boy), su = new Float64Array(U.en * U.boy), yeni = [];
    if (tur) for (const [c, u] of cikislar) cikan[u] += alan[c];
    for (let i = ust.akis.sira.length - 1; i >= 0; i--) {
      const u = ust.akis.sira[i], h = ust.akis.alici[u];
      if (icinde[u]) su[u] += kabaKm2[(u / U.en) | 0];
      const c = girisi[u];
      if (c >= 0 && ust.alan[u] > su[u]) { yeni.push([c, ust.alan[u] - su[u]]); su[u] = ust.alan[u]; }
      if (h >= 0) su[h] += Math.max(0, su[u] - cikan[u]);
    }
    const fark = yeni.reduce((t, [, v], i) => t + Math.abs(v - (ek[i]?.[1] ?? 0)), 0), toplam = yeni.reduce((t, [, v]) => t + v, 0);
    ek = yeni;
    if (tur && fark <= 0.001 * toplam) break;
    alan = birikenAlan(ag, akis, ek);
  }
  return { ag, akis, alan };
}

// Her hücreden geçen suyun toplandığı alan, km2. ek: ağın dışından gelen su, [hücre, km2]
export function birikenAlan(ag, akis, ek = []) {
  const { en, boy } = ag, alan = new Float32Array(en * boy);
  for (let y = 0; y < boy; y++) { const a = (satirBoyu(ag, y) / 1000) ** 2; alan.fill(a, y * en, (y + 1) * en); }
  for (const [c, km2] of ek) alan[c] += km2;
  for (let i = akis.sira.length - 1; i >= 0; i--) { const c = akis.sira[i], h = akis.alici[c]; if (h >= 0) alan[h] += alan[c]; }
  return alan;
}

// Akarsu yatağı düzeltilmiş yükseklik. Uydu verisi dar boğazda yamacı yatağın üstüne taşır; vadiyi olmayan bir set
// kapatıyor görünür ve göl orada durur. Akarsu aşağıya doğru yükselemeyeceği için, en az `esik_km2` alanın suyunu
// taşıyan her hücre, üstündeki en alçak yatak kotuna indirilir. Yamaçlara dokunulmaz.
// Verideki tek tük derin hatalar yatağı aşağı çekmesin diye, bir kot ancak aşağıya doğru beş hücre sürerse sayılır.
export function yatakKotu(ag, akis, alan, esik_km2 = 1) {
  const z = Float32Array.from(ag.z), { en } = ag, { sira, alici } = akis, yatak = new Float32Array(z.length).fill(Infinity);
  for (let i = sira.length - 1; i >= 0; i--) {
    const c = sira[i], h = alici[c];
    if (alan[c] < esik_km2) continue;
    let q = ag.z[c];
    for (let k = 0, m = h; k < 4 && m >= 0; k++, m = alici[m]) q = Math.max(q, ag.z[m]);
    yatak[c] = Math.min(yatak[c], q);
    z[c] = Math.min(z[c], yatak[c]);
    if (h < 0) continue;
    yatak[h] = Math.min(yatak[h], yatak[c]);
    // Çapraz adımda köşedeki iki hücreden alçak olanı da açılır; göl yalnız kenar komşusundan yayılır
    const dx = h % en - c % en, dy = Math.floor(h / en) - Math.floor(c / en);
    if (dx && dy) { const a = ag.z[c + dx] <= ag.z[c + dy * en] ? c + dx : c + dy * en; z[a] = Math.min(z[a], yatak[c]); }
  }
  return z;
}

// Yatağın yükseklik verisinde göründüğü en yakın yer: akarsu boyunca iki yöne en çok `adim` hücre aranır. Boğaz veride
// kapalıysa (ham kot yataktan `fark` m'den çok yüksek) baraj ekseni orada anlamsız kısa çıkar. Bulunamazsa -1.
export function acikYatak(ag, akis, alan, yatak, c, adim = 40, fark = 10) {
  const acik = (h) => ag.z[h] - yatak[h] <= fark;
  let alt = c, ust = c;
  for (let i = 0; i <= adim; i++) {
    if (ust >= 0 && acik(ust)) return ust;
    if (alt >= 0 && acik(alt)) return alt;
    if (alt >= 0) alt = akis.alici[alt];
    if (ust >= 0) {  // en çok su getiren komşu
      const x = ust % ag.en, y = Math.floor(ust / ag.en);
      let en = -1;
      for (let d = 0; d < 8; d++) { const a = x + DX[d], b = y + DY[d], m = b * ag.en + a; if (a >= 0 && b >= 0 && a < ag.en && b < ag.boy && akis.alici[m] === ust && (en < 0 || alan[m] > alan[en])) en = m; }
      ust = en >= 0 && alan[en] > 0.5 * alan[c] ? en : -1;
    }
  }
  return -1;
}

// Tıklanan yerin yakınındaki en büyük akarsu hücresi; hedef verilirse toplama alanı ona en yakın olan hücre
export function akarsuyaOturt(ag, alan, x, y, yaricap, hedef = null) {
  let en = -1, buyuk = -Infinity;
  for (let b = Math.max(1, y - yaricap); b <= Math.min(ag.boy - 2, y + yaricap); b++)
    for (let a = Math.max(1, x - yaricap); a <= Math.min(ag.en - 2, x + yaricap); a++) {
      if ((a - x) ** 2 + (b - y) ** 2 > yaricap ** 2) continue;
      const c = b * ag.en + a;
      const puan = hedef ? -Math.abs(Math.log(alan[c] / hedef)) : alan[c];
      if (puan > buyuk) { buyuk = puan; en = c; }
    }
  return en;
}

// Suyu verilen hücreden geçen bütün hücreler
export function yagisAlani(ag, akis, cikis) {
  const { en, boy } = ag, maske = new Uint8Array(en * boy);
  let alan = 0, toplamZ = 0, kenarda = false;
  maske[cikis] = 1;
  for (const c of akis.sira) {
    if (c !== cikis && akis.alici[c] >= 0 && maske[akis.alici[c]]) maske[c] = 1;
    if (!maske[c]) continue;
    const x = c % en, y = (c - x) / en, a = (satirBoyu(ag, y) / 1000) ** 2;
    alan += a; toplamZ += a * ag.z[c];
    if (x <= 1 || y <= 1 || x >= en - 2 || y >= boy - 2) kenarda = true;  // en dış sıra suyunu dışarı verir
  }
  return { maske, alan_km2: alan, ortalama_m: toplamZ / alan, kenarda };
}

// Yağış alanına eşit yayılmış en çok `adet` hücre, [x, y]
export function alanOrnekleri(ag, maske, adet = 48) {
  let toplam = 0, k = 0;
  for (const m of maske) if (m) toplam++;
  const n = Math.min(adet, toplam), sonuc = [];
  for (let c = 0; c < maske.length && sonuc.length < n; c++) if (maske[c] && k++ >= Math.floor((sonuc.length + 0.5) * toplam / n)) sonuc.push([c % ag.en, Math.floor(c / ag.en)]);
  return sonuc;
}

// Baraj hücresinin gerisinde, su `seviye` m kotuna çıkınca oluşan göl. e: barajın ekseni (eksen).
// Geniş vadide baraja yakın yamaçlar suyunu barajın altına verir ama göl oraya da yayılır. Bu yüzden baraja
// eksenin üç katı kadar yakın yerde gölü yağış alanı değil eksen sınırlar. Su eksenin çevresinden dolanıp
// aşağıya kaçıyorsa yalnız yağış alanına bakılır.
export function gol(ag, akis, maske, baraj, seviye, e = null) {
  return (e && golDoldur(ag, akis, maske, baraj, seviye, e)) || golDoldur(ag, akis, maske, baraj, seviye, null);
}
function golDoldur(ag, akis, maske, baraj, seviye, e) {
  const { en, boy, z } = ag, islak = new Uint8Array(en * boy), sira = [];
  let hacim = 0, alan = 0, kenarda = false;
  if (z[baraj] >= seviye) return { maske: islak, hacim_hm3: 0, alan_km2: 0, kenarda };
  const bx = baraj % en, by = Math.floor(baraj / en), set = new Set(), alt = new Set();
  let yakin = 0;
  if (e) {
    const ux = e.b[0] - e.a[0], uy = e.b[1] - e.a[1], u = Math.hypot(ux, uy) || 1;
    for (let r = -1.5; r <= u + 1.5; r += 0.25) {
      const x = Math.round(e.a[0] + ux * r / u), y = Math.round(e.a[1] + uy * r / u);
      if (x > 0 && y > 0 && x < en - 1 && y < boy - 1) set.add(y * en + x);
    }
    const taraf = (c) => ux * (Math.floor(c / en) - by) - uy * (c % en - bx), yol = asagiya(ag, akis, baraj, 2000).yol;
    const ilk = yol.find((c) => Math.abs(taraf(c)) > 2 * u);  // eksenden iki hücreden uzak ilk nokta
    if (ilk === undefined) return null;
    const yon = Math.sign(taraf(ilk));
    for (const c of yol) if (!set.has(c) && taraf(c) * yon > u) alt.add(c);
    yakin = (3 * u) ** 2;
    for (const c of set) if (z[c] < seviye) {
      islak[c] = 1; hacim += (seviye - z[c]) * satirBoyu(ag, Math.floor(c / en)) ** 2; alan += satirBoyu(ag, Math.floor(c / en)) ** 2;
      for (let d = 0; d < 8; d += 2) { const m = c + DY[d] * en + DX[d]; if (!set.has(m) && !islak[m] && maske[m] && z[m] < seviye && taraf(m) * yon < 0) { islak[m] = 1; sira.push(m); } }
    }
  } else { islak[baraj] = 1; sira.push(baraj); }
  while (sira.length) {
    const c = sira.pop(), x = c % en, y = (c - x) / en, a = satirBoyu(ag, y) ** 2;
    if (alt.has(c)) return null;
    if (x <= 1 || y <= 1 || x >= en - 2 || y >= boy - 2) kenarda = true;
    hacim += (seviye - z[c]) * a; alan += a;
    for (let d = 0; d < 8; d += e ? 2 : 1) {  // eksen çizgisi çapraz geçirmesin diye dört komşu
      const X = x + DX[d], Y = y + DY[d], m = Y * en + X;
      if (X < 0 || Y < 0 || X >= en || Y >= boy || islak[m] || z[m] >= seviye || set.has(m)) continue;
      if (maske[m] || (e && (X - bx) ** 2 + (Y - by) ** 2 < yakin)) { islak[m] = 1; sira.push(m); }
    }
  }
  return { maske: islak, hacim_hm3: hacim / 1e6, alan_km2: alan / 1e6, kenarda };
}

// Akarsu boyunca aşağıya doğru hücreler, en çok `uzaklik` m
export function asagiya(ag, akis, bas, uzaklik) {
  const yol = [bas];
  let c = bas, m = 0;
  while (m < uzaklik && akis.alici[c] >= 0) {
    const h = akis.alici[c], x = h % ag.en - c % ag.en, y = Math.floor(h / ag.en) - Math.floor(c / ag.en);
    m += satirBoyu(ag, Math.floor(c / ag.en)) * Math.hypot(x, y);
    yol.push(h); c = h;
  }
  return { yol, uzunluk_m: m };
}

// Barajın tepesi: vadiyi, seviyenin üstüne çıkana dek en kısa yoldan kesen doğru
export function eksen(ag, baraj, seviye, enCok = 3000) {
  const { en, boy, z } = ag, x0 = baraj % en, y0 = Math.floor(baraj / en), hucre = satirBoyu(ag, y0);
  let en_iyi = null;
  for (let k = 0; k < 24; k++) {
    const a = k * Math.PI / 24, dx = Math.cos(a), dy = Math.sin(a), uc = [];
    for (const yon of [1, -1]) {
      let r = 0;
      for (; r * hucre < enCok; r += 0.5) {
        const x = Math.round(x0 + yon * r * dx), y = Math.round(y0 + yon * r * dy);
        if (x < 0 || y < 0 || x >= en || y >= boy) { r = Infinity; break; }
        if (z[y * en + x] >= seviye) break;
      }
      if (r * hucre >= enCok) r = Infinity;
      uc.push([x0 + yon * r * dx, y0 + yon * r * dy, r]);
    }
    const boyu = (uc[0][2] + uc[1][2]) * hucre;
    if (Number.isFinite(boyu) && (!en_iyi || boyu < en_iyi.boy_m)) en_iyi = { boy_m: Math.max(hucre, boyu), a: uc[0].slice(0, 2), b: uc[1].slice(0, 2) };
  }
  return en_iyi;
}

// Kabartma görüntüsü: RGBA
export function kabartma(ag, abarti = 1.3) {
  const { z, en, boy } = ag, p = new Uint8ClampedArray(en * boy * 4);
  const renkler = [[0, 150, 186, 200], [1, 176, 200, 160], [300, 205, 213, 170], [900, 226, 217, 180], [1600, 208, 186, 152], [2400, 186, 168, 150], [3200, 226, 224, 222], [5200, 250, 250, 250]];
  for (let y = 0; y < boy; y++) {
    const olcek = abarti / (2 * satirBoyu(ag, y)), ust = Math.max(0, y - 1) * en, alt = Math.min(boy - 1, y + 1) * en;
    for (let x = 0; x < en; x++) {
      const c = y * en + x, v = z[c];
      const gx = (z[y * en + Math.min(en - 1, x + 1)] - z[y * en + Math.max(0, x - 1)]) * olcek, gy = (z[alt + x] - z[ust + x]) * olcek;
      const isik = (0.55 * gx + 0.55 * gy + 0.63) / Math.sqrt(1 + gx * gx + gy * gy) / 0.63;  // kuzeybatıdan
      let i = 0;
      while (i < renkler.length - 2 && v > renkler[i + 1][0]) i++;
      const [h0, ...a] = renkler[i], [h1, ...b] = renkler[i + 1], t = Math.min(1, Math.max(0, (v - h0) / (h1 - h0))), g = v <= 0 ? 1 : 0.52 + 0.48 * Math.min(1.35, Math.max(0, isik));
      for (let k = 0; k < 3; k++) p[4 * c + k] = (a[k] + (b[k] - a[k]) * t) * g;
      p[4 * c + 3] = 255;
    }
  }
  return p;
}
