"""Modelo del seguimiento de un coche y métricas. No depende del controlador:
recibe cualquier función (dist_s, vrel_kmh) -> aceleración (m/s²)."""
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

DT = 0.1                   # s
DURACION = 120.0           # s
V_CRUCERO_KMH = 110.0      # velocidad fijada por el conductor
HUECO_INICIAL_S = 2.5
V_INICIAL_KMH = 100.0
TAU_ACTUADOR = 0.3         # s, retardo de primer orden de freno/motor
ACEL_MIN, ACEL_MAX = -3.0, 2.0
K_CRUCERO = 0.5            # ganancia que limita la aceleración al llegar a V_CRUCERO
DIST_MAX_S = 6.0


@dataclass
class Escenario:
    nombre: str
    descripcion: str
    lider: Callable[[float], float]            # t (s) -> velocidad del de delante (km/h)
    cut_in: tuple | None = None                # (t, hueco_s): un coche se mete delante


def _frenazo(t):
    """100 km/h; frena a 2,5 m/s² hasta 50 km/h; se mantiene; vuelve a 100."""
    if t < 30:
        return 100.0
    if t < 30 + (50 / 3.6) / 2.5:                       # frenando
        return 100.0 - 2.5 * 3.6 * (t - 30)
    if t < 70:
        return 50.0
    return min(100.0, 50.0 + 1.0 * 3.6 * (t - 70))


def _ondas(t):
    """Tráfico con ondas: la velocidad oscila entre 60 y 100 km/h cada 40 s."""
    return 80.0 + 20.0 * np.sin(2 * np.pi * t / 40.0)


def _cut_in(t):
    """100 km/h y, tras la incorporación en t = 40 s, 85 km/h."""
    return 100.0 if t < 40 else 85.0


ESCENARIOS = {
    "frenazo": Escenario("frenazo", "El coche de delante frena de 100 a 50 km/h y luego recupera",
                         _frenazo),
    "ondas": Escenario("ondas", "Tráfico con ondas: delante oscila entre 60 y 100 km/h", _ondas),
    "cut_in": Escenario("cut_in", "Un coche se mete delante a 1 s de hueco, más lento",
                        _cut_in, cut_in=(40.0, 1.0)),
}


@dataclass
class Historial:
    t: list = field(default_factory=list)
    v_lider: list = field(default_factory=list)     # m/s
    v_propia: list = field(default_factory=list)    # m/s
    hueco_m: list = field(default_factory=list)
    hueco_s: list = field(default_factory=list)
    acel: list = field(default_factory=list)        # aceleración aplicada
    orden: list = field(default_factory=list)       # aceleración pedida


def simular(controlador, escenario, factor_distancia=1.0, dt=DT, duracion=DURACION):
    """Simula el seguimiento. Devuelve un Historial.

    El controlador devuelve la aceleración pedida. El modelo la limita a
    [-3, 2] m/s², la reduce al acercarse a la velocidad de crucero y la pasa por
    un retardo de primer orden (el actuador no responde al instante).
    factor_distancia: 1.0 en seco, 1.5 con lluvia (solo cambia el tope del hueco).
    """
    v_set = V_CRUCERO_KMH / 3.6
    v_own = V_INICIAL_KMH / 3.6
    v_lider = escenario.lider(0.0) / 3.6
    x_own = 0.0
    x_lider = HUECO_INICIAL_S * factor_distancia * v_own
    a_real, h = 0.0, Historial()
    cut_hecho = False
    for k in range(int(round(duracion / dt))):
        t = k * dt
        v_lider = escenario.lider(t) / 3.6
        if escenario.cut_in and not cut_hecho and t >= escenario.cut_in[0]:
            x_lider = x_own + escenario.cut_in[1] * v_own      # se mete a ese hueco
            cut_hecho = True
        hueco_m = x_lider - x_own
        hueco_s = min(hueco_m / max(v_own, 0.5), DIST_MAX_S * factor_distancia)
        pedida = controlador(hueco_s, (v_lider - v_own) * 3.6)
        pedida = min(pedida, K_CRUCERO * (v_set - v_own))      # no pasar de la velocidad fijada
        pedida = float(np.clip(pedida, ACEL_MIN, ACEL_MAX))
        h.t.append(t); h.v_lider.append(v_lider); h.v_propia.append(v_own)
        h.hueco_m.append(hueco_m); h.hueco_s.append(hueco_s)
        h.acel.append(a_real); h.orden.append(pedida)
        a_real += dt / TAU_ACTUADOR * (pedida - a_real)
        v_own = max(0.0, v_own + a_real * dt)
        x_own += v_own * dt
        x_lider += v_lider * dt
    return h


def metricas(h, t_objetivo=2.0):
    """Métricas de un historial (el hueco en segundos usa el hueco real, sin tope)."""
    v = np.array(h.v_propia)
    hueco_m = np.array(h.hueco_m)
    hueco_s_real = hueco_m / np.maximum(v, 0.5)
    a = np.array(h.acel)
    pedida = np.array(h.orden)
    dt = h.t[1] - h.t[0]
    jerk = np.diff(a) / dt
    return {
        "hueco_min_s": float(hueco_s_real.min()),
        "hueco_min_m": float(hueco_m.min()),
        "colision": bool((hueco_m <= 0).any()),
        "t_bajo_objetivo_s": float((hueco_s_real < t_objetivo).sum() * dt),
        "v_media_kmh": float(v.mean() * 3.6),
        "acel_media_abs": float(np.abs(a).mean()),
        "jerk_rms": float(np.sqrt((jerk ** 2).mean())),
        "saltos_bruscos": int((np.abs(np.diff(pedida)) > 0.5).sum()),
    }
