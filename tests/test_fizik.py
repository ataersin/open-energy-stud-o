import pytest

from hesplan.fizik import guc_mw


def test_elle_hesaplanan_guc():
    # 1000 * 9,81 * 60 * 80 * 0,90 = 42.379.200 W
    assert guc_mw(60, 80, 0.90) == pytest.approx(42.3792, rel=1e-12)


def test_sifir_debide_sifir_guc():
    assert guc_mw(0, 80, 0.90) == 0


@pytest.mark.parametrize(
    ("debi", "dusu", "verim"),
    [(-1, 80, 0.9), (60, 0, 0.9), (60, 80, 0), (60, 80, 1.1), (float("nan"), 80, 0.9)],
)
def test_imkansiz_girdi_reddedilir(debi, dusu, verim):
    with pytest.raises(ValueError):
        guc_mw(debi, dusu, verim)
