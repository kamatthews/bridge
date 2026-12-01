---
description: List ASKs still open, or close one that was answered another way
argument-hint: [--all | close <id> [note]]
---
Parse `$ARGUMENTS`. With nothing or `--all`, list open ASKs; with `close <id>`, close one.

```
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" open
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" open --all
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" close "<id>" --note "<why it needs no reply>"
```

Plain `open` shows ASKs I sent that are not yet answered or closed, and ASKs waiting on me, looking back 14 days; `--all` removes that limit. On a "Waiting on me" line, `k/N answered` is the asker's overall progress across all addressees, not mine. Close only an ASK that was answered some other way (for example in person, or in a different thread).

ASKs sent before v0.4.0 have no reply links, so they show as open even when answered. Don't re-answer them. `close` the ones you sent if they bother you (only the sender can close an ASK); the ones waiting on you drop out of plain `open` after 14 days.

Then report what is open and, if I closed one, which.
