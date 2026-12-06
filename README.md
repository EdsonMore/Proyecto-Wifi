# Wi-Fi Continuity Platform

Plataforma para monitorear la continuidad operativa de redes en varias sedes: inventario de equipos, salud de Internet, velocidad, alertas, notificaciones e informes PDF.

## Requisitos

- Python 3.11+ (probado con 3.13)
- Node.js con `pnpm` para el frontend

## Backend

```powershell
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH="backend"
$env:ADMIN_EMAIL="admin@tu-empresa.com"
$env:ADMIN_PASSWORD="una-clave-de-al-menos-10-caracteres"
python -m uvicorn app.main:app --reload --port 8000
```

`ADMIN_EMAIL` y `ADMIN_PASSWORD` solo crean el administrador inicial si aún no existe. Después puedes gestionar usuarios desde la API.

Pruebas:

```powershell
$env:PYTHONPATH="backend"
python -m pytest backend/tests -v
```

### Configuración

Copia `.env.example` a `.env` para cambiar valores. Variables principales:

| Variable | Por defecto | Uso |
|---|---|---|
| `DATABASE_URL` | SQLite en la raíz del proyecto | `postgresql+psycopg://...` para PostgreSQL |
| `SECRET_KEY` | valor de desarrollo | **Cámbialo en producción** |
| `SESSION_TTL_SECONDS` | `43200` | Duración de la sesión (12 h) |
| `TELEMETRY_STALE_SECONDS` | `90` | Segundos sin telemetría para marcar una sede sin señal |
| `DEGRADED_LATENCY_MS` | `300` | Latencia a partir de la cual una sede se considera degradada |
| `WATCHDOG_INTERVAL_SECONDS` | `30` | Cada cuánto revisa sedes silenciosas |

pgAdmin solo administra el servidor PostgreSQL; la aplicación se conecta por `DATABASE_URL`.

## Agente

```powershell
python agent/main.py --server http://localhost:8000 --agent-id ID_DEL_AGENTE --token TOKEN_DEL_AGENTE
```

El agente lee la tabla ARP, filtra broadcast y multicast, deduplica equipos, mide la latencia hacia `1.1.1.1:443` y la descarga cada 6 ciclos. Envía telemetría cada 10 segundos (`--interval` para cambiarlo).

## Frontend

```powershell
cd frontend
pnpm install
pnpm dev
```

Abre `http://localhost:5173` e inicia sesión con el administrador. `VITE_API_URL` cambia la URL de la API.

## Flujo completo

1. Backend con `ADMIN_EMAIL` y `ADMIN_PASSWORD` definidos.
2. Frontend en `pnpm dev`.
3. En el panel, pulsa **Nueva sede** y ejecuta el comando que aparece en el equipo de la sede.
4. Opcional: pulsa **Notificaciones** para registrar un canal de alertas.

## Estados de una sede

- **Operativa** (`online`): telemetría reciente, Internet responde y la latencia es normal.
- **Atención** (`degraded`): Internet no responde o la latencia supera `DEGRADED_LATENCY_MS`.
- **Sin señal** (`offline`): sin telemetría dentro de `TELEMETRY_STALE_SECONDS`.

## Alertas y notificaciones

Las alertas son `unknown_devices`, `critical_device`, `internet_down` y la caída de una sede. Se notifican **solo al aparecer o resolverse**, nunca en cada ciclo.

Canales soportados:

- **Webhook**: recibe un `POST` JSON con `{"text": "..."}`.
- **Telegram**: destino `TOKEN_DEL_BOT|CHAT_ID`.
- **Correo SMTP**: destino `host|puerto|usuario|clave|remitente|destino1,destino2`.
- **WhatsApp Cloud API**: destino `PHONE_NUMBER_ID|ACCESS_TOKEN|NUMERO_DESTINO`.

Los destinos se guardan completos, pero la API solo devuelve una pista enmascarada.

## Informe PDF

Desde el detalle de cada sede, **Descargar informe PDF** genera un documento con estado, Internet, latencia, velocidad, disponibilidad y equipos activos.

## Seguridad

- Contraseñas con `scrypt` y sesiones firmadas con HMAC (solo biblioteca estándar).
- Roles `admin` (gestiona usuarios y canales) y `viewer` (solo lectura).
- El dashboard y los informes exigen sesión.
- Los agentes se autentican con su propio token, no con la sesión.

## Fuera de alcance de esta versión

- Multi-organización (tenants) y facturación.
- Migraciones formales de base de datos (Alembic); hoy SQLite se migra automáticamente al arrancar.
- Escaneo de redes sin autorización, bloqueo de intrusos y captura de paquetes.

## Produccion

Define ENVIRONMENT=production y una SECRET_KEY propia de al menos 32 caracteres. Si la clave es la de desarrollo, el servidor no arranca.
