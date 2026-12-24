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
        const s = A.sinirdan(ince, ust), a = A.akisYonu(ince, s.cikis), alan = A.birikenAlan(ince, a, s.ek);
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
