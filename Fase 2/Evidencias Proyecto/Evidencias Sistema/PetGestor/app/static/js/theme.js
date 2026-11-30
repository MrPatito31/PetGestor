/**
 * theme.js — Detección temprana del modo oscuro para prevenir parpadeo (FOUC)
 * y activación no bloqueante de la hoja de estilos de Google Fonts.
 */
(function () {
    "use strict";
    if (localStorage.getItem('theme') === 'dark') {
        document.documentElement.classList.add('dark');
    }

    const gf = document.getElementById('googleFontsLink');
    if (gf) {
        if (gf.sheet) {
            gf.media = 'all';
        } else {
            gf.addEventListener('load', () => {
                gf.media = 'all';
            });
        }
    }
})();
