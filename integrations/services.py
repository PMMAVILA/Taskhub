"""Sincronización de calendarios externos (ICS) y Notion hacia CalendarEvent."""
import ipaddress
import json
import logging
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings
from django.utils import timezone

from agenda.models import CalendarEvent

logger = logging.getLogger(__name__)

SYNC_WINDOW_DAYS = 60  # solo se importan eventos entre ayer y +60 días
FETCH_TIMEOUT = 15


# ---------- Protección SSRF para URLs que ingresa el usuario (feeds ICS, webhooks) ----------

class BlockedURLError(Exception):
    """La URL apunta a una dirección de red interna/reservada, no se permite."""


def _is_blocked_ip(ip):
    if (ip.is_private or ip.is_loopback or ip.is_link_local or
            ip.is_reserved or ip.is_multicast or ip.is_unspecified):
        return True
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None and _is_blocked_ip(ipaddress.ip_address(mapped)):
        return True
    return False


def _is_blocked_host(hostname):
    """True si el host no resuelve o resuelve a una IP privada/interna
    (evita que la app haga peticiones a la red interna o a metadata de nube)."""
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return True  # si no resuelve, más seguro bloquear que dejar pasar
    for *_rest, sockaddr in infos:
        try:
            ip = ipaddress.ip_address(sockaddr[0])
        except ValueError:
            return True
        if _is_blocked_ip(ip):
            return True
    return False


def _assert_public_url(url):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise BlockedURLError("Solo se permiten URLs http/https.")
    if not parsed.hostname or _is_blocked_host(parsed.hostname):
        raise BlockedURLError("Esa URL no está permitida (apunta a una red interna).")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Revalida el host en cada salto de redirección, para que un servidor
    externo no pueda redirigir la petición hacia una IP interna."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _assert_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_safe_opener = urllib.request.build_opener(_SafeRedirectHandler)


def _safe_urlopen(req, timeout=FETCH_TIMEOUT):
    """Como urllib.request.urlopen(), pero valida el host (y cada redirección)
    contra rangos de red privados/internos antes de conectar."""
    url = req.full_url if isinstance(req, urllib.request.Request) else req
    _assert_public_url(url)
    return _safe_opener.open(req, timeout=timeout)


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


def _unescape_ics(value):
    return (value.replace("\\,", ",").replace("\\;", ";")
            .replace("\\n", " ").replace("\\N", " ").replace("\\\\", "\\"))


def _attendee_label(value, params):
    """De una línea ATTENDEE saca el nombre (CN=) o, si no hay, el correo."""
    cn = re.search(r"CN=([^;:]+)", params, re.I)
    if cn:
        return cn.group(1).strip('"')
    return value.strip().replace("mailto:", "").replace("MAILTO:", "")


def parse_ics(text):
    """Extrae eventos (uid, title, start, end, location, description,
    attendees) de un ICS. Ignora recurrencias."""
    events = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", _unfold(text), re.S):
        props = {}
        attendees = []
        for line in block.strip().splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            name, _, params = key.partition(";")
            name = name.upper()
            if name == "ATTENDEE":
                attendees.append(_attendee_label(value, params))
                continue
            if name == "ORGANIZER":
                continue  # el organizador no cuenta como "invitado"
            props[name] = (value.strip(), params)
        if "DTSTART" not in props:
            continue
        start = _parse_dt(*props["DTSTART"])
        if start is None:
            continue
        end = _parse_dt(*props["DTEND"]) if "DTEND" in props else None
        title = _unescape_ics(props.get("SUMMARY", ("(sin título)", ""))[0])
        location = _unescape_ics(props.get("LOCATION", ("", ""))[0])
        description = _unescape_ics(props.get("DESCRIPTION", ("", ""))[0])
        uid = props.get("UID", ("", ""))[0]
        events.append({"uid": uid, "title": title[:200], "start": start, "end": end,
                       "location": location[:300], "description": description,
                       "attendees": ", ".join(attendees[:10])[:500]})
    return events


