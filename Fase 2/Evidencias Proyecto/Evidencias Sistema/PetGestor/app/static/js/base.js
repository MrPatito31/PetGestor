/**
 * base.js — Comportamiento global de navegación y control de modo oscuro.
 */
(function () {
    "use strict";

    // ── Modo oscuro ──────────────────────────────────────────
    const btn = document.getElementById('darkToggle');
    const icon = document.getElementById('darkIcon');
    const html = document.documentElement;

    function updateThemeIcon() {
        if (!icon) return;
        const dark = html.classList.contains('dark');
        icon.textContent = dark ? '☀️' : '🌙';
    }
    updateThemeIcon();

    if (btn) {
        btn.addEventListener('click', () => {
            html.classList.toggle('dark');
            localStorage.setItem('theme', html.classList.contains('dark') ? 'dark' : 'light');
            updateThemeIcon();
        });
    }

    // ── Menú hamburguesa móvil ───────────────────────────────
    const hamburger = document.getElementById('navHamburger');
    const navLinks = document.getElementById('navLinks');
    const backdrop = document.getElementById('navBackdrop');

    function toggleMenu(forceOpen) {
        if (!navLinks || !hamburger) return;
        const isOpen = (forceOpen !== undefined) ? forceOpen : !navLinks.classList.contains('is-open');
        navLinks.classList.toggle('is-open', isOpen);
        hamburger.classList.toggle('is-open', isOpen);
        if (backdrop) {
            backdrop.classList.toggle('is-open', isOpen);
        }
        hamburger.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        hamburger.setAttribute('aria-label', isOpen ? 'Cerrar menú' : 'Abrir menú');
        document.body.classList.toggle('nav-open', isOpen);
    }

    if (hamburger && navLinks) {
        hamburger.addEventListener('click', (e) => {
            e.stopPropagation();
            toggleMenu();
        });

        if (backdrop) {
            backdrop.addEventListener('click', () => {
                toggleMenu(false);
            });
        }

        // Cerrar al pulsar un link
        navLinks.querySelectorAll('a').forEach((link) => {
            link.addEventListener('click', () => {
                toggleMenu(false);
            });
        });

        // Cerrar con Escape
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && navLinks.classList.contains('is-open')) {
                toggleMenu(false);
            }
        });

        // Cerrar si la pantalla se expande a escritorio
        window.addEventListener('resize', () => {
            if (window.innerWidth > 860 && navLinks.classList.contains('is-open')) {
                toggleMenu(false);
            }
        });
    }
})();
