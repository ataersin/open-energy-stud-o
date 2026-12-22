import pytest

from hesplan.simulator import duz_isletme, simule_et

SIFIR = [0] * 24


def test_sabit_debi_elle_hesap(ornek):
    # 27 m3/s x 0,70632 = 19,07064 MW; fiyatların toplamı 52.000 TL/MWh
    s = simule_et(ornek(), [27] * 24, SIFIR)
    assert s.guc_mw[0] == pytest.approx(19.07064)
    assert s.enerji_mwh == pytest.approx(457.69536)
    assert s.gelir_tl == pytest.approx(991_673.28)
    assert s.hacim_hm3 == pytest.approx([5] * 24)
    assert s.ihlaller == ()


def test_sifir_debide_uretim_yok_ve_su_birikir(ornek):
    s = simule_et(ornek(giris_m3s=10, can_suyu_m3s=0), SIFIR, SIFIR)
    assert s.enerji_mwh == s.gelir_tl == 0
    # 10 m3/s x 86.400 s = 864.000 m3
    assert s.son_hacim_hm3 == pytest.approx(5.864)


def test_can_suyu_yolu_hacmi_degistirir(ornek):
    baypas = simule_et(ornek(), [30] * 24, SIFIR)
    turbin = simule_et(ornek(santral={"can_suyu_yolu": "turbin"}), [30] * 24, SIFIR)
    assert turbin.son_hacim_hm3 == pytest.approx(5)
    assert baypas.son_hacim_hm3 == pytest.approx(5 - 3 * 86400 / 1e6)


def test_hacim_artigi_bir_metrekupten_kucuk(ornek):
    s = simule_et(
        ornek(giris_m3s=[(7 * i) % 50 + 0.123 for i in range(24)]),
        [(11 * i) % 60 + 0.456 for i in range(24)],
        [(5 * i) % 9 for i in range(24)],
    )
    assert abs(s.hacim_artigi_m3) < 1


def test_adim_suresi_enerjiyi_ve_hacmi_olcekler(ornek):
    s = simule_et(ornek(adim_saat=0.25, giris_m3s=0, can_suyu_m3s=0), [40] * 24, SIFIR)
    assert s.enerji_mwh == pytest.approx(40 * 0.70632 * 6)
    assert s.son_hacim_hm3 == pytest.approx(5 - 40 * 6 * 3600 / 1e6)


def test_ihlaller_bildirilir(ornek):
    senaryo = ornek(santral={"savak_maks_m3s": 5, "can_suyu_yolu": "turbin"}, giris_m3s=0)
    s = simule_et(senaryo, [61] + [0] * 23, [6] + [0] * 23)
    bulunan = {(i.tur, i.adim): i.miktar for i in s.ihlaller}
    assert bulunan["türbin kapasitesi aşıldı", 0] == pytest.approx(1)
    assert bulunan["savak kapasitesi aşıldı", 0] == pytest.approx(1)
    assert bulunan["can suyu eksik", 1] == pytest.approx(3)
    assert bulunan["son hacim eksik", 23] == pytest.approx(67 * 0.0036)


def test_hacim_sinirlari_bildirilir(ornek):
    turler = lambda s: {i.tur for i in s.ihlaller}
    assert "en az hacmin altında" in turler(simule_et(ornek(giris_m3s=0), [60] * 24, SIFIR))
    assert "en çok hacmin üstünde" in turler(simule_et(ornek(giris_m3s=80), SIFIR, SIFIR))


@pytest.mark.parametrize("plan", [[27] * 23, [-1] * 24, [float("nan")] * 24])
def test_gecersiz_plan_reddedilir(ornek, plan):
    with pytest.raises(ValueError):
        simule_et(ornek(), plan, SIFIR)


def test_duz_isletme(ornek):
    assert duz_isletme(ornek()).gelir_tl == pytest.approx(991_673.28)
    # 80 - 3 = 77 m3/s gelir, 60'ı türbinlenir, 17'si savaklanır: 17 x 24 x 0,0036 hm3
    s = duz_isletme(ornek(giris_m3s=80))
    assert s.savak_hm3 == pytest.approx(1.4688)
    assert s.ihlaller == ()
