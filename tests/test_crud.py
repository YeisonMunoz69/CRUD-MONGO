"""Pruebas sin servidor. El laboratorio separado comprueba elecciones reales."""

import os
import unittest
from unittest.mock import MagicMock, Mock, patch

from bson import ObjectId
from pymongo import ReadPreference
from pymongo.errors import AutoReconnect, BulkWriteError, DuplicateKeyError, WTimeoutError

from app_ejemplo import ejecutar, pedir_datos
from clientes import ficha, texto
from mongodb_backend import EscrituraPendiente, MongoDBBackend
from prueba_tolerancia_fallos import Nodo, obtener_primario


class Clientes(unittest.TestCase):
    def test_misma_ficha_consola_y_formulario(self):
        datos = dict(nombre=" Lina ", apellido="Demo", telefono="0001", edad="0", ciudad="Cali")
        with patch("builtins.input", side_effect=list(datos.values())):
            desde_consola = pedir_datos()
        self.assertEqual(desde_consola, ficha(datos))
        self.assertEqual(desde_consola["edad"], 0)
        self.assertEqual(desde_consola["telefono"], "0001")
        self.assertEqual(desde_consola["nombre"], "Lina")

    def test_ficha_anterior_no_requiere_migracion(self):
        antes = {"nombre": "Lina", "ciudad": "Cali", "edad": 27}
        self.assertEqual(texto(antes, "telefono"), "")
        with patch("builtins.input", side_effect=["", "Demo", "+57 000", "", ""]):
            editada = pedir_datos(antes)
        self.assertEqual(editada["edad"], 27)
        self.assertEqual(editada["ciudad"], "Cali")
        self.assertEqual(editada["telefono"], "+57 000")

    def test_no_se_aceptan_datos_invalidos(self):
        for datos in [{"nombre": " "}, {"nombre": "Lina", "edad": "-1"},
                      {"nombre": "Lina", "edad": "tres"}]:
            with self.subTest(datos=datos), self.assertRaises(ValueError):
                ficha(datos)

    def test_homonimos_no_se_modifican_por_nombre(self):
        db = Mock()
        db.find_users_by_name.return_value = [
            {"_id": str(ObjectId()), "nombre": "Alex"} for _ in range(2)
        ]
        with patch("builtins.input", return_value="Alex"), patch("builtins.print"):
            ejecutar(db, "4")
            ejecutar(db, "5")
        db.update_user.assert_not_called()
        db.delete_user.assert_not_called()


class Configuracion(unittest.TestCase):
    @patch("mongodb_backend.MongoClient")
    def test_entorno_y_limite(self, connect):
        with patch.dict(os.environ, {
                "MONGO_HOSTS": "localhost:31001, localhost:31002",
                "MONGO_REPLICA_SET": "RS", "MONGO_DATABASE": "demo",
                "MONGO_COLLECTION": "fichas", "MONGO_WRITE_TIMEOUT_MS": "1250"}):
            backend = MongoDBBackend()
        self.assertEqual(connect.call_args.args[0], ["localhost:31001", "localhost:31002"])
        self.assertEqual(connect.call_args.kwargs["replicaSet"], "RS")
        connect.return_value.__getitem__.assert_called_once_with("demo")
        args = backend.db.get_collection.call_args
        self.assertEqual(args.args[0], "fichas")
        self.assertEqual(args.kwargs["write_concern"].document,
                         {"w": "majority", "wtimeout": 1250})

    def test_rechaza_plazos_ilimitados(self):
        for ms in [0, -1, "tres"]:
            with self.subTest(ms=ms), self.assertRaises(ValueError):
                MongoDBBackend(write_timeout_ms=ms)


class Escrituras(unittest.TestCase):
    def setUp(self):
        self.db = MongoDBBackend.__new__(MongoDBBackend)
        self.col = self.db.collection = Mock()

    def test_timeout_busca_el_id_sin_repetir_insercion(self):
        self.col.insert_one.side_effect = WTimeoutError("sin confirmación", 64)
        datos = {"nombre": "Lina"}
        vista = self.col.with_options.return_value
        vista.count_documents.return_value = 1
        with self.assertRaises(EscrituraPendiente) as fallo:
            self.db.create_user(datos)
        self.col.insert_one.assert_called_once()
        clave = self.col.insert_one.call_args.args[0]["_id"]
        self.assertEqual(fallo.exception.ids, (str(clave),))
        self.assertEqual(fallo.exception.visibles, 1)
        self.assertEqual(self.col.with_options.call_args.kwargs["read_preference"],
                         ReadPreference.PRIMARY)
        vista.count_documents.assert_called_once_with({"_id": {"$in": [clave]}})
        self.assertNotIn("_id", datos)

    def test_red_no_disponible_mantiene_el_id(self):
        clave = ObjectId()
        self.col.insert_one.side_effect = AutoReconnect("sin servidor")
        self.col.with_options.return_value.count_documents.side_effect = AutoReconnect()
        with self.assertRaises(EscrituraPendiente) as fallo:
            self.db.create_user({"_id": clave, "nombre": "Lina"})
        self.assertEqual(fallo.exception.ids, (str(clave),))
        self.assertIsNone(fallo.exception.visibles)
        self.col.insert_one.assert_called_once()

    def test_insercion_multiple_con_confirmacion_pendiente(self):
        self.col.insert_many.side_effect = BulkWriteError({
            "writeErrors": [], "writeConcernErrors": [{"code": 64, "errmsg": "timeout"}]
        })
        self.col.with_options.return_value.count_documents.return_value = 2
        with self.assertRaises(EscrituraPendiente) as fallo:
            self.db.create_many_users([{"nombre": "Lina"}, {"nombre": "Vera"}])
        self.assertEqual(len(set(fallo.exception.ids)), 2)
        self.col.insert_many.assert_called_once()

    def test_error_definitivo_no_se_reintenta(self):
        self.col.insert_one.side_effect = DuplicateKeyError("duplicado")
        with self.assertRaises(DuplicateKeyError):
            self.db.create_user({"nombre": "Lina"})
        self.col.insert_one.assert_called_once()
        self.col.with_options.assert_not_called()

    def test_actualizacion_y_borrado_no_se_repiten(self):
        for operacion, metodo in [(self.col.update_one, lambda: self.db.update_user(ObjectId(), {"edad": 1})),
                                  (self.col.delete_one, lambda: self.db.delete_user(ObjectId()))]:
            operacion.side_effect = WTimeoutError("sin confirmación", 64)
            with self.assertRaises(EscrituraPendiente):
                metodo()
            operacion.assert_called_once()


class Laboratorio(unittest.TestCase):
    def test_el_primario_puede_ser_otro_nodo(self):
        nodos = [MagicMock(), MagicMock(), MagicMock()]
        for i, nodo in enumerate(nodos):
            nodo.proceso.poll.return_value = None
            cliente = nodo.directo.return_value.__enter__.return_value
            cliente.admin.command.return_value = {"isWritablePrimary": i == 2}
        self.assertIs(obtener_primario(nodos), nodos[2])

    def test_rechaza_un_proceso_ajeno(self):
        nodo = Nodo.__new__(Nodo)
        nodo.host = "localhost:30000"
        nodo.proceso = Mock(pid=1234)
        nodo.proceso.poll.return_value = None
        cliente = Mock()
        cliente.admin.command.return_value = {"pid": 3456}
        with self.assertRaises(RuntimeError):
            nodo.verificar(cliente)
        cliente.admin.command.assert_called_once_with("serverStatus")


if __name__ == "__main__":
    unittest.main()
