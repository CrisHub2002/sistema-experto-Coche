#!/usr/bin/env python3
"""Línea de comandos: diagnosticar · simular · validar · probar.

Es la única puerta de entrada al programa.
"""
import argparse
import os
import sys

import yaml

from asistente.motor import ESTRATEGIAS, Interrogador, adelante, atras, cargar_base

# Las rutas absolutas permiten ejecutar este script desde cualquier directorio.
RAIZ = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(RAIZ, "conocimiento", "reglas.yaml")
CASOS = os.path.join(RAIZ, "conocimiento", "casos.yaml")


# ---------------------------------------------------------------------------
# diagnosticar
# ---------------------------------------------------------------------------

def _objetivos(base):
    """Acciones de la base (conclusiones con el prefijo del YAML), de la más
    urgente a la menos."""
    # El prefijo distingue las conclusiones accionables de diagnósticos
    # intermedios como «bateria_baja» o «alternador_defectuoso».
    prefijo = base["meta"].get("prefijo_accion", "")
    prioridad = {}
    for r in base["reglas"]:
        if r.conclusion.startswith(prefijo):
            # Si varias reglas concluyen la misma acción, se conserva su
            # prioridad máxima para que el motor la trate como un objetivo único.
            prioridad[r.conclusion] = max(prioridad.get(r.conclusion, -1), r.prioridad)
    return sorted(prioridad, key=lambda a: -prioridad[a])


def _resumen(base, hechos, origen, estrategia):
    """Muestra las acciones y diagnósticos concluidos y devuelve su orden.

    Las acciones se presentan primero y ordenadas por prioridad; los
    diagnósticos intermedios se añaden después solo con fines explicativos.
    """
    meta = base["meta"]
    prefijo = meta.get("prefijo_accion", "")
    urgencias = meta.get("urgencias", {})
    # Solo se muestran como acciones los hechos que pertenecen a la cadena
    # actual y empiezan por el prefijo configurado en el YAML.
    acciones = [h for h in hechos if h in origen and h.startswith(prefijo)]
    acciones.sort(key=lambda a: -origen[a].prioridad)
    # Los demás hechos concluidos son diagnósticos intermedios útiles para
    # explicar el razonamiento, pero no representan una reparación directa.
    diag = [h for h in hechos if h in origen and not h.startswith(prefijo)]
    print("\n=== RESULTADO ===")
    if not acciones:
        print("No se ha concluido ninguna acción.")
    else:
        for i, a in enumerate(acciones, 1):
            etiqueta = urgencias.get(origen[a].prioridad, "")
            print(f"{i}. [{etiqueta}] {a}   (regla {origen[a].id}, prioridad {origen[a].prioridad})")
        print(f"\nAcción principal (estrategia «{estrategia}»): {acciones[0]}")
    if diag:
        print("Diagnósticos intermedios: " + ", ".join(sorted(diag)))
    return acciones + sorted(diag)


def _preguntar_como(conclusiones, origen, inicial):
    """Permite consultar la explicación de una conclusión en modo interactivo.

    El usuario introduce el número mostrado en la lista o pulsa Enter para
    finalizar la consulta sin que se lance ninguna explicación adicional.
    """
    # Esta importación local evita cargar el módulo de explicación cuando el
    # usuario solo desea validar, probar o simular.
    from asistente.explicacion import como
    if not conclusiones:
        return
    print("\n¿Cómo lo he concluido? Escriba el número de una conclusión, o Enter para terminar.")
    for i, c in enumerate(conclusiones, 1):
        print(f"  {i}. {c}")
    while True:
        r = input("cómo> ").strip()
        if not r:
            return
        if r.isdigit() and 1 <= int(r) <= len(conclusiones):
            print(como(conclusiones[int(r) - 1], origen, inicial))
        else:
            print("Número no válido.")


