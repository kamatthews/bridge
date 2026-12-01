---
description: Search past cc-bridge messages by substring
argument-hint: <query>
---
Run this and report the matches to me:

!`bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" history "$ARGUMENTS"`
