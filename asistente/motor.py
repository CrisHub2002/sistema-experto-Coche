"""Motor de inferencia. No sabe nada del tema: todo el conocimiento está en el YAML.

Encadenamiento hacia delante y hacia atrás, estrategias de resolución de
conflictos y un interrogador genérico para el encadenamiento hacia atrás.
"""
import json
from dataclasses import dataclass

from .explicacion import como, explicar, por_que, reglas_usadas  # noqa: F401


# ---------------------------------------------------------------------------
# Base de conocimiento
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Regla:
    """SI premisas (todas) ENTONCES conclusión."""
    id: str
    premisas: tuple[str, ...]
    conclusion: str
    prioridad: int = 0


def _leer(ruta):
    """Carga y devuelve los datos YAML/JSON de la ruta indicada."""
    with open(ruta, encoding="utf-8") as f:
        if str(ruta).endswith((".yaml", ".yml")):
            import yaml                      # pip install pyyaml
            return yaml.safe_load(f)
        return json.load(f)


def _a_reglas(datos):
    """Convierte la sección «reglas» de los datos cargados en objetos Regla."""
    return [Regla(r["id"], tuple(r["si"]), r["entonces"], r.get("prioridad", 0))
            for r in datos["reglas"]]


def cargar(ruta):
    """Lee las reglas de un archivo .yaml/.yml o .json."""
    return _a_reglas(_leer(ruta))


def cargar_base(ruta):
    """Lee la base completa: reglas, preguntas, incompatibles y metadatos.

    Devuelve un diccionario con las claves: reglas (lista de Regla), preguntas,
    incompatibles (lista de pares), meta (todo lo demás: modelo, aviso, ...).
    """
    datos = _leer(ruta)
    meta = {k: v for k, v in datos.items()
            if k not in ("reglas", "preguntas", "incompatibles")}
    return {"reglas": _a_reglas(datos),
            "preguntas": datos.get("preguntas", {}),
            "incompatibles": [tuple(p) for p in datos.get("incompatibles", [])],
            "meta": meta}


# ---------------------------------------------------------------------------
# Estrategias de resolución de conflictos
# Reciben el conjunto conflicto (lista de reglas) y devuelven UNA regla.
# ---------------------------------------------------------------------------

def por_orden(conflicto):
    """La primera regla de la lista."""
    return conflicto[0]


def por_especificidad(conflicto):
    """La regla con más premisas (la más concreta). Empate: la primera."""
    return max(conflicto, key=lambda r: len(r.premisas))


def por_prioridad(conflicto):
    """La regla con mayor prioridad. Empate: la más específica; luego la primera."""
    return max(conflicto, key=lambda r: (r.prioridad, len(r.premisas)))


ESTRATEGIAS = {"orden": por_orden,
               "especificidad": por_especificidad,
               "prioridad": por_prioridad}


def ordenar(conflicto, estrategia):
    """Ordena un conjunto de reglas aplicando la estrategia una y otra vez."""
    resto, orden = list(conflicto), []
    while resto:
        r = estrategia(resto)
        orden.append(r)
        resto.remove(r)
    return orden


# ---------------------------------------------------------------------------
# Encadenamiento hacia delante (guiado por los datos)
# ---------------------------------------------------------------------------

def adelante(reglas, hechos, estrategia=por_orden):
    """Dispara reglas hasta que el conjunto conflicto queda vacío.

    Devuelve:
      hechos  -> set con los hechos iniciales y los deducidos
      traza   -> lista de (ids del conjunto conflicto, regla disparada, hecho nuevo)
      origen  -> diccionario {hecho deducido: regla que lo produjo}
    """
    hechos = set(hechos)              # copia: no modificamos los del usuario
    disparadas, traza, origen = set(), [], {}
    while True:
        # 1. Equiparación (con refracción: una regla se dispara una sola vez)
        conflicto = [r for r in reglas
                     if set(r.premisas) <= hechos
                     and r.id not in disparadas]
        if not conflicto:
            return hechos, traza, origen
        # 2. Resolución de conflictos
        r = estrategia(conflicto)
        # 3. Ejecución
        disparadas.add(r.id)
        traza.append(([c.id for c in conflicto], r.id, r.conclusion))
        if r.conclusion not in hechos:
            hechos.add(r.conclusion)
            origen[r.conclusion] = r


