"""Yağmur ve kar modeli: elle hesaplanan kar deposu ve uydurma havayla bilinmesi gereken sonuçlar."""

from datetime import date, timedelta

import numpy as np
import pytest

from hesplan import isletme, yagmur_kar
from hesplan.denetim import SenaryoHatasi

ILK = date(2014, 1, 1)
BUGUN = date(2026, 3, 1)


def _gecmis(yagis=lambda d: 2.0, sicaklik=None, son=BUGUN - timedelta(days=3)):
    """Kışı soğuk, yazı sıcak uydurma hava: ocakta -5 °C, temmuzda 15 °C."""
    gunler = [ILK + timedelta(days=i) for i in range((son - ILK).days + 1)]
    mevsim = sicaklik or (
        lambda d: 5 - 10 * np.cos(2 * np.pi * (d.timetuple().tm_yday - 15) / 365.25)
    )
    return {
        "ilk_gun": ILK.isoformat(),
        "yagis_mm": [float(yagis(d)) for d in gunler],
        "sicaklik": [float(mevsim(d)) for d in gunler],
        "kot_m": 1000.0,
    }


def _tahmin(gecmis, **ek):
    g = {"gecmis": gecmis, "enlem": 39.0, "baslangic": "2026-02-22", "gun": 38}
    return yagmur_kar.tahmin(g | ek)


def test_kar_deposu_elle():
    # 1. gün 10 mm, 0 °C: kuşaklar -4,5 -1,5 1,5 4,5 °C; kar payları 1, 1, 0,375, 0
    # Erime 2 mm/°C: üçüncü kuşakta 3 mm, depodaki 3,75'ten; 2. gün kuru, 0 °C: kalan 0,75 erir
    # 3. gün kuru, 6 °C: kuşaklar 1,5 4,5 7,5 10,5; ilkinde 3, ikincide 9 mm erir
    y, t = np.array([[10.0], [0.0], [0.0]]), np.array([[0.0], [0.0], [6.0]])
    r = {k: v[:, 0] for k, v in yagmur_kar.kar_deposu(y, t, np.array([2.0])).items()}
    assert r["kar"] == pytest.approx([23.75 / 4, 0, 0])
    assert r["yagmur"] == pytest.approx([10 - 23.75 / 4, 0, 0])
    assert r["erime"] == pytest.approx([3 / 4, 0.75 / 4, 12 / 4])
    assert r["depo"] == pytest.approx([20.75 / 4, 20 / 4, 8 / 4])


def test_her_yil_ayni_hava_normal_akis_verir():
    r = _tahmin(_gecmis())
    # Normal, aylık ortalamalardan geçen doğrudur; erimenin gün gün eğrisi ondan biraz sapabilir
    assert np.mean(r["oran"]) == pytest.approx(1, abs=0.1)
    assert r["oran"] == pytest.approx([1.0] * 38, abs=0.2)
    assert r["kar_deposu_mm"][7] == pytest.approx(r["kar_normali_mm"][7], rel=0.05)
    assert r["kaynak"][:5] == ["kayit"] * 5 and r["kaynak"][5:] == ["gecmis_yillar"] * 33
    assert r["kayit_sonu"] == "2026-02-26"
    # Aralık, model hatası kadardır: hava her yıl aynı
    assert r["oran_az"][20] < 0.5 * r["oran"][20] and r["oran_cok"][20] > 1.4 * r["oran"][20]


def test_karli_kis_ilkbahar_akisini_artirir():
    olagan = _tahmin(_gecmis())
    karli = _tahmin(_gecmis(lambda d: 4.0 if d >= date(2025, 12, 1) else 2.0))
    kurak = _tahmin(_gecmis(lambda d: 0.0 if d >= date(2025, 12, 1) else 2.0))
    # Kar depolandığı için etkisi, yağışın normale döndüğü mart sonunda da sürer
    assert kurak["oran"][-1] < olagan["oran"][-1] - 0.1
    assert karli["oran"][-1] > olagan["oran"][-1] + 0.1
    assert karli["kar_deposu_mm"][7] > 1.6 * olagan["kar_deposu_mm"][7]
    assert karli["kar_normali_mm"][7] < 1.2 * olagan["kar_normali_mm"][7]


def test_yuksek_havzada_daha_cok_kar():
    alcak, yuksek = (_tahmin(_gecmis(), havza_kot_m=k) for k in (1000, 2000))
    assert yuksek["sicaklik"][0] == pytest.approx(alcak["sicaklik"][0] - 6.5, abs=0.01)
    assert yuksek["kar_deposu_mm"][0] > alcak["kar_deposu_mm"][0] + 20


