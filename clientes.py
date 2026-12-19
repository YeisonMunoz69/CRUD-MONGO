"""Campos y validación compartidos por las dos interfaces de clientes."""

CAMPOS = {
    "nombre": "Nombre", "apellido": "Apellido", "telefono": "Teléfono",
    "edad": "Edad", "ciudad": "Ciudad",
}


def texto(cliente, campo):
    valor = cliente.get(campo)
    return "" if valor is None else str(valor)


def ficha(valores):
    datos = {k: texto(valores, k).strip() for k in CAMPOS}
    if not datos["nombre"]:
        raise ValueError("Escribe el nombre del cliente.")
    edad = datos["edad"]
    if edad and not edad.isdecimal():
        raise ValueError("La edad debe ser un entero no negativo o dejarse en blanco.")
    datos["edad"] = int(edad) if edad else None
    # Conservar el prefijo internacional y los ceros a la izquierda del teléfono.
    return datos
