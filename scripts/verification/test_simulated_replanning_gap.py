"""Independent acceptance checks for simulated replanning target distances."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_simulated_design_repair import target_gap


class ReplanningGapTests(unittest.TestCase):
    def test_strict_three_dimensional_boundary(self):
        plan = {'targets': [{'id': 'T1', 'north': 120, 'east': 0, 'tvd': 160}]}
        self.assertFalse(target_gap(plan, [0, 0, 0])['passed'])
        plan['targets'][0]['tvd'] += .001
        self.assertTrue(target_gap(plan, [0, 0, 0])['passed'])

    def test_unconstrained_extension_does_not_replace_first_target(self):
        plan = {'targets': [
            {'id': 'T1', 'constrained': True, 'north': 199, 'east': 0, 'tvd': 0},
            {'id': 'T2', 'constrained': False, 'north': 900, 'east': 0, 'tvd': 0},
        ]}
        result = target_gap(plan, [0, 0, 0])
        self.assertEqual(result['target_id'], 'T1')
        self.assertFalse(result['passed'])

    def test_invalid_or_missing_constrained_target_is_rejected(self):
        with self.assertRaises(ValueError):
            target_gap({'targets': []}, [0, 0, 0])
        with self.assertRaises(ValueError):
            target_gap({'targets': [{'id': 'T1', 'north': float('nan'), 'east': 0, 'tvd': 1}]}, [0, 0, 0])


if __name__ == '__main__':
    unittest.main()
