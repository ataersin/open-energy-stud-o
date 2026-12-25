"""Harita hesabını (arazi.js) Node.js ile, elle kurulmuş arazilerde dener."""

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

import hesplan.uygulama

ARAZI = Path(hesplan.uygulama.__file__).parent / "web" / "arazi.js"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="Node.js yok")

# Ekvatorda 14. düzey: hücre kenarı 2 x pi x 6378137 / (256 x 2^14) = 9,5546 m
HUCRE = 2 * math.pi * 6378137 / (256 * 2**14)
KUR = """
const ag = (en, boy, f) => ({ en, boy, zoom: 14, x0: 0, y0: 128 * 2 ** 14,
  z: Float32Array.from({ length: en * boy }, (_, i) => f(i % en, Math.floor(i / en))) });
"""


def kos(kod):
    metin = f"import * as A from {json.dumps(ARAZI.as_uri())};{KUR}{kod}"
    s = subprocess.run(
        ["node", "--input-type=module", "-e", metin], capture_output=True, text=True, check=False
    )
    assert s.returncode == 0, s.stderr
    return json.loads(s.stdout)


# V vadi: dere x = 10 boyunca güneye akar. Yamaç hücre başına 5 m, dere hücre başına 1 m düşer.
VADI = "const g = ag(21, 41, (x, y) => 5 * Math.abs(x - 10) + (40 - y)); const s = A.akisYonu(g);"


def test_koordinat_gidis_donusu():
    x = kos(
        "const z = 11; console.log(JSON.stringify([A.boylamOf(A.pikselX(35.2, z), z),"
        "A.enlemOf(A.pikselY(39.1, z), z), A.pikselBoyu(60, 0)]))"
    )
    assert x[:2] == pytest.approx([35.2, 39.1])
    assert x[2] == pytest.approx(math.pi * 6378137 / 256)  # 60. enlemde yarı yarıya


def test_vadinin_suyu_derede_toplanir():
    v = kos(
        VADI
        + """
        const alan = A.birikenAlan(g, s), c = 20 * 21 + 10, h = A.yagisAlani(g, s, c);
        console.log(JSON.stringify([alan[c], h.alan_km2, h.kenarda, A.akarsuyaOturt(g, alan, 13, 20, 4) % 21,
          [...h.maske].reduce((a, b) => a + b)]))"""
    )
    # Alan maskedeki hücre sayısı kadardır
    assert v[0] == pytest.approx(v[1], rel=1e-5)
    assert v[1] == pytest.approx(v[4] * HUCRE**2 / 1e6, rel=1e-3)
    assert v[2] is True  # havza üst kenara dayanır
    assert v[3] == 10
    assert v[4] > 15 * 19


def test_kapali_havza_kenara_dokunmaz():
    # Çanak: ortada çıkışı güneyde olan kapalı bir tekne, çevresi yüksek
    v = kos(
        """
        const g = ag(31, 31, (x, y) => { const r = Math.max(Math.abs(x - 15), Math.abs(y - 12));
          return r > 9 ? (x === 15 && y > 12 ? 40 - y : 200 - r) : 50 + r; });
        const s = A.akisYonu(g), h = A.yagisAlani(g, s, 23 * 31 + 15);
        console.log(JSON.stringify([h.kenarda, [...h.maske].reduce((a, b) => a + b)]))"""
    )
    assert v[0] is False
    assert v[1] >= 19 * 19  # 19 x 19'luk çanağın tamamı, çukuru dolunca çıkıştan akar


