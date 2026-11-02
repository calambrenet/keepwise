SECTION_PREFIXES = {
    "user_": "users",
    "team_": "teams",
    "client_": "clients",
    "rule_": "rules",
    "project_": "projects",
    "token_": "tokens",
    "audit_": "audit",
}


def navigation(request):
    """Expose the current panel section so the top bar can highlight it."""
    match = getattr(request, "resolver_match", None)
    url_name = (match.url_name or "") if match else ""
    if url_name == "home":
        return {"nav_section": "home"}
    for prefix, section in SECTION_PREFIXES.items():
        if url_name.startswith(prefix):
            return {"nav_section": section}
    return {"nav_section": ""}
