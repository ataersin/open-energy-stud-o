"""Site yoğunken kullanıcıya internetinin bozuk olduğu söylenmez."""

import urllib.error

import pytest

from hesplan.denetim import SenaryoHatasi
from hesplan.uygulama import cevrim_ici


@pytest.mark.parametrize(
    ("hata", "beklenen"),
    [
        (urllib.error.HTTPError("http://x", 429, "sınır", {}, None), "günlük kullanım sınırı"),
        (urllib.error.HTTPError("http://x", 504, "yoğun", {}, None), "yoğun"),
        (urllib.error.URLError("bağlantı yok"), "bağlantısını denetleyip"),
    ],
)
def test_ag_hatasi_nedenini_dogru_soyler(monkeypatch, hata, beklenen):
    def ac(*_a, **_k):
        raise hata

    monkeypatch.setattr(cevrim_ici.urllib.request, "urlopen", ac)
    with pytest.raises(SenaryoHatasi, match=beklenen):
        cevrim_ici.hava_tahmini(39.0, 35.0)
