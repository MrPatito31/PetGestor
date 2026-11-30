/**
 * chat_cliente.js — Canal de consultas en vivo para clientes:
 * - Inicio de sesión de conversación con el asistente virtual o administrador.
 * - Envío y recepción de mensajes con renderizado seguro contra XSS (textContent).
 * - Manejo de estados de carga y control de pulsaciones de teclado.
 */

(function () {
    "use strict";

    let convId = null;
    let enviando = false;

    /**
     * Agrega una burbuja de mensaje al contenedor del chat de forma segura (sin innerHTML).
     * @param {string} texto - Contenido textual del mensaje.
     * @param {'cliente' | 'sistema' | 'admin'} origen - Rol del emisor.
     */
    function agregarMensaje(texto, origen) {
        const box = document.getElementById('chat-box');
        if (!box) return;

        const div = document.createElement('div');
        div.classList.add('chat-bubble', origen);

        const etiqueta = origen === 'cliente' ? 'Usted'
            : origen === 'sistema' ? 'Asistente'
            : 'Administrador';

        const small = document.createElement('small');
        small.textContent = etiqueta;

        const p = document.createElement('p');
        p.textContent = texto;

        div.appendChild(small);
        div.appendChild(p);
        box.appendChild(div);
        box.scrollTop = box.scrollHeight;
    }

    /**
     * Inicia una nueva conversación enviando el nombre del cliente al backend.
     */
    async function iniciarChat() {
        const input = document.getElementById('nombre-input');
        const btnIniciar = document.getElementById('btn-iniciar-chat');
        if (!input) return;

        const nombre = input.value.trim();
        if (!nombre) {
            input.focus();
            input.classList.add('is-invalid');
            setTimeout(() => input.classList.remove('is-invalid'), 2000);
            return;
        }

        if (btnIniciar) btnIniciar.disabled = true;

        try {
            const res = await fetch('/chat/iniciar', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ nombre, asunto: 'Consulta general' })
            });

            if (!res.ok) {
                throw new Error(`HTTP ${res.status}`);
            }

            const data = await res.json();
            convId = data.conversacion_id;

            const inicioForm = document.getElementById('inicio-form');
            const mensajeForm = document.getElementById('mensaje-form');
            if (inicioForm) inicioForm.classList.add('chat-hidden');
            if (mensajeForm) {
                mensajeForm.classList.remove('chat-hidden');
                const msgInput = document.getElementById('mensaje-input');
                if (msgInput) msgInput.focus();
            }

            agregarMensaje('Bienvenido al canal de atención de PetGestor. ¿En qué podemos orientarle hoy?', 'sistema');
        } catch (err) {
            console.error('Error al iniciar chat:', err);
            agregarMensaje('Hubo un problema de conexión al iniciar la consulta. Por favor intenta nuevamente.', 'sistema');
            if (btnIniciar) btnIniciar.disabled = false;
        }
    }

    /**
     * Envía el mensaje escrito por el cliente a la conversación activa.
     */
    async function enviarMensaje() {
        if (enviando) return;

        const input = document.getElementById('mensaje-input');
        const btnEnviar = document.getElementById('btn-enviar-mensaje');
        if (!input) return;

        const texto = input.value.trim();
        if (!texto || !convId) return;

        enviando = true;
        agregarMensaje(texto, 'cliente');
        input.value = '';
        if (btnEnviar) btnEnviar.disabled = true;

        try {
            const res = await fetch(`/chat/${convId}/enviar`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ mensaje: texto })
            });

            if (!res.ok) {
                throw new Error(`HTTP ${res.status}`);
            }

            const data = await res.json();
            if (data.respuesta_automatica) {
                agregarMensaje(data.respuesta_automatica, 'sistema');
            } else if (data.mensaje_espera) {
                agregarMensaje(data.mensaje_espera, 'sistema');
            }
        } catch (err) {
            console.error('Error al enviar mensaje:', err);
            agregarMensaje('No pudimos procesar tu mensaje en este momento. Intenta otra vez.', 'sistema');
        } finally {
            enviando = false;
            if (btnEnviar) btnEnviar.disabled = false;
            input.focus();
        }
    }

    // ── Registro de Event Listeners ───────────────────────────
    document.addEventListener('DOMContentLoaded', () => {
        const btnIniciar = document.getElementById('btn-iniciar-chat');
        if (btnIniciar) {
            btnIniciar.addEventListener('click', iniciarChat);
        }

        const nombreInput = document.getElementById('nombre-input');
        if (nombreInput) {
            nombreInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter') {
                    e.preventDefault();
                    iniciarChat();
                }
            });
        }

        const btnEnviar = document.getElementById('btn-enviar-mensaje');
        if (btnEnviar) {
            btnEnviar.addEventListener('click', enviarMensaje);
        }

        const mensajeInput = document.getElementById('mensaje-input');
        if (mensajeInput) {
            mensajeInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter') {
                    e.preventDefault();
                    enviarMensaje();
                }
            });
        }
    });
})();
