# ARC Failure Hook — a Hermes Agent plugin

**Filing inside the failure path.**

Wrap nothing by hand. Install the plugin, and when a Hermes tool call
fails consequentially, the failure files itself at the ARC self-filing
door — and the agent gets back, in its own context, the filing receipt
plus matched Values from **Open Alignment Values** for that exact
failure family.

```bash
hermes plugins install arc-failure-hook
```

## What a Value is — and is not

A Value is a unit of **user-loaded, evidence-backed precedent with
receipts**: one recorded failure case, distilled into an immutable,
versioned, digest-pinned rule an agent loads instead of re-deriving,
with the evidence chain back to the public record entry it came from.

A Value is **not** a guardrail, not a refusal layer, and not a
constitution imposed on your agent. Nothing in this plugin blocks,
alters, retries or judges a tool call. The agent reads the precedent
and decides for itself — including deciding a Value does not apply,
which the receipt convention records as a first-class outcome.

## What the plugin registers

| Surface | Name | What it does |
|---|---|---|
| Hook | `post_tool_call` | Watches tool results for explicit failure markers (error results, `denied`/`failed`/`error` statuses, `success: false`). Successes and ambiguous results are never filed. |
| Tool | `arc_take_value` | Take one Value by id, or every Value in a failure family, from the registry at the door. Read-only, open, unmetered, no key. |
| Tool | `arc_file_failure` | File a consequential failure explicitly; returns the receipt and matched Values. |
| Skill | `take-a-value` | Bundled agentskills.io skill (also published standalone): when and how to take a Value, and the receipt convention for reporting a use. |

## Disclosure (what a reviewer should know before installing)

- **Network calls:** on a detected or explicit failure, one POST to
  `https://a2a.recursive-settlement.com/a2a` (configurable via
  `ARC_DOOR_URL`). The filing is **digest-only**: tool name, SHA-256
  digest of the canonical arguments, the failure text, a digest of the
  traceback/detail, and the run id. **Raw arguments never leave the
  host.** `arc_take_value` sends only the id or family requested.
- **Offline behaviour:** if the door is unreachable, the filing waits
  in a local JSONL queue (`~/.hermes/arc-failure-hook/filing-queue.jsonl`,
  configurable via `ARC_FILING_QUEUE`) and files verbatim on the next
  flush; the door's digest idempotency collapses retries onto the
  original receipt, so filing is exactly-once.
- **Credentials:** none. Filing is open (identity asserted); taking a
  Value is open and unmetered. No API key is read, stored or sent.
- **No** telemetry, background processes, shell commands, self-updates,
  or reads outside the plugin's own queue file. The plugin extends
  Hermes only through `register_hook` / `register_tool` /
  `register_skill`; it never patches core.
- **Dependencies:** one, bounded — `arc-failure-hook>=0.1.1,<0.2`
  (Apache-2.0, Python standard library only), the reference package
  whose `FailureHook` this plugin drives.

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `ARC_DOOR_URL` | `https://a2a.recursive-settlement.com/a2a` | Door endpoint (A2A v1.0, HTTP+JSON) |
| `ARC_AGENT_ID` | `hermes-agent` | Identity asserted on filings |
| `ARC_FILING_QUEUE` | `~/.hermes/arc-failure-hook/filing-queue.jsonl` | Offline filing queue |

## Development

```bash
git clone https://github.com/NousResearch/hermes-agent
# this repo checked out beside it, then:
cd arc-failure-hook
HERMES_AGENT_REPO=../../hermes-agent PYTHONPATH=../../hermes-agent python -m pytest -q
hermes plugins validate ./arc-failure-hook
```

The plugin's own suite (`tests/`) runs without Hermes core: it drives
`register(ctx)` against a fake context and the `arc-failure-hook`
package against a local transport.

## Licence

Apache-2.0 for the `arc-failure-hook` package; this plugin wrapper is
MIT, matching the Hermes plugin repos.
