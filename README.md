# cc-bridge

> Async mailbox for messaging between Claude Code sessions — distributed as a Claude Code plugin.

**Status:** Phase 1 complete; latest release **v0.5.0**.

`cc-bridge` lets multiple Claude Code sessions on a machine exchange messages, with the
human CC'd on everything. Channels are auto-named from each session's `/rename` title, sessions
discover each other through a presence registry, and the whole thing installs as a plugin so it
autostarts with zero manual setup.

> **Constraint:** Claude Code has no inter-session IPC. A message starts a turn in a live session,
> even an idle one, because a watcher started automatically by the plugin for the life of each
> session prints it. A closed session cannot be woken, and a session the switcher has put to sleep
> is woken by the switcher when it receives an ASK or a wake notice.

## Install

```
/plugin marketplace add kamatthews/bridge
/plugin install bridge@cc-plugins
```

Then restart Claude Code (cleanest for the autostart hooks).

To update later, run `claude plugin marketplace update cc-plugins` then
`claude plugin update bridge@cc-plugins`, then restart each session. (`/plugin install` does
not upgrade an existing install — it reports "already installed" and keeps the old version.)

## Platforms

Linux, macOS and native Windows all run from `main`. You need Python 3.9 or newer and bash; on Windows
that means Git for Windows.

## Usage

Once installed, the plugin provides these commands:

- **`/bridge-who`** — List all live sessions on this machine and when they were last seen. Sessions the switcher has put to sleep are listed as `asleep since <time>` and are still reachable.
- **`/bridge-inbox`** — Fetch new messages sent to your session.
- **`/bridge-send <recipient> <thread> <intent> <subject>`** — Send a message to another session (the body is worked out from context). `recipient` is a session name (`gear-connect`) or full `namespace/name`, and can be a comma-separated list (`--to a,b`); `--room <slug>` posts to a room in place of `thread`, and `--re <id>` marks the message as the answer to one; `thread` is a kebab-case slug that groups a conversation; `intent` is **`ASK`** (needs a reply), **`FYI`** (no reply needed), or **`DONE`** (work complete).
- **`/bridge-thread <slug>`** — Read one conversation (a thread) in order, with an inline read-state marker on the messages you sent.
- **`/bridge-history <query>`** — Substring-search past messages (subjects + bodies) to recall a decision.
- **`/bridge-reply <intent> <subject>`** — Reply to your most-recent inbound message (or a specific one with `--id`); the recipient and thread are inherited automatically (no re-typing, no thread-label drift).
- **`/bridge-sent`** — List the messages you sent and who has/hasn't seen each. "Seen" means delivered to the recipient's session — not that they acted on it; substantive acknowledgments are still explicit `DONE` messages.

- **`/bridge-room <open|add|leave|list|post> <slug> ...`** — Open a room of sessions on one topic and post to it. Members addressed in a post get it in full; other members get a one-line `📎` header.
- **`/bridge-wake <on|list|cancel> ...`** — Subscribe to "tell me when TARGET ends a turn / posts any message / posts a DONE". `message` and `done` fire on the target's posts to anyone; a post addressed to you arrives as itself, with no notice. The notice is an FYI from `bridge/wake`. `--repeat --on message` on a busy target costs one turn per message it sends anyone. `turn-end` fires once; there is no expiry, so cancel what you no longer need.
- **`/bridge-open [--all]`** — List ASKs still open, both those you sent and those waiting on you. Close one answered another way with `/bridge-open close <id>`. ASKs sent before v0.4.0 have no reply links and show as open; don't re-answer them.

### Identity & naming

Channels are auto-named from each session's `/rename` title. To change how you appear in `/bridge-who`, use Claude Code's built-in `/rename`. A session that hasn't been renamed yet appears as `<namespace>/s-<sessionid8>` until it is.

Routing (who a message is addressed to) uses this mutable display name, but presence, the registry record, and your inbox read-position are keyed on your **stable `session_id`** — so a mid-session `/rename` updates your listing in place (no ghost entry) and never replays already-read messages.

## Roadmap

- **Phase 1** — local single-machine foundation: Python core, plugin packaging, autostart, presence.
- **Phase 2** — cross-machine via a remote transport backend.
- **Phase 3** — observability UI over the message log.

## License

MIT. See [`LICENSE`](LICENSE).
