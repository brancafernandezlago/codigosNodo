import asyncio
import time

from smbus2 import SMBus

import coap_report
from opt3001 import (BUS, REG_CONFIG, REG_RESULT, CONFIG_SINGLE_SHOT,
                     CRF_MASK, K_LUX, check_id, read_reg16, write_reg16,
                     decode_lux, calibrar_lux)

# -------- CONFIG --------
COAP_URI = "coap://fluidos.uvigo.es:5685/"
EUI64_HEX = "ba27ebfffefec588"   # identificador único de este nodo
SENSOR = "opt3001"               # id en texto, no hace falta entrada en el CDDL
SEND_INTERVAL = 60               # segundos entre envíos
# La K de los lux está en opt3001.py (K_LUX)
# ------------------------


def measure_lux(bus):
    # single-shot: una medida y el sensor vuelve solo a apagarse
    write_reg16(bus, REG_CONFIG, CONFIG_SINGLE_SHOT)
    while not (read_reg16(bus, REG_CONFIG) & CRF_MASK):
        time.sleep(0.05)
    return decode_lux(read_reg16(bus, REG_RESULT))


async def main_loop():
    with SMBus(BUS) as bus:
        if not check_id(bus):
            print("El sensor no es un OPT3001 o no responde")
            return
        while True:
            try:
                lux_sensor = measure_lux(bus)
                lux = calibrar_lux(lux_sensor)
                print(f"Luz: {lux:.2f} lux  (sensor {lux_sensor:.2f}, K = {K_LUX:g})")
                # se envían los dos: los lux calibrados y la lectura del sensor sin calibrar
                await coap_report.send(COAP_URI, EUI64_HEX, SENSOR,
                                       {"Illuminance_lux": lux,
                                        "Illuminance_raw_lux": lux_sensor})
            except Exception as e:
                print(f"Error: {e}")
            await asyncio.sleep(SEND_INTERVAL)


if __name__ == "__main__":
    asyncio.run(main_loop())