def test_hava_tahmini_kaydin_bittigi_gunden_sonra_kullanilir():
    tarih = [(BUGUN + timedelta(days=i)).isoformat() for i in range(-7, 16)]
    hava = {"tarih": tarih, "yagis_mm": [30.0] * 23, "sicaklik": [12.0] * 23, "kot_m": 1000.0}
    hava |= {"yagis_az_mm": [0.0] * 23, "yagis_cok_mm": [60.0] * 23}
    ilik = _gecmis(sicaklik=lambda d: 12.0)  # kar yok; fark yalnız yağmurdan gelir
    r, kuru = (
        _tahmin(ilik, hava=h)
        for h in (hava, hava | {k: [0.0] * 23 for k in hava if k.startswith("yagis")})
    )
    assert r["kaynak"] == ["kayit"] * 5 + ["tahmin"] * 18 + ["gecmis_yillar"] * 15
    assert np.add(r["yagmur_mm"], r["kar_mm"])[4:6] == pytest.approx([2, 30], abs=0.01)
    assert r["sicaklik"][6] == pytest.approx(12)
    assert r["oran"][12] > 1.5
    assert kuru["oran"][12] < 1
    # Önceki günler gelecekteki havadan etkilenmez
    assert r["oran"][:5] == kuru["oran"][:5]
    # Tahmin noktası havzadan 1000 m aşağıdaysa havza 6,5 °C soğuktur
    asagi = _tahmin(ilik, hava=hava | {"kot_m": 0.0})
    assert asagi["sicaklik"][6] == pytest.approx(5.5)


def test_eksik_kayit():
    g = _gecmis()
    g["yagis_mm"][-3:] = [None] * 3  # NASA'nın son günleri henüz yok
    assert _tahmin(g)["kayit_sonu"] == "2026-02-23"
    g["yagis_mm"][100:800] = [None] * 700
    with pytest.raises(SenaryoHatasi, match="boş"):
        _tahmin(g)
    with pytest.raises(SenaryoHatasi, match="yedi yıllık"):
        _tahmin(_gecmis(), baslangic="2019-01-01")


def test_plan_yagmur_ve_kar_modelini_glofasla_ortalar():
    gunler = [BUGUN + timedelta(days=i) for i in range(3)]
    tarih = [d.isoformat() for d in gunler]
    m = {"tarih": tarih[:2], "oran": [0.8] * 2, "oran_az": [0.4] * 2, "oran_cok": [1.3] * 2}
    n = {"tarih": tarih[1:], "oran": [1.5] * 2, "oran_az": [1.2] * 2, "oran_cok": [2.0] * 2}
    hava = {"tarih": tarih, "yagis_mm": [50.0] * 3, "sicaklik": [9.0] * 3}
    g = {"akis_m3s": [10.0] * 12, "yagis_normal_mm": [60.0] * 12, "hava": hava}
    s = isletme.su_tahmini(g | {"yagis_modeli": m, "nehir": n}, gunler)
    # 1. gün yalnız model: 8; 2. gün (8 + 15) / 2; 3. gün modelin görmediği yağış hesabı ve GloFAS
    assert s["orta"][:2] == pytest.approx([8, 11.5])
    assert (s["az"][1], s["cok"][1]) == pytest.approx((4, 20))
    assert s["kaynak"].startswith("yağmur ve kar modeli (1 gün), yağmur ve kar modeli ve GloFAS")


def test_havanin_nereden_geldigi_gun_gun_yazilir():
    g = _gecmis()
    bas = (date(2026, 2, 22) - ILK).days
    g["yagis_mm"][bas + 1] = None  # kayıttaki tek boşluk
    tarih = [(date(2026, 2, 27) + timedelta(days=i)).isoformat() for i in range(4)]
    hava = {"tarih": tarih, "yagis_mm": [1.0, 1.0, 1.0, None], "sicaklik": [2.0, 2.0, None, 2.0]}
    r = _tahmin(g, hava=hava | {"elle": [False, True, False, False]})
    assert r["kaynak"][:9] == [
        "kayit",
        "doldurulan",
        *["kayit"] * 3,
        "tahmin",
        "elle",
        "sicaklik_gecmisten",
        "gecmis_yillar",
    ]


def test_surekli_don_bildirilir():
    # Günde 2 mm, hep -10 °C: kar hiç erimez, yılın her günü bir önceki yıldan çoktur
    assert _tahmin(_gecmis(sicaklik=lambda d: -10.0))["yaz_kari_mm"] > 1000
    assert _tahmin(_gecmis(sicaklik=lambda d: 12.0))["yaz_kari_mm"] == 0