# ---------------------------------------------------------------------------
# Encadenamiento hacia atrás (guiado por los objetivos)
# ---------------------------------------------------------------------------

def atras(objetivo, reglas, hechos, preguntar, pila=(),
          estrategia=por_orden, noes=None, origen=None):
    """¿Se puede demostrar objetivo? Añade a hechos lo que demuestra.

    - Si el objetivo está en hechos -> True.
    - Si ninguna regla lo concluye (premisa primitiva): preguntar(objetivo, pila).
    - Si no, prueba las reglas que lo concluyen en el orden que marca la
      estrategia; basta con que se demuestren todas las premisas de una.

    Parámetros opcionales:
      estrategia -> orden en que se prueban las reglas candidatas
      noes       -> set de hechos ya descartados (para no volver a preguntar)
      origen     -> diccionario que se rellena con {hecho: regla que lo demuestra}
    """
    if noes is None:
        noes = set()
    if objetivo in hechos:
        return True
    if objetivo in noes:
        return False
    candidatas = [r for r in reglas if r.conclusion == objetivo]
    if not candidatas:
        if preguntar(objetivo, pila):
            hechos.add(objetivo)
            return True
        noes.add(objetivo)
        return False
    for r in ordenar(candidatas, estrategia):
        if r.id in pila:                 # evita bucles en bases con ciclos
            continue
        if all(atras(p, reglas, hechos, preguntar, pila + (r.id,),
                     estrategia, noes, origen) for p in r.premisas):
            hechos.add(objetivo)
            if origen is not None:
                origen[objetivo] = r
            return True
    noes.add(objetivo)
    return False


# ---------------------------------------------------------------------------
# Interfaz de usuario
# ---------------------------------------------------------------------------

SI = {"s", "si", "sí", "y", "yes"}
NO = {"n", "no"}
PORQUE = {"porque", "por que", "por qué", "porqué", "?", "p"}


def es_si(valor):
    """Interpreta una respuesta de un archivo YAML: si/sí/True -> True."""
    if isinstance(valor, bool):
        return valor
    return str(valor).strip().lower() in SI | {"true"}


class Interrogador:
    """Objeto «preguntar» para atras(): pregunta por consola, responde a
    «porque», no repite preguntas y deduce los hechos incompatibles."""

    def __init__(self, reglas, preguntas, incompatibles=(),
                 entrada=input, salida=print):
        """Inicializa el estado, las entradas de usuario y las incompatibilidades."""
        self.reglas = reglas
        self.preguntas = preguntas
        self.incompatibles = [tuple(p) for p in incompatibles]
        self.entrada, self.salida = entrada, salida
        self.respuestas = {}              # hecho -> True/False
        self.orden = []                   # hechos preguntados, en orden

    def __call__(self, hecho, pila):
        """Obtiene o conserva la respuesta sí/no para un hecho primitivo."""
        if hecho in self.respuestas:
            return self.respuestas[hecho]
        # Si ya sabemos que un hecho incompatible es cierto, este es falso.
        for a, b in self.incompatibles:
            otro = b if hecho == a else a if hecho == b else None
            if otro and self.respuestas.get(otro) is True:
                self.salida(f"(Como «{otro}» es cierto, «{hecho}» no puede serlo.)")
                self.respuestas[hecho] = False
                return False
        texto = self.preguntas.get(hecho, f"¿Es cierto «{hecho}»?")
        while True:
            r = self.entrada(f"{texto} (s/n/porque) ").strip().lower()
            if r in PORQUE:
                self.salida(por_que(hecho, pila, self.reglas))
            elif r in SI:
                self.respuestas[hecho] = True
                self.orden.append(hecho)
                return True
            elif r in NO:
                self.respuestas[hecho] = False
                self.orden.append(hecho)
                return False
            else:
                self.salida("Responda s, n o porque.")


def preguntar_consola(hecho, pila, reglas=(), preguntas=None):
    """Pregunta «¿Es cierto «hecho»? (s/n/porque)» sin memoria entre llamadas.

    Para una sesión completa es mejor usar Interrogador.
    """
    return Interrogador(list(reglas), preguntas or {})(hecho, pila)
