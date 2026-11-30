"""Rutas del portal público para clientes (reserva de citas, chat y servicios)."""

import logging
from datetime import datetime

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for

from app import db, cache
from app.models.chat import Conversacion
from app.models.cita import Cita, Servicio
from app.models.cliente import Cliente, Mascota
import app.services.chat_service as chat_service
import app.services.citas_service as citas_service
import app.services.peinado_ia_service as peinado_ia_service
import app.services.telegram_service as telegram_service

logger = logging.getLogger(__name__)

cliente_bp = Blueprint("cliente", __name__, template_folder="../templates")


@cliente_bp.route("/")
@cache.cached(timeout=120, key_prefix="inicio_servicios")
def inicio():
    """Página principal del portal público."""
    servicios = Servicio.query.filter_by(activo=True).all()
    return render_template("cliente/inicio.html", servicios=servicios)


@cliente_bp.route("/servicios")
@cache.cached(timeout=120, key_prefix="lista_servicios")
def servicios():
    """Listado de servicios disponibles con tarifas y duración."""
    servicios = Servicio.query.filter_by(activo=True).all()
    return render_template("cliente/servicios.html", servicios=servicios)


@cliente_bp.route("/horarios-disponibles")
def horarios_disponibles():
    """API: bloques horarios disponibles. Parámetros: fecha (YYYY-MM-DD), servicio_id."""
    fecha_str = request.args.get("fecha")
    servicio_id = request.args.get("servicio_id", type=int)

    if not fecha_str or not servicio_id:
        return jsonify({"error": "Parámetros 'fecha' y 'servicio_id' requeridos."}), 400

    try:
        fecha = datetime.strptime(fecha_str, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"error": "Formato de fecha inválido. Use YYYY-MM-DD."}), 400

    horarios = citas_service.obtener_horarios_disponibles(fecha, servicio_id)
    return jsonify({"fecha": fecha_str, "disponibles": horarios})


@cliente_bp.route("/agendar", methods=["GET", "POST"])
def agendar():
    """Formulario de agendamiento online. GET muestra el formulario, POST lo procesa."""
    servicios = Servicio.query.filter_by(activo=True).all()

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        rut = request.form.get("rut", "").strip()
        telefono = request.form.get("telefono", "").strip()
        email = request.form.get("email", "").strip()
        nombre_mascota = request.form.get("nombre_mascota", "").strip()
        especie = request.form.get("especie", "Perro")
        raza = request.form.get("raza", "").strip()
        servicio_id = request.form.get("servicio_id", type=int)
        fecha_hora_str = request.form.get("fecha_hora", "").strip()
        notas = request.form.get("notas", "").strip()
        detalles = request.form.get("detalles_servicio", "").strip()
        canal = request.form.get("canal_notificacion", "whatsapp")

        # Combinar detalles del servicio con notas generales
        notas_completas = ""
        if detalles:
            notas_completas = f"[Detalles del servicio] {detalles}"
        if notas:
            notas_completas = f"{notas_completas}\n{notas}".strip() if notas_completas else notas

        if canal not in ("whatsapp", "telegram"):
            canal = "whatsapp"

        def _render_con_valores(error_msg: str):
            flash(error_msg, "danger")
            return render_template(
                "cliente/agendar.html",
                servicios=servicios,
                form_data={
                    "nombre": nombre,
                    "rut": rut,
                    "telefono": telefono,
                    "email": email,
                    "nombre_mascota": nombre_mascota,
                    "especie": especie,
                    "raza": raza,
                    "servicio_id": servicio_id,
                    "fecha_hora": fecha_hora_str,
                    "notas": notas,
                    "detalles_servicio": detalles,
                    "canal_notificacion": canal,
                },
            )

        if not all([nombre, rut, telefono, nombre_mascota, servicio_id, fecha_hora_str]):
            return _render_con_valores("Todos los campos marcados son obligatorios.")

        try:
            fecha_hora = datetime.strptime(fecha_hora_str, "%Y-%m-%dT%H:%M")
        except ValueError:
            return _render_con_valores("Formato de fecha y hora inválido.")

        if fecha_hora <= datetime.now():
            return _render_con_valores("La cita debe ser programada a futuro.")

        try:
            cliente = Cliente.query.filter_by(rut=rut).first()
            if not cliente:
                cliente = Cliente(nombre=nombre, rut=rut, telefono=telefono, email=email)
                db.session.add(cliente)
                db.session.flush()
            else:
                cliente.nombre = nombre
                cliente.telefono = telefono
                if email:
                    cliente.email = email

            mascota = Mascota(
                cliente_id=cliente.id,
                nombre=nombre_mascota,
                especie=especie,
                raza=raza or None,
            )
            db.session.add(mascota)
            db.session.flush()

            nueva_cita = citas_service.crear_cita(
                cliente_id=cliente.id,
                mascota_id=mascota.id,
                servicio_id=servicio_id,
                fecha_hora_inicio=fecha_hora,
                notas_cliente=notas_completas or None,
                canal_notificacion=canal,
            )

            db.session.commit()
            logger.info(f"Cita #{nueva_cita.id} agendada para '{cliente.nombre}' ({mascota.nombre}).")

            # Si eligió Telegram → página de confirmación con pasos de vinculación
            if canal == "telegram":
                return redirect(url_for(
                    "cliente.confirmacion_telegram",
                    cita_id=nueva_cita.id,
                ))

            flash(
                f"¡Cita solicitada exitosamente! "
                f"Te confirmaremos por WhatsApp el "
                f"{nueva_cita.fecha_hora_inicio.strftime('%d/%m/%Y a las %H:%M')} hrs.",
                "success",
            )
            return redirect(url_for("cliente.inicio"))

        except citas_service.CitaConflictoError as e:
            db.session.rollback()
            return _render_con_valores(str(e))
        except ValueError as e:
            db.session.rollback()
            return _render_con_valores(f"Error en los datos ingresados: {str(e)}")
        except Exception as e:
            db.session.rollback()
            current_app.logger.exception("Error inesperado al agendar cita: %s", e)
            return _render_con_valores("Ocurrió un error inesperado al procesar su solicitud. Intente nuevamente.")

    return render_template("cliente/agendar.html", servicios=servicios)