def cmd_diagnosticar(args):
    """Ejecuta el diagnóstico hacia atrás o hacia adelante según los argumentos.

    Valida los hechos iniciales, selecciona los objetivos y muestra la
    explicación final junto con el número de preguntas realizadas.
    """
    # Primero se carga toda la información necesaria: reglas, preguntas,
    # incompatibilidades y metadatos de presentación.
    base = cargar_base(args.base)
    reglas = base["reglas"]
    estrategia = ESTRATEGIAS[args.estrategia]
    meta = base["meta"]
    print(f"Sistema experto · {meta.get('modelo', '')}")
    if meta.get("aviso"):
        print("AVISO: " + meta["aviso"])
    # Normaliza la lista separada por comas y rechaza nombres que no existen
    # como conclusión ni como pregunta antes de ejecutar el motor.
    iniciales = {h.strip() for h in (args.hechos or "").split(",") if h.strip()}
    conocidos = {r.conclusion for r in reglas} | set(base["preguntas"])
    for h in iniciales:
        if h not in conocidos:
            print(f"Error: «{h}» no existe en la base de conocimiento.")
            return 2

    if args.modo == "adelante":
        if not iniciales:
            print("El modo adelante necesita los hechos conocidos: --hechos a,b,c")
            return 2
        hechos, traza, origen = adelante(reglas, iniciales, estrategia)
        print("\nReglas disparadas (en orden):")
        for conflicto, rid, nuevo in traza:
            # La traza conserva el conjunto conflicto elegido para cada disparo:
            # ayuda a comprobar qué reglas competían en ese momento.
            print(f"  {rid}: conclusión «{nuevo}"
                  f"»   (conjunto conflicto: {', '.join(conflicto)})")
        concl = _resumen(base, hechos, origen, args.estrategia)
        _preguntar_como(concl, origen, "dato inicial")
        return 0

    # Sin objetivo explícito se prueba cada acción de la base. Con uno, el motor
    # se limita a demostrar esa conclusión y valida su existencia previamente.
    if args.objetivo:
        if args.objetivo not in {r.conclusion for r in reglas}:
            print(f"Error: ninguna regla concluye «{args.objetivo}».")
            return 2
        objetivos = [args.objetivo]
    else:
        objetivos = _objetivos(base)
    print("Conteste con s, n o «porque» (para saber por qué se lo pregunto).\n")
    preguntar = Interrogador(reglas, base["preguntas"], base["incompatibles"])
    hechos, noes, origen = set(iniciales), set(), {}
    for objetivo in objetivos:
        atras(objetivo, reglas, hechos, preguntar,
              estrategia=estrategia, noes=noes, origen=origen)
    concl = _resumen(base, hechos, origen, args.estrategia)
    print(f"\n(He hecho {len(preguntar.orden)} preguntas.)")
    _preguntar_como(concl, origen, "respuesta del usuario")
    return 0


# ---------------------------------------------------------------------------
# validar
# ---------------------------------------------------------------------------

def cmd_validar(args):
    """Carga la base configurada y informa de sus errores y avisos.

    Devuelve un código distinto de cero si la validación encuentra algún
    problema con nivel ERROR.
    """
    from asistente.validador import validar
    base = cargar_base(args.base)
    problemas = validar(base)
    for nivel, msg in problemas:
        print(f"[{nivel}] {msg}")
    # El código de salida distingue errores estructurales de simples avisos:
    # los avisos dejan pasar la ejecución, los errores la marcan como fallida.
    errores = sum(1 for n, _ in problemas if n == "ERROR")
    print(f"\n{len(base['reglas'])} reglas, {len(base['preguntas'])} preguntas, "
          f"{len(base['incompatibles'])} pares incompatibles: "
          f"{errores} errores, {len(problemas) - errores} avisos.")
    return 1 if errores else 0


# ---------------------------------------------------------------------------
# probar
# ---------------------------------------------------------------------------

