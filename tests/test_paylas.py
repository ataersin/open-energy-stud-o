import copy
import json

import pytest

from hesplan.uygulama import depo, model


def ornek():
    p = model.yeni_proje() | {
        "ptf": {"gunler": ["gizli-fiyat"]},
        "kosular": [{"id": "x"}],
        "haftalar": [{"ad": "gizli-hafta"}],
    }
    p["tesisler"] = [{"scada": {"kaynak": "modbus", "adres": "10.1.2.3"}}]
    p["senaryolar"].append(
        {
            "id": "b",
            "ad": "B",
            "girdi": {k: copy.deepcopy(p[k]) for k in ("ptf", "tesisler", "haftalar")},
        }
    )
    return p


@pytest.mark.parametrize("sonuclar", [True, False])
@pytest.mark.parametrize("fiyatlar", [True, False])
def test_paylasilan_kopyada_yalniz_istenen_bulunur(tmp_path, monkeypatch, sonuclar, fiyatlar):
    monkeypatch.setenv("HESPLAN_KLASOR", str(tmp_path))
    monkeypatch.setattr(depo, "klasoru_goster", lambda k: None)
    monkeypatch.setattr(depo, "denetle", lambda p: None)
    p = ornek()
    once = copy.deepcopy(p)
    r = depo.paylas(p, sonuclar, fiyatlar)
    [yol] = (tmp_path / depo.PAYLASILAN).iterdir()
    metin = yol.read_text(encoding="utf-8")
    assert p == once and r == {"yol": str(yol), "bayt": yol.stat().st_size}
    assert "10.1.2.3" not in metin
    assert metin.count("gizli-fiyat") == (2 if fiyatlar else 0)
    assert bool(json.loads(metin)["kosular"]) is sonuclar
    assert metin.count("gizli-hafta") == (2 if sonuclar and fiyatlar else 0)  # iç senaryoda da
