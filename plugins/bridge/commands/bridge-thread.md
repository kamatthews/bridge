---
description: Show one cc-bridge conversation (a thread) in order
argument-hint: <thread-slug>
---
Run this and report the conversation to me:

!`bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" thread "$ARGUMENTS"`
