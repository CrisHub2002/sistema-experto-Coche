"""Controlador difuso del crucero adaptativo (Mamdani, scikit-fuzzy).

Entradas : distancia con el coche de delante, en SEGUNDOS (hueco temporal), y
           velocidad relativa en km/h (la de delante menos la nuestra:
           negativa = nos acercamos).
Salida   : aceleración ordenada en m/s² (negativa = frenar).

Criterios de la DGT (dosier): al menos 2 s de distancia; 3 s o más con lluvia
o asfalto mojado. La lluvia se modela como un cambio de las etiquetas de la
distancia: todos los puntos de las funciones se multiplican por FACTOR_LLUVIA.
"""
import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl

TIEMPO_SEGURO_S = 2.0             # DGT: mínimo en seco
TIEMPO_OBJETIVO_S = 2.4           # hueco que busca el crucero: 0,4 s de margen sobre la DGT
FACTOR_LLUVIA = 1.5               # 2 s -> 3 s con lluvia
DIST_MAX_S = 6.0
VREL_MAX = 20.0
ACEL_MIN, ACEL_MAX = -3.0, 2.0

# Funciones de pertenencia en seco (se escalan con el factor de distancia).
# Distancia, en segundos: (tipo, puntos)
DISTANCIA = {
    "peligrosa": ("trap", [0, 0, 0.8, 1.4]),
    "corta":     ("tri",  [1.1, 1.8, 2.4]),
    "segura":    ("trap", [2.0, 2.4, 3.4, 4.0]),
    "larga":     ("trap", [3.4, 4.4, 6.0, 6.0]),
}
# Velocidad relativa, km/h (positiva = el de delante se aleja)
VELOCIDAD_REL = {
    "acercamos_rapido": ("trap", [-20, -20, -12, -6]),
    "acercamos":        ("tri",  [-10, -5, 0]),
    "igual":            ("tri",  [-3, 0, 3]),
    "se_aleja":         ("trap", [0, 4, 20, 20]),
}
# Aceleración ordenada, m/s²
ACELERACION = {
    "frenar_fuerte": ("trap", [-3.0, -3.0, -2.5, -1.5]),
    "frenar":        ("tri",  [-2.2, -1.2, -0.2]),
    "mantener":      ("tri",  [-0.5, 0.0, 0.5]),
    "acelerar":      ("trap", [0.2, 0.8, 2.0, 2.0]),
}

# Base de reglas: (distancia, velocidad relativa) -> aceleración. 4 x 4 = 16 reglas.
REGLAS = {
    ("peligrosa", "acercamos_rapido"): "frenar_fuerte",
    ("peligrosa", "acercamos"):        "frenar_fuerte",
    ("peligrosa", "igual"):            "frenar",
    ("peligrosa", "se_aleja"):         "mantener",
    ("corta", "acercamos_rapido"):     "frenar_fuerte",
    ("corta", "acercamos"):            "frenar",
    ("corta", "igual"):                "frenar",
    ("corta", "se_aleja"):             "mantener",
    ("segura", "acercamos_rapido"):    "frenar",
    ("segura", "acercamos"):           "mantener",
    ("segura", "igual"):               "mantener",
    ("segura", "se_aleja"):            "acelerar",
    ("larga", "acercamos_rapido"):     "mantener",
    ("larga", "acercamos"):            "mantener",
    ("larga", "igual"):                "acelerar",
    ("larga", "se_aleja"):             "acelerar",
}

# Punto de verificación obligatorio (decisión del grupo, ver README):
# a 2,5 s de hueco y a la misma velocidad hay que mantener (aceleración 0).
PUNTO_VERIFICACION = {"distancia": 2.5, "vrel": 0.0, "esperado": 0.0, "tolerancia": 0.05}


def _mf(universo, tipo, pts, factor=1.0):
    """Construye una función triangular o trapezoidal sobre un universo.

    Escala los puntos por ``factor`` antes de crear la membresía y utiliza
    una forma triangular únicamente cuando ``tipo`` es ``"tri"``.
    """
    pts = [p * factor for p in pts]
    return fuzz.trimf(universo, pts) if tipo == "tri" else fuzz.trapmf(universo, pts)


