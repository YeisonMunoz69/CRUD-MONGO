<p align="right"><strong>English</strong> · <a href="README.es.md" lang="es">Español</a></p>

<p align="center"><img src="docs/images/crud-mongo.svg" width="112" alt="The three data-bearing members of RP"></p>
<h1 align="center">CRUD-MONGO</h1>
<p align="center">Customer records and data replication with MongoDB</p>
<p align="center"><strong>Python · PyMongo · Tkinter · MongoDB</strong></p>

What happens if the server handling writes goes offline just as someone saves a customer record? This distributed databases project follows a change from a desktop form or a terminal to the MongoDB replicas that store it.

The project grew out of a [MongoDB replication workshop](Replicaci%C3%B3n%20en%20Mongo%20Db%20I%202025.docx) in Spanish. In the local test, **MongoDB elected a new primary and served reads, but the next write did not receive an acknowledgment within the test window.**

## From the form to the replicas

The [desktop application](interface.py) and the [command-line menu](app_ejemplo.py) both use [`MongoDBBackend`](mongodb_backend.py). They let you create, read, update and delete records in the `usuarios` collection of the `prueba` database. Both interfaces also show which member is primary and the status of each member of the `RP` replica set.

<p align="center">
  <a href="docs/images/replica-en.svg">
    <picture>
      <source media="(max-width: 600px)" srcset="docs/images/replica-en-sm.svg">
      <img width="100%" src="docs/images/replica-en.svg" alt="Both interfaces use PyMongo. Initially, 27017 is the primary, 27018 and 27019 are secondaries, and 27020 is the arbiter.">
    </picture>
  </a>
</p>

The diagram shows the initial workshop setup. PyMongo discovers the replica set through the three members that store data. With `primaryPreferred`, reads go to the primary when available and can fall back to a secondary. For writes, the application requests majority acknowledgment with `w="majority"`.

| Interface | Use | Where to check replica status |
| --- | --- | --- |
| Desktop | Search by name or ID, select a row and edit the record in the form. | The **Estado Réplicas** tab refreshes every five seconds and offers a manual refresh button. |
| Command line | Search by name or ID. When names match multiple records, the menu asks you to identify the record before changing it. | Option **6** lists the primary and the replica set members. |

Both interfaces use the same [five fields](clientes.py). Only the first name is required. Last name, phone number, age and city are optional. Phone numbers are strings so they retain leading zeros. You can open and complete older records without migrating the collection.

## What happened when the primary stopped

We created a fictional record for **Lina Demo**, changed the phone number from `0000` to `0001` and checked the update on all three data nodes. We then stopped the primary, which was running on `27017`. Once `27018` took over, we could read Lina’s record and attempted to save a second record for **Vera Demo**.

<p align="center">
  <a href="docs/images/election-en.svg">
    <picture>
      <source media="(max-width: 600px)" srcset="docs/images/election-en-sm.svg">
      <img width="100%" src="docs/images/election-en.svg" alt="With the arbiter online, 27018 became primary. The write for Vera timed out after three seconds. All three data nodes held the record once 27017 returned.">
    </picture>
  </a>
</p>

