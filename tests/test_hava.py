from datetime import date, timedelta

import pytest
from test_fizibilite import takvim_girdisi

from hesplan import isletme
from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import cevrim_ici, model, sunucu

ILK = date(2026, 4, 1)
GUNLER = [ILK + timedelta(days=i) for i in range(7)]
TARIH = [d.isoformat() for d in GUNLER]


def test_cok_modelli_hava():
    g = {
        "time": ["2026-04-01", "2026-04-02", "2026-04-03"],
        "precipitation_sum_ecmwf_ifs025": [0.0, 6.0, None],
        "precipitation_sum_gfs_seamless": [3.0, 12.0, 4.0],
        "temperature_2m_mean_ecmwf_ifs025": [5.0, 6.0, None],
        "temperature_2m_mean_gfs_seamless": [7.0, 6.0, 9.0],
        "precipitation_probability_max_ecmwf_ifs025": [10, 80, None],
        "precipitation_probability_max_gfs_seamless": [None, None, None],
    }
    r = cevrim_ici.hava_coz({"daily": g, "elevation": 900})
    assert r["yagis_mm"] == [1.5, 9.0, 4.0] and r["yagis_az_mm"] == [0.0, 6.0, None]
    assert r["yagis_cok_mm"] == [3.0, 12.0, None] and r["sicaklik"] == [6.0, 6.0, 9.0]
    assert r["olasilik"] == [10, 80, None] and r["model_sayisi"] == 2
    with pytest.raises(SenaryoHatasi):
        cevrim_ici.hava_coz({"daily": g | {"precipitation_sum_gfs_seamless": [1.0]}})


def test_hava_cok_model_olmazsa_tek_model(monkeypatch):
    istekler = []

    def getir(adres, *_):
        istekler.append(adres)
        if "models=" in adres:
            raise SenaryoHatasi("Hava tahmini verisine ulaşılamadı. (400)")
        return (
            b'{"daily":{"time":["2026-04-01"],"precipitation_sum":[2],"temperature_2m_mean":[5]}}'
        )

    monkeypatch.setattr(cevrim_ici, "_getir", getir)
    assert cevrim_ici.hava_tahmini(39, 35)["yagis_mm"] == [2]
    assert len(istekler) == 2

    def sinir(*_):
        istekler.append("x")
        raise SenaryoHatasi("günlük kullanım sınırı doldu (429)")

    istekler.clear()
    monkeypatch.setattr(cevrim_ici, "_getir", sinir)
    with pytest.raises(SenaryoHatasi):
        cevrim_ici.hava_tahmini(39, 35)
    assert len(istekler) == 1  # sınır dolduysa ikinci kez istenmez


def test_nehir_orani():
    g = {
        "time": ["2026-04-14", "2026-04-15"],
        "river_discharge_median": [20.0, 5.0],
        "river_discharge_p25": [15.0, 6.0],
        "river_discharge_p75": [30.0, 500.0],
    }
    r = cevrim_ici.nehir_coz({"daily": g}, [10.0] * 12)
    assert r["oran"] == [2.0, 0.5] and r["oran_az"] == [1.5, 0.5] and r["oran_cok"] == [3.0, 8.0]
    with pytest.raises(SenaryoHatasi):
        cevrim_ici.nehir_coz({"daily": g}, [0.0] * 12)


def nehir(o, az, cok):
    return {"tarih": TARIH, "oran": [o] * 7, "oran_az": [az] * 7, "oran_cok": [cok] * 7}


