"""Türkiye'deki barajların, HES'lerin, akarsuların ve göllerin yerlerini Overture Maps'ten alıp
uygulamaya koyar.

Yalnız kurulum dosyası hazırlanırken çalışır; dosyalar depoda durmaz (.gitignore). Kaynak kayıtlar
OpenStreetMap'tendir, lisansı ODbL'dir. İşletmeci adı alınmaz.

    uv run --no-project --with pyarrow --with shapely python paket/baraj_listesi.py
"""

import json
import math
import os
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

HEDEF = Path(__file__).parents[1] / "src/hesplan/uygulama/web/barajlar.json"
SU_HEDEFI = HEDEF.with_name("akarsular.json")
KOVA = "overturemaps-us-west-2"
KUTU = (25.6, 35.8, 44.9, 42.2)  # batı, güney, doğu, kuzey; derece
EN_AZ_KAYIT = 1000  # bundan azı gelirse kaynak değişmiş demektir
EN_AZ_AKARSU = 5000
SADELIK = 0.0004  # derece, yaklaşık 40 m; akarsu ve göl çizgileri bu kadar sadeleşir
EN_KUCUK_GOL_KM2 = 0.05
BARAJ_GOLU_M = 500  # baraj kaydına kadar yakın göllerin en yakını, o barajın gölü sayılır


def _surum() -> str:
    adres = f"https://{KOVA}.s3.us-west-2.amazonaws.com/?prefix=release/&delimiter=/"
    with urllib.request.urlopen(adres, timeout=60) as yanit:
        return max(re.findall(r"release/(\d{4}-\d\d-\d\d\.\d+)/", yanit.read().decode()))


def _km(a, b) -> float:
    dx = (a[2] - b[2]) * math.cos(math.radians((a[1] + b[1]) / 2))
    return 111.2 * math.hypot(a[1] - b[1], dx)


def _mw(metin: str | None) -> float | None:
    m = re.fullmatch(r"\s*([\d.,]+)\s*([kMG])W[pe]?\s*", metin or "")
    if not m:
        return None
    sayi = float(m[1].replace(",", "."))
    return round(sayi * {"k": 0.001, "M": 1, "G": 1000}[m[2]], 3)


def sadelestir(kayitlar: list[list]) -> list[list]:
    """Aynı barajın parçalarını birleştirir.

    Kayıt: [ad veya None, enlem, boylam, tür, MW, yükseklik m]. Aynı türde ve adda, 5 km'den yakın
    kayıtlar tek olur. Adsız kayıt, aynı türde başka bir kayda 1 km'den yakınsa atılır.
    """
    sonuc: list[list] = []
    hucreler: dict[tuple, list] = {}
    for k in sorted(kayitlar, key=lambda x: (x[0] is None, x[0] or "", x[1], x[2])):
        y, x = int(k[1] * 10), int(k[2] * 10)
        yakin = [
            d
            for a in (-1, 0, 1)
            for b in (-1, 0, 1)
            for d in hucreler.get((k[3], y + a, x + b), [])
            if _km(d, k) < (1 if k[0] is None else 5) and (k[0] is None or d[0] == k[0])
        ]
        if yakin:
            if k[0] is not None:
                for n in (4, 5):
                    yakin[0][n] = max((v for v in (yakin[0][n], k[n]) if v), default=None)
            continue
        sonuc.append(list(k))
        hucreler.setdefault((k[3], y, x), []).append(sonuc[-1])
    return sonuc


def kutuda(x0, y0, x1, y1):
    """Şeklin kutusu ülke kutusuyla kesişiyor mu? Sınırı geçen akarsular ve göller de alınır."""
    bati, guney, dogu, kuzey = KUTU
    return (x0 < dogu) & (x1 > bati) & (y0 < kuzey) & (y1 > guney)


def kodla(noktalar) -> list[int]:
    """[boylam, enlem] çiftleri: ilk nokta, sonra farklar; birim 0,00001 derece."""
    sonuc, x0, y0 = [], 0, 0
    for boylam, enlem in noktalar:
        x, y = round(boylam * 1e5), round(enlem * 1e5)
        if sonuc and (x, y) == (x0, y0):
            continue
        sonuc += [x - x0, y - y0]
        x0, y0 = x, y
    return sonuc


def gol_alanlari(barajlar: list[list], goller: list[tuple[float, object, str | None]]) -> None:
    """Baraj kayıtlarının sonuna gölünün alanını (km2) yazar; bilinmiyorsa None.

    Gölü, 500 m içindeki en yakın göldür. Peş peşe barajlarda alt baraj gölü üst barajın dibine dek
    uzanır; bu yüzden bir göl yalnız bir baraja verilir: önce adı uyana, yoksa en yakınına.
    """
    import shapely

    agac = shapely.STRtree([g[1] for g in goller]) if goller else None
    adaylar: dict[int, list] = {}
    for b in barajlar:
        b.append(None)
        if agac is None or b[3] != "baraj":
            continue
        nokta = shapely.Point(b[2], b[1])
        yakin = agac.query(nokta, predicate="dwithin", distance=BARAJ_GOLU_M / 111_200)
        if len(yakin):
            uzaklik, i = min((nokta.distance(goller[i][1]), int(i)) for i in yakin)
            adaylar.setdefault(i, []).append((uzaklik, b))
    for i, liste in adaylar.items():
        ilk = (goller[i][2] or "").split(" ")[0].casefold()
        adas = [x for x in liste if ilk and (x[1][0] or "").casefold().startswith(ilk)]
        min(adas or liste, key=lambda x: x[0])[1][6] = goller[i][0]


