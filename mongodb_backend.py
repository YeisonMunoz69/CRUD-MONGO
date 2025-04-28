#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Backend para MongoDB con Replicación
Implementa operaciones CRUD para la base de datos 'prueba' y la colección 'usuarios'.
Soporta alta disponibilidad mediante la conexión al conjunto de réplicas.
"""

from pymongo import MongoClient, ReadPreference
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError, PyMongoError
from bson.objectid import ObjectId
from typing import List, Dict, Optional, Any, Union
import logging
import time

# Configuración del logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class MongoDBBackend:
    """
    Cliente para operaciones CRUD con MongoDB configurado con replicación.
    """
    def __init__(self, 
                 hosts: List[str] = ["localhost:27017", "localhost:27018", "localhost:27019"],
                 replica_set: str = "RP",
                 db_name: str = "prueba",
                 collection_name: str = "usuarios",
                 timeout_ms: int = 5000,
                 retry_writes: bool = True,
                 retry_reads: bool = True,
                 max_reconnect_attempts: int = 3):
        """
        Inicializa la conexión al conjunto de réplicas de MongoDB
        
        Args:
            hosts: Lista de hosts en el formato "host:puerto"
            replica_set: Nombre del conjunto de réplicas
            db_name: Nombre de la base de datos
            collection_name: Nombre de la colección
            timeout_ms: Tiempo de espera en milisegundos para la selección del servidor
            retry_writes: Si se deben reintentar las operaciones de escritura
            retry_reads: Si se deben reintentar las operaciones de lectura
            max_reconnect_attempts: Número máximo de intentos de reconexión
        """
        connection_string = f"mongodb://{','.join(hosts)}/?replicaSet={replica_set}"
        
        # Contador de intentos de conexión
        attempts = 0
        last_error = None
        
        while attempts < max_reconnect_attempts:
            try:
                self.client = MongoClient(
                    connection_string,
                    serverSelectionTimeoutMS=timeout_ms,
                    retryWrites=retry_writes,
                    retryReads=retry_reads,
                    w="majority",  # Asegurar escrituras en la mayoría de los nodos
                    readPreference="primaryPreferred"  # Leer del primario si está disponible, sino de un secundario
                )
                # Verificar la conexión
                self.client.admin.command('ping')
                logger.info(f"Conexión exitosa a conjunto de réplicas: {replica_set}")
                
                # Conectar a la base de datos y colección
                self.db = self.client[db_name]
                self.collection = self.db[collection_name]
                
                # Si llegamos aquí, la conexión fue exitosa
                return
                
            except (ConnectionFailure, ServerSelectionTimeoutError) as e:
                attempts += 1
                last_error = e
                wait_time = 2 ** attempts  # Incremento exponencial del tiempo de espera
                logger.warning(f"Intento {attempts}/{max_reconnect_attempts} fallido. Reintentando en {wait_time} segundos...")
                time.sleep(wait_time)
        
        # Si llegamos aquí, todos los intentos fallaron
        logger.error(f"No se pudo conectar al conjunto de réplicas después de {max_reconnect_attempts} intentos: {str(last_error)}")
        raise last_error
    
    def _execute_with_retry(self, operation_func, *args, max_retries=3, **kwargs):
        """
        Ejecuta una operación con reintentos automáticos
        
        Args:
            operation_func: Función de operación a ejecutar
            max_retries: Número máximo de reintentos
            *args, **kwargs: Argumentos a pasar a la función
            
        Returns:
            El resultado de la operación
            
        Raises:
            Exception: Si todos los reintentos fallan
        """
        retries = 0
        last_error = None
        
        while retries <= max_retries:
            try:
                return operation_func(*args, **kwargs)
            except PyMongoError as e:
                retries += 1
                last_error = e
                
                if retries > max_retries:
                    logger.error(f"Error después de {max_retries} intentos: {str(e)}")
                    raise
                
                wait_time = 2 ** retries  # Espera exponencial: 2, 4, 8 segundos
                logger.warning(f"Error en operación MongoDB ({str(e)}). Reintentando ({retries}/{max_retries}) en {wait_time}s...")
                time.sleep(wait_time)
    
    def create_user(self, user_data: Dict[str, Any]) -> str:
        """
        Crea un nuevo usuario en la colección
        
        Args:
            user_data: Diccionario con los datos del usuario
            
        Returns:
            ID del documento creado
        """
        try:
            def _operation():
                result = self.collection.insert_one(user_data)
                logger.info(f"Usuario creado con ID: {result.inserted_id}")
                return str(result.inserted_id)
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al crear usuario: {str(e)}")
            raise
    
    def create_many_users(self, users_data: List[Dict[str, Any]]) -> List[str]:
        """
        Crea múltiples usuarios en la colección
        
        Args:
            users_data: Lista de diccionarios con los datos de usuarios
            
        Returns:
            Lista de IDs de los documentos creados
        """
        try:
            def _operation():
                result = self.collection.insert_many(users_data)
                ids = [str(id) for id in result.inserted_ids]
                logger.info(f"Creados {len(ids)} usuarios")
                return ids
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al crear múltiples usuarios: {str(e)}")
            raise
    
    def read_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Lee un usuario por su ID
        
        Args:
            user_id: ID del usuario
            
        Returns:
            Datos del usuario o None si no existe
        """
        try:
            def _operation():
                user = self.collection.find_one({"_id": ObjectId(user_id)})
                if user:
                    # Convertir ObjectId a string para facilitar el manejo en JSON
                    user["_id"] = str(user["_id"])
                    logger.info(f"Usuario encontrado: {user_id}")
                    return user
                logger.info(f"Usuario no encontrado: {user_id}")
                return None
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al leer usuario {user_id}: {str(e)}")
            raise
    
    def read_user_by_name(self, nombre: str) -> Optional[Dict[str, Any]]:
        """
        Busca un usuario por su nombre
        
        Args:
            nombre: Nombre del usuario
            
        Returns:
            Datos del usuario o None si no existe
        """
        try:
            print(f"Buscando usuario con nombre: {nombre}")
            def _operation():
                user = self.collection.find_one({"nombre": nombre})
                if user:
                    user["_id"] = str(user["_id"])
                    logger.info(f"Usuario encontrado con nombre: {nombre}")
                    return user
                logger.info(f"Usuario no encontrado con nombre: {nombre}")
                return None
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al buscar usuario con nombre {nombre}: {str(e)}")
            raise
    
    def read_all_users(self) -> List[Dict[str, Any]]:
        """
        Lee todos los usuarios en la colección
        
        Returns:
            Lista de todos los usuarios
        """
        try:
            def _operation():
                users = list(self.collection.find())
                # Convertir ObjectId a string para todos los usuarios
                for user in users:
                    user["_id"] = str(user["_id"])
                
                logger.info(f"Leídos {len(users)} usuarios")
                return users
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al leer todos los usuarios: {str(e)}")
            raise
    
    def update_user(self, user_id: str, update_data: Dict[str, Any]) -> bool:
        """
        Actualiza datos de un usuario existente
        
        Args:
            user_id: ID del usuario
            update_data: Datos actualizados del usuario
            
        Returns:
            True si la actualización fue exitosa, False si el usuario no existe
        """
        try:
            def _operation():
                result = self.collection.update_one(
                    {"_id": ObjectId(user_id)},
                    {"$set": update_data}
                )
                
                if result.matched_count > 0:
                    logger.info(f"Usuario actualizado: {user_id}")
                    return True
                logger.info(f"Usuario no encontrado para actualizar: {user_id}")
                return False
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al actualizar usuario {user_id}: {str(e)}")
            raise
    
    def delete_user(self, user_id: str) -> bool:
        """
        Elimina un usuario por su ID
        
        Args:
            user_id: ID del usuario
            
        Returns:
            True si el usuario fue eliminado, False si no existe
        """
        try:
            def _operation():
                result = self.collection.delete_one({"_id": ObjectId(user_id)})
                
                if result.deleted_count > 0:
                    logger.info(f"Usuario eliminado: {user_id}")
                    return True
                logger.info(f"Usuario no encontrado para eliminar: {user_id}")
                return False
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al eliminar usuario {user_id}: {str(e)}")
            raise
            
    def delete_user_by_name(self, nombre: str) -> int:
        """
        Elimina usuarios por su nombre
        
        Args:
            nombre: Nombre del usuario
            
        Returns:
            Número de usuarios eliminados
        """
        try:
            def _operation():
                result = self.collection.delete_many({"nombre": nombre})
                deleted_count = result.deleted_count
                
                logger.info(f"Eliminados {deleted_count} usuarios con nombre: {nombre}")
                return deleted_count
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al eliminar usuarios con nombre {nombre}: {str(e)}")
            raise
    
    def close_connection(self) -> None:
        """
        Cierra la conexión con MongoDB
        """
        if hasattr(self, 'client'):
            self.client.close()
            logger.info("Conexión cerrada")
            
    def get_replica_set_status(self) -> Dict[str, Any]:
        """
        Obtiene información sobre el estado actual del conjunto de réplicas
        
        Returns:
            Diccionario con información sobre el conjunto de réplicas
        """
        try:
            def _operation():
                # Obtener información del conjunto de réplicas
                status = {}
                
                # Obtener el nodo primario actual y estado del conjunto
                rs_status = self.client.admin.command('replSetGetStatus')
                
                # Información básica del conjunto
                status['set_name'] = rs_status.get('set', '')
                status['members'] = []
                
                # Información de cada miembro
                primary_found = False
                
                for member in rs_status.get('members', []):
                    member_info = {
                        'name': member.get('name', ''),
                        'state': member.get('stateStr', ''),
                        'health': member.get('health', 0),
                        'uptime': member.get('uptime', 0),
                    }
                    
                    # Identificar el nodo primario
                    if member.get('state') == 1:  # 1 = PRIMARY
                        status['primary'] = member.get('name', '')
                        primary_found = True
                        
                    status['members'].append(member_info)
                
                if not primary_found:
                    status['primary'] = 'No hay nodo primario actualmente'
                    
                # Obtener información adicional sobre la conexión actual
                conn_status = self.client.admin.command('connectionStatus')
                status['current_connection'] = conn_status.get('connectionId', 'Desconocido')
                
                # Información adicional sobre el host al que nos conectamos
                try:
                    is_master = self.client.admin.command('isMaster')
                    status['connected_to'] = is_master.get('me', 'Desconocido')
                    if 'primary' in is_master and is_master['primary']:
                        status['reported_primary'] = is_master['primary']
                except Exception as e:
                    status['error_is_master'] = str(e)
                
                return status
            
            return self._execute_with_retry(_operation)
        except Exception as e:
            logger.error(f"Error al obtener estado del conjunto de réplicas: {str(e)}")
            return {"error": str(e)}


