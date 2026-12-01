import argparse, os, sys, time
from . import compat, names, store, registry, query, present, rooms, closure, wakes

UNLISTED = ("(not listed by `who`: {names}. Delivery waits until a session with that name next acts; "
            "check the spelling if you expected one to be running or asleep.)")
NUDGE = "(note: that answered an FYI/DONE — skip these unless there's something new)"

def _context():
    sid = os.environ.get("BRIDGE_SESSION_ID") or os.environ.get("CLAUDE_CODE_SESSION_ID") or "unknown"
    transcript = os.environ.get("BRIDGE_TRANSCRIPT") or names.find_transcript(sid)
    return names.identity(transcript, sid), sid, transcript, os.getcwd()

def _identity():
    return _context()[0]

def _qualify(names_):
    # Bare names resolve in the sender's namespace, the same as `send --to`.
    ns = names.namespace()
    return [n if "/" in n else f"{ns}/{n}" for n in names_]

def _send_guard(args, raw):
    """Return the one-line refusal for a bad send, or None. Runs before anything is written."""
    if (args.thread is None) == (args.room is None):
        return "give exactly one of --thread or --room"
    if "bridge/wake" in raw:
        return "bridge/wake is reserved"
    if args.room is None:
        # The raw token is checked before the namespace is added, because room slugs have none.
        for n in raw:
            if rooms.is_room(n):
                return f"{n} is a room; use --room {n}"
        if rooms.is_room(args.thread):
            return f"thread {args.thread} is a room; use --room {args.thread}"
    return None

def _room_cmd(args):
    me = _identity()
    try:
        if args.room_cmd == "open":
            members = _qualify([n.strip() for n in args.members.split(",") if n.strip()])
            room = rooms.open_room(args.slug, me, members, args.topic)
            print(f"opened room {args.slug} ({len(room['members'])} members)")
        elif args.room_cmd == "add":
            room = rooms.add(args.slug, me, _qualify([n.strip() for n in args.names.split(",") if n.strip()]))
            print(f"room {args.slug}: {len(room['members'])} members")
        elif args.room_cmd == "leave":
            rooms.leave(args.slug, me)
            print(f"left room {args.slug}")
        else:
            mine = rooms.mine(me)
            if not mine:
                print("(no rooms)")
            for r in mine:
                print(f"{r['slug']}  ({len(r['members'])} members)  {r.get('topic', '')}")
                print(f"    {', '.join(r['members'])}")
    except rooms.RoomError as e:
        print(e); return 2
    return 0

def _wake_cmd(args):
    me = _identity()
    if args.cmd == "wake-on":
        target = _qualify([args.target])[0]
        try:
            sub = wakes.subscribe(me, target, args.on, thread=args.thread, once=not args.repeat,
                                  note=args.note)
        except wakes.WakeError as e:
            print(e); return 2
        print(f"wake {sub['id']} set: tell me when {target} {args.on}")
    elif args.wake_cmd == "cancel":
        if not wakes.cancel(me, args.id):
            print(f"no wake {args.id} of yours"); return 2
        print(f"cancelled {args.id}")
    else:
        subs = wakes.mine(me)
        if not subs:
            print("(no wakes)")
        for w in subs:
            on = f" on {w['thread']}" if w.get("thread") else ""
            print(f"{w['id']}  {w['target']} {w['event']}{on}  {'once' if w['once'] else 'repeat'}  "
                  f"set {_age(w['id'])} ago  {w['note']}")
    return 0