def main() -> int:
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import shapely
    from pyarrow import fs

    ek = {}
    if vekil := os.environ.get("HTTPS_PROXY"):
        v = urlparse(vekil)
        ek["proxy_options"] = {"scheme": v.scheme, "host": v.hostname, "port": v.port}
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", **ek)
    surum = _surum()

    def tablo(yol: str, sutunlar: list[str], suzgec) -> list[dict]:
        veri = ds.dataset(f"{KOVA}/release/{surum}/{yol}/", filesystem=s3, format="parquet")
        return veri.to_table(columns=sutunlar, filter=suzgec).to_pylist()

    ulke = tablo(
        "theme=divisions/type=division_area",
        ["geometry"],
        (pc.field("country") == "TR") & (pc.field("subtype") == "country"),
    )
    sinir = shapely.union_all([shapely.from_wkb(x["geometry"]) for x in ulke])
    shapely.prepare(sinir)
    bati, guney, dogu, kuzey = KUTU
    x0, y0 = pc.field("bbox", "xmin"), pc.field("bbox", "ymin")
    x1, y1 = pc.field("bbox", "xmax"), pc.field("bbox", "ymax")
    satirlar = tablo(
        "theme=base/type=infrastructure",
        ["names", "class", "source_tags", "height", "geometry"],
        (x0 > bati)
        & (x0 < dogu)
        & (y0 > guney)
        & (y0 < kuzey)
        & pc.field("class").isin(["dam", "plant"]),
    )
    kayitlar = []
    for r in satirlar:
        etiket = dict(r["source_tags"] or [])
        hes = r["class"] == "plant"
        if hes and "hydro" not in etiket.get("plant:source", ""):
            continue
        yer = shapely.from_wkb(r["geometry"]).centroid
        if not shapely.contains_xy(sinir, yer.x, yer.y):
            continue
        adlar = r["names"] or {}
        ad = dict(adlar.get("common") or []).get("tr") or adlar.get("primary")
        guc = _mw(etiket.get("plant:output:electricity")) if hes else None
        yuk = r["height"] if not hes and 1 < (r["height"] or 0) < 300 else None
        tur = "hes" if hes else "baraj"
        kayitlar.append([ad, round(yer.y, 5), round(yer.x, 5), tur, guc, yuk])
    liste = sadelestir(kayitlar)
    if len(liste) < EN_AZ_KAYIT:
        print(f"Yalnız {len(liste)} kayıt geldi, liste yazılmadı", file=sys.stderr)
        return 1

    # Akarsular: bütün ırmaklar ve adı olan dereler. Göller: doğal ve baraj gölleri.
    satirlar = tablo(
        "theme=base/type=water",
        ["names", "subtype", "geometry"],
        kutuda(x0, y0, x1, y1) & pc.field("subtype").isin(["river", "stream", "lake", "reservoir"]),
    )
    akarsular, gol_kaydi, goller = [], [], []
    for r in satirlar:
        ad, tur = (r["names"] or {}).get("primary"), r["subtype"]
        if tur == "stream" and not ad:
            continue
        sekil = shapely.from_wkb(r["geometry"])
        if not shapely.intersects(sinir, sekil):
            continue
        sade = shapely.simplify(sekil, SADELIK)
        if tur in ("river", "stream"):
            if sade.geom_type == "LineString":
                akarsular.append([ad, int(tur == "river"), kodla(sade.coords)])
            continue
        alan = shapely.area(sekil) * 111.2**2 * math.cos(math.radians(sekil.centroid.y))
        if alan < EN_KUCUK_GOL_KM2:
            continue
        goller.append((round(alan, 3), sekil, ad))
        parcalar = getattr(sade, "geoms", [sade])
        gol_kaydi.append([ad, round(alan, 2), [kodla(p.exterior.coords) for p in parcalar]])
    if len(akarsular) < EN_AZ_AKARSU:
        print(f"Yalnız {len(akarsular)} akarsu geldi, liste yazılmadı", file=sys.stderr)
        return 1
    gol_alanlari(liste, goller)
    su = {"akarsu": akarsular, "gol": gol_kaydi, "tarih": surum[:10]}
    SU_HEDEFI.write_text(
        json.dumps(su, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    print(f"{len(akarsular)} akarsu, {len(goller)} göl, {SU_HEDEFI.stat().st_size // 1024} KB")

    veri = {"barajlar": liste, "tarih": surum[:10]}
    metin = json.dumps(veri, ensure_ascii=False, separators=(",", ":"))
    HEDEF.write_text(metin, encoding="utf-8")
    print(f"{sum(k[6] is not None for k in liste)} barajın göl alanı bulundu")
    adli = sum(k[0] is not None for k in liste)
    print(f"{len(liste)} kayıt ({adli} adlı), {HEDEF.stat().st_size // 1024} KB, sürüm {surum}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
