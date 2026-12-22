"""Temel hidroelektrik denklemleri. Birimler fonksiyon açıklamalarında yazılıdır."""

SU_YOGUNLUGU = 1000.0  # kg/m3
YERCEKIMI = 9.81  # m/s2


def guc_mw(debi_m3s: float, net_dusu_m: float, verim: float) -> float:
    """Türbin gücünü MW olarak verir: P = rho * g * Q * H * eta / 10^6.

    debi_m3s: türbinden geçen debi (m3/s), sıfır veya pozitif
    net_dusu_m: net düşü (m), pozitif
    verim: toplam verim, 0'dan büyük ve en çok 1
    """
    if not debi_m3s >= 0:
        raise ValueError(f"Debi negatif olamaz: {debi_m3s} m3/s")
    if not net_dusu_m > 0:
        raise ValueError(f"Net düşü pozitif olmalı: {net_dusu_m} m")
    if not 0 < verim <= 1:
        raise ValueError(f"Verim 0 ile 1 arasında olmalı: {verim}")
    return SU_YOGUNLUGU * YERCEKIMI * debi_m3s * net_dusu_m * verim / 1e6
