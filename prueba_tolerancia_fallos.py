"""Ejercicio aislado. Cada ejecución crea y retira sus propios procesos mongod."""

import argparse
import os
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from bson import ObjectId
from pymongo import MongoClient, ReadPreference
from pymongo.errors import PyMongoError

from mongodb_backend import EscrituraPendiente, MongoDBBackend


def esperar(consulta, descripcion, segundos=60):
    limite = time.monotonic() + segundos
    ultimo_error = None
    while time.monotonic() < limite:
        try:
            resultado = consulta()
            if resultado:
                return resultado
        except PyMongoError as error:
            ultimo_error = error
        time.sleep(0.25)
    raise TimeoutError(f"No se pudo comprobar {descripcion}.") from ultimo_error


def puertos_libres(cantidad):
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(cantidad)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [sock.getsockname()[1] for sock in sockets]


class Nodo:
    def __init__(self, binario, carpeta, puerto, conjunto):
        self.puerto = puerto
        self.host = f"localhost:{puerto}"
        self.carpeta = carpeta / str(puerto)
        self.carpeta.mkdir()
        self.proceso = None
        self.comando = [
            binario, "--bind_ip", "127.0.0.1", "--port", str(puerto),
            "--replSet", conjunto, "--dbpath", str(self.carpeta),
            "--logpath", str(carpeta / f"{puerto}.log"), "--logappend",
            "--wiredTigerCacheSizeGB", "0.25", "--oplogSize", "64",
        ]

    def directo(self):
        return MongoClient("127.0.0.1", self.puerto, directConnection=True,
                           serverSelectionTimeoutMS=1000, socketTimeoutMS=5000)

    def verificar(self, cliente):
        if self.proceso is None or self.proceso.poll() is not None:
            raise RuntimeError(f"El proceso local de {self.host} no está activo.")
        if cliente.admin.command("serverStatus")["pid"] != self.proceso.pid:
            raise RuntimeError(f"{self.host} no pertenece a este laboratorio.")

    def iniciar(self):
        if self.proceso is not None and self.proceso.poll() is None:
            raise RuntimeError("El proceso ya se está ejecutando.")
        self.proceso = subprocess.Popen(
            self.comando, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        with self.directo() as cliente:
            def listo():
                self.verificar(cliente)
                return True
            esperar(listo, f"el arranque de {self.host}", 30)

    def detener(self):
        proceso = self.proceso
        if proceso is None or proceso.poll() is not None:
            return
        try:
            with self.directo() as cliente:
                self.verificar(cliente)
                cliente.admin.command("shutdown", force=True, timeoutSecs=1)
        except (PyMongoError, RuntimeError):
            # MongoDB suele cerrar el socket antes de enviar una respuesta.
            pass
        try:
            proceso.wait(timeout=12)
        except subprocess.TimeoutExpired:
            # Usar exclusivamente el identificador devuelto por Popen.
            proceso.terminate()
            try:
                proceso.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proceso.kill()
                proceso.wait(timeout=5)


def obtener_primario(nodos):
    for nodo in nodos:
        if nodo.proceso.poll() is not None:
            continue
        with nodo.directo() as cliente:
            nodo.verificar(cliente)
            if cliente.admin.command("hello").get("isWritablePrimary"):
                return nodo
    return None


def estado_estable(nodos, ausente=None):
    primario = obtener_primario(nodos)
    if not primario or primario is ausente:
        return None
    with primario.directo() as cliente:
        estado = cliente.admin.command("replSetGetStatus")
    miembros = {m["name"]: m for m in estado["members"]}
    if set(miembros) != {n.host for n in nodos}:
        return None
    for nodo in nodos:
        miembro = miembros[nodo.host]
        if nodo is ausente:
            if miembro["health"] != 0:
                return None
        elif miembro["stateStr"] not in ("PRIMARY", "SECONDARY", "ARBITER"):
            return None
    return primario, estado


def verificar_copias(nodos_datos, clave, cantidad):
    for nodo in nodos_datos:
        with nodo.directo() as cliente:
            usuarios = cliente.prueba.usuarios.with_options(
                read_preference=ReadPreference.SECONDARY_PREFERRED
            )
            if usuarios.count_documents({"_id": clave}) != cantidad:
                return False
    return True


def ejercicio(nodos, conjunto, espera_ms):
    miembros = [
        {"_id": i, "host": n.host, "priority": 2 if i == 0 else 1}
        for i, n in enumerate(nodos[:3])
    ]
    if len(nodos) == 4:
        miembros.append({"_id": 3, "host": nodos[3].host, "arbiterOnly": True})
    with nodos[0].directo() as cliente:
        cliente.admin.command("replSetInitiate", {"_id": conjunto, "members": miembros})
    original, estado = esperar(lambda: estado_estable(nodos), "el conjunto inicial")
    print("Primario inicial:", original.host, "| Votos necesarios:", estado["majorityVoteCount"],
          "| Confirmaciones:", estado["writeMajorityCount"], flush=True)
    db = MongoDBBackend(hosts=[n.host for n in nodos[:3]], replica_set=conjunto,
                        db_name="prueba", collection_name="usuarios", write_timeout_ms=espera_ms)
    try:
        lina = db.create_user({"nombre": "Lina Demo", "telefono": "0000"})
        if not db.update_user(lina, {"telefono": "0001"}):
            raise RuntimeError("No se encontró la ficha inicial.")
        esperar(lambda: verificar_copias(nodos[:3], ObjectId(lina), 1), "la primera inserción")
        # Volver a consultar el rol justo antes de apagar el proceso propio.
        original = esperar(lambda: obtener_primario(nodos), "el primario actual")
        print("Se detiene el primario detectado:", original.host, flush=True)
        original.detener()
        nuevo, _ = esperar(lambda: estado_estable(nodos, original), "la elección del nuevo primario")
        print("Nuevo primario:", nuevo.host, flush=True)
        if db.read_user(lina)["telefono"] != "0001":
            raise RuntimeError("El nuevo primario no devolvió el cambio.")
        try:
            vera = db.create_user({"nombre": "Vera Demo"})
            print("Escritura confirmada por mayoría.", flush=True)
        except EscrituraPendiente as exc:
            vera = exc.ids[0]
            print(exc, flush=True)
            if exc.visibles != 1 or len(nodos) != 4:
                raise
        original.iniciar()
        esperar(lambda: estado_estable(nodos), "la reincorporación")
        esperar(lambda: verificar_copias(nodos[:3], ObjectId(vera), 1), "la segunda inserción")
        if len(db.find_users_by_name("Vera Demo")) != 1:
            raise RuntimeError("Se esperaba una sola ficha de Vera.")
        print("Recuperación verificada en los tres nodos de datos. Una ficha de Vera.")
    finally:
        db.close_connection()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mongod", default=os.getenv("MONGOD_BIN", "mongod"),
                        help="Ejecutable mongod o ruta completa.")
    parser.add_argument("--arbitro", action="store_true", help="Añadir un cuarto miembro sin datos.")
    parser.add_argument("--espera-ms", type=int, default=3000,
                        help="Plazo para confirmar una escritura por mayoría.")
    args = parser.parse_args()
    binario = shutil.which(args.mongod)
    if binario is None:
        parser.error("No se encontró mongod. Instala MongoDB Server o indica --mongod RUTA.")
    if args.espera_ms < 1:
        parser.error("--espera-ms debe ser positivo.")
    conjunto = "laboratorio_" + uuid4().hex[:12]
    with tempfile.TemporaryDirectory(prefix="crud-mongo-") as directorio, ExitStack() as limpieza:
        nodos = [Nodo(binario, Path(directorio), p, conjunto)
                 for p in puertos_libres(4 if args.arbitro else 3)]
        for nodo in nodos:
            limpieza.callback(nodo.detener)
            nodo.iniciar()
        ejercicio(nodos, conjunto, args.espera_ms)


if __name__ == "__main__":
    main()
