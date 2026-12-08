"""Tier-1 string-named CoAP report, shared by the pi-sensors scripts.

Same wire format as lorawan-gateway/relay/report.py and docs/payload-cddl-tiers.md
(Tier 1 - GenericStr): a header (format=2, EUI64, Uptime) followed by one record
whose id is a string (the sensor name) and whose vars are string-keyed. Because
the id and the keys are plain strings, the server needs no CDDL entry for them -
unlike the old numeric-id scripts, which required the sensor/variable ids to
already be declared in the server's CDDL schema.
"""

import struct

import aiocoap

MSG_FORMAT = 2


def cbor_head(major, n):
    if n < 24:
        return bytes([major << 5 | n])
    for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
        if n < 1 << (8 * size):
            return bytes([major << 5 | info]) + n.to_bytes(size, "big")
    raise ValueError(n)


def cbor(v):
    """Floats go out as float32, the only float type the server's schema takes
    for a generic_value (Tier-1 vars and the forward-compat tails)."""
    if v is None:
        return b"\xf6"
    if isinstance(v, bool):
        return b"\xf5" if v else b"\xf4"
    if isinstance(v, int):
        return cbor_head(0, v) if v >= 0 else cbor_head(1, -1 - v)
    if isinstance(v, float):
        return b"\xfa" + struct.pack(">f", v)
    if isinstance(v, str):
        b = v.encode()
        return cbor_head(3, len(b)) + b
    if isinstance(v, dict):
        return cbor_head(5, len(v)) + b"".join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(type(v))


def get_uptime():
    with open("/proc/uptime") as f:
        return int(float(f.readline().split()[0]))


def message(eui_hex, sensor, vars):
    """A full message: header + one Tier-1 record (id=sensor, vars=vars)."""
    payload = cbor(MSG_FORMAT) + cbor(int(eui_hex, 16)) + cbor(get_uptime())
    payload += cbor(sensor) + cbor(vars)
    return payload


async def send(coap_uri, eui_hex, sensor, vars):
    """Build and PUT a Tier-1 report; prints the outcome, never raises.

    The CoAP context is closed in `finally` after every send, whether it
    worked or not: otherwise each send leaves a UDP socket open and, after
    many sends, the process runs out of file descriptors and stops sending.
    """
    protocol = None
    try:
        protocol = await aiocoap.Context.create_client_context()
        request = aiocoap.Message(
            code=aiocoap.PUT,
            uri=coap_uri,
            payload=message(eui_hex, sensor, vars),
            content_format=60,  # application/cbor
        )
        response = await protocol.request(request).response
        print(f"CoAP response: {response.code}")
    except Exception as e:
        print(f"CoAP send failed: {e}")
    finally:
        if protocol is not None:
            await protocol.shutdown()
