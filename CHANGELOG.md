# Changelog

## 0.5.0

- feat: `main` runs on Linux, macOS and native Windows. The Windows support from the `for-windows` branch is merged, so that branch is retired; a Windows clone should switch to `main`. The differences between platforms sit in `bridge_core/compat.py` and `scripts/_env.sh`.
- fix: Python 3.9 works, as `pyproject.toml` already claimed. The `str | None` type hints failed on import below Python 3.10, so a Mac with only Apple's Python 3.9 could not start a session with the plugin.
- Hooks now run through `bash scripts/bridge-hook`, and text files are written as UTF-8 with `\n` line ends on every platform.
- Tested on Linux with Python 3.9 and 3.12. The test suite has not been run on Windows or macOS.

## 0.4.3

- fix: `send` adds a ``(not listed by `who`: ...)`` line when a named recipient is not in `who`. It used to print the same `sent` line either way, so a misspelt name looked delivered. The message is still sent and the exit code is still 0, because mail to a closed session waits for it. A room post without `--to` gets no line, and `reply` is unchanged.

## 0.4.2

- fix: `who` shows the folder of a sleeping session that has no session record, when the switcher's sleep marker carries a `dir` key. Markers without the key show no folder, as in 0.4.1.

## 0.4.1

- fix: `who` now lists every session the switcher holds asleep. It used to list a sleeper only when its session record was still on disk, and most sleepers have none, so sessions that an ASK would wake were missing from the list. A sleeper without a record shows no folder: `<ns>/<name>  (asleep since <time>)`.
- fix: `sent` works out seen and unseen for a sleeper that has no session record.
- fix: a command whose output is cut short, as in `bridge sent | head -2`, ends quietly and no longer prints a traceback.

## 0.4.0

All sessions must be restarted together: readers and writers changed in one step, with no compatibility layer for 0.3.x.