@cliente_bp.route("/confirmacion-telegram/<int:cita_id>")
def confirmacion_telegram(cita_id: int):
    """Página de éxito para citas con canal Telegram: muestra pasos de vinculación."""
    cita = db.get_or_404(Cita, cita_id)
    if cita.canal_notificacion != "telegram":
        return redirect(url_for("cliente.inicio"))

    link_bot = telegram_service.generar_link_bot_telegram(cita)
    return render_template(
        "cliente/confirmacion_telegram.html",
        cita=cita,
        link_bot=link_bot,
    )


@cliente_bp.route("/chat", methods=["GET", "POST"])
def chat():
    """Interfaz de chat para consultas del cliente."""
    return render_template("cliente/chat.html")


@cliente_bp.route("/chat/iniciar", methods=["POST"])
def chat_iniciar():
    """API: Inicia una nueva conversación con el bot o asesor."""
    data = request.get_json(silent=True) or request.form
    nombre = (data.get("nombre") or "").strip()
    asunto = (data.get("asunto") or "Consulta general").strip()

    if not nombre:
        return jsonify({"error": "El nombre es requerido."}), 400

    conv = chat_service.iniciar_conversacion(
        asunto=asunto,
        nombre_visitante=nombre,
        telefono_visitante=data.get("telefono", "").strip(),
    )

    return jsonify({"conversacion_id": conv.id, "mensaje": "Conversación iniciada."})


@cliente_bp.route("/chat/<int:conv_id>/enviar", methods=["POST"])
def chat_enviar(conv_id: int):
    """API: Envía un mensaje del cliente y obtiene respuesta automática si coincide con FAQs."""
    conv = db.session.get(Conversacion, conv_id)
    if not conv:
        return jsonify({"error": f"Conversación #{conv_id} no encontrada."}), 404

    data = request.get_json(silent=True) or request.form
    texto = (data.get("mensaje") or "").strip()

    if not texto:
        return jsonify({"error": "El mensaje no puede estar vacío."}), 400

    resultado = chat_service.procesar_mensaje_cliente(conv_id, texto)

    return jsonify({
        "mensaje_enviado": True,
        "respuesta_automatica": resultado["respuesta_automatica"],
        "requiere_admin": resultado["requiere_atencion_admin"],
        "mensaje_espera": (
            "Su consulta ha sido registrada. Un asesor le responderá a la brevedad."
            if resultado["requiere_atencion_admin"] else None
        ),
    })


# ── IA Previsualización de Peinado ──────────────────────────────────────────

@cliente_bp.route("/peinado-ia/preview", methods=["POST"])
def peinado_preview():
    """
    API: Genera una previsualización del peinado sobre la foto de la mascota.

    Form-data esperado:
      - foto:                archivo imagen (jpg/png/webp, máx 10 MB)
      - descripcion_peinado: texto libre con el estilo deseado
      - especie:             'Perro' | 'Gato' | 'Otro' (opcional, default Perro)
      - raza:                texto libre (opcional)
      - quality:             'low' | 'medium' | 'high' (opcional, default medium)

    Respuesta JSON:
      { imagen_b64: str|null, error: str|null }
    """
    foto = request.files.get("foto")
    descripcion_peinado = request.form.get("descripcion_peinado", "").strip()
    especie = request.form.get("especie", "Perro").strip()
    raza = request.form.get("raza", "").strip()
    quality = request.form.get("quality", "medium").strip()

    # Validaciones básicas
    if not foto or foto.filename == "":
        return jsonify({"error": "Debes subir una foto de tu mascota.", "imagen_b64": None}), 400

    if not descripcion_peinado:
        return jsonify({"error": "Debes describir el peinado que deseas.", "imagen_b64": None}), 400

    if len(descripcion_peinado) > 300:
        return jsonify({"error": "La descripción no puede superar los 300 caracteres.", "imagen_b64": None}), 400

    # Límite de tamaño: 10 MB
    foto.seek(0, 2)
    size = foto.tell()
    foto.seek(0)
    if size > 10 * 1024 * 1024:
        return jsonify({"error": "La foto no debe superar los 10 MB.", "imagen_b64": None}), 400

    # Validar extensión
    ext = (foto.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in {"jpg", "jpeg", "png", "webp", "gif"}:
        return jsonify({"error": "Formato de imagen no soportado. Usa JPG, PNG o WebP.", "imagen_b64": None}), 400

    if quality not in {"low", "medium", "high"}:
        quality = "medium"

    image_bytes = foto.read()
    resultado = peinado_ia_service.generar_preview_peinado(
        image_bytes=image_bytes,
        descripcion_peinado=descripcion_peinado,
        especie=especie,
        raza=raza,
        quality=quality,
    )

    if resultado.get("error"):
        return jsonify(resultado), 500

    return jsonify(resultado)
