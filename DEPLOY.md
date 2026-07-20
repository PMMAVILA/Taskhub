# Despliegue de MDY TaskHub

## Variables de entorno en producción

| Variable | Ejemplo | Nota |
|---|---|---|
| `SECRET_KEY` | (cadena aleatoria larga) | Obligatoria; genera una con `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DEBUG` | `0` | Obligatoria en producción |
| `ALLOWED_HOSTS` | `taskhub.miempresa.com` | Separados por coma |
| `CSRF_TRUSTED_ORIGINS` | `https://taskhub.miempresa.com` | Separados por coma |
| `DATABASE_URL` | `postgres://user:pass@host:5432/taskhub` | Si se omite, usa SQLite local |

## Opción A: Render con blueprint (recomendada, más simple)

El repo incluye `render.yaml`, que configura todo automáticamente (web + Postgres +
variables de entorno + superusuario inicial):

1. Sube el repo a GitHub.
2. En https://dashboard.render.com → **New → Blueprint** → conecta el repo → Apply.
3. Al terminar, la app queda en `https://mdy-taskhub.onrender.com`. La contraseña del
   usuario `admin` se genera sola: cópiala en el dashboard → mdy-taskhub → Environment
   → `DJANGO_SUPERUSER_PASSWORD` (cámbiala luego desde el panel admin de la app).
4. Crea los usuarios del equipo desde `/admin/` (usuarios + perfil con rol/equipo).

### Cómo mantener todo gratis (sin límite de 90 días)

- **Base de datos**: crea un proyecto gratuito en https://neon.tech (Postgres 0.5 GB,
  sin expiración), copia su connection string (incluye `?sslmode=require`) y pégala
  como `DATABASE_URL` cuando Render la pida al aplicar el blueprint.
- **Evitar que se duerma**: el free tier de Render duerme el servicio tras 15 min sin
  uso. Crea un monitor HTTP gratuito en https://uptimerobot.com apuntando a la URL de
  la app cada 5 minutos y quedará siempre despierta (las 750 h/mes gratuitas cubren
  el mes completo de un solo servicio).
- **Sincronización automática + correos de vencidas sin cron**: apunta el monitor de
  UptimeRobot a `https://TU-APP/integraciones/tick/` (en vez de la raíz). Cada visita
  mantiene la app despierta Y sincroniza los calendarios con más de 1 h de antigüedad
  y envía los correos de tareas vencidas pendientes.

## Correos de notificación (asignación de tareas y vencimientos)

Define estas variables de entorno en Render (Environment → Add). Sin ellas la app
funciona igual pero no envía correos. Con Gmail: activa verificación en 2 pasos y
crea una "contraseña de aplicación" en https://myaccount.google.com/apppasswords.

| Variable | Ejemplo |
|---|---|
| `EMAIL_HOST` | `smtp.gmail.com` |
| `EMAIL_PORT` | `587` |
| `EMAIL_HOST_USER` | `tucorreo@gmail.com` |
| `EMAIL_HOST_PASSWORD` | (contraseña de aplicación de 16 letras) |
| `DEFAULT_FROM_EMAIL` | `MDY TaskHub <tucorreo@gmail.com>` |

Cada usuario debe tener su **correo electrónico** definido en `/admin/` → Usuarios
para poder recibir avisos.

## Google Calendar por API OAuth (recomendado para cuentas de empresa)

Configuración única (después cada usuario conecta su cuenta con un clic):

1. https://console.cloud.google.com → crear proyecto (ej. "MDY TaskHub").
2. **APIs y servicios → Biblioteca** → habilitar **Google Calendar API**.
3. **Pantalla de consentimiento OAuth** → tipo **Interno** (Workspace; sin verificación).
   Si es cuenta Gmail normal: tipo Externo + agregar los correos como test users.
4. **Credenciales → Crear credenciales → ID de cliente de OAuth → Aplicación web**:
   - URI de redirección autorizado: `https://mdy-taskhub.onrender.com/integraciones/google/callback/`
