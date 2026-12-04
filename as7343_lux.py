"""Estimación de la iluminancia (lux) a partir de las bandas normalizadas del AS7343.

Fórmula:  lux = K_LUX * Σ peso_i * banda_i_norm

  - banda_i_norm: cuentas normalizadas (ganancia y tiempo de integración) que da
    as7343_coap.medir().
  - PESOS_V: salen de ajustar la curva V(λ) del ojo con las curvas del datasheet de cada
    banda. Solo cuentan FY, F5, F4 y F3; el resto pesa 0. NO se tocan al recalibrar.
  - K_LUX: único número de calibración. Es lo ÚNICO que hay que cambiar tras pruebas nuevas.
"""

# ===================== CALIBRACIÓN (lo único que hay que tocar) =====================
# Calibrada con la lámpara incandescente (sesión del 1/12) frente al espectrómetro.
# Solo vale con la tabla GAIN_REL_64 de as7343_coap.py tal como está.
K_LUX = 124.51
# ====================================================================================

PESOS_V = {
    "F1": 0.0,
    "F2": 0.0,
    "FZ": 0.0,
    "F3": 0.0238,    # 475 nm
    "F4": 0.0414,    # 515 nm
    "F5": 0.0851,    # 550 nm
    "FY": 1.0591,    # 555 nm
    "FXL": 0.0,
    "F6": 0.0,
    "F7": 0.0,
    "F8": 0.0,
    "NIR": 0.0,
}


def bandas_norm(valores):
    """Saca de un diccionario de medir() las bandas normalizadas: {"F1": ..., "FY": ...}."""
    return {b: valores[b + "_norm"] for b in PESOS_V}


def suma_ponderada(norm):
    """S = Σ peso_i * banda_i_norm. Los lux estimados son K_LUX * S."""
    return sum(PESOS_V[b] * norm[b] for b in PESOS_V)


def estimar_lux(norm):
    """Lux estimados (nunca negativos)."""
    return max(0.0, K_LUX * suma_ponderada(norm))
