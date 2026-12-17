"""Gráficas de la simulación y del controlador difuso (matplotlib, sin pantalla)."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

COLORES = {"Difuso": "tab:blue", "Proporcional": "tab:green", "Todo o nada": "tab:red"}


def _guardar(fig, ruta):
    """Ajusta una figura, la guarda en disco y libera sus recursos.

    Crea el directorio de destino cuando sea necesario y devuelve la ruta de
    la imagen generada.
    """
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    fig.tight_layout()
    fig.savefig(ruta, dpi=130)
    plt.close(fig)
    return ruta


def funciones_pertenencia(ctrl, ruta):
    """Genera una gráfica con las funciones de pertenencia de las tres variables.

    Representa distancia, velocidad relativa y aceleración en tres paneles
    verticales y guarda el resultado en ``ruta``.
    """
    fig, ejes = plt.subplots(3, 1, figsize=(8, 9))
    for ax, var, titulo, unidad in [(ejes[0], ctrl.dist, "Distancia con el coche de delante", "s"),
                                    (ejes[1], ctrl.vrel, "Velocidad relativa (delante − nuestra)", "km/h"),
                                    (ejes[2], ctrl.acel, "Aceleración ordenada", "m/s²")]:
        for nombre, term in var.terms.items():
            ax.plot(var.universe, term.mf, label=nombre.replace("_", " "))
        ax.set_title(titulo)
        ax.set_xlabel(unidad)
        ax.set_ylabel("pertenencia")
        ax.legend(loc="upper right", fontsize=8)
        ax.grid(alpha=0.3)
    return _guardar(fig, ruta)


def superficie(ctrl, ruta, punto=None):
    """Genera las superficies de control difuso en 2D y 3D.

    ``punto`` puede contener ``(distancia, velocidad_relativa, aceleracion)``
    para marcar una decisión concreta sobre la vista bidimensional.
    """
    ds = np.linspace(0, 6 * ctrl.factor, 49)
    vs = np.linspace(-20, 20, 41)
    z = np.array([[ctrl(d, v) for d in ds] for v in vs])
    fig = plt.figure(figsize=(13, 5.5))
    ax = fig.add_subplot(1, 2, 1)
    cs = ax.contourf(ds, vs, z, levels=20, cmap="RdYlGn")
    fig.colorbar(cs, ax=ax, label="aceleración (m/s²)")
    ax.set_xlabel("distancia (s)")
    ax.set_ylabel("velocidad relativa (km/h)")
    ax.set_title("Superficie de control (2D)")
    if punto:
        ax.plot(punto[0], punto[1], "ko", label=f"verificación: {punto[2]:.2f} m/s²")
        ax.legend()
    ax3 = fig.add_subplot(1, 2, 2, projection="3d")
    X, Y = np.meshgrid(ds, vs)
    ax3.plot_surface(X, Y, z, cmap="RdYlGn", linewidth=0)
    ax3.set_xlabel("distancia (s)")
    ax3.set_ylabel("v. relativa (km/h)")
    ax3.set_zlabel("aceleración (m/s²)")
    ax3.set_title("Superficie de control (3D)")
    return _guardar(fig, ruta)


def comparativa(historiales, escenario, ruta, objetivo_s=2.0, lluvia=False):
    """Compara varios controladores en velocidad, hueco y aceleración.

    ``historiales`` contiene un objeto de historial por nombre de controlador.
    El escenario y las condiciones de lluvia se incluyen en el título.
    """
    fig, ejes = plt.subplots(3, 1, figsize=(10, 10), sharex=True)
    primero = next(iter(historiales.values()))
    t = np.array(primero.t)
    ejes[0].plot(t, np.array(primero.v_lider) * 3.6, "k--", label="coche de delante")
    for nombre, h in historiales.items():
        ejes[0].plot(t, np.array(h.v_propia) * 3.6, color=COLORES.get(nombre), label=nombre)
        ejes[1].plot(t, h.hueco_s, color=COLORES.get(nombre), label=nombre)
        ejes[2].plot(t, h.acel, color=COLORES.get(nombre), label=nombre, lw=1)
    ejes[1].axhline(objetivo_s, color="gray", ls=":", label=f"mínimo DGT ({objetivo_s:g} s)")
    ejes[0].set_ylabel("velocidad (km/h)")
    ejes[1].set_ylabel("distancia (s)")
    ejes[2].set_ylabel("aceleración (m/s²)")
    ejes[2].set_xlabel("tiempo (s)")
    ejes[0].set_title(f"Crucero adaptativo · {escenario.descripcion}" + (" · con lluvia" if lluvia else ""))
    for ax in ejes:
        ax.legend(loc="best", fontsize=8)
        ax.grid(alpha=0.3)
    return _guardar(fig, ruta)
