-- ============================================================
-- Migración: Añadir soporte de Telegram a las tablas `citas` y `clientes`
-- Ejecutar una sola vez cuando el contenedor MySQL esté activo
-- Compatible con MySQL 8.0 (no soporta ADD COLUMN IF NOT EXISTS)
-- ============================================================
USE petgestor_db;

-- Canal elegido por el cliente: 'whatsapp' (default) o 'telegram'
ALTER TABLE citas
    ADD COLUMN canal_notificacion VARCHAR(20) NOT NULL DEFAULT 'whatsapp';

-- Chat ID de Telegram del cliente asociado a la cita
ALTER TABLE citas
    ADD COLUMN telegram_chat_id VARCHAR(50) NULL;

-- Indica si ya se envió la notificación de confirmación por Telegram
ALTER TABLE citas
    ADD COLUMN telegram_enviado TINYINT(1) NOT NULL DEFAULT 0;

-- Chat ID de Telegram del cliente (para recordar la vinculación en futuras citas)
ALTER TABLE clientes
    ADD COLUMN telegram_chat_id VARCHAR(50) NULL;


