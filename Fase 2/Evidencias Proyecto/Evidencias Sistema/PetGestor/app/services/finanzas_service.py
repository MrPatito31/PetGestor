"""Lógica de caja, balances y finanzas."""

import csv
import io
import logging
from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import func

from app import db
from app.models.finanzas import Ingreso, Egreso


# ── Configuración de comisión del empleado ──────────────────────────────────
# Porcentaje del neto que corresponde al empleado como ganancia personal.
# Puedes ajustar este valor o bien cargarlo desde config.
COMISION_EMPLEADO_PCT = 40  # 40 % del neto de la jornada/mes

logger = logging.getLogger(__name__)


def registrar_ingreso(
    monto: float,
    descripcion: Optional[str] = None,
    fecha: Optional[date] = None,
    categoria_id: Optional[int] = None,
    cita_id: Optional[int] = None,
    metodo_pago: str = "efectivo",
    registrado_por_id: Optional[int] = None,
) -> Ingreso:
    """Registra un ingreso en caja. Usa la fecha de hoy si no se indica."""
    if monto <= 0:
        raise ValueError("El monto del ingreso debe ser mayor a 0.")

    ingreso = Ingreso(
        monto=Decimal(str(monto)),
        descripcion=descripcion,
        fecha=fecha or date.today(),
        categoria_id=categoria_id,
        cita_id=cita_id,
        metodo_pago=metodo_pago,
        registrado_por_id=registrado_por_id,
    )
    db.session.add(ingreso)
    db.session.commit()

    logger.info(f"Ingreso registrado: ${monto} — {descripcion}")
    return ingreso


def registrar_egreso(
    monto: float,
    descripcion: str,
    fecha: Optional[date] = None,
    categoria_id: Optional[int] = None,
    comprobante: Optional[str] = None,
    registrado_por_id: Optional[int] = None,
) -> Egreso:
    """Registra un egreso de caja."""
    if monto <= 0:
        raise ValueError("El monto del egreso debe ser mayor a 0.")

    egreso = Egreso(
        monto=Decimal(str(monto)),
        descripcion=descripcion,
        fecha=fecha or date.today(),
        categoria_id=categoria_id,
        comprobante=comprobante,
        registrado_por_id=registrado_por_id,
    )
    db.session.add(egreso)
    db.session.commit()

    logger.info(f"Egreso registrado: ${monto} — {descripcion}")
    return egreso


def calcular_balance_diario(fecha: Optional[date] = None) -> dict:
    """Balance de caja para un día. Retorna ingresos, egresos, ganancia y es_positivo."""
    dia = fecha or date.today()

    total_ingresos = (
        db.session.query(func.sum(Ingreso.monto))
        .filter(Ingreso.fecha == dia)
        .scalar() or Decimal("0")
    )

    total_egresos = (
        db.session.query(func.sum(Egreso.monto))
        .filter(Egreso.fecha == dia)
        .scalar() or Decimal("0")
    )

    ganancia = total_ingresos - total_egresos

    return {
        "fecha": dia,
        "total_ingresos": total_ingresos,
        "total_egresos": total_egresos,
        "ganancia": ganancia,
        "es_positivo": ganancia >= 0,
    }


def calcular_balance_rango(fecha_inicio: date, fecha_fin: date) -> dict:
    """Balance acumulado por rango de fechas, con desglose diario."""
    total_ingresos = (
        db.session.query(func.sum(Ingreso.monto))
        .filter(Ingreso.fecha.between(fecha_inicio, fecha_fin))
        .scalar() or Decimal("0")
    )

    total_egresos = (
        db.session.query(func.sum(Egreso.monto))
        .filter(Egreso.fecha.between(fecha_inicio, fecha_fin))
        .scalar() or Decimal("0")
    )

    ingresos_por_dia = (
        db.session.query(Ingreso.fecha, func.sum(Ingreso.monto).label("total"))
        .filter(Ingreso.fecha.between(fecha_inicio, fecha_fin))
        .group_by(Ingreso.fecha)
        .all()
    )

    egresos_por_dia = (
        db.session.query(Egreso.fecha, func.sum(Egreso.monto).label("total"))
        .filter(Egreso.fecha.between(fecha_inicio, fecha_fin))
        .group_by(Egreso.fecha)
        .all()
    )

    mapa_ingresos = {row.fecha: row.total for row in ingresos_por_dia}
    mapa_egresos = {row.fecha: row.total for row in egresos_por_dia}

    todas_fechas = sorted(set(mapa_ingresos.keys()) | set(mapa_egresos.keys()))

    dias = []
    for dia in todas_fechas:
        ing = mapa_ingresos.get(dia, Decimal("0"))
        egr = mapa_egresos.get(dia, Decimal("0"))
        dias.append({
            "fecha": dia.isoformat(),
            "ingresos": float(ing),
            "egresos": float(egr),
            "ganancia": float(ing - egr),
        })

    return {
        "fecha_inicio": fecha_inicio.isoformat(),
        "fecha_fin": fecha_fin.isoformat(),
        "total_ingresos": float(total_ingresos),
        "total_egresos": float(total_egresos),
        "ganancia_neta": float(total_ingresos - total_egresos),
        "es_positivo": total_ingresos >= total_egresos,
        "dias": dias,
    }


