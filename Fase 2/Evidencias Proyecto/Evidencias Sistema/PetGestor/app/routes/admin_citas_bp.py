"""Rutas de administración de citas y catálogo de servicios."""

import logging
from datetime import datetime, timedelta

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.orm import joinedload

from app import db
from app.models.cita import Cita, Servicio
import app.services.citas_service as citas_service
import app.services.telegram_service as telegram_service
import app.services.whatsapp_service as whatsapp_service

logger = logging.getLogger(__name__)

admin_citas_bp = Blueprint("admin_citas", __name__, template_folder="../templates")


def _invalidar_cache_servicios():
    """Borra el caché de servicios públicos al modificar el catálogo."""
    from app import cache as _cache
    _cache.delete("inicio_servicios")
    _cache.delete("lista_servicios")


@admin_citas_bp.route("/")
@login_required
def index():
    """Dashboard de citas — muestra todas las citas ordenadas por fecha."""
    estado_filtro = request.args.get("estado", "todas")
    fecha_filtro = request.args.get("fecha", "").strip()

    # joinedload evita N+1: carga cliente, mascota y servicio en un único JOIN
    query = (
        Cita.query
        .options(
            joinedload(Cita.cliente),
            joinedload(Cita.mascota),
            joinedload(Cita.servicio),
        )
        .order_by(Cita.fecha_hora_inicio.asc())
    )

    if estado_filtro != "todas":
        query = query.filter(Cita.estado == estado_filtro)

    if fecha_filtro:
        try:
            fecha = datetime.strptime(fecha_filtro, "%Y-%m-%d").date()
            query = query.filter(
                Cita.fecha_hora_inicio >= datetime.combine(fecha, datetime.min.time()),
                Cita.fecha_hora_inicio < datetime.combine(fecha, datetime.max.time()),
            )
        except ValueError:
            logger.warning(f"Filtro de fecha inválido recibido en citas: {fecha_filtro!r}")

    citas = query.all()
    return render_template(
        "admin/citas/index.html",
        citas=citas,
        estado_filtro=estado_filtro,
        fecha_filtro=fecha_filtro,
    )


@admin_citas_bp.route("/<int:cita_id>")
@login_required
def detalle(cita_id: int):
    """Detalle completo de una cita."""
    cita = db.get_or_404(Cita, cita_id)
    link_whatsapp = whatsapp_service.generar_link_whatsapp_directo(cita)
    link_telegram = telegram_service.generar_link_bot_telegram(cita)
    link_vinculacion = telegram_service.generar_link_vinculacion(cita)
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M")

    return render_template(
        "admin/citas/detalle.html",
        cita=cita,
        link_whatsapp=link_whatsapp,
        link_telegram=link_telegram,
        link_vinculacion=link_vinculacion,
        now_iso=now_iso,
    )


@admin_citas_bp.route("/<int:cita_id>/reenviar-notificacion", methods=["POST"])
@login_required
def reenviar_whatsapp(cita_id: int):
    """Reenvía la notificación de confirmación por el canal elegido por el cliente."""
    cita = db.get_or_404(Cita, cita_id)

    if cita.canal_notificacion == "telegram":
        resultado = telegram_service.enviar_confirmacion_cita(cita, forzar=True)
        canal_label = "Telegram"
    else:
        resultado = whatsapp_service.enviar_confirmacion_cita(cita, forzar=True)
        canal_label = "WhatsApp"

    if resultado["exito"]:
        flash(f"Notificación de confirmación reenviada vía {canal_label}.", "success")
    else:
        flash(f"Error al reenviar por {canal_label}: {resultado['error']}", "warning")

    return redirect(url_for("admin_citas.detalle", cita_id=cita_id))


