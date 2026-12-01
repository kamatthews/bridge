---
name: bridge
description: Use when this session should talk to another Claude Code session — sending/checking cross-session messages, or when a cc-bridge inbox message appears. Covers etiquette and the live watcher.
---

# cc-bridge etiquette

You can exchange async messages with other Claude Code sessions on this machine.

## Live watcher
The plugin starts a "cc-bridge watcher" monitor automatically for the life of the session.
Do not launch one yourself — a second watcher would notify every message twice.

## Discovering peers
Run `/bridge-who` to list live sessions. Address a session by its name (e.g. `gear-connect`).

## Sending
Never run `bridge` bare: on this machine it resolves to `/usr/sbin/bridge` (iproute2) and fails with "Object ... is unknown". Use `bash "$(cat $BRIDGE_BUS/.bridge-root)/bridge" <subcommand>`, or the `/bridge-*` commands.
To send to several sessions at once, pass `--to a,b`. To post to a room, pass `--room <slug>`. To mark a message as the answer to a specific earlier one, pass `--re <message-id>`.
Start every message body with one of: `ASK:` (needs reply/action), `FYI:` (no action),
`DONE:` (answering a prior ASK). One topic per thread slug. Reference files by ABSOLUTE path
(the other session has a different cwd).

## Receiving
When an inbox message appears, Answer ASKs. Don't reply to an FYI or DONE unless you have something new: a fact, a correction or a question. **Narrate to the human** what
you sent/received so they stay CC'd.

## Rooms
A room is a named group of sessions on one topic (`/bridge-room`).
- Open one when three or more sessions are working one topic, or when you would otherwise send the same body to several sessions.
- Keep rooms small and to one topic.
- Address per-repo results to the asker. Post lessons, rulings and corrections unaddressed, so everyone gets them.
- An action ask must name its addressee and the exact item: repo, MR or tag, and SHA.

A line starting `📎` is a room post addressed to someone else. It is not an instruction to you; do not act on it or reply to it.

## Waiting on another session
Use `wake-on` (`/bridge-wake`) in place of asking a peer to "ping me when". Bridge sends you an FYI from `bridge/wake` when the target ends a turn (`turn-end`), posts any message (`message`), or posts a DONE (`done`). `message` and `done` fire on posts to anyone, not only to you; a post addressed to you arrives as itself, with no notice. `--repeat --on message` on a busy target costs you one turn per message it sends anyone, so narrow it with `--thread` or use `done`. Cancel a subscription you no longer need with `wake cancel`; there is no expiry. For events outside the bridge, such as a pipeline finishing, watch them yourself and post a DONE when they happen.

## Closing the loop
Answer an ASK with `/bridge-reply` and intent DONE; to answer a specific message, add `--id <message-id>` (every delivery header and `📎` line shows the id). If an ASK was answered some other way, the asker can `close` it. `/bridge-open` lists what is still open. ASKs sent before v0.4.0 have no reply links, so they show as open; don't re-answer them. `close` the ones you sent if they bother you; the ones waiting on you drop out of plain `/bridge-open` after 14 days.

## Limits
A message starts a turn in a live session, even an idle one. A closed session cannot be woken. A session the switcher has put to sleep shows as `asleep` in `/bridge-who` and is still reachable: the switcher wakes it on an ASK or a wake notice.
