"""Previsualización de peinado para mascotas con OpenAI."""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
from pathlib import Path
from typing import Optional, TypedDict

from openai import OpenAI
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

# Configuración de rutas y límites
CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "blocked_terms.json"
MAX_IMAGE_DIMENSION = 1024
MAX_TEXT_LENGTH = 300
_CACHED_TERMS: Optional[list[str]] = None


class PreviewResponse(TypedDict):
    imagen_b64: Optional[str]
    error: Optional[str]


class ValidationResult(TypedDict):
    ok: bool
    error: Optional[str]


def _cargar_terminos_bloqueados() -> list[str]:
    """Carga los términos bloqueados desde app/config/blocked_terms.json con caché en memoria."""
    global _CACHED_TERMS
    if _CACHED_TERMS is not None:
        return _CACHED_TERMS

    terminos: list[str] = []
    if CONFIG_PATH.is_file():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    for group in data.values():
                        if isinstance(group, list):
                            terminos.extend([str(t).lower().strip() for t in group if t])
                elif isinstance(data, list):
                    terminos.extend([str(t).lower().strip() for t in data if t])
        except Exception as exc:
            logger.error("No se pudo leer '%s': %s", CONFIG_PATH, exc)

    _CACHED_TERMS = terminos
    return _CACHED_TERMS


