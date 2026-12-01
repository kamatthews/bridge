---
description: Open, change or list a cc-bridge room, or post to one
argument-hint: <open|add|leave|list|post> <slug> [members...]
---
A room is a named group of sessions working one topic. Open one when three or more sessions share a topic, or when you would otherwise send the same body to several sessions. Keep rooms small and to one topic.

Parse `$ARGUMENTS` as: first token = action (`open` | `add` | `leave` | `list` | `post`); then the room slug and any member names. Fill in every `<...>` before running; do NOT paste the template verbatim.

Open a room (members is a comma-separated list of session names; you are added automatically):

```
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" room open "<slug>" --members "<a,b,c>" --topic "<topic>"
```

Add members, leave, or list rooms:

```
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" room add "<slug>" "<a,b>"
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" room leave "<slug>"
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" room list
```

Post to a room. Address `--to` to the one session that must act; every other member sees only a one-line header. Leave `--to` off for a lesson, ruling or correction that everyone should get. Feed the body on stdin via a heredoc:

```
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" send --room "<slug>" --to "<addressee>" --intent "<intent>" --subject "<subject>" <<'BRIDGE_BODY'
<body>
BRIDGE_BODY
```

An action ask must name its addressee and the exact item: repo, MR or tag, and SHA. The CLI refuses an empty body.

Then tell me what you did (the command prints the result).
