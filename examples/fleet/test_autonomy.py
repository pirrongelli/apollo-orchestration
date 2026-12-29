"""Synthetic decisions from in-memory evidence only."""
from dataclasses import replace
import unittest

if __package__:
    from . import autonomy as a
else:
    import autonomy as a


class Supervision(unittest.TestCase):
    def setUp(self):
        self.claim = a.Claim('cedar', 'index', 'editor', 'session', 2, 3, 10, 'a' * 64)
        self.exit = a.Rejection(self.claim, 'transient', 20, True, True, True, 0)
        self.budget = a.Budget(self.claim, charged=3, ceiling=6, reserve=2, deadline=200,
                               handled=1, streak=1, blocked=False)

    def assess(self, now=30, **changes):
        return a.recovery(self.claim, replace(self.exit, **changes), self.budget, now)

    def test_only_known_rejections_get_candidates(self):
        self.assertEqual(self.assess(), 'resume-candidate')
        self.assertEqual(self.assess(kind='session-lost'), 'fresh-candidate')
        for kind in ('died', 'unknown', None, 'success'):
            self.assertEqual(self.assess(kind=kind), 'hold')
        self.assertEqual(a.recovery(self.claim, None, self.budget, 30), 'hold')

    def test_quota_wait_survives_repeated_observations_and_respects_cutoff(self):
        for now in (20, 30, 79, 79):
            self.assertEqual(self.assess(now, kind='quota'), 'wait')
        self.assertEqual(self.assess(80, kind='quota'), 'resume-candidate')
        self.budget = replace(self.budget, deadline=80)
        self.assertEqual(self.assess(79, kind='quota'), 'hold')

    def test_capped_delay_and_ledger_isolation_in_another_project(self):
        other = a.Claim('harbor', 'catalog', 'writer', 'work', 12, 14, 10, 'b' * 64)
        receipt = replace(self.exit, claim=other, kind='quota')
        limits = a.Budget(other, charged=14, ceiling=20, reserve=2, deadline=400,
                          handled=11, streak=1, blocked=False)
        self.assertEqual(a.recovery(other, receipt, limits, 319), 'wait')
        self.assertEqual(a.recovery(other, receipt, limits, 320), 'resume-candidate')
        self.assertEqual(a.recovery(other, receipt, replace(limits, handled=12), 320), 'hold')
        self.assertEqual(a.recovery(other, receipt, replace(limits, claim=self.claim), 320), 'hold')

    def test_wrong_custody_or_evidence_never_resumes(self):
        for field, value in (('project', 'harbor'), ('item', 'archive'), ('generation', 1),
                             ('attempt', 2), ('owner', 'peer'), ('session', 'expired'),
                             ('started', 9), ('anchor', 'b' * 64)):
            with self.subTest(field=field):
                self.assertEqual(self.assess(claim=replace(self.claim, **{field: value})), 'hold')
        for change in (dict(authenticated=False), dict(stopped=None), dict(stopped=1),
                       dict(unchanged=False), dict(actions=1), dict(actions=False),
                       dict(ended=9), dict(ended=31)):
            self.assertEqual(self.assess(**change), 'hold')

    def test_exhaustion_duplicate_or_ambiguous_counters_hold(self):
        for change in (dict(ceiling=5), dict(charged=4), dict(reserve=0), dict(handled=2),
                       dict(handled=True), dict(streak=3), dict(deadline=30), dict(blocked=None),
                       dict(blocked=True), dict(ceiling=float('inf')),
                       dict(claim=replace(self.claim, project='harbor'))):
            self.assertEqual(a.recovery(self.claim, self.exit, replace(self.budget, **change), 30), 'hold')
        for change in (dict(attempt=True), dict(generation=False), dict(owner=' '), dict(session='a\n'),
                       dict(anchor='short'), dict(project='mixed Case')):
            claim = replace(self.claim, **change)
            self.assertEqual(a.recovery(claim, replace(self.exit, claim=claim), self.budget, 30), 'hold')

    def test_missing_review_does_not_release_a_slot(self):
        self.assertEqual(a.review(self.claim, None, 60, 19), 'wait')
        self.assertEqual(a.review(self.claim, None, 60, 20), 'inspect')
        self.assertEqual(a.review(self.claim, None, 15, 15), 'inspect')
        started = a.Progress(self.claim, 'started', 12, True)
        self.assertEqual(a.review(self.claim, started, 60, 59), 'wait')
        self.assertEqual(a.review(self.claim, started, 60, 60), 'inspect')

    def test_even_late_matching_results_still_need_independent_validation(self):
        result = a.Progress(self.claim, 'result', 61, True)
        self.assertEqual(a.review(self.claim, result, 60, 62), 'check-result')
        for bad in (replace(result, at=63), replace(result, at=9), replace(result, phase='approved'),
                    replace(result, authenticated=1), replace(result, authenticated=False),
                    replace(result, claim=replace(self.claim, owner='other')),
                    replace(result, claim=replace(self.claim, anchor='b' * 64))):
            self.assertEqual(a.review(self.claim, bad, 60, 62), 'hold')


