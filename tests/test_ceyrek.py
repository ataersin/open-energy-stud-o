import numpy as np
import pytest

from hesplan import ceyrek
from hesplan.denetim import SenaryoHatasi


def _g(**k):
    return (
        {"guc": [0, 8, 8, 0], "unite": [0, 1, 1, 0], "fiyat": [1000, 2000, 3000, 1000]}
        | {
            "unite_mw": 10.0,
            "en_az_mw": 3.0,
            "rampa_orani": 1.0,
        }
        | k
    )


def test_saatlik_enerji_ve_sinirlar_korunur():
    r = ceyrek.program(_g())
    p = r["guc"].reshape(4, 4)
    assert p.mean(1) == pytest.approx([0, 8, 8, 0], abs=1e-6)
    assert p.max() <= 10 + 1e-9
    assert r["guc15"].reshape(4, 4).mean(1) == pytest.approx([0, 8, 8, 0], abs=1e-6)
    assert r["kazanc15_tl"] >= 0


def test_yavas_yuklenen_unite_elle_hesap():
    # Dakikada %2 x 10 MW: çeyrek başına 3 MW. Sıfırdan çıkışta en çok 3, 6, 9, 10 MW, ortalama 7.
    r = ceyrek.program(_g(guc=[0, 10, 10], unite=[0, 1, 1], fiyat=[1, 1, 1], rampa_orani=0.02))
    # İlk saat duruyor; ikinci saatte 10 MWh yerine 7 MWh üretilebilir
    assert r["eksik_mwh"] == pytest.approx([0, 3, 0], abs=1e-6)
    assert r["guc"][4:8] == pytest.approx([3, 6, 9, 10], abs=1e-6)
    assert np.abs(np.diff(r["guc"])).max() <= 3 + 1e-9


def test_ceyrek_fiyati_saat_ortalamasini_korur():
    p = ceyrek.ceyrek_fiyati([100, 180, 120])
    assert p.reshape(3, 4).mean(1) == pytest.approx([100, 180, 120])
    assert p[:4] == pytest.approx([70, 90, 110, 130])  # saatlik eğim 80


def test_pahali_ceyrege_kayma_elle_hesap():
    # Tek ünite hep açık, 5 MW, sınır 10. Fiyat saatte 80 artar; saat içinde sapma -30, -10, 10, 30.
    # En iyisi son iki çeyrekte 10 MW: saat başına 5 x (10 + 30 + 10 + 30) / 4 = 100 TL
    r = ceyrek.program(
        _g(guc=[5, 5], unite=[1, 1], fiyat=[1000, 1080], en_az_mw=0.0, rampa_orani=1.0)
    )
    assert r["kazanc15_tl"] == pytest.approx(200, abs=1)


def test_hatali_girdi():
    for k in ({"guc": [1]}, {"unite_mw": 0}, {"rampa_orani": 0}):
        with pytest.raises(SenaryoHatasi):
            ceyrek.program(_g(**k))


def test_surekli_calisan_unitenin_en_az_yuku_gecis_yuzunden_kaybolmaz():
    # A 4-8 MW hep açık, B 1-2 MW ikinci saatte açılıp üçüncünün sonunda durur. Pahalı çeyreğe
    # kaydıran programda bile toplam 4 MW'ın altına inemez.
    g = {
        "guc": [4.5, 5, 5, 4.5],
        "unite": [[1, 0], [1, 1], [1, 1], [1, 0]],
        "unite_mw": [8, 2],
        "en_az_mw": [4, 1],
        "fiyat": [500, 3000, 500, 3000],
        "rampa_orani": 0.05,
    }
    r = ceyrek.program(g)
    for ad in ("guc", "guc15"):
        assert min(r[ad]) >= 4 - 1e-9
    assert np.array(r["guc"]).reshape(4, 4).mean(axis=1) == pytest.approx([4.5, 5, 5, 4.5])
    assert sum(r["eksik_mwh"]) == pytest.approx(0, abs=1e-9)
