<p align="right"><a href="README.md" lang="en">English</a> · <strong>Español</strong></p>

<p align="center"><img src="docs/images/crud-mongo.svg" width="112" alt="Los tres nodos de datos de RP"></p>
<h1 align="center">CRUD-MONGO</h1>
<p align="center">Gestión de clientes y replicación de datos con MongoDB</p>
<p align="center"><strong>Python · PyMongo · Tkinter · MongoDB</strong></p>

¿Qué pasa si el servidor que recibe las escrituras deja de responder justo cuando alguien guarda los datos de un cliente? En este ejercicio de bases de datos distribuidas puedes seguir una modificación desde el formulario o la terminal hasta los nodos que guardan una copia.

El proyecto nació del [taller de replicación en MongoDB](Replicaci%C3%B3n%20en%20Mongo%20Db%20I%202025.docx). Al repetir la prueba observamos que **el sistema pudo elegir un nuevo primario y atender consultas antes de poder confirmar una nueva escritura por mayoría**.

## Del formulario a las réplicas

La [aplicación de escritorio](interface.py) y el [menú de consola](app_ejemplo.py) usan la misma clase, [`MongoDBBackend`](mongodb_backend.py). Las dos interfaces permiten crear, consultar, modificar y eliminar registros en la colección `usuarios` de la base `prueba`. También muestran qué nodo actúa como primario y en qué estado se encuentra cada miembro del conjunto `RP`.

<p align="center">
  <a href="docs/images/replica-es.svg">
    <picture>
      <source media="(max-width: 600px)" srcset="docs/images/replica-es-sm.svg">
      <img width="100%" src="docs/images/replica-es.svg" alt="Las dos aplicaciones usan PyMongo. En el estado inicial, 27017 es el primario, 27018 y 27019 son secundarios y 27020 es el árbitro.">
    </picture>
  </a>
</p>

La figura muestra la configuración inicial del taller. PyMongo descubre el conjunto a partir de los tres nodos que almacenan datos. Para leer, `primaryPreferred` da preferencia al primario y permite consultar un secundario si el primario no está disponible. Para escribir, la aplicación solicita confirmación por mayoría con `w="majority"`.

| Interfaz | Uso | Cómo consultar el estado |
| --- | --- | --- |
| Escritorio | Buscar por nombre o ID, seleccionar una fila y editar los datos del formulario. | La pestaña **Estado Réplicas** se actualiza cada cinco segundos y ofrece una actualización manual. |
| Consola | Buscar por nombre o ID. Si dos personas comparten nombre, el menú pide identificar la ficha antes de cambiarla. | La opción **6** muestra el primario y los miembros del conjunto. |

Ambas interfaces comparten [cinco campos](clientes.py). Solo el nombre es obligatorio. El apellido, el teléfono, la edad y la ciudad pueden quedar vacíos. El teléfono se guarda como texto para conservar los ceros iniciales. Las fichas anteriores se pueden abrir y completar sin migrar la colección.

## Qué ocurrió al detener el primario

En una prueba local guardamos una ficha ficticia a nombre de **Lina Demo**, cambiamos su teléfono de `0000` a `0001` y comprobamos el cambio en los tres nodos de datos. Después detuvimos el primario de esa ejecución, `27017`. Cuando `27018` asumió el rol, pudimos consultar la ficha de Lina e intentamos guardar una segunda a nombre de **Vera Demo**.

<p align="center">
  <a href="docs/images/election-es.svg">
    <picture>
      <source media="(max-width: 600px)" srcset="docs/images/election-es-sm.svg">
      <img width="100%" src="docs/images/election-es.svg" alt="Con el árbitro activo, 27018 asumió el rol de primario. La escritura de Vera agotó el plazo de tres segundos y su ficha apareció en los tres nodos al recuperar 27017.">
    </picture>
  </a>
</p>