def cmd_probar(args):
    """Ejecuta los casos de prueba con una o todas las estrategias disponibles.

    Imprime los fallos encontrados y, opcionalmente, también los casos
    satisfactorios; devuelve un código distinto de cero si falla algún caso.
    """
    from asistente.pruebas import ejecutar_casos
    base = cargar_base(args.base)
    with open(args.casos, encoding="utf-8") as f:
        casos = yaml.safe_load(f)["casos"]
    # «todas» ejecuta cada estrategia; en los demás casos solo se usa la elegida.
    nombres = list(ESTRATEGIAS) if args.estrategia == "todas" else [args.estrategia]
    resultado = ejecutar_casos(casos, base, nombres)
    fallan = set()
    for nombre, por_caso in resultado.items():
        print(f"--- estrategia: {nombre} ---")
        for c in casos:
            fallos = por_caso[c["id"]]
            if fallos:
                fallan.add(c["id"])
                print(f"FALLA {c['id']}: {c['descripcion']}")
                for f_ in fallos:
                    print(f"      · {f_}")
            elif args.detalle:
                print(f"ok    {c['id']}: {c['descripcion']}")
    total = len(casos)
    print(f"\n{total - len(fallan)}/{total} casos pasan con todas las estrategias probadas."
          + (f" Fallan: {', '.join(sorted(fallan))}" if fallan else ""))
    return 1 if fallan else 0


# ---------------------------------------------------------------------------
# simular
# ---------------------------------------------------------------------------

def cmd_simular(args):
    """Compara los controladores en los escenarios seleccionados.

    Puede simular condiciones de lluvia y generar gráficas de resultados y
    funciones difusas en la carpeta indicada por los argumentos.
    """
    from asistente import difuso, graficas, simulacion
    lluvia = args.lluvia
    # El factor de lluvia modifica el tiempo objetivo y los controladores; no
    # cambia únicamente la etiqueta mostrada al final de la simulación.
    f = difuso.FACTOR_LLUVIA if lluvia else 1.0
    umbral = difuso.TIEMPO_SEGURO_S * f
    difuso_ = difuso.ControladorDifuso(f)
    controladores = {
        "Difuso": difuso_,
        "Proporcional": difuso.crear_controlador_p(difuso.TIEMPO_OBJETIVO_S * f),
        "Todo o nada": difuso.crear_todo_o_nada(difuso.TIEMPO_OBJETIVO_S * f),
    }
    # «todos» amplía la comparación a los escenarios definidos por el módulo;
    # así se evita duplicar aquí la selección de frenazo, ondas y cut-in.
    escenarios = (list(simulacion.ESCENARIOS.values()) if args.escenario == "todos"
                  else [simulacion.ESCENARIOS[args.escenario]])
    pv = difuso.PUNTO_VERIFICACION
    if not lluvia:
        valor = difuso_(pv["distancia"], pv["vrel"])
        ok = abs(valor - pv["esperado"]) <= pv["tolerancia"]
        print(f"Punto de verificación ({pv['distancia']} s, {pv['vrel']} km/h) -> "
              f"{valor:.3f} m/s² (esperado {pv['esperado']}): {'OK' if ok else 'FALLA'}")
    print(f"Condiciones: {'lluvia (mínimo 3 s)' if lluvia else 'asfalto seco (mínimo 2 s)'}\n")
    cab = (f"{'Controlador':<14}{'hueco mín':>10}{'colisión':>10}{'t<' + format(umbral, 'g') + 's':>9}"
           f"{'v media':>9}{'|a| med':>9}{'jerk rms':>10}{'saltos':>8}")
    for esc in escenarios:
        print(f"Escenario «{esc.nombre}»: {esc.descripcion}")
        print(cab)
        historiales = {}
        for nombre, ctrl in controladores.items():
            h = simulacion.simular(ctrl, esc, f)
            historiales[nombre] = h
            m = simulacion.metricas(h, umbral)
            print(f"{nombre:<14}{m['hueco_min_s']:>9.2f}s{('SÍ' if m['colision'] else 'no'):>10}"
                  f"{m['t_bajo_objetivo_s']:>8.1f}s{m['v_media_kmh']:>8.1f}"
                  f"{m['acel_media_abs']:>9.2f}{m['jerk_rms']:>10.2f}{m['saltos_bruscos']:>8d}")
        print()
        if not args.sin_graficas:
            sufijo = "_lluvia" if lluvia else ""
            ruta = os.path.join(args.salida, f"comparativa_{esc.nombre}{sufijo}.png")
            graficas.comparativa(historiales, esc, ruta, umbral, lluvia)
            print(f"  gráfica: {ruta}\n")
    if not args.sin_graficas:
        sufijo = "_lluvia" if lluvia else ""
        p1 = graficas.funciones_pertenencia(difuso_, os.path.join(args.salida, f"funciones_pertenencia{sufijo}.png"))
        p2 = graficas.superficie(difuso_, os.path.join(args.salida, f"superficie_control{sufijo}.png"),
                                 None if lluvia else (pv["distancia"], pv["vrel"], difuso_(pv["distancia"], pv["vrel"])))
        print(f"gráficas: {p1}\n          {p2}")
    return 0


