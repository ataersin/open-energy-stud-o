"""Gelen debi: DSİ havza ortalaması ve GloFAS hücresinin seçimi."""

import json
import urllib.parse

import pytest

from hesplan import havza, havza_verimi
from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import cevrim_ici, sunucu


def test_havza_toplami_yayimlanan_toplamdir():
    # Tablo 52'nin toplam satırı: 178,70 km3 (satırlar 0,1'e yuvarlı); alan 778.493 km2
    assert len(havza_verimi.HAVZALAR) == 25
    assert sum(h[2] for h in havza_verimi.HAVZALAR) == pytest.approx(178.70, abs=0.3)
    assert sum(h[1] for h in havza_verimi.HAVZALAR) == pytest.approx(778_493, abs=10)


def test_havzanin_icinde_yayimlanan_ortalama_cikar():
    # Kızılırmak 6,5 km3 / 82.181 km2 = 79,1 mm; yerin yağıştan akışı havzanınkiyle aynıysa kat 1
    r = havza_verimi.akis_derinligi(39.2, 36.2, 94)
    assert r["havza"] == "Kızılırmak" and r["akis_mm"] == pytest.approx(79.1, rel=0.01)
    # 16 kat yağışlı yer 16 ** 0,25 = 2 kat, daha fazlası da 2 kat; kupkuru yer yarısı
    assert havza_verimi.akis_derinligi(39.2, 36.2, 94 * 16)["yerel_kat"] == pytest.approx(
        2, rel=0.01
    )
    assert havza_verimi.akis_derinligi(39.2, 36.2, 94 * 100)["yerel_kat"] == 2
    assert havza_verimi.akis_derinligi(39.2, 36.2, 0)["yerel_kat"] == 0.5


def test_turkiye_disinda_ve_sinirda():
    assert havza_verimi.akis_derinligi(48.0, 11.0, 300) is None
    # Batum (Gürcistan) ve Halep (Suriye) örnek noktalara yakındır ama Türkiye'de değildir
    for enlem, boylam in ((41.65, 41.64), (36.2, 37.15)):
        assert havza_verimi.akis_derinligi(enlem, boylam, 300) is None
    # Hopa, Cizre, Antakya, Edirne ve İğneada içeridedir
    for yer in ((41.39, 41.43), (37.33, 42.19), (36.2, 36.16), (41.68, 26.56), (41.88, 27.99)):
        assert havza_verimi.akis_derinligi(*yer, 300)
    # Antalya (632 mm) ile Burdur (32 mm) arasında değer ikisinin arasındadır, sıçramaz
    a, b = (havza_verimi.akis_derinligi(37.55, x, 150)["havza_mm"] for x in (30.33, 30.34))
    assert 32 < a < 632 and abs(a - b) < 0.1 * a  # 0,9 km arayla


def test_debi_alan_carpi_akistir():
    yagis, sicaklik = [50.0] * 12, [10.0] * 12
    eski = havza.aylik_akis(yagis, sicaklik, 39.2, 1000)
    yeni = havza.aylik_akis(yagis, sicaklik, 39.2, 1000, 36.2)
    assert eski["havza"] is None and eski["akis_mm"] == eski["turc_mm"] == yeni["turc_mm"]
    # mm x km2 x 1000 = m3; yılda 31.557.600 s
    m3s = yeni["havza"]["akis_mm"] * 1000 * 1000 / (365.25 * 86400)
    assert yeni["ortalama_m3s"] == pytest.approx(m3s)
    # Aylara dağılım değişmez
    oran = [y / e for y, e in zip(yeni["debi_m3s"], eski["debi_m3s"], strict=True)]
    assert oran == pytest.approx([oran[0]] * 12)
    assert havza.aylik_akis(yagis, sicaklik, 48.0, 1000, 11.0)["havza"] is None


