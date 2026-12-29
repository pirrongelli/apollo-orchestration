# 14 — Verified autonomy

**Informative guide for the v2.1.0 examples.** [Chapter 12](12-apollo-2-standard.md)
remains the Apollo 2.0 standard. This guide asks what a coordinator can infer
when a worker stops answering, a review is late or a shared note is missing.

A worker disappears just after a request. Did it fail before acting, or did the
action succeed and the reply get lost? A retry could duplicate the second
outcome. Keep the original charge, inspect the owned work and let the evidence
determine the next step.

## Run the synthetic example

From the repository root with Python 3.10 or later, run the walkthrough and its
adversarial tests. The optional example adds 15 Python tests. The discovery
command in the [reference guide](../examples/fleet/README.md) includes them
alongside the existing validator checks.

```sh
python3 examples/fleet/autonomy.py
python3 -m unittest discover -s examples/fleet -p 'test_autonomy.py' -v
```

The [walkthrough](../examples/fleet/autonomy.py) uses in-memory records and a
synthetic clock. These are independent observations. No work starts between rows.

| Observation | Output | What to do with it |
|---|---|---|
| A quota rejection ended at second 20. At second 49 the delay still applies. | `wait` | Keep the same retry time across restarts. |
| The same observation at second 50 reaches the retry time. | `resume-candidate` | Recheck authority, ownership and limits before reserving anything. |
| A reviewer reserved at second 60 has no start receipt by second 70. | `inspect` | Investigate that slot. Keep its charge and allow unrelated work to progress. |
| A matching result arrives after the review deadline. | `check-result` | Inspect its original evidence and apply the independent review rules. |
| A matching note was written at second 101 following a merge at second 100. | `True` | Only the handoff check passed. Verify the rest of completion separately. |
| A second delivery target is proposed. | `owner` | Ask for the scope decision and keep the dependent effect paused. |

The last line counts four recorded interactions. One was the initial approval,
one asked for a real decision, one repeated a question already answered, and
one historical entry had no classification. Only the repeated question counts
as avoidable.

## What the inputs mean

The caller supplies a protected assignment and independent observations.
`Claim` binds the project, work item, accountable context, session, generation,
charged attempt ordinal, original start time and an `anchor`. The anchor stands
for a protected digest of the assignment, including the brief, source snapshot,
settings, checkpoint and limits. For review it also binds the exact head, diff
base and reviewer slot. The functions check equality and syntax. The caller
authenticates the original inputs, checks ownership and observes the clock.

The example uses a small subset of the standard's identity grammar. Names and
branch labels are lowercase ASCII tokens of up to 64 characters starting with a
letter or digit, followed by letters, digits, underscores or hyphens. Anchors
and heads are respectively 64 and 40 lowercase hexadecimal characters.
Times are nonnegative integer seconds on the same clock. Counters exclude
booleans. Reasons and proof summaries are printable, nonblank text of at most
512 characters. An unavailable observation stays unknown.

## Recover only before any action

`recovery(expected, receipt, budget, now)` compares the current assignment with
both the rejection and the ledger. A `Rejection` records its kind, end time and
authenticated observations that the owned process group stopped, the original
clean checkout is unchanged and the action count is exactly zero. A dead process,
a missing response or an unknown effect leaves the result at `hold`. Inspect and
reconcile the original work before considering another attempt.

`Budget` records cumulative charges, the ceiling, protected verification reserve,
fixed deadline, last handled generation, consecutive same-cause failure count
and whether a stop applies. The example assumes one ordered ledger with the
current work attempt charged last. It holds at the third same-cause failure,
on an already handled generation, at cutoff or when work would take the reserve.

A transient rejection suggests resuming the same session. A confirmed lost
session suggests a `fresh-candidate` from the retained checkpoint with the
same settings. Quota delay starts at the recorded rejection time and lasts
30 seconds per generation, capped at 300 seconds. A delay reaching the cutoff
leaves the work on hold.

The functions keep no state. Repeating identical inputs yields identical advice.
A real coordinator needs an atomic check of the same assignment and generation,
a durable reservation and a charge **before** any effect. Preserve spent history
and enforce all resource, output, time and permission limits on every restart.

## Inspect a stalled review

`review(expected, progress, deadline, now)` reads one reserved slot.
`Progress` carries its assignment, an authenticated `started` or `result` phase,
and the observation time. Missing start evidence gets up to ten seconds of
grace, bounded by the deadline. A started review reaching the deadline also
returns `inspect`. Conflicting identity or malformed evidence returns `hold`.
Neither a timeout nor a late result releases the slot, selects a replacement
or restores time. Check the original report, independence, verdict, unresolved
findings, required gates and current source before any admission decision.

## Compare the published handoff

`fresh(expected, observed, local, published, approved, now)` covers merged
changes only. The expected `Change` binds project, ordered work-item membership,
change identity, source branch, approved target and reviewed head. `Merge` adds
the independently read state and time. The example requires approval by the
merge time. Each `Note` binds that change, one member, the time the proof itself
was written and a proof summary. A later unrelated edit cannot advance that time.

Supply two snapshots, one local and one read back from shared storage. Each
needs exactly one matching note per member, written between the merge and the
observation. A missing member, replaced proof, stale head or unreadable snapshot
returns `False`. Keep the item open, repair the evidence and retry the check.
Recheck every member on closure and discard a result if the assignment or
evidence changed during inspection. Cancellation is a separate disposition.

## Route decisions and count interruptions

`route(Issue(category, reason))` illustrates a closed policy for owner questions.

| Category | Decision |
|---|---|
| `scope` | Expand an approved boundary or promote to a protected target. |
| `irreversible` | Authorize an irreversible effect. |
| `external-contract` | Change an externally consumed contract. |
| `shared-default` | Change a default shared across clients. |
| `unclear-objective` | Choose between materially different outcomes. |
| `additional-interface` | Add a new interface beyond the authorized change. |

An `internal` failure goes to the coordinator. Ambiguous or historical warnings
return `triage`. Neither routing nor recording a question grants permission.
Always apply the actual project's authorization requirements.

`interventions(approved, entries, legacy)` accepts a separate approval flag and
a tuple of pairs. Each pair contains an `Ask` and the recorded owner issues
active when it was asked. A necessary ask must match an issue exactly. An
avoidable ask records why the coordinator could have resolved it and carries
no owner issue. Missing reasons and inconsistent classifications raise
`ValueError`. Keep older unclassified text in a separate protected tuple. The
total includes approval and all three question categories. Only counts leave
the function. These observations provide no estimate of savings.

## Limits of the example

The [portable validator](../examples/fleet/README.md) keeps its existing
contract. These additional checks cannot authenticate evidence, enforce locks,
dispatch work, publish a note or attest delivery. Test the real adapters,
approval boundaries, independent review, deployment, cleanup, work-item
reconciliation and required receipt of notices before claiming those effects.
