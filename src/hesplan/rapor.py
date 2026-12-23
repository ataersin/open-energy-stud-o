"""Plan sonucunu run.json, plan.csv ve tek dosyalık HTML rapor olarak yazar."""

import csv
import hashlib
import json
import platform
import re
from datetime import UTC, datetime
from html import escape
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path

from hesplan.dogrusal_model import COZUCU_AYARLARI, ESITLIK_PAYLARI
from hesplan.fizik import guc_mw
from hesplan.makine import dusu_ve_verim
from hesplan.senaryo import Senaryo
from hesplan.simulator import Sonuc


def yaz(senaryo: Senaryo, plan: Sonuc, duz: Sonuc, senaryo_yolu: Path, klasor: Path) -> Path:
    """Üç dosyayı yazar, HTML raporun yolunu verir."""
    klasor.mkdir(parents=True, exist_ok=True)
    kayit = calisma_kaydi(senaryo, plan, duz, senaryo_yolu)
    (klasor / "run.json").write_text(
        json.dumps(kayit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    plan_csv(senaryo, plan, klasor / "plan.csv")
    rapor = klasor / "rapor.html"
    rapor.write_text(html(senaryo, plan, duz), encoding="utf-8")
    return rapor


def calisma_kaydi(senaryo: Senaryo, plan: Sonuc, duz: Sonuc, senaryo_yolu: Path) -> dict:
    return {
        **ortak_kayit(senaryo.ad, senaryo_dosyalari(senaryo_yolu)),
        "sonuc": {
            "gelir_tl": plan.gelir_tl,
            "enerji_mwh": plan.enerji_mwh,
            "savak_hm3": plan.savak_hm3,
            "son_hacim_hm3": plan.son_hacim_hm3,
            "hacim_artigi_m3": plan.hacim_artigi_m3,
            "start_sayisi": plan.start_sayisi,
            "start_gideri_tl": plan.start_gideri_tl,
        },
        "duz_isletme": {
            "gelir_tl": duz.gelir_tl,
            "enerji_mwh": duz.enerji_mwh,
            "sinirlara_uyuyor": not duz.ihlaller,
        },
    }


def senaryo_dosyalari(yol: Path) -> list[Path]:
    return [yol, yol.parent / json.loads(yol.read_text("utf-8-sig"))["seri_dosyasi"]]


def ortak_kayit(ad: str, girdiler: list[Path]) -> dict:
    return {
        "senaryo": ad,
        "zaman_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "girdi_sha256": {
            yol.name: hashlib.sha256(yol.read_bytes()).hexdigest() for yol in girdiler
        },
        "surumler": {
            "python": platform.python_version(),
            **{paket: version(paket) for paket in ("hesplan", "numpy", "scipy")},
        },
        "cozucu": {"yontem": "HiGHS", "amaclar_arasi_paylar": ESITLIK_PAYLARI, **COZUCU_AYARLARI},
    }


VARSAYIM_SABIT = (
    "Net düşü ve verim sabittir. Ünite açma kapama ve en küçük türbin debisi hesaba katılmaz."
)
VARSAYIM_MAKINE = (
    "Verim eğrisi, boru kaybı, ünite açma kapama ve en az çalışma süresi hesaba katılır; "
    "düşü rezervuar seviyesiyle değişmez. Gelir, start gideri düşülmüş gelirdir."
)

SUTUNLAR = (
    "zaman",
    "fiyat_tl_mwh",
    "giris_m3s",
    "turbin_m3s",
    "savak_m3s",
    "hacim_hm3",
    "guc_mw",
    "gelir_tl",
)


def _satirlar(senaryo: Senaryo, plan: Sonuc):
    return zip(
        (z.isoformat(timespec="minutes") for z in senaryo.zamanlar),
        senaryo.fiyat_tl_mwh,
        senaryo.giris_m3s,
        plan.turbin_m3s,
        plan.savak_m3s,
        plan.hacim_hm3,
        plan.guc_mw,
        plan.gelir_adim_tl,
        strict=True,
    )


def plan_csv(senaryo: Senaryo, plan: Sonuc, yol: Path) -> None:
    """Türkçe Excel'de doğrudan açılsın diye noktalı virgül ve ondalık virgül kullanır."""
    with yol.open("w", encoding="utf-8-sig", newline="") as dosya:
        yazici = csv.writer(dosya, delimiter=";")
        yazici.writerow([*SUTUNLAR, "calisan_unite"] if plan.unite else SUTUNLAR)
        for i, (zaman, *sayilar) in enumerate(_satirlar(senaryo, plan)):
            unite = [plan.unite[i]] if plan.unite else []
            yazici.writerow([zaman, *(f"{x:.6f}".replace(".", ",") for x in sayilar), *unite])


def sayi(x: float, basamak: int = 0) -> str:
    """1234567.8 -> 1.234.567,8"""
    metin = f"{x + 0.0:,.{basamak}f}"
    if float(metin.replace(",", "")) == 0:
        metin = metin.lstrip("-")
    return metin.replace(",", " ").replace(".", ",").replace(" ", ".")


def html(senaryo: Senaryo, plan: Sonuc, duz: Sonuc) -> str:
    fark = plan.gelir_tl - duz.gelir_tl
    if duz.ihlaller:
        karsilastirma = (
            "Düz işletme bu senaryoda sınırlara uymuyor "
            f"({duz.ihlaller[0].tur}), bu yüzden geliri doğrudan karşılaştırılamaz."
        )
    else:
        yuzde = f" (%{sayi(100 * fark / duz.gelir_tl, 1)})" if duz.gelir_tl > 0 else ""
        karsilastirma = (
            f"Plan, suyu bekletmeden türbinleyen düz işletmeden {sayi(fark)} TL{yuzde} "
            "fazla gelir getiriyor."
        )
        if abs(plan.son_hacim_hm3 - duz.son_hacim_hm3) > 1e-4:
            karsilastirma += (
                f" Son hacimler farklı: planda {sayi(plan.son_hacim_hm3, 2)}, "
                f"düz işletmede {sayi(duz.son_hacim_hm3, 2)} hm³."
            )
    kutular = [
        ("Gelir", sayi(plan.gelir_tl), "TL"),
        ("Enerji", sayi(plan.enerji_mwh, 1), "MWh"),
        ("Savaklanan su", sayi(plan.savak_hm3, 3), "hm³"),
        ("Son hacim", sayi(plan.son_hacim_hm3, 3), "hm³"),
    ]
    if plan.unite:
        kutular.append(("Ünite açma", sayi(plan.start_sayisi), "kez"))
    saatler = [z.strftime("%d.%m %H:%M") for z in senaryo.zamanlar]
    rez = senaryo.rezervuar
    grafikler = [
        ("Fiyat", "TL/MWh", senaryo.fiyat_tl_mwh, 0, []),
        ("Türbin debisi", "m³/s", plan.turbin_m3s, 1, []),
        (
            "Rezervuar hacmi (adım sonu)",
            "hm³",
            plan.hacim_hm3,
            3,
            [("en az", rez.min_hm3), ("en çok", rez.maks_hm3)],
        ),
    ]
    veri = {
        "saat": saatler,
        "adlar": ["Fiyat", "Türbin", "Hacim"],
        "seri": [[sayi(x, b) + " " + birim for x in s] for _, birim, s, b, _ in grafikler],
    }
    satirlar = "".join(
        "<tr><td>"
        + saat
        + "".join(
            f"<td>{sayi(x, b)}" for x, b in zip(satir[1:], (2, 2, 2, 2, 4, 2, 0), strict=True)
        )
        for saat, satir in zip(saatler, _satirlar(senaryo, plan), strict=True)
    )
    parcalar = {
        "BASLIK": escape(senaryo.ad),
        "OZET": karsilastirma,
        "KUTULAR": "".join(
            f"<div><span>{ad}</span><strong>{deger}</strong> {birim}</div>"
            for ad, deger, birim in kutular
        ),
        "GRAFIKLER": "".join(
            f"<figure><figcaption>{ad} <span>{birim}</span></figcaption>"
            f"{svg(seri, basamakli=i < 2, cizgiler=cizgiler, saatler=saatler, ilk=rez.baslangic_hm3)}</figure>"
            for i, (ad, birim, seri, _, cizgiler) in enumerate(grafikler)
        ),
        "VARSAYIM": VARSAYIM_MAKINE if plan.unite else VARSAYIM_SABIT,
        "KONTROL": _elle_kontrol(senaryo, plan, saatler),
        "SATIRLAR": satirlar,
        "VERI": json.dumps(veri, ensure_ascii=False).replace("<", "\\u003c"),
    }
    return doldur("rapor.html", parcalar)


def doldur(sablon_adi: str, parcalar: dict[str, str]) -> str:
    """Şablondaki {{AD}} yerlerini doldurur. Yerleştirilen metin yeniden taranmaz."""
    klasor = files("hesplan")
    parcalar = {
        "STIL": klasor.joinpath("stil.css").read_text("utf-8"),
        "IMLEC": klasor.joinpath("imlec.js").read_text("utf-8"),
        **parcalar,
    }
    sablon = klasor.joinpath(sablon_adi).read_text("utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: parcalar[m[1]], sablon)


def _elle_kontrol(senaryo: Senaryo, plan: Sonuc, saatler: list[str]) -> str:
    """En çok gelir getiren adımın hesabını açık yazar."""
    t = max(range(senaryo.adim_sayisi), key=lambda i: plan.gelir_adim_tl[i])
    s, dt = senaryo.santral, senaryo.adim_saat
    q, savak, can = plan.turbin_m3s[t], plan.savak_m3s[t], senaryo.can_suyu_m3s[t]
    onceki = plan.hacim_hm3[t - 1] if t else senaryo.rezervuar.baslangic_hm3
    baypas = f" − {sayi(can, 2)}" if s.can_suyu_yolu == "baypas" else ""
    dusu, verim = dusu_ve_verim(s, q, plan.unite[t] if plan.unite else 1)
    onceki_unite = plan.unite[t - 1] if plan.unite and t else getattr(s.makine, "bastaki_unite", 0)
    start = max(0, plan.unite[t] - onceki_unite) * s.makine.start_gideri_tl if plan.unite else 0
    start_yazisi = f" − {sayi(start)} TL start gideri" if start else ""
    return (
        f"<p>{saatler[t]} adımı, {sayi(dt, 2)} saat:</p><ul>"
        f"<li>Güç: 1000 × 9,81 × {sayi(q, 2)} × {sayi(dusu, 2)} × {sayi(verim, 3)} / 10⁶ "
        f"= {sayi(guc_mw(q, dusu, verim), 2)} MW"
        f"<li>Gelir: {sayi(plan.guc_mw[t], 2)} MW × {sayi(dt, 2)} saat × "
        f"{sayi(senaryo.fiyat_tl_mwh[t], 2)} TL/MWh{start_yazisi} = {sayi(plan.gelir_adim_tl[t])} TL"
        f"<li>Hacim: {sayi(onceki, 4)} + 0,0036 × {sayi(dt, 2)} × ({sayi(senaryo.giris_m3s[t], 2)} "
        f"− {sayi(q, 2)} − {sayi(savak, 2)}{baypas}) = {sayi(plan.hacim_hm3[t], 4)} hm³</ul>"
    )


EN, BOY, SOL, UST, ALT = 760, 170, 58, 12, 26


def svg(seri, basamakli: bool, cizgiler, saatler, ilk: float) -> str:
    n = len(seri)
    degerler = [*seri, *(y for _, y in cizgiler)]
    alt = min(degerler) if cizgiler else min(0, *degerler)
    ust = max(degerler)
    if ust - alt < 1e-9:
        ust = alt + 1
    if cizgiler:
        pay = (ust - alt) * 0.08
        alt, ust = alt - pay, ust + pay
    adim = (EN - SOL - 10) / n
    x = lambda i: SOL + i * adim
    y = lambda v: UST + (ust - v) / (ust - alt) * (BOY - UST - ALT)

    parca = [f'<svg viewBox="0 0 {EN} {BOY}" data-n="{n}" role="img">']
    isaretler = cizgiler or [("", alt), ("", (alt + ust) / 2), ("", ust)]
    basamak = 0 if ust - alt >= 10 else 2
    for ad, v in isaretler:
        parca.append(
            f'<line class="izgara" x1="{SOL}" x2="{EN - 10}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
            f'<text x="{SOL - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{sayi(v, basamak)}</text>'
        )
        if ad:
            parca.append(f'<text x="{SOL + 4}" y="{y(v) - 4:.1f}">{ad}</text>')
    for i in range(0, n, max(1, -(-n // 8))):
        parca.append(f'<text x="{x(i):.1f}" y="{BOY - 6}">{saatler[i]}</text>')
    if basamakli:  # adım boyunca sabit değer
        nokta = [f"{x(i + k):.1f},{y(v):.1f}" for i, v in enumerate(seri) for k in (0, 1)]
    else:  # başlangıç ve adım sonundaki değerler
        nokta = [f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate([ilk, *seri])]
    parca.append(f'<polyline points="{" ".join(nokta)}"/>')
    parca.append(f'<line class="imlec" y1="{UST}" y2="{BOY - ALT}" x1="-9" x2="-9"/></svg>')
    return "".join(parca)
