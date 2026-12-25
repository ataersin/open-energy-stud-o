"""Paket hazırlanırken üretilen baraj listesinin birleştirme kuralları (uydurma kayıtlar)."""

import importlib.util
from pathlib import Path

import pytest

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


def test_cizgi_farklarla_kodlanir():
    # 0,00001 derece birimiyle ilk nokta, sonra farklar; aynı yere düşen nokta atılır
    assert liste.kodla([(35.0, 39.0), (35.00001, 39.00002), (35.000011, 39.000021)]) == [
        3500000,
        3900000,
        1,
        2,
    ]


def test_gol_kendi_barajina_verilir():
    shapely = pytest.importorskip("shapely")  # yalnız paket hazırlanırken kurulur
    kutu = shapely.box
    # Alt göl, üst barajın dibine dek uzanır: adı uyan alt barajın gölüdür
    alt, ust = kutu(35.0, 39.0, 35.1, 39.05), kutu(35.102, 39.0, 35.15, 39.05)
    barajlar = [
        ["Alt Barajı", 39.02, 34.999, "baraj", None, None],
        ["Üst Barajı", 39.02, 35.1015, "baraj", None, None],
        ["Uzak Barajı", 39.02, 36.0, "baraj", None, None],
        ["Alt HES", 39.02, 34.999, "hes", 5.0, None],
    ]
    liste.gol_alanlari(barajlar, [(48.0, alt, "Alt Barajı Gölü"), (23.0, ust, None)])
    assert [b[6] for b in barajlar] == [48.0, 23.0, None, None]


def test_siniri_gecen_su_alinir():
    bati, guney, dogu, kuzey = liste.KUTU
    orta = (guney + kuzey) / 2
    assert liste.kutuda(bati - 0.1, orta, bati + 0.2, orta + 0.1)  # batıdan giren ırmak
    assert liste.kutuda(dogu - 0.1, guney - 0.3, dogu + 0.4, guney + 0.1)  # köşedeki göl
    assert liste.kutuda(bati - 1, guney - 1, dogu + 1, kuzey + 1)  # kutuyu içine alan
    assert not liste.kutuda(bati - 0.3, orta, bati - 0.1, orta + 0.1)
    assert not liste.kutuda(bati + 1, kuzey + 0.1, bati + 2, kuzey + 0.2)
