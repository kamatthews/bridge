---
description: Reply to your most-recent inbound cc-bridge message (inherits recipient + thread)
argument-hint: [--id <message-id>] <ASK|FYI|DONE> <subject...>
---
Reply to the most recent message addressed to this session. The recipient and thread are inherited automatically from that message — you do NOT specify them.

Parse `$ARGUMENTS` as: an optional leading `--id <message-id>` (the message you are answering, as in the hint `/bridge-reply --id <id>`); then the next token = intent (`ASK` | `FYI` | `DONE`); the rest = subject. Work out the message BODY from the conversation context (ask me if it isn't clear). The body should open with `ASK:` / `FYI:` / `DONE:` and reference any files by absolute path.

Then run the reply yourself with the Bash tool, substituting the real values (do NOT paste the template verbatim — fill in every `<...>` first). Feed the body on stdin via a heredoc so multi-line bodies and special characters survive intact:

```
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" reply --intent "<intent>" --subject "<subject>" <<'BRIDGE_BODY'
<body>
BRIDGE_BODY
```

The CLI refuses to send an empty body (it exits non-zero rather than shipping a subject-only message), so make sure `<body>` is filled in. A one-line body can instead be passed with `--body "<body>"`.

By default the reply answers your most recent inbound message. If `$ARGUMENTS` began with `--id <message-id>`, add `--id "<message-id>"` before the heredoc to answer that one instead. An unknown id or nothing to reply to exits with code 2.

Then tell me what you sent and to whom (the command prints the inherited recipient + thread).
