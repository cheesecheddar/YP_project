import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from monitoring.application import build_report
from monitoring.core import analyze, instant


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path('data/demo.json').read_text(encoding='utf-8'))

    def plan(self, data=None):
        return build_report(data or self.data)['maintenance_plan']

    def test_reference_schedule(self):
        plan = self.plan()
        tasks = {t['server_id']: t for t in plan['tasks']}
        self.assertEqual(tasks['app-01']['proposed_start'], '2026-10-01T22:00:00Z')
        self.assertEqual(tasks['app-01']['proposed_end'], '2026-10-01T23:30:00Z')
        self.assertEqual(tasks['db-01']['proposed_start'], '2026-10-02T22:00:00Z')
        self.assertEqual(tasks['db-01']['proposed_end'], '2026-10-02T23:00:00Z')
        self.assertEqual(tasks['backup-01']['status'], 'needs_data')
        self.assertEqual(plan['summary']['counts'], {'needs_data': 1, 'proposed': 2})
        self.assertEqual(plan['summary']['capacity_minutes'], 240)
        self.assertEqual(plan['summary']['allocated_minutes'], 150)
        self.assertEqual(plan['summary']['utilization_pct'], 62.5)

    def test_planning_does_not_change_input_or_historical_availability(self):
        before = copy.deepcopy(self.data)
        report = build_report(self.data)
        self.assertEqual(before, self.data)
        self.assertEqual(report['results'], analyze(self.data)['results'])
        self.assertTrue(all(t['requires_approval'] for t in report['maintenance_plan']['tasks']))

    def test_overdue_job_precedes_upcoming_job(self):
        tasks = self.plan()['tasks']
        self.assertEqual(tasks[0]['server_id'], 'app-01')
        self.assertTrue(tasks[0]['overdue_at_planning'])
        self.assertTrue(tasks[0]['deadline_missed'])
        self.assertFalse(tasks[1]['deadline_missed'])

    def test_uncertain_node_is_not_scheduled(self):
        task = next(t for t in self.plan()['tasks'] if t['server_id']=='backup-01')
        self.assertIsNone(task['proposed_start'])
        self.assertIsNone(task['rank'])
        self.assertTrue(any('уточнить' in r for r in task['reasons']))

    def test_active_failure_requires_incident_review(self):
        self.data['checks'][0]['observations'][0]['status'] = 'down'
        task = next(t for t in self.plan()['tasks'] if t['server_id']=='app-01')
        self.assertEqual(task['status'], 'incident_review')
        self.assertIsNone(task['window_id'])

    def test_job_larger_than_all_windows_is_deferred(self):
        self.data['planning']['policies'][0]['duration_minutes'] = 121
        task = next(t for t in self.plan()['tasks'] if t['server_id']=='app-01')
        self.assertEqual(task['status'], 'no_capacity')
        self.assertIsNone(task['proposed_start'])

    def test_exact_window_boundary_is_accepted(self):
        self.data['planning']['policies'][0]['duration_minutes'] = 120
        task = next(t for t in self.plan()['tasks'] if t['server_id']=='app-01')
        self.assertEqual(task['proposed_end'], '2026-10-02T00:00:00Z')

    def test_multiple_technicians_can_work_in_parallel(self):
        self.data['planning']['technicians'] = ['admin-2', 'admin-1']
        assigned = [t for t in self.plan()['tasks'] if t['status']=='proposed']
        self.assertEqual({t['proposed_start'] for t in assigned}, {'2026-10-01T22:00:00Z'})
        self.assertEqual({t['technician_id'] for t in assigned}, {'admin-1','admin-2'})

    def test_no_resource_overlaps_or_work_outside_windows(self):
        plan = self.plan();assigned = [t for t in plan['tasks'] if t['status']=='proposed']
        windows = {w['id']:w for w in self.data['planning']['windows']}
        for task in assigned:
            window = windows[task['window_id']]
            self.assertLessEqual(instant(window['start']),instant(task['proposed_start']))
            self.assertLessEqual(instant(task['proposed_end']),instant(window['end']))
        for i,a in enumerate(assigned):
            for b in assigned[i+1:]:
                if a['technician_id']==b['technician_id']:
                    self.assertTrue(instant(a['proposed_end'])<=instant(b['proposed_start']) or instant(b['proposed_end'])<=instant(a['proposed_start']))

    def test_empty_windows_yield_no_capacity(self):
        self.data['planning']['windows'] = []
        plan=self.plan()
        self.assertEqual(plan['summary']['capacity_minutes'],0)
        self.assertEqual(plan['summary']['utilization_pct'],0)
        self.assertEqual(plan['summary']['counts']['no_capacity'],2)

    def test_policy_outside_horizon_is_not_allocated(self):
        self.data['planning']['policies'][1]['interval_days'] = 90
        task = next(t for t in self.plan()['tasks'] if t['server_id']=='db-01')
        self.assertEqual(task['status'],'outside_horizon')

    def test_ties_have_deterministic_order(self):
        reordered=copy.deepcopy(self.data)
        reordered['planning']['policies'].reverse();reordered['planning']['windows'].reverse()
        self.assertEqual(self.plan(),self.plan(reordered))

    def test_invalid_planning_inputs_are_rejected(self):
        mutations=[
            lambda d:d['planning'].update(technicians=[]),
            lambda d:d['planning'].update(technicians=['same','same']),
            lambda d:d['planning'].update(horizon_end=d['planning']['as_of']),
            lambda d:d['planning'].update(as_of='2026-10-02T00:00:00Z'),
            lambda d:d['planning']['policies'][0].update(server_id='missing'),
            lambda d:d['planning']['policies'].append(copy.deepcopy(d['planning']['policies'][0])),
            lambda d:d['planning']['policies'][0].update(duration_minutes=0),
            lambda d:d['planning']['policies'][0].update(duration_minutes=True),
            lambda d:d['planning']['policies'][0].update(interval_days=-1),
            lambda d:d['planning']['policies'][0].update(last_service_at='2027-01-01T00:00:00Z'),
            lambda d:d['planning']['windows'][0].update(start='2026-09-30T00:00:00Z'),
            lambda d:d['planning']['windows'][1].update(start='2026-10-01T23:00:00Z'),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                data=copy.deepcopy(self.data);mutate(data)
                with self.assertRaises(ValueError):build_report(data)

    def test_planning_rows_are_saved_idempotently_and_restored(self):
        from monitoring.storage import save
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'plan.sqlite3'
            for _ in range(2):save(path,self.data,build_report(self.data))
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT status,COUNT(*) FROM maintenance_task GROUP BY status ORDER BY status').fetchall(), [('needs_data',1),('proposed',2)])
                self.assertEqual(db.execute('SELECT COUNT(*) FROM maintenance_policy').fetchone()[0],3)
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
                with sqlite3.connect(Path(tmp)/'backup.sqlite3') as restored:
                    db.backup(restored)
                    self.assertEqual(restored.execute('SELECT COUNT(*) FROM maintenance_task').fetchone()[0],3)
                    self.assertEqual(restored.execute('PRAGMA integrity_check').fetchone()[0],'ok')


if __name__=='__main__':unittest.main()