El [árbitro](https://www.mongodb.com/docs/manual/core/replica-set-arbiter/) participa en la [elección del primario](https://www.mongodb.com/docs/manual/core/replica-set-elections/) sin almacenar una copia de los registros. Con los cuatro miembros del taller se necesitan tres votos para elegir al primario y tres nodos con datos para [confirmar una escritura por mayoría](https://www.mongodb.com/docs/manual/reference/write-concern/). Al detener uno de esos nodos, quedaron tres votantes y solo dos copias disponibles.

Repetimos la operación en otro conjunto de prueba con tres nodos de datos, esta vez sin árbitro. En ambos casos esperamos a que hubiera un nuevo primario y comprobamos que el anterior seguía fuera de servicio antes de escribir.

| Configuración | Votos para elegir | Confirmaciones necesarias | Resultado al guardar a Vera |
| --- | --- | --- | --- |
| Tres nodos de datos y un árbitro | 3 de 4 | 3 de 3 | `EscrituraPendiente` por `WTimeoutError` (64) |
| Tres nodos de datos | 2 de 3 | 2 de 3 | Escritura confirmada |

**Qué significa el aviso.** El backend espera por defecto tres segundos para la confirmación por mayoría. Si la respuesta queda en duda, consulta el identificador en el primario e informa de lo que pudo observar. La aplicación evita reenviar automáticamente la inserción. En el primer recorrido, la ficha de Vera se podía leer en el nuevo primario tras el aviso. Al recuperar el nodo, comprobamos que cada copia contenía una sola ficha de Vera.

## Cómo repetir el ejercicio

El backend y la consola se probaron con Python 3.13, PyMongo 4.12.0 y MongoDB 6.0.28 en contenedores locales. También se comprobaron el formulario y el panel de réplicas con Tkinter 8.6 en Windows. Para seguir estos pasos necesitas `mongod`, `mongosh` y un entorno virtual de Python. La interfaz gráfica también requiere Tkinter. Usa puertos libres, directorios nuevos y datos ficticios.

### Prepara Python

Desde la raíz del repositorio, con el entorno virtual activo, instala las [dependencias](requirements.txt). Las [pruebas unitarias](tests/test_crud.py) se pueden ejecutar sin un servidor de MongoDB.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

### Prueba automática en un entorno temporal

El [laboratorio](prueba_tolerancia_fallos.py) necesita el ejecutable `mongod`. El primer comando crea tres nodos de datos y el segundo añade un árbitro en un laboratorio nuevo. Cada ejecución usa puertos locales libres, sus propias carpetas y un nombre de conjunto único.

```sh
python prueba_tolerancia_fallos.py
python prueba_tolerancia_fallos.py --arbitro
```

Si `mongod` está fuera del PATH, indica su ruta con `--mongod "ruta al ejecutable"` o define `MONGOD_BIN`. Con `--espera-ms 3000` ajustas el plazo de confirmación. El programa identifica al primario antes de detenerlo, comprueba la nueva elección y vuelve a iniciar el nodo con su carpeta original. Al terminar, cierra sus propios procesos y retira los datos temporales. Los puertos de las figuras corresponden al ejercicio manual.

### 1. Prepara los procesos para la prueba manual

Para explorar la consola y Tkinter con la configuración del taller, crea una carpeta de prueba fuera del repositorio con cuatro subcarpetas vacías llamadas `nodo1`, `nodo2`, `nodo3` y `arb`. Abre cuatro terminales en la carpeta de prueba y ejecuta **una línea en cada terminal**. Déjalas abiertas.

```sh
mongod --replSet RP --bind_ip 127.0.0.1 --port 27017 --dbpath nodo1
mongod --replSet RP --bind_ip 127.0.0.1 --port 27018 --dbpath nodo2
mongod --replSet RP --bind_ip 127.0.0.1 --port 27019 --dbpath nodo3
mongod --replSet RP --bind_ip 127.0.0.1 --port 27020 --dbpath arb
```

### 2. Inicia el conjunto RP

Desde otra terminal abre la consola de MongoDB.

```sh
mongosh --port 27017
```

Ejecuta esta configuración una sola vez en el conjunto nuevo.

```javascript
rs.initiate({
  _id: "RP",
  members: [
    { _id: 0, host: "localhost:27017", priority: 2 },
    { _id: 1, host: "localhost:27018", priority: 1 },
    { _id: 2, host: "localhost:27019", priority: 1 },
    { _id: 3, host: "localhost:27020", arbiterOnly: true }
  ]
})
```

Consulta los roles hasta ver un `PRIMARY`, dos `SECONDARY` y un `ARBITER`. El puerto del primario puede cambiar entre ejecuciones.

```javascript
rs.status().members.map(m => [m.name, m.stateStr])
```

### 3. Crea una ficha y comprueba el cambio

De vuelta en la raíz del repositorio, activa el entorno virtual. Las dos interfaces usan de forma predeterminada los tres puertos de datos del taller, el conjunto `RP` y la colección `prueba.usuarios`. Para usar otra instalación, define `MONGO_HOSTS` con una lista de servidores `host:puerto` separados por comas y ajusta `MONGO_REPLICA_SET`, `MONGO_DATABASE` y `MONGO_COLLECTION`. Con `MONGO_WRITE_TIMEOUT_MS` puedes cambiar el plazo de confirmación por mayoría.

Abre la aplicación de escritorio.

```sh
python interface.py
```

En **Gestión de Clientes**, escribe `Lina Demo` en **Nombre**, `Ejemplo` en **Apellido** y `0000` en **Teléfono**. Pulsa **Agregar Cliente**. Selecciona la fila, cambia el teléfono a `0001` y pulsa **Actualizar Cliente**. Abre **Estado Réplicas** y anota el puerto del primario actual.

Si prefieres la terminal, abre el menú de consola. Usa la opción **1** para crear una ficha, **2** para buscarla, **3** para listar las fichas, **4** para editar y **5** para eliminar. Con **7** cierras la conexión.

```sh
python app_ejemplo.py
```

### 4. Observa el cambio de primario

1. Confirma qué puerto corresponde al primario. En la terminal de ese proceso de prueba pulsa `Ctrl+C`. Conserva su carpeta de datos.
2. Abre `mongosh` en un nodo de datos que siga activo, por ejemplo `mongosh --port 27018` si detuviste `27017`. Repite la consulta de roles del paso 2 hasta identificar el nuevo primario.
3. Busca la ficha de Lina. Para reproducir la escritura con límite de espera, abre el apartado siguiente antes de reiniciar el nodo.
4. Vuelve a ejecutar el comando original del proceso detenido, con el mismo puerto y la misma carpeta. Comprueba que los tres nodos de datos estén disponibles y revisa los registros.

<details>
<summary><strong>Prueba opcional de la escritura con límite de tres segundos</strong></summary>

Con el nuevo primario activo y el anterior detenido, ejecuta este fragmento una sola vez desde el intérprete de Python en la raíz del proyecto. Si aparece `EscrituraPendiente`, guarda el ID y busca la ficha antes de intentar otra inserción.

```python
from mongodb_backend import EscrituraPendiente, MongoDBBackend

backend = MongoDBBackend(write_timeout_ms=3000)
try:
    print(backend.create_user({"nombre": "Vera Demo"}))
except EscrituraPendiente as exc:
    print(exc)
finally:
    backend.close_connection()
```

Consulta la ficha antes de repetir la operación. Para comparar con tres miembros, prepara un segundo entorno vacío, inicia únicamente los tres nodos de datos y omite la línea del árbitro al inicializar `RP`. Si vas a reutilizar los puertos, cierra primero los procesos de la prueba anterior.

</details>

<details>
<summary><strong>Cómo comprobar las tres copias cuando vuelva el nodo</strong></summary>

Cuando el conjunto vuelva a mostrar un primario y dos secundarios, ejecuta esta consulta desde Python. Se conecta directamente a cada nodo de datos. Si seguiste el ejemplo del escritorio y la prueba de escritura, cada fila debe mostrar el puerto, el teléfono actualizado de Lina (`0001`) y una ficha de Vera (`1`). Si omitiste la escritura opcional, el último valor será `0`.

```python
from pymongo import MongoClient, ReadPreference

for port in (27017, 27018, 27019):
    with MongoClient("localhost", port, directConnection=True,
                     read_preference=ReadPreference.SECONDARY_PREFERRED) as node:
        users = node.prueba.usuarios
        lina = users.find_one({"nombre": "Lina Demo"})
        vera = users.count_documents({"nombre": "Vera Demo"})
        print(port, (lina or {}).get("telefono"), vera)
```

</details>

Al terminar, cierra las aplicaciones y detén únicamente las instancias que iniciaste para el ejercicio manual.
