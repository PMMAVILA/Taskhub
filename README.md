<p align="center"><img src="docs/readme/banner.svg" alt="MDY TaskHub" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/Django-5-092E20?logo=django&logoColor=white" alt="Django 5">
  <img src="https://img.shields.io/badge/HTMX-interactivo-3366CC?logo=htmx&logoColor=white" alt="HTMX">
  <img src="https://img.shields.io/badge/PostgreSQL%20%C2%B7%20SQLite-datos-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL o SQLite">
  <img src="https://img.shields.io/badge/Render-blueprint-46E3B7?logo=render&logoColor=black" alt="Render">
  <img src="https://img.shields.io/badge/2FA-TOTP-A5B4FC" alt="2FA">
  <img src="https://img.shields.io/badge/Web%20Push-VAPID-4338CA" alt="Web Push">
</p>

# MDY TaskHub

Herramienta interna de MDY para **organizar al equipo**: tareas, agenda, reuniones, ausencias,
pulso del equipo y reconocimientos en una sola web, con integraciones a calendarios, Notion y
notificaciones por correo y push.

## ✨ Bondades

- **Tareas completas**: etiquetas, grupos, subtareas, adjuntos, comentarios, plantillas reutilizables, registro de tiempo e historial de cambios.
- **Agenda del equipo**: eventos con lugar, invitados y recordatorio; calendario por persona y del equipo.
- **Reuniones con acta**: notas y adjuntos en el mismo lugar que las tareas que salen de ellas.
- **Ve la carga de cada uno**: tablero del equipo, carga de trabajo, reportes y registro de auditoría.
- **Cuida a las personas**: registro de ausencias (desde, hasta y motivo) y check-in de pulso del equipo.
- **Reconoce el esfuerzo**: recompensas con rachas y puntos por tareas cumplidas.
- **Conectado**: calendarios de Google y feeds iCal, Notion y webhooks; correos de asignación y de tareas vencidas, y notificaciones push.
- **Seguro**: roles por perfil, verificación en dos pasos (TOTP con código QR) y configuración por variables de entorno.
- **Gratis de desplegar**: blueprint de Render + Postgres de Neon; un monitor de UptimeRobot la mantiene despierta y dispara la sincronización.

## 📸 Capturas

> Capturas tomadas con **datos de demostración inventados**; no hay información real de clientes ni de asesores.

<table>
<tr><td align="center" width="50%"><img src="docs/readme/equipo.png" alt="Tablero de equipo"><br><sub>Tablero de equipo</sub></td><td align="center" width="50%"><img src="docs/readme/carga.png" alt="Carga de trabajo por persona"><br><sub>Carga de trabajo por persona</sub></td></tr>
<tr><td align="center" width="50%"><img src="docs/readme/recompensas.png" alt="Recompensas: puntos, insignias y ranking"><br><sub>Recompensas: puntos, insignias y ranking</sub></td><td align="center" width="50%"><img src="docs/readme/reportes.png" alt="Reporte semanal con exportación"><br><sub>Reporte semanal con exportación</sub></td></tr>
</table>

## 🧭 Cómo funciona

<p align="center"><img src="docs/readme/arquitectura.svg" alt="Cómo funciona MDY TaskHub" width="100%"></p>

## 🚀 Inicio rápido (local)

```bash
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate                             # sin DATABASE_URL usa SQLite local
python manage.py createsuperuser
python seed_demo.py                                  # opcional: equipo, tareas y eventos de prueba
python seed_rewards_demo.py                          # opcional: historial para rachas y puntos
python manage.py runserver                           # http://127.0.0.1:8000
```

Comandos útiles:

| Comando | Para qué |
|---|---|
| `python manage.py sync_calendars` | Sincroniza los calendarios conectados |
| `python manage.py generate_vapid_keys` | Genera las claves de las notificaciones push |
| `python manage.py ensure_superuser` | Crea el administrador inicial (lo usa el despliegue) |

## 🗂️ Módulos

| Ruta | App | Qué hace |
|---|---|---|
| `/` | `dashboard` | Inicio, tablero del equipo, carga de trabajo, calendario, reportes, mapa y auditoría |
| `/tareas/` | `tasks` | Tareas, subtareas, plantillas, comentarios, adjuntos y tiempos |
| `/agenda/` | `agenda` | Eventos y recordatorios |
| `/reuniones/` | `meetings` | Reuniones, actas y adjuntos |
| `/personas/` | `accounts` | Equipos, perfiles y roles, ausencias, pulso y seguridad (2FA) |
| `/recompensas/` | `rewards` | Rachas y puntos |
| `/integraciones/` | `integrations` | Google, feeds iCal, Notion y webhooks; `/integraciones/tick/` para tareas periódicas |
| `/notificaciones/` | `notifications` | Bandeja de avisos y suscripciones push |

## ☁️ Despliegue

Paso a paso (Render con blueprint, servidor Windows con Waitress, correos, push y cómo mantenerlo
gratis) en **[DEPLOY.md](DEPLOY.md)**. Variables mínimas en producción: `SECRET_KEY`, `DEBUG=0`,
`ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` y `DATABASE_URL`.
