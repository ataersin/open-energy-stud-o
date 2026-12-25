"""Yağış-akış modeli. Beklenen akış, yayındaki denklemlerden ayrıca yazılan basit çözümle bulunur."""

import math
from datetime import date, timedelta

import numpy as np
import pytest

from hesplan import yagis_akis as ya
from hesplan.senaryo import SenaryoHatasi

ILK = date(2010, 1, 1)
GERCEK = (300.0, -0.5, 60.0, 2.2, 3.0)


def gr4j(x1, x2, x3, x4, yagis, pe):
    """Perrin ve ark. (2003), denklem 1-22; hidrograflar bütün seri üzerinde açık evrişimle."""
    s, sizan = 0.3 * x1, []
    for p, e in zip(yagis, pe, strict=True):
        if p >= e:
            w = math.tanh((p - e) / x1)
            ps = x1 * (1 - (s / x1) ** 2) * w / (1 + s / x1 * w)
            es, pn = 0.0, p - e
        else:
            w = math.tanh((e - p) / x1)
            es, ps, pn = s * (2 - s / x1) * w / (1 + (1 - s / x1) * w), 0.0, 0.0
        s += ps - es
        perc = s * (1 - (1 + (4 * s / (9 * x1)) ** 4) ** -0.25)
        s -= perc
        sizan.append(perc + pn - ps)

    def sh1(t):
        return 0 if t <= 0 else (t / x4) ** 2.5 if t < x4 else 1

    def sh2(t):
        if t <= 0:
            return 0
        if t <= x4:
            return 0.5 * (t / x4) ** 2.5
        return 1 - 0.5 * (2 - t / x4) ** 2.5 if t < 2 * x4 else 1

    r, akis = 0.5 * x3, []
    for i in range(len(sizan)):
        q9 = sum(0.9 * sizan[i - k] * (sh1(k + 1) - sh1(k)) for k in range(min(i + 1, 12)))
        q1 = sum(0.1 * sizan[i - k] * (sh2(k + 1) - sh2(k)) for k in range(min(i + 1, 23)))
        f = x2 * (r / x3) ** 3.5
        r = max(0, r + q9 + f)
        qr = r * (1 - (1 + (r / x3) ** 4) ** -0.25)
        r -= qr
        akis.append(qr + max(0, q1 + f))
    return akis


def hava(gun, tohum=5):
    r, g = np.random.default_rng(tohum), np.arange(gun)
    sicaklik = 11 - 12 * np.cos(2 * np.pi * (g - 15) / 365) + r.normal(0, 3, gun)
    yagar = r.random(gun) < 0.3 + 0.12 * np.cos(2 * np.pi * (g - 30) / 365)
    return np.where(yagar, r.gamma(0.8, 9, gun), 0), sicaklik


@pytest.mark.parametrize("p", [(320, 0.8, 70, 1.7), (900, -3, 25, 0.5), (60, 2, 300, 4.6)])
def test_gr4j_yayindaki_denklemlerle_ayni(p):
    yagis, sicaklik = hava(500)
    pe = np.maximum(0, sicaklik / 6)
    r = ya.calistir(np.array([[*p, math.nan]]).T, yagis, pe, sicaklik)
    assert r["akis_mm"][:, 0] == pytest.approx(gr4j(*p, yagis, pe), rel=1e-9)


def test_su_dengesi_ve_kar():
    yagis, sicaklik = hava(800)
    pe = ya.olasi_buharlasma_mm(sicaklik, ILK, 39)
    p = np.array([[300, -0.5, 60, 2.2, 3.0], [1200, 3, 20, 5, 1.0]]).T
    r = ya.calistir(p, yagis, pe, sicaklik)
    kalan = yagis.sum() - r["buharlasma_mm"].sum(0) + r["alisveris_mm"].sum(0) - r["akis_mm"].sum(0)
    assert kalan == pytest.approx(r["depo_artisi_mm"], abs=1e-8)
    # On gün -5 derecede 10 mm kar: akış karsız modelde artar, karlıda erime gelene kadar artmaz
    y, t = np.r_[np.full(10, 10.0), np.zeros(20)], np.r_[np.full(10, -5.0), np.full(20, 4.0)]
    kar, yagmur = (
        ya.calistir(np.array([[50, 0, 50, 1, d]]).T, y, np.zeros(30), t)["akis_mm"][:, 0]
        for d in (5.0, math.nan)
    )
    kuru = ya.calistir(np.array([[50, 0, 50, 1, 5.0]]).T, 0 * y, np.zeros(30), t)["akis_mm"][:, 0]
    assert kar[:10] == pytest.approx(kuru[:10])
    assert yagmur[:10].sum() > kar[:10].sum() + 10 and kar[10:].sum() > yagmur[10:].sum()


