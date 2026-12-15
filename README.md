# Sistema Experto + Control Difuso: Hyundai Tucson 2025

Trabajo final de la asignatura *Sistemas Expertos y Control Difuso*.

Dos partes sobre el mismo tema (coche):
1. **Sistema experto** de diagnóstico de testigos del cuadro (Hyundai Tucson 2025).
2. **Controlador difuso** de crucero adaptativo (distancia + velocidad relativa → aceleración).

---

## Instalación

```bash
cd sistema-experto
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

---

## Uso

La única puerta de entrada es `cli.py` con cuatro órdenes:

| Orden | Qué hace |
|-------|----------|
| `python cli.py diagnosticar` | Diagnóstico interactivo (encadenamiento hacia atrás, pregunta lo justo; escribe `porque` para saber por qué pregunta, y al final `cómo` para la explicación). |
| `python cli.py diagnosticar --modo adelante --hechos a,b` | Encadenamiento hacia delante desde hechos dados. |
| `python cli.py simular` | Simula el crucero adaptativo en 3 escenarios (frenazo, ondas, cut-in), seco y con lluvia, y compara 3 controladores (difuso, proporcional, todo-o-nada). Genera gráficas en `resultados/`. |
| `python cli.py validar` | Valida la base de conocimiento (reglas muertas, ciclos, incompatibles, avisos). |
| `python cli.py probar` | Pasa los 31 casos de prueba de `conocimiento/casos.yaml` con las 3 estrategias de resolución de conflictos. |

Ejemplos:

```bash
# Diagnóstico interactivo (hacia atrás)
python cli.py diagnosticar

# Diagnóstico desde hechos (hacia delante)
python cli.py diagnosticar --modo adelante --hechos testigo_aceite,nivel_aceite_bajo

# Solo un objetivo concreto
python cli.py diagnosticar --objetivo accion_repostar

# Simulación completa (genera 10 gráficas en resultados/)
python cli.py simular

# Solo escenario frenazo, con lluvia, sin gráficas
python cli.py simular --escenario frenazo --lluvia --sin-graficas

# Validar base
python cli.py validar

# Probar casos (detalle muestra los que pasan)
python cli.py probar --detalle
```

---

## Estructura del repositorio

```
sistema-experto/
├── conocimiento/
│   ├── reglas.yaml      # 36 reglas, 34 preguntas, 5 pares incompatibles
│   └── casos.yaml       # 31 casos de prueba
├── asistente/
│   ├── __init__.py
│   ├── motor.py         # Encadenamientos y estrategias (genérico)
│   ├── explicacion.py   # «por qué» y «cómo» (genérico)
│   ├── validador.py     # Validador de la base (genérico)
│   ├── pruebas.py       # Ejecutor de casos (genérico)
│   ├── difuso.py        # Controlador Mamdani (tema: crucero adaptativo)
│   ├── simulacion.py    # Modelo de seguimiento y métricas (genérico)
│   └── graficas.py      # Gráficas con matplotlib (genérico)
├── cli.py               # Línea de comandos (4 órdenes)
├── requirements.txt
├── .gitignore
├── docs/
│   ├── Dosier de reglas - Coche.pdf
│   └── Proyecto final Sistemas Expertos y Control Difuso.pdf
└── resultados/          # 10 gráficas generadas por simular
```

---

## Decisiones del grupo (donde el dosier no llegaba)

### Sistema experto (base de conocimiento)

- **Prioridades** (campo `prioridad` en cada regla) para que la estrategia *prioridad* elija la acción más urgente cuando varias reglas se cumplen a la vez:
  - 10 = parar ya / no conducir
  - 8 = parar y comprobar, o avería de seguridad
  - 6 = llevar a revisión lo antes posible
  - 4 = aviso de mantenimiento o precaución (repostar, descansar, helada)
  - 2 = diagnóstico intermedio o informativo

- **Incompatibles** (5 pares declarados en `reglas.yaml`): el mismo testigo no puede estar fijo y parpadeando a la vez; el freno de mano no puede estar puesto y quitado a la vez; el coche no puede ser gasolina y diésel a la vez; la correa no puede estar floja/rota y bien tensada a la vez.

- **M4c (correa floja/rota)**: el dosier no dice qué hacer tras ver la correa rota; decisión del grupo → `accion_llevar_a_taller_correa`.

- **M6b (sobrecalentamiento)**: el manual remite a un apartado no resumido en el dosier; decisión → `accion_no_seguir_conduciendo` basta.

- **M8 (MIL)**: el dosier solo habla de gasolina; en diésel no dice nada. Decisión → la regla exige `motor_gasolina`; en diésel no sale ninguna acción.

- **M9 (filtro combustible)**: solo diésel; la regla exige `motor_diesel`.

- **B0 (testigo freno + freno de mano puesto)**: es normal, no es avería. Conclusión informativa `testigo_freno_normal_por_freno_de_mano` (prioridad 2, en `informativos`).

- **B6 (ESC parpadeando)**: normal, no hay acción. Conclusión informativa `esc_actuando_normal` (en `informativos`).

### Control difuso (crucero adaptativo)

- **Entradas**: distancia en **segundos** (hueco temporal, criterio DGT) y velocidad relativa en km/h (delante − nuestra; negativa = nos acercamos).
- **Salida**: aceleración ordenada en m/s² (negativa = frenar).
- **Criterios DGT**: mínimo 2 s en seco; 3 s o más con lluvia/asfalto mojado.
- **Lluvia**: se modela escalando las etiquetas de distancia × 1.5 (factor `FACTOR_LLUVIA`). No es una tercera entrada.
- **Objetivo del crucero**: 2.4 s (0.4 s de margen sobre el mínimo DGT de 2 s).
- **Punto de verificación obligatorio**: a 2.5 s de hueco y misma velocidad (vrel = 0) → aceleración 0 m/s² (tolerancia ±0.05).
- **Universos**: distancia 0–6 s (seco) / 0–9 s (lluvia); vrel −20..+20 km/h; aceleración −3..+2 m/s².
- **16 reglas Mamdani** (4 × 4) cubriendo todas las combinaciones.
- **Comparación**: controlador difuso vs. proporcional (P de hueco + derivativa de vrel) vs. todo-o-nada.
- **Simulación**: modelo de seguimiento con retardo de actuador (τ = 0.3 s), límite de velocidad de crucero (110 km/h), 3 escenarios (frenazo, ondas, cut-in), 120 s, dt = 0.1 s.
- **Métricas**: hueco mínimo (s y m), colisión, tiempo bajo objetivo, velocidad media, |a| media, jerk RMS, saltos bruscos en la orden.

---

## Licencia

Trabajo académico sin licencia de redistribución.