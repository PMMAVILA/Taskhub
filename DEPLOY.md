# Despliegue de MDY TaskHub

## Variables de entorno en producción

| Variable | Ejemplo | Nota |
|---|---|---|
| `SECRET_KEY` | (cadena aleatoria larga) | Obligatoria; genera una con `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DEBUG` | `0` | Obligatoria en producción |
| `ALLOWED_HOSTS` | `taskhub.miempresa.com` | Separados por coma |
| `CSRF_TRUSTED_ORIGINS` | `https://taskhub.miempresa.com` | Separados por coma |
| `DATABASE_URL` | `postgres://user:pass@host:5432/taskhub` | Si se omite, usa SQLite local |

## Opción A: Render / Railway (recomendada, más simple)

1. Sube el repo a GitHub.
2. Crea un servicio web apuntando al repo con:
   - Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
   - Start: `gunicorn mdy_taskhub.wsgi`
3. Crea la base Postgres del mismo proveedor y copia su URL a `DATABASE_URL`.
4. Define las variables de entorno de la tabla.
5. Crea el usuario admin: `python manage.py createsuperuser` en la consola del servicio.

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