def test_olasi_buharlasma_elle():
    # Ekvatorda 81. gün: eğim ~0, gün 12 saat, uzaklık 1,0057; Re = 37,586 x 1,0057 x 1 = 37,80
    # MJ/m2; 20 derecede PE = 37,80 / 2,45 x 25 / 100 = 3,857 mm
    pe = ya.olasi_buharlasma_mm(np.array([20.0, -5.0]), date(2011, 3, 22), 0)
    assert pe[0] == pytest.approx(3.857, abs=0.01)
    assert pe[1] == 0


def test_olculer_elle():
    # Gözlem 1..4, tahmin hep 1 fazla: hata karesi 1, varyans 1,25; NSE = 1 - 1/1,25 = 0,2
    # r = 1, oynaklık oranı 1, ortalama oranı 3,5/2,5 = 1,4; KGE = 0,6
    o = np.tile([1.0, 2.0, 3.0, 4.0], 30)
    r = ya.olculer(np.r_[o, np.nan], np.r_[o + 1, 99])
    assert (r["gun"], r["nse"], r["kge"]) == (120, pytest.approx(0.2), pytest.approx(0.6))
    assert r["rmse_m3s"] == pytest.approx(1) and r["sapma"] == pytest.approx(0.4)
    # En yüksek 12 gözlem 4, tahmin 5; en düşük 36: 30 bir ve 6 iki = 42, tahmin 78
    assert r["sapma_yuksek"] == pytest.approx(0.25)
    assert r["sapma_dusuk"] == pytest.approx(36 / 42)


def veri(yil=6, gurultu=0.1):
    yagis, sicaklik = hava(365 * yil)
    pe = ya.olasi_buharlasma_mm(sicaklik, ILK, 39)
    q = ya.calistir(np.array([GERCEK]).T, yagis, pe, sicaklik)["akis_mm"][:, 0] / 0.864  # 100 km2
    q *= np.exp(np.random.default_rng(1).normal(0, gurultu, len(q)))
    return {
        "ilk_gun": ILK.isoformat(),
        "yagis_mm": yagis.round(2).tolist(),
        "sicaklik": sicaklik.round(2).tolist(),
        "debi_m3s": q.round(5).tolist(),
        "alan_km2": 100.0,
        "enlem": 39.0,
    }


@pytest.fixture(scope="module")
def ayar():
    v = veri()
    v["debi_m3s"][900:950] = [None] * 50
    return v, ya.ayarla(v)


def test_bilinen_parametreler_geri_bulunur(ayar):
    _, r = ayar
    p = [x["deger"] for x in r["parametreler"]]
    assert r["kar"] and r["karar"] == "iyi"
    assert p[0] == pytest.approx(300, rel=0.25)
    assert p[3] == pytest.approx(2.2, abs=0.3) and p[4] == pytest.approx(3, abs=0.7)
    s = {ad: x["sinama"]["kge"] for ad, x in r["olculer"].items()}
    assert s["model"] > 0.9 > max(s["normal"], s["mevcut"])
    assert 0.65 < r["bant_kapsama"] < 0.95
    assert abs(r["denge_hatasi_mm"]) < 1e-6
    ortalama = [x["ortalama_m3s"] for x in r["senaryolar"]]
    assert ortalama[0] > ortalama[1] > ortalama[2] > ortalama[4] and ortalama[3] < ortalama[0]


def test_sinama_donemi_ayari_etkilemez(ayar):
    """Dönemler sırayla ayrılır; son dönemin debisi değişince parametre, seçim ve tahmin aynı kalır."""
    v, r = ayar
    d = r["donemler"]
    ertesi = [
        (date.fromisoformat(d[k][1]) + timedelta(days=1)).isoformat() for k in ("ayar", "dogrulama")
    ]
    assert ertesi == [d["dogrulama"][0], d["sinama"][0]] and d["ayar"][0] == "2011-01-01"
    bas = (date.fromisoformat(d["sinama"][0]) - ILK).days
    r2 = ya.ayarla(v | {"debi_m3s": v["debi_m3s"][:bas] + [3 * x + 1 for x in v["debi_m3s"][bas:]]})
    for k in ("parametreler", "adaylar", "tahmin", "az", "cok"):
        assert r2[k] == r[k], k
    assert r2["olculer"]["model"]["sinama"]["kge"] < 0.5 and r2["karar"] != "iyi"


