import time
from smbus2 import SMBus, i2c_msg

BUS, ADDR = 1, 0x39

# Registros (tablas de las pp. 21-23)
REG_AUXID   = 0x58          # banco 1
REG_REVID   = 0x59          # banco 1
REG_ID      = 0x5A          # banco 1, valor esperado 0x81
REG_ENABLE  = 0x80
REG_ATIME   = 0x81
REG_STATUS2 = 0x90
REG_ASTATUS = 0x94          # al leerlo se "congelan" los 36 bytes de datos
REG_CFG0    = 0xBF
REG_CFG1    = 0xC6          # AGAIN (bits 4:0)
REG_ASTEP   = 0xD4          # 16 bits: 0xD4 (bajo) y 0xD5 (alto)
REG_CFG20   = 0xD6          # auto_smux (bits 6:5)

BANK_MASK = 1 << 4          # CFG0: REG_BANK
PON       = 1 << 0          # ENABLE
SP_EN     = 1 << 1          # ENABLE
AVALID    = 1 << 6          # STATUS2: medida completa
ASAT_ANA  = 1 << 3          # STATUS2: saturación analógica
ASAT_DIG  = 1 << 4          # STATUS2: saturación digital
AUTO_SMUX_MASK = 0b11 << 5
AUTO_SMUX_18   = 0b11 << 5  # 3 ciclos x 6 canales = 18 datos
N_DATA = 18

# Orden de los 18 datos según la p. 44. HAY QUE VERIFICARLO con luces de colores.
CHANNELS = ["FZ", "FY", "FXL", "NIR", "VIS", "FD",
            "F2", "F3", "F4",  "F6",  "VIS", "FD",
            "F1", "F7", "F8",  "F5",  "VIS", "FD"]

def read8(bus, reg):
    return bus.read_byte_data(ADDR, reg)

def write8(bus, reg, value):
    bus.write_byte_data(ADDR, reg, value)

def update_bits(bus, reg, mask, value):
    # Cambia solo los bits de 'mask'; los demás (algunos reservados) no se tocan
    old = read8(bus, reg)
    write8(bus, reg, (old & ~mask & 0xFF) | (value & mask))

def set_bank(bus, bank1):
    update_bits(bus, REG_CFG0, BANK_MASK, BANK_MASK if bank1 else 0)

def check_id(bus):
    set_bank(bus, True)
    try:
        chip_id = read8(bus, REG_ID)
        rev = read8(bus, REG_REVID) & 0x07
        aux = read8(bus, REG_AUXID) & 0x0F
    finally:
        set_bank(bus, False)
    print(f"ID: {chip_id:#04x}  REVID: {rev}  AUXID: {aux}")
    return chip_id == 0x81

def t_int_ms(atime, astep):
    return (atime + 1) * (astep + 1) * 2.78e-3      # ecuación 1 (p. 27)

def configure(bus, atime=29, astep=599, again=9):
    # Siempre con SP_EN = 0 (p. 24)
    write8(bus, REG_ATIME, atime)
    bus.write_word_data(ADDR, REG_ASTEP, astep)     # byte bajo primero (p. 18)
    update_bits(bus, REG_CFG1, 0x1F, again)
    update_bits(bus, REG_CFG20, AUTO_SMUX_MASK, AUTO_SMUX_18)

def read_data(bus):
    # Una sola transacción: escribe 0x94 y lee 37 bytes (1 de ASTATUS + 36 de datos).
    # read_i2c_block_data se queda en 32 bytes, i2c_rdwr no.
    w = i2c_msg.write(ADDR, [REG_ASTATUS])
    r = i2c_msg.read(ADDR, 1 + 2 * N_DATA)
    bus.i2c_rdwr(w, r)
    raw = list(r)
    astatus = raw[0]
    # El AS7343 manda primero el byte bajo: aquí NO hace falta swap
    data = [raw[1 + 2 * i] | (raw[2 + 2 * i] << 8) for i in range(N_DATA)]
    return astatus, data

def measure(bus, timeout=3.0):
    update_bits(bus, REG_ENABLE, SP_EN, SP_EN)      # SP_EN = 1: empieza a medir
    t0 = time.monotonic()
    while True:
        status2 = read8(bus, REG_STATUS2)
        if status2 & AVALID:
            break
        if time.monotonic() - t0 > timeout:
            update_bits(bus, REG_ENABLE, SP_EN, 0)
            raise TimeoutError("El AS7343 no ha terminado la medida")
        time.sleep(0.005)
    elapsed_ms = (time.monotonic() - t0) * 1000
    astatus, data = read_data(bus)
    update_bits(bus, REG_ENABLE, SP_EN, 0)          # SP_EN = 0: vuelve a IDLE
    return data, astatus, status2, elapsed_ms

if __name__ == "__main__":
    ATIME, ASTEP, AGAIN = 29, 599, 7        # cambio 1: antes ponía 9
    full = (ATIME + 1) * (ASTEP + 1)        # cambio 1: línea nueva
    with SMBus(BUS) as bus:
        if not check_id(bus):
            raise SystemExit("No es un AS7343 o no responde")
        try:
            update_bits(bus, REG_ENABLE, PON, PON)  # SLEEP -> IDLE
            time.sleep(0.01)
            configure(bus, ATIME, ASTEP, AGAIN)
            ciclo_ms = t_int_ms(ATIME, ASTEP)
            print(f"Integración por ciclo: {ciclo_ms:.1f} ms -> esperado ~{3 * ciclo_ms:.0f} ms")
            for n in range(3):
                data, astatus, status2, ms = measure(bus)
                print(f"\nMedida {n + 1}: {ms:.0f} ms hasta AVALID")
                print(f"  AGAIN_STATUS={astatus & 0x0F}  ASAT_STATUS={astatus >> 7}  "
                      f"sat.analógica={bool(status2 & ASAT_ANA)}  "
                      f"sat.digital={bool(status2 & ASAT_DIG)}")
                for ciclo in range(3):
                    fila = range(6 * ciclo, 6 * ciclo + 6)
                    # cambio 2: añade '*' a los canales que están en el tope
                    print("  " + "  ".join(
                        f"{CHANNELS[i]}={data[i]:5d}{'*' if data[i] >= full - 1 else ' '}"
                        for i in fila))
                time.sleep(0.5)
        finally:
            update_bits(bus, REG_ENABLE, PON | SP_EN, 0)   # apagar: vuelve a SLEEP
