"""Validador de la base de conocimiento.

Detecta: premisas que nadie pregunta ni concluye, reglas que nunca se
disparan (por inalcanzables o por exigir hechos incompatibles), ciclos,
incompatibles mal declarados y conclusiones que no sirven para nada.
No sabe nada del tema.
"""
from itertools import product

TOPE_SOPORTES = 300          # límite de combinaciones por hecho


def _soportes(reglas, primitivas, incompatibles):
    """Para cada hecho, los conjuntos de hechos primitivos que lo hacen cierto
    sin contradecir ningún par incompatible."""
    pares = [frozenset(p) for p in incompatibles]

    def consistente(conj):
        """Indica si un conjunto de hechos no contiene pares incompatibles."""
        return not any(p <= conj for p in pares)

    sop = {p: {frozenset([p])} for p in primitivas}
    cambio = True
    while cambio:
        cambio = False
        for r in reglas:
            partes = [sop.get(p) for p in r.premisas]
            if any(not s for s in partes):
                continue
            nuevos = sop.setdefault(r.conclusion, set())
            for combo in product(*partes):
                conj = frozenset().union(*combo)
                if consistente(conj) and conj not in nuevos \
                        and len(nuevos) < TOPE_SOPORTES:
                    nuevos.add(conj)
                    cambio = True
    return sop


def _ciclos(reglas):
    """Lista de ciclos (cada uno, una lista de hechos) en el grafo premisa -> conclusión."""
    grafo = {}
    for r in reglas:
        for p in r.premisas:
            grafo.setdefault(p, set()).add(r.conclusion)
    encontrados, estado = [], {}

    def dfs(n, camino):
        """Busca ciclos desde un nodo y añade cada ciclo encontrado una vez."""
        estado[n] = 1
        for m in sorted(grafo.get(n, ())):
            if estado.get(m) == 1:
                encontrados.append(camino[camino.index(m):] + [m])
            elif estado.get(m) is None:
                dfs(m, camino + [m])
        estado[n] = 2

    for n in sorted(grafo):
        if estado.get(n) is None:
            dfs(n, [n])
    return encontrados


def validar(base):
    """Valida la estructura y la alcanzabilidad de una base de conocimiento.

    Devuelve una lista de pares ``(nivel, mensaje)`` con niveles «ERROR» o
    «AVISO» para cada problema detectado.
    """
    reglas = base["reglas"]
    preguntas = base["preguntas"]
    incompatibles = base["incompatibles"]
    meta = base.get("meta", {})
    prefijo = meta.get("prefijo_accion", "")
    informativos = set(meta.get("informativos", []))
    problemas = []

    def error(msg):
        """Añade un problema de nivel ERROR a la lista de resultados."""
        problemas.append(("ERROR", msg))

    def aviso(msg):
        """Añade un problema de nivel AVISO a la lista de resultados."""
        problemas.append(("AVISO", msg))

    concluidos = {r.conclusion for r in reglas}
    premisas = {p for r in reglas for p in r.premisas}

    # Ids duplicados y reglas repetidas
    vistos = set()
    for r in reglas:
        if r.id in vistos:
            error(f"Id de regla repetido: {r.id}")
        vistos.add(r.id)
    firmas = {}
    for r in reglas:
        clave = (frozenset(r.premisas), r.conclusion)
        if clave in firmas:
            aviso(f"Las reglas {firmas[clave]} y {r.id} son idénticas")
        firmas.setdefault(clave, r.id)

    # Premisas sin pregunta ni regla
    for p in sorted(premisas):
        if p not in preguntas and p not in concluidos:
            error(f"La premisa «{p}» no tiene pregunta ni la concluye ninguna regla")

    # Preguntas inútiles
    for q in sorted(preguntas):
        if q in concluidos:
            aviso(f"«{q}» tiene pregunta, pero también la concluye una regla: "
                  "la pregunta no se usará nunca")
        elif q not in premisas and not any(q in p for p in incompatibles):
            aviso(f"La pregunta «{q}» no se usa en ninguna regla")

    # Incompatibles
    for par in incompatibles:
        for h in par:
            if h not in preguntas and h not in concluidos:
                error(f"El incompatible «{h}» no existe: ni tiene pregunta ni la concluye una regla")
        if len(set(par)) < 2:
            error(f"Par incompatible con un hecho repetido: {par}")

    # Reglas muertas (inalcanzables o que exigen hechos incompatibles)
    primitivas = {p for p in premisas | set(preguntas) if p not in concluidos}
    sop = _soportes(reglas, primitivas, incompatibles)
    sop_libre = _soportes(reglas, primitivas, [])
    for r in reglas:
        if all(sop.get(p) for p in r.premisas):
            continue
        if all(sop_libre.get(p) for p in r.premisas):
            error(f"La regla {r.id} nunca se dispara: exige hechos incompatibles")
        else:
            faltan = [p for p in r.premisas if not sop_libre.get(p)]
            error(f"La regla {r.id} nunca se dispara: no se puede demostrar {faltan}")

    # Ciclos
    for ciclo in _ciclos(reglas):
        error("Ciclo entre hechos: " + " -> ".join(ciclo))

    # Conclusiones que no sirven para nada
    for c in sorted(concluidos):
        final = (prefijo and c.startswith(prefijo)) or c in informativos
        if c not in premisas and not final:
            aviso(f"La conclusión «{c}» no la usa ninguna regla y no es una acción ni "
                  "está en «informativos»")
    return problemas