@pytest.mark.parametrize(("onceki", "sonraki"), [("ayar", "dogrulama"), ("dogrulama", "sinama")])
def test_bos_sicaklik_sonraki_donemden_doldurulmaz(onceki, sonraki):
    """Dönemin son beş günü boş, sonraki dönemin ilk günü çok sıcak ya da çok soğuk."""
    v = veri(4)
    bas = ya._donemler(len(v["sicaklik"]))[sonraki].start
    assert bas == ya._donemler(len(v["sicaklik"]))[onceki].stop
    t = [*v["sicaklik"][: bas - 5], *[None] * 5, 0.0, *v["sicaklik"][bas + 1 :]]
    dizi, sonuc = [], []
    for sicak in (40.0, -40.0):
        t[bas] = sicak
        g = v | {"sicaklik": list(t)}
        dizi.append(ya._hazirla(g)[2])
        sonuc.append(ya.ayarla(g))
    assert (dizi[0][:bas] == dizi[1][:bas]).all()
    assert dizi[0][bas - 5 : bas] == pytest.approx([v["sicaklik"][bas - 6]] * 5)
    assert sonuc[0]["parametreler"] == sonuc[1]["parametreler"]
    if sonraki == "sinama":
        assert sonuc[0]["adaylar"] == sonuc[1]["adaylar"]


def test_sifir_tahminde_aralik_olcumdeki_hatayi_tasir():
    # Doğrulamada model 100 gün 0 derken ölçüm 2; 200 gün 10-29 derken ölçüm onun %10 fazlası
    t = np.r_[np.zeros(100), np.repeat(np.arange(10.0, 30), 10)]
    o = np.r_[np.full(100, 2.0), 1.1 * t[100:]]
    tahmin = np.r_[t, 0, 0.5, 20]
    az, cok = ya._bant(ya._bant_kur(tahmin, np.r_[o, [np.nan] * 3], slice(0, 300)), tahmin)
    assert (az[-3], cok[-3]) == pytest.approx((2, 2))
    assert (az[-1], cok[-1]) == pytest.approx((22, 22))
    # Ölçüm 0 ile 4 arasında değişirse sıfır tahminin aralığı [0,4; 3,6]
    az, cok = ya._bant(
        ya._bant_kur(np.zeros(101), np.linspace(0, 4, 101), slice(0, 101)), np.zeros(101)
    )
    assert (az[0], cok[0]) == pytest.approx((0.4, 3.6))


def test_kullanilmamasi_gereken_model_aylik_akisa_karismaz():
    v = veri(4)
    gun = np.arange(
        len(v["debi_m3s"])
    )  # her yıl aynı, yağışla ilgisiz akış: mevsim normali kusursuz
    q = (5 + 3 * np.sin(2 * np.pi * gun / 365)).tolist()
    for i in range(365, len(q)):  # hiçbir ocakta ölçüm yok
        if (ILK + timedelta(days=i)).month == 1:
            q[i] = None
    s = ya.ayarla(v | {"debi_m3s": q})
    assert s["karar"] == "kullanma" and s["aylik_m3s"][0] is None and s["aylik_model_gunu"] == 0
    subat = [x for i, x in enumerate(q) if i >= 365 and (ILK + timedelta(days=i)).month == 2]
    assert s["aylik_m3s"][1] == pytest.approx(np.mean(subat))


@pytest.mark.parametrize(
    ("yagis", "sicaklik", "debi", "olur"),
    [
        ("Yağış (mm/gün)", "Sıcaklık [°C]", "Debi (m³/s)", True),
        ("precip_mm", "temp_c", "flow_m3_s", True),
        ("Rain mm/day", "Temp (C)", "Discharge in m3 s-1", True),
        ("Yağış (mm/h)", "Sıcaklık °C", "Debi (m³/s)", False),
        ("Yağış mm h⁻¹", "Sıcaklık °C", "Debi (m³/s)", False),
        ("Saatlik yağış mm", "Sıcaklık °C", "Debi (m³/s)", False),
        ("Yağış mm", "Sıcaklık (K)", "Debi m³/s", False),
        ("Yağış mm", "Sıcaklık °F", "Debi m³/s", False),
        ("Yağış mm", "Sıcaklık °C", "Debi (m³/gün)", False),
        ("Yağış mm", "Sıcaklık °C", "Debi m3 / h", False),
        ("Yağış mm", "Sıcaklık °C", "Debi hm³", False),
        ("Yağış inch", "Sıcaklık °C", "Debi m3/s", False),
        ("Yağış (günlük toplam, mm)", "Sıcaklık °C", "Debi m3/s", True),
        ("Yağış (m)", "Sıcaklık °C", "Debi m3/s", False),
        ("Precip [m]", "Sıcaklık °C", "Debi m3/s", False),
        ("Yağış m", "Sıcaklık °C", "Debi m3/s", False),
        ("Yağış mm", "Sıcaklık (R)", "Debi m3/s", False),
        ("Yağış mm", "Sıcaklık °C", "Debi [gpm]", False),
    ],
)
def test_birimler(yagis, sicaklik, debi, olur):
    metin = f"Tarih;{yagis};{sicaklik};{debi}\n2020-01-01;2;15;86400"
    if olur:
        assert ya.tablo_oku(metin)["birimsiz"] == []
    else:
        with pytest.raises(SenaryoHatasi, match="Birim uygun değil"):
            ya.tablo_oku(metin)