def test_gol_hacmi_kesitten():
    # Baraj y = 30 satırında, dere kotu 10. Seviye 20: her satırda derinlik d = 20 - (40 - y),
    # kesit hücre derinlikleri d, d-5, d-5 ... pozitif olanlar.
    beklenen = adet = 0
    for y in range(21, 31):
        for x in range(21):
            derinlik = 20 - (5 * abs(x - 10) + 40 - y)
            # Yana iniş 5, çapraz iniş 6/1,41 = 4,2: su yana, aynı satırın deresine iner.
            # Bu yüzden baraj satırının iki yamacı da havzadadır.
            if derinlik > 0:
                beklenen += derinlik
                adet += 1
    v = kos(
        VADI
        + """
        const c = 30 * 21 + 10, h = A.yagisAlani(g, s, c), r = A.gol(g, s, h.maske, c, 20);
        console.log(JSON.stringify([r.hacim_hm3, r.alan_km2, r.kenarda, A.gol(g, s, h.maske, c, 10).hacim_hm3]))"""
    )
    assert v[0] == pytest.approx(beklenen * HUCRE**2 / 1e6, rel=1e-3)
    assert v[1] == pytest.approx(adet * HUCRE**2 / 1e6, rel=1e-3)
    assert v[2] is False and v[3] == 0


def test_eksen_vadiyi_dik_keser():
    v = kos(VADI + "console.log(JSON.stringify(A.eksen(g, 30 * 21 + 10, 20)))")
    # 10 m derinlik, yamaç 5 m/hücre: iki yanda ikişer hücre
    assert v["boy_m"] == pytest.approx(4 * HUCRE, rel=0.3)
    assert abs(v["a"][1] - v["b"][1]) < 1.5


def test_asagiya_uzunluk():
    v = kos(VADI + "console.log(JSON.stringify(A.asagiya(g, s, 10 * 21 + 10, 95).uzunluk_m))")
    assert v == pytest.approx(10 * HUCRE, rel=1e-3)


def test_buyuk_ag_makul_surede():
    v = kos(
        """
        const g = ag(1280, 1280, (x, y) => 500 + 300 * Math.sin(x / 90) * Math.cos(y / 70) + (x * 7919 + y * 104729) % 13);
        const t = performance.now(), s = A.akisYonu(g), alan = A.birikenAlan(g, s);
        let kenar = 0; for (let i = 0; i < alan.length; i++) if (s.alici[i] < 0) kenar += alan[i];
        console.log(JSON.stringify([performance.now() - t, kenar]))"""
    )
    # Bütün su kenardan çıkar: toplam alan korunur
    assert v[1] == pytest.approx((1280 * HUCRE) ** 2 / 1e6, rel=2e-3)
    assert v[0] < 20_000
    print(v)


def test_kenarlar_genis_agdan_ogrenilir():
    """Vadiyi kesen engel, akarsuyu geldiği kenardan geri çıkarmamalı."""
    v = kos(
        """
        // Dünya: dere x = 160 boyunca güneye akar; ince ağın içinde 60 m'lik bir engel var
        const yer = (x, y) => 5 * Math.abs(x - 160) + (640 - y) * 0.3 + (Math.abs(y - 330) < 5 ? 60 : 0);
        const kur = (zoom, k, x0, y0, en, boy, f) => ({ en, boy, zoom, x0: x0 / k, y0: (128 * 2 ** 14 + y0) / k,
          z: Float32Array.from({ length: en * boy }, (_, i) => f(x0 + (i % en + 0.5) * k - 0.5, y0 + (Math.floor(i / en) + 0.5) * k - 0.5)) });
        const kaba = kur(12, 4, 0, 0, 80, 160, (x, y) => yer(x, y)), ince = kur(14, 1, 96, 256, 128, 128, yer);
        const ka = A.akisYonu(kaba), ust = { ag: kaba, akis: ka, alan: A.birikenAlan(kaba, ka) };
        const dere = (y) => (y - 256) * 128 + 64;
        const tek = A.birikenAlan(ince, A.akisYonu(ince))[dere(370)];
        const s = A.sinirdan(ince, ust), { akis: a, alan } = A.suYolu(ince, ust);
        const c = A.akarsuyaOturt(ince, alan, 64, 114, 6);
        console.log(JSON.stringify([tek, alan[c], A.yagisAlani(ince, a, c).kenarda, s.cikis[64], s.cikis[127 * 128 + 64]]));"""
    )
    # Dereye 370. satıra kadar bütün dünya akar: 320 hücre genişlik (yamaç dereye diktir)
    beklenen = 320 * 370 * HUCRE**2 / 1e6
    assert v[0] < 0.2 * beklenen  # geniş ağ olmadan engelin üstü kaybolur
    assert v[1] == pytest.approx(beklenen, rel=0.1)
    assert v[2] is True
    assert v[3:] == [0, 1]  # kuzeyden girer, güneyden çıkar


