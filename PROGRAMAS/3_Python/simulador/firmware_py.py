"""Enlace ctypes con el firmware portable compilado para la PC (libfirmware.so / .dll)."""
import ctypes as ct
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
_nombre = "libfirmware.dll" if sys.platform.startswith("win") else "libfirmware.so"


class AppIn(ct.Structure):
    _fields_ = [("cuentas", ct.c_int32), ("pulsos", ct.c_int32), ("paro", ct.c_uint8),
                ("marcha", ct.c_uint8), ("sensor", ct.c_uint8), ("t_calc_us", ct.c_uint16)]


class AppOut(ct.Structure):
    _fields_ = [("u_hz", ct.c_float), ("habilitar", ct.c_uint8)]


class Firmware:
    N_REGS = 35

    def __init__(self, ruta=None):
        self.lib = ct.CDLL(ruta or os.path.join(AQUI, _nombre))
        self.lib.mb_procesar.restype = ct.c_uint16
        self.lib.mb_procesar.argtypes = [ct.c_char_p, ct.c_uint16, ct.c_char_p]
        self.lib.mb_crc16.restype = ct.c_uint16
        self.lib.mb_crc16.argtypes = [ct.c_char_p, ct.c_uint16]
        self.regs = (ct.c_uint16 * self.N_REGS).in_dll(self.lib, "regs")
        self.lib.app_init()
        self.ent = AppIn()
        self.sal = AppOut()

    def muestra(self, cuentas, pulsos, paro=0, marcha=0, sensor=0, t_calc=0):
        e = self.ent
        e.cuentas, e.pulsos, e.paro, e.marcha, e.sensor, e.t_calc_us = (
            int(cuentas), int(pulsos), paro, marcha, sensor, t_calc)
        self.lib.app_muestra(ct.byref(e), ct.byref(self.sal))
        return self.sal.u_hz, self.sal.habilitar

    def procesar(self, trama: bytes) -> bytes:
        resp = ct.create_string_buffer(256)
        n = self.lib.mb_procesar(trama, len(trama), resp)
        return resp.raw[:n]

    def crc(self, datos: bytes) -> int:
        return self.lib.mb_crc16(datos, len(datos))