def test_tablo_oku():
    m = "Tarih;Yağış (mm);Sıcaklık °C;Debi m³/s\n01.02.2020;3,5;-1,2;0,8\n03.02.2020;0;2;\n"
    v = ya.tablo_oku(m)
    assert v["ilk_gun"] == "2020-02-01"
    assert v["yagis_mm"] == [3.5, None, 0] and v["sicaklik"] == [-1.2, None, 2]
    assert v["debi_m3s"] == [0.8, None, None]
    v = ya.tablo_oku("DATE;PRECIP;TEMP;FLOW\n2020-02-01;1;2;3")
    assert v["yagis_mm"] == [1] and v["birimsiz"] == ["Yağış", "Sıcaklık", "Debi"]
    assert ya.tablo_oku("TARİH;YAĞIŞ;SICAKLIK;DEBİ\n1.2.2020;1;2;3")["sicaklik"] == [2]


@pytest.mark.parametrize(
    ("metin", "hata"),
    [
        ("Tarih;Yağış mm;Debi m3/s\n01.02.2020;1;1", "Sıcaklık"),
        ("Tarih;Yağış mm;Sıcaklık;Debi l/s\n01.02.2020;1;1;1", "Birim"),
        ("Tarih;Yağış;Sıcaklık;Debi\n01.02.2020;1;1;1\n01.02.2020;1;1;1", "iki kez"),
        ("Tarih;Yağış;Sıcaklık;Debi\n31.02.2020;1;1;1", "geçersiz"),
    ],
)
def test_bozuk_tablo(metin, hata):
    with pytest.raises(SenaryoHatasi, match=hata):
        ya.tablo_oku(metin)


def test_yetersiz_veri_reddedilir():
    v = veri(4)
    with pytest.raises(SenaryoHatasi, match="4 yıllık"):
        ya.ayarla({k: x[:1400] if isinstance(x, list) else x for k, x in v.items()})
    with pytest.raises(SenaryoHatasi, match="boş"):
        ya.ayarla(v | {"yagis_mm": [None] * 200 + v["yagis_mm"][200:]})
    with pytest.raises(SenaryoHatasi, match="Sınama döneminde"):
        ya.ayarla(v | {"debi_m3s": v["debi_m3s"][:1200] + [None] * 260})


# ---- Günlük tahmin ----
def modeli(**ek):
    return {"parametreler": [300, -0.5, 60, 2.2, None], "alan_km2": 86.4, "enlem": 39} | (
        {"karar": "iyi"} | ek
    )


def gecmis(gun, yagis=5.0, sicaklik=10.0):
    return {"ilk_gun": "2015-01-01", "yagis_mm": [yagis] * gun, "sicaklik": [sicaklik] * gun}


def istek(son_gun: date, gun=30, **ek):
    n = (son_gun - date(2015, 1, 1)).days
    return {
        "modeli": modeli(),
        "gecmis": gecmis(n),
        "baslangic": son_gun.isoformat(),
        "gun": gun,
    } | ek


def test_topluluk_her_yil_ayni_havada_modelin_kendisidir():
    son = date(2025, 3, 1)
    r = ya.topluluk(istek(son))
    # Üç yıllık ısınma ve 30 gün; aynı hava, yayındaki denklemlerin açık çözümüyle. 86,4 km2: 1 mm = 1 m3/s
    pe = [
        buharlasma(date(2022, 3, 1) + timedelta(days=i), 10.0)
        for i in range((son - date(2022, 3, 1)).days + 30)
    ]
    beklenen = gr4j(300, -0.5, 60, 2.2, [5.0] * len(pe), pe)[-30:]
    assert r["orta"] == pytest.approx(beklenen, rel=1e-6)
    assert r["az"] == pytest.approx(beklenen, rel=1e-6)
    assert r["cok"] == pytest.approx(beklenen, rel=1e-6)
    assert r["tarih"][0] == "2025-03-01"
    assert r["uye"] == 10  # 2015-2024


