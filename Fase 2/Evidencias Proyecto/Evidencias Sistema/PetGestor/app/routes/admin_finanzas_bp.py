"""Blueprint de gestión de caja, balances e informes financieros."""

import logging
from datetime import date
from typing import Optional

from flask import Blueprint, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

import app.services.finanzas_service as finanzas_service

logger = logging.getLogger(__name__)

admin_finanzas_bp = Blueprint("admin_finanzas", __name__, template_folder="../templates")


def _parse_fecha_segura(fecha_str: Optional[str]) -> Optional[date]:
    """Convierte una cadena ISO a objeto date de forma segura; retorna None si es inválida."""
    if not fecha_str or not fecha_str.strip():
        return None
    try:
        return date.fromisoformat(fecha_str.strip())
    except (ValueError, TypeError):
        logger.warning(f"Formato de fecha inválido recibido en finanzas: {fecha_str!r}")
        return None


@admin_finanzas_bp.route("/")
@login_required
def index():
    """Dashboard de finanzas con KPIs, gráfico mensual e historial."""
    hoy = date.today()

    # Balance del día
    balance_dia = finanzas_service.calcular_balance_diario()

    # KPIs del mes actual vs anterior
    kpis = finanzas_service.calcular_kpis_mes()

    # Datos del mes actual día a día para el gráfico
    primer_dia_mes = date(hoy.year, hoy.month, 1)
    balance_mes = finanzas_service.calcular_balance_rango(primer_dia_mes, hoy)

    # Historial con filtros opcionales
    desde_str = request.args.get("desde", "")
    hasta_str = request.args.get("hasta", "")
    tipo_filtro = request.args.get("tipo", "")
    page = request.args.get("page", 1, type=int)
    comision_pct = request.args.get("comision_pct", None, type=float)

    desde = _parse_fecha_segura(desde_str)
    hasta = _parse_fecha_segura(hasta_str)

    historial = finanzas_service.obtener_historial_movimientos(
        desde=desde,
        hasta=hasta,
        tipo=tipo_filtro or None,
        page=page,
        per_page=25,
    )

    # Ganancia personal del usuario logueado
    user_id = getattr(current_user, "id", None)
    ganancia_usuario = finanzas_service.calcular_ganancia_usuario(
        registrado_por_id=user_id,
        pct_comision=comision_pct if comision_pct is not None else finanzas_service.COMISION_EMPLEADO_PCT,
    )

    return render_template(
        "admin/finanzas/index.html",
        balance=balance_dia,
        kpis=kpis,
        balance_mes=balance_mes,
        historial=historial,
        desde_str=desde_str,
        hasta_str=hasta_str,
        tipo_filtro=tipo_filtro,
        ganancia_usuario=ganancia_usuario,
        comision_pct_actual=comision_pct if comision_pct is not None else finanzas_service.COMISION_EMPLEADO_PCT,
    )


@admin_finanzas_bp.route("/ingreso", methods=["POST"])
@login_required
def registrar_ingreso():
    """Registra un nuevo ingreso de caja."""
    try:
        monto = request.form.get("monto", 0, type=float)
        descripcion = request.form.get("descripcion", "").strip()
        metodo_pago = request.form.get("metodo_pago", "efectivo")
        fecha_str = request.form.get("fecha", "")

        fecha = _parse_fecha_segura(fecha_str)

        finanzas_service.registrar_ingreso(
            monto=monto,
            descripcion=descripcion,
            fecha=fecha,
            metodo_pago=metodo_pago,
            registrado_por_id=current_user.id,
        )
        flash(f"Ingreso de ${monto:,.0f} registrado correctamente.", "success")
    except ValueError as e:
        flash(str(e), "danger")

    return redirect(url_for("admin_finanzas.index"))