def _fetch(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "Taskhub/1.0"})
    with _safe_urlopen(req, timeout=FETCH_TIMEOUT) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _friendly_error(exc, feed):
    """Traduce errores técnicos a mensajes accionables para el usuario."""
    if isinstance(exc, BlockedURLError):
        return "Esa URL no está permitida: no se permiten direcciones de red internas."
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
            location=ev.get("location", ""), description=ev.get("description", ""),
            attendees_text=ev.get("attendees", ""),
            source=source, feed=feed, external_uid=ev["uid"][:255],
        )
        created += 1
    feed.last_synced = now
    feed.last_error = ""
    feed.save(update_fields=["last_synced", "last_error"])
    return created


# ---------- Google Calendar (API OAuth) ----------

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
# Alcance completo (no solo lectura): permite tambien crear reuniones desde la app
GOOGLE_SCOPE = ("https://www.googleapis.com/auth/calendar "
                "https://www.googleapis.com/auth/userinfo.email")


def google_enabled():
    return bool(settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET)


def google_auth_url(redirect_uri, state):
    params = urllib.parse.urlencode({
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPE,
        "access_type": "offline",   # para recibir refresh_token
        "prompt": "consent",
        "state": state,
    })
    return f"{GOOGLE_AUTH_URL}?{params}"


