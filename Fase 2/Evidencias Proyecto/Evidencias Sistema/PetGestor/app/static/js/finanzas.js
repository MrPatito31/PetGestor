/**
 * finanzas.js — Lógica del panel de Finanzas:
 * - Gráfico de evolución mensual con Chart.js (modo barras / línea).
 * - Modales accesibles (abrir, cerrar, clic exterior, Escape).
 * - Precarga de fecha en formularios.
 * - Animación de contadores en KPIs.
 */

(function () {
    "use strict";

    /* ── 1. Gráfico de evolución mensual ──────────────────────── */
    let chartInstance = null;
    let diasData = [];

    function buildChartConfig(mode) {
        const labels    = diasData.map(d => d.fecha ? d.fecha.slice(5) : '');
        const ingresos  = diasData.map(d => d.ingresos || 0);
        const egresos   = diasData.map(d => d.egresos  || 0);
        const ganancias = diasData.map(d => d.ganancia || 0);

        const baseDatasets = [
            {
                label: 'Ingresos',
                data: ingresos,
                backgroundColor: mode === 'line' ? 'rgba(16,185,129,.15)' : 'rgba(16,185,129,.75)',
                borderColor: '#10b981',
                borderRadius: 4,
                fill: mode === 'line',
                tension: 0.4,
                pointRadius: mode === 'line' ? 3 : 0,
                pointBackgroundColor: '#10b981',
                borderWidth: mode === 'line' ? 2 : 0,
                order: 2,
                type: mode,
            },
            {
                label: 'Egresos',
                data: egresos,
                backgroundColor: mode === 'line' ? 'rgba(239,68,68,.12)' : 'rgba(239,68,68,.75)',
                borderColor: '#ef4444',
                borderRadius: 4,
                fill: mode === 'line',
                tension: 0.4,
                pointRadius: mode === 'line' ? 3 : 0,
                pointBackgroundColor: '#ef4444',
                borderWidth: 2,
                order: 2,
                type: mode,
            },
            {
                label: 'Neto',
                data: ganancias,
                type: 'line',
                borderColor: '#6366f1',
                backgroundColor: 'rgba(99,102,241,.1)',
                fill: true,
                tension: 0.4,
                pointRadius: 3,
                pointBackgroundColor: '#6366f1',
                borderWidth: 2,
                order: 1,
            },
        ];

        return {
            type: mode === 'line' ? 'line' : 'bar',
            data: { labels, datasets: baseDatasets },
            options: {
                responsive: true,
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: {
                        position: 'top',
                        labels: { usePointStyle: true, font: { size: 11 }, padding: 14 },
                    },
                    tooltip: {
                        callbacks: {
                            label: c => `${c.dataset.label}: $${(c.parsed.y || 0).toLocaleString('es-CL')}`,
                        },
                    },
                },
                scales: {
                    x: { grid: { display: false } },
                    y: {
                        ticks: { callback: v => '$' + Number(v).toLocaleString('es-CL') },
                        grid: { color: 'rgba(100,116,139,.1)' },
                    },
                },
            },
        };
    }

    function initChart(mode) {
        const dataEl = document.getElementById('dias-data');
        const canvas = document.getElementById('chartFinanzas');
        if (!dataEl || !canvas || typeof Chart === 'undefined') return;

        try {
            diasData = JSON.parse(dataEl.textContent || '[]');
        } catch (err) {
            console.error('Error parseando datos para el gráfico:', err);
            return;
        }

        if (!Array.isArray(diasData) || diasData.length === 0) return;

        if (chartInstance) {
            chartInstance.destroy();
        }

        const ctx = canvas.getContext('2d');
        if (!ctx) return;

        chartInstance = new Chart(ctx, buildChartConfig(mode || 'bar'));
    }

    /* ── 2. Tabs del gráfico ─────────────────────────────────── */
    function initChartTabs() {
        const tabs = document.querySelectorAll('.chart-tab');
        tabs.forEach(tab => {
            tab.addEventListener('click', () => {
                tabs.forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
                initChart(tab.dataset.chartMode || 'bar');
            });
        });
    }

    /* ── 3. Modales ─────────────────────────────────────────── */
    function openModal(id) {
        const modal = document.getElementById(id);
        if (modal) {
            modal.classList.add('open');
            const firstInput = modal.querySelector('input:not([type="hidden"]):not([type="radio"]), select, textarea');
            if (firstInput) firstInput.focus();
        }
    }

    function closeModal(id) {
        const modal = document.getElementById(id);
        if (modal) modal.classList.remove('open');
    }

    function closeAllModals() {
        document.querySelectorAll('.modal-overlay.open').forEach(m => m.classList.remove('open'));
    }

    /* ── 4. Contador animado para KPIs ──────────────────────── */
    function animateCounters() {
        const els = document.querySelectorAll('.kpi-value, .ueb-card-value');
        els.forEach(el => {
            const text = el.textContent.trim();
            const match = text.match(/^\$?([\d.]+)/);
            if (!match) return;
            const target = parseFloat(match[1].replace(/\./g, ''));
            if (isNaN(target) || target === 0) return;

            const prefix = text.startsWith('$') ? '$' : '';
            const suffix = text.includes('%') ? '%' : '';
            let start = 0;
            const duration = 600;
            const step = target / (duration / 16);
            const isMinus = el.classList.contains('monto-egr') || text.startsWith('-');

            const timer = setInterval(() => {
                start = Math.min(start + step, target);
                el.textContent = prefix + (isMinus ? '-' : '') + Math.round(start).toLocaleString('es-CL') + suffix;
                if (start >= target) clearInterval(timer);
            }, 16);
        });
    }

    /* ── 5. Init ─────────────────────────────────────────────── */
    document.addEventListener('DOMContentLoaded', () => {
        initChart('bar');
        initChartTabs();
        animateCounters();

        // Aplicar ancho de la barra de flujo desde data-pct (evita linter inline-style)
        document.querySelectorAll('.flujo-bar-fill[data-pct]').forEach(el => {
            const pct = Math.min(100, Math.max(0, parseFloat(el.dataset.pct) || 50));
            el.style.width = pct + '%';
        });

        // Botones abrir/cerrar modal
        document.querySelectorAll('[data-modal-open]').forEach(btn => {
            btn.addEventListener('click', () => openModal(btn.getAttribute('data-modal-open')));
        });
        document.querySelectorAll('[data-modal-close]').forEach(btn => {
            btn.addEventListener('click', () => closeModal(btn.getAttribute('data-modal-close')));
        });
        document.querySelectorAll('.modal-overlay').forEach(el => {
            el.addEventListener('click', e => { if (e.target === el) el.classList.remove('open'); });
        });
        document.addEventListener('keydown', e => { if (e.key === 'Escape') closeAllModals(); });

        // Precargar fecha
        const hoy = new Date().toISOString().slice(0, 10);
        ['ing-fecha', 'egr-fecha'].forEach(id => {
            const el = document.getElementById(id);
            if (el && !el.value) el.value = hoy;
        });

        // Toggle edición de comisión
        const btnEdit    = document.getElementById('btn-edit-pct');
        const btnCancel  = document.getElementById('btn-cancel-pct');
        const formPct    = document.getElementById('form-pct');
        const pctDisplay = document.getElementById('pct-display');

        if (btnEdit && formPct) {
            btnEdit.addEventListener('click', () => {
                formPct.classList.add('is-open');
                if (pctDisplay) pctDisplay.classList.add('ueb-hidden');
                btnEdit.classList.add('ueb-hidden');
                const inp = document.getElementById('input-pct');
                if (inp) inp.focus();
            });
        }
        if (btnCancel && formPct) {
            btnCancel.addEventListener('click', () => {
                formPct.classList.remove('is-open');
                if (pctDisplay) pctDisplay.classList.remove('ueb-hidden');
                if (btnEdit) btnEdit.classList.remove('ueb-hidden');
            });
        }
    });
})();