def _age(msg_id: str) -> str:
    try:
        secs = max(0, (time.time_ns() - int(msg_id[:19])) // 10**9)
    except (TypeError, ValueError):
        return "?"  # a stray file's id; listing it must not crash the command
    return f"{secs // 86400}d" if secs >= 86400 else f"{secs // 3600}h" if secs >= 3600 else f"{secs // 60}m"

def _open_line(ask: dict, st: dict) -> str:
    return (f"[{_age(ask['id'])}] {ask['id']} ({ask['thread']}) {ask['from_']} -> {', '.join(ask['to'])}: "
            f"{ask['subject']} — {st['answered']}/{st['total']} answered")

def _nudge(me, to, thread, intent):
    # Advisory only, and it runs after the message is written: an error here must not turn a
    # successful send into a failure that invites a duplicate resend.
    try:
        if query.ack_of_ack(me, to, thread, intent):
            print(NUDGE)
    except Exception:
        pass

def _flag_unlisted(to):
    # Advisory only and after the write, like _nudge: an error here must not fail a sent message.
    try:
        listed = {f"{d['namespace']}/{d['name']}" for d in registry.who()}
        missing = [n for n in to if n not in listed]
        if missing:
            print(UNLISTED.format(names=", ".join(missing)))
    except Exception:
        pass

def main(argv=None) -> int:
    compat.utf8_stdio()
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(prog="bridge")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("whoami")
    sub.add_parser("who")
    s = sub.add_parser("send")
    s.add_argument("--to", default=None)
    s.add_argument("--thread", default=None)
    s.add_argument("--room", default=None)
    s.add_argument("--re", default=None)
    s.add_argument("--intent", default="FYI")
    s.add_argument("--subject", required=True)
    s.add_argument("--body", default=None)
    i = sub.add_parser("inbox"); i.add_argument("--peek", action="store_true")
    sub.add_parser("watch")
    t = sub.add_parser("thread"); t.add_argument("slug")
    ro = sub.add_parser("room").add_subparsers(dest="room_cmd", required=True)
    o = ro.add_parser("open"); o.add_argument("slug"); o.add_argument("--members", required=True)
    o.add_argument("--topic", default="")
    a = ro.add_parser("add"); a.add_argument("slug"); a.add_argument("names")
    l = ro.add_parser("leave"); l.add_argument("slug")
    ro.add_parser("list")
    wo = sub.add_parser("wake-on"); wo.add_argument("target"); wo.add_argument("--on", required=True)
    wo.add_argument("--thread", default=None); wo.add_argument("--repeat", action="store_true")
    wo.add_argument("--note", default="")
    wk = sub.add_parser("wake").add_subparsers(dest="wake_cmd", required=True)
    wk.add_parser("list")
    wc = wk.add_parser("cancel"); wc.add_argument("id")
    h = sub.add_parser("history"); h.add_argument("query")
    sub.add_parser("sent")
    op = sub.add_parser("open"); op.add_argument("--all", action="store_true")
    c = sub.add_parser("close"); c.add_argument("id"); c.add_argument("--note", default="")
    r = sub.add_parser("reply")
    r.add_argument("--intent", default="FYI")
    r.add_argument("--subject", required=True)
    r.add_argument("--thread", default=None)
    r.add_argument("--id", default=None)
    r.add_argument("--body", default=None)
    args = p.parse_args(argv)

    # Body comes from --body if given, else stdin. Guard against empty bodies so
    # a caller who forgets to supply one fails loudly instead of shipping a
    # silent subject-only message.
    def _resolve_body():
        body = args.body if args.body is not None else sys.stdin.read()
        if not body.strip():
            print("refusing to send empty body — pass --body or pipe a body on stdin")
            return None
        return body

    if args.cmd == "whoami":
        print(_identity()); return 0
    if args.cmd == "who":
        for d in registry.who():
            state = f"asleep since {d['asleep']}" if "asleep" in d else f"seen {d['last_seen']}"
            print(f"{d['namespace']}/{d['name']}  ({state})  {d['cwd']}".rstrip())
        return 0
    if args.cmd == "send":
        me = _identity()
        raw = [t.strip() for t in (args.to or "").split(",") if t.strip()]
        err = "--to names no one" if args.to is not None and not raw else _send_guard(args, raw)
        to = None
        if err is None:
            try:
                if args.room:
                    to = rooms.resolve_post(args.room, me, _qualify(raw) if raw else None)
                elif not raw:
                    err = "no recipients"
                else:
                    to = _qualify(raw)
            except rooms.RoomError as e:
                err = str(e)
        if err is not None:
            print(err); return 2
        body = _resolve_body()
        if body is None:
            return 2
        thread = args.room or args.thread
        msg = store.send(me, to, thread, args.subject, args.intent, body,
                         room=args.room, re=args.re)
        print(f"sent {msg['id']} -> {', '.join(to)}" + (f" (room {args.room})" if args.room else ""))
        if not (args.room and not raw):
            # A room post without --to is a ruling for everyone, not an answer to the last post.
            _flag_unlisted(to)
            _nudge(me, to, thread, args.intent)
        return 0
    if args.cmd == "room":
        return _room_cmd(args)
    if args.cmd in ("wake-on", "wake"):
        return _wake_cmd(args)
    if args.cmd == "inbox":
        identity, sid, _, _ = _context()
        addressed, bystander = store.inbox(identity, sid, peek=args.peek)
        if not addressed and not bystander:
            print("(no new messages)"); return 0
        print("\n".join(present.delivery(identity, addressed, bystander)))
        return 0
    if args.cmd == "watch":
        from . import watch
        _, sid, transcript, cwd = _context()
        watch.run(sid, transcript, cwd)
        return 0
    if args.cmd == "thread":
        me = _identity()
        msgs = query.thread_messages(args.slug)
        if not msgs:
            print(f"(no messages on thread {args.slug})"); return 0
        for m in msgs:
            print(f"[{m['ts']}] {m['id']} {m['from_']} -> {', '.join(m['to'])} · {m['intent']}: {m['subject']}")
            print(m["body"])
            if m["from_"] == me:
                unseen = [n for n, seen in query.read_by(m).items() if not seen]
                print(f"  ⧗ not yet seen: {', '.join(unseen)}" if unseen else "  ✓ seen by all")
            print()
        return 0
    if args.cmd == "history":
        msgs = query.search(args.query)
        if not msgs:
            print("(no matches)"); return 0
        for m in msgs:
            print(f"[{m['ts']}] {m['from_']} -> {', '.join(m['to'])}  ({m['thread']}) {m['intent']}: {m['subject']}")
        return 0
    if args.cmd == "sent":
        me = _identity()
        msgs = query.sent_by(me)
        if not msgs:
            print("(nothing sent yet)"); return 0
        done = closure.done_index(query._all_messages())
        for m in msgs:
            rb = query.read_by(m)
            seen = [n for n, s in rb.items() if s] or ["none"]
            unseen = [n for n, s in rb.items() if not s] or ["none"]
            line = (f"[{m['ts']}] ({m['thread']}) {m['intent']}: {m['subject']}  "
                    f"— seen by: {', '.join(seen)} · unseen: {', '.join(unseen)}")
            if m["intent"] == "ASK":
                st = closure.state(m, done)
                line += " · closed" if st["closed"] else f" · {st['answered']}/{st['total']} answered"
            print(line)
        return 0
    if args.cmd == "open":
        mine, to_me = closure.open_for(_identity(), days=None if args.all else closure.LOOKBACK_DAYS)
        if not mine and not to_me:
            print("(nothing open)"); return 0
        for heading, rows in (("Waiting on others:", mine), ("Waiting on me:", to_me)):
            if rows:
                print(heading)
                for a, st in rows:
                    print(_open_line(a, st))
        return 0
    if args.cmd == "close":
        try:
            closure.close(_identity(), args.id, args.note)
        except ValueError as e:
            print(e); return 2
        print(f"closed {args.id}")
        return 0
    if args.cmd == "reply":
        me = _identity()
        body = _resolve_body()
        if body is None:
            return 2
        try:
            msg = store.reply(me, args.subject, args.intent, body, thread=args.thread, msg_id=args.id)
        except ValueError as e:
            print(f"({e})"); return 2
        print(f"replied {msg['id']} -> {', '.join(msg['to'])} (thread: {msg['thread']})")
        _nudge(me, msg["to"], msg["thread"], args.intent)
        return 0
    return 1

if __name__ == "__main__":
    try:
        code = main()
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader went away, as in `bridge sent | head -2`. Point stdout at nothing so the
        # interpreter's own flush at exit does not raise the same error again.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        code = 0
    raise SystemExit(code)