def test_yagissiz_yilda_akis_yoktur():
    r = havza.aylik_akis([0.0] * 12, [10.0] * 12, 39.2, 1000, 36.2)
    assert r["debi_m3s"] == [0.0] * 12 and r["havza"] is None and not r["yagistan_cok"]
    # Yılda 24 mm yağış, havzanın en az yarısı (39,6 mm) kadar akış: çelişki bildirilir
    r = havza.aylik_akis([2.0] * 12, [10.0] * 12, 39.2, 1000, 36.2)
    assert r["akis_mm"] == pytest.approx(79.1 / 2, rel=0.01) and r["yagistan_cok"]
    assert not havza.aylik_akis([40.0] * 12, [10.0] * 12, 39.2, 1000, 36.2)["yagistan_cok"]


def test_secilen_hucre_tahminde_de_kullanilir(monkeypatch):
    istenen = []

    def model(enlem, boylam, beklenen=None):
        istenen.append((enlem, boylam, beklenen))
        return {
            "hucre": {"enlem": enlem, "boylam": boylam, "tasindi": False},
            "debi_m3s": [2.0] * 12,
        }

    monkeypatch.setattr(cevrim_ici, "model_debisi", model)
    monkeypatch.setattr(cevrim_ici, "_getir", lambda adres, *_: istenen.append(adres) or b"{}")
    monkeypatch.setattr(cevrim_ici, "nehir_coz", lambda veri, normal: {"normal": normal})
    r = cevrim_ici.nehir_tahmini(38.0, 40.0, 30.0, {"enlem": 38.05, "boylam": 40.0})
    # Debi 10'dan 30'a düzeltilmiş olsa da haritada seçilen hücre kalır
    assert istenen[0] == (38.05, 40.0, None) and "latitude=38.05&" in istenen[1]
    assert r["hucre"]["enlem"] == 38.05


def _sahte_glofas(monkeypatch, debiler):
    """debiler: (satır, sütun) -> m3/s; ortadaki (0, 0)."""
    istekler = []

    def getir(adres, *_):
        s = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(adres).query).items()}
        istekler.append(s)
        yerler = zip(s["latitude"].split(","), s["longitude"].split(","), strict=True)
        q = [
            debiler.get((round((float(e) - 38) / 0.05), round((float(b) - 40) / 0.05)))
            for e, b in yerler
        ]
        return json.dumps([{"daily": {"river_discharge": [x, x, None]}} for x in q]).encode()

    monkeypatch.setattr(cevrim_ici, "_getir", getir)
    return istekler


def test_akarsu_yan_hucredeyse_o_alinir(monkeypatch):
    istekler = _sahte_glofas(monkeypatch, {(0, 0): 0.8, (1, 0): 155.0, (0, 1): 20.0})
    r = cevrim_ici.akarsu_hucresi(38.0, 40.0, 250.0)
    assert r == {"enlem": 38.05, "boylam": 40.0, "tasindi": True}
    assert len(istekler) == 1 and len(istekler[0]["latitude"].split(",")) == 9


def test_ortadaki_hucre_yeterince_iyiyse_kalir(monkeypatch):
    _sahte_glofas(monkeypatch, {(0, 0): 8.0, (1, 0): 10.0, (1, 1): 400.0})
    assert not cevrim_ici.akarsu_hucresi(38.0, 40.0, 10.0)["tasindi"]
    # Beklenen debi bilinmiyorsa internete çıkılmadan verilen yer kullanılır
    monkeypatch.setattr(cevrim_ici, "_getir", None)
    assert cevrim_ici.akarsu_hucresi(38.0, 40.0, None)["enlem"] == 38.0


def test_glofasta_akarsu_yoksa(monkeypatch):
    _sahte_glofas(monkeypatch, {})
    with pytest.raises(SenaryoHatasi, match="akarsu debisi yok"):
        cevrim_ici.akarsu_hucresi(38.0, 40.0, 10.0)


def test_buyuk_havzada_cikis_noktasi_degil_butun_alan_kullanilir():
    # Biri Kızılırmak'ın (79,1 mm), biri Meriç'in (1,6 km3 / 14.486 km2 = 110,5 mm) örnek noktası
    noktalar = [(39.2, 36.2), (41.3, 26.7)]
    kot = sum(havza_verimi.hucre_kotu(*n) for n in noktalar) / 2
    r = havza_verimi.havza_akisi(noktalar, 94, kot)
    assert r["havza_mm"] == pytest.approx((79.1 + 110.5) / 2, rel=0.01)
    assert r["kot_kat"] == pytest.approx(1) and r["kot_farki_m"] == pytest.approx(0)
    # Yurt dışındaki noktaya DSİ değeri uygulanmaz; hepsi dışarıdaysa DSİ değeri yoktur
    assert havza_verimi.havza_akisi([(39.2, 36.2), (48, 11)], 94, 0)["havza_mm"] == pytest.approx(
        79.1, rel=0.01
    )
    assert havza_verimi.havza_akisi([(48.0, 11.0)], 94, 500) is None


