# Claude and Codex writing guards

The guards request writing guidance before supported publishing calls. They confirm skill loads, then attach one short publishing reminder per user turn. They never read, score or rewrite the text: a reminder is not a verdict on the body.

## Install and inspect

Sparkdock provisioning installs both guards. The companion sf-toolbox change installs them on Linux. For an existing installation:

```bash
sjust sf-harness-guards
sjust sf-harness-guards info
```

`sf-harness-guards` also installs the Codex agent kubeconfig (see [Agent kubeconfig](#agent-kubeconfig)).

Use `ajust` on Linux. Start a new Claude session after installation. In Codex, open `/hooks` and review/trust the new definitions. Registration alone does not activate untrusted hooks. The installer never changes trust, approval or sandbox settings.

Remove both registrations with `sjust sf-harness-guards uninstall`. Provisioning can reinstall them. For a persistent runtime opt-out, set an environment variable before starting the agent:

- `SPARKDOCK_WRITING_GUARD=0`: skip writing guidance and reminders; retain CLI platform requirements.
- `SPARKDOCK_GH_GATE=0`: skip the entire guard in either agent.

Both accept `0`, `off`, `false` and `no`, ignoring case and whitespace. They do not prevent the agent from loading skills independently.

Ansible tags `claude-gh-gate` and `codex-writing-guard` install only the named agent. Use `writing-guard` for both. Empty `CLAUDE_CONFIG_DIR`, `CODEX_HOME` and `XDG_CACHE_HOME` values use their home-directory defaults.

## Coverage

| Transport                                                                    | Requirement                      |
| ---------------------------------------------------------------------------- | -------------------------------- |
| Recognized `gh` / `glab` shell commands                                      | Corresponding CLI skill          |
| CLI issue, PR/MR, comment, review and release authoring                      | CLI skill and `sf-writing-style` |
| Explicit CLI API writes                                                      | CLI skill and `sf-writing-style` |
| Supported Slack message sends, replies, updates and scheduling               | `sf-writing-style`               |
| Supported GitHub/GitLab MCP issue, PR/MR, comment, review and release writes | `sf-writing-style`               |

Connector reads do not require writing guidance. MCP coverage uses explicit operation names in `writing_guard.requirements`, including Claude Slack names and prefixed Codex app names. Unknown operations are not classified by guessing whether their arguments look like prose.

Shell coverage includes direct commands, absolute executable paths, simple chains, assignments, `env`, `command`, `rtk`, `rtk proxy` and `rtk-run`. API requests with fields or a non-GET/HEAD method conservatively count as writes.

## Loading and reminders

Claude confirms successful `Skill` calls through `PostToolUse`. A failed call never counts as a load.

Codex confirms a load once every non-empty line of the installed skill has come back in Bash tool results that name the file (`<skill>/SKILL.md`), across one or more commands. Codex shows the model about 10,000 tokens of each command's output and cuts the middle of longer output, and hooks receive the same cut text. The denial therefore lists `sed -n 'a,bp'` commands for the lines still missing, each well under that limit, so a large skill is read once, in parts, and no range is read twice. Native loaders are not tracked.

The first supported call, read or write, is denied once while the guard requests any missing available required skills. For a publishing call the request also asks the agent to read any task-specific references required by those skills and revise its prepared text before retrying. If the load is not confirmed, the next attempt proceeds with a notice, as described below.

Claude also tracks the `sf-writing-style` references it reads with the `Read` tool; a shell command such as `cat` does not count. Once that skill is loaded, a publishing call is denied until the session has read `references/platforms.md`, and a PR or MR description (`gh pr create/edit`, `glab mr create/update`, an `api` call to `pulls` or `merge_requests` with prose, or the matching MCP tools) also needs `references/pr-mr-descriptions.md`. The denial names the exact installed path, so the next action is a read, not the same command. It repeats while a reference is still unread. A context compaction clears the record, so the references are read again. A reference that is not installed is skipped with a one-time notice, and nothing is required when `sf-writing-style` did not load. Codex has no `Read` tool, so it confirms a reference the way it confirms a skill: every non-empty line must come back in shell commands that name the file, and the denial lists the ranges still missing. Codex asks for a reference twice and then lets the call through with a notice.

A `gh api` or `glab api` call counts as a publishing call only when it sends a `body`, `description`, `note`, `title`, `message`, `comment` or `content` field, a GraphQL `query`, or `--input`. Starting a pipeline or adding a label does not.

If the skill was already loaded, the first publishing call of each user turn is not blocked and carries a short review reminder as `additionalContext`. The reminder tells the agent to apply the parent skill and any task-specific reference it requires. The hook returns no permission decision, so the normal approval flow still applies to the call. The reminder reaches the model together with the tool result. It states that the text was not evaluated. Later writes in the same user turn proceed without another reminder. A new user prompt resets only the reminder; it does not force a full reload.

Resume preserves confirmations. Startup, clear and compaction reset them. State is separate for each engine and session, and also uses `agent_id` when supplied. Codex does not document an agent identifier on every tool event, so isolation of Codex subagents is not guaranteed by this adapter.

The hooks run local Python and never call a model or inject full skill bodies. Reminders and retries still consume some tokens. Loading a skill does not guarantee that the model follows it.

## Missing skills and failures

Claude discovery checks personal and ancestor project `.claude/skills` locations, honoring `CLAUDE_CONFIG_DIR` and local skill overrides. Codex discovery checks `CODEX_HOME/skills` (deprecated by Codex), `~/.agents/skills` and ancestor `.codex/skills` and `.agents/skills` locations, like Codex. It honors disabled entries in those `config.toml` files and requires Python 3.11 or newer to parse them. Other discovery locations, profile overrides and plugin-only skills are not resolved.

Unavailable, empty, unreadable, broken-link and manual-only skills are skipped. Each skill gets at most one load request per context. If the load is not confirmed, the next attempt proceeds with a notice. Invalid input, corrupt state and inaccessible storage also fail open. A busy state lock is retried for up to one second before failing open. This is a workflow aid, not a security boundary.

Installation preserves unrelated hooks and backs up existing JSON files. Re-running enable repairs partial registrations. `sf-harness-sync` runs `claude-gh-gate.py repair` first, before it fetches anything, so an offline sync still repairs. When the guard is registered in the user settings, repair completes a partial registration and resets the matchers of the guard's own entries to the current ones, including customised matchers; it never enables a guard that is off. Claude reads hook matchers at session start, so a repair takes effect in a new session.

A registration whose `PostToolUse` matcher does not include `Read` cannot record reference reads. When the user settings show such a matcher, the guard skips the reference check with a one-time notice. A stale registration in project, local or managed settings, or a repair the open session has not reloaded, is caught from the session instead: when no Read result has reached the hook, a reference is requested once and the next call passes with a notice. A reference is requested at most twice per context: startup, clear and compaction reset the count. The notices say to run `sf-harness-guards` and start a new Claude Code session. The shared installer reports a change when either registration changes. Malformed Codex settings and malformed Claude hook objects are not overwritten.

## Diagnostics and limits

`sf-harness-guards info` reports registrations, bypasses and coverage. In Codex, `/hooks` remains the authority for trust and activation.

State lives under `${XDG_CACHE_HOME:-~/.cache}/sparkdock/{claude,codex}-skill-gate/`. Each private JSON file records confirmed/requested/skipped skills and the last matched tool decision, including the notices and reminder context it emitted. It does not record message bodies. Read this state together with hook events to distinguish a skipped check from a confirmed load.

Chat-only drafts, arbitrary scripts, aliases, dynamic shell syntax, heredocs, unknown connector tools and hosted tools are outside coverage. Nested tool execution depends on the host emitting hook events; only direct fixture MCP and shell paths have live coverage tests. Sending input to an existing Codex shell session does not trigger a new `PreToolUse` check.

## Validation and references

Run `just test-python` for classifier, runtime, installer and lifecycle tests. Live tests use isolated settings, fixture skills, an inert CLI and a local Slack MCP server. No real messages or PRs are published by those tests.

- [Codex hooks and tool coverage](https://learn.chatgpt.com/docs/hooks#tool-coverage)
- [Codex hook trust](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks)
- [Claude skill content lifecycle](https://code.claude.com/docs/en/skills#skill-content-lifecycle)
- [Shared guard live test results](shared-writing-guard-results.json)
- [Earlier Claude-only test results](claude-writing-guard-results.json)

## Agent kubeconfig

Codex shells get `KUBECONFIG=~/.local/state/agents/kube/config` through `shell_environment_policy.set` in `$CODEX_HOME/config.toml`, so `gcloud container clusters get-credentials` and `kubectl config` write there instead of `~/.kube/config`. Claude Code gets the same value from the SparkFabrik managed settings.

Codex running with `workspace-write` needs `~/.local/state/agents/kube` in `sandbox_workspace_write.writable_roots` to fetch credentials; a root that granted `~/.kube` no longer covers it. A project `.codex/config.toml`, or a shell profile that exports `KUBECONFIG` itself, can still override the value, and the installer cannot see either. The installer adds one marked line, and `uninstall` removes only that line. It refuses a config that already sets `KUBECONFIG` or writes `shell_environment_policy` inline, and a symlinked or foreign-owned state directory. The Ansible tag is `agent-kubeconfig`.