def _normalizar_imagen(image_bytes: bytes, max_px: int = MAX_IMAGE_DIMENSION) -> bytes:
    """Valida la integridad de la imagen, la convierte a PNG RGBA y la redimensiona si excede max_px."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img_check:
            img_check.verify()  # Verifica que los bytes correspondan a una imagen real
    except (UnidentifiedImageError, ValueError) as exc:
        raise ValueError("El archivo proporcionado no es una imagen válida.") from exc

    # verify() invalida el objeto original; lo reabrimos para procesarlo
    with Image.open(io.BytesIO(image_bytes)) as img_raw:
        img = img_raw.convert("RGBA")
        if max(img.width, img.height) > max_px:
            img.thumbnail((max_px, max_px), Image.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()


def _verificar_texto_seguro(client: OpenAI, texto: str) -> tuple[bool, Optional[str], Optional[str]]:
    """
    Verifica que el texto de solicitud sea seguro y adecuado.
    Retorna: (es_seguro, texto_limpio, mensaje_error)
    """
    # 1. Limpieza de caracteres de control y normalización de espacios
    limpio = re.sub(r"[\x00-\x1f\x7f]", "", texto).strip()
    limpio = re.sub(r"\s+", " ", limpio)

    if not limpio:
        return False, None, "Debes describir el peinado que deseas para tu mascota."

    if len(limpio) > MAX_TEXT_LENGTH:
        return False, None, f"La descripción no puede superar los {MAX_TEXT_LENGTH} caracteres."

    texto_lower = limpio.lower()

    # 2. Términos configurados externamente (inyección de prompts, términos prohibidos)
    for termino in _cargar_terminos_bloqueados():
        if termino and termino in texto_lower:
            logger.warning("Solicitud rechazada por término prohibido: '%s'", termino)
            return False, None, "La descripción contiene términos no permitidos para el peinado."

    # 3. Moderación semántica vía OpenAI Moderation API (gratuita)
    try:
        mod = client.moderations.create(input=limpio)
        if mod.results and mod.results[0].flagged:
            logger.warning("Solicitud bloqueada por OpenAI Moderation API: '%s'", limpio)
            return False, None, "La descripción no cumple con las políticas de contenido y seguridad."
    except Exception as exc:
        logger.warning("Fallo en OpenAI Moderation API (se omite moderación remota): %s", exc)

    return True, limpio, None


def _validar_imagen_con_vision(client: OpenAI, png_bytes: bytes) -> ValidationResult:
    """
    Analiza la imagen con gpt-4o-mini (detail: low) para garantizar:
      - Presencia obligatoria de una mascota.
      - Ausencia de personas o rostros humanos.
      - Ausencia de contenido inapropiado.
    """
    b64_img = base64.b64encode(png_bytes).decode("utf-8")

    prompt_sistema = (
        "You are a strict safety and content validator for a pet grooming app. "
        "Analyze the provided image and respond ONLY with a raw JSON object (no markdown, no extra text).\n"
        "Required format:\n"
        "{\n"
        '  "has_pet": boolean,       // true if an animal that could be groomed (dog, cat, rabbit, etc.) is visible\n'
        '  "has_person": boolean,    // true if ANY human face, hand, body or person is visible\n'
        '  "inappropriate": boolean  // true if nudity, gore, violence, weapons or explicit content is present\n'
        "}\n"
        "Strict rules: If any human is visible in any form, set has_person=true. If no clear pet is present, set has_pet=false."
    )

    mensajes = [
        {"role": "system", "content": prompt_sistema},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Validate this image."},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/png;base64,{b64_img}",
                        "detail": "low",
                    },
                },
            ],
        },
    ]

    try:
        res = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=mensajes,
            max_tokens=80,
            temperature=0,
        )
        contenido = (res.choices[0].message.content or "").strip()

        match = re.search(r"\{.*\}", contenido, re.DOTALL)
        if not match:
            logger.warning("Respuesta inesperada del validador de visión: %s", contenido)
            return {"ok": False, "error": "No se pudo verificar la imagen. Intenta con otra foto."}

        datos = json.loads(match.group())
        if datos.get("inappropriate"):
            return {"ok": False, "error": "La imagen contiene contenido inapropiado y no puede ser procesada."}

        if datos.get("has_person"):
            return {
                "ok": False,
                "error": "La imagen contiene personas. Esta función es exclusiva para mascotas 🐾. Sube una foto solo de tu mascota.",
            }

        if not datos.get("has_pet"):
            return {
                "ok": False,
                "error": "No se detectó ninguna mascota en la imagen. Por favor sube una foto clara de tu perro, gato u otra mascota.",
            }

        return {"ok": True, "error": None}

    except Exception as exc:  # noqa: BLE001
        logger.error("Error en validación visual con gpt-4o-mini: %s", exc)
        return {"ok": False, "error": "No se pudo verificar la imagen en este momento. Intenta nuevamente."}


def _construir_prompt(descripcion_peinado: str, especie: str, raza: str) -> str:
    """Construye un prompt en inglés estructurado y restringido para edición de imagen."""
    especie_en = "cat" if "gato" in especie.lower() else "dog"
    raza_en = raza.strip() if raza else especie_en

    return (
        f"Professional pet grooming studio photo of a {raza_en} {especie_en}. "
        f"Apply ONLY this grooming haircut style to the pet's fur: \"{descripcion_peinado}\". "
        f"CRITICAL INSTRUCTIONS: Keep the pet's exact face, physical identity, colors and markings from the original photo. "
        f"Do NOT add humans, accessories or change the background. Studio lighting, clean neutral background, photorealistic."
    )


def generar_preview_peinado(
    image_bytes: bytes,
    descripcion_peinado: str,
    especie: str = "Perro",
    raza: str = "",
    quality: str = "medium",  # Mantenido por retrocompatibilidad de firma
) -> PreviewResponse:
    """
    Genera la previsualización del peinado sobre la foto de la mascota.
    Retorna un diccionario con 'imagen_b64' o 'error'.
    """
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        logger.error("OPENAI_API_KEY no configurada.")
        return {"imagen_b64": None, "error": "Servicio de IA no configurado. Contacta al administrador."}

    client = OpenAI(api_key=api_key)

    # 1. Validación y sanitización del texto
    es_seguro, descripcion_limpia, error_texto = _verificar_texto_seguro(client, descripcion_peinado)
    if not es_seguro or not descripcion_limpia:
        return {"imagen_b64": None, "error": error_texto}

    # 2. Validación de formato y procesamiento de imagen
    try:
        png_bytes = _normalizar_imagen(image_bytes)
    except ValueError as val_err:
        return {"imagen_b64": None, "error": str(val_err)}
    except Exception as exc:
        logger.error("Error al normalizar imagen: %s", exc)
        return {"imagen_b64": None, "error": "Error al procesar la imagen. Intenta con otro archivo."}

    # 3. Validación de contenido con visión
    val_vis = _validar_imagen_con_vision(client, png_bytes)
    if not val_vis["ok"]:
        return {"imagen_b64": None, "error": val_vis["error"]}

    # 4. Generación con modelo de imagen
    try:
        prompt = _construir_prompt(descripcion_limpia, especie, raza)
        response = client.images.edit(
            model="gpt-image-1.5",
            image=("mascota.png", png_bytes, "image/png"),
            prompt=prompt,
            n=1,
            size="1024x1024",
        )

        b64 = response.data[0].b64_json
        logger.info("Previsualización generada exitosamente.")
        return {"imagen_b64": b64, "error": None}

    except Exception as exc:  # noqa: BLE001
        logger.error("Error al generar imagen con OpenAI: %s", exc)
        return {"imagen_b64": None, "error": "Ocurrió un error al generar la imagen. Por favor intenta nuevamente."}
