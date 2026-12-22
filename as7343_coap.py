import time

from smbus2 import SMBus

from as7343 import (BUS, REG_ENABLE, PON, SP_EN,
                    CHANNELS, check_id, update_bits, configure, measure)

ATIME, ASTEP = 29, 599
FULL = (ATIME + 1) * (ASTEP + 1)   # fondo de escala: 18000 cuentas
AGAIN_MIN, AGAIN_MAX = 0, 12       # 0,5x ... 2048x
LLENADO_BAJO = 0.20                # si la banda más llena no llega al 20 %, se sube la ganancia
LLENADO_ALTO = 0.80                # por encima del 80 % se considera saturada (margen de seguridad)


def medir_una_vez(bus, again):
    # Se enciende el sensor solo durante la medida y se apaga al terminar
    update_bits(bus, REG_ENABLE, PON, PON)
    try:
        time.sleep(0.01)
        configure(bus, ATIME, ASTEP, again)
        data, _, status2, _ = measure(bus)
    finally:
        update_bits(bus, REG_ENABLE, PON | SP_EN, 0)
    return data, status2


def bandas(data):
    """Un valor por banda (VIS y FD se repiten en los 3 ciclos: se queda el primero)."""
    d = {}
    for i, nombre in enumerate(CHANNELS):
        if nombre not in d:
            d[nombre] = data[i]
    return d


def medir_auto(bus, again=5, max_pasos=12):
    """Ajusta la ganancia hasta que ninguna banda filtrada pase del 80 % y la más llena
    llegue al 20 %. FD no cuenta: satura mucho antes y dispara los indicadores de
    saturación de STATUS2, que son globales (se comprobó con as7343_trace.py).
    Devuelve (cuentas por banda, AGAIN usado, si sigue saturada)."""
    techo = None   # ganancia a la que ya hubo saturación: no se vuelve a subir hasta ella
    for _ in range(max_pasos):
        again_medido = again   # ganancia con la que se hace ESTA medida (abajo 'again' puede cambiar)
        data, _ = medir_una_vez(bus, again_medido)
        d = bandas(data)
        llenado = max(v for n, v in d.items() if n != "FD") / FULL
        saturada = llenado >= LLENADO_ALTO
        if saturada and again > AGAIN_MIN:
            techo = again
            again -= 1
        elif (llenado < LLENADO_BAJO and again < AGAIN_MAX
              and (techo is None or again + 1 < techo)):
            again += 1
        else:
            return d, again, saturada
    # Se agotaron los pasos: d y saturada son de la última medida, así que la ganancia
    # devuelta tiene que ser la de esa medida y no la que se acaba de modificar.
    return d, again_medido, saturada


if __name__ == "__main__":
    with SMBus(BUS) as bus:
        if not check_id(bus):
            raise SystemExit("No es un AS7343 o no responde")
        d, again, saturada = medir_auto(bus)
        print(f"Ganancia final: {0.5 * 2 ** again:g}x (AGAIN={again})  saturada={saturada}")
        for nombre, valor in d.items():
            marca = "SAT" if valor >= FULL - 1 else ""
            print(f"{nombre:5s} {valor:6d}  {100 * valor / FULL:5.1f} %  {marca}")