@admin_citas_bp.route("/<int:cita_id>/cambiar-estado", methods=["POST"])
@login_required
def cambiar_estado(cita_id: int):
    """
    Cambia el estado de una cita.
    Si el nuevo estado es 'confirmada', 'en_proceso', 'finalizada' o 'cancelada',
    dispara la notificación correspondiente.
    """
    nuevo_estado = request.form.get("estado")
    notas_admin = request.form.get("notas_admin", "").strip()

    try:
        cita = citas_service.cambiar_estado_cita(cita_id, nuevo_estado, notas_admin or None)

        # ── Disparar notificación según el canal elegido por el cliente ───────
        notificaciones_wa = {
            "confirmada": whatsapp_service.enviar_confirmacion_cita,
            "en_proceso": whatsapp_service.enviar_notificacion_en_proceso,
            "finalizada": whatsapp_service.enviar_notificacion_finalizada,
            "cancelada": whatsapp_service.enviar_notificacion_cancelada,
        }
        notificaciones_tg = {
            "confirmada": telegram_service.enviar_confirmacion_cita,
            "en_proceso": telegram_service.enviar_notificacion_en_proceso,
            "finalizada": telegram_service.enviar_notificacion_finalizada,
            "cancelada": telegram_service.enviar_notificacion_cancelada,
        }

        labels_estado = {
            "confirmada": "Cita confirmada",
            "en_proceso": "Cita marcada como en proceso",
            "finalizada": "Cita finalizada",
            "cancelada": "Cita cancelada",
            "pendiente": "Cita marcada como pendiente",
        }

        if cita.canal_notificacion == "telegram":
            fn_notif = notificaciones_tg.get(nuevo_estado)
            canal_label = "Telegram"
        else:
            fn_notif = notificaciones_wa.get(nuevo_estado)
            canal_label = "WhatsApp"

        if fn_notif:
            resultado_notif = fn_notif(cita)
            if resultado_notif.get("exito"):
                flash(
                    f"{labels_estado.get(nuevo_estado, 'Estado actualizado')} "
                    f"y notificación enviada al cliente vía {canal_label}.",
                    "success",
                )
            else:
                flash(
                    f"{labels_estado.get(nuevo_estado, 'Estado actualizado')}. "
                    f"No fue posible enviar la notificación por {canal_label}: {resultado_notif.get('error')}",
                    "warning",
                )
        else:
            flash(f"{labels_estado.get(nuevo_estado, f'Estado actualizado a {nuevo_estado!r}')}.", "success")

    except (ValueError, citas_service.CitaNoEncontradaError) as e:
        flash(f"Error: {str(e)}", "danger")

    return redirect(url_for("admin_citas.detalle", cita_id=cita_id))


@admin_citas_bp.route("/<int:cita_id>/reagendar", methods=["POST"])
@login_required
def reagendar(cita_id: int):
    """
    Reagenda una cita: cambia fecha/hora y notifica al cliente por su canal elegido.
    """
    cita = db.get_or_404(Cita, cita_id)

    nueva_fecha_hora_str = request.form.get("nueva_fecha_hora", "").strip()
    motivo = request.form.get("motivo_reagenda", "").strip()

    if not nueva_fecha_hora_str:
        flash("Debe indicar la nueva fecha y hora.", "danger")
        return redirect(url_for("admin_citas.detalle", cita_id=cita_id))

    try:
        nueva_fecha_hora = datetime.fromisoformat(nueva_fecha_hora_str)
    except ValueError:
        flash("Formato de fecha/hora inválido.", "danger")
        return redirect(url_for("admin_citas.detalle", cita_id=cita_id))

    if cita.estado in ("finalizada", "cancelada"):
        flash("No se puede reagendar una cita finalizada o cancelada.", "danger")
        return redirect(url_for("admin_citas.detalle", cita_id=cita_id))

    # Verificar disponibilidad excluyendo la cita actual
    disponible = citas_service.verificar_disponibilidad(nueva_fecha_hora, cita.servicio_id, excluir_cita_id=cita_id)
    if not disponible:
        conflictos = citas_service.obtener_citas_conflicto(nueva_fecha_hora, cita.servicio_id, excluir_cita_id=cita_id)
        ids_conflicto = ", ".join(f"#{c.id}" for c in conflictos)
        flash(f"El horario seleccionado está ocupado (conflicto con cita(s): {ids_conflicto}).", "danger")
        return redirect(url_for("admin_citas.detalle", cita_id=cita_id))

    # Guardar datos anteriores para el mensaje
    fecha_anterior = cita.fecha_hora_inicio.strftime("%d/%m/%Y")
    hora_anterior = cita.fecha_hora_inicio.strftime("%H:%M")

    # Actualizar la cita
    cita.fecha_hora_inicio = nueva_fecha_hora
    cita.fecha_hora_fin = nueva_fecha_hora + timedelta(minutes=cita.servicio.duracion_min)
    if motivo:
        nota_reagenda = f"[Reagendada] {motivo}"
        cita.notas_admin = (cita.notas_admin + "\n" + nota_reagenda) if cita.notas_admin else nota_reagenda

    db.session.commit()
    logger.info(f"Cita #{cita.id} reagendada para el {nueva_fecha_hora}.")

    # Notificar al cliente según su canal
    canal = cita.canal_notificacion
    if canal == "telegram":
        resultado = telegram_service.enviar_notificacion_reagendada(cita, fecha_anterior, hora_anterior)
        canal_label = "Telegram"
    else:
        resultado = whatsapp_service.enviar_notificacion_reagendada(cita, fecha_anterior, hora_anterior)
        canal_label = "WhatsApp"

    if resultado.get("exito"):
        flash(
            f"Cita reagendada al {nueva_fecha_hora.strftime('%d/%m/%Y %H:%M')} "
            f"y notificación enviada al cliente vía {canal_label}.",
            "success",
        )
    else:
        flash(
            f"Cita reagendada al {nueva_fecha_hora.strftime('%d/%m/%Y %H:%M')}. "
            f"No fue posible notificar al cliente por {canal_label}: {resultado.get('error')}",
            "warning",
        )

    return redirect(url_for("admin_citas.detalle", cita_id=cita_id))


