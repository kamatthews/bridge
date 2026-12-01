"""Text shown to a session when messages are delivered to it."""

RULE = "Answer ASKs. Don't reply to an FYI or DONE unless you have something new: a fact, a correction or a question."

def delivery(me: str, addressed: list, bystander: list) -> list:
    """Lines for the hook and `inbox`; the one place delivery wording lives."""
    if not addressed and not bystander:
        return []
    out = []
    if addressed:
        out.append(f'📬 New cc-bridge message(s) for "{me}". {RULE}')
        for m in addressed:
            where = f" in room {m['room']}" if m.get("room") else ""
            out.append(f"===== {m['id']} from {m['from_']}{where} ({m['intent']}): {m['subject']} =====")
            out.append(m["body"])
            if m["intent"] == "ASK":
                out.append(f"(answer with /bridge-reply --id {m['id']}, intent DONE)")
            out.append("")
    if bystander:
        out.append("📎 Room posts not addressed to you (no action for you):")
        for m in bystander:
            out.append(f"📎 [room {m['room']}] {m['id']} {m['from_']} → {', '.join(m['to'])} ({m['intent']}): {m['subject']}")
        for slug in dict.fromkeys(m["room"] for m in bystander):
            out.append(f"(bodies: /bridge-thread {slug})")
    return out
