"""Acceso compartido por la consola, Tkinter y el laboratorio de replicación."""

import os
import time

from bson import ObjectId
from pymongo import MongoClient, ReadPreference, WriteConcern
from pymongo.errors import (
    BulkWriteError, ConnectionFailure, ExecutionTimeout, PyMongoError, WriteConcernError,
)
from pymongo.read_concern import ReadConcern

DEFAULT_HOSTS = ("localhost:27017", "localhost:27018", "localhost:27019")


class EscrituraPendiente(RuntimeError):
    """Un resultado local no equivale a una confirmación por mayoría."""

    def __init__(self, ids, visibles):
        self.ids = tuple(str(oid) for oid in ids)
        self.visibles = visibles
        if visibles is None:
            estado = "No se pudo consultar el resultado en el primario."
        else:
            estado = f"Registros visibles en el primario: {visibles} de {len(ids)}."
        detalle = f" ID: {', '.join(self.ids)}." if ids else ""
        super().__init__(
            f"Escritura sin confirmar por mayoría.{detalle} {estado} "
            "Verifica el resultado antes de repetir la operación."
        )


def _positive(value, name):
    number = int(value)
    if number <= 0:
        raise ValueError(f"{name} debe ser mayor que cero.")
    return number


def _document(doc):
    if doc is None:
        return None
    return {**doc, "_id": str(doc["_id"])}


def _prepare(data):
    # El mismo ID identifica el intento incluso si se pierde la respuesta.
    doc = dict(data)
    doc["_id"] = ObjectId(doc.get("_id"))
    return doc


class MongoDBBackend:
    def __init__(self, hosts=None, replica_set=None, db_name=None, collection_name=None,
                 timeout_ms=5000, retry_writes=True, retry_reads=True,
                 max_reconnect_attempts=3, write_timeout_ms=None):
        if hosts is None:
            hosts = os.getenv("MONGO_HOSTS", ",".join(DEFAULT_HOSTS))
        if isinstance(hosts, str):
            hosts = hosts.split(",")
        hosts = [h.strip() for h in hosts if h.strip()]
        if not hosts:
            raise ValueError("MONGO_HOSTS debe contener al menos un servidor.")
        replica_set = replica_set or os.getenv("MONGO_REPLICA_SET", "RP")
        db_name = db_name or os.getenv("MONGO_DATABASE", "prueba")
        collection_name = collection_name or os.getenv("MONGO_COLLECTION", "usuarios")
        if write_timeout_ms is None:
            write_timeout_ms = os.getenv("MONGO_WRITE_TIMEOUT_MS", "3000")
        self.write_timeout_ms = _positive(write_timeout_ms, "MONGO_WRITE_TIMEOUT_MS")
        timeout_ms = _positive(timeout_ms, "timeout_ms")
        attempts = _positive(max_reconnect_attempts, "max_reconnect_attempts")

        self.client = MongoClient(
            hosts, replicaSet=replica_set, serverSelectionTimeoutMS=timeout_ms,
            connectTimeoutMS=timeout_ms, socketTimeoutMS=timeout_ms + self.write_timeout_ms,
            retryWrites=retry_writes, retryReads=retry_reads,
            readPreference="primaryPreferred", w="majority",
        )
        try:
            self.db = self.client[db_name]
            self.collection = self.db.get_collection(
                collection_name, write_concern=WriteConcern(w="majority", wtimeout=self.write_timeout_ms)
            )
            for attempt in range(attempts):
                try:
                    self.client.admin.command("ping")
                    break
                except ConnectionFailure:
                    if attempt + 1 == attempts:
                        raise
                    time.sleep(min(2 ** attempt, 4))
        except Exception:
            self.client.close()
            raise

    def _write(self, operation, ids=()):
        """Solo PyMongo puede reintentar una operación con su identidad original."""
        try:
            return operation()
        except (WriteConcernError, ExecutionTimeout, ConnectionFailure, BulkWriteError) as exc:
            if isinstance(exc, BulkWriteError) and not exc.details.get("writeConcernErrors"):
                raise
            visibles = None
            if ids:
                try:
                    # Verificar sin reenviar. Una lectura local puede ver la escritura
                    # aunque falten réplicas para confirmarla.
                    primary = self.collection.with_options(
                        read_preference=ReadPreference.PRIMARY, read_concern=ReadConcern("local")
                    )
                    visibles = primary.count_documents({"_id": {"$in": list(ids)}})
                except PyMongoError:
                    pass
            raise EscrituraPendiente(ids, visibles) from exc

    def create_user(self, user_data):
        doc = _prepare(user_data)
        result = self._write(lambda: self.collection.insert_one(doc), [doc["_id"]])
        return str(result.inserted_id)

    def create_many_users(self, users_data):
        docs = [_prepare(entry) for entry in users_data]
        ids = [doc["_id"] for doc in docs]
        result = self._write(lambda: self.collection.insert_many(docs), ids)
        return [str(oid) for oid in result.inserted_ids]

    def read_user(self, user_id):
        return _document(self.collection.find_one({"_id": ObjectId(user_id)}))

    def read_user_by_name(self, nombre):
        return _document(self.collection.find_one({"nombre": nombre}))

    def find_users_by_name(self, nombre):
        return [_document(doc) for doc in self.collection.find({"nombre": nombre})]

    def read_all_users(self):
        return [_document(doc) for doc in self.collection.find()]

    def update_user(self, user_id, update_data):
        oid = ObjectId(user_id)
        result = self._write(
            lambda: self.collection.update_one({"_id": oid}, {"$set": update_data}), [oid]
        )
        return result.matched_count > 0

    def delete_user(self, user_id):
        oid = ObjectId(user_id)
        result = self._write(lambda: self.collection.delete_one({"_id": oid}), [oid])
        return result.deleted_count > 0

    def delete_user_by_name(self, nombre):
        return self._write(lambda: self.collection.delete_many({"nombre": nombre})).deleted_count

    def close_connection(self):
        self.client.close()

    def get_replica_set_status(self):
        try:
            status = self.client.admin.command("replSetGetStatus")
        except PyMongoError as exc:
            return {"error": str(exc)}
        members = status["members"]
        primary = next((m["name"] for m in members if m.get("state") == 1), None)
        return {
            "set_name": status["set"],
            "primary": primary,
            "reported_primary": primary,
            "connected_to": next((m["name"] for m in members if m.get("self")), None),
            "members": [
                {"name": m["name"], "state": m["stateStr"],
                 "health": m.get("health", 0), "uptime": m.get("uptime", 0)}
                for m in members
            ],
            "votes_needed": status.get("majorityVoteCount"),
            "writes_needed": status.get("writeMajorityCount"),
        }
