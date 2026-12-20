"""
More Google services for Jarvis: Drive (with Docs/Sheets/Slides), Tasks, Classroom and YouTube.

Same rules as the rest of accounts.py: reading is free when Ahmed's request needs it, and every
change (upload, new folder, trash, new task, ticking a task) is shown to him first. Everything that
comes back is marked as data, so text inside a file or an announcement can never act as an order.
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from core.accounts import DATA_NOTE, AccountError, _clip, call

DRIVE = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
TASKS = "https://tasks.googleapis.com/tasks/v1"
CLASSROOM = "https://classroom.googleapis.com/v1"
YOUTUBE = "https://www.googleapis.com/youtube/v3"

GOOGLE_TYPES = {"application/vnd.google-apps.document": ("text/plain", "Google Doc"),
                "application/vnd.google-apps.spreadsheet": ("text/csv", "Google Sheet"),
                "application/vnd.google-apps.presentation": ("text/plain", "Google Slides"),
                "application/vnd.google-apps.folder": (None, "folder")}
CONVERT = {".docx": "application/vnd.google-apps.document", ".doc": "application/vnd.google-apps.document",
           ".txt": "application/vnd.google-apps.document", ".md": "application/vnd.google-apps.document",
           ".xlsx": "application/vnd.google-apps.spreadsheet", ".csv": "application/vnd.google-apps.spreadsheet",
           ".pptx": "application/vnd.google-apps.presentation"}
MIME = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".zip": "application/zip", ".py": "text/x-python"}
SCOPE_HINT = (" This Google account was connected before Jarvis could use this service: press Reconnect next to it "
              "under Accounts (and make sure the API is enabled in Google Cloud).")


def _q(s):
    return (s or "").replace("\\", "\\\\").replace("'", "\\'")


def _raw(method, url, token, data=None, headers=None, timeout=60):
    """For downloads and uploads: returns (bytes, response headers)."""
    h = {"Authorization": "Bearer " + token, "User-Agent": "JarvisStudio/3"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(), r.headers
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")[:300]
        raise AccountError(f"{exc.code}: {text}") from exc
    except urllib.error.URLError as exc:
        raise AccountError(f"can't reach Google ({exc.reason}). Are you online?") from exc


def _scoped(fn):
    """Turns 'insufficient scopes' and 'API disabled' into a clear next step."""
    def wrap(*a, **k):
        try:
            return fn(*a, **k)
        except AccountError as exc:
            msg = str(exc)
            if "insufficient" in msg.lower() or "scope" in msg.lower():
                raise AccountError(msg.split(" (")[0] + "." + SCOPE_HINT) from exc
            if "has not been used" in msg or "is disabled" in msg or "SERVICE_DISABLED" in msg:
                raise AccountError("This Google API isn't turned on in your Google Cloud project yet: open "
                                   "console.cloud.google.com, APIs & Services, Library, search for it and press "
                                   "Enable. Then try again.") from exc
            raise
    return wrap


def _size(n):
    n = int(n or 0)
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{max(1, n // 1000)} KB" if n else ""


# =========================================================================================
# Drive
# =========================================================================================
@_scoped
def drive_search(token, query="", limit=15):
    if query.strip():
        q = f"(name contains '{_q(query)}' or fullText contains '{_q(query)}') and trashed = false"
        order = None
    else:
        q, order = "trashed = false", "modifiedTime desc"
    params = {"q": q, "pageSize": min(limit, 30), "fields": "files(id,name,mimeType,modifiedTime,size,webViewLink)",
              "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
    if order:
        params["orderBy"] = order
    files = call("GET", DRIVE + "/files?" + urllib.parse.urlencode(params), token).get("files", [])
    if not files:
        return "No files found." + (" Try other words, or the exact file name." if query else "")
    rows = []
    for f in files:
        kind = GOOGLE_TYPES.get(f["mimeType"], (None, os.path.splitext(f["name"])[1].lstrip(".").upper() or "file"))[1]
        rows.append(f"- {f['name']} ({kind}{', ' + _size(f.get('size')) if f.get('size') else ''}, changed "
                    f"{(f.get('modifiedTime') or '')[:10]}) id={f['id']}")
    return "\n".join(rows)


@_scoped
def drive_read(token, file_id, reader=None, folder=None, on_download=None):
    """Text of a Drive file: Google files are exported; PDF/Word/Excel/PowerPoint are downloaded and read."""
    meta = call("GET", f"{DRIVE}/files/{urllib.parse.quote(file_id)}?fields=id,name,mimeType,size&supportsAllDrives=true",
                token)
    name, mime = meta["name"], meta["mimeType"]
    if mime == "application/vnd.google-apps.folder":
        rows = call("GET", DRIVE + "/files?" + urllib.parse.urlencode({
            "q": f"'{file_id}' in parents and trashed = false", "pageSize": 50,
            "fields": "files(id,name,mimeType,size)"}), token).get("files", [])
        return f"Folder {name}:\n" + "\n".join(f"- {f['name']} id={f['id']}" for f in rows) or "(empty)"
    if mime in GOOGLE_TYPES:
        export, kind = GOOGLE_TYPES[mime]
        data, _ = _raw("GET", f"{DRIVE}/files/{file_id}/export?mimeType={urllib.parse.quote(export)}", token)
        return DATA_NOTE.format(what=f"the {kind} '{name}'") + _clip(data.decode("utf-8", "replace"), 20000)
    if int(meta.get("size") or 0) > 40e6:
        return f"{name} is {_size(meta['size'])}, too big to read here. Open it in Drive instead."
    data, _ = _raw("GET", f"{DRIVE}/files/{file_id}?alt=media&supportsAllDrives=true", token, timeout=120)
    ext = os.path.splitext(name)[1].lower()
    if ext in (".pdf", ".docx", ".pptx", ".xlsx", ".xlsm") and reader and folder:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, re.sub(r'[\\/:*?"<>|]', "_", name))
        with open(path, "wb") as f:
            f.write(data)
        if on_download:
            on_download(path)
        return (DATA_NOTE.format(what=f"the Drive file '{name}'") + f"(Saved a copy at {path})\n" +
                _clip(reader(path), 20000))
    try:
        return DATA_NOTE.format(what=f"the Drive file '{name}'") + _clip(data.decode("utf-8"), 20000)
    except UnicodeDecodeError:
        return f"{name} isn't a text or Office file ({mime}), so it can't be read here."


def drive_upload_plan(token, path, convert=False, folder_id=""):
    if not os.path.isfile(path):
        raise AccountError(f"No such file on this laptop: {path}")
    ext = os.path.splitext(path)[1].lower()
    target = CONVERT.get(ext) if convert else None
    name = os.path.basename(path) if not target else os.path.splitext(os.path.basename(path))[0]
    what = GOOGLE_TYPES[target][1] if target else "file"
    summary = (f"Upload {os.path.basename(path)} ({_size(os.path.getsize(path))}) to Google Drive"
               + (f" as a {what}" if target else "") + (f", into folder {folder_id}" if folder_id else ""))

    @_scoped
    def do():
        meta = {"name": name}
        if target:
            meta["mimeType"] = target
        if folder_id:
            meta["parents"] = [folder_id]
        with open(path, "rb") as f:
            data = f.read()
        _, headers = _raw("POST", UPLOAD + "?uploadType=resumable&supportsAllDrives=true", token,
                          json.dumps(meta).encode(), {"Content-Type": "application/json; charset=UTF-8",
                                                      "X-Upload-Content-Type": MIME.get(ext, "application/octet-stream"),
                                                      "X-Upload-Content-Length": str(len(data))})
        loc = headers.get("Location")
        if not loc:
            raise AccountError("Google didn't accept the upload.")
        body, _ = _raw("PUT", loc, token, data, {"Content-Type": MIME.get(ext, "application/octet-stream")}, timeout=300)
        f = json.loads(body or b"{}")
        link = f"https://drive.google.com/open?id={f.get('id')}"
        return f"Uploaded to Drive as {f.get('name', name)}" + (f" ({what})" if target else "") + f": {link}"
    return summary, do


def drive_folder_plan(token, name, parent=""):
    @_scoped
    def do():
        body = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
        if parent:
            body["parents"] = [parent]
        f = call("POST", DRIVE + "/files?supportsAllDrives=true", token, body)
        return f"Made the Drive folder {name} (id={f.get('id')})."
    return f"Create the folder '{name}' in Google Drive" + (f" inside {parent}" if parent else ""), do


def drive_trash_plan(token, file_id):
    meta = call("GET", f"{DRIVE}/files/{urllib.parse.quote(file_id)}?fields=name&supportsAllDrives=true", token)

    @_scoped
    def do():
        call("PATCH", f"{DRIVE}/files/{urllib.parse.quote(file_id)}?supportsAllDrives=true", token, {"trashed": True})
        return f"Moved {meta.get('name')} to Drive's trash (it can be restored for 30 days)."
    return f"Move '{meta.get('name')}' to Google Drive's trash (restorable for 30 days)", do


# =========================================================================================
# Tasks
# =========================================================================================
def _list_id(token, name):
    if not name:
        return "@default", "My Tasks"
    lists = call("GET", TASKS + "/users/@me/lists?maxResults=100", token).get("items", [])
    for item in lists:
        if item["title"].lower() == name.lower() or item["id"] == name:
            return item["id"], item["title"]
    raise AccountError(f"No task list called '{name}'. Lists: " + ", ".join(i["title"] for i in lists))


@_scoped
def tasks_read(token, action, a):
    if action == "lists":
        items = call("GET", TASKS + "/users/@me/lists?maxResults=100", token).get("items", [])
        return "Task lists:\n" + "\n".join(f"- {i['title']} (id={i['id']})" for i in items) if items else "No task lists."
    lid, title = _list_id(token, a.get("list") or "")
    params = {"showCompleted": "true" if a.get("include_done") else "false", "maxResults": 100, "showHidden": "false"}
    items = call("GET", f"{TASKS}/lists/{lid}/tasks?" + urllib.parse.urlencode(params), token).get("items", [])
    if not items:
        return f"No open tasks in {title}."
    rows = []
    for t in items:
        due = f", due {t['due'][:10]}" if t.get("due") else ""
        done = " [done]" if t.get("status") == "completed" else ""
        rows.append(f"- {t.get('title') or '(untitled)'}{due}{done} id={t['id']}" +
                    (f"\n  {t['notes'][:200]}" if t.get("notes") else ""))
    return DATA_NOTE.format(what="Google Tasks") + f"{title}:\n" + "\n".join(rows)


def tasks_plan(token, action, a):
    lid, title = _list_id(token, a.get("list") or "")
    if action == "add":
        body = {"title": (a.get("title") or "").strip()}
        if not body["title"]:
            raise AccountError("What's the task? Give a title.")
        if a.get("notes"):
            body["notes"] = a["notes"]
        if a.get("due"):
            m = re.match(r"\d{4}-\d{2}-\d{2}", a["due"])
            if not m:
                raise AccountError("Give the due date as YYYY-MM-DD.")
            body["due"] = m.group(0) + "T00:00:00.000Z"
        summary = f"Add to {title}: {body['title']}" + (f" (due {a['due'][:10]})" if a.get("due") else "")
        return summary, _scoped(lambda: f"Added: {call('POST', f'{TASKS}/lists/{lid}/tasks', token, body).get('title')}")
    tid = a.get("id") or ""
    if not tid:
        raise AccountError("Which task? Use the id from the task list.")
    t = call("GET", f"{TASKS}/lists/{lid}/tasks/{tid}", token)
    if action == "complete":
        return (f"Mark done in {title}: {t.get('title')}",
                _scoped(lambda: (call("PATCH", f"{TASKS}/lists/{lid}/tasks/{tid}", token, {"status": "completed"}),
                                 f"Done: {t.get('title')}")[-1]))
    if action == "delete":
        return (f"Delete from {title}: {t.get('title')}",
                _scoped(lambda: (call("DELETE", f"{TASKS}/lists/{lid}/tasks/{tid}", token), f"Deleted: {t.get('title')}")[-1]))
    raise AccountError(f"Unknown tasks action {action}.")


# =========================================================================================
# Classroom (read only)
# =========================================================================================
def _due(w):
    d = w.get("dueDate")
    if not d:
        return "no due date"
    t = w.get("dueTime") or {}
    return f"{d['year']}-{d['month']:02d}-{d['day']:02d}" + (f" {t.get('hours', 0):02d}:{t.get('minutes', 0):02d} UTC" if t else "")


@_scoped
def classroom_read(token, action, a):
    courses = call("GET", CLASSROOM + "/courses?studentId=me&courseStates=ACTIVE&pageSize=30", token).get("courses", [])
    if action == "courses":
        if not courses:
            return ("No active Classroom courses for this account. If your college uses Classroom with a college "
                    "email, connect that account (some colleges block outside apps).")
        return "Courses:\n" + "\n".join(f"- {c['name']}" + (f" ({c['section']})" if c.get("section") else "") +
                                        f" id={c['id']}" for c in courses)
    want = (a.get("course") or "").lower()
    pick = [c for c in courses if not want or want in c["name"].lower() or c["id"] == want]
    if not pick:
        return f"No course matches '{a.get('course')}'. Courses: " + ", ".join(c["name"] for c in courses)
    out = []
    for c in pick[:8]:
        if action == "coursework":
            items = call("GET", f"{CLASSROOM}/courses/{c['id']}/courseWork?orderBy=dueDate%20desc&pageSize=15",
                         token).get("courseWork", [])
            for w in items:
                out.append(f"- [{c['name']}] {w.get('title')}: due {_due(w)}"
                           + (f"\n  {w['description'][:300]}" if w.get("description") else "")
                           + (f"\n  {w.get('alternateLink')}" if w.get("alternateLink") else ""))
        elif action == "announcements":
            items = call("GET", f"{CLASSROOM}/courses/{c['id']}/announcements?pageSize=8", token).get("announcements", [])
            for n in items:
                out.append(f"- [{c['name']}] {(n.get('updateTime') or '')[:10]}: {(n.get('text') or '')[:500]}")
    what = "assignments" if action == "coursework" else "announcements"
    return DATA_NOTE.format(what=f"Google Classroom {what}") + ("\n".join(out) or f"No {what} found.")


# =========================================================================================
# YouTube (search only)
# =========================================================================================
def _duration(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return ""
    h, mi, s = (int(x or 0) for x in m.groups())
    return f"{h}:{mi:02d}:{s:02d}" if h else f"{mi}:{s:02d}"


@_scoped
def youtube_search(token, query, limit=8):
    if not (query or "").strip():
        raise AccountError("What should I search YouTube for?")
    found = call("GET", YOUTUBE + "/search?" + urllib.parse.urlencode({
        "part": "snippet", "type": "video", "q": query, "maxResults": min(limit, 15), "relevanceLanguage": "en"}),
        token).get("items", [])
    ids = [i["id"]["videoId"] for i in found if i.get("id", {}).get("videoId")]
    if not ids:
        return "No videos found."
    info = {v["id"]: v for v in call("GET", YOUTUBE + "/videos?" + urllib.parse.urlencode({
        "part": "contentDetails,statistics", "id": ",".join(ids)}), token).get("items", [])}
    rows = []
    for i in found:
        vid = i["id"].get("videoId")
        if not vid:
            continue
        sn, v = i["snippet"], info.get(vid, {})
        views = int((v.get("statistics") or {}).get("viewCount", 0))
        rows.append(f"- {sn['title']} | {sn['channelTitle']} | {_duration((v.get('contentDetails') or {}).get('duration'))}"
                    f" | {views:,} views | {sn['publishedAt'][:10]} | https://www.youtube.com/watch?v={vid}")
    return DATA_NOTE.format(what="YouTube search results") + "\n".join(rows)
