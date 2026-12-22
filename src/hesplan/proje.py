"""Proje dosyasını okur; üretim ve geliri elle yazılan değerden veya saatlik plandan alır."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from hesplan.ekonomi import PROJE_ALANLARI, Proje
from hesplan.planlayici import planla
from hesplan.senaryo import SenaryoHatasi, _alanlar, _sayi, senaryo_oku
from hesplan.simulator import Sonuc, duz_isletme

YIL_SAAT = 8760
URETIM_ALANLARI = frozenset({"yillik_enerji_mwh", "ortalama_fiyat_tl_mwh"})


@dataclass(frozen=True)
class ProjeGirdisi:
    ana: Proje
    duz: Proje | None  # düz işletmenin geliriyle aynı proje; plan yoksa None
    notlar: tuple[str, ...]


def proje_oku(yol: str | Path) -> ProjeGirdisi:
    yol = Path(yol)
    try:
        veri = json.loads(yol.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SenaryoHatasi(f"Proje dosyası bulunamadı: {yol}") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as hata:
        raise SenaryoHatasi(f"{yol.name} geçerli bir JSON değil: {hata}") from None

    zorunlu = {"ad", "yatirim_tl", "omur_yil", "iskonto_orani", "sabit_gider_tl_yil"}
    _alanlar(veri, "proje", zorunlu | {"uretim"}, PROJE_ALANLARI - zorunlu - URETIM_ALANLARI)
    uretim = veri.pop("uretim")
    if not isinstance(veri["ad"], str):
        raise SenaryoHatasi("ad metin olmalı")
    if not isinstance(veri["yatirim_tl"], list):
        raise SenaryoHatasi("yatirim_tl yıllara göre liste olmalı, örneğin [1000000, 2000000]")
    veri["yatirim_tl"] = tuple(veri["yatirim_tl"])
    if "yenileme_tl" in veri:
        liste = veri["yenileme_tl"]
        if not isinstance(liste, list) or not all(
            isinstance(x, list) and len(x) == 2 for x in liste
        ):
            raise SenaryoHatasi("yenileme_tl [[yıl, tutar], ...] biçiminde olmalı")
        veri["yenileme_tl"] = tuple((yil, tutar) for yil, tutar in liste)

    if not isinstance(uretim, dict) or "senaryo_dosyasi" not in uretim:
        _alanlar(uretim, "uretim", set(URETIM_ALANLARI))
        return ProjeGirdisi(Proje(**veri, **uretim), None, ())

    _alanlar(uretim, "uretim", {"senaryo_dosyasi", "gelir_gerceklesme_orani"}, {"yila_olcekle"})
    oran = uretim["gelir_gerceklesme_orani"]
    _sayi("gelir_gerceklesme_orani", oran)
    if not 0 < oran <= 1:
        raise SenaryoHatasi(f"gelir_gerceklesme_orani 0 ile 1 arasında olmalı: {oran}")
    if not isinstance(uretim["senaryo_dosyasi"], str):
        raise SenaryoHatasi("senaryo_dosyasi metin olmalı")
    senaryo = senaryo_oku(yol.parent / uretim["senaryo_dosyasi"])
    saat = senaryo.adim_sayisi * senaryo.adim_saat
    yuzde = f"{100 * oran:g}".replace(".", ",")
    notlar = [f"Gelir, fiyatı önceden bilen planın %{yuzde} kadarı alınarak hesaplandı."]
    if not YIL_SAAT <= saat <= YIL_SAAT + 24:
        if uretim.get("yila_olcekle") is not True:
            raise SenaryoHatasi(
                f"Senaryo {saat:g} saat, bir yıl ise {YIL_SAAT} saat. Yıllık senaryo verin veya "
                'sonucun oranlanmasını kabul ediyorsanız "yila_olcekle": true yazın'
            )
        notlar.append(
            f"Üretim {saat:g} saatlik senaryodan yıla oranlandı; mevsimleri temsil etmeyebilir."
        )
    kat = YIL_SAAT / saat
    ana = Proje(**veri, **_uretim(planla(senaryo), kat, oran))
    duz_sonuc = duz_isletme(senaryo)
    if duz_sonuc.ihlaller:
        notlar.append(
            f"Düz işletme sınırlara uymuyor ({duz_sonuc.ihlaller[0].tur}), karşılaştırılmadı."
        )
        return ProjeGirdisi(ana, None, tuple(notlar))
    return ProjeGirdisi(ana, Proje(**veri, **_uretim(duz_sonuc, kat, 1.0)), tuple(notlar))


def _uretim(sonuc: Sonuc, kat: float, oran: float) -> dict[str, float]:
    """Yıllık enerji ile, geliri veren ortalama satış fiyatı."""
    if math.isclose(sonuc.enerji_mwh, 0, abs_tol=1e-9):
        raise SenaryoHatasi("Senaryoda hiç üretim yok, ekonomik analiz yapılamıyor")
    return {
        "yillik_enerji_mwh": sonuc.enerji_mwh * kat,
        "ortalama_fiyat_tl_mwh": oran * sonuc.gelir_tl / sonuc.enerji_mwh,
    }
