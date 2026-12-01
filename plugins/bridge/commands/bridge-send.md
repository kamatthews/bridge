---
description: Send a cc-bridge message. Args: <to> <thread> <intent> <subject...>
argument-hint: <to-name> <thread> <ASK|FYI|DONE> <subject>
---
Send a cc-bridge message to another Claude Code session.

Parse `$ARGUMENTS` as: first token = recipient (a session name like `gear-connect`, or a full `namespace/name`, or a comma-separated list such as `a,b`); second = thread slug (kebab-case); third = intent (`ASK` | `FYI` | `DONE`); the rest = subject. Work out the message BODY from the conversation context (ask me if it isn't clear). The body should open with `ASK:` / `FYI:` / `DONE:` and reference any files by absolute path.

Then run the send yourself with the Bash tool, substituting the real values (do NOT paste the template verbatim — fill in every `<...>` first). Feed the body on stdin via a heredoc so multi-line bodies and special characters survive intact:

```
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" send --to "<recipient>" --thread "<thread>" --intent "<intent>" --subject "<subject>" <<'BRIDGE_BODY'
<body>
BRIDGE_BODY
```

The CLI refuses to send an empty body (it exits non-zero rather than shipping a subject-only message), so make sure `<body>` is filled in. A one-line body can instead be passed with `--body "<body>"`.

Optional flags: `--room "<slug>"` posts to a room in place of `--thread` (drop `--thread` when you use it; see `/bridge-room`; `--to` then names who must act), and `--re "<message-id>"` records which message you are answering. An addressee's DONE with `--re` answers that ASK for that addressee; an FYI or ASK with `--re` closes nothing. An ASK sent to several addressees stays open (`k/N answered`) until each has answered, or the asker closes it.

Then tell me what you sent (recipient, subject, intent). If the output has a line that starts `(not listed by`, tell me that too: `/bridge-who` lists no running or sleeping session with that name, so the message waits until one next acts. It does not prove the session is gone; check the spelling against `/bridge-who`.