class ControladorDifuso:
    """Controlador Mamdani. Se usa como una función: controlador(dist_s, vrel_kmh)."""

    def __init__(self, factor_distancia=1.0):
        """Inicializa las variables difusas y el sistema Mamdani.

        ``factor_distancia`` multiplica el universo y las etiquetas de distancia
        para representar condiciones de lluvia o asfalto mojado.
        """
        f = factor_distancia
        self.factor = f
        self.dist = ctrl.Antecedent(np.arange(0, DIST_MAX_S * f + 1e-9, 0.05), "distancia")
        self.vrel = ctrl.Antecedent(np.arange(-VREL_MAX, VREL_MAX + 1e-9, 0.5), "vrel")
        self.acel = ctrl.Consequent(np.arange(ACEL_MIN, ACEL_MAX + 1e-9, 0.01), "aceleracion")
        for nombre, (t, p) in DISTANCIA.items():
            self.dist[nombre] = _mf(self.dist.universe, t, p, f)
        for nombre, (t, p) in VELOCIDAD_REL.items():
            self.vrel[nombre] = _mf(self.vrel.universe, t, p)
        for nombre, (t, p) in ACELERACION.items():
            self.acel[nombre] = _mf(self.acel.universe, t, p)
        reglas = [ctrl.Rule(self.dist[d] & self.vrel[v], self.acel[a])
                  for (d, v), a in REGLAS.items()]
        self.sistema = ctrl.ControlSystem(reglas)
        self.sim = ctrl.ControlSystemSimulation(self.sistema)

    def __call__(self, dist_s, vrel_kmh):
        """Calcula la aceleración difusa para un hueco y una velocidad relativa.

        Recorta las entradas a sus rangos válidos, ejecuta el sistema Mamdani
        y devuelve la aceleración defuzzificada en m/s².
        """
        self.sim.input["distancia"] = float(np.clip(dist_s, 0, DIST_MAX_S * self.factor))
        self.sim.input["vrel"] = float(np.clip(vrel_kmh, -VREL_MAX, VREL_MAX))
        self.sim.compute()
        return float(self.sim.output["aceleracion"])

    def reglas_activas(self, dist_s, vrel_kmh):
        """Devuelve las reglas activas y su fuerza mínima de disparo.

        Cada elemento contiene distancia, velocidad relativa, etiqueta de
        salida y fuerza del antecedente en el punto consultado.
        """
        activas = []
        for (d, v), a in REGLAS.items():
            mu_d = fuzz.interp_membership(self.dist.universe, self.dist[d].mf, dist_s)
            mu_v = fuzz.interp_membership(self.vrel.universe, self.vrel[v].mf, vrel_kmh)
            fuerza = min(mu_d, mu_v)
            if fuerza > 1e-9:
                activas.append((d, v, a, float(fuerza)))
        return activas


# ---------------------------------------------------------------------------
# Controladores de comparación (misma interfaz: (dist_s, vrel_kmh) -> m/s²)
# ---------------------------------------------------------------------------

def crear_controlador_p(t_objetivo=TIEMPO_OBJETIVO_S, kd=0.8, kv=0.6):
    """Controlador proporcional de hueco temporal constante:
    a = kd·(hueco − objetivo) + kv·vrel, saturado a los límites del coche."""
    def controlador(dist_s, vrel_kmh):
        """Calcula una orden proporcional y la limita a los valores admisibles."""
        a = kd * (dist_s - t_objetivo) + kv * (vrel_kmh / 3.6)
        return float(np.clip(a, ACEL_MIN, ACEL_MAX))
    return controlador


def crear_todo_o_nada(t_objetivo=TIEMPO_OBJETIVO_S, freno=-2.0, acel=1.0):
    """Todo o nada: frena fuerte si el hueco es menor que el objetivo y acelera si no."""
    def controlador(dist_s, vrel_kmh):
        """Frena o acelera según si el hueco actual está por debajo del objetivo."""
        return freno if dist_s < t_objetivo else acel
    return controlador
