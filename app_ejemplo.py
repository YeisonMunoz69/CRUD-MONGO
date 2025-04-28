#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Aplicación de ejemplo para demostrar el uso del backend de MongoDB con replicación.
Este script implementa un ejemplo simple de uso de las funciones CRUD.
"""

from mongodb_backend import MongoDBBackend
import time

def mostrar_menu():
    """Muestra el menú de opciones disponibles"""
    print("\n===== MENÚ =====")
    print("1. Crear usuario")
    print("2. Buscar usuario por nombre")
    print("3. Ver todos los usuarios")
    print("4. Actualizar usuario")
    print("5. Eliminar usuario")
    print("6. Ver estado del conjunto de réplicas")
    print("7. Salir")
    return input("Seleccione una opción: ")

def main():
    """Función principal que ejecuta la aplicación de ejemplo"""
    print("Conectando a MongoDB con replicación...")
    
    # Inicializar el backend
    try:
        backend = MongoDBBackend()
        print("Conexión exitosa al conjunto de réplicas.")
    except Exception as e:
        print(f"Error al conectar a MongoDB: {str(e)}")
        return
    
    try:
        while True:
            opcion = mostrar_menu()
            
            if opcion == "1":
                # Crear usuario
                nombre = input("Nombre del usuario: ")
                edad = input("Edad del usuario (opcional, presione Enter para omitir): ")
                ciudad = input("Ciudad del usuario (opcional, presione Enter para omitir): ")
                
                # Crear diccionario con datos no vacíos
                datos_usuario = {"nombre": nombre}
                if edad:
                    datos_usuario["edad"] = int(edad)
                if ciudad:
                    datos_usuario["ciudad"] = ciudad
                
                id_usuario = backend.create_user(datos_usuario)
                print(f"Usuario creado exitosamente con ID: {id_usuario}")
            
            elif opcion == "2":
                # Buscar usuario por nombre
                nombre = input("Ingrese el nombre a buscar: ")
                usuario = backend.read_user_by_name(nombre)
                
                if usuario:
                    print("\n===== USUARIO ENCONTRADO =====")
                    for clave, valor in usuario.items():
                        print(f"{clave}: {valor}")
                else:
                    print(f"No se encontró ningún usuario con el nombre '{nombre}'")
            
            elif opcion == "3":
                # Ver todos los usuarios
                usuarios = backend.read_all_users()
                
                if usuarios:
                    print(f"\n===== LISTA DE USUARIOS ({len(usuarios)}) =====")
                    for usuario in usuarios:
                        print(f"\nID: {usuario['_id']}")
                        for clave, valor in usuario.items():
                            if clave != "_id":
                                print(f"{clave}: {valor}")
                else:
                    print("No hay usuarios registrados")
            
            elif opcion == "4":
                # Actualizar usuario
                print("\nPara actualizar un usuario, primero debe buscarlo por nombre:")
                nombre = input("Ingrese el nombre del usuario a actualizar: ")
                usuario = backend.read_user_by_name(nombre)
                
                if usuario:
                    print("\nUsuario encontrado. Ingrese los nuevos datos (deje en blanco para mantener el valor actual):")
                    nuevo_nombre = input(f"Nombre [{usuario.get('nombre', '')}]: ")
                    nueva_edad = input(f"Edad [{usuario.get('edad', '')}]: ")
                    nueva_ciudad = input(f"Ciudad [{usuario.get('ciudad', '')}]: ")
                    
                    # Preparar datos de actualización con valores no vacíos
                    actualizacion = {}
                    if nuevo_nombre:
                        actualizacion["nombre"] = nuevo_nombre
                    if nueva_edad:
                        actualizacion["edad"] = int(nueva_edad)
                    if nueva_ciudad:
                        actualizacion["ciudad"] = nueva_ciudad
                    
                    if actualizacion:
                        backend.update_user(usuario["_id"], actualizacion)
                        print("Usuario actualizado exitosamente")
                    else:
                        print("No se realizaron cambios")
                else:
                    print(f"No se encontró ningún usuario con el nombre '{nombre}'")
            
            elif opcion == "5":
                # Eliminar usuario
                print("\nPara eliminar un usuario, primero debe buscarlo por nombre:")
                nombre = input("Ingrese el nombre del usuario a eliminar: ")
                usuario = backend.read_user_by_name(nombre)
                
                if usuario:
                    confirmacion = input(f"¿Está seguro de eliminar al usuario '{nombre}'? (s/n): ")
                    if confirmacion.lower() == "s":
                        backend.delete_user(usuario["_id"])
                        print("Usuario eliminado exitosamente")
                else:
                    print(f"No se encontró ningún usuario con el nombre '{nombre}'")
            
            elif opcion == "6":
                # Ver estado del conjunto de réplicas
                print("\n===== ESTADO DEL CONJUNTO DE RÉPLICAS =====")
                status = backend.get_replica_set_status()
                
                if "error" in status:
                    print(f"Error al obtener estado: {status['error']}")
                else:
                    print(f"Nombre del conjunto: {status.get('set_name', 'No disponible')}")
                    print(f"\nNodo primario actual: {status.get('primary', 'No disponible')}")
                    print(f"Conectado actualmente a: {status.get('connected_to', 'No disponible')}")
                    
                    print("\nEstado de los miembros:")
                    for member in status.get('members', []):
                        estado = "✅ ACTIVO" if member['health'] == 1 else "❌ INACTIVO"
                        rol = f"({member['state']})"
                        print(f"  - {member['name']} {rol}: {estado}")
                    
                    print("\nInformación de conexión:")
                    print(f"  - ID de conexión: {status.get('current_connection', 'No disponible')}")
                    
                    # Determinar la base de datos activa
                    active_db = "Ninguna (no hay nodo primario disponible)"
                    
                    if "primary" in status and status["primary"] != "No hay nodo primario actualmente":
                        active_db = status["primary"]
                        # Extraer solo el puerto para identificar qué nodo es
                        try:
                            port = active_db.split(":")[1]
                            if port == "27017":
                                active_db = f"Nodo 1 (puerto {port})"
                            elif port == "27018":
                                active_db = f"Nodo 2 (puerto {port})"
                            elif port == "27019":
                                active_db = f"Nodo 3 (puerto {port})"
                            else:
                                active_db = f"Nodo desconocido (puerto {port})"
                        except:
                            pass
                    
                    print(f"\n🔴 BASE DE DATOS ACTIVA: {active_db}")
            
            elif opcion == "7":
                # Salir
                print("Cerrando conexión y saliendo...")
                break
            
            else:
                print("Opción no válida. Intente nuevamente.")
            
            time.sleep(1)  # Pequeña pausa para mejor legibilidad
    
    except KeyboardInterrupt:
        print("\nOperación interrumpida por el usuario")
    except Exception as e:
        print(f"\nError inesperado: {str(e)}")
    finally:
        # Cerrar conexión al salir
        backend.close_connection()
        print("Conexión cerrada")

if __name__ == "__main__":
    main()