def buharlasma(d, t):
    """Oudin (2005) ve FAO-56 denklem 21-25; skaler."""
    j, fi = d.timetuple().tm_yday, math.radians(39)
    dr = 1 + 0.033 * math.cos(2 * math.pi * j / 365)
    egim = 0.409 * math.sin(2 * math.pi * j / 365 - 1.39)
    ws = math.acos(-math.tan(fi) * math.tan(egim))
    ra = 24 * 60 / math.pi * 0.0820 * dr
    ra *= ws * math.sin(fi) * math.sin(egim) + math.cos(fi) * math.cos(egim) * math.sin(ws)
    return ra / 2.45 * (t + 5) / 100


def test_topluluk_araligi_gecmis_yillarin_havasindan():
    son = date(2025, 3, 1)
    g = istek(son)
    # Tek yıllar mart ayında kurak: on yılın beşi
    for i in range(len(g["gecmis"]["yagis_mm"])):
        d = date(2015, 1, 1) + timedelta(days=i)
        if d.month == 3 and d.year % 2:
            g["gecmis"]["yagis_mm"][i] = 0.0
    r = ya.topluluk(g)
    assert r["az"][20] < r["orta"][20] < r["cok"][20]
    # İlk gün suyun çoğu depolardan gelir, yıllar az ayrışır
    assert r["cok"][0] - r["az"][0] < 0.2 * (r["cok"][20] - r["az"][20])


def test_topluluk_hava_tahminini_kullanir():
    son = date(2025, 3, 1)
    gunler = [(son + timedelta(days=i)).isoformat() for i in range(10)]
    kuru = {"tarih": gunler, "yagis_mm": [0.0] * 10, "sicaklik": [10.0] * 10}
    islak = kuru | {"yagis_mm": [30.0] * 10}
    q = [ya.topluluk(istek(son, hava=h))["orta"][9] for h in (kuru, None, islak)]
    assert q[0] < q[1] < q[2]
    aralik = ya.topluluk(istek(son, hava=islak | {"yagis_az_mm": [0.0] * 10}))
    assert aralik["az"][9] == pytest.approx(q[0], rel=1e-6)
    assert aralik["cok"][9] == pytest.approx(q[2], rel=1e-6)


def test_topluluk_model_hatasini_araliga_ekler():
    son = date(2025, 3, 1)
    duz = ya.topluluk(istek(son))["orta"]
    sinif = {"fark": False, "az": 0.8, "cok": 1.3}
    r = ya.topluluk(
        istek(son, modeli=modeli(hata={"sinir": [0.0, 0.1], "siniflar": [sinif, sinif, sinif]}))
    )
    assert r["az"] == pytest.approx([0.8 * x for x in duz])
    assert r["cok"] == pytest.approx([1.3 * x for x in duz])


def test_kotu_model_ve_kisa_kayit_tahmin_vermez():
    with pytest.raises(SenaryoHatasi, match="basit yöntemden"):
        ya.topluluk(istek(date(2025, 3, 1), modeli=modeli(karar="kullanma")))
    with pytest.raises(SenaryoHatasi, match="dört yıllık"):
        ya.topluluk(istek(date(2018, 6, 1)))


def test_hava_duzeltmesi():
    n = 730
    hucre = {
        "ilk_gun": "2020-01-01",
        "yagis_mm": [2.0] * n,
        "sicaklik": [8.0] * (n - 1) + [None],
    }
    istasyon = {"ilk_gun": "2019-12-01", "yagis_mm": [3.0] * n, "sicaklik": [10.0] * n}
    r = ya.hava_duzeltme(istasyon, hucre)
    assert r["yagis_kat"] == pytest.approx([1.5] * 12)
    assert r["sicaklik_fark"] == pytest.approx([2.0] * 12)
    # Düzeltme uygulanınca istasyonun havası verilmiş gibi olur
    son = date(2025, 3, 1)
    n = (son - date(2015, 1, 1)).days
    g = istek(son, modeli=modeli(duzeltme=r), gecmis=gecmis(n, 5 / 1.5, 8.0))
    assert ya.topluluk(g)["orta"] == pytest.approx(ya.topluluk(istek(son))["orta"], rel=1e-9)
    with pytest.raises(SenaryoHatasi, match="bütün ayları"):
        ya.hava_duzeltme(istasyon | {"ilk_gun": "2021-06-01"}, hucre)
