#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Interfaz gráfica para gestión de clientes utilizando MongoDB con replicación.
Integra la clase MongoDBBackend para proporcionar alta disponibilidad.
"""

import tkinter as tk
from tkinter import messagebox, ttk
from bson.objectid import ObjectId
from mongodb_backend import MongoDBBackend
import threading
import time

class ClienteApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Gestión de Clientes - MongoDB con Replicación")
        self.root.geometry("921x600")
        self.root.resizable(True, True)

        # Centrar la ventana en la pantalla
        width = self.root.winfo_screenwidth()
        height = self.root.winfo_screenheight()
        x = (width - 921) // 2
        y = (height - 600) // 2
        self.root.geometry(f"921x600+{x}+{y}")
        
        # Inicializar el backend de MongoDB con replicación
        try:
            self.backend = MongoDBBackend(
                hosts=["localhost:27017", "localhost:27018", "localhost:27019"],
                replica_set="RP",
                db_name="prueba",
                collection_name="usuarios"
            )
            print("Conexión exitosa al conjunto de réplicas MongoDB")
        except Exception as e:
            messagebox.showerror("Error de Conexión", f"No se pudo conectar a MongoDB: {str(e)}")
            root.destroy()
            return
        
        # Crear pestañas
        self.tab_control = ttk.Notebook(root)
        
        # Pestaña de gestión de clientes
        self.tab_clientes = ttk.Frame(self.tab_control)
        self.tab_control.add(self.tab_clientes, text="Gestión de Clientes")
        
        # Pestaña de estado del conjunto de réplicas
        self.tab_replicas = ttk.Frame(self.tab_control)
        self.tab_control.add(self.tab_replicas, text="Estado Réplicas")
        
        self.tab_control.pack(expand=1, fill="both")
        
        # Configurar pestaña de clientes
        self.setup_clientes_tab()
        
        # Configurar pestaña de estado de réplicas
        self.setup_replicas_tab()
        
        # Iniciar monitoreo del estado de réplicas
        self.iniciar_monitoreo_replicas()
    
    def setup_clientes_tab(self):
        # Frame para formulario
        form_frame = ttk.LabelFrame(self.tab_clientes, text="Datos del Cliente")
        form_frame.pack(padx=10, pady=10, fill="x")
        
        # Campos del formulario
        ttk.Label(form_frame, text="ID:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.entry_id = ttk.Entry(form_frame, width=30)
        self.entry_id.grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(form_frame, text="Nombre:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.entry_nombre = ttk.Entry(form_frame, width=30)
        self.entry_nombre.grid(row=1, column=1, padx=5, pady=5)
        
        ttk.Label(form_frame, text="Apellido:").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.entry_apellido = ttk.Entry(form_frame, width=30)
        self.entry_apellido.grid(row=2, column=1, padx=5, pady=5)
        
        ttk.Label(form_frame, text="Teléfono:").grid(row=3, column=0, padx=5, pady=5, sticky="w")
        self.entry_telefono = ttk.Entry(form_frame, width=30)
        self.entry_telefono.grid(row=3, column=1, padx=5, pady=5)
        
        # Frame para botones
        buttons_frame = ttk.Frame(self.tab_clientes)
        buttons_frame.pack(padx=10, pady=10, fill="x")
        
        # Botones de acción
        ttk.Button(buttons_frame, text="Agregar Cliente", command=self.agregar_cliente).grid(row=0, column=0, padx=5, pady=5)
        ttk.Button(buttons_frame, text="Buscar Cliente", command=self.buscar_cliente).grid(row=0, column=1, padx=5, pady=5)
        ttk.Button(buttons_frame, text="Actualizar Cliente", command=self.actualizar_cliente).grid(row=0, column=2, padx=5, pady=5)
        ttk.Button(buttons_frame, text="Eliminar Cliente", command=self.eliminar_cliente).grid(row=0, column=3, padx=5, pady=5)
        ttk.Button(buttons_frame, text="Ver Todos", command=self.mostrar_todos_clientes).grid(row=0, column=4, padx=5, pady=5)
        ttk.Button(buttons_frame, text="Limpiar Campos", command=self.vaciar_campos).grid(row=0, column=5, padx=5, pady=5)
        
        # Frame para lista de clientes
        list_frame = ttk.LabelFrame(self.tab_clientes, text="Lista de Clientes")
        list_frame.pack(padx=10, pady=10, fill="both", expand=True)
        
        # Crear Treeview para mostrar los clientes
        self.tree = ttk.Treeview(list_frame, columns=("ID", "Nombre", "Apellido", "Teléfono"), show="headings")
        self.tree.heading("ID", text="ID")
        self.tree.heading("Nombre", text="Nombre")
        self.tree.heading("Apellido", text="Apellido")
        self.tree.heading("Teléfono", text="Teléfono")
        
        self.tree.column("ID", width=200)
        self.tree.column("Nombre", width=100)
        self.tree.column("Apellido", width=100)
        self.tree.column("Teléfono", width=100)
        
        # Agregar scrollbar
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        # Empaquetar Treeview y scrollbar
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Evento al seleccionar un elemento
        self.tree.bind("<ButtonRelease-1>", self.seleccionar_cliente)
    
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
        
        ttk.Label(info_frame, text="Base de Datos Activa:").grid(row=3, column=0, padx=5, pady=5, sticky="w")
        self.lbl_active_db = ttk.Label(info_frame, text="Cargando...", font=("Arial", 10, "bold"), foreground="red")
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
    
    def iniciar_monitoreo_replicas(self):
        # Actualizar estado inicial
        self.actualizar_estado_replicas()
        
        # Iniciar hilo para monitoreo continuo
        self.monitoreo_activo = True
        self.monitoreo_thread = threading.Thread(target=self.monitoreo_continuo)
        self.monitoreo_thread.daemon = True
        self.monitoreo_thread.start()
    
    def monitoreo_continuo(self):
        while self.monitoreo_activo:
            # Actualizar el estado cada 5 segundos
            time.sleep(5)
            try:
                self.actualizar_estado_replicas()
            except:
                pass  # Ignorar errores durante el monitoreo automático
    
    def actualizar_estado_replicas(self):
        try:
            status = self.backend.get_replica_set_status()
            
            if "error" in status:
                messagebox.showerror("Error", f"No se pudo obtener el estado: {status['error']}")
                return
            
            # Actualizar etiquetas
            self.lbl_set_name.config(text=status.get('set_name', 'No disponible'))
            self.lbl_connected_to.config(text=status.get('connected_to', 'No disponible'))
            
            # Actualizar nodo primario y base de datos activa
            primary = status.get('primary', 'No hay nodo primario actualmente')
            self.lbl_primary.config(text=primary)
            
            # Determinar la base de datos activa
            active_db = "Ninguna (no hay nodo primario disponible)"
            if primary != "No hay nodo primario actualmente":
                active_db = primary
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
            
            self.lbl_active_db.config(text=active_db)
            
            # Limpiar y actualizar árbol de miembros
            for item in self.tree_members.get_children():
                self.tree_members.delete(item)
            
            for member in status.get('members', []):
                estado = "ACTIVO" if member['health'] == 1 else "INACTIVO"
                self.tree_members.insert("", "end", values=(
                    member['name'],
                    member['state'],
                    estado
                ))
            
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo actualizar el estado: {str(e)}")
    
    def agregar_cliente(self):
        try:
            nombre = self.entry_nombre.get()
            apellido = self.entry_apellido.get()
            telefono = self.entry_telefono.get()
            
            # Validar campos
            if not nombre or not apellido or not telefono:
                messagebox.showerror("Error", "Todos los campos son obligatorios")
                return
            
            # Crear cliente
            cliente = {
                'nombre': nombre,
                'apellido': apellido,
                'telefono': telefono
            }
            
            # Insertar en la base de datos
            cliente_id = self.backend.create_user(cliente)
            
            messagebox.showinfo("Éxito", "Cliente agregado correctamente")
            self.vaciar_campos()
            self.mostrar_todos_clientes()
            
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo agregar el cliente: {str(e)}")
    
    def buscar_cliente(self):
        try:
            cliente_id = self.entry_id.get()
            
            if not cliente_id:
                # Si no hay ID, buscar por nombre
                nombre = self.entry_nombre.get()
                if not nombre:
                    messagebox.showerror("Error", "Ingrese un ID o un nombre para buscar")
                    return
                
                cliente = self.backend.read_user_by_name(nombre)
            else:
                # Buscar por ID
                cliente = self.backend.read_user(cliente_id)
            
            if cliente:
                # Limpiar y mostrar solo el cliente encontrado
                for item in self.tree.get_children():
                    self.tree.delete(item)
                
                self.tree.insert("", "end", values=(
                    cliente["_id"],
                    cliente.get("nombre", ""),
                    cliente.get("apellido", ""),
                    cliente.get("telefono", "")
                ))
                
                # Llenar los campos del formulario
                self.entry_id.delete(0, tk.END)
                self.entry_id.insert(0, cliente["_id"])
                
                self.entry_nombre.delete(0, tk.END)
                self.entry_nombre.insert(0, cliente.get("nombre", ""))
                
                self.entry_apellido.delete(0, tk.END)
                self.entry_apellido.insert(0, cliente.get("apellido", ""))
                
                self.entry_telefono.delete(0, tk.END)
                self.entry_telefono.insert(0, cliente.get("telefono", ""))
                
            else:
                messagebox.showinfo("Información", "Cliente no encontrado")
        
        except Exception as e:
            messagebox.showerror("Error", f"Error al buscar: {str(e)}")
    
    def actualizar_cliente(self):
        try:
            cliente_id = self.entry_id.get()
            
            if not cliente_id:
                messagebox.showerror("Error", "Debe seleccionar un cliente para actualizar")
                return
            
            nombre = self.entry_nombre.get()
            apellido = self.entry_apellido.get()
            telefono = self.entry_telefono.get()
            
            # Validar campos
            if not nombre or not apellido or not telefono:
                messagebox.showerror("Error", "Todos los campos son obligatorios")
                return
            
            # Actualizar cliente
            actualizado = self.backend.update_user(
                cliente_id,
                {
                    'nombre': nombre,
                    'apellido': apellido,
                    'telefono': telefono
                }
            )
            
            if actualizado:
                messagebox.showinfo("Éxito", "Cliente actualizado correctamente")
                self.vaciar_campos()
                self.mostrar_todos_clientes()
            else:
                messagebox.showinfo("Información", "No se encontró el cliente para actualizar")
        
        except Exception as e:
            messagebox.showerror("Error", f"Error al actualizar: {str(e)}")
    
    def eliminar_cliente(self):
        try:
            cliente_id = self.entry_id.get()
            
            if not cliente_id:
                messagebox.showerror("Error", "Debe seleccionar un cliente para eliminar")
                return
            
            # Confirmar eliminación
            confirmar = messagebox.askyesno("Confirmar", "¿Está seguro de eliminar este cliente?")
            if not confirmar:
                return
            
            # Eliminar cliente
            eliminado = self.backend.delete_user(cliente_id)
            
            if eliminado:
                messagebox.showinfo("Éxito", "Cliente eliminado correctamente")
                self.vaciar_campos()
                self.mostrar_todos_clientes()
            else:
                messagebox.showinfo("Información", "No se encontró el cliente para eliminar")
        
        except Exception as e:
            messagebox.showerror("Error", f"Error al eliminar: {str(e)}")
    
    def mostrar_todos_clientes(self):
        try:
            # Obtener todos los clientes
            clientes = self.backend.read_all_users()
            
            # Limpiar árbol
            for item in self.tree.get_children():
                self.tree.delete(item)
            
            # Llenar árbol con clientes
            for cliente in clientes:
                self.tree.insert("", "end", values=(
                    cliente["_id"],
                    cliente.get("nombre", ""),
                    cliente.get("apellido", ""),
                    cliente.get("telefono", "")
                ))
        
        except Exception as e:
            messagebox.showerror("Error", f"Error al obtener clientes: {str(e)}")
    
    def seleccionar_cliente(self, event):
        try:
            # Obtener el ítem seleccionado
            seleccionado = self.tree.focus()
            if not seleccionado:
                return
            
            # Obtener los valores
            valores = self.tree.item(seleccionado, "values")
            if not valores:
                return
            
            # Llenar los campos con los valores seleccionados
            self.vaciar_campos()
            
            self.entry_id.insert(0, valores[0])
            self.entry_nombre.insert(0, valores[1])
            self.entry_apellido.insert(0, valores[2])
            self.entry_telefono.insert(0, valores[3])
        
        except Exception as e:
            messagebox.showerror("Error", f"Error al seleccionar: {str(e)}")
    
    def vaciar_campos(self):
        self.entry_id.delete(0, tk.END)
        self.entry_nombre.delete(0, tk.END)
        self.entry_apellido.delete(0, tk.END)
        self.entry_telefono.delete(0, tk.END)

# Iniciar la aplicación
if __name__ == "__main__":
    root = tk.Tk()
    app = ClienteApp(root)
    root.mainloop()