# ---------------------------------------------------------------------------

def construir_parser():
    """Construye el analizador de argumentos y registra todas las subórdenes.

    Cada subcomando se conecta a su función de ejecución y define sus propias
    opciones, valores por defecto y mensajes de ayuda.
    """
    p = argparse.ArgumentParser(prog="cli.py", description="Sistema experto y control difuso (coche)")
    # Los subparsers convierten cada orden en una función cmd_* y hacen
    # obligatoria la elección de una operación al ejecutar el programa.
    sub = p.add_subparsers(dest="orden", required=True)

    d = sub.add_parser("diagnosticar", help="diagnóstico interactivo de testigos del cuadro")
    d.add_argument("--modo", choices=["atras", "adelante"], default="atras",
                   help="atras: pregunta solo lo necesario (por defecto); adelante: parte de --hechos")
    d.add_argument("--objetivo", help="conclusión concreta que se quiere demostrar")
    d.add_argument("--hechos", help="hechos ya conocidos, separados por comas")
    d.add_argument("--estrategia", choices=list(ESTRATEGIAS), default="prioridad")
    d.add_argument("--base", default=BASE)
    d.set_defaults(func=cmd_diagnosticar)

    s = sub.add_parser("simular", help="simula el crucero adaptativo y compara controladores")
    s.add_argument("--escenario", choices=["frenazo", "ondas", "cut_in", "todos"], default="todos")
    s.add_argument("--lluvia", action="store_true", help="asfalto mojado: mínimo 3 s")
    s.add_argument("--salida", default=os.path.join(RAIZ, "resultados"), help="carpeta de las gráficas")
    s.add_argument("--sin-graficas", action="store_true")
    s.set_defaults(func=cmd_simular)

    v = sub.add_parser("validar", help="revisa la base de conocimiento")
    v.add_argument("--base", default=BASE)
    v.set_defaults(func=cmd_validar)

    t = sub.add_parser("probar", help="pasa todos los casos de casos.yaml")
    t.add_argument("--estrategia", choices=list(ESTRATEGIAS) + ["todas"], default="todas")
    t.add_argument("--base", default=BASE)
    t.add_argument("--casos", default=CASOS)
    t.add_argument("--detalle", action="store_true", help="muestra también los casos que pasan")
    t.set_defaults(func=cmd_probar)
    return p


def main(argv=None):
    """Interpreta los argumentos recibidos y ejecuta la suborden solicitada.

    Cuando se llama sin argumentos explícitos, utiliza los proporcionados por
    el proceso; el resultado devuelto se usa como código de salida de CLI.
    """
    args = construir_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