class Publication(unittest.TestCase):
    def setUp(self):
        self.change = a.Change('cedar', ('index', 'archive'), 'bundle', 'topic', 'stable', 'a' * 40)
        self.merge = a.Merge(self.change, 'merged', 30)
        self.notes = tuple(a.Note(self.change, item, 31, 'Checks passed') for item in self.change.members)

    def check(self, remote):
        return a.fresh(self.change, self.merge, self.notes, remote, 10, 40)

    def test_every_member_needs_one_current_shared_note(self):
        self.assertTrue(self.check(self.notes[::-1]))
        one, two = self.notes
        for bad in (None, (), (one,), (one, one), (two, one, one), (one, None),
                    (one, replace(two, proof='Replaced')), (one, replace(two, written=32))):
            self.assertFalse(self.check(bad))

    def test_stale_future_empty_and_foreign_records_fail_even_when_copies_match(self):
        for edit in (dict(written=29), dict(written=41), dict(written=True), dict(proof=' '),
                     dict(change=replace(self.change, project='harbor')), dict(item='other')):
            notes = (self.notes[0], replace(self.notes[1], **edit))
            self.assertFalse(a.fresh(self.change, self.merge, notes, notes, 10, 40))
        self.assertFalse(a.fresh(self.change, self.merge, self.notes, self.notes, 32, 40))

    def test_a_consistently_malformed_binding_still_fails(self):
        for edit in (dict(head='abc'), dict(branch=' '), dict(members=('index', 'index')), dict(members=())):
            bad = replace(self.change, **edit)
            notes = tuple(a.Note(bad, item, 31, 'Checks passed') for item in bad.members)
            self.assertFalse(a.fresh(bad, a.Merge(bad, 'merged', 30), notes, notes, 10, 40))

    def test_the_current_merge_must_match_protected_identity(self):
        for field, value in (('project', 'harbor'), ('members', ('index',)), ('head', 'b' * 40),
                             ('change', 'other'), ('branch', 'peer'), ('target', 'elsewhere')):
            self.merge = a.Merge(replace(self.change, **{field: value}), 'merged', 30)
            self.assertFalse(self.check(self.notes))
        for bad in (None, a.Merge(self.change, 'open', 30), a.Merge(self.change, 'merged', True)):
            self.assertFalse(a.fresh(self.change, bad, self.notes, self.notes, 10, 40))


class Attention(unittest.TestCase):
    def test_closed_decisions_and_legacy_triage(self):
        for category in ('scope', 'irreversible', 'external-contract', 'shared-default',
                         'unclear-objective', 'additional-interface'):
            self.assertEqual(a.route(a.Issue(category, 'Choose a boundary')), 'owner')
        self.assertEqual(a.route(a.Issue('internal', 'Test failed')), 'coordinator')
        for bad in ('old warning', a.Issue('scope', ''), a.Issue('new-rule', 'Retry'), None):
            self.assertEqual(a.route(bad), 'triage')

    def test_approval_is_separate_and_history_stays_unclassified(self):
        issue = a.Issue('scope', 'The target changed')
        entries = ((a.Ask('necessary', 'Choose target', issue), (issue,)),
                   (a.Ask('avoidable', 'Answer already recorded'), ()))
        self.assertEqual(a.interventions(True, entries, ('old question',)),
                         dict(approval=1, necessary=1, avoidable=1, unclassified=1, total=4))
        self.assertEqual(a.interventions(False, ())['total'], 0)

    def test_new_questions_require_a_reason_and_matching_decision(self):
        issue = a.Issue('scope', 'The target changed')
        for ask in (a.Ask('approval', 'Start'), a.Ask('avoidable', ' '), a.Ask('necessary', 'Why'),
                    a.Ask('avoidable', 'Why', issue), a.Ask('necessary', 'Why', a.Issue('scope', 'Other')),
                    a.Ask('necessary', 'Why', a.Issue('internal', 'Test failed')), 'unclassified'):
            with self.assertRaises(ValueError):
                a.interventions(True, ((ask, (issue,)),))
        with self.assertRaises(ValueError):
            a.interventions(True, ((a.Ask('necessary', 'Why', issue), ()),))
        with self.assertRaises(ValueError):
            a.interventions(1, ())
        with self.assertRaises(ValueError):
            a.interventions(True, ((a.Ask('necessary', 'Why', issue), (issue, None)),))

    def test_walkthrough_is_reproducible_and_reports_no_launch_or_approval(self):
        example = a.walkthrough()
        self.assertEqual(example['at retry time'], 'resume-candidate')
        self.assertEqual(example['late review'], 'check-result')
        self.assertIs(example['shared note matches'], True)
        self.assertEqual(example['interventions']['total'], 4)
