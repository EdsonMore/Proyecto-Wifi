# Wi-Fi Continuity Platform

Primer vertical funcional para inventario de dispositivos y continuidad operativa por sede.

## Backend

```powershell
python -m pip install -r backend/requirements.txt
$env:PYTHONPATH="backend"
python -m uvicorn app.main:app --reload --port 8000
```

La API usa SQLite por defecto. pgAdmin no es la base de datos: administra el servidor PostgreSQL. Para usar PostgreSQL, copia `.env.example` a `.env` y define `DATABASE_URL` con el formato `postgresql+psycopg://usuario:clave@host:puerto/base`.

Pruebas:

```powershell
$env:PYTHONPATH="backend"
python -m pytest backend/tests -v
```

## Agente

```powershell
python agent/main.py
```

El agente lee la tabla ARP local, filtra broadcast/multicast, deduplica y muestra un snapshot. Para enviarlo continuamente cada 10 segundos, usa:

```powershell
python agent/main.py --server http://localhost:8000 --agent-id ID_DEL_AGENTE --token TOKEN_DEL_AGENTE
```

Puedes cambiar el intervalo con `--interval 30`. El token se valida en cada ingesta.

Estados de una sede:

- `online`: telemetría reciente, Internet responde y latencia normal.
- `degraded`: telemetría reciente, pero Internet no responde o la latencia supera `DEGRADED_LATENCY_MS` (300 ms por defecto).
- `offline`: sin telemetría dentro de `TELEMETRY_STALE_SECONDS` (90 s por defecto).

## Frontend

Usa pnpm desde la carpeta `frontend`:

```powershell
cd frontend
pnpm install
pnpm dev
```

Define `VITE_API_URL` si la API no está en `http://localhost:8000`.

## Flujo local completo

Abre 3 terminales:

1. Backend: `python -m uvicorn app.main:app --reload --port 8000` desde la raíz con `PYTHONPATH=backend`.
2. Frontend: `pnpm dev` desde `frontend`.
3. Agente: después de abrir el dashboard, pulsa `Agregar sede`, copia el comando generado y ejecútalo.

La tercera terminal queda ocupada enviando telemetría cada 10 segundos. Ahora también comprueba si Internet responde y mide la latencia aproximada. Para detener cualquier proceso usa `Ctrl+C`.
