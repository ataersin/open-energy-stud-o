"""Gölün dolması ve buharlaşma: elle hesapla."""

import pytest

from hesplan import gol
from hesplan.denetim import SenaryoHatasi

AY_SN = 31 * 86400
# Yağış, buharlaşma ve eski akış yokken göl yalnız gelen suyla dolar: -17,8 derecede Hargreaves sıfırdır
KURU = {
    "egri": [[105, 13.392, 2.0], [110, 26.784, 2.0]],
    "en_az_hm3": 13.392,
    "akis_m3s": [10.0] * 12,
    "yerel_akis_m3s": [0.0] * 12,
    "alan_km2": 100.0,
    "yagis_mm": [0.0] * 12,
    "sicaklik": [-17.8] * 12,
    "olcum_kotu_m": 110,
    "gol_kotu_m": 110,
    "enlem": 39.0,
    "can_suyu_orani": 0.0,
    "bas_ay": 0,
    "dusu_m": 100.0,
}


def test_dolma_suresi():
    # 10 m3/s ocakta 31 günde 10 x 2.678.400 = 26,784 hm3 getirir: tam bir ayda dolar, yarısı 15,5 günde
    y = gol.dolum(KURU)["yillar"]
    assert y["olagan"]["dolu_ay"] == pytest.approx(1.0)
    assert y["olagan"]["en_az_ay"] == pytest.approx(0.5)
    assert y["olagan"]["hacim_hm3"] == pytest.approx([0, 26.784])
    # Kurakta 7 m3/s: ocakta 18,749 hm3; kalan 8,035 hm3 şubatta (28,25 gün) 13,285 günde, yani 0,47 ay
    assert y["kurak"]["dolu_ay"] == pytest.approx(1.47, abs=0.034)  # hesap adımı ayın otuzda biri
    # %10 can suyu (1 m3/s) 9 m3/s bırakır: 24,106 hm3, bir ayda dolmaz
    assert gol.dolum(KURU | {"can_suyu_orani": 0.1})["yillar"]["olagan"]["dolu_ay"] > 1


def test_kurak_ayda_can_suyu_gelen_suyu_gecmez():
    g = KURU | {"akis_m3s": [0.5] + [10.0] * 11, "can_suyu_orani": 0.1}
    # Can suyu 0,1 x 9,2 = 0,92 yerine 0,9 x 0,5 olur; göle 0,05 m3/s kalır
    v = gol.dolum(g)["yillar"]["olagan"]["hacim_hm3"][1]
    assert v == pytest.approx(0.05 * AY_SN / 1e6)


def test_dolmayan_gol():
    y = gol.dolum(KURU | {"akis_m3s": [0.01] * 12})["yillar"]["olagan"]
    assert y["dolu_ay"] is None and y["en_az_ay"] is None
    with pytest.raises(SenaryoHatasi, match="Göl hacmi"):
        gol.dolum(KURU | {"egri": [[105, 0.0, 0.0]]})


def test_buharlasma_fao_ornegi():
    # FAO-56 Örnek 20: Lyon (45,72 K), temmuz, ortalama 20,7 derece, gün farkı 11,8: 5,0 mm/gün.
    # Burada gün farkı 12 kabul edilir ve sonuç 1,05 ile çarpılır.
    beklenen = 5.0 * (12 / 11.8) ** 0.5 * 1.05 * 31
    assert gol.goldeki_buharlasma_mm([20.7] * 12, 45.72)[6] == pytest.approx(beklenen, rel=0.02)


def test_net_kayip_ve_enerji():
    # Alan 2 km2. Her ay 50 mm yağar; eskiden bu toprağın verdiği akış: 100 km2'den 1 m3/s
    g = KURU | {"yagis_mm": [50.0] * 12, "yerel_akis_m3s": [1.0] * 12, "akis_m3s": [5.0] * 12}
    r = gol.dolum(g)
    # Ocak: 1 x 2.678.400 m3 / 100 km2 = 26,784 mm; buharlaşma yok: 26,784 - 50 = -23,216 mm x 2 km2
    assert r["net_kayip_hm3"][0] == pytest.approx(-23.216 * 2 / 1000)
    yil_mm = 365.25 * 0.864 - 600
    assert r["net_kayip_yil_hm3"] == pytest.approx(yil_mm * 2 / 1000)
    # 1 hm3 suyun 100 m düşüde, 0,9 verimle enerjisi 1e9 x 9,81 x 100 x 0,9 / 3,6e9 = 245,25 MWh
    assert r["kayip_mwh"] == pytest.approx(yil_mm * 2 / 1000 * 245.25)
    assert r["net_kayip_m3s"][0] * AY_SN / 1e6 == pytest.approx(r["net_kayip_hm3"][0])


def test_yuksekteki_gol_serindir():
    sicak = KURU | {"sicaklik": [15.0] * 12, "olcum_kotu_m": 110}
    a = gol.dolum(sicak)["buharlasma_yil_mm"]
    # 1000 m yukarıda sıcaklık 6,5 derece düşer: (15 - 6,5 + 17,8) / (15 + 17,8)
    b = gol.dolum(sicak | {"gol_kotu_m": 1110})["buharlasma_yil_mm"]
    assert b / a == pytest.approx(26.3 / 32.8)