@pytest.mark.parametrize("dis", [0, 1, 3])
def test_sinirin_otesindeki_pay_yagistan_hesaplanir(dis):
    """Bir nokta içeride (DSİ'den), `dis` nokta dışarıda (Turc, 20 mm); kot farkı yok."""
    ic, dista = (39.2, 36.2), (36.0, 43.75)
    noktalar = [ic] + [dista] * dis
    kot = sum(havza_verimi.hucre_kotu(*n) for n in noktalar) / len(noktalar)
    icteki = havza_verimi.akis_derinligi(*ic, 20)["akis_mm"]
    r = havza_verimi.havza_akisi(noktalar, 20, kot)
    assert r["ic_oran"] == pytest.approx(1 / (1 + dis)) and r["kot_kat"] == pytest.approx(1)
    assert r["akis_mm"] == pytest.approx((icteki + 20 * dis) / (1 + dis))


def test_yerel_yagis_olcumunde_yukseklik_duzeltmesi_yapilmaz():
    nokta = (39.2, 36.2)
    kot = havza_verimi.hucre_kotu(*nokta) + 500
    r = havza_verimi.havza_akisi([nokta], 94, kot, hucre_yagisi=False)
    assert r["akis_mm"] == pytest.approx(havza_verimi.akis_derinligi(*nokta, 94)["akis_mm"])
    assert r["kot_farki_m"] == pytest.approx(500)


@pytest.mark.parametrize("fark, kat", [(500, 1.6487), (-250, 0.7788), (3000, 2), (-3000, 0.5)])
def test_hucresinden_yuksek_havza_daha_cok_akar(fark, kat):
    nokta = (39.2, 36.2)
    duz = havza_verimi.akis_derinligi(*nokta, 94)["akis_mm"]
    r = havza_verimi.havza_akisi([nokta], 94, havza_verimi.hucre_kotu(*nokta) + fark)
    assert r["akis_mm"] / duz == pytest.approx(kat, rel=1e-3)


def test_hucre_kotu_nasanin_verdigidir():
    # NASA POWER yanıtlarından: 37,5 K 26,875 D 47 m; 37,5 K 27,5 D 204 m; tablo dışı yer en yakınını alır
    assert havza_verimi.hucre_kotu(37.5, 26.875) == 47
    assert havza_verimi.hucre_kotu(37.6, 27.4) == 204
    assert havza_verimi.hucre_kotu(37.5, 26.3) == 47


def test_sunucu_havza_noktalarini_kullanir_ve_denetler():
    ortak = {
        "yagis_mm": [50.0] * 12,
        "sicaklik": [0, 1, 5, 10, 14, 18, 22, 22, 17, 12, 6, 2],
        "enlem": 39.2,
        "boylam": 36.2,
        "alan_km2": 100.0,
        "olcum_kotu": 1200.0,
        "hedef_kot": havza_verimi.hucre_kotu(39.2, 36.2) + 500,
    }
    akis = sunucu.ISLEMLER["akis"]
    tek, alan = akis(ortak), akis(ortak | {"havza_noktalari": [[39.2, 36.2]]})
    assert alan["ortalama_m3s"] / tek["ortalama_m3s"] == pytest.approx(1.6487, rel=1e-3)
    yerel = akis(ortak | {"havza_noktalari": [[39.2, 36.2]], "hucre_yagisi": False})
    assert yerel["ortalama_m3s"] == pytest.approx(tek["ortalama_m3s"])
    for bozuk in ("x", [[39.2]], [[39.2, "a"]], [[39.2, 36.2]] * 201):
        with pytest.raises(SenaryoHatasi):
            akis(ortak | {"havza_noktalari": bozuk})
