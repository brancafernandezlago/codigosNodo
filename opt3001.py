from smbus2 import SMBus #Importa la librería que sabe hablar I2C con la Pi
import time

# COMPROBACIÓN CABLEADO FUNCIONA, DIRECCIÓN CORRECTA, ORDENAR BYTES

# ===================== CALIBRACIÓN (lo único que hay que tocar) =====================
# lux reales = K_LUX * lux que mide el sensor.
# K_LUX incluye la atenuación de la caja y el difusor: solo vale con ese montaje.
# Calibrada con la lámpara incandescente (sesión del 1/12) frente al espectrómetro.
K_LUX = 6.119
# ====================================================================================

BUS = 1          # /dev/i2c-1, el de los pines GPIO
ADDR = 0x47      # dirección I2C (la direccion del OPT3001)
REG_MANUF = 0x7E #quien lo fabricó
REG_DEVID = 0x7F #qué modelo es
REG_RESULT = 0x00 #cajón donde el sensor deja el resultado de la medida
REG_CONFIG = 0x01 #cajón con los "interruptores" de configuración

class SensorError(Exception):
    """El OPT3001 no responde por el bus I2C""" #Esta cadena no se imprime, simplemente es para describir la clase
    pass

# Configuración (tabla 10 del datasheet): RN=1100 (rango automático), CT=1 (800 ms),
# M = modo en los bits 10:9, y 0x10 = L=1 (valor por defecto)
CONFIG_SINGLE_SHOT = 0xCA10 #M=01: mide una vez y se apaga
CONFIG_CONTINUOUS  = 0xCE10 #M=11: mide sin parar (con M=10 también sería continuo)
CONFIG_SHUTDOWN    = 0xC810 #M=00: apagado (es el valor por defecto del datasheet)

CRF_MASK = 1 << 7 #el bit 7 del registro de configuración es CRF ("conversion ready"):
#vale 1 cuando el sensor ha terminado una medida nueva. 1 << 7 = 0b10000000 es una
#"máscara": al hacer valor & CRF_MASK se borran todos los bits menos el 7,
#y el resultado es distinto de 0 solo si CRF está a 1.

def swap(v):
    return ((v & 0xFF) << 8) | (v >> 8)
    # el OPT3001 manda primero el byte alto (MSB), Linux lo
    # interpreta al revés: si se ha enviado 0x5449 recibe 0x4954
    #hay que intercambiar los dos bytes
    #0x4954 & 0x00FF = 0x54 se queda con la parte baja
    #<<8 la mueve a la posición alta 0x5400
    #v>>8 = 0x0049 (la parte alta pasa a la baja) => 0x5400|0x0049 = 0x5449

MENSAJE_FALLO = ("El OPT3001 ha dejado de responder. "
                 "Revisa los cables y evita tocar el sensor o los conectores.")

def read_reg16(bus, reg, retries=3):
    for intento in range(retries):
        try:
            return swap(bus.read_word_data(ADDR, reg))
        except OSError as e:
            if intento == retries - 1:           # último intento
                raise SensorError(MENSAJE_FALLO) from e
            time.sleep(0.01)                     # pausa breve y reintenta

def write_reg16(bus, reg, value, retries=3):
    for intento in range(retries):
        try:
            bus.write_word_data(ADDR, reg, swap(value))
            return
        except OSError as e:
            if intento == retries - 1:
                raise SensorError(MENSAJE_FALLO) from e
            time.sleep(0.01)

def check_id(bus):
    manuf = read_reg16(bus, REG_MANUF)
    devid = read_reg16(bus, REG_DEVID)
    print(f"Manufacturer ID: {manuf:#06x}")
    print(f"Device ID:       {devid:#06x}")
    return manuf == 0x5449 and devid == 0x3001 #sirve para comprobar si los valores de los registros
    #son los de OPT => sirve para verificar la identidad del chip antes de empezar a medir con él

def decode_lux(raw):
    exponent = raw >> 12 #4 bits más significativos
    mantissa = raw & 0x0FFF #12 bits menos significativos
    #Fórmula datasheet: lux=0.01 x 2^E x R
    #2^E = (1 << exponent)
    return 0.01 * (1 << exponent) * mantissa

def calibrar_lux(lux_sensor):
    """Pasa la lectura del sensor a lux reales aplicando K_LUX."""
    return K_LUX * lux_sensor

def read_lux(bus):
    #Modo continuo: el sensor mide solo, una medida cada 800 ms.
    #Aquí solo esperamos a que CRF avise de que hay un dato nuevo y lo leemos.
    #(Leer el registro de configuración borra CRF, así que el siguiente aviso será de otra medida)
    #Devuelve la lectura SIN calibrar; para lux reales usar calibrar_lux().
    while not (read_reg16(bus, REG_CONFIG) & CRF_MASK):
        time.sleep(0.02)
    return decode_lux(read_reg16(bus, REG_RESULT))

if __name__ == "__main__":
    with SMBus(BUS) as bus:
        try:
            if not check_id(bus):
                print("El sensor no es un OPT3001 o no responde")
            else:
                write_reg16(bus, REG_CONFIG, CONFIG_CONTINUOUS)
                while True:
                    bruto = read_lux(bus)
                    print(f"{calibrar_lux(bruto):.2f} lux  (sensor: {bruto:.2f}, K = {K_LUX:g})")
        except KeyboardInterrupt:
            print("\nParado por el usuario")
        except SensorError as e:
            print(f"\nERROR: {e}")
        finally:
            try:
                write_reg16(bus, REG_CONFIG, CONFIG_SHUTDOWN)
            except SensorError:
                print("No se pudo apagar el sensor (no responde).")
