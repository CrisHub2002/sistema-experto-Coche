"""Explicaciones del sistema: «¿por qué me lo preguntas?» y «¿cómo lo has concluido?».

No sabe nada del tema: trabaja con hechos (cadenas) y reglas.
"""


def explicar(hecho, origen, nivel=0, inicial="dato inicial", _vistos=()):
    """Devuelve una lista de líneas con el árbol que justifica un hecho.

    Recorre recursivamente las reglas registradas en ``origen``. Si un hecho
    no fue concluido por una regla, se identifica como dato inicial y se evita
    repetir hechos ya visitados para cortar posibles ciclos.
    """
    sangria = "  " * nivel
    regla = origen.get(hecho)
    if regla is None or hecho in _vistos:
        return [f"{sangria}{hecho}: {inicial}"]
    lineas = [f"{sangria}{hecho}: por {regla.id}"]
    for premisa in regla.premisas:
        lineas += explicar(premisa, origen, nivel + 1, inicial,
                           _vistos + (hecho,))
    return lineas


def reglas_usadas(hecho, origen, _vistos=None):
    """Ids de las reglas que hacen falta para justificar un hecho (sin repetir,
    de las más cercanas al dato a la conclusión)."""
    vistos = [] if _vistos is None else _vistos
    regla = origen.get(hecho)
    if regla is None:
        return vistos
    for premisa in regla.premisas:
        reglas_usadas(premisa, origen, vistos)
    if regla.id not in vistos:
        vistos.append(regla.id)
    return vistos


def como(hecho, origen, inicial="respuesta del usuario"):
    """Texto completo de «¿cómo lo has concluido?» para un hecho."""
    usadas = reglas_usadas(hecho, origen)
    cabecera = (f"He concluido «{hecho}» con las reglas: "
                f"{', '.join(usadas) if usadas else 'ninguna (dato inicial)'}.")
    return "\n".join([cabecera] + explicar(hecho, origen, 1, inicial))


def por_que(hecho, pila, reglas):
    """Texto de «¿por qué me lo preguntas?».

    Explica que una pregunta se hace para demostrar el hecho indicado o para
    satisfacer las premisas de las reglas que aparecen en ``pila``.
    """
    por_id = {r.id: r for r in reglas}
    if not pila:
        return f"Le pregunto por «{hecho}» porque es lo que intento demostrar."
    lineas = [f"Le pregunto por «{hecho}» porque lo necesito para aplicar:"]
    for rid in reversed(pila):
        r = por_id.get(rid)
        if r is None:
            lineas.append(f"  - {rid}")
            continue
        lineas.append(f"  - {r.id}: si {' y '.join(r.premisas)} "
                      f"entonces «{r.conclusion}»")
    return "\n".join(lineas)
