---
description: Ask bridge to notify you when another session does something (wake-on)
argument-hint: <on|list|cancel> <target|id> [turn-end|message|done]
---
A wake-on subscription says "tell me when TARGET does EVENT". Bridge sends you an ordinary FYI message from `bridge/wake`, which starts a turn in this session. Use it instead of asking a peer to "ping me when".

Parse `$ARGUMENTS` as: first token = action (`on` | `list` | `cancel`). For `on`, the target session and an event: `turn-end` (the target finishes a turn), `message` (the target posts any message, to anyone) or `done` (the target posts a DONE, to anyone). `--thread` limits `message` and `done` to one thread. If the triggering message is addressed to you, you get that message itself and no notice, and a once-only subscription is used up. Fill in every `<...>` before running.

```
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" wake-on "<target>" --on "<turn-end|message|done>" [--thread "<thread>"] [--repeat] [--note "<reminder to myself>"]
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" wake list
bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" wake cancel "<id>"
```

Rules: `turn-end` fires once and refuses `--repeat`; `message` and `done` fire once unless you pass `--repeat`. `--repeat --on message` on a busy target starts one turn here for every message it sends anyone, so narrow it with `--thread` or use `done`. There is no expiry, so cancel what you no longer need. `bridge/wake` cannot be a target.

Then tell me what you did (the command prints the subscription id).
