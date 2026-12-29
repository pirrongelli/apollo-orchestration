"""Optional synthetic supervision examples. No action, approval or delivery authority."""
from dataclasses import dataclass
import re


def _number(value, minimum=0):
    return type(value) is int and minimum <= value <= 2**63 - 1


def _token(value):
    return type(value) is str and bool(re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', value))


def _text(value):
    return type(value) is str and 0 < len(value) <= 512 and value.isprintable() and bool(value.strip())


@dataclass(frozen=True)
class Claim:
    project: str
    item: str
    owner: str
    session: str
    generation: int
    attempt: int
    started: int
    anchor: str


def _claim(value):
    return (type(value) is Claim and all(map(_token, (value.project, value.item, value.owner, value.session)))
            and _number(value.generation, 1) and _number(value.attempt, 1) and _number(value.started)
            and type(value.anchor) is str and bool(re.fullmatch('[0-9a-f]{64}', value.anchor)))


@dataclass(frozen=True)
class Rejection:
    claim: Claim
    kind: str
    ended: int
    authenticated: bool
    stopped: bool
    unchanged: bool
    actions: int


@dataclass(frozen=True)
class Budget:
    claim: Claim
    charged: int
    ceiling: int
    reserve: int
    deadline: int
    handled: int
    streak: int
    blocked: bool


def recovery(expected, receipt, budget, now):
    """Classify one interrupted attempt. Only an integrator can reserve or charge a retry."""
    if not (_claim(expected) and type(receipt) is Rejection and _claim(receipt.claim)
            and receipt.claim == expected and receipt.authenticated is True
            and receipt.stopped is True and receipt.unchanged is True
            and _number(receipt.actions) and receipt.actions == 0
            and _number(now) and _number(receipt.ended) and expected.started <= receipt.ended <= now
            and receipt.kind in ('transient', 'quota', 'session-lost')):
        return 'hold'
    if not (type(budget) is Budget and _claim(budget.claim) and budget.claim == expected
            and budget.blocked is False
            and _number(budget.handled) and budget.handled < expected.generation
            and _number(budget.streak, 1) and budget.streak < 3
            and _number(budget.deadline) and now < budget.deadline
            and _number(budget.charged) and _number(budget.ceiling) and _number(budget.reserve, 1)
            and budget.streak <= expected.attempt == budget.charged < budget.ceiling - budget.reserve):
        return 'hold'
    if receipt.kind == 'quota':
        due = receipt.ended + min(300, 30 * expected.generation)
        if due >= budget.deadline:
            return 'hold'
        if now < due:
            return 'wait'
    return 'fresh-candidate' if receipt.kind == 'session-lost' else 'resume-candidate'


@dataclass(frozen=True)
class Progress:
    claim: Claim
    phase: str
    at: int
    authenticated: bool


def review(expected, progress, deadline, now):
    """Observe one charged reviewer slot. Every outcome retains the slot and charge."""
    if not (_claim(expected) and _number(now) and _number(deadline)
            and expected.started <= now and expected.started < deadline):
        return 'hold'
    if progress is None:
        return 'inspect' if now >= min(deadline, expected.started + 10) else 'wait'
    if not (type(progress) is Progress and progress.authenticated is True
            and _claim(progress.claim) and progress.claim == expected
            and _number(progress.at) and expected.started <= progress.at <= now
            and progress.phase in ('started', 'result')):
        return 'hold'
    if progress.phase == 'result':
        return 'check-result'
    return 'inspect' if now >= deadline else 'wait'


@dataclass(frozen=True)
class Change:
    project: str
    members: tuple[str, ...]
    change: str
    branch: str
    target: str
    head: str


@dataclass(frozen=True)
class Merge:
    change: Change
    state: str
    at: int


@dataclass(frozen=True)
class Note:
    change: Change
    item: str
    written: int
    proof: str


def fresh(expected, observed, local, published, approved, now):
    """Check only the shared-note prerequisite for a merged change."""
    if not (type(expected) is Change and type(expected.members) is tuple and 1 <= len(expected.members) <= 64
            and all(map(_token, (expected.project, expected.change, expected.branch, expected.target, *expected.members)))
            and len(set(expected.members)) == len(expected.members)
            and type(expected.head) is str and re.fullmatch('[0-9a-f]{40}', expected.head)
            and type(observed) is Merge and observed.change == expected and observed.state == 'merged'
            and _number(now) and _number(approved) and _number(observed.at) and approved <= observed.at <= now):
        return False

    def complete(notes):
        return (type(notes) is tuple and len(notes) == len(expected.members)
                and all(type(n) is Note and n.change == expected and _token(n.item) and _text(n.proof)
                        and _number(n.written) and observed.at <= n.written <= now for n in notes)
                and {n.item for n in notes} == set(expected.members))

    return complete(local) and complete(published) and set(local) == set(published)


@dataclass(frozen=True)
class Issue:
    category: str
    reason: str


def route(issue):
    """Identify who should investigate. A question cannot authorize an effect."""
    if type(issue) is Issue and _text(issue.reason):
        if issue.category == 'internal':
            return 'coordinator'
        if issue.category in ('scope', 'irreversible', 'external-contract', 'shared-default',
                              'unclear-objective', 'additional-interface'):
            return 'owner'
    return 'triage'


@dataclass(frozen=True)
class Ask:
    kind: str
    reason: str
    issue: Issue | None = None


def interventions(approved, entries, legacy=()):
    """Count recorded asks against the independent issue snapshot at each question."""
    if (type(approved) is not bool or type(entries) is not tuple or type(legacy) is not tuple
            or not all(map(_text, legacy))):
        raise ValueError('Invalid intervention history')
    counts = dict(approval=int(approved), necessary=0, avoidable=0, unclassified=len(legacy))
    for entry in entries:
        if type(entry) is not tuple or len(entry) != 2:
            raise ValueError('Expected a question and the recorded decisions at that time')
        ask, issues = entry
        if not (type(ask) is Ask and _text(ask.reason) and type(issues) is tuple
                and all(route(issue) == 'owner' for issue in issues)
                and ((ask.kind == 'avoidable' and ask.issue is None)
                     or (ask.kind == 'necessary' and route(ask.issue) == 'owner' and ask.issue in issues))):
            raise ValueError('Unclassified question or missing decision evidence')
        counts[ask.kind] += 1
    return {**counts, 'total': sum(counts.values())}


def walkthrough():
    worker = Claim('cedar', 'index', 'editor', 'draft', 1, 1, 10, 'a' * 64)
    limits = Budget(worker, charged=1, ceiling=4, reserve=2, deadline=120, handled=0, streak=1, blocked=False)
    rejection = Rejection(worker, 'quota', 20, True, True, True, 0)
    reviewer = Claim('cedar', 'index', 'reader', 'check', 1, 3, 60, 'b' * 64)
    change = Change('cedar', ('index',), 'bundle', 'topic', 'stable', 'c' * 40)
    notes = (Note(change, 'index', 101, 'Index lookup passed'),)
    issue = Issue('scope', 'A second target was proposed')
    entries = ((Ask('necessary', 'Confirm scope', issue), (issue,)),
               (Ask('avoidable', 'The test command was already recorded'), ()))
    return {
        'before retry time': recovery(worker, rejection, limits, 49),
        'at retry time': recovery(worker, rejection, limits, 50),
        'missing review': review(reviewer, None, 80, 70),
        'late review': review(reviewer, Progress(reviewer, 'result', 81, True), 80, 82),
        'shared note matches': fresh(change, Merge(change, 'merged', 100), notes, notes, 0, 110),
        'decision': route(issue),
        'interventions': interventions(True, entries, ('Earlier question',)),
    }


if __name__ == '__main__':
    for label, result in walkthrough().items():
        print(label, result, sep=' = ')
