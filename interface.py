"""Formulario de clientes y estado del conjunto de réplicas."""

import tkinter as tk
from functools import wraps
from tkinter import messagebox, ttk

from bson import ObjectId
from pymongo.errors import PyMongoError

from clientes import CAMPOS, ficha, texto
from mongodb_backend import EscrituraPendiente, MongoDBBackend


def accion(func):
    @wraps(func)
    def ejecutar(self):
        try:
            func(self)
        except EscrituraPendiente as exc:
            if exc.ids:
                self.entry_id.delete(0, tk.END)
                self.entry_id.insert(0, exc.ids[0])
            messagebox.showwarning("Confirmación pendiente", str(exc))
        except (ValueError, PyMongoError) as exc:
            messagebox.showerror("Operación incompleta", str(exc))
    return ejecutar


class ClienteApp:
    def __init__(self, root):
        self.root = root
        root.title("Gestión de Clientes - MongoDB con Replicación")
        root.geometry("960x600")
        try:
            self.backend = MongoDBBackend()
        except (ValueError, PyMongoError) as exc:
            messagebox.showerror("Error de conexión", str(exc))
            root.destroy()
            return

        self.tab_control = ttk.Notebook(root)
        self.tab_clientes = ttk.Frame(self.tab_control)
        self.tab_replicas = ttk.Frame(self.tab_control)
        self.tab_control.add(self.tab_clientes, text="Gestión de Clientes")
        self.tab_control.add(self.tab_replicas, text="Estado Réplicas")
        self.tab_control.pack(fill="both", expand=True)
        self.setup_clientes_tab()
        self.setup_replicas_tab()
        self._timer = None
        root.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.monitoreo_continuo()

    def setup_clientes_tab(self):
        form = ttk.LabelFrame(self.tab_clientes, text="Datos del cliente · Solo el nombre es obligatorio")
        form.pack(padx=10, pady=10, fill="x")
        campos = {"_id": "ID", **CAMPOS}
        self.entries = {}
        for index, (key, titulo) in enumerate(campos.items()):
            fila, columna = divmod(index, 3)
            ttk.Label(form, text=titulo).grid(row=fila, column=2*columna, padx=5, sticky="w")
            entrada = ttk.Entry(form, width=26)
            entrada.grid(row=fila, column=2*columna+1, padx=5, pady=6, sticky="ew")
            form.columnconfigure(2*columna+1, weight=1)
            self.entries[key] = entrada
        self.entry_id = self.entries["_id"]
        self.entry_nombre = self.entries["nombre"]

        buttons = ttk.Frame(self.tab_clientes)
        buttons.pack(fill="x", padx=6)
        for titulo, callback in [
            ("Agregar Cliente", self.agregar_cliente), ("Buscar Cliente", self.buscar_cliente),
            ("Actualizar Cliente", self.actualizar_cliente), ("Eliminar Cliente", self.eliminar_cliente),
            ("Ver Todos", self.mostrar_todos_clientes), ("Limpiar Campos", self.vaciar_campos),
        ]:
            ttk.Button(buttons, text=titulo, command=callback).pack(side="left", padx=4)

        lista = ttk.LabelFrame(self.tab_clientes, text="Lista de clientes")
        lista.pack(padx=10, pady=10, fill="both", expand=True)
        self.tree = ttk.Treeview(lista, columns=list(campos), show="headings", selectmode="browse")
        for key, titulo in campos.items():
            self.tree.heading(key, text=titulo)
            self.tree.column(key, width={"_id": 210, "edad": 55}.get(key, 130))
        scroll = ttk.Scrollbar(lista, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.seleccionar_cliente)
        self.registros = {}

    def setup_replicas_tab(self):
        # Frame para información del conjunto de réplicas
        info_frame = ttk.LabelFrame(self.tab_replicas, text="Información del Conjunto de Réplicas")
        info_frame.pack(padx=10, pady=10, fill="x")

        # Etiquetas para mostrar información
        ttk.Label(info_frame, text="Nombre del Conjunto:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.lbl_set_name = ttk.Label(info_frame, text="Cargando...")
        self.lbl_set_name.grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(info_frame, text="Nodo Primario:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.lbl_primary = ttk.Label(info_frame, text="Cargando...")
        self.lbl_primary.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(info_frame, text="Conectado a:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.lbl_connected_to = ttk.Label(info_frame, text="Cargando...")
        self.lbl_connected_to.grid(row=2, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(info_frame, text="Colección:").grid(row=3, column=0, padx=5, pady=5, sticky="w")
        self.lbl_active_db = ttk.Label(info_frame, text="Cargando...", font=("Arial", 10, "bold"), foreground="#125737")
        self.lbl_active_db.grid(row=3, column=1, padx=5, pady=5, sticky="w")

        # Frame para lista de miembros
        members_frame = ttk.LabelFrame(self.tab_replicas, text="Miembros del Conjunto")
        members_frame.pack(padx=10, pady=10, fill="both", expand=True)

        # Crear Treeview para mostrar los miembros
        self.tree_members = ttk.Treeview(members_frame, columns=("Nodo", "Estado", "Salud"), show="headings")
        self.tree_members.heading("Nodo", text="Nodo")
        self.tree_members.heading("Estado", text="Estado")
        self.tree_members.heading("Salud", text="Salud")

        self.tree_members.column("Nodo", width=150)
        self.tree_members.column("Estado", width=100)
        self.tree_members.column("Salud", width=100)

        # Agregar scrollbar
        scrollbar = ttk.Scrollbar(members_frame, orient="vertical", command=self.tree_members.yview)
        self.tree_members.configure(yscrollcommand=scrollbar.set)

        # Empaquetar Treeview y scrollbar
        self.tree_members.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Botón para actualizar manualmente
        ttk.Button(self.tab_replicas, text="Actualizar Estado", command=self.actualizar_estado_replicas).pack(padx=10, pady=10)

    def monitoreo_continuo(self):
        # Tk solo se actualiza desde el hilo que creó la ventana.
        self.actualizar_estado_replicas()
        self._timer = self.root.after(5000, self.monitoreo_continuo)

    def actualizar_estado_replicas(self):
        status = self.backend.get_replica_set_status()
        self.lbl_set_name.config(text=status.get("set_name", "Sin conexión"))
        self.lbl_primary.config(text=status.get("primary") or "No disponible")
        self.lbl_connected_to.config(text=status.get("connected_to") or "Sin respuesta")
        self.lbl_active_db.config(text=self.backend.collection.full_name)
        self.tree_members.delete(*self.tree_members.get_children())
        for m in status.get("members", []):
            self.tree_members.insert("", "end", values=(
                m["name"], m["state"], "Activo" if m["health"] else "Inactivo"
            ))

    def cerrar(self):
        if self._timer is not None:
            self.root.after_cancel(self._timer)
        self.backend.close_connection()
        self.root.destroy()

    def datos(self):
        return ficha({k: self.entries[k].get() for k in CAMPOS})

    def identificador(self):
        key = self.entry_id.get().strip()
        if not ObjectId.is_valid(key):
            raise ValueError("Selecciona un cliente o escribe un ID válido.")
        return key

    def mostrar(self, registros):
        self.tree.delete(*self.tree.get_children())
        self.registros = {r["_id"]: r for r in registros}
        for key, registro in self.registros.items():
            self.tree.insert("", "end", iid=key, values=[texto(registro, k) for k in self.entries])

    def cargar(self, cliente):
        self.vaciar_campos()
        for key, entry in self.entries.items():
            entry.insert(0, texto(cliente, key))

    def seleccionar_cliente(self, event):
        seleccion = self.tree.selection()
        if seleccion:
            self.cargar(self.registros[seleccion[0]])

    def vaciar_campos(self):
        for entry in self.entries.values():
            entry.delete(0, tk.END)

    @accion
    def agregar_cliente(self):
        if self.entry_id.get().strip():
            raise ValueError("Consulta el ID actual o limpia los campos antes de crear otra ficha.")
        self.backend.create_user(self.datos())
        self.vaciar_campos()
        self.mostrar_todos_clientes()
        messagebox.showinfo("Clientes", "Cliente creado.")

    @accion
    def buscar_cliente(self):
        if self.entry_id.get().strip():
            registro = self.backend.read_user(self.identificador())
            clientes = [registro] if registro else []
        else:
            nombre = self.entry_nombre.get().strip()
            if not nombre:
                raise ValueError("Escribe un ID o un nombre para buscar.")
            clientes = self.backend.find_users_by_name(nombre)
        self.mostrar(clientes)
        if len(clientes) == 1:
            self.cargar(clientes[0])
        elif not clientes:
            messagebox.showinfo("Clientes", "No se encontró la ficha.")

    @accion
    def actualizar_cliente(self):
        if not self.backend.update_user(self.identificador(), self.datos()):
            raise ValueError("El registro ya no existe.")
        self.vaciar_campos()
        self.mostrar_todos_clientes()
        messagebox.showinfo("Clientes", "Cliente actualizado.")

    @accion
    def eliminar_cliente(self):
        key = self.identificador()
        if not messagebox.askyesno("Confirmar", f"¿Eliminar la ficha {key}?"):
            return
        if not self.backend.delete_user(key):
            raise ValueError("El registro ya no existe.")
        self.vaciar_campos()
        self.mostrar_todos_clientes()

    @accion
    def mostrar_todos_clientes(self):
        self.mostrar(self.backend.read_all_users())


if __name__ == "__main__":
    root = tk.Tk()
    app = ClienteApp(root)
    root.mainloop()