@admin_finanzas_bp.route("/egreso", methods=["POST"])
@login_required
def registrar_egreso():
    """Registra un nuevo egreso de caja."""
    try:
        monto = request.form.get("monto", 0, type=float)
        descripcion = request.form.get("descripcion", "").strip()
        fecha_str = request.form.get("fecha", "")
        comprobante = request.form.get("comprobante", "").strip()

        if not descripcion:
            flash("La descripción del egreso es obligatoria.", "danger")
            return redirect(url_for("admin_finanzas.index"))

        fecha = _parse_fecha_segura(fecha_str)

        finanzas_service.registrar_egreso(
            monto=monto,
            descripcion=descripcion,
            fecha=fecha,
            comprobante=comprobante or None,
            registrado_por_id=current_user.id,
        )
        flash(f"Egreso de ${monto:,.0f} registrado correctamente.", "success")
    except ValueError as e:
        flash(str(e), "danger")

    return redirect(url_for("admin_finanzas.index"))


@admin_finanzas_bp.route("/balance-rango")
@login_required
def balance_rango():
    """
    API JSON con balance para un rango de fechas.
    GET /admin/finanzas/balance-rango?desde=2024-12-01&hasta=2024-12-31
    """
    desde = _parse_fecha_segura(request.args.get("desde", ""))
    hasta = _parse_fecha_segura(request.args.get("hasta", ""))

    if not desde or not hasta:
        return jsonify({"error": "Formato de fechas inválido. Use YYYY-MM-DD en 'desde' y 'hasta'."}), 400

    balance = finanzas_service.calcular_balance_rango(desde, hasta)
    return jsonify(balance)


@admin_finanzas_bp.route("/reporte")
@login_required
def reporte():
    """Vista de reporte financiero con KPIs, resumen diario, métodos y desglose."""
    desde_str = request.args.get("desde", "")
    hasta_str = request.args.get("hasta", "")

    hoy = date.today()
    desde = _parse_fecha_segura(desde_str) or date(hoy.year, hoy.month, 1)
    hasta = _parse_fecha_segura(hasta_str) or hoy

    balance = finanzas_service.calcular_balance_rango(desde, hasta)
    metodos_pago = finanzas_service.obtener_resumen_metodos_pago(desde, hasta)
    movimientos = finanzas_service.obtener_movimientos_completos_rango(desde, hasta)

    # Calcular margen de rentabilidad (% sobre ingresos)
    total_ing = balance.get("total_ingresos", 0)
    ganancia_neta = balance.get("ganancia_neta", 0)
    margen_rentabilidad = round((ganancia_neta / total_ing) * 100, 1) if total_ing > 0 else 0.0

    return render_template(
        "admin/finanzas/reporte.html",
        balance=balance,
        metodos_pago=metodos_pago,
        movimientos=movimientos,
        margen_rentabilidad=margen_rentabilidad,
        desde=desde,
        hasta=hasta,
    )


@admin_finanzas_bp.route("/reporte/exportar")
@login_required
def exportar_reporte():
    """Exporta el reporte financiero en formato Excel (.xlsx) o CSV."""
    formato = request.args.get("formato", "xlsx").lower()
    desde_str = request.args.get("desde", "")
    hasta_str = request.args.get("hasta", "")

    hoy = date.today()
    desde = _parse_fecha_segura(desde_str) or date(hoy.year, hoy.month, 1)
    hasta = _parse_fecha_segura(hasta_str) or hoy

    balance = finanzas_service.calcular_balance_rango(desde, hasta)
    metodos_pago = finanzas_service.obtener_resumen_metodos_pago(desde, hasta)
    movimientos = finanzas_service.obtener_movimientos_completos_rango(desde, hasta)

    tag_fechas = f"{desde.strftime('%Y%m%d')}_{hasta.strftime('%Y%m%d')}"

    if formato == "csv":
        stream = finanzas_service.generar_csv_reporte(movimientos, desde, hasta)
        nombre_archivo = f"reporte_finanzas_{tag_fechas}.csv"
        return send_file(
            stream,
            as_attachment=True,
            download_name=nombre_archivo,
            mimetype="text/csv; charset=utf-8",
        )
    else:
        # Por defecto Excel (.xlsx)
        stream = finanzas_service.generar_excel_reporte(balance, movimientos, metodos_pago, desde, hasta)
        nombre_archivo = f"reporte_finanzas_{tag_fechas}.xlsx"
        return send_file(
            stream,
            as_attachment=True,
            download_name=nombre_archivo,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
