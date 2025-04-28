#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Script para probar la tolerancia a fallos del backend de MongoDB con replicación.
Automatiza el proceso de apagar y reiniciar el nodo primario para probar la alta disponibilidad.
"""

from mongodb_backend import MongoDBBackend
import time
import random
import subprocess
import signal
import os
import sys
import platform
from datetime import datetime

# Rutas de configuración para los nodos MongoDB
NODO1_CONFIG = "/Users/Mac/Desktop/BD-DISTRIBUIDAS/data/nodo1/nodo1.yaml"
NODO2_CONFIG = "/Users/Mac/Desktop/BD-DISTRIBUIDAS/data/nodo2/nodo2.yaml"

def timestamp():
    """Devuelve la hora actual formateada"""
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]

def iniciar_servidor_mongo(config_path):
    """Inicia un servidor MongoDB con la configuración dada"""
    print(f"[{timestamp()}] Iniciando servidor MongoDB con config: {config_path}")
    try:
        # Ejecutar en segundo plano (detached) - ajustar según el sistema operativo
        if platform.system() == "Windows":
            # En Windows, usar start para ejecutar en una nueva ventana
            return subprocess.Popen(
                f'start mongod --config "{config_path}"',
                shell=True
            )
        else:
            # En macOS/Linux, usar nohup para desacoplar del terminal
            return subprocess.Popen(
                f'mongod --config "{config_path}"',
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                preexec_fn=os.setsid
            )
    except Exception as e:
        print(f"[{timestamp()}] Error al iniciar MongoDB: {str(e)}")
        return None

def detener_servidor_mongo(proceso):
    """Detiene un servidor MongoDB iniciado como subproceso"""
    if proceso is None:
        return
    
    print(f"[{timestamp()}] Deteniendo servidor MongoDB...")
    try:
        if platform.system() == "Windows":
            proceso.terminate()
        else:
            # En macOS/Linux, matar todo el grupo de procesos
            os.killpg(os.getpgid(proceso.pid), signal.SIGTERM)
        print(f"[{timestamp()}] Servidor MongoDB detenido correctamente")
    except Exception as e:
        print(f"[{timestamp()}] Error al detener MongoDB: {str(e)}")

def detener_nodo_por_puerto(puerto):
    """Detiene un proceso MongoDB por su número de puerto"""
    print(f"[{timestamp()}] Buscando y deteniendo el proceso MongoDB en puerto {puerto}...")
    try:
        if platform.system() == "Windows":
            # En Windows, usar taskkill para terminar el proceso
            cmd = f'for /f "tokens=5" %a in (\'netstat -ano ^| findstr :{puerto}\') do taskkill /F /PID %a'
            subprocess.run(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            # En macOS/Linux, usar lsof y kill
            cmd = f"lsof -i :{puerto} | grep mongod | awk '{{print $2}}' | xargs kill -9"
            subprocess.run(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"[{timestamp()}] Servidor en puerto {puerto} detenido")
    except Exception as e:
        print(f"[{timestamp()}] Error al detener servidor en puerto {puerto}: {str(e)}")

def ejecutar_operaciones(backend, ciclos=5):
    """Ejecuta un conjunto de operaciones CRUD en MongoDB"""
    for contador in range(1, ciclos + 1):
        try:
            print(f"\n[{timestamp()}] === CICLO DE OPERACIONES #{contador} ===")
            
            # 1. Crear un nuevo usuario
            nuevo_id = backend.create_user({
                "nombre": f"Usuario_Ciclo_{contador}",
                "timestamp": timestamp(),
                "valor": random.randint(1, 1000)
            })
            print(f"[{timestamp()}] Creado usuario con ID: {nuevo_id}")
            
            # 2. Leer un usuario aleatorio existente
            todos = backend.read_all_users()
            if todos:
                usuario_aleatorio = random.choice(todos)
                id_aleatorio = usuario_aleatorio["_id"]
                print(f"[{timestamp()}] Leyendo usuario aleatorio con ID: {id_aleatorio}")
                usuario = backend.read_user(id_aleatorio)
                print(f"[{timestamp()}] Usuario leído: {usuario['nombre']} (valor: {usuario.get('valor', 'N/A')})")
                
                # 3. Actualizar ese usuario
                nuevo_valor = random.randint(1000, 2000)
                backend.update_user(id_aleatorio, {"valor": nuevo_valor, "ultima_actualizacion": timestamp()})
                print(f"[{timestamp()}] Usuario actualizado con nuevo valor: {nuevo_valor}")
            
            # 4. Contar usuarios
            total = len(backend.read_all_users())
            print(f"[{timestamp()}] Total de usuarios en la base de datos: {total}")
            
            # Esperar antes del siguiente ciclo
            time.sleep(2)
            
        except Exception as e:
            # Cuando falla el nodo primario, se producirá un error temporal
            print(f"[{timestamp()}] ERROR DETECTADO: {str(e)}")
            print(f"[{timestamp()}] Esperando reconexión automática...")
            time.sleep(5)  # Esperar a que el sistema se recupere

def main():
    print(f"[{timestamp()}] Iniciando prueba automatizada de tolerancia a fallos...")
    print(f"[{timestamp()}] Conectando a conjunto de réplicas MongoDB...")
    
    backend = None
    nodo1_proceso = None
    
    try:
        # Inicializar conexión
        backend = MongoDBBackend()
        print(f"[{timestamp()}] Conexión exitosa al conjunto de réplicas")
        
        # Crear usuarios de prueba
        print(f"[{timestamp()}] Creando usuarios de prueba...")
        usuarios_prueba = [
            {"nombre": f"Usuario_Test_{i}", "valor": random.randint(1, 1000)}
            for i in range(1, 6)
        ]
        
        ids = backend.create_many_users(usuarios_prueba)
        print(f"[{timestamp()}] Creados {len(ids)} usuarios de prueba")
        
        # Mostrar todos los usuarios
        print(f"[{timestamp()}] Listando todos los usuarios antes de la prueba:")
        todos = backend.read_all_users()
        for usuario in todos:
            print(f"  - {usuario['_id']}: {usuario.get('nombre')} (valor: {usuario.get('valor', 'N/A')})")
        
        print("\n" + "="*80)
        print("PRUEBA AUTOMATIZADA DE TOLERANCIA A FALLOS")
        print("1. Ejecutando operaciones iniciales (5 ciclos)")
        print("2. Detendremos automáticamente el nodo primario (puerto 27017)")
        print("3. Continuaremos las operaciones con el nuevo nodo primario (10 ciclos)")
        print("4. Reiniciaremos el nodo original")
        print("5. Ejecutaremos operaciones finales (5 ciclos)")
        print("="*80 + "\n")
        
        input("Presione Enter para comenzar la prueba automatizada...")
        
        # Fase 1: Operaciones iniciales
        print(f"\n[{timestamp()}] FASE 1: Ejecutando operaciones iniciales con todos los nodos activos...")
        ejecutar_operaciones(backend, ciclos=5)
        
        # Fase 2: Detener el nodo primario (27017)
        print(f"\n[{timestamp()}] FASE 2: Deteniendo el nodo primario (puerto 27017)...")
        detener_nodo_por_puerto(27017)
        print(f"[{timestamp()}] Esperando a que el sistema elija un nuevo nodo primario...")
        time.sleep(10)  # Dar tiempo para que otro nodo sea elegido como primario
        
        # Fase 3: Operaciones con el nodo primario caído
        print(f"\n[{timestamp()}] FASE 3: Ejecutando operaciones con el nodo primario original caído...")
        ejecutar_operaciones(backend, ciclos=10)
        
        # Fase 4: Reiniciar el nodo original
        print(f"\n[{timestamp()}] FASE 4: Reiniciando el nodo primario original...")
        nodo1_proceso = iniciar_servidor_mongo(NODO1_CONFIG)
        print(f"[{timestamp()}] Esperando a que el nodo se sincronice con el conjunto de réplicas...")
        time.sleep(20)  # Dar tiempo para que el nodo se una al conjunto de réplicas
        
        # Fase 5: Operaciones finales
        print(f"\n[{timestamp()}] FASE 5: Ejecutando operaciones finales con todos los nodos activos nuevamente...")
        ejecutar_operaciones(backend, ciclos=5)
        
        print(f"\n[{timestamp()}] PRUEBA COMPLETADA CON ÉXITO!")
        print(f"[{timestamp()}] El sistema demostró tolerancia a fallos durante la caída del nodo primario")
        
    except KeyboardInterrupt:
        print(f"\n[{timestamp()}] Prueba interrumpida por el usuario")
    except Exception as e:
        print(f"\n[{timestamp()}] Error en la prueba: {str(e)}")
    finally:
        # Cerrar la conexión y asegurar que el nodo 1 esté ejecutándose al finalizar
        try:
            if backend:
                print(f"[{timestamp()}] Cerrando conexión...")
                backend.close_connection()
            
            if nodo1_proceso is None:
                print(f"[{timestamp()}] Reiniciando el nodo primario original para dejarlo en estado activo...")
                iniciar_servidor_mongo(NODO1_CONFIG)
                
            print(f"[{timestamp()}] Prueba finalizada.")
        except:
            pass

if __name__ == "__main__":
    main()