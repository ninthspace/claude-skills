---
name: pi-check
description: Check whether a Claude Code skill or plugin will work in the pi coding agent, and what it would take if not. Read-only. Loads the skill in pi without calling a model, finds the Claude-only features it relies on, sizes it for a local model, and gives one verdict per skill - share as is, reword, needs an extension, or leave in Claude. Use when asked "will this skill work in pi", "can I use X in pi", "check this skill for pi", "what would it take to port this plugin to pi", or when writing a skill meant for both tools. Not for reviewing a skill's general quality, or for writing pi extensions.
license: MIT
argument-hint: "<skill-or-plugin> [more...]"
metadata:
  author: ninthspace
  version: "1.0"
---

# pi-check

Report whether each named skill or plugin works in pi, and the least work that would
make it work. Change nothing: no edits to the skill, to `~/.pi`, or to any settings.
If the user then asks for a change, make that one change as ordinary work.

Check only what was named. If nothing was named, ask which skill. Do not survey every
installed skill or suggest others to move.

## 1. Find the target

- Skill: `.claude/skills/<name>/`, then `~/.claude/skills/<name>/` (follow symlinks to
  the real folder), or a path the user gives.
- Plugin, or `plugin:skill`: the `installPath` for it in
  `~/.claude/plugins/installed_plugins.json`. The cache holds old versions too, so do
  not pick a folder by eye.

No file on disk means it is built into Claude Code: say so and stop for that target.

Read the whole `SKILL.md`, and every file it tells the model to read or run. For a
plugin, also list its `commands/`, `agents/`, `hooks/`, `.mcp.json` and any other code.

Check whether pi already has it: look in `skills` and `packages` in
`~/.pi/agent/settings.json`, in `~/.pi/agent/skills/` and `~/.agents/skills/`, and in
`.pi/` and `.agents/skills/` of the project. A pi package may already do the same job
under another name.

## 2. Load it in pi

This starts pi with only this skill and lists what loaded. It sends no prompt, so no
model runs. Use an absolute path.

```bash
(echo '{"id":"1","type":"get_commands"}'; sleep 4) |
  pi --mode rpc --offline --no-session --no-approve --no-extensions --no-skills --skill "<skill folder>"
```

`skill:<name>` in `commands` means it loads. An empty list means pi rejected it, and pi
does not print why here. The usual cause is front matter that is not strict YAML, such
as an unquoted `: ` inside `description`; a missing `description` does it too. No
response at all is a failed check, not a rejected skill: retry once with a longer
sleep. If pi is not installed, say this step was skipped.

Loading proves only that pi can read the file. It says nothing about whether the
instructions work there.

## 3. Find what depends on Claude Code

The table was checked against pi 1.12.0. pi changes quickly, so for any row that decides
a verdict, confirm it in the installed docs: `docs/` and `examples/extensions/` inside
the `@earendil-works/pi-coding-agent` package (for a managed install, under
`~/.pi/agent/install/releases/<current-version>/node_modules/`).

| In the skill | In pi |
| --- | --- |
| Read, Write, Edit, Bash | `read`, `write`, `edit`, `bash`. Works. |
| Grep, Glob | Not on by default; the model uses `bash`. Usually works. |
| `$ARGUMENTS`, `$1` | Not replaced in a skill. Arguments are added after the text, so "the user's arguments" works and the literal placeholder does not. Prompt templates do replace them. |
| `` !`command` `` lines | Not run in a skill. Tell the model to run the command. |
| `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PLUGIN_ROOT}` | Not set. Use paths relative to the skill folder. |
| `allowed-tools` | Ignored. If it was a safety limit, that limit is gone. |
| `disable-model-invocation` | Works. Run it with `/skill:<name>`. |
| Other Claude front matter (`model`, `context: fork`, `hooks`) | No effect. Matters only if the skill relies on it. |
| `/other-skill`, or the Skill tool | `/skill:<name>`, and only if that skill is in pi too. |
| AskUserQuestion | Not built in. "Ask the user, then wait" in plain text usually does. |
| Agent or Task, subagents | Not built in. Do the work in turn, or use an extension (`examples/extensions/subagent/`). |
| Task lists, plan mode | Not built in. Drop, or use an extension (`todo.ts`, `plan-mode/`). |
| WebSearch, WebFetch | Not built in. `curl` covers simple fetches; search needs an MCP server or extension. |
| `mcp__server__tool` | pi supports MCP. The server must be in pi's `mcp.json`. |
| Artifacts, claude.ai connectors, Claude in Chrome, output styles | Belong to Claude. Write a local HTML file instead of an artifact; the rest have no direct match. |
| Hooks | Extension events in TypeScript (`tool_call`, `tool_result`, `session_start` and others). |
| Plugin `commands/` | Prompt templates, if they are only text. |
| Plugin `agents/` | No built-in match; as for subagents. |

A word match is not a finding. Read the line, and class each real use as:

- **Blocks**: the skill cannot do its job without it.
- **Degrades**: it works, but loses something. Say what.
- **Harmless**: a passing mention, or a fallback is already written. Count these; do not
  list them.

Lost safety is never harmless. If a hook, `allowed-tools` or a confirmation step
protected something, say what is now unprotected.

## 4. Size it for the model

pi often runs a smaller local model. Report:

- the size of `SKILL.md` plus the files it always reads, in tokens (characters / 4,
  marked as an estimate);
- the description's length. It goes in pi's system prompt in every session, unless the
  skill has `disable-model-invocation: true`. Over 1024 characters, pi warns;
- what a small model is likely to get wrong: many steps to hold at once, long outputs in
  an exact format, judgement with no example, rules stated far from where they apply.

If the user names a model, compare the size with its context window in
`~/.pi/agent/models.json`. These are predictions; say so.

## 5. Report

Lead with the verdict. For several targets, start with a table of verdicts.

- **Share as is**: loads, nothing blocks or degrades. Give the path to add to `skills` in
  pi's settings, so both tools use one copy.
- **Reword**: plain wording would suit both tools. Give each line and its replacement.
  Prefer this to a separate pi copy, which drifts.
- **Needs an extension**: a blocking feature needs code. Name the part, the pi event or
  example to start from, and what still works without it.
- **Leave in Claude**: its purpose is a Claude feature, or little would be left.

For a plugin, give one verdict per part, then say whether the whole is worth moving. A
plugin built on hooks and subagents is a redesign, so do not present it as a conversion.

Then the findings that block or degrade, each with `file:line`, the size, and what was
not tested. End by offering one real run in pi, naming the task and model. Do not start
it unasked: it may start a model server or stop one that is in use.