5. Copiar a Render → Environment:

| Variable | Valor |
|---|---|
| `GOOGLE_OAUTH_CLIENT_ID` | (Client ID, termina en `.apps.googleusercontent.com`) |
| `GOOGLE_OAUTH_CLIENT_SECRET` | (Client secret) |

Desde esta actualización la app también puede **crear reuniones** en Google Calendar
(no solo leerlas), por lo que el permiso pedido pasó de solo lectura a lectura y
escritura. Si alguien conectó su cuenta antes de este cambio, debe **desconectar y
volver a conectar** una vez desde Integraciones para que el nuevo permiso quede
activo. Los eventos se resincronizan cada hora vía `/integraciones/tick/`.

## Reuniones agendadas desde la app (🤝 Nueva reunión)

- **Con Google conectado** (el organizador o alguno de los asistentes internos):
  se crea un único evento en ese Google Calendar con todos los invitados (internos
  y externos); Google se encarga de mandar la invitación a cada correo, la reciban
  en Gmail, Outlook o donde sea.
- **Sin Google conectado**: se envía una invitación `.ics` por correo (requiere SMTP
  configurado, ver arriba) a los asistentes internos con email registrado y a los
  externos. Outlook, Teams y la mayoría de clientes de correo la reconocen
  automáticamente como invitación a reunión.
- **Notion**: si el organizador o algún asistente tiene su base de datos conectada,
  se crea una página con el título y la fecha de la reunión. La base debe tener una
  propiedad de título llamada **"Name"** y una propiedad de fecha llamada **"Date"**
  (los nombres por defecto de una base nueva en Notion); si tu base usa otros
  nombres, la sincronización de esa reunión puntual no se hace pero el resto del
  flujo (Google/ICS) no se ve afectado.

## Notificaciones push del navegador (llegan aunque la pestaña esté cerrada)

Configuración única:

1. En el servidor (o local): `python manage.py generate_vapid_keys` — imprime
   `VAPID_PUBLIC_KEY` y `VAPID_PRIVATE_KEY`.
2. Copiar ambas a Render → Environment, más `VAPID_CONTACT_EMAIL` (tu correo).
3. Cada usuario entra a **Notificaciones** y pulsa **"Activar notificaciones push"**
   (el navegador pedirá permiso una vez). Funciona en Chrome, Edge y Firefox de
   escritorio y Android; iOS requiere agregar la web a pantalla de inicio primero
   (limitación de Apple, no de la app).

Sin estas variables, la app sigue funcionando igual — solo no ofrece la opción de
activar push (sigue usando el aviso emergente cada minuto mientras la pestaña esté abierta).

## Webhook a Slack / Teams

Cada usuario puede conectar el suyo en Integraciones para recibir en un canal las
alertas críticas (tarea vencida, tarea escalada, propuesta rechazada) dirigidas a él:
- **Slack**: `api.slack.com/apps` → tu app → **Incoming Webhooks** → activar → **Add
  New Webhook to Workspace** → copiar la URL.
- **Teams** (conector clásico, aún soportado): en el canal → **⋯ → Conectores →
  Webhook entrante** → configurar → copiar la URL.

## Opción B: Servidor Windows interno

```
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python manage.py collectstatic --noinput
venv\Scripts\python manage.py migrate
venv\Scripts\waitress-serve --port=8000 mdy_taskhub.wsgi:application
```

Regístralo como tarea programada al inicio del sistema y abre el puerto en el firewall
para que el equipo acceda por `http://IP-DEL-SERVIDOR:8000` (define esa IP/host en
`ALLOWED_HOSTS`). SQLite es suficiente para equipos pequeños en esta opción.

## Sincronización periódica de calendarios

Los feeds ICS/Notion se sincronizan al conectarlos y con el botón 🔄 Sync.
Para sincronizar cada hora automáticamente, agrega una tarea programada / cron:

```
python manage.py sync_calendars
```
