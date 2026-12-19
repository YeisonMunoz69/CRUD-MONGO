"""Gestión de clientes y consulta del conjunto de réplicas desde la terminal."""

from bson import ObjectId
from pymongo.errors import PyMongoError

from clientes import CAMPOS, ficha, texto
from mongodb_backend import EscrituraPendiente, MongoDBBackend


def mostrar_menu():
    print("\n1. Crear cliente\n2. Buscar cliente\n3. Ver todos los clientes")
    print("4. Actualizar cliente\n5. Eliminar cliente\n6. Estado de las réplicas\n7. Salir")
    return input("Seleccione una opción: ").strip()


def pedir_datos(actual=None):
    datos = {}
    if actual:
        print("Enter conserva el valor. Un guion borra un campo opcional.")
    else:
        print("Solo el nombre es obligatorio.")
    for campo, titulo in CAMPOS.items():
        anterior = texto(actual or {}, campo)
        etiqueta = f"{titulo} [{anterior}]" if actual else titulo
        valor = input(f"{etiqueta}: ").strip()
        datos[campo] = "" if actual and valor == "-" else valor or anterior
    return ficha(datos)


def mostrar(cliente):
    print("ID:", cliente["_id"])
    for campo, titulo in CAMPOS.items():
        print(f"  {titulo}: {texto(cliente, campo)}")


def buscar(backend):
    valor = input("Nombre exacto o ID del cliente: ").strip()
    if not valor:
        raise ValueError("Escribe un nombre o un ID.")
    if ObjectId.is_valid(valor):
        cliente = backend.read_user(valor)
        return [cliente] if cliente else []
    return backend.find_users_by_name(valor)


def ejecutar(backend, opcion):
    if opcion == "1":
        print("Cliente creado con ID:", backend.create_user(pedir_datos()))
    elif opcion in ("2", "3", "4", "5"):
        resultados = backend.read_all_users() if opcion == "3" else buscar(backend)
        if not resultados:
            print("No se encontraron clientes.")
            return
        for cliente in resultados:
            mostrar(cliente)
        if opcion in ("2", "3"):
            return
        if len(resultados) != 1:
            print("Hay varios clientes con ese nombre. Repite la búsqueda con el ID.")
            return
        cliente = resultados[0]
        if opcion == "4":
            ok = backend.update_user(cliente["_id"], pedir_datos(cliente))
            print("Cliente actualizado." if ok else "El registro ya no existe.")
        elif input("¿Eliminar esta ficha? (s/n): ").strip().lower() == "s":
            ok = backend.delete_user(cliente["_id"])
            print("Cliente eliminado." if ok else "El registro ya no existe.")
    elif opcion == "6":
        status = backend.get_replica_set_status()
        if "error" in status:
            print("No se pudo consultar el conjunto:", status["error"])
            return
        print("Conjunto:", status["set_name"], "| Primario:", status["primary"] or "en elección")
        print("Colección:", backend.collection.full_name)
        for member in status["members"]:
            print(member["name"], member["state"], "activo" if member["health"] else "inactivo")
    else:
        print("Opción no válida.")


def main():
    try:
        backend = MongoDBBackend()
    except (ValueError, PyMongoError) as exc:
        print("No se pudo abrir la conexión:", exc)
        return 1
    try:
        while True:
            opcion = mostrar_menu()
            if opcion == "7":
                return 0
            try:
                ejecutar(backend, opcion)
            except EscrituraPendiente as exc:
                print(exc)
                print("Usa la opción 2 para buscar la ficha por ID.")
            except (ValueError, PyMongoError) as exc:
                print("No se completó la operación:", exc)
    except (KeyboardInterrupt, EOFError):
        return 0
    finally:
        backend.close_connection()


if __name__ == "__main__":
    raise SystemExit(main())
