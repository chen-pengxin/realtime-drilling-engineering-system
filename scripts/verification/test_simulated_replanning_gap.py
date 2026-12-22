"""Independent acceptance checks for simulated replanning target distances."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_simulated_design_repair import gap_acceptance, target_gap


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

    def test_invalid_second_target_cannot_be_hidden_by_a_valid_first_target(self):
        plan = {'targets': [
            {'id': 'T1', 'north': 300, 'east': 0, 'tvd': 0},
            {'id': 'T2', 'north': float('nan'), 'east': 0, 'tvd': 0},
        ]}
        with self.assertRaises(ValueError):
            target_gap(plan, [0, 0, 0])

    def test_invalid_latest_point_is_rejected(self):
        plan = {'targets': [{'id': 'T1', 'north': 300, 'east': 0, 'tvd': 0}]}
        for xyz in ([0, 0], [0, 0, float('inf')], [0, float('nan'), 0]):
            with self.subTest(xyz=xyz), self.assertRaises(ValueError):
                target_gap(plan, xyz)

    def test_closest_constrained_target_controls_acceptance(self):
        plan = {'targets': [
            {'id': 'T1', 'north': 1000, 'east': 0, 'tvd': 0},
            {'id': 'T2', 'north': 0, 'east': 199.9, 'tvd': 0},
        ]}
        result = target_gap(plan, [0, 0, 0])
        self.assertEqual(result['target_id'], 'T2')
        self.assertFalse(result['passed'])


class GapInventoryTests(unittest.TestCase):
    def inventory(self):
        return [{'block': letter, 'wells': [
            {'well': f'{letter}-{i}', 'status': '正钻井' if i < 10 else '已钻井',
             **({'target_gap': {'passed': True}} if i < 10 else {})}
            for i in range(60)]} for letter in 'ABCDE']

    def test_complete_fifty_case_inventory_passes(self):
        result = gap_acceptance(self.inventory())
        self.assertTrue(result['passed'])
        self.assertEqual(result['replanning_well_count'], 50)

    def test_one_failing_or_unaudited_case_blocks_acceptance(self):
        for gap in ({'passed': False, 'distance_m': 200.0}, None):
            with self.subTest(gap=gap):
                inventory = self.inventory()
                well = inventory[0]['wells'][0]
                if gap is None:
                    well.pop('target_gap')
                else:
                    well['target_gap'] = gap
                result = gap_acceptance(inventory)
                self.assertFalse(result['passed'])
                self.assertEqual(result['failed_well_count'], 1)
                self.assertEqual(result['blocks'][0]['failed_wells'][0]['well'], 'A-0')

    def test_partial_or_duplicate_block_cannot_pass(self):
        for inventory in ([], self.inventory()[:-1], self.inventory() + self.inventory()[:1]):
            with self.subTest(blocks=len(inventory)):
                self.assertFalse(gap_acceptance(inventory)['passed'])
        inventory = self.inventory()
        inventory[0]['wells'].pop(0)
        self.assertFalse(gap_acceptance(inventory)['passed'])


if __name__ == '__main__':
    unittest.main()
