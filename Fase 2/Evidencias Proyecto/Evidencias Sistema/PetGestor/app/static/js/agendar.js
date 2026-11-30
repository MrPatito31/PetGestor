/**
 * agendar.js — Lógica de la página de agendamiento de citas:
 * - Sugerencias dinámicas y contador según el tipo de servicio seleccionado.
 * - Previsualización IA de estilos de peinado (carga de imagen, drag & drop, llamada a API).
 */

/* ── Detalles del servicio: aparece al seleccionar y adapta ejemplos ── */
(function () {
    "use strict";

    // Sugerencias contextuales según palabras clave en el nombre del servicio
    const SUGERENCIAS = {
        corte: {
            hint: "Ej: corte de pelo",
            placeholder: "Ej: Corte tipo osito, pelo corto en cuerpo y esponjoso en cabeza y patas...",
            ejemplos: "Corte largo, corte tipo osito, estilo raza, largo con tijera, rasurado completo..."
        },
        baño: {
            hint: "Ej: tipo de baño",
            placeholder: "Ej: Baño con shampoo medicado, secado y cepillado. Pelo largo sin corte...",
            ejemplos: "Shampoo antipulgas, shampoo hidratante, secado con/sin corte, cepillado especial..."
        },
        peinado: {
            hint: "Ej: estilo de peinado",
            placeholder: "Ej: Peinado tipo show, trenzas, moño, cola de caballo, cepillado antiestático...",
            ejemplos: "Cola, moño, trenzas, cepillado, estilo concurso, con/sin accesorios..."
        },
        uña: {
            hint: "Ej: uñas",
            placeholder: "Ej: Corte de uñas corto, con lima, todas las patas...",
            ejemplos: "Solo corte, corte + lima, solo patas delanteras..."
        },
        dental: {
            hint: "Ej: limpieza dental",
            placeholder: "Ej: Limpieza superficial, con pasta especial, revisión de encías...",
            ejemplos: "Limpieza estándar, con pasta de sabor, revisión encías..."
        },
    };

    const DEFAULT_SUGERENCIA = {
        hint: "",
        placeholder: "Describe con detalle cómo quieres el servicio para tu mascota...",
        ejemplos: "Sé lo más específico posible: estilo, largo, técnica o cualquier preferencia especial."
    };

    function detectarTipo(nombreServicio) {
        const n = nombreServicio.toLowerCase();
        for (const [clave, sug] of Object.entries(SUGERENCIAS)) {
            if (n.includes(clave)) return sug;
        }
        return DEFAULT_SUGERENCIA;
    }

    const select = document.getElementById("selectServicio");
    const wrap = document.getElementById("detallesWrap");
    const textarea = document.getElementById("detalles_servicio");
    const hintEl = document.getElementById("detallesHint");
    const ejemplosEl = document.getElementById("detallesEjemplos");
    const countEl = document.getElementById("detallesCount");

    if (!select || !wrap || !textarea) return;

    function actualizarPanel() {
        const opt = select.options[select.selectedIndex];
        if (!opt || !opt.value) {
            wrap.style.display = "none";
            return;
        }
        const sug = detectarTipo(opt.text);
        if (hintEl) hintEl.textContent = sug.hint ? " — " + sug.hint : "";
        textarea.placeholder = sug.placeholder;
        if (ejemplosEl) ejemplosEl.textContent = sug.ejemplos;
        wrap.style.display = "block";
        // Scroll suave al campo
        wrap.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    select.addEventListener("change", actualizarPanel);

    textarea.addEventListener("input", function () {
        if (countEl) countEl.textContent = this.value.length;
    });

    // Si ya hay un valor seleccionado (ej: volver al form tras error)
    if (select.value) actualizarPanel();
})();

/* ── Previsualización IA de Peinado ─────────────────────────── */
(function () {
    "use strict";

    // --- Estado ---
    let archivoFoto = null;
    let imagenOriginalB64 = null;

    const $ = id => document.getElementById(id);

    const section = $("peinadoIaSection");
    const previewUrl = section?.dataset.previewUrl || "/cliente/agendar/peinado-preview";

    // --- Contador de caracteres ---
    const textarea = $("descripcionPeinado");
    const charCount = $("charCount");
    if (textarea && charCount) {
        textarea.addEventListener("input", () => {
            charCount.textContent = textarea.value.length;
            actualizarBoton();
        });
    }

    // --- Manejo de archivo ---
    const inputFoto = $("fotoMascota");
    if (inputFoto) {
        inputFoto.addEventListener("change", function () {
            const file = this.files[0];
            if (!file) return;
            if (file.size > 10 * 1024 * 1024) {
                mostrarError("La imagen supera los 10 MB. Elige una más pequeña.");
                return;
            }
            cargarFoto(file);
        });
    }

    function cargarFoto(file) {
        archivoFoto = file;
        const reader = new FileReader();
        reader.onload = e => {
            imagenOriginalB64 = e.target.result;
            const img = $("fotoPreviewOrig");
            if (img) {
                img.src = imagenOriginalB64;
                img.style.display = "block";
            }
            const lbl = $("fotoLabel");
            if (lbl) lbl.style.display = "none";
            actualizarBoton();
        };
        reader.readAsDataURL(file);
    }

    // Drag & drop
    const zone = $("fotoUploadZone");
    if (zone) {
        zone.addEventListener("dragover", e => { e.preventDefault(); zone.classList.add("drag-over"); });
        zone.addEventListener("dragleave", () => zone.classList.remove("drag-over"));
        zone.addEventListener("drop", e => {
            e.preventDefault();
            zone.classList.remove("drag-over");
            const f = e.dataTransfer.files[0];
            if (f) cargarFoto(f);
        });
    }

    function actualizarBoton() {
        const btn = $("btnGenerarPeinado");
        const desc = textarea ? textarea.value.trim() : "";
        if (btn) btn.disabled = !(archivoFoto && desc.length > 0);
    }

    // --- Generar preview ---
    const btnGen = $("btnGenerarPeinado");
    if (btnGen) btnGen.addEventListener("click", generarPreview);

    const btnReset = $("btnNuevoIntento");
    if (btnReset) btnReset.addEventListener("click", resetUI);

    function generarPreview() {
        const desc = textarea ? textarea.value.trim() : "";
        const especie = document.querySelector("select[name='especie']")?.value || "Perro";
        const raza = document.querySelector("input[name='raza']")?.value || "";

        if (!archivoFoto || !desc) return;

        // Mostrar spinner
        const lbl = $("btnAiLabel");
        const spn = $("btnAiSpinner");
        const res = $("peinadoResultado");
        const err = $("peinadoError");
        const btn = $("btnGenerarPeinado");

        if (lbl) lbl.style.display = "none";
        if (spn) spn.style.display = "inline-block";
        if (btn) btn.disabled = true;
        if (res) res.style.display = "none";
        if (err) err.style.display = "none";

        const fd = new FormData();
        fd.append("foto", archivoFoto);
        fd.append("descripcion_peinado", desc);
        fd.append("especie", especie);
        fd.append("raza", raza);
        fd.append("quality", "medium");

        fetch(previewUrl, { method: "POST", body: fd })
            .then(r => r.json())
            .then(data => {
                if (data.error) {
                    mostrarError(data.error);
                } else {
                    mostrarResultado(data.imagen_b64);
                }
            })
            .catch(() => mostrarError("Error de red. Intenta nuevamente."))
            .finally(() => {
                if (lbl) lbl.style.display = "inline";
                if (spn) spn.style.display = "none";
                if (btn) btn.disabled = false;
            });
    }

    function mostrarResultado(b64) {
        const origImg = $("imgOriginalResult");
        const resImg = $("imgResultado");
        const res = $("peinadoResultado");
        const err = $("peinadoError");

        if (origImg) origImg.src = imagenOriginalB64;
        if (resImg) resImg.src = "data:image/png;base64," + b64;
        if (res) {
            res.style.display = "flex";
            res.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
        if (err) err.style.display = "none";
    }

    function mostrarError(msg) {
        const el = $("peinadoError");
        const res = $("peinadoResultado");
        if (el) {
            el.textContent = msg;
            el.style.display = "block";
        }
        if (res) res.style.display = "none";
    }

    function resetUI() {
        const res = $("peinadoResultado");
        const err = $("peinadoError");
        if (res) res.style.display = "none";
        if (err) err.style.display = "none";
        actualizarBoton();
    }

    // ── Visor ampliado (Lightbox) ──
    const lightbox = $("imageLightbox");
    const lightboxImg = $("lightboxImg");
    const lightboxCaption = $("lightboxCaption");
    const lightboxClose = $("lightboxClose");
    const lightboxBackdrop = $("lightboxBackdrop");

    function abrirLightbox(src, caption) {
        if (!lightbox || !lightboxImg || !src) return;
        lightboxImg.src = src;
        if (lightboxCaption) lightboxCaption.textContent = caption || "Vista previa";
        lightbox.classList.add("active");
        lightbox.setAttribute("aria-hidden", "false");
        document.body.style.overflow = "hidden"; // Evita scroll de fondo
    }

    function cerrarLightbox() {
        if (!lightbox) return;
        lightbox.classList.remove("active");
        lightbox.setAttribute("aria-hidden", "true");
        if (lightboxImg) lightboxImg.src = "";
        document.body.style.overflow = "";
    }

    const imgOrig = $("imgOriginalResult");
    const imgRes = $("imgResultado");

    if (imgOrig) {
        imgOrig.closest(".peinado-img-container")?.addEventListener("click", () => {
            abrirLightbox(imgOrig.src, "📷 Foto Original de la Mascota");
        });
    }

    if (imgRes) {
        imgRes.closest(".peinado-img-container")?.addEventListener("click", () => {
            abrirLightbox(imgRes.src, "✨ Previsualización con Peinado IA");
        });
    }

    if (lightboxClose) lightboxClose.addEventListener("click", cerrarLightbox);
    if (lightboxBackdrop) lightboxBackdrop.addEventListener("click", cerrarLightbox);

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && lightbox?.classList.contains("active")) {
            cerrarLightbox();
        }
    });
})();
