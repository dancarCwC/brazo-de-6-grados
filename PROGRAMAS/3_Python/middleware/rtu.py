"""Maestro Modbus RTU sobre pyserial, con estadística de errores.

Se implementa a mano (y no con una biblioteca) para contar por separado las
respuestas con CRC malo, las peticiones sin respuesta y las excepciones, que son
los indicadores que pide el protocolo de pruebas de la red.
"""
import struct
import threading
import time

import serial


def crc16(datos: bytes) -> int:
    crc = 0xFFFF
    for b in datos:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def con_crc(trama: bytes) -> bytes:
    return trama + struct.pack("<H", crc16(trama))


class ErrorCRC(Exception):
    pass


class SinRespuesta(Exception):
    pass


class ExcepcionModbus(Exception):
    def __init__(self, funcion, codigo):
        super().__init__(f"excepción Modbus {codigo} en la función {funcion:#04x}")
        self.codigo = codigo


class Estadistica:
    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.peticiones = self.ok = self.crc = self.sin_resp = self.excepciones = 0
        self.latencias = []

    def resumen(self):
        lat = self.latencias
        return dict(peticiones=self.peticiones, respuestas_ok=self.ok, errores_crc=self.crc,
                    sin_respuesta=self.sin_resp, excepciones=self.excepciones,
                    latencia_ms_prom=(sum(lat) / len(lat)) if lat else None,
                    latencia_ms_max=max(lat) if lat else None)


class MaestroRTU:
    def __init__(self, puerto, baudios=115200, esclavo=1, timeout=0.05):
        self.puerto, self.baudios, self.esclavo, self.timeout = puerto, baudios, esclavo, timeout
        self.ser = None
        self.lock = threading.Lock()          # el bus lo comparten el sondeo y la pasarela TCP
        self.est = Estadistica()
        self.t_silencio = max(3.5 * 11 / baudios, 0.00175)

    def abrir(self):
        self.cerrar()
        self.ser = serial.serial_for_url(self.puerto, baudrate=self.baudios, bytesize=8,
                                         parity="N", stopbits=1, timeout=self.timeout)

    def cerrar(self):
        if self.ser is not None:
            try:
                self.ser.close()
            finally:
                self.ser = None

    def _leer(self, n):
        datos = self.ser.read(n)
        if len(datos) < n:
            raise SinRespuesta(f"se esperaban {n} bytes, llegaron {len(datos)}")
        return datos

    def transaccion(self, pdu: bytes, esclavo=None) -> bytes:
        """Envía dirección+PDU+CRC y devuelve el PDU de la respuesta."""
        esc = self.esclavo if esclavo is None else esclavo
        with self.lock:
            if self.ser is None:
                self.abrir()
            self.est.peticiones += 1
            self.ser.reset_input_buffer()
            t0 = time.perf_counter()
            self.ser.write(con_crc(bytes([esc]) + pdu))
            try:
                cab = self._leer(2)
                fc = cab[1]
                if fc & 0x80:
                    resto = self._leer(3)
                elif fc == 0x03:
                    n = self._leer(1)
                    resto = n + self._leer(n[0] + 2)
                else:
                    resto = self._leer(6)
            except SinRespuesta:
                self.est.sin_resp += 1
                time.sleep(self.t_silencio)
                raise
            resp = cab + resto
            if crc16(resp) != 0:
                self.est.crc += 1
                time.sleep(self.t_silencio)
                raise ErrorCRC(resp.hex())
            self.est.latencias.append((time.perf_counter() - t0) * 1000)
            time.sleep(self.t_silencio)
            if fc & 0x80:
                self.est.excepciones += 1
                raise ExcepcionModbus(fc & 0x7F, resp[2])
            self.est.ok += 1
            return resp[1:-2]

    # ------------------------------------------------------------- funciones
    def leer(self, direccion, cantidad):
        pdu = self.transaccion(struct.pack(">BHH", 3, direccion, cantidad))
        return list(struct.unpack(f">{cantidad}H", pdu[2:2 + 2 * cantidad]))

    def escribir(self, direccion, valor):
        self.transaccion(struct.pack(">BHH", 6, direccion, valor & 0xFFFF))

    def escribir_varios(self, direccion, valores):
        n = len(valores)
        self.transaccion(struct.pack(f">BHHB{n}H", 0x10, direccion, n, 2 * n,
                                     *[v & 0xFFFF for v in valores]))