# Ejemplo de uso
if __name__ == "__main__":
    # Crear instancia del backend
    mongo_backend = MongoDBBackend()
    
    try:
        # Ejemplo de operaciones CRUD
        print("===== EJEMPLOS DE OPERACIONES CRUD =====")
        
        # Crear un usuario
        nuevo_id = mongo_backend.create_user({"nombre": "Ana", "edad": 28})
        print(f"Usuario creado con ID: {nuevo_id}")
        
        # Leer usuario creado
        usuario = mongo_backend.read_user(nuevo_id)
        print(f"Usuario leído: {usuario}")
        
        # Actualizar usuario
        mongo_backend.update_user(nuevo_id, {"edad": 29, "ciudad": "Madrid"})
        usuario_actualizado = mongo_backend.read_user(nuevo_id)
        print(f"Usuario actualizado: {usuario_actualizado}")
        
        # Leer todos los usuarios
        todos_usuarios = mongo_backend.read_all_users()
        print(f"Total de usuarios: {len(todos_usuarios)}")
        
        # Eliminar usuario
        eliminado = mongo_backend.delete_user(nuevo_id)
        print(f"Usuario eliminado: {eliminado}")
        
    except Exception as e:
        print(f"Error en las operaciones: {str(e)}")
    finally:
        # Cerrar conexión
        mongo_backend.close_connection()