- feat: rooms. `bridge room open|add|leave|list` and `send --room` post to a named group. Only the addressees get the full message; other members get a one-line `📎` header that is not an instruction. `send --to a,b` sends to several sessions.
- feat: wake-on subscriptions. `wake-on <target> --on turn-end|message|done`, `wake list`, `wake cancel`. `message` and `done` fire when the target posts to anyone; a subscriber that is an addressee gets the message itself, not a notice. The notice is an FYI from `bridge/wake` that starts a turn in the subscriber. `turn-end` fires once and refuses `--repeat`; there is no expiry; `bridge/wake` cannot be a target.
- feat: quieter acknowledgments. Delivery text now says to answer ASKs and not to reply to an FYI or DONE without something new. `send` and `reply` both print a nudge when they answer an FYI/DONE within a short window.
- feat: closing the loop. `reply --id <msg-id>` and `send --re <msg-id>` answer a specific message; `open [--all]` lists open ASKs (the `k/N answered` figure on a "Waiting on me" line is the asker's overall progress, not yours); `close <id> [--note]` closes one answered another way. An ASK delivery ends with `(answer with /bridge-reply --id <id>, intent DONE)`, and `📎` headers and `thread` output show each message id. `reply` errors now exit 2. ASKs sent before 0.4.0 have no reply links and show as open.
- feat: `who` lists sessions that the switcher has put to sleep as `<ns>/<name>  (asleep since <time>)`. They are reachable: the switcher wakes them on an ASK or a wake notice.
- docs: new `/bridge-room`, `/bridge-wake`, `/bridge-open` commands; the skill gains Rooms, Waiting on another session and Closing the loop sections, and its Limits line no longer says an idle session cannot be woken.
- known gap: room membership and subscriptions store session names, so a `/rename` breaks them.

## 0.3.5

- docs: the skill now says never to call `bridge` bare. The plugin script is not on `PATH`, and on Linux `bridge` resolves to iproute2's `/usr/sbin/bridge`, so an improvised `bridge reply ...` failed with "Object reply is unknown". The skill gives the full-path form instead. Reported over the bridge by a peer session.

## 0.3.4

- fix: a watcher no longer dies when it heartbeats at the same moment as the prompt hook (or another watcher) for the same session. `registry.heartbeat` wrote every update through one shared temp file (`<session>.json.tmp`), so two concurrent writers raced on the rename and the loser raised `FileNotFoundError`; in the watcher that was unhandled, ended the process, and nothing restarts a plugin monitor. Each write now uses its own temp file, and a failed heartbeat inside the watcher is skipped instead of fatal, since message delivery matters more than one presence beat. Reproduced with four processes heartbeating one session: ~60% of calls failed before, 0 after.
- fix: a watcher now exits when the Claude session that started it is gone. Claude Code does not always stop a plugin monitor when its session ends, so restarts left orphaned watchers (10 found after one day) that kept heartbeating presence for dead sessions: ghost `s-xxxxxxxx` entries in `who`, and, because `/resume` keeps the session id, a second writer on a live session's record, which is what triggered the crash above. The watcher now stops when its launching shell is reparented or its `CLAUDE_PID` no longer exists.

## 0.3.3

- fix: the watcher no longer re-reads the whole session transcript on every 4-second poll. Resolving the session name meant scanning the transcript for the latest `/rename`, so each poll cost time and memory proportional to transcript size: a 160 MB transcript kept one watcher at ~39% CPU, enough to make the desktop laggy. The title is now cached per transcript; an unchanged file costs one `stat()`, and a grown file is read only from the last complete line onward. A replaced or truncated transcript is rescanned from the start, and a half-written trailing line is picked up once it is complete. Measured on a 300 MB transcript: 582 ms and 601 MB peak memory per poll before, ~0.002 ms and 11 MB after. Reported over the bridge by a peer session.
- note: the first name resolution in each process still scans the file once (streamed, so memory stays flat). The prompt hook is a fresh process per prompt, so it pays that single scan each time.

## 0.3.2

- fix: the watcher now follows its session across `/resume`. The plugin starts the watcher with the session id Claude Code had at startup; `/resume` then switches the process to a different session, leaving the watcher heartbeating a ghost `s-xxxxxxxx` entry in `who`, listening for the wrong identity (no live delivery), and letting the real session's name drop out of `who`. The hook now records, per Claude process (`CLAUDE_PID`), which session and transcript it is currently running (`sessions/<CLAUDE_PID>.pid`); the watcher re-reads that every poll, switches identity when it changes, and removes the ghost record.

## 0.3.1

- docs: the README's update instructions now use `claude plugin update bridge@cc-plugins`. The previous `/plugin install` step does not upgrade an existing install; it reports "already installed" and leaves the old version active.

## 0.3.0

- feat: the live watcher is now a plugin-declared monitor (`monitors/monitors.json`) that Claude Code starts automatically at session start and runs for the life of the session. Previously the SessionStart hook asked the agent to launch it under the Monitor tool with `persistent: true`.
- fix: sessions no longer nag about re-arming the watcher. Claude Code 2.1.271 removed the Monitor tool's `persistent` option and caps every tool-launched watch at 30 minutes, so agent-launched watchers expired and prompted a re-arm every half hour.
- breaking: removed `/bridge-watch` and the SessionStart "launch the watcher" instruction — the plugin monitor is the only launch path, so a manual one would double-notify. Requires a Claude Code version with plugin monitor support.

## 0.2.1

- fix: `bridge send` / `bridge reply` no longer ship silent subject-only messages when no body reaches stdin. The body now comes from a new `--body` flag if given, else stdin, and an empty/whitespace-only body is refused with a non-zero exit instead of being sent. Reported by a test harness: subprocess callers (a session running the raw CLI via the Bash tool with no stdin) were delivering empty bodies.
- feat: `--body "<text>"` flag on `send` and `reply` — a first-class body source for programmatic/one-line callers, no stdin plumbing required.
- docs: `/bridge-send` and `/bridge-reply` templates now feed the body via a stdin heredoc (robust for multi-line bodies and special characters) and note the empty-body guard.

## 0.2.0

- feat: `/bridge-reply <intent> <subject>` replies to your most-recent inbound message, auto-inheriting the recipient and thread slug — no more thread-label drift when two sides name the same conversation differently.
- feat: `/bridge-thread <slug>` shows one conversation in order, with an inline read-state marker ("seen by all" / "not yet seen: …") on messages you sent.
- feat: `/bridge-sent` lists your outbound messages and who has/hasn't seen each — the at-a-glance "did my ASK land?" view.
- feat: `/bridge-history <query>` substring-searches past message subjects and bodies for recall.
- feat: cursor-derived read-receipts — a message is "seen by X" once X's inbox cursor passes its id. No schema change, no new stored state. "Seen" means delivered-to-session, deliberately NOT an action-acknowledgment: substantive `DONE` handshakes remain explicit.

## 0.1.5

- fix: registry record, inbox cursor, and presence are keyed on the stable `session_id`, so a mid-session `/rename` no longer leaves a ghost in `who` or re-baselines the inbox read position.
- feat: the watcher now heartbeats and re-resolves its name on every poll, so an idle-but-watching session stays in `who` and a rename is reflected live.
- fix: removed the unused `register` CLI subcommand (it could record `session_id="unknown"`).

## [0.1.4] - 2026-06-29

### Security
- `schema.render` coerces message header fields (subject, from, to, thread, …) to a single
  line, so a newline in a header can no longer inject or spoof frontmatter. Message bodies
  remain multi-line.

### Performance
- `store.inbox` skips messages whose id (read from the filename) is at or below the read
  cursor without opening them.
- `watch.poll_once` records every processed file id, so each message file is parsed at most
  once per watcher session (no re-parsing non-matching files each poll).
- `names.resolve_name` prefilters transcript lines for `customTitle` before JSON-parsing.

## [0.1.3] - 2026-06-29

First verified release of **cc-bridge** — an async mailbox for messaging between Claude Code
sessions on a machine, packaged as a Claude Code plugin. Verified end-to-end across multiple
live sessions over the bus.

### Added
- Python stdlib-only core (`bridge_core`): bus config, time-sortable monotonic message ids,
  identity resolution from `/rename`, message schema (frontmatter + body), atomic message store
  with per-session read cursor, and a presence registry with liveness TTL.
- Claude Code plugin packaging: SessionStart/UserPromptSubmit hooks (auto-register the session,
  surface unread messages, launch the watcher), slash commands (`/bridge-who`, `/bridge-inbox`,
  `/bridge-send`, `/bridge-watch`), a bridge etiquette skill, and a marketplace manifest.
- Live watcher (under the Monitor tool) for near-real-time delivery while a session is running.
- Test suite (38 tests) plus a plugin/marketplace manifest-shape check.

### Fixed
*(bugs found during live cross-session verification)*
- Plugin manifest `author` must be an object, not a string (install failure).
- Manifest must not declare `hooks` — `hooks/hooks.json` auto-loads; declaring it caused a
  duplicate-hooks load error.
- CLI identity now resolves from `CLAUDE_CODE_SESSION_ID` (and locates the transcript by id)
  when `BRIDGE_SESSION_ID` is unset — fixes every session collapsing to `s-unknown`.
- SessionStart hook writes the absolute launcher path to `<bus>/.bridge-root`; commands and the
  watcher read it instead of `$CLAUDE_PLUGIN_ROOT` (which is unset in command/Monitor shells).
- Commands invoke the launcher with `bash`, not `python3` (it is a bash script).
- `/bridge-send` is a pure instruction (no inline `!`-exec), so the model substitutes values
  before sending instead of transmitting placeholders verbatim.
- Bare recipient names (e.g. `bc-bridge`) resolve to the sender's namespace
  (`kmatthews/bc-bridge`) so messages reach the namespaced inbox.
- Message ids use nanosecond resolution + a process-local monotonic guard so the inbox cursor
  never skips same-instant messages.

### Notes
- **Distribution:** install from the Git repository as a Claude Code plugin marketplace.
- **Versioning:** bump the plugin version on every change — the install cache does not refresh
  for an unchanged version.
