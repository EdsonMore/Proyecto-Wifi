# Wi-Fi Continuity Platform

Plataforma para monitorear la continuidad operativa de redes: estado de Internet en tiempo real, inventario de equipos, alertas, historial de disponibilidad, SLA, informes PDF y exportación CSV.

## Requisitos

- Python 3.11+ (probado con 3.13)
- Node.js 18+ con `pnpm`

## Puesta en marcha

### 1. Backend (puerto 8080)

```powershell
cd "C:\Users\Lenovo Core i7\Documents\PROYECTOS\PROYECTO WIFI"
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH="backend"
$env:CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
$env:ADMIN_EMAIL="admin@local.test"
$env:ADMIN_PASSWORD="Admin-Local-2026"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Las migraciones de base de datos (Alembic) se aplican solas al arrancar. `ADMIN_EMAIL` y `ADMIN_PASSWORD` solo crean el administrador inicial si todavía no existe.

### 2. Frontend (puerto 5173)

```powershell
cd frontend
pnpm install
pnpm dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Abre `http://127.0.0.1:5173` e inicia sesión. Usa `127.0.0.1` y no `localhost`: en Windows `localhost` puede tardar ~2 s por resolución IPv6.

`frontend/.env.local` define la URL de la API:

```
VITE_API_URL=http://127.0.0.1:8080
```

## Agente (en el equipo de cada red)

Al crear una sede, el panel muestra el comando exacto. Tiene esta forma:

```powershell
python agent\main.py --server http://127.0.0.1:8080 --agent-id ID --token TOKEN
```

El agente:

- Lee la tabla ARP y resuelve nombres de equipo (DNS inverso).
- Mide latencia a Internet y, cada 6 ciclos, la velocidad de descarga.
- Envía telemetría cada 10 s (`--interval` para cambiarlo) y se actualiza solo desde el servidor, verificando SHA-256.
- Detecta la red por la MAC de su gateway. Si la red ya tiene sede, sus datos van ahí; si es nueva, el servidor crea una sede "Red <gateway>" que puedes renombrar.

## Tiempo real

El panel recibe cambios por Server-Sent Events (`/api/v1/stream`). Cuando llega una medición o cambia una sede, se actualiza sin recargar. Si la conexión se cae, reconecta solo y usa sondeo cada 15 s como respaldo.

## Pruebas

```powershell
$env:PYTHONPATH="backend"
python -m pytest backend/tests -q
```

La suite completa tarda varios minutos. Para frontend:

```powershell
cd frontend
pnpm run typecheck
pnpm run test
pnpm run build
```

## Configuración

Copia `.env.example` a `.env` para cambiar valores.

| Variable | Por defecto | Uso |
|---|---|---|
| `DATABASE_URL` | SQLite en la raíz del proyecto | `postgresql+psycopg://...` para PostgreSQL |
| `SECRET_KEY` | valor de desarrollo | **Cámbialo en producción** |
| `SESSION_TTL_SECONDS` | `43200` | Duración de la sesión (12 h) |
| `TELEMETRY_STALE_SECONDS` | `90` | Segundos sin telemetría para marcar una sede sin señal |
| `DEGRADED_LATENCY_MS` | `300` | Latencia a partir de la cual una sede está en atención |
| `WATCHDOG_INTERVAL_SECONDS` | `30` | Cada cuánto revisa sedes silenciosas |
| `CORS_ORIGINS` | `http://localhost:5173` | Orígenes del frontend permitidos |

## Estados de una sede

- **Operativa** (`online`): telemetría reciente, Internet responde y la latencia es normal.
- **Atención** (`degraded`): Internet no responde, la latencia supera el umbral o hay alertas abiertas.
- **Sin señal** (`offline`): sin telemetría dentro de `TELEMETRY_STALE_SECONDS`.

## Alertas

Son `unknown_devices`, `critical_device`, `internet_down` y `unusual_arrival`, más `site_offline` del watchdog. Se notifican **solo al aparecer o resolverse**. Puedes **reconocer** una alerta: deja de contar para el estado de la sede, pero sigue visible y queda en el historial y en la auditoría.

Canales de notificación: webhook, Telegram, correo SMTP y WhatsApp Cloud API. Los destinos se guardan completos, pero la API solo devuelve una pista enmascarada.

## Administración

Solo los administradores pueden:

- Crear, editar y eliminar sedes; crear agentes; categorizar equipos.
- Gestionar usuarios: crear, cambiar rol, desactivar y reactivar. Nadie puede desactivarse ni quitarse su propio rol de administrador.
- Ver la **auditoría** (quién creó, editó o borró sedes, canales y usuarios, y cuándo) y exportarla a CSV.

Los visores solo leen el panel.

## Historial y exportación

- Historial de disponibilidad y latencia por sede: últimas 24 h (buckets de 1 h) o 7 días (buckets de 6 h).
- Exportación CSV: lista de sedes, equipos de una sede, historial de alertas y auditoría.
- Informe PDF por sede con estado, Internet, latencia, velocidad, disponibilidad y equipos activos.

## Seguridad

- Contraseñas con `scrypt` y sesiones firmadas con HMAC (solo biblioteca estándar).
- Límite de intentos de login: 5 fallos por IP y correo, bloqueo de 15 minutos. El contador vive en memoria del proceso.
- Roles `admin` y `viewer`.
- Los agentes se autentican con su propio token, no con la sesión.
- `ENVIRONMENT=production` impide arrancar con la `SECRET_KEY` de desarrollo.

## Base de datos

El esquema lo gestiona Alembic (`backend/migrations/`). Antes de cualquier migración importante, respalda la base SQLite.

## Fuera de alcance de esta versión

- Multi-organización (tenants) y facturación.
- Escaneo de redes sin autorización, bloqueo de intrusos y captura de paquetes.
- Límite de login compartido entre varias instancias (requeriría Redis).

## Producción

Define `ENVIRONMENT=production`, una `SECRET_KEY` propia de al menos 32 caracteres, y un `CORS_ORIGINS` con tu dominio. El servidor no arranca con la clave de desarrollo.
