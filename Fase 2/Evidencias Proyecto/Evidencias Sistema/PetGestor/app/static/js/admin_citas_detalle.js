/**
 * admin_citas_detalle.js — Lógica de la vista de detalle de cita para el administrador:
 * - Polling de estado de vinculación de Telegram.
 * - Copiado de enlace de vinculación al portapapeles.
 * - Despliegue de panel para reagendar y validación de disponibilidad en tiempo real.
 */

(function () {
    "use strict";

    // ── 1. Polling y comprobación de vinculación de Telegram ─
    const badge = document.getElementById('tg-vinculado-badge');
    const estadoUrl = badge?.dataset.estadoUrl;
    const btnComprobar = document.getElementById('btn-comprobar-tg');

    function comprobarTelegram() {
        if (!estadoUrl) {
            window.location.reload();
            return;
        }
        if (btnComprobar) btnComprobar.textContent = '🔄 Consultando...';

        fetch(estadoUrl)
            .then(r => r.json())
            .then(data => {
                if (btnComprobar) btnComprobar.textContent = '🔄 Comprobar';
                if (data.telegram_vinculado) {
                    if (badge) {
                        badge.textContent = 'Vinculado';
                        badge.className = 'whatsapp-status sent';
                    }
                    const aviso = document.getElementById('tg-aviso');
                    const linkBox = document.getElementById('tg-link-box');
                    if (aviso) aviso.style.display = 'none';
                    if (linkBox) linkBox.style.display = 'none';
                    mostrarToast('¡Telegram vinculado correctamente!');
                    setTimeout(() => window.location.reload(), 1200);
                } else {
                    mostrarToast('Aún no se detecta inicio en Telegram. Pide al cliente presionar Iniciar.');
                }
            })
            .catch(() => {
                if (btnComprobar) btnComprobar.textContent = '🔄 Comprobar';
                mostrarToast('Error al consultar estado de Telegram.');
            });
    }

    if (btnComprobar) {
        btnComprobar.addEventListener('click', comprobarTelegram);
    }

    if (badge && estadoUrl) {
        const aviso = document.getElementById('tg-aviso');
        const linkBox = document.getElementById('tg-link-box');
        let intervalId = null;

        function checkVinculacion() {
            fetch(estadoUrl)
                .then(r => r.json())
                .then(data => {
                    if (data.telegram_vinculado) {
                        badge.textContent = 'Vinculado';
                        badge.className = 'whatsapp-status sent';

                        if (aviso) aviso.style.display = 'none';
                        if (linkBox) linkBox.style.display = 'none';

                        if (intervalId) clearInterval(intervalId);
                        mostrarToast('El cliente vinculó su Telegram correctamente.');
                        setTimeout(() => window.location.reload(), 1200);
                    }
                })
                .catch(() => { /* silencioso */ });
        }

        function mostrarToast(msg) {
            const toast = document.createElement('div');
            toast.className = 'tg-toast';
            toast.textContent = msg;
            document.body.appendChild(toast);
            setTimeout(() => toast.classList.add('tg-toast--show'), 50);
            setTimeout(() => {
                toast.classList.remove('tg-toast--show');
                setTimeout(() => toast.remove(), 400);
            }, 4000);
        }

        intervalId = setInterval(checkVinculacion, 8000);
    }

    // ── 2. Copiar enlace de vinculación ──────────────────────
    const btnCopiar = document.getElementById('btn-copiar-link');
    const inputLink = document.getElementById('tg-link-input');
    const copyOk = document.getElementById('tg-copy-ok');

    if (btnCopiar && inputLink) {
        btnCopiar.addEventListener('click', function () {
            inputLink.select();
            inputLink.setSelectionRange(0, 99999);

            const showFeedback = () => {
                if (copyOk) {
                    copyOk.style.display = 'block';
                    setTimeout(() => { copyOk.style.display = 'none'; }, 2500);
                }
            };

            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(inputLink.value)
                    .then(showFeedback)
                    .catch(() => {
                        document.execCommand('copy');
                        showFeedback();
                    });
            } else {
                document.execCommand('copy');
                showFeedback();
            }
        });
    }

    // ── 3. Reagendar: Toggle panel y verificación de horario ─
    const btnReagendarToggle = document.getElementById('btn-reagendar-toggle');
    const panel = document.getElementById('reagendar-panel');

    if (btnReagendarToggle && panel) {
        const inputFecha = document.getElementById('nueva_fecha_hora');
        const badgeDisp = document.getElementById('disp-badge');
        const btnSubmit = document.getElementById('btn-submit-reagendar');
        const apiUrl = panel.dataset.checkUrl;
        const servicioId = panel.dataset.servicioId;
        const citaId = panel.dataset.citaId;
        let debounceTimer = null;

        btnReagendarToggle.addEventListener('click', function () {
            const abierto = panel.style.display === 'block';
            panel.style.display = abierto ? 'none' : 'block';
            this.textContent = abierto ? 'Modificar fecha / hora' : 'Ocultar';

            if (!abierto && inputFecha && inputFecha.value) {
                verificar(inputFecha.value);
            }
        });

        function setEstado(estado) {
            if (!badgeDisp || !btnSubmit) return;
            badgeDisp.className = 'disp-badge disp-' + estado;
            if (estado === 'idle') { badgeDisp.textContent = '—'; btnSubmit.disabled = true; }
            if (estado === 'checking') { badgeDisp.textContent = 'Verificando…'; btnSubmit.disabled = true; }
            if (estado === 'ok') { badgeDisp.textContent = '✓ Disponible'; btnSubmit.disabled = false; }
            if (estado === 'conflict') { badgeDisp.textContent = '✗ Horario ocupado'; btnSubmit.disabled = true; }
            if (estado === 'error') { badgeDisp.textContent = '! Error'; btnSubmit.disabled = true; }
        }

        function verificar(val) {
            if (!val) { setEstado('idle'); return; }
            if (!apiUrl) return;
            setEstado('checking');
            const url = `${apiUrl}?fecha_hora=${encodeURIComponent(val)}&servicio_id=${encodeURIComponent(servicioId)}&excluir_id=${encodeURIComponent(citaId)}`;
            fetch(url)
                .then(r => r.json())
                .then(data => {
                    if (data.error) { setEstado('error'); return; }
                    setEstado(data.disponible ? 'ok' : 'conflict');
                })
                .catch(() => setEstado('error'));
        }

        if (inputFecha) {
            inputFecha.addEventListener('change', function () {
                clearTimeout(debounceTimer);
                debounceTimer = setTimeout(() => verificar(this.value), 400);
            });
        }
    }
})();
