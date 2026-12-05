# Especificación: Plataforma de Continuidad Operativa y Auditoría de Red

## Objetivo
Construir una base SaaS B2B para monitorear la salud de redes locales desde agentes instalados en cada sede. El primer vertical funcional registra sedes, recibe telemetría de dispositivos y expone un resumen operativo para detectar desconexiones y equipos desconocidos.

## Alcance inicial
- API FastAPI con contratos tipados y validación en los bordes.
- Persistencia compatible con SQLite local y PostgreSQL mediante `DATABASE_URL`.
- Registro de sedes y agentes.
- Ingesta idempotente de snapshots de dispositivos.
- Inventario vivo con estado presente/ausente y clasificación básica.
- Endpoints de salud, sedes, dashboard e ingesta.
- Agente Python mínimo que descubre interfaces y dispositivos mediante ARP del sistema cuando esté disponible.
- Frontend React/Vite operativo para consultar el dashboard.

## Fuera de alcance del primer corte
- Autenticación multiusuario y roles.
- Captura profunda de paquetes y cálculo de consumo por IP.
- Bloqueo automático de intrusos en routers de terceros.
- Telegram, WhatsApp, email, PDFs y facturación.
- Despliegue cloud y alta disponibilidad.

## Stack
- Backend: Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic Settings.
- Base de datos: SQLite por defecto; PostgreSQL con `postgresql+psycopg://...`.
- Agente: Python estándar y HTTP opcional.
- Frontend: React + Vite + TypeScript cuando se instalen dependencias.

## Contrato principal
`POST /api/v1/agents/{agent_id}/snapshots` recibe `{capturedAt, devices[]}` y reemplaza el estado de presencia de la sede de forma transaccional. Cada dispositivo se identifica por MAC dentro de su sede. La respuesta devuelve el conteo recibido y la hora de procesamiento.

`GET /api/v1/dashboard` devuelve sedes con estado `online`, `degraded` u `offline`, dispositivos presentes y última telemetría.

Los errores HTTP siguen una forma `{error: {code, message}}`.

## Estructura
- `backend/app`: API, modelos, configuración y persistencia.
- `backend/tests`: pruebas unitarias y de API.
- `agent`: agente local y descubrimiento.
- `frontend/src`: dashboard web.
- `docs`: especificaciones y decisiones.

## Criterios de éxito
- `GET /health/live` responde sin depender de la base de datos.
- Se puede crear una sede y un agente por API.
- Un snapshot válido actualiza inventario sin duplicar MACs.
- Un snapshot inválido recibe 422 y no altera datos.
- El dashboard muestra el estado de la sede según la antigüedad de la telemetría.
- Las pruebas, lint y typecheck disponibles pasan.

## Límites
- Siempre: validar entradas, no registrar claves, usar transacciones y pruebas para lógica no trivial.
- Preguntar antes: agregar proveedores externos, autenticación, migraciones destructivas o despliegue.
- Nunca: escanear redes sin autorización, guardar contraseñas Wi-Fi, exponer secretos ni ejecutar bloqueos automáticos.

## Decisiones asumidas
- La primera versión prioriza una única organización de desarrollo y una sede por agente; el aislamiento multi-tenant se añadirá antes de venderlo.
- pgAdmin solo administra PostgreSQL; la aplicación se conecta por URL y no depende de pgAdmin.
- SQLite permite avanzar sin bloquear el desarrollo mientras se configura PostgreSQL.
