"""Driver del SHT40 (Sensirion SHT4x, placa Adafruit): temperatura y humedad relativa por I2C.

Dirección I2C: 0x44 (fija, no se puede cambiar en esta placa).
El sensor no tiene registros: se le envía UN byte de comando, se espera a que termine la
medida y se leen 6 bytes:  [T_alto, T_bajo, CRC_T, HR_alto, HR_bajo, CRC_HR].

  T  (°C)  = -45 + 175 * ticks_T  / 65535
  HR (%)   =  -6 + 125 * ticks_HR / 65535        (se limita a 0..100 %)

El calefactor interno NO se usa: ninguno de los comandos de este archivo lo activa.

Uso:  python sht40.py        (lee cada 2 s; Ctrl+C para parar)
"""
import time

from smbus2 import SMBus, i2c_msg

BUS = 1
ADDR = 0x44

# Comandos (datasheet SHT4x)
CMD_MEDIR_ALTA = 0xFD    # alta repetibilidad: dura como máximo 8,3 ms
CMD_MEDIR_MEDIA = 0xF6   # media: 4,5 ms
CMD_MEDIR_BAJA = 0xE0    # baja: 1,6 ms
CMD_SERIE = 0x89         # número de serie
CMD_RESET = 0x94         # reset por software (tarda 1 ms como máximo)

# Tiempo que se espera antes de leer. Es algo mayor que el máximo del datasheet.
PRECISIONES = {
    "alta": (CMD_MEDIR_ALTA, 0.010),
    "media": (CMD_MEDIR_MEDIA, 0.006),
    "baja": (CMD_MEDIR_BAJA, 0.003),
}

REINTENTOS = 3
PAUSA_REINTENTO = 0.05   # s


class SensorError(Exception):
    """El SHT40 no responde o devuelve datos corruptos."""


def crc8(datos):
    """CRC-8 de Sensirion: polinomio 0x31, valor inicial 0xFF. Prueba: crc8([0xBE, 0xEF]) = 0x92."""
    crc = 0xFF
    for byte in datos:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x31) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def _escribir(bus, comando):
    bus.i2c_rdwr(i2c_msg.write(ADDR, [comando]))


def _leer(bus, n):
    msg = i2c_msg.read(ADDR, n)
    bus.i2c_rdwr(msg)
    return list(msg)


def _comando(bus, comando, espera, n=6):
    """Envía un comando, espera y lee n bytes (n múltiplo de 3: dato de 2 bytes + CRC).
    Reintenta si hay un error de bus o si el CRC no cuadra."""
    ultimo = None
    for intento in range(REINTENTOS):
        try:
            _escribir(bus, comando)
            time.sleep(espera)
            crudo = _leer(bus, n)
        except OSError as e:
            ultimo = f"error de bus I2C: {e}"
        else:
            palabras = []
            for i in range(0, n, 3):
                if crc8(crudo[i:i + 2]) != crudo[i + 2]:
                    ultimo = f"CRC incorrecto en los bytes recibidos {crudo}"
                    break
                palabras.append((crudo[i] << 8) | crudo[i + 1])
            else:
                return palabras
        if intento < REINTENTOS - 1:
            time.sleep(PAUSA_REINTENTO)
    raise SensorError(f"SHT40 (0x{ADDR:02X}): {ultimo}")


def convertir(ticks_t, ticks_hr):
    """Pasa los valores crudos de 16 bits a (°C, %HR)."""
    temp = -45.0 + 175.0 * ticks_t / 65535.0
    hum = -6.0 + 125.0 * ticks_hr / 65535.0
    return temp, min(100.0, max(0.0, hum))


def leer(bus, precision="alta"):
    """Una medida: devuelve (temperatura en °C, humedad relativa en %)."""
    comando, espera = PRECISIONES[precision]
    ticks_t, ticks_hr = _comando(bus, comando, espera)
    return convertir(ticks_t, ticks_hr)


def leer_serie(bus):
    """Número de serie de 32 bits (único de cada chip)."""
    alto, bajo = _comando(bus, CMD_SERIE, 0.001)
    return (alto << 16) | bajo


def check_id(bus):
    """True si hay un SHT40 respondiendo en 0x44 (comprueba que contesta y que el CRC es válido)."""
    try:
        leer_serie(bus)
        return True
    except SensorError:
        return False


def reset(bus):
    _escribir(bus, CMD_RESET)
    time.sleep(0.002)


def main():
    with SMBus(BUS) as bus:
        try:
            serie = leer_serie(bus)
        except SensorError as e:
            raise SystemExit(f"El SHT40 no responde: {e}")
        print(f"SHT40 encontrado en 0x{ADDR:02X}, número de serie 0x{serie:08X}")
        try:
            while True:
                temp, hum = leer(bus)
                print(f"Temperatura: {temp:.2f} °C   Humedad: {hum:.1f} %")
                time.sleep(2)
        except KeyboardInterrupt:
            print("\nParado por el usuario")
        except SensorError as e:
            print(f"\nERROR: {e}")


if __name__ == "__main__":
    main()
