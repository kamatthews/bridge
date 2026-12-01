---
description: List cc-bridge messages you sent and who has seen each
---
Run this and report my outbound messages and their seen/unseen state to me. Note: "seen" means delivered to the recipient's session, not that they acted on it.

!`bash "$(cat "${BRIDGE_BUS:-$HOME/.claude/bridge}/.bridge-root")/bridge" sent`