def test_su_tahmini_birlesim():
    g = {"akis_m3s": [10.0] * 12, "yagis_normal_mm": [60.0] * 12}
    s = isletme.su_tahmini(g, GUNLER)
    assert s["az"] == s["orta"] == s["cok"] == pytest.approx([10] * 7)
    s = isletme.su_tahmini(g | {"nehir": nehir(1.5, 1.2, 2.0)}, GUNLER)
    assert (s["az"][3], s["orta"][3], s["cok"][3]) == pytest.approx((12, 15, 20))
    # Hava: normalde günde 2 mm; tahmin de 2 mm, akış normal (10). Nehirle ortalaması 12,5
    hava = {"tarih": TARIH, "yagis_mm": [2.0] * 7, "sicaklik": [10.0] * 7}
    hava |= {"yagis_az_mm": [0.0] * 7, "yagis_cok_mm": [4.0] * 7}
    s = isletme.su_tahmini(g | {"nehir": nehir(1.5, 1.2, 1.6), "hava": hava}, GUNLER)
    assert s["orta"][0] == pytest.approx(12.5) and s["cok"][0] == pytest.approx(16)
    assert s["az"][6] < s["az"][0] < 10  # kuraklık uzadıkça alt sınır düşer
    # Ölçüm yazılınca bant bugün kapanır, sonra açılır
    s = isletme.su_tahmini(g | {"nehir": nehir(1.5, 1.2, 2.0), "bugunku_akis_m3s": 11.0}, GUNLER)
    assert s["az"][0] == pytest.approx(11) == s["cok"][0]
    assert s["cok"][6] - s["az"][6] > s["cok"][1] - s["az"][1] > 0


def test_ayarlanmis_model_kendi_gunlerinde_obur_tahminlerin_yerine_gecer():
    m = {"tarih": TARIH[:3], "orta": [20.0] * 3, "az": [15.0] * 3, "cok": [30.0] * 3}
    g = {"akis_m3s": [10.0] * 12, "yagis_normal_mm": [60.0] * 12, "nehir": nehir(1.5, 1.2, 2.0)}
    s = isletme.su_tahmini(g | {"model": m}, GUNLER)
    assert (s["az"][2], s["orta"][2], s["cok"][2]) == pytest.approx((15, 20, 30))
    assert (s["az"][3], s["orta"][3], s["cok"][3]) == pytest.approx((12, 15, 20))  # GloFAS
    assert "ayarlanmış" in s["kaynak"]
    # Eski tahmin plan günlerini kapsamıyorsa kaynak olarak da yazılmaz
    eski = m | {"tarih": ["2020-01-01"] * 3}
    s = isletme.su_tahmini(g | {"model": eski}, GUNLER)
    assert s["orta"][0] == pytest.approx(15) and "ayarlanmış" not in s["kaynak"]


YER = {"geometry": {"coordinates": [35.0, 39.0, 1234.5]}}


def test_gunluk_hava_coz():
    p = {"20260414": 1.5, "20260415": -999.0, "20260416": 0.0}
    t = {"20260414": -4.0, "20260415": 3.0, "20260416": -999.0}
    r = cevrim_ici.gunluk_coz({"properties": {"parameter": {"PRECTOTCORR": p, "T2M": t}}} | YER)
    assert r == {
        "ilk_gun": "2026-04-14",
        "yagis_mm": [1.5, None, 0.0],
        "sicaklik": [-4.0, 3.0, None],
        "kot_m": 1234.5,
    }
    del p["20260415"]  # atlanan gün sırayı kaydırırdı
    with pytest.raises(SenaryoHatasi):
        cevrim_ici.gunluk_coz({"properties": {"parameter": {"PRECTOTCORR": p, "T2M": t}}} | YER)


@pytest.mark.parametrize("hedef", [None, 3.0])
def test_takvimde_su_araligi(hedef):
    g = takvim_girdisi()
    bas = date.fromisoformat(g["baslangic"])
    t = [(bas + timedelta(days=i)).isoformat() for i in range(7)]
    n = nehir(1.0, 0.5, 1.8) | {"tarih": t}
    r = isletme.takvim(g | {"nehir": n, "son_hacim_hm3": hedef}, model.calistir)
    a = r["aralik"]
    assert (
        a["az"]["enerji_mwh"] < sum(x["enerji_mwh"] for x in r["gunler"]) < a["cok"]["enerji_mwh"]
    )
    assert (
        r["gunler"][2]["gelen_az_m3s"]
        < r["gunler"][2]["gelen_m3s"]
        < r["gunler"][2]["gelen_cok_m3s"]
    )
    assert isletme.takvim(g, model.calistir)["aralik"] is None


