import asyncio

from smbus2 import SMBus

import coap_report
from as7343 import BUS, check_id, t_int_ms
from as7343_auto import ATIME, ASTEP, FULL, medir_auto
from as7343_lux import K_LUX, bandas_norm, estimar_lux

# -------- CONFIG --------
COAP_URI = "coap://fluidos.uvigo.es:5685/"
EUI64_HEX = "ba27ebfffefec589"   # distinto al del OPT3001 (cambia el último dígito)
SENSOR = "as7343"                # id en texto
SEND_INTERVAL = 60               # segundos entre envíos
# La K de los lux está en as7343_lux.py (K_LUX)
# ------------------------

# Ganancia real de cada valor de AGAIN, relativa a la de 64x
# (datasheet, Figura 10, columna "Typ"). Es más exacta que la nominal 0,5*2^AGAIN.
# NO cambiar: la calibración de K se hizo con esta tabla.
GAIN_REL_64 = {0: 0.0079, 1: 0.0158, 2: 0.0316, 3: 0.064, 4: 0.124, 5: 0.247,
               6: 0.5, 7: 1.0, 8: 2.0, 9: 4.1, 10: 8.6, 11: 16.9, 12: 34.75}


def medir(bus):
    # medir_auto elige la ganancia y devuelve las cuentas de cada banda
    d, again, saturada = medir_auto(bus)
    tint = t_int_ms(ATIME, ASTEP)
    # Normalización: cuentas / (ganancia relativa a 64x * tiempo de integración).
    # Queda en "cuentas por ms a ganancia 64x", comparable entre medidas con distinta configuración.
    factor = GAIN_REL_64[again] * tint

    valores = {}
    for nombre, cuentas in d.items():
        valores[nombre] = float(cuentas)              # cuentas en bruto
        if nombre != "FD":                            # FD casi siempre satura: no se normaliza
            valores[nombre + "_norm"] = cuentas / factor
    valores["Gain"] = 0.5 * 2 ** again                # ganancia nominal usada
    valores["Tint_ms"] = tint
    valores["Saturated"] = 1.0 if saturada else 0.0   # alguna banda filtrada por encima del 80 %
    valores["FD_Saturated"] = 1.0 if d["FD"] >= FULL - 1 else 0.0
    return valores


async def main_loop():
    with SMBus(BUS) as bus:
        if not check_id(bus):
            print("El sensor no es un AS7343 o no responde")
            return
        while True:
            try:
                v = medir(bus)
                # medir() no se toca; los lux se añaden solo al envío
                lux = estimar_lux(bandas_norm(v))
                enviar = dict(v)
                enviar["Illuminance_lux"] = lux
                print(f"Gain={v['Gain']:g}x  VIS={v['VIS']:.0f} cuentas  "
                      f"lux = {lux:.2f} (K = {K_LUX:g})  saturada={v['Saturated']:.0f}  "
                      f"FD saturado={v['FD_Saturated']:.0f}")
                await coap_report.send(COAP_URI, EUI64_HEX, SENSOR, enviar)
            except Exception as e:
                print(f"Error: {e}")
            await asyncio.sleep(SEND_INTERVAL)


if __name__ == "__main__":
    asyncio.run(main_loop())
