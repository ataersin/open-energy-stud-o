import unittest
from dataclasses import replace
from datetime import datetime

from hesplan.denetim import SenaryoHatasi
from hesplan.kaskat import Baglanti, Kaskat
from hesplan.makine import Makine
from hesplan.planlayici import planla_kaskat
from hesplan.senaryo import Rezervuar, Santral, Senaryo
from hesplan.stokastik import OlasilikliSenaryo, planla_stokastik


def _k(g, fiyat=(100, 110), makine=None):
    s = Senaryo("HES", datetime.fromisoformat("2026-01-01T00:00+03:00"), 1,
                Santral(1 / .00981, 1, 1, makine=makine),
                Rezervuar(0, .0036, .0036, 0), (0, g), (0, 0), fiyat)
    return Kaskat("Havza", (s,))


def _plan(k1, k2, **a):
    return planla_stokastik((OlasilikliSenaryo(k1, .5), OlasilikliSenaryo(k2, .5)),
                           ilk_adim=1, **a)


class TestStokastik(unittest.TestCase):
    def test_elle_ornek(self):
        r = _plan(_k(0), _k(1))
        for a, b in zip((r.eev_tl, r.rp_tl, r.ws_tl), (132.5, 155, 160), strict=True):
            self.assertAlmostEqual(a, b)
        self.assertAlmostEqual(r.vss_tl, 22.5)
        self.assertAlmostEqual(r.evpi_tl, 5)
        self.assertAlmostEqual(r.gercek_rp_tl, r.rp_tl)
        for k in r.planlar:
            assert not k.ihlal_var
            self.assertAlmostEqual(k.hacim_artigi_m3, 0, delta=1e-6)
            self.assertAlmostEqual(k.santraller[0].turbin_m3s[0], 1)

    def test_tek_senaryo(self):
        k = _k(.3)
        r = planla_stokastik([OlasilikliSenaryo(k, 1)], ilk_adim=1)
        assert r.planlar[0] == planla_kaskat(k)
        assert r.rp_tl == r.eev_tl == r.ws_tl

    def test_son_su_degeri(self):
        r = _plan(_k(0), _k(1), son_su_degeri_tl_hm3=(1e5,))
        assert r.rp_tl >= r.eev_tl - 1e-5
        assert r.ws_tl >= r.rp_tl - 1e-5
        for k in r.planlar:
            self.assertAlmostEqual(k.santraller[0].son_hacim_hm3, .0036)
            assert not k.ihlal_var

    def test_ortak_unite(self):
        m = Makine(en_az_calisma_saat=2, en_az_durus_saat=1, start_gideri_tl=5)
        r = _plan(_k(0, makine=m), _k(1, makine=m))
        assert r.eev_tl is None  # Ortalama politika düşük su senaryosunda olanaksız.
        assert r.rp_tl <= r.ws_tl + 1e-5
        a, b = (k.santraller[0] for k in r.planlar)
        assert a.unite[0] == b.unite[0]
        self.assertAlmostEqual(a.turbin_m3s[0], b.turbin_m3s[0], delta=1e-6)
        self.assertAlmostEqual(a.savak_m3s[0], b.savak_m3s[0], delta=1e-6)
        assert not a.ihlaller and not b.ihlaller

    def test_kaskat(self):
        def iki(g):
            k = _k(g)
            s = replace(k.santraller[0], ad="Alt", giris_m3s=(0, 0))
            return Kaskat("İki", k.santraller + (s,), (Baglanti(1, (0,)),))
        r = _plan(iki(0), iki(1))
        for k in r.planlar:
            assert not k.ihlal_var
            self.assertAlmostEqual(k.hacim_artigi_m3, 0, delta=1e-6)

    def test_girdi(self):
        with self.assertRaisesRegex(SenaryoHatasi, "Olasılıklar"):
            planla_stokastik([OlasilikliSenaryo(_k(0), .7)], ilk_adim=1)
        with self.assertRaisesRegex(SenaryoHatasi, "İlk aşamanın"):
            _plan(_k(0), _k(1, fiyat=(90, 110)))
        with self.assertRaisesRegex(SenaryoHatasi, "İlk sürüm"):
            k = _k(0)
            s = k.santraller[0]
            k = replace(k, santraller=(replace(s, rezervuar=replace(
                s.rezervuar, dusu_egrisi=((0, 90), (.0036, 100)))),))
            _plan(k, k)
