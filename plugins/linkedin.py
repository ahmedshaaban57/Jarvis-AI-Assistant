"""/linkedin - Add to profile links for your certificates. Drafts and links only: you paste and save."""

COMMAND = "linkedin"
DESCRIPTION = "LinkedIn Add to profile links for your certificates (no sign-in, no auto-fill)"
USAGE = "/linkedin certificates  |  /linkedin help"


def run(arg, ctx):
    from core import linkedin_tools as L

    if not ctx.cfg.get("linkedin_tool"):
        return "LinkedIn help is off. Turn it on in Optional features (sidebar)."
    text = (arg or "").strip()
    refusal = L.refuse_if_automation(text)
    if refusal:
        return refusal
    if text.lower().startswith("cert"):
        folder = ctx.cfg.get("linkedin_certificates") or ""
        if not folder:
            return "Choose your certificates folder in Optional features first."
        try:
            certs, missing = L.load_certificates(folder)
        except (OSError, ValueError) as exc:
            return f"Couldn't read certificates.json: {exc}"
        lines = []
        for cert in certs:
            try:
                out = L.add_to_profile_link(cert)
            except ValueError as exc:
                lines.append(f"- {cert.get('name', '?')}: {exc}")
                continue
            lines.append(f"- [{cert['name']}]({out['link']})" if out["link"] else
                         f"- {out['copy']} (course: {out['where']})")
        if missing:
            lines.append("Not in certificates.json yet: " + ", ".join(missing))
        return "\n".join(lines) or "No certificates listed yet."
    return USAGE + "\n\n" + L.NEVER
