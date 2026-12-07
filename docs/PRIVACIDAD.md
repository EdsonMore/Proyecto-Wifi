# Política de privacidad y aviso de monitoreo

> Este texto es una plantilla operativa. No constituye asesoría legal. Antes de usarlo, revísalo con quien asesore a tu organización en protección de datos (en Perú, la Ley 29733 y su reglamento).

## Aviso de monitoreo (para colocar a la vista en cada sede)

**Esta red está monitoreada.** Para garantizar la continuidad del servicio de Internet, registramos qué equipos se conectan a esta red (dirección MAC, dirección IP, nombre de red del equipo y fabricante), cuándo se conectan y desconectan, y la calidad de la conexión. No registramos el contenido de tu navegación, los sitios que visitas ni tus mensajes. Si tienes preguntas o quieres ejercer tus derechos sobre tus datos, escribe a: **[correo de contacto]**.

## Qué datos se recogen

| Dato | Para qué | Dónde |
|---|---|---|
| MAC, IP, nombre de host y fabricante de cada equipo | Inventario de la red y alerta de equipos desconocidos | `devices` |
| Conexiones y desconexiones de cada equipo | Historial de presencia | `presence_events` |
| Disponibilidad y latencia de Internet | Medir la continuidad del servicio | `health_measurements` |
| Caídas de Internet (inicio, fin, duración) | Evidencia para reclamar al proveedor | `outages` |
| Pruebas de velocidad (bajada, subida, método) | Comparar con el plan contratado | `speed_tests` |
| Alertas generadas | Historial operativo | `alert_events` |
| Acciones de administración (quién, qué, cuándo) | Auditoría | `audit_events` |
| Nombre de la red Wi-Fi (SSID) de la sede | Identificar la sede | `sites.network_name` |

No se recoge: contenido del tráfico, historial de navegación, consultas DNS, ubicación GPS ni datos de cuentas personales.

## Cuánto tiempo se guardan

- `presence_events`, `health_measurements` y `alert_events` se borran automáticamente cuando superan `RETENTION_DAYS` días (por defecto 90). La purga se ejecuta una vez al día.
- `outages` y `speed_tests` se conservan mientras exista la sede, porque son la evidencia frente al proveedor. Se borran al eliminar la sede.
- `devices` se conserva mientras exista la sede o hasta que un administrador borre los datos de esa MAC.
- `audit_events` se conserva para trazabilidad. Cuando se borran los datos de un equipo, la auditoría solo guarda los tres primeros octetos de la MAC (el fabricante).

## Seguridad

- Las contraseñas se guardan con scrypt (nunca en texto plano).
- Los tokens de los agentes y los destinos de notificación (URLs, tokens de bots, credenciales SMTP) se cifran en reposo con Fernet (AES-128-CBC + HMAC-SHA256). La clave se deriva de `SECRET_KEY` con HKDF-SHA256. **Si cambias `SECRET_KEY`, los secretos guardados dejan de poder leerse**: habría que volver a registrar agentes y canales.
- El panel en tiempo real usa un ticket de un solo uso que vence en 30 segundos; el token de sesión nunca viaja en la URL.
- Al cambiar la contraseña se cierran todas las demás sesiones abiertas.
- Los intentos fallidos de acceso se limitan (5 en 15 minutos) y se guardan en la base, así que el límite se mantiene aunque el servidor se reinicie.

## Derechos de las personas (acceso y supresión)

Una persona puede pedir qué datos hay de su equipo o que se borren. Un administrador lo atiende con la MAC del equipo:

- **Exportar**: `GET /api/v1/devices/{mac}/export` devuelve en JSON el registro del equipo en cada sede y su historial de presencia.
- **Borrar**: `DELETE /api/v1/devices/{mac}` elimina el equipo y su historial de presencia en todas las sedes y deja constancia en la auditoría.

Si el equipo vuelve a conectarse a una red monitoreada, se registrará de nuevo. Para evitarlo, la persona debe dejar de usar esa red.

## Responsable

- Responsable del tratamiento: **[nombre de la organización]**
- Contacto: **[correo de contacto]**
- Última actualización: **[fecha]**