def test_genis_tabanda_golu_eksen_sinirlar():
    """Düz tabanlı vadide göl, tabanın bütün genişliğini kaplar; barajın altına geçmez."""
    v = kos(
        """
        // Taban 20 hücre geniş (x = 20-40), güneye 0,5 m/hücre iner; yanlar 20 m/hücre yükselir.
        // Doğuya küçük eğim: dere x = 40'ta akar, taban suyu dereye çapraz iner
        const f = (x, y) => (100 - y) * 0.5 + (x < 20 ? 1 + 20 * (20 - x) : x > 40 ? 20 * (x - 40) : 0.05 * (40 - x));
        const g = ag(61, 101, f), s = A.akisYonu(g), c = 80 * 61 + 40, h = A.yagisAlani(g, s, c), e = A.eksen(g, c, 20);
        const r = A.gol(g, s, h.maske, c, 20, e), satir = (y) => [...r.maske.slice(y * 61, y * 61 + 61)].reduce((a, b) => a + b);
        console.log(JSON.stringify([satir(75), satir(65), satir(90), r.hacim_hm3, r.kenarda]));"""
    )
    # Su kotu 20: 75. satırda taban 12,5 m, 65. satırda 17,5 m; 21 taban hücresinin hepsi sudadır
    assert v[0] == pytest.approx(21, abs=1)
    assert v[1] == pytest.approx(21, abs=1)
    assert v[2] == 0
    # Kesit: ortalama derinlik 5 m (baraj dibinde 10, 60. satırda 0), 21 satır, 21 hücre
    assert v[3] == pytest.approx(21 * 21 * 5 * HUCRE**2 / 1e6, rel=0.15)
    assert v[4] is False


def test_kivrilan_akarsu_iki_kez_sayilmaz():
    """Akarsu ince ağdan çıkıp geri girerse yukarı havzası ikinci girişte yeniden eklenmez."""
    v = kos(
        """
        // Dere x = 160'tan güneye akar, 300. satır çevresinde ince ağın (x 96-223) dışına taşıp döner
        const X = (y) => 160 + 90 * Math.exp(-(((y - 300) / 18) ** 2));
        const yer = (x, y) => 400 - 0.5 * y + Math.abs(x - X(y));
        const kur = (zoom, k, x0, y0, en, boy) => ({ en, boy, zoom, x0: x0 / k, y0: (128 * 2 ** 14 + y0) / k,
          z: Float32Array.from({ length: en * boy }, (_, i) => yer(x0 + (i % en + 0.5) * k - 0.5, y0 + (Math.floor(i / en) + 0.5) * k - 0.5)) });
        const ince = kur(14, 1, 96, 256, 128, 128), r = A.suYolu(ince, A.suYolu(kur(12, 4, 0, 0, 80, 160)));
        console.log(JSON.stringify([270, 370].map((y) => r.alan[A.akarsuyaOturt(ince, r.alan, Math.round(X(y)) - 96, y - 256, 3)])));"""
    )
    # Dereye o satıra kadarki dünyadan (320 hücre) çok su gelemez; yamaç dereye eğik iner, bir kısmı daha aşağıda katılır
    ust, alt = (320 * y * HUCRE**2 / 1e6 for y in (270, 370))
    assert 0.6 * ust < v[0] < 1.01 * ust
    assert 0.6 * alt < v[1] < 1.01 * alt
    assert v[1] > v[0]