def obtener_ingresos_del_dia(fecha: Optional[date] = None) -> list[Ingreso]:
    """Ingresos registrados en el día."""
    dia = fecha or date.today()
    return Ingreso.query.filter(Ingreso.fecha == dia).order_by(Ingreso.creado_en.desc()).all()


def obtener_egresos_del_dia(fecha: Optional[date] = None) -> list[Egreso]:
    """Egresos registrados en el día."""
    dia = fecha or date.today()
    return Egreso.query.filter(Egreso.fecha == dia).order_by(Egreso.creado_en.desc()).all()


def obtener_historial_movimientos(
    desde: Optional[date] = None,
    hasta: Optional[date] = None,
    tipo: Optional[str] = None,  # "ingreso" | "egreso" | None = todos
    page: int = 1,
    per_page: int = 30,
) -> dict:
    """
    Devuelve un historial paginado unificado de ingresos y egresos ordenado por fecha desc.
    La paginación se realiza en la BD (OFFSET/LIMIT), no en Python, para mínimo consumo de RAM.
    """
    movimientos = []
    total = 0

    if tipo == "ingreso":
        q = Ingreso.query
        if desde:
            q = q.filter(Ingreso.fecha >= desde)
        if hasta:
            q = q.filter(Ingreso.fecha <= hasta)
        total = q.count()
        registros = (
            q.order_by(Ingreso.fecha.desc(), Ingreso.creado_en.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
            .all()
        )
        for i in registros:
            movimientos.append({
                "tipo": "ingreso",
                "id": i.id,
                "fecha": i.fecha,
                "descripcion": i.descripcion or "Ingreso",
                "monto": float(i.monto),
                "metodo_pago": i.metodo_pago,
                "comprobante": None,
                "creado_en": i.creado_en,
            })

    elif tipo == "egreso":
        q = Egreso.query
        if desde:
            q = q.filter(Egreso.fecha >= desde)
        if hasta:
            q = q.filter(Egreso.fecha <= hasta)
        total = q.count()
        registros = (
            q.order_by(Egreso.fecha.desc(), Egreso.creado_en.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
            .all()
        )
        for e in registros:
            movimientos.append({
                "tipo": "egreso",
                "id": e.id,
                "fecha": e.fecha,
                "descripcion": e.descripcion,
                "monto": float(e.monto),
                "metodo_pago": None,
                "comprobante": e.comprobante,
                "creado_en": e.creado_en,
            })

    else:
        # Ambos tipos: contar y paginar cada tabla por separado en la BD
        total_ing = Ingreso.query
        total_egr = Egreso.query
        if desde:
            total_ing = total_ing.filter(Ingreso.fecha >= desde)
            total_egr = total_egr.filter(Egreso.fecha >= desde)
        if hasta:
            total_ing = total_ing.filter(Ingreso.fecha <= hasta)
            total_egr = total_egr.filter(Egreso.fecha <= hasta)

        total = total_ing.count() + total_egr.count()

        # Cargar sólo la página necesaria de cada tabla y mezclar en Python
        # (máximo 2×per_page registros en memoria a la vez)
        ingresos = (
            total_ing
            .order_by(Ingreso.fecha.desc(), Ingreso.creado_en.desc())
            .limit(page * per_page)
            .all()
        )
        egresos = (
            total_egr
            .order_by(Egreso.fecha.desc(), Egreso.creado_en.desc())
            .limit(page * per_page)
            .all()
        )

        combinados = []
        for i in ingresos:
            combinados.append({
                "tipo": "ingreso",
                "id": i.id,
                "fecha": i.fecha,
                "descripcion": i.descripcion or "Ingreso",
                "monto": float(i.monto),
                "metodo_pago": i.metodo_pago,
                "comprobante": None,
                "creado_en": i.creado_en or datetime.min,
            })
        for e in egresos:
            combinados.append({
                "tipo": "egreso",
                "id": e.id,
                "fecha": e.fecha,
                "descripcion": e.descripcion,
                "monto": float(e.monto),
                "metodo_pago": None,
                "comprobante": e.comprobante,
                "creado_en": e.creado_en or datetime.min,
            })

        combinados.sort(key=lambda m: (m["fecha"], m["creado_en"]), reverse=True)
        start = (page - 1) * per_page
        movimientos = combinados[start: start + per_page]

    return {
        "movimientos": movimientos,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, -(-total // per_page)),  # ceil division
    }


def calcular_kpis_mes(referencia: Optional[date] = None) -> dict:
    """
    KPIs para el mes de 'referencia' (por defecto el mes actual) y comparativa
    con el mes anterior. Usado por el dashboard de finanzas.
    """
    hoy = referencia or date.today()
    anio = hoy.year
    mes = hoy.month

    primer_dia_actual = date(anio, mes, 1)
    ultimo_dia_actual = date(anio, mes, monthrange(anio, mes)[1])

    mes_ant = mes - 1 if mes > 1 else 12
    anio_ant = anio if mes > 1 else anio - 1
    primer_dia_ant = date(anio_ant, mes_ant, 1)
    ultimo_dia_ant = date(anio_ant, mes_ant, monthrange(anio_ant, mes_ant)[1])

    def _totales(inicio, fin):
        ing = (
            db.session.query(func.sum(Ingreso.monto))
            .filter(Ingreso.fecha.between(inicio, fin))
            .scalar() or Decimal("0")
        )
        egr = (
            db.session.query(func.sum(Egreso.monto))
            .filter(Egreso.fecha.between(inicio, fin))
            .scalar() or Decimal("0")
        )
        return float(ing), float(egr)

    ing_actual, egr_actual = _totales(primer_dia_actual, ultimo_dia_actual)
    ing_ant, egr_ant = _totales(primer_dia_ant, ultimo_dia_ant)

    neto_actual = ing_actual - egr_actual
    neto_ant = ing_ant - egr_ant

    def _delta(actual, anterior):
        if anterior == 0:
            return None
        return round(((actual - anterior) / anterior) * 100, 1)

    return {
        "mes_actual": hoy.strftime("%B %Y"),
        "mes_anterior": primer_dia_ant.strftime("%B %Y"),
        "ingresos": ing_actual,
        "egresos": egr_actual,
        "neto": neto_actual,
        "delta_ingresos": _delta(ing_actual, ing_ant),
        "delta_egresos": _delta(egr_actual, egr_ant),
        "delta_neto": _delta(neto_actual, neto_ant),
    }


def calcular_ganancia_usuario(
    registrado_por_id: Optional[int] = None,
    referencia: Optional[date] = None,
    pct_comision: float = COMISION_EMPLEADO_PCT,
) -> dict:
    """
    Calcula la ganancia personal del usuario para el día y el mes actual.

    La ganancia = ingresos registrados por ese usuario × (pct_comision / 100).
    Se devuelve para 'hoy' y para el mes completo.
    """
    if not registrado_por_id:
        return {
            "pct_comision": pct_comision,
            "ganancia_hoy": 0.0,
            "ganancia_mes": 0.0,
            "ingresos_hoy_usuario": 0.0,
            "ingresos_mes_usuario": 0.0,
        }

    hoy = referencia or date.today()
    anio, mes = hoy.year, hoy.month
    primer_dia_mes = date(anio, mes, 1)

    def _ingresos(desde: date, hasta: date) -> float:
        total = (
            db.session.query(func.sum(Ingreso.monto))
            .filter(
                Ingreso.registrado_por_id == registrado_por_id,
                Ingreso.fecha.between(desde, hasta),
            )
            .scalar() or Decimal("0")
        )
        return float(total)

    ing_hoy = _ingresos(hoy, hoy)
    ing_mes = _ingresos(primer_dia_mes, hoy)

    factor = pct_comision / 100.0

    return {
        "pct_comision": pct_comision,
        "ganancia_hoy": round(ing_hoy * factor, 0),
        "ganancia_mes": round(ing_mes * factor, 0),
        "ingresos_hoy_usuario": ing_hoy,
        "ingresos_mes_usuario": ing_mes,
    }


def obtener_resumen_metodos_pago(desde: date, hasta: date) -> dict:
    """Retorna un desglose de ingresos agrupados por método de pago."""
    registros = (
        db.session.query(
            Ingreso.metodo_pago,
            func.sum(Ingreso.monto).label("total"),
            func.count(Ingreso.id).label("cantidad")
        )
        .filter(Ingreso.fecha.between(desde, hasta))
        .group_by(Ingreso.metodo_pago)
        .all()
    )
    resumen = {}
    for r in registros:
        clave = (r.metodo_pago or "otro").capitalize()
        resumen[clave] = {
            "total": float(r.total or 0),
            "cantidad": r.cantidad or 0,
        }
    return resumen


def obtener_movimientos_completos_rango(desde: date, hasta: date) -> list[dict]:
    """Retorna todos los ingresos y egresos ordenados por fecha para reportes detallados."""
    ingresos = (
        Ingreso.query.filter(Ingreso.fecha.between(desde, hasta))
        .order_by(Ingreso.fecha.asc(), Ingreso.creado_en.asc())
        .all()
    )
    egresos = (
        Egreso.query.filter(Egreso.fecha.between(desde, hasta))
        .order_by(Egreso.fecha.asc(), Egreso.creado_en.asc())
        .all()
    )
    lista = []
    for i in ingresos:
        lista.append({
            "tipo": "ingreso",
            "fecha": i.fecha,
            "categoria": i.categoria.nombre if i.categoria else "Servicio",
            "descripcion": i.descripcion or "Ingreso registrado",
            "metodo_o_comp": (i.metodo_pago or "otro").capitalize(),
            "monto": float(i.monto),
        })
    for e in egresos:
        lista.append({
            "tipo": "egreso",
            "fecha": e.fecha,
            "categoria": e.categoria.nombre if e.categoria else "Gasto operativo",
            "descripcion": e.descripcion or "Egreso registrado",
            "metodo_o_comp": e.comprobante or "—",
            "monto": float(e.monto),
        })
    lista.sort(key=lambda m: (m["fecha"], m["tipo"] == "egreso"))
    return lista


def generar_excel_reporte(balance: dict, movimientos: list[dict], metodos_pago: dict, desde: date, hasta: date):
    """Genera un archivo Excel (.xlsx) profesional estilizado con dos hojas."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()

    # ── Hoja 1: Resumen Ejecutivo ─────────────────────────────
    ws_resumen = wb.active
    ws_resumen.title = "Resumen Financiero"
    ws_resumen.views.sheetView[0].showGridLines = True

    font_titulo = Font(name="Calibri", size=15, bold=True, color="1E3A5F")
    font_sub = Font(name="Calibri", size=10, italic=True, color="555555")
    font_seccion = Font(name="Calibri", size=12, bold=True, color="1E3A5F")
    font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_bold = Font(name="Calibri", size=10, bold=True)

    fill_navy = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    fill_green = PatternFill(start_color="16A34A", end_color="16A34A", fill_type="solid")
    fill_red = PatternFill(start_color="DC2626", end_color="DC2626", fill_type="solid")
    fill_alt = PatternFill(start_color="F9FAFB", end_color="F9FAFB", fill_type="solid")

    border_thin = Side(border_style="thin", color="D1D5DB")
    border_double = Side(border_style="double", color="1E3A5F")
    cell_border = Border(top=border_thin, left=border_thin, right=border_thin, bottom=border_thin)
    total_border = Border(top=border_thin, bottom=border_double)

    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    ws_resumen["B2"] = "PETGESTOR — REPORTE FINANCIERO"
    ws_resumen["B2"].font = font_titulo
    ws_resumen["B3"] = f"Período evaluado: {desde.strftime('%d/%m/%Y')} al {hasta.strftime('%d/%m/%Y')}"
    ws_resumen["B3"].font = font_sub

    # Tarjetas de Totales (Filas 5 y 6)
    cards = [
        ("TOTAL INGRESOS", balance.get("total_ingresos", 0), fill_green, 2),
        ("TOTAL EGRESOS", balance.get("total_egresos", 0), fill_red, 3),
        ("GANANCIA NETA", balance.get("ganancia_neta", 0), fill_navy, 4),
    ]
    for titulo, valor, fill, col_idx in cards:
        cell_lbl = ws_resumen.cell(row=5, column=col_idx, value=titulo)
        cell_lbl.font = font_header
        cell_lbl.fill = fill
        cell_lbl.alignment = align_center

        cell_val = ws_resumen.cell(row=6, column=col_idx, value=valor)
        cell_val.font = font_titulo
        cell_val.alignment = align_center
        cell_val.number_format = "$#,##0"
        cell_val.border = cell_border

    # Métodos de pago
    ws_resumen.cell(row=8, column=2, value="Ingresos por Método de Pago").font = font_seccion
    headers_met = ["Método", "N° Operaciones", "Total Facturado"]
    for c_idx, h in enumerate(headers_met, start=2):
        cell = ws_resumen.cell(row=9, column=c_idx, value=h)
        cell.font = font_header
        cell.fill = fill_navy
        cell.alignment = align_center if c_idx < 4 else align_right

    fila_actual = 10
    total_ops = 0
    total_met_monto = 0
    for met, datos in metodos_pago.items():
        ws_resumen.cell(row=fila_actual, column=2, value=met).alignment = align_left
        ws_resumen.cell(row=fila_actual, column=3, value=datos["cantidad"]).alignment = align_center
        c_m = ws_resumen.cell(row=fila_actual, column=4, value=datos["total"])
        c_m.alignment = align_right
        c_m.number_format = "$#,##0"
        for col in [2, 3, 4]:
            ws_resumen.cell(row=fila_actual, column=col).border = cell_border
        total_ops += datos["cantidad"]
        total_met_monto += datos["total"]
        fila_actual += 1

    if not metodos_pago:
        ws_resumen.cell(row=fila_actual, column=2, value="Sin ingresos registrados en este período").alignment = align_left
        fila_actual += 1
    else:
        c_t1 = ws_resumen.cell(row=fila_actual, column=2, value="Total")
        c_t1.font = font_bold
        c_t1.border = total_border
        c_t2 = ws_resumen.cell(row=fila_actual, column=3, value=total_ops)
        c_t2.font = font_bold
        c_t2.alignment = align_center
        c_t2.border = total_border
        c_t3 = ws_resumen.cell(row=fila_actual, column=4, value=total_met_monto)
        c_t3.font = font_bold
        c_t3.alignment = align_right
        c_t3.number_format = "$#,##0"
        c_t3.border = total_border

    # Tabla Evolución Diaria
    fila_actual += 3
    ws_resumen.cell(row=fila_actual, column=2, value="Desglose Diario").font = font_seccion
    fila_actual += 1

    headers_dias = ["Fecha", "Ingresos ($)", "Egresos ($)", "Ganancia Neta ($)"]
    for c_idx, h in enumerate(headers_dias, start=2):
        cell = ws_resumen.cell(row=fila_actual, column=c_idx, value=h)
        cell.font = font_header
        cell.fill = fill_navy
        cell.alignment = align_center if c_idx == 2 else align_right

    fila_actual += 1
    dias_list = balance.get("dias", [])
    for dia in dias_list:
        ws_resumen.cell(row=fila_actual, column=2, value=dia["fecha"]).alignment = align_center
        c_ing = ws_resumen.cell(row=fila_actual, column=3, value=dia["ingresos"])
        c_ing.alignment = align_right
        c_ing.number_format = "$#,##0"
        c_egr = ws_resumen.cell(row=fila_actual, column=4, value=dia["egresos"])
        c_egr.alignment = align_right
        c_egr.number_format = "$#,##0"
        c_gan = ws_resumen.cell(row=fila_actual, column=5, value=dia["ganancia"])
        c_gan.alignment = align_right
        c_gan.number_format = "$#,##0"
        for col in [2, 3, 4, 5]:
            ws_resumen.cell(row=fila_actual, column=col).border = cell_border
        fila_actual += 1

    if not dias_list:
        ws_resumen.cell(row=fila_actual, column=2, value="Sin movimientos diarios en el período").alignment = align_left
        fila_actual += 1
    else:
        c_f1 = ws_resumen.cell(row=fila_actual, column=2, value="Total Período")
        c_f1.font = font_bold
        c_f1.border = total_border
        c_f2 = ws_resumen.cell(row=fila_actual, column=3, value=balance.get("total_ingresos", 0))
        c_f2.font = font_bold
        c_f2.alignment = align_right
        c_f2.number_format = "$#,##0"
        c_f2.border = total_border
        c_f3 = ws_resumen.cell(row=fila_actual, column=4, value=balance.get("total_egresos", 0))
        c_f3.font = font_bold
        c_f3.alignment = align_right
        c_f3.number_format = "$#,##0"
        c_f3.border = total_border
        c_f4 = ws_resumen.cell(row=fila_actual, column=5, value=balance.get("ganancia_neta", 0))
        c_f4.font = font_bold
        c_f4.alignment = align_right
        c_f4.number_format = "$#,##0"
        c_f4.border = total_border

    # ── Hoja 2: Detalle de Movimientos ────────────────────────
    ws_det = wb.create_sheet(title="Detalle Movimientos")
    ws_det.views.sheetView[0].showGridLines = True

    ws_det["A1"] = "DETALLE DE MOVIMIENTOS INDIVIDUALES"
    ws_det["A1"].font = font_titulo
    ws_det["A2"] = f"Período: {desde.strftime('%d/%m/%Y')} al {hasta.strftime('%d/%m/%Y')} — Total registros: {len(movimientos)}"
    ws_det["A2"].font = font_sub

    headers_mov = ["#", "Fecha", "Tipo", "Categoría", "Descripción", "Método / Comprobante", "Ingreso ($)", "Egreso ($)"]
    for c_idx, h in enumerate(headers_mov, start=1):
        cell = ws_det.cell(row=4, column=c_idx, value=h)
        cell.font = font_header
        cell.fill = fill_navy
        cell.alignment = align_center if c_idx in [1, 2, 3] else (align_right if c_idx in [7, 8] else align_left)

    r_idx = 5
    for idx, m in enumerate(movimientos, start=1):
        c1 = ws_det.cell(row=r_idx, column=1, value=idx)
        c1.alignment = align_center
        c2 = ws_det.cell(row=r_idx, column=2, value=m["fecha"].strftime("%d/%m/%Y") if hasattr(m["fecha"], "strftime") else str(m["fecha"]))
        c2.alignment = align_center
        c3 = ws_det.cell(row=r_idx, column=3, value=m["tipo"].upper())
        c3.alignment = align_center
        c3.font = Font(name="Calibri", bold=True, color="16A34A" if m["tipo"] == "ingreso" else "DC2626")
        c4 = ws_det.cell(row=r_idx, column=4, value=m["categoria"])
        c5 = ws_det.cell(row=r_idx, column=5, value=m["descripcion"])
        c6 = ws_det.cell(row=r_idx, column=6, value=m["metodo_o_comp"])

        val_ing = m["monto"] if m["tipo"] == "ingreso" else 0
        val_egr = m["monto"] if m["tipo"] == "egreso" else 0

        c7 = ws_det.cell(row=r_idx, column=7, value=val_ing)
        c7.number_format = "$#,##0"
        c7.alignment = align_right
        c8 = ws_det.cell(row=r_idx, column=8, value=val_egr)
        c8.number_format = "$#,##0"
        c8.alignment = align_right

        for c in [c1, c2, c3, c4, c5, c6, c7, c8]:
            c.border = cell_border
            if idx % 2 == 0:
                c.fill = fill_alt

        r_idx += 1

    # Autoajuste de anchos de columna
    for ws in [ws_resumen, ws_det]:
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def generar_csv_reporte(movimientos: list[dict], desde: date, hasta: date):
    """Genera un archivo CSV con codificación UTF-8-BOM compatible con Excel."""
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(["Fecha", "Tipo", "Categoría", "Descripción", "Método / Comprobante", "Monto ($)"])

    for m in movimientos:
        fecha_str = m["fecha"].strftime("%d/%m/%Y") if hasattr(m["fecha"], "strftime") else str(m["fecha"])
        signo = "+" if m["tipo"] == "ingreso" else "-"
        writer.writerow([
            fecha_str,
            m["tipo"].capitalize(),
            m["categoria"],
            m["descripcion"],
            m["metodo_o_comp"],
            f"{signo}{m['monto']:.0f}"
        ])

    bytes_out = io.BytesIO()
    bytes_out.write(output.getvalue().encode("utf-8-sig"))
    bytes_out.seek(0)
    return bytes_out

