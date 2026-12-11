"""
Accès d'Argos à Gmail (lecture seule) et à Google Agenda.

Mise en place (une seule fois) :
  1. Créer un identifiant OAuth « Application de bureau » dans Google Cloud Console,
     avec les API Gmail et Google Calendar activées.
  2. Télécharger le fichier JSON et l'enregistrer sous le nom credentials.json
     dans le dossier de données d'Argos (%APPDATA%\\Argos).
  3. Au premier usage, le navigateur s'ouvre pour autoriser l'accès ; le jeton
     est ensuite gardé dans token_google.json.
"""
import os
import threading
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
import argos_profil as profil

# Dans le dossier de l'utilisateur (%APPDATA%\\Argos) : jamais à côté du code, jamais publiés
CREDENTIALS = profil.chemin("credentials.json")
TOKEN = profil.chemin("token_google.json")
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly",
          "https://www.googleapis.com/auth/calendar.events"]
NOT_READY = ("Les mails et l'agenda ne sont pas encore configurés : il manque le fichier credentials.json "
             "de l'accès Google dans le dossier d'Argos.")

_lock = threading.Lock()
_services = {}


def ready():
    return os.path.exists(CREDENTIALS) or os.path.exists(TOKEN)


def _creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    creds = Credentials.from_authorized_user_file(TOKEN, SCOPES) if os.path.exists(TOKEN) else None
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        from google_auth_oauthlib.flow import InstalledAppFlow
        flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS, SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True,
                                      success_message="Argos a bien accès à ton compte Google. Tu peux fermer cet onglet.")
    with open(TOKEN, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    return creds


def _service(name, version):
    with _lock:
        if name not in _services:
            from googleapiclient.discovery import build
            _services[name] = build(name, version, credentials=_creds(), cache_discovery=False)
        return _services[name]


def recent_mails(n=5, unread_only=True):
    if not ready():
        return NOT_READY
    gmail = _service("gmail", "v1")
    q = "in:inbox" + (" is:unread" if unread_only else "")
    res = gmail.users().messages().list(userId="me", q=q, maxResults=max(1, min(n, 15))).execute()
    ids = [m["id"] for m in res.get("messages", [])]
    if not ids:
        return "Aucun mail non lu." if unread_only else "Boîte de réception vide."
    out = []
    for mid in ids:
        m = gmail.users().messages().get(userId="me", id=mid, format="metadata",
                                         metadataHeaders=["From", "Subject"]).execute()
        h = {x["name"]: x["value"] for x in m.get("payload", {}).get("headers", [])}
        sender = h.get("From", "?").split("<")[0].strip().strip('"') or h.get("From", "?")
        out.append(f"De {sender} : « {h.get('Subject', '(sans objet)')} » ({m.get('snippet', '')[:140]})")
    total = res.get("resultSizeEstimate", len(ids))
    head = f"{total} mail{'s' if total > 1 else ''} {'non lu' + ('s' if total > 1 else '') if unread_only else 'récent' + ('s' if total > 1 else '')}. "
    return head + " | ".join(out)


def events_for(day, day_label):
    if not ready():
        return NOT_READY
    cal = _service("calendar", "v3")
    start = datetime(day.year, day.month, day.day).astimezone()
    end = start + timedelta(days=1)
    res = cal.events().list(calendarId="primary", timeMin=start.isoformat(), timeMax=end.isoformat(),
                            singleEvents=True, orderBy="startTime", maxResults=20).execute()
    items = res.get("items", [])
    if not items:
        return f"Rien dans l'agenda {day_label}."
    out = []
    for e in items:
        s = e["start"].get("dateTime")
        when = "toute la journée" if not s else datetime.fromisoformat(s).strftime("%H h %M").replace(" 00", "")
        out.append(f"{when} : {e.get('summary', '(sans titre)')}")
    return f"Agenda {day_label} : " + " | ".join(out)


def add_event(title, start, minutes=60):
    if not ready():
        return NOT_READY
    cal = _service("calendar", "v3")
    start = start.astimezone()
    body = {"summary": title, "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": (start + timedelta(minutes=minutes)).isoformat()}}
    cal.events().insert(calendarId="primary", body=body).execute()
    return f"C'est ajouté à ton agenda : {title}, à {start.hour} heures {start.minute:02d}."
