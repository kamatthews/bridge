---
description: List live cc-bridge sessions you can message
---
Run this and report the live sessions to me. A line marked `(asleep since <time>)` is a session the switcher has put to sleep; it is still reachable, because the switcher wakes it when it receives an ASK or a wake notice:

!`bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" who`