def _google_token_request(data):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(GOOGLE_TOKEN_URL, data=body,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
        return json.load(resp)


def google_exchange_code(code, redirect_uri):
    """Cambia el código del callback por tokens (refresh + access)."""
    return _google_token_request({
        "code": code,
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    })


def _google_access_token(account):
    """Devuelve un access token vigente, renovándolo con el refresh token."""
    if account.access_token and account.token_expiry and account.token_expiry > timezone.now():
        return account.access_token
    data = _google_token_request({
        "refresh_token": account.refresh_token,
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
        "grant_type": "refresh_token",
    })
    account.access_token = data["access_token"]
    account.token_expiry = timezone.now() + timedelta(seconds=data.get("expires_in", 3600) - 60)
    account.save(update_fields=["access_token", "token_expiry"])
    return account.access_token


def _parse_google_dt(value):
    if "T" in value:
        return datetime.fromisoformat(value)
    dt = datetime.fromisoformat(value)  # evento de día completo (solo fecha)
    return timezone.make_aware(dt)


def google_fetch_email(access_token):
    req = urllib.request.Request(GOOGLE_USERINFO_URL,
                                 headers={"Authorization": f"Bearer {access_token}"})
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
        return json.load(resp).get("email", "")


def create_google_event(account, *, title, start_at, end_at, location, description,
                        attendee_emails, video_call=False):
    """Crea una reunión en el calendario principal del organizador, invitando
    a todos los correos (internos y externos): Google se encarga de
    notificarlos por email aunque no usen Google. Con video_call=True pide
    un enlace de Google Meet automático (queda en el campo hangoutLink)."""
    token = _google_access_token(account)
    payload = {
        "summary": title,
        "location": location,
        "description": description,
        "start": {"dateTime": start_at.isoformat()},
        "end": {"dateTime": end_at.isoformat()},
        "attendees": [{"email": e} for e in attendee_emails],
    }
    params = {"sendUpdates": "all"}
    if video_call:
        payload["conferenceData"] = {
            "createRequest": {"requestId": f"mdy-{start_at.timestamp():.0f}",
                              "conferenceSolutionKey": {"type": "hangoutsMeet"}}}
        params["conferenceDataVersion"] = "1"
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{GOOGLE_EVENTS_URL}?{urllib.parse.urlencode(params)}", data=body, method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
        return json.load(resp)


def sync_google_account(account):
    """Importa los eventos del calendario principal vía API v3."""
    now = timezone.now()
    try:
        token = _google_access_token(account)
        params = urllib.parse.urlencode({
            "timeMin": (now - timedelta(days=1)).isoformat(),
            "timeMax": (now + timedelta(days=SYNC_WINDOW_DAYS)).isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": "250",
        })
        req = urllib.request.Request(f"{GOOGLE_EVENTS_URL}?{params}",
                                     headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
            data = json.load(resp)
    except Exception as exc:
        if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403):
            account.last_error = ("Google revocó el acceso: desconecta y vuelve a conectar "
                                  "tu cuenta.")
        else:
            account.last_error = str(exc)[:300]
        account.last_synced = now
        account.save(update_fields=["last_error", "last_synced"])
        return 0

    # Los eventos por API viven sin feed (los de ICS llevan feed asignado)
    CalendarEvent.objects.filter(owner=account.owner, source=CalendarEvent.Source.GOOGLE,
                                 feed__isnull=True).delete()
    created = 0
    for item in data.get("items", []):
        if item.get("status") == "cancelled":
            continue
        start_raw = item.get("start", {}).get("dateTime") or item.get("start", {}).get("date")
        if not start_raw:
            continue
        end_raw = item.get("end", {}).get("dateTime")
        try:
            start = _parse_google_dt(start_raw)
            end = _parse_google_dt(end_raw) if end_raw else None
        except ValueError:
            continue
        location = item.get("location", "")
        meet_link = item.get("hangoutLink", "")
        if not location and meet_link:
            location = meet_link
        attendees = ", ".join(
            (a.get("displayName") or a.get("email", ""))
            for a in item.get("attendees", []) if not a.get("self") and not a.get("resource")
        )[:500]
        CalendarEvent.objects.create(
            title=(item.get("summary") or "(sin título)")[:200],
            owner=account.owner, start_at=start, end_at=end,
            location=location[:300], description=item.get("description", ""),
            attendees_text=attendees,
            source=CalendarEvent.Source.GOOGLE, external_uid=item.get("id", "")[:255],
        )
        created += 1
    account.last_synced = now
    account.last_error = ""
    account.save(update_fields=["last_synced", "last_error"])
    return created


# ---------- Webhook Slack / Teams ----------

def send_webhook(webhook_config, text):
    """Manda un mensaje simple al webhook entrante. Slack y los conectores
    clásicos de Teams aceptan el mismo cuerpo básico {"text": ...}."""
    body = json.dumps({"text": text}).encode()
    try:
        req = urllib.request.Request(webhook_config.url, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
        with _safe_urlopen(req, timeout=FETCH_TIMEOUT):
            pass
        if webhook_config.last_error:
            webhook_config.last_error = ""
            webhook_config.save(update_fields=["last_error"])
    except BlockedURLError:
        webhook_config.last_error = "Esa URL no está permitida (apunta a una red interna)."
        webhook_config.save(update_fields=["last_error"])
    except Exception as exc:
        # No se muestra el texto crudo de la excepción al usuario: podría
        # usarse para reconocer la red interna (SSRF oracle). Se registra
        # solo en el log del servidor.
        logger.warning("Webhook send failed for user %s: %s", webhook_config.owner_id, exc)
        webhook_config.last_error = "No se pudo enviar al webhook: revisa que la URL sea correcta."
        webhook_config.save(update_fields=["last_error"])


# ---------- Notion ----------

NOTION_QUERY_URL = "https://api.notion.com/v1/databases/{}/query"
NOTION_PAGES_URL = "https://api.notion.com/v1/pages"


def create_notion_page(integration, *, title, start_at, end_at=None):
    """Crea una página (fila) en la base de datos Notion del usuario para
    reflejar la reunión. Asume una propiedad de título y una de fecha; si los
    nombres no coinciden con los de la base, Notion puede rechazar la
    petición y el error queda registrado para el usuario."""
    date_prop = {"start": start_at.isoformat()}
    if end_at:
        date_prop["end"] = end_at.isoformat()
    body = json.dumps({
        "parent": {"database_id": integration.database_id},
        "properties": {
            "Name": {"title": [{"text": {"content": title}}]},
            "Date": {"date": date_prop},
        },
    }).encode()
    req = urllib.request.Request(
        NOTION_PAGES_URL, data=body, method="POST",
        headers={
            "Authorization": f"Bearer {integration.token}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json",
        })
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
        return json.load(resp)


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
