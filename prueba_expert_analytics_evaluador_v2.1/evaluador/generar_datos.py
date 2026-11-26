#!/usr/bin/env python3
"""Generador del caso Expert Analytics v2.1 · Estrategia de admisión. SOLO PARA EVALUADORES.

Datos totalmente sintéticos. No proceden de clientes ni representan la cartera
de ninguna entidad. No entregar este generador a los candidatos.

Uso: python generar_datos.py [--seed 20261126] [--output-dir RUTA]
Dependencias: numpy, pandas.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------- Parámetros de diseño ----------------
N_SOLICITUDES = 60_000
FECHA_EXTRACCION = "2026-06-30"
CORTE_VIGENTE = 560           # se aprueba con score >= corte
DTI_MAXIMO = 0.45             # regla dura
PILOTO_SCORE_MIN = 520        # piloto web: 520-559, ene-jun 2025, 50 % test
MES_INICIO_DETERIORO = 12     # índice de mes (0 = 2024-01): enero de 2025
MULT_ODDS_BROKER = 1.75       # riesgo real del broker respecto al modelo desde esa fecha
TRAMOS_SCORE = [300, 520, 560, 580, 600, 620, 640, 660, 680, 720, 851]
N_DUPLICADOS_EXACTOS = 24
N_CLAVES_EN_CONFLICTO = 6
N_HUERFANOS = 5
N_FLAG_INCOHERENTE = 10
N_FECHAS_ERRONEAS = 7

ECONOMIA = {
    "lgd": 0.65,
    "coste_fondos_anual": 0.03,
    "coste_operativo_eur": 150,
    "vida_media_sobre_plazo": 0.55,
    "tasa_formalizacion_supuesta": 0.72,
}
POLITICAS = [
    {"politica": "A", "descripcion": "Vigente: corte 560 en todos los segmentos.",
     "corte_por_defecto": 560, "excepciones": []},
    {"politica": "B", "descripcion": "Corte 600 en broker; 560 en el resto.",
     "corte_por_defecto": 560, "excepciones": [{"canal": "broker", "corte": 600}]},
    {"politica": "C", "descripcion": "Corte 520 en web para préstamo personal y auto; 560 en el resto.",
     "corte_por_defecto": 560, "excepciones": [
         {"canal": "web", "producto": "prestamo_personal", "corte": 520},
         {"canal": "web", "producto": "auto", "corte": 520}]},
    {"politica": "D", "descripcion": "B y C combinadas.",
     "corte_por_defecto": 560, "excepciones": [
         {"canal": "broker", "corte": 600},
         {"canal": "web", "producto": "prestamo_personal", "corte": 520},
         {"canal": "web", "producto": "auto", "corte": 520}]},
]


def generate(seed: int, output_dir: Path) -> dict:
    rng = np.random.default_rng(seed)
    n = N_SOLICITUDES
    meses = pd.period_range("2024-01", "2025-12", freq="M")
    estacionalidad = {1: 1.00, 2: 0.95, 3: 1.05, 4: 1.05, 5: 1.10, 6: 1.05,
                      7: 1.00, 8: 0.75, 9: 1.00, 10: 1.05, 11: 1.10, 12: 0.90}
    peso_mes = np.array([estacionalidad[m.month] * (1.0 if i < 12 else 1.10) for i, m in enumerate(meses)])
    mes = rng.choice(len(meses), size=n, p=peso_mes / peso_mes.sum())
    fecha = pd.to_datetime(meses[mes].astype(str)) + pd.to_timedelta(rng.integers(0, 20, n), unit="D")

    tarde = mes >= MES_INICIO_DETERIORO
    p_broker = np.where(tarde, 0.15 + 0.02 * (mes - MES_INICIO_DETERIORO + 1), 0.15).clip(max=0.33)
    u = rng.random(n)
    canal = np.where(u < p_broker, "broker", np.where(u < p_broker + 0.45, "web", "punto_venta"))
    producto = rng.choice(["prestamo_personal", "auto", "revolving"], size=n, p=[0.5, 0.3, 0.2])

    edad = rng.normal(41, 11, n).clip(19, 75).round().astype(int)
    ingresos = np.exp(rng.normal(7.55, 0.38, n)).round(-1)
    antig = rng.gamma(2.0, 3.5, n).clip(0, 40).round(1)
    importe = np.select(
        [producto == "prestamo_personal", producto == "auto"],
        [np.exp(rng.normal(8.9, 0.5, n)), np.exp(rng.normal(9.6, 0.35, n))],
        default=np.exp(rng.normal(7.6, 0.4, n)),
    ).round(-2).clip(500, 60000)
    plazo = np.select(
        [producto == "prestamo_personal", producto == "auto"],
        [rng.choice([24, 36, 48, 60, 72], n), rng.choice([48, 60, 72, 84, 96], n)],
        default=rng.choice([12, 18, 24, 36], n),
    )

    # Riesgo latente -> score (mayor = menos riesgo) y PD a 12 meses del modelo.
    z = (
        -0.035 * (edad - 41) - 0.9 * (np.log(ingresos) - 7.55) - 0.06 * (antig - 7)
        + np.where(canal == "broker", 0.35, np.where(canal == "web", 0.10, 0.0))
        + np.where(producto == "revolving", 0.30, np.where(producto == "auto", -0.25, 0.0))
        + rng.normal(0, 1.0, n)
    )
    score = (620 - 55 * z + rng.normal(0, 12, n)).round().clip(300, 850).astype(int)
    pd_modelo = 1 / (1 + np.exp(-(-3.05 - (score - 620) / 48.0)))

    tin_base = np.select([producto == "prestamo_personal", producto == "auto"], [0.085, 0.062], default=0.195)
    tin = (tin_base + 0.2 * (pd_modelo - 0.05) + rng.normal(0, 0.004, n)).clip(0.04, 0.24).round(4)
    r = tin / 12
    cuota = importe * r / (1 - (1 + r) ** (-plazo))
    dti = (cuota / ingresos + rng.gamma(2.0, 0.07, n)).round(3)

    # Política vigente y piloto aleatorizado.
    ventana_piloto = (mes >= 12) & (mes <= 17)
    elegible = ventana_piloto & (canal == "web") & (score >= PILOTO_SCORE_MIN) & (score < CORTE_VIGENTE) & (dti <= DTI_MAXIMO)
    grupo = np.where(elegible, np.where(rng.random(n) < 0.5, "test", "control"), "")
    aprobada = ((score >= CORTE_VIGENTE) & (dti <= DTI_MAXIMO)) | (grupo == "test")
    motivo = np.where(aprobada, "", np.where(dti > DTI_MAXIMO, "regla_dti", "score"))
    formalizada = aprobada & (rng.random(n) < (0.72 - 1.2 * (tin - tin_base)).clip(0.3, 0.9))
    fecha_form = fecha + pd.to_timedelta(rng.integers(1, 8, n), unit="D")
    importe_form = np.round(importe * rng.uniform(0.90, 1.00, n), 2)

    # Comportamiento real: el modelo infraestima el broker desde enero de 2025
    # y, en menor medida, los DTI altos. Privado del generador.
    mult = np.where((canal == "broker") & tarde, MULT_ODDS_BROKER, 1.0) * np.where(dti > 0.35, 1.15, 1.0)
    odds = pd_modelo / (1 - pd_modelo) * mult
    pd_real12 = odds / (1 + odds)
    w12 = np.array([0, 0, 0.04, 0.08, 0.11, 0.13, 0.14, 0.13, 0.12, 0.10, 0.08, 0.07])
    w12 = w12 / w12.sum()
    u = rng.random(n)
    mob_def = np.full(n, np.nan)
    d12 = u < pd_real12
    mob_def[d12] = rng.choice(np.arange(1, 13), size=int(d12.sum()), p=w12)
    d24 = (~d12) & (u < pd_real12 * 1.55)
    mob_def[d24] = rng.integers(13, 25, size=int(d24.sum()))

    extraccion = pd.Timestamp(FECHA_EXTRACCION)
    mob_obs = np.asarray((extraccion.year - fecha_form.year) * 12 + (extraccion.month - fecha_form.month))
    mob_primer_impago = np.where(mob_def <= mob_obs, mob_def, np.nan)
    default_12m = np.where(mob_obs >= 12, (mob_def <= 12).astype(float), np.nan)

    ids = np.array([f"S{i:06d}" for i in range(1, n + 1)])
    solicitudes = pd.DataFrame({
        "solicitud_id": ids,
        "fecha_solicitud": fecha.strftime("%Y-%m-%d"),
        "canal": canal,
        "producto": producto,
        "importe_solicitado_eur": importe.astype(int),
        "plazo_meses": plazo,
        "tin": tin,
        "edad": edad,
        "ingresos_mensuales_eur": ingresos.astype(int),
        "antiguedad_laboral_anios": antig,
        "dti": dti,
        "score": score,
        "pd_modelo": pd_modelo.round(4),
        "decision": np.where(aprobada, "aprobada", "rechazada"),
        "motivo_rechazo": motivo,
        "grupo_piloto": grupo,
        "formalizada": formalizada.astype(int),
    })
    f = formalizada
    resultados_limpios = pd.DataFrame({
        "solicitud_id": ids[f],
        "fecha_formalizacion": fecha_form[f].strftime("%Y-%m-%d"),
        "importe_formalizado_eur": importe_form[f],
        "meses_observados": mob_obs[f],
        "mob_primer_impago_90": pd.array(mob_primer_impago[f], dtype="Float64").astype("Int64"),
        "default_12m": pd.array(default_12m[f], dtype="Float64").astype("Int64"),
    })

    # Incidencias de extracción deliberadas, sobre grupos disjuntos.
    n_inc = N_DUPLICADOS_EXACTOS + N_CLAVES_EN_CONFLICTO + N_HUERFANOS + N_FLAG_INCOHERENTE
    recientes = np.flatnonzero(pd.to_datetime(resultados_limpios["fecha_formalizacion"]) >= "2025-03-01")
    idx_fechas = rng.choice(recientes, N_FECHAS_ERRONEAS, replace=False)
    resto = np.setdiff1d(np.arange(len(resultados_limpios)), idx_fechas)
    elegidos = rng.choice(resto, n_inc, replace=False)
    idx_dup, idx_conf, idx_huer, idx_flag = np.split(
        elegidos, np.cumsum([N_DUPLICADOS_EXACTOS, N_CLAVES_EN_CONFLICTO, N_HUERFANOS]))
    base = resultados_limpios.copy()
    fechas = pd.to_datetime(base.loc[idx_fechas, "fecha_formalizacion"]) - pd.DateOffset(years=1)
    base.loc[idx_fechas, "fecha_formalizacion"] = fechas.dt.strftime("%Y-%m-%d")
    conflicto = base.iloc[idx_conf].copy()
    conflicto["importe_formalizado_eur"] = np.round(
        conflicto["importe_formalizado_eur"] * rng.uniform(0.80, 0.95, len(conflicto)), 2)
    huerfanos = base.iloc[idx_huer].copy()
    huerfanos["solicitud_id"] = [f"S9{i:05d}" for i in rng.choice(99999, N_HUERFANOS, replace=False)]
    resultados = pd.concat([base, base.iloc[idx_dup], conflicto, huerfanos], ignore_index=True)
    resultados = resultados.iloc[rng.permutation(len(resultados))].reset_index(drop=True)
    solicitudes_out = solicitudes.copy()
    ids_flag = resultados_limpios.iloc[idx_flag]["solicitud_id"]
    solicitudes_out.loc[solicitudes_out["solicitud_id"].isin(ids_flag), "formalizada"] = 0

    config = {
        "version_caso": "2.1",
        "naturaleza_datos": "100 % sintéticos; caso ficticio de selección",
        "fecha_extraccion": FECHA_EXTRACCION,
        "direccion_score": "mayor = menor riesgo",
        "politica_vigente": {"corte_score": CORTE_VIGENTE, "dti_maximo": DTI_MAXIMO,
                             "regla": "Aprobar si score >= corte y dti <= dti_maximo."},
        "piloto": {"canal": "web", "inicio": "2025-01-01", "fin": "2025-06-30",
                   "score_min": PILOTO_SCORE_MIN, "score_max": CORTE_VIGENTE - 1,
                   "asignacion": "Aleatoria al 50 % entre test (aprobada) y control (rechazada)."},
        "tramos_score": TRAMOS_SCORE,
        "tramos_regla": "Intervalos cerrados por la izquierda y abiertos por la derecha: [a, b).",
        "definicion_default_12m": "Primer impago de 90 o más días dentro de los 12 primeros meses en cartera. Solo es conocido con meses_observados >= 12; en otro caso es nulo.",
        "definicion_impago_temprano_6m": "Primer impago de 90 o más días dentro de los 6 primeros meses en cartera, entre operaciones con meses_observados >= 6.",
        "meses_observados": "Meses naturales entre el mes de formalización y el mes de extracción.",
        "fecha_para_periodos": "fecha_formalizacion para riesgo; fecha_solicitud para actividad y simulación de políticas.",
        "periodo_referencia": {"inicio": "2024-01-01", "fin": "2024-12-31"},
        "periodo_reciente": {"inicio": "2025-07-01", "fin": "2025-12-31"},
        "diagnostico_cartera": "Comparar el impago temprano a 6 meses de las formalizaciones de 2024 con las de 2025.",
        "economia": ECONOMIA,
        "formula_margen": "Margen esperado por operación = importe × (tin − coste_fondos_anual) × vida_media_sobre_plazo × plazo_meses / 12 − PD × lgd × importe − coste_operativo_eur. En la simulación sobre solicitudes se usa importe_solicitado_eur y se multiplica por tasa_formalizacion_supuesta.",
        "politicas_a_comparar": POLITICAS,
        "regla_politicas": "En todas se mantiene la regla dti <= dti_maximo. Se aplica el corte de la primera excepción cuyo canal y producto coincidan con la solicitud; si ninguna coincide, el corte por defecto.",
        "demanda_analisis": {"inicio": "2025-01-01", "fin": "2025-06-30"},
        "demanda_posterior": {"inicio": "2025-07-01", "fin": "2025-12-31"},
        "objetivo_politica": "Maximizar el margen esperado total sobre la demanda de análisis, con una aprobación de al menos el 90 % de la que tendría la política A en esa misma demanda.",
        "uso_demanda_posterior": "Elegir la política con la demanda de análisis y aplicarla sin cambios a la demanda posterior. Informar si deja de cumplir la restricción o de ser la de mayor margen; no volver a elegir con ella. Sus operaciones no tienen todavía 12 meses observados.",
        "granularidad": "solicitudes: una fila por solicitud; resultados: una fila por solicitud formalizada antes de incidencias de extracción. Revisar la calidad de los ficheros recibidos.",
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    solicitudes_out.to_csv(output_dir / "solicitudes.csv", index=False)
    resultados.to_csv(output_dir / "resultados.csv", index=False)
    (output_dir / "configuracion.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    assert solicitudes["solicitud_id"].is_unique and resultados_limpios["solicitud_id"].is_unique
    assert resultados.duplicated().sum() == N_DUPLICADOS_EXACTOS
    assert len(resultados) == len(resultados_limpios) + N_DUPLICADOS_EXACTOS + N_CLAVES_EN_CONFLICTO + N_HUERFANOS
    assert (~resultados["solicitud_id"].isin(solicitudes["solicitud_id"])).sum() == N_HUERFANOS
    assert (fecha_form <= extraccion).all()

    limpio = solicitudes.merge(resultados_limpios, on="solicitud_id", validate="one_to_one")
    maduro = limpio[limpio["default_12m"].notna()]
    return {
        "seed_privada": seed,
        "aviso": "Controles calculados antes de las incidencias de extracción. Para corregir, usar cifras_control.json.",
        "solicitudes": n,
        "aprobadas": int(aprobada.sum()),
        "formalizadas": int(formalizada.sum()),
        "filas_resultados_recibidos": int(len(resultados)),
        "incidencias": {"duplicados_exactos": N_DUPLICADOS_EXACTOS, "claves_en_conflicto": N_CLAVES_EN_CONFLICTO,
                        "resultados_huerfanos": N_HUERFANOS, "indicador_formalizada_incoherente": N_FLAG_INCOHERENTE,
                        "fechas_formalizacion_erroneas": N_FECHAS_ERRONEAS},
        "formalizadas_maduras_12m": int(len(maduro)),
        "tasa_default_12m": float(maduro["default_12m"].mean()),
        "pd_modelo_media_maduras": float(maduro["pd_modelo"].mean()),
        "grupo_test_formalizadas": int(((grupo == "test") & formalizada).sum()),
        "notas_generacion": [
            f"El riesgo real del canal broker multiplica por {MULT_ODDS_BROKER} las odds del modelo desde enero de 2025; el resto de canales sigue calibrado.",
            "El peso del broker en las solicitudes sube del 15 % al 33 % a lo largo de 2025; la distribución del score dentro de cada canal no cambia.",
            "Los DTI superiores a 0,35 tienen un 15 % más de odds de impago que las que predice el modelo.",
            "Los impagos continúan después del mes 12: el acumulado a 24 meses es aproximadamente 1,55 veces el de 12.",
            "La fórmula de margen del enunciado es deliberadamente optimista: usa PD a 12 meses y supone ingresos completos en las operaciones impagadas.",
            "Volumen con estacionalidad y un 10 % más de solicitudes en 2025.",
        ],
        "sha256": {name: hashlib.sha256((output_dir / name).read_bytes()).hexdigest()
                   for name in ["solicitudes.csv", "resultados.csv", "configuracion.json"]},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261126)
    parser.add_argument("--output-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / "candidato" / "data")
    args = parser.parse_args()
    diagnostico = generate(args.seed, args.output_dir)
    (Path(__file__).resolve().parent / "diagnostico_generacion.json").write_text(
        json.dumps(diagnostico, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in diagnostico.items() if k not in ("sha256", "notas_generacion")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