def test_akarsu_tahmini_yalniz_ayni_gun_yagisla_ortalanir():
    gunler = [date(2026, 1, 31), date(2026, 2, 1)]
    hava = {"tarih": ["2026-02-01"], "yagis_mm": [40.0], "sicaklik": [8.0]}
    n = {"tarih": [d.isoformat() for d in gunler], "oran": [2.0, 2.0]}
    n |= {"oran_az": [1.5, 1.5], "oran_cok": [2.5, 2.5]}
    g = {"akis_m3s": [3.0] * 12, "yagis_normal_mm": [60.0] * 12, "hava": hava}
    yagistan = isletme.su_tahmini(g, gunler)["orta"]
    assert yagistan[0] == pytest.approx(3) and yagistan[1] > 3.1
    s = isletme.su_tahmini(g | {"nehir": n}, gunler)
    # Yağış tahmini başlamadan önceki gün yalnız GloFAS: 3 x 2, aralığı 3 x 1,5 ile 3 x 2,5
    assert (s["az"][0], s["orta"][0], s["cok"][0]) == pytest.approx((4.5, 6, 7.5))
    assert s["orta"][1] == pytest.approx((6 + yagistan[1]) / 2)
    assert s["kaynak"] == (
        "GloFAS akarsu tahmini (1 gün), yağış tahmini ve GloFAS akarsu tahmini (1 gün)"
    )


def test_modelin_gormedigi_gunlerin_kaynagi_ayri_yazilir():
    # Modelin son günü planın ilk günü: 20 m3/s; öbür iki gün mevsim normali 3 m3/s
    model_ = {k: [20.0] for k in ("orta", "az", "cok")} | {"tarih": ["2026-01-31"]}
    g = {"akis_m3s": [3.0] * 12, "model": model_}
    gunler = [date(2026, 1, 31) + timedelta(days=i) for i in range(3)]
    s = isletme.su_tahmini(g, gunler)
    assert s["orta"] == pytest.approx([20, 3, 3])
    assert s["kaynak"] == "ayarlanmış akış modeli (1 gün), mevsim normali (2 gün)"
    # Planın günlerine değmeyen GloFAS ve normali bilinmeyen yağış hiçbir güne yazılmaz
    eski = {"tarih": ["2026-01-01"], "oran": [2.0], "oran_az": [1.0], "oran_cok": [3.0]}
    hava = {"tarih": ["2026-02-01"], "yagis_mm": [40.0], "sicaklik": [8.0]}
    s2 = isletme.su_tahmini(g | {"nehir": eski, "hava": hava}, gunler)
    assert (s2["orta"], s2["kaynak"]) == (s["orta"], s["kaynak"])
    bir_gun = eski | {"tarih": ["2026-02-02"]}
    s3 = isletme.su_tahmini(g | {"nehir": bir_gun}, gunler)
    assert s3["orta"] == pytest.approx([20, 3, 6])
    assert s3["kaynak"] == (
        "ayarlanmış akış modeli (1 gün), mevsim normali (1 gün), GloFAS akarsu tahmini (1 gün)"
    )
    assert isletme.su_tahmini(g, gunler[:1])["kaynak"] == "ayarlanmış akış modeli"
    assert isletme.su_tahmini(g, gunler[1:])["kaynak"] == "mevsim normali"


def test_yagis_modelinin_debisi_ay_ortalamasini_korur():
    # Ocak 0, şubat 10 m3/s: 31 Ocak'ta motorun normali 0'dır, iki ay arasında doğru çekilirse 4,8 çıkardı
    akis = [0.0, 10.0] + [0.0] * 10
    t = ["2028-01-31", "2028-02-15", "2028-02-29"]
    m = {"tarih": t} | {k: [1.0] * 3 for k in ("oran", "oran_az", "oran_cok")}
    r = sunucu.ISLEMLER["yagis_debisi"]({"akis_m3s": akis, "yagis_modeli": m})
    assert r["orta"][0] == 0 and r["orta"][1] > 10
    gunler = [date.fromisoformat(x) for x in t]
    assert r["orta"] == isletme.su_tahmini({"akis_m3s": akis, "yagis_modeli": m}, gunler)["orta"]
