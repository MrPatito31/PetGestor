/**
 * reporte.js — Lógica de la vista de Reporte Financiero:
 * - Botón de impresión / exportación PDF.
 * - Accesos rápidos de rangos de fecha (este mes, mes anterior, últimos 30 días).
 * - Animación de ancho en barras de distribución por método de pago.
 */

(function () {
    "use strict";

    document.addEventListener('DOMContentLoaded', () => {
        // Botón de impresión
        const btnPrint = document.getElementById('btn-print-reporte');
        if (btnPrint) {
            btnPrint.addEventListener('click', () => window.print());
        }

        // Accesos rápidos de fechas
        const inputDesde = document.getElementById('f-desde');
        const inputHasta = document.getElementById('f-hasta');

        document.querySelectorAll('.quick-btn[data-range]').forEach(btn => {
            btn.addEventListener('click', () => {
                const hoy = new Date();
                const range = btn.dataset.range;
                let dInicio = null;
                let dFin = null;

                if (range === 'este-mes') {
                    dInicio = new Date(hoy.getFullYear(), hoy.getMonth(), 1);
                    dFin = hoy;
                } else if (range === 'mes-anterior') {
                    const mesAnt = new Date(hoy.getFullYear(), hoy.getMonth(), 0);
                    dInicio = new Date(mesAnt.getFullYear(), mesAnt.getMonth(), 1);
                    dFin = mesAnt;
                } else if (range === 'ultimos-30') {
                    dFin = hoy;
                    dInicio = new Date();
                    dInicio.setDate(hoy.getDate() - 30);
                }

                if (dInicio && dFin && inputDesde && inputHasta) {
                    inputDesde.value = dInicio.toISOString().slice(0, 10);
                    inputHasta.value = dFin.toISOString().slice(0, 10);
                    const form = btn.closest('form');
                    if (form) form.submit();
                }
            });
        });

        // Barras por método de pago
        document.querySelectorAll('.metodo-bar-fill[data-pct]').forEach(el => {
            const pct = Math.min(100, Math.max(0, parseFloat(el.dataset.pct) || 0));
            el.style.width = pct + '%';
        });
    });
})();
