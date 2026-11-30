/**
 * confirmacion_telegram.js — Lógica de la página de confirmación y vinculación de Telegram:
 * - Copiado de enlace directo al portapapeles.
 * - Polling periódico para detectar vinculación y actualizar la UI automáticamente.
 */

(function () {
    "use strict";

    // ── 1. Copiar enlace directo al portapapeles ─────────────
    const btnCopiar = document.getElementById("btn-copiar-enlace-tg");
    const linkEl = document.getElementById("tg-direct-link");

    if (btnCopiar && linkEl) {
        btnCopiar.addEventListener("click", () => {
            const texto = linkEl.textContent.trim();
            if (!texto) return;

            const feedback = () => {
                const prev = btnCopiar.textContent;
                btnCopiar.textContent = "¡Copiado!";
                setTimeout(() => {
                    btnCopiar.textContent = prev;
                }, 1800);
            };

            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(texto)
                    .then(feedback)
                    .catch(() => {
                        window.prompt("Copia el siguiente enlace:", texto);
                    });
            } else {
                window.prompt("Copia el siguiente enlace:", texto);
            }
        });
    }

    // ── 2. Polling de vinculación automática ─────────────────
    const cardSection = document.getElementById("tg-card-section");
    const estadoUrl = cardSection?.dataset.estadoUrl;

    if (cardSection && estadoUrl) {
        let poller = setInterval(() => {
            fetch(estadoUrl)
                .then(res => res.json())
                .then(data => {
                    if (data.telegram_vinculado) {
                        clearInterval(poller);
                        cardSection.innerHTML = `
                            <div class="tg-success-box">
                                <div class="tg-success-icon">🎉</div>
                                <div class="confirm-card-title tg-success-title">¡Telegram vinculado con éxito!</div>
                                <p class="tg-success-text">
                                    Tu cuenta ha quedado conectada. Ya puedes cerrar esta ventana o volver al inicio.
                                </p>
                            </div>
                        `;
                    }
                })
                .catch(() => { /* silencioso */ });
        }, 4000);
    }
})();
