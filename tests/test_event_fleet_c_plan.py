import unittest
from unittest.mock import patch
import cv2
import numpy as np

from module.event.fleet_c_plan import (
    c_source_for_battleship_slot, source_battleship_indices,
    verified_source_battleships, second_fleet_requires_battleship,
    first_fleet_requires_heavy_cruiser, ASSET_ROOT,
)
from module.exception import RequestHumanTakeover


class TestCSourcePlan(unittest.TestCase):
    def test_arbitrary_c_standby_uses_verified_full_identity_not_noisy_card_label(self):
        from module.event.fleet_preparation import c_standby_identity_eligible
        chosen = {'name': '约克城', 'level': 125}
        actual = {'name': '约克城II', 'level': 125}
        self.assertTrue(c_standby_identity_eligible(actual, chosen, False, set()))
        self.assertFalse(c_standby_identity_eligible(actual, chosen, False, {'约克城II'}))
        self.assertFalse(c_standby_identity_eligible({'name':'约克城II','level':120}, chosen, False, set()))
        self.assertFalse(c_standby_identity_eligible({'name':'未知','level':125}, chosen, False, set()))
        self.assertFalse(c_standby_identity_eligible({'name':'唐斯','level':125}, chosen, False, set()))
        self.assertTrue(c_standby_identity_eligible({'name':'卡辛改','level':125}, chosen, True, set()))
        self.assertFalse(c_standby_identity_eligible(actual, chosen, True, set()))

    def test_heavy_cruiser_standby_requires_catalog_type_three_and_exclusion_clearance(self):
        from module.event.fleet_preparation import c_standby_identity_eligible
        chosen = {'name': '未指定', 'level': 125}
        self.assertTrue(c_standby_identity_eligible(
            {'name': '波特兰', 'level': 125}, chosen, False, set(), heavy_cruiser=True))
        self.assertFalse(c_standby_identity_eligible(
            {'name': '明石', 'level': 125}, chosen, False, set(), heavy_cruiser=True))
        self.assertFalse(c_standby_identity_eligible(
            {'name': '波特兰', 'level': 124}, chosen, False, set(), heavy_cruiser=True))
        self.assertFalse(c_standby_identity_eligible(
            {'name': '波特兰', 'level': 125}, chosen, False, {'波特兰'}, heavy_cruiser=True))

    def source(self):
        return [dict(name=str(i), level=125, side='main' if i < 3 else 'vanguard',
                     _event_ship_type='battleship' if i == 2 else None) for i in range(6)]

    def test_same_six_ships_only_order_changes(self):
        source = self.source()
        result = c_source_for_battleship_slot(source)
        self.assertEqual([x['name'] for x in result], ['2', '0', '1', '3', '4', '5'])
        self.assertEqual(sorted(result, key=lambda x:x['name']), source)
        self.assertEqual([x['name'] for x in source], list('012345'))

    def test_no_observed_bb_rejected(self):
        source = self.source();source[2]['_event_ship_type'] = None
        with self.assertRaises(RequestHumanTakeover):c_source_for_battleship_slot(source)

    def test_duplicate_identity_and_wrong_side_rejected(self):
        source=self.source();source[5]['name']='0'
        with self.assertRaises(RequestHumanTakeover):c_source_for_battleship_slot(source)
        source=self.source();source[2]['side']='vanguard'
        with self.assertRaises(RequestHumanTakeover):c_source_for_battleship_slot(source)

    def test_uniform_and_wrong_shape_are_not_badges(self):
        for image in [np.zeros((720,1280,3),dtype=np.uint8),np.full((720,1280,3),255,dtype=np.uint8),np.zeros((10,10,3),dtype=np.uint8)]:
            self.assertEqual(source_battleship_indices(image),())

    def test_new_frames_and_roster_change_fail_closed(self):
        from types import SimpleNamespace
        reader=SimpleNamespace(device=SimpleNamespace(screenshot=lambda:None,image=np.zeros((720,1280,3),dtype=np.uint8)),_read_cards=lambda:('changed',))
        with self.assertRaises(RequestHumanTakeover):verified_source_battleships(reader,('original',))

    def test_requirement_conflict_and_non_preparation_rejected(self):
        from types import SimpleNamespace
        main=SimpleNamespace(device=SimpleNamespace(screenshot=lambda:None,image=np.zeros((720,1280,3),dtype=np.uint8)),_at_preparation=lambda:False)
        with self.assertRaises(RequestHumanTakeover):second_fleet_requires_battleship(main)
        main._at_preparation=lambda:True
        with patch('module.event.fleet_c_plan._matches',side_effect=[True,False]):
            with self.assertRaises(RequestHumanTakeover):second_fleet_requires_battleship(main)

    def test_first_fleet_heavy_cruiser_gate_uses_two_fresh_preparation_frames(self):
        from types import SimpleNamespace
        template = cv2.imread(str(ASSET_ROOT / 'C_FIRST_FLEET_HEAVY_CRUISER.png'), cv2.IMREAD_GRAYSCALE)
        self.assertIsNotNone(template)
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        image[247:264, 827:866] = template[:, :, None]
        screenshots = []
        main = SimpleNamespace(device=SimpleNamespace(screenshot=lambda: screenshots.append(True), image=image),
                               _at_preparation=lambda: True)
        self.assertTrue(first_fleet_requires_heavy_cruiser(main))
        self.assertEqual(len(screenshots), 2)

        main.device.image = np.zeros((720, 1280, 3), dtype=np.uint8)
        self.assertFalse(first_fleet_requires_heavy_cruiser(main))

    def test_first_fleet_heavy_cruiser_gate_rejects_unknown_and_unstable_reads(self):
        from types import SimpleNamespace
        main = SimpleNamespace(device=SimpleNamespace(screenshot=lambda: None,
                                                       image=np.zeros((719, 1280, 3), dtype=np.uint8)),
                               _at_preparation=lambda: True)
        with self.assertRaises(RequestHumanTakeover):
            first_fleet_requires_heavy_cruiser(main)
        main.device.image = np.zeros((720, 1280, 3), dtype=np.uint8)
        main._at_preparation = lambda: False
        with self.assertRaises(RequestHumanTakeover):
            first_fleet_requires_heavy_cruiser(main)
        main._at_preparation = lambda: True
        with patch('module.event.fleet_c_plan._matches', side_effect=[True, False]):
            with self.assertRaisesRegex(RequestHumanTakeover, 'unstable'):
                first_fleet_requires_heavy_cruiser(main)


if __name__ == '__main__':unittest.main()
