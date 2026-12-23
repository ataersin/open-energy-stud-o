"""Paket hazırlanırken üretilen baraj listesinin birleştirme kuralları (uydurma kayıtlar)."""

import importlib.util
from pathlib import Path

YOL = Path(__file__).parents[1] / "paket" / "baraj_listesi.py"
tanim = importlib.util.spec_from_file_location("baraj_listesi", YOL)
liste = importlib.util.module_from_spec(tanim)
tanim.loader.exec_module(liste)


def test_ayni_barajin_parcalari_birlesir():
    kayitlar = [
        ["Deneme", 39.0, 35.0, "baraj", None, None],
        ["Deneme", 39.01, 35.0, "baraj", None, 40.0],  # 1,1 km ötede: aynı baraj
        ["Deneme", 39.1, 35.0, "baraj", None, None],  # 11 km ötede: başka baraj
        ["Deneme", 39.0, 35.0, "hes", 12.0, None],  # santral ayrı kayıttır
        [None, 39.005, 35.0, "baraj", None, None],  # adlı barajın 0,6 km yanında: atılır
        [None, 38.0, 35.0, "baraj", None, None],
    ]
    assert liste.sadelestir(kayitlar) == [
        ["Deneme", 39.0, 35.0, "baraj", None, 40.0],
        ["Deneme", 39.0, 35.0, "hes", 12.0, None],
        ["Deneme", 39.1, 35.0, "baraj", None, None],
        [None, 38.0, 35.0, "baraj", None, None],
    ]


def test_guc_birimleri():
    assert liste._mw("540 MW") == 540
    assert liste._mw("7,5 MW") == 7.5
    assert liste._mw("1.2 GW") == 1200
    assert liste._mw("800 kW") == 0.8
    assert liste._mw("yes") is None
