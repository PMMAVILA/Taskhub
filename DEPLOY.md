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
- La sincronización horaria de calendarios (`sync_calendars`) requiere un Cron Job
  (de pago en Render); mientras tanto el botón 🔄 Sync manual cubre la necesidad.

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