An [arbiter](https://www.mongodb.com/docs/manual/core/replica-set-arbiter/) votes in a [primary election](https://www.mongodb.com/docs/manual/core/replica-set-elections/) without storing a copy of the records. In the four-member workshop configuration, an election requires three votes and a [majority write](https://www.mongodb.com/docs/manual/reference/write-concern/) requires acknowledgment from three data-bearing members. Taking one data node offline left three voters and only two available copies.

We repeated the operation on a separate replica set with three data nodes and no arbiter. In both runs we waited for a new primary and confirmed the previous one was still offline before writing.

| Configuration | Votes needed | Acknowledgments needed | Result for Vera’s record |
| --- | --- | --- | --- |
| Three data nodes and one arbiter | 3 of 4 | 3 of 3 | `EscrituraPendiente` from `WTimeoutError` (64) |
| Three data nodes | 2 of 3 | 2 of 3 | Write acknowledged |

**What the warning means.** By default the backend waits three seconds for majority acknowledgment. If the outcome is uncertain, it checks the ID on the primary and reports what it could verify. The application avoids automatically resubmitting the insert. In the first run we could read Vera’s record on the new primary after the warning. Once the offline member rejoined, we found exactly one copy of Vera’s record on each data node.

## Run the exercise locally

We tested the backend and command-line menu with Python 3.13, PyMongo 4.12.0 and MongoDB 6.0.28 in local containers. We also tested the form and replica panel with Tkinter 8.6 on Windows. You will need `mongod`, `mongosh` and a Python virtual environment. The desktop app also requires Tkinter. Use free ports, new directories and fictional records.

### Set up Python

Activate the virtual environment and install the [dependencies](requirements.txt) from the repository root. The [unit tests](tests/test_crud.py) run without a MongoDB server.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

### Automated test in a temporary environment

The [lab](prueba_tolerancia_fallos.py) requires the `mongod` executable. The first command creates three data nodes. The second starts a fresh lab with an additional arbiter. Each run uses available local ports, isolated directories and a unique replica set name.

```sh
python prueba_tolerancia_fallos.py
python prueba_tolerancia_fallos.py --arbitro
```

If `mongod` is outside your PATH, pass `--mongod "path to executable"` or set `MONGOD_BIN`. Set the acknowledgment deadline with `--espera-ms 3000`. The lab detects the current primary before stopping it, checks the election and restarts the member with its original data directory. When the exercise ends, it closes its own processes and removes the temporary files. The ports in the diagrams refer to the manual exercise.

### 1. Prepare the manual test processes

To explore both interfaces with the workshop configuration, create a separate test directory outside the repository with four empty subdirectories named `nodo1`, `nodo2`, `nodo3` and `arb`. Open four terminals in the test directory and run **one command in each terminal**. Leave them running.

```sh
mongod --replSet RP --bind_ip 127.0.0.1 --port 27017 --dbpath nodo1
mongod --replSet RP --bind_ip 127.0.0.1 --port 27018 --dbpath nodo2
mongod --replSet RP --bind_ip 127.0.0.1 --port 27019 --dbpath nodo3
mongod --replSet RP --bind_ip 127.0.0.1 --port 27020 --dbpath arb
```

### 2. Initialize the RP replica set

Open the MongoDB shell in a separate terminal.

```sh
mongosh --port 27017
```

Run this configuration once on the new replica set.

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

Check the roles until you see one `PRIMARY`, two `SECONDARY` members and one `ARBITER`. The primary port may vary between runs.

```javascript
rs.status().members.map(m => [m.name, m.stateStr])
```

### 3. Create a record and check the update

Back in the repository root, activate the virtual environment. Both interfaces default to the three data ports above, replica set `RP` and collection `prueba.usuarios`. To connect to another setup, set `MONGO_HOSTS` to a comma-separated list of `host:port` pairs and adjust `MONGO_REPLICA_SET`, `MONGO_DATABASE` and `MONGO_COLLECTION`. Set `MONGO_WRITE_TIMEOUT_MS` to change the majority acknowledgment deadline.

Open the desktop application.

```sh
python interface.py
```

On the **Gestión de Clientes** tab, enter `Lina Demo` in **Nombre**, `Ejemplo` in **Apellido** and `0000` in **Teléfono**. Click **Agregar Cliente**. Select the row, change the phone number to `0001` and click **Actualizar Cliente**. Open **Estado Réplicas** and note the current primary port.

For the command-line alternative, run the menu below. Choose **1** to create a record, **2** to look it up, **3** to list all records, **4** to update and **5** to delete. Option **7** closes the connection.

```sh
python app_ejemplo.py
```

### 4. Watch the primary change

1. Identify the current primary. Press `Ctrl+C` in the terminal running that test process. Keep its data directory.
2. Open `mongosh` on a remaining data node, for example `mongosh --port 27018` if you stopped `27017`. Repeat the status query from step 2 until a new primary appears.
3. Look up Lina’s record. To reproduce the bounded write, expand the next section before restarting the offline member.
4. Restart the stopped process with its original command, port and data directory. Confirm that all three data nodes are available and check the records.

<details>
<summary><strong>Optional write test with a three-second timeout</strong></summary>

With the new primary active and its predecessor still offline, run this snippet once in a Python interpreter from the repository root. If you see `EscrituraPendiente`, keep the ID and check the record before attempting another insert.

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

Look up the record before retrying the operation. To compare with a three-member replica set, prepare a second empty environment, start only the three data nodes and omit the arbiter entry when initializing `RP`. If you plan to reuse the ports, stop the processes from the previous test first.

</details>

<details>
<summary><strong>Check all three copies after the member rejoins</strong></summary>

Once the replica set has one primary and two secondaries again, run this query in Python. It connects directly to each data node. If you followed the desktop example and the optional write test, each row should show the port, Lina’s updated phone number (`0001`) and one record for Vera (`1`). If you skipped the optional write, the last value will be `0`.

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

When you finish, close the apps and stop only the processes you started for the manual exercise.
