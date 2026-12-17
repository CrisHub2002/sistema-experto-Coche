"""Ejecución de los casos de prueba (orden «probar»). No sabe nada del tema."""
from .motor import ESTRATEGIAS, adelante, atras, es_si


def ejecutar_caso(caso, base, estrategia):
    """Pasa un caso con los dos encadenamientos. Devuelve la lista de fallos."""
    reglas, preguntas = base["reglas"], base["preguntas"]
    respuestas = caso.get("respuestas") or {}
    espera = caso.get("espera") or []
    no_espera = caso.get("no_espera") or []
    fallos = []

    concluidos = {r.conclusion for r in reglas}
    conocidos = set(preguntas) | concluidos
    for h in list(respuestas) + list(espera) + list(no_espera):
        if h not in conocidos:
            fallos.append(f"«{h}» no existe en la base de conocimiento")
    afirmativos = {h for h, v in respuestas.items() if es_si(v)}
    for a, b in base["incompatibles"]:
        if a in afirmativos and b in afirmativos:
            fallos.append(f"las respuestas dicen sí a dos hechos incompatibles: {a}, {b}")
    if fallos:
        return fallos

    # Hacia delante: con las respuestas como hechos iniciales
    hechos, _, _ = adelante(reglas, afirmativos, estrategia)
    for e in espera:
        if e not in hechos:
            fallos.append(f"[adelante] falta la conclusión esperada «{e}»")
    for n in no_espera:
        if n in hechos:
            fallos.append(f"[adelante] sale «{n}», que no debía salir")

    # Hacia atrás: pregunta(h) se contesta con las respuestas del caso
    def preguntar(h, pila):
        """Responde afirmativamente solo si el hecho aparece en las respuestas."""
        return h in afirmativos

    for e in espera:
        if not atras(e, reglas, set(), preguntar, estrategia=estrategia):
            fallos.append(f"[atrás] no se demuestra «{e}»")
    for n in no_espera:
        if atras(n, reglas, set(), preguntar, estrategia=estrategia):
            fallos.append(f"[atrás] se demuestra «{n}», que no debía salir")
    return fallos


def ejecutar_casos(casos, base, nombres_estrategia):
    """Devuelve {estrategia: {id_caso: [fallos]}} para las estrategias pedidas."""
    resultado = {}
    for nombre in nombres_estrategia:
        est = ESTRATEGIAS[nombre]
        resultado[nombre] = {c["id"]: ejecutar_caso(c, base, est) for c in casos}
    return resultado