def test_kapali_havza_komsu_nehre_eklenmez():
    # Tuz Gölü (38,72 K 33,38 D) çevresinde çanak; doldurulsa bütün suyu güney kenarından taşar
    v = kos(
        """
        const zoom = 8, x0 = Math.round(A.pikselX(33.38, zoom)) - 40, y0 = Math.round(A.pikselY(38.72, zoom)) - 40;
        const g = { en: 81, boy: 81, zoom, x0, y0, z: Float32Array.from({ length: 81 * 81 }, (_, i) => {
          const r = Math.hypot(i % 81 - 40, Math.floor(i / 81) - 40); return r < 20 ? 900 + r : 920 - (r - 20); }) };
        const { alan, akis } = A.suYolu(g), dip = Math.max(...alan);
        console.log(JSON.stringify([dip, A.satirBoyu(g, 40) / 1000]));"""
    )
    assert v[0] == pytest.approx(math.pi * 20**2 * v[1] ** 2, rel=0.1)  # yalnız çanağın alanı


SET = """
    // V vadide barajın gerisinde (25-26. satır) 20 m'lik, gerçekte olmayan set
    const g = ag(21, 41, (x, y) => 5 * Math.abs(x - 10) + (40 - y) + (y === 25 || y === 26 ? 20 : 0));
    const s = A.akisYonu(g), alan = A.birikenAlan(g, s), c = 30 * 21 + 10, m = A.yagisAlani(g, s, c).maske;
    const y = { ...g, z: A.yatakKotu(g, s, alan, 0.0005) };
"""


def test_veride_olmayan_set_golu_kesmez():
    v = kos(
        SET + "console.log(JSON.stringify([A.gol(g, s, m, c, 25).hacim_hm3,"
        "A.gol(y, s, m, c, 25, A.eksen(y, c, 25)).hacim_hm3, y.z[25 * 21 + 10], y.z[c]]))"
    )
    derinlik = {
        (x, y): 25 - (5 * abs(x - 10) + 40 - y)
        for y in range(16, 31)
        for x in range(21)
        if 25 - (5 * abs(x - 10) + 40 - y) > 0
    }
    alt = sum(d for (_, y), d in derinlik.items() if y > 26) * HUCRE**2 / 1e6
    ust = sum(d for (_, y), d in derinlik.items() if y < 25) * HUCRE**2 / 1e6
    assert v[0] == pytest.approx(alt, rel=0.02)  # düzeltilmezse göl sette durur
    # Setin içinden yalnız dere yatağı açılır: iki satırda en çok 9 m derinlikte birkaç hücre
    assert alt + ust < v[1] < alt + ust + 6 * 9 * HUCRE**2 / 1e6
    assert v[2] <= 20 and v[3] <= 10  # set 35 m'dedir; yatak, üstündeki satırlardan yüksek kalmaz


def test_tek_cukur_yatagi_asagi_cekmez():
    v = kos(
        "const g = ag(21, 41, (x, y) => 5 * Math.abs(x - 10) + (40 - y) - (x === 10 && y === 15 ? 20 : 0));"
        "const s = A.akisYonu(g), z = A.yatakKotu(g, s, A.birikenAlan(g, s), 0);"
        "console.log(JSON.stringify([z[15 * 21 + 10], z[30 * 21 + 10]]))"
    )
    assert v == [5, 10]  # çukur (25 - 20 m) yerinde kalır, 15 satır aşağıdaki yatak 10 m'dir


def test_baraj_kapali_bogaza_konmaz():
    v = kos(
        SET + "const b = (n) => A.acikYatak(g, s, alan, y.z, 25 * 21 + 10, n);"
        "console.log(JSON.stringify([b(5), b(0), A.acikYatak(g, s, alan, y.z, c)]))"
    )
    assert v[0] // 21 in (24, 27) and v[0] % 21 == 10  # setin hemen üstü veya altı
    assert v[1] == -1 and v[2] == 30 * 21 + 10
