import asyncio

from smbus2 import SMBus

import coap_report
from sht40 import BUS, check_id, leer

# -------- CONFIG --------
COAP_URI = "coap://fluidos.uvigo.es:5685/"
EUI64_HEX = "ba27ebfffefec58a"   # distinto al del OPT3001 (...88) y al del AS7343 (...89)
SENSOR = "sht40"                 # id en texto
SEND_INTERVAL = 60               # segundos entre envíos
# El SHT40 no necesita calibración (no hay K)
# ------------------------


async def main_loop():
    with SMBus(BUS) as bus:
        if not check_id(bus):
            print("El sensor no es un SHT40 o no responde")
            return
        while True:
            try:
                temp, hum = leer(bus)
                print(f"Temperatura: {temp:.2f} °C   Humedad: {hum:.1f} %")
                await coap_report.send(COAP_URI, EUI64_HEX, SENSOR,
                                       {"Temperature_C": temp, "Humidity_RH": hum})
            except Exception as e:
                print(f"Error: {e}")
            await asyncio.sleep(SEND_INTERVAL)


if __name__ == "__main__":
    asyncio.run(main_loop())
