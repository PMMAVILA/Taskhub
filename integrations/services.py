"""Sincronización de calendarios externos (ICS) y Notion hacia CalendarEvent."""
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone as dt_timezone

from django.utils import timezone

from agenda.models import CalendarEvent

SYNC_WINDOW_DAYS = 60  # solo se importan eventos entre ayer y +60 días
FETCH_TIMEOUT = 15


# ---------- ICS ----------

def _unfold(text):
    """Une líneas plegadas del formato ICS (continuación = línea que inicia con espacio/tab)."""
    return re.sub(r"\r?\n[ \t]", "", text)


def _parse_dt(value, params):
    """Convierte DTSTART/DTEND ICS a datetime aware (o None si no se puede)."""
    value = value.strip()
    try:
        if re.fullmatch(r"\d{8}", value):  # fecha sin hora (evento de día completo)
            dt = datetime.strptime(value, "%Y%m%d")
            return timezone.make_aware(dt)
        if value.endswith("Z"):
            dt = datetime.strptime(value, "%Y%m%dT%H%M%SZ")
            return dt.replace(tzinfo=dt_timezone.utc)
        dt = datetime.strptime(value, "%Y%m%dT%H%M%S")
        # Sin TZID asumimos hora local del servidor; suficiente para agenda interna
        return timezone.make_aware(dt)
    except ValueError:
        return None


def parse_ics(text):
    """Extrae eventos (uid, title, start, end) de un ICS. Ignora recurrencias."""
    events = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", _unfold(text), re.S):
        props = {}
        for line in block.strip().splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            name, _, params = key.partition(";")
            props[name.upper()] = (value.strip(), params)
        if "DTSTART" not in props:
            continue
        start = _parse_dt(*props["DTSTART"])
        if start is None:
            continue
        end = _parse_dt(*props["DTEND"]) if "DTEND" in props else None
        title = props.get("SUMMARY", ("(sin título)", ""))[0]
        title = title.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ")
        uid = props.get("UID", ("", ""))[0]
        events.append({"uid": uid, "title": title[:200], "start": start, "end": end})
    return events


def _fetch(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "MDYTaskHub/1.0"})
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _friendly_error(exc, feed):
    """Traduce errores técnicos a mensajes accionables para el usuario."""
    is_google = "google.com" in feed.ics_url
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (401, 403) or (exc.code == 404 and is_google):
            if is_google:
                return ("Google rechazó la URL. Si tu cuenta es de empresa (Workspace), el "
                        "administrador debe habilitar el uso compartido externo del calendario "
                        "para que exista la 'dirección secreta iCal' (ver instrucciones abajo).")
            return "El servidor rechazó la URL (¿el calendario es privado o el enlace expiró?)."
        if exc.code == 404:
            return "URL no encontrada (404): revisa que copiaste el enlace completo."
        return f"El servidor respondió con error HTTP {exc.code}."
    if isinstance(exc, urllib.error.URLError):
        return "No se pudo conectar con el servidor del calendario (¿URL mal escrita?)."
    return str(exc)[:200]


def sync_feed(feed):
    """Descarga el ICS del feed y reemplaza sus eventos en la ventana de sync."""
    try:
        content = _fetch(feed.ics_url)
        if "BEGIN:VCALENDAR" not in content[:2000]:
            raise ValueError("La URL respondió, pero no con un calendario ICS: "
                             "verifica que sea el enlace .ics (no la página del calendario).")
        events = parse_ics(content)
    except Exception as exc:  # red, formato, timeout: se reporta en la UI
        feed.last_error = _friendly_error(exc, feed)
        # También se registra el intento para que el tick horario no lo reintente cada 5 min
        feed.last_synced = timezone.now()
        feed.save(update_fields=["last_error", "last_synced"])
        return 0
    now = timezone.now()
    window_start, window_end = now - timedelta(days=1), now + timedelta(days=SYNC_WINDOW_DAYS)
    source = (CalendarEvent.Source.GOOGLE if feed.kind == feed.Kind.GOOGLE
              else CalendarEvent.Source.TEAMS)
    feed.events.all().delete()
    created = 0
    for ev in events:
        if not (window_start <= ev["start"] <= window_end):
            continue
        CalendarEvent.objects.create(
            title=ev["title"], owner=feed.owner, start_at=ev["start"], end_at=ev["end"],
            source=source, feed=feed, external_uid=ev["uid"][:255],
        )
        created += 1
    feed.last_synced = now
    feed.last_error = ""
    feed.save(update_fields=["last_synced", "last_error"])
    return created


# ---------- Notion ----------

NOTION_QUERY_URL = "https://api.notion.com/v1/databases/{}/query"


def sync_notion(integration):
    """Trae páginas de la base de datos de Notion y crea eventos con su fecha."""
    payload = json.dumps({"page_size": 100}).encode()
    req = urllib.request.Request(
        NOTION_QUERY_URL.format(integration.database_id), data=payload,
        headers={
            "Authorization": f"Bearer {integration.token}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json",
        })
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
            data = json.load(resp)
    except Exception as exc:
        if isinstance(exc, urllib.error.HTTPError) and exc.code == 401:
            integration.last_error = "Token inválido: revisa el token de integración en notion.so/my-integrations."
        elif isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
            integration.last_error = ("Base de datos no encontrada: revisa el ID y que la base esté "
                                      "compartida con tu integración (menú ··· → Connections).")
        else:
            integration.last_error = str(exc)[:300]
        integration.last_synced = timezone.now()
        integration.save(update_fields=["last_error", "last_synced"])
        return 0

    CalendarEvent.objects.filter(owner=integration.owner,
                                 source=CalendarEvent.Source.NOTION).delete()
    created = 0
    for page in data.get("results", []):
        title, date_value = "(sin título)", None
        for prop in page.get("properties", {}).values():
            if prop.get("type") == "title" and prop.get("title"):
                title = "".join(t.get("plain_text", "") for t in prop["title"]) or title
            elif prop.get("type") == "date" and prop.get("date") and date_value is None:
                date_value = prop["date"].get("start")
        if not date_value:
            continue
        try:
            start = datetime.fromisoformat(date_value)
        except ValueError:
            continue
        if timezone.is_naive(start):
            start = timezone.make_aware(start)
        CalendarEvent.objects.create(
            title=title[:200], owner=integration.owner, start_at=start,
            source=CalendarEvent.Source.NOTION, external_uid=page.get("id", "")[:255],
        )
        created += 1
    integration.last_synced = timezone.now()
    integration.last_error = ""
    integration.save(update_fields=["last_synced", "last_error"])
    return created
