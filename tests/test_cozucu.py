"""Çözücü, isteklerin kısa ömürlü iş parçacıklarında değil kendi kalıcı kollarında çalışır."""

import threading

import pytest
from scipy import optimize

from hesplan import cozucu
from hesplan.uygulama import model


def test_kisa_omurlu_parcaciklar_cozucuye_dokunmaz(monkeypatch):
    calisan, asil = set(), optimize.linprog
    asil_milp = optimize.milp

    def izle(islev):
        def bir(*a, **k):
            calisan.add(threading.current_thread())
            return islev(*a, **k)

        return bir

    monkeypatch.setattr(optimize, "linprog", izle(asil))
    monkeypatch.setattr(optimize, "milp", izle(asil_milp))
    istekler = [
        threading.Thread(target=lambda: model.calistir(model.yeni_proje())) for _ in range(6)
    ]
    for i in istekler:
        i.start()
    for i in istekler:
        i.join()
    assert calisan and not calisan & {*istekler, threading.main_thread()}
    assert all(p.is_alive() for p in calisan) and len(calisan) <= cozucu.KOL


def test_sonuc_ve_hata_cagirana_doner():
    # En çok x + y, x + 2y <= 4, x <= 3: köşe (3, 0,5)
    r = cozucu.linprog([-1, -1], A_ub=[[1, 2]], b_ub=[4], bounds=[(0, 3), (0, None)])
    assert r.x == pytest.approx([3, 0.5])
    with pytest.raises(ValueError):
        cozucu.linprog([1, 1], A_ub=[[1, 2, 3]], b_ub=[4])
    assert cozucu.linprog([1], bounds=[(2, 5)]).fun == pytest.approx(2)
