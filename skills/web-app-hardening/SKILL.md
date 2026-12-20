---
name: web-app-hardening
description: Review my web app's source code and config for OWASP Top 10 security risks and explain each fix: parametrised SQL queries, output encoding in the template against XSS, login and password storage (md5 to bcrypt), access checks, security headers, cookie flags, CSRF
---

# Harden your own web app (OWASP Top 10, defensive)

## Quick answer
1. Ask which app and where its code is, or which responses he already saved or pasted. Only his own app.
2. Map it with `list_files` (routes, templates, settings, requirements.txt or package.json), then `read_file` the files that handle input, login, database and settings. Check them against the checklist below, inside the app's folder only.
3. For each finding give: **risk** (OWASP name), **where** (`file:line`), **why it's a problem** in one sentence, and **the fix** as a short corrected snippet.
4. Most serious first. Change nothing; offer to apply the fixes with `edit_file` one at a time after he says yes.

**Rules:** read code and saved text only. Send no request to any host, write no attack payloads, change no proxy or certificate settings. If he asks to "test" a live site, say this skill reviews code and config, and that testing is switched off for now.

## Checklist (what to look for, and the fix)
- **Injection.** SQL built with f-strings, `+` or `.format` (`f"SELECT ... {user_id}"`); `os.system`, `subprocess(..., shell=True)` or `eval` on input. Fix: parametrised queries (`cur.execute("SELECT * FROM users WHERE id = ?", (user_id,))`) or the ORM; `subprocess.run([...])` with a list and no shell.
- **XSS (output encoding).** `|safe`, `Markup(...)`, `render_template_string` with input, autoescape turned off, `innerHTML` or `dangerouslySetInnerHTML` with user data. Fix: keep template autoescaping on, use `textContent`, encode for the context (HTML, attribute, JS, URL).
- **Broken access control.** Routes with no login or role check; an id taken from the URL and used without checking the record belongs to the logged-in user. Fix: check on the server for every request, deny by default, filter by owner (`WHERE id = ? AND owner_id = ?`).
- **Authentication.** Passwords plain or md5/sha1 (use bcrypt or argon2); a hardcoded `SECRET_KEY`; no login-attempt limit; sessions kept after logout.
- **Cookie flags.** Session cookies need `HttpOnly`, `Secure` (on HTTPS) and `SameSite=Lax` or `Strict`. In Flask: `SESSION_COOKIE_HTTPONLY`, `SESSION_COOKIE_SECURE`, `SESSION_COOKIE_SAMESITE`.
- **CSRF.** State-changing forms (POST) with no CSRF token. Fix: Flask-WTF/`CSRFProtect`, Django's `{% csrf_token %}`, or a SameSite cookie plus a token.
- **Misconfiguration.** `debug=True` outside his laptop, stack traces shown to users, default passwords, `CORS(*)` with credentials.
- **Security headers.** `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` (or CSP `frame-ancestors`), `Strict-Transport-Security` on HTTPS, `Referrer-Policy`. Show where to set them (an `after_request` hook, middleware or the web server config).
- **Secrets and crypto.** Keys or passwords in code or a committed `.env`; `verify=False`; HTTP logins. Fix: env variables, `.gitignore`, HTTPS.
- **Outdated components.** List versions in requirements.txt or package.json; flag unpinned or very old ones. He checks advisories himself; nothing is downloaded.
- **SSRF and logging.** The server fetching a URL the user typed (fix: a host allowlist); failed logins not logged, or passwords written to logs.

## Saved responses
From pasted or saved response headers: missing security headers, cookies without flags, `Server`/`X-Powered-By` version leaks, stack traces. Then point to the code or config line behind each.

## Pitfalls
- One pattern isn't proof: show the real path from input to the risky call.
- Give the smallest fix that closes the risk; don't rewrite the app.
- Frameworks escape and parametrise by default; flag where that's turned off, not normal ORM use.