@admin_citas_bp.route("/disponibilidad")
@login_required
def verificar_disponibilidad():
    """
    API JSON para verificar disponibilidad (usada por el admin al reagendar).
    GET /admin/citas/disponibilidad?fecha_hora=2024-12-15T10:00&servicio_id=1&excluir_id=5
    """
    fecha_hora_str = request.args.get("fecha_hora", "")
    servicio_id = request.args.get("servicio_id", type=int)
    excluir_id = request.args.get("excluir_id", type=int)

    if not fecha_hora_str or not servicio_id:
        return jsonify({"error": "Parámetros requeridos."}), 400

    try:
        fecha_hora = datetime.fromisoformat(fecha_hora_str)
        disponible = citas_service.verificar_disponibilidad(fecha_hora, servicio_id, excluir_id)
        conflictos = [] if disponible else [
            {"id": c.id, "inicio": c.fecha_hora_inicio.isoformat()}
            for c in citas_service.obtener_citas_conflicto(fecha_hora, servicio_id, excluir_id)
        ]
        return jsonify({"disponible": disponible, "conflictos": conflictos})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@admin_citas_bp.route("/servicios")
@login_required
def servicios():
    """Catálogo de servicios disponibles."""
    lista_servicios = Servicio.query.order_by(Servicio.nombre.asc()).all()
    return render_template("admin/citas/servicios.html", servicios=lista_servicios)


@admin_citas_bp.route("/servicios/nuevo", methods=["GET", "POST"])
@login_required
def nuevo_servicio():
    """Registra un nuevo servicio en el catálogo."""
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        precio = request.form.get("precio", type=float)
        duracion_min = request.form.get("duracion_min", 60, type=int)

        if not nombre or precio is None or precio <= 0 or duracion_min <= 0:
            flash("Todos los campos obligatorios deben ser válidos.", "danger")
            return render_template(
                "admin/citas/nuevo_servicio.html",
                nombre=nombre,
                descripcion=descripcion,
                precio=precio,
                duracion_min=duracion_min,
            )

        if Servicio.query.filter_by(nombre=nombre).first():
            flash(f"Ya existe un servicio con el nombre '{nombre}'.", "danger")
            return render_template(
                "admin/citas/nuevo_servicio.html",
                nombre=nombre,
                descripcion=descripcion,
                precio=precio,
                duracion_min=duracion_min,
            )

        servicio = Servicio(
            nombre=nombre,
            descripcion=descripcion or None,
            precio=precio,
            duracion_min=duracion_min,
            activo=True,
        )
        db.session.add(servicio)
        db.session.commit()
        logger.info(f"Servicio '{nombre}' creado por usuario admin.")
        _invalidar_cache_servicios()
        flash(f"Servicio '{nombre}' registrado correctamente.", "success")
        return redirect(url_for("admin_citas.servicios"))

    return render_template("admin/citas/nuevo_servicio.html")


@admin_citas_bp.route("/servicios/<int:servicio_id>/editar", methods=["GET", "POST"])
@login_required
def editar_servicio(servicio_id: int):
    """Edita un servicio existente del catálogo."""
    servicio = db.get_or_404(Servicio, servicio_id)

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        precio = request.form.get("precio", type=float)
        duracion_min = request.form.get("duracion_min", type=int)

        if not nombre or precio is None or precio <= 0 or duracion_min <= 0:
            flash("Todos los campos obligatorios deben ser válidos.", "danger")
            return render_template("admin/citas/editar_servicio.html", servicio=servicio)

        existente = Servicio.query.filter_by(nombre=nombre).first()
        if existente and existente.id != servicio.id:
            flash(f"Ya existe otro servicio con el nombre '{nombre}'.", "danger")
            return render_template("admin/citas/editar_servicio.html", servicio=servicio)

        servicio.nombre = nombre
        servicio.descripcion = descripcion or None
        servicio.precio = precio
        servicio.duracion_min = duracion_min
        db.session.commit()
        logger.info(f"Servicio #{servicio.id} ('{nombre}') actualizado.")
        _invalidar_cache_servicios()
        flash(f"Servicio '{nombre}' actualizado correctamente.", "success")
        return redirect(url_for("admin_citas.servicios"))

    return render_template("admin/citas/editar_servicio.html", servicio=servicio)


@admin_citas_bp.route("/servicios/<int:servicio_id>/toggle", methods=["POST"])
@login_required
def toggle_servicio(servicio_id: int):
    """Activa o desactiva un servicio del catálogo."""
    servicio = db.get_or_404(Servicio, servicio_id)
    servicio.activo = not servicio.activo
    db.session.commit()
    estado = "activado" if servicio.activo else "desactivado"
    logger.info(f"Servicio #{servicio.id} {estado}.")
    _invalidar_cache_servicios()
    flash(f"Servicio '{servicio.nombre}' {estado}.", "success")
    return redirect(url_for("admin_citas.servicios"))
