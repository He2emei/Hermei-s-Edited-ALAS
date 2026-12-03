import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from module.coalition import ui
from module.coalition import truth_academy
from module.coalition.truth_academy import TruthAcademyReader
from module.exception import CampaignNameError, RequestHumanTakeover


EVIDENCE = Path(r'E:\Project\AzurLanAutoScript_Test\code_workflow\evidence\2026-11-24-new-event-and-recovery')


def load(name):
    return np.asarray(Image.open(EVIDENCE / name).convert('RGB'))


class TestTruthAcademyRecognition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = TruthAcademyReader()

    def test_normal_base_and_preparation_offline(self):
        self.assertEqual(self.reader.read(load('normal-base-after.png')), 'main')
        prep = load('normal-prep-2.png')
        self.assertEqual(self.reader.read(prep), 'normal_preparation')
        self.assertEqual(self.reader.read_fleet_mode(prep), 'multi')
        ready = load('normal-ready-party.png')
        self.assertEqual(self.reader.read(ready), 'normal_preparation')
        self.assertEqual(self.reader.read_fleet_mode(ready), 'single')

    def test_hard_prep_and_normal_cross_rejection(self):
        hard = load('hard-prep-2.png')
        normal = load('normal-prep-2.png')
        self.assertEqual(self.reader.read(hard), 'hard_preparation')
        self.assertEqual(self.reader.read_fleet_mode(hard), 'multi')
        self.assertEqual(self.reader.read(normal), 'normal_preparation')
        self.assertNotEqual(self.reader.read(hard), self.reader.read(normal))

    def test_sp_preparation_requires_native_anchors_and_one_active_team_tab(self):
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        active = [(212, 212, 216), (40, 40, 44), (40, 40, 44), (40, 40, 44)]
        with patch.object(TruthAcademyReader, '_matches', return_value=True), \
                patch('module.coalition.truth_academy.get_color', side_effect=active * 4):
            self.assertEqual(self.reader.read(image), 'sp_preparation')
            self.assertEqual(self.reader.read_fleet_mode(image), 'multi')
            self.assertEqual(self.reader.read_sp_team_index(image), 0)
        with patch.object(TruthAcademyReader, '_matches', return_value=False):
            self.assertEqual(self.reader.read(image), 'unknown')
        ambiguous = [(212, 212, 216), (212, 212, 216), (40, 40, 44), (40, 40, 44)]
        with patch.object(TruthAcademyReader, '_matches', side_effect=lambda image, button:
                          button in (truth_academy.TRUTH_SP_PREP_CHECK, truth_academy.TRUTH_CLOSE,
                                     truth_academy.TRUTH_SP_PROCEED, truth_academy.TRUTH_RECOMMEND)), \
                patch('module.coalition.truth_academy.get_color', side_effect=ambiguous):
            self.assertEqual(self.reader.read(image), 'unknown')

    def test_sp_levels_keep_six_slot_zero_marker_and_side_rules(self):
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        with patch.object(self.reader, 'read', return_value='sp_preparation'), \
                patch('module.coalition.truth_academy.Digit') as digit, \
                patch('module.coalition.truth_academy.TRUTH_EMPTY_SLOT.match', return_value=True):
            digit.return_value.ocr.return_value = [125, 0, 125, 120, 0, 125]
            self.assertEqual(self.reader.read_fleet_levels(image), (125, 0, 125, 120, 0, 125))
            digit.return_value.ocr.return_value = [0, 0, 0, 0, 0, 0]
            self.assertIsNone(self.reader.read_fleet_levels(image))
            digit.return_value.ocr.return_value = [125, 125, 125, 0, 0, 0]
            self.assertIsNone(self.reader.read_fleet_levels(image))

    def test_easy_preparation_and_unrelated_pages_rejected(self):
        self.assertEqual(self.reader.read(load('event-easy-2.png')), 'simple_preparation')
        self.assertEqual(self.reader.read_fleet_mode(load('event-easy-2.png')), 'single')
        self.assertEqual(self.reader.read(load('hard-prep-2.png')), 'hard_preparation')
        self.assertEqual(self.reader.read(load('normal-base-after.png')[:, ::-1]), 'unknown')

    def test_zero_level_requires_empty_slot_icon_and_rows_are_covered(self):
        image = load('normal-prep-2.png')
        values = [125, 0, 125, 0, 125, 120]
        with patch('module.coalition.truth_academy.Digit') as digit, \
                patch('module.coalition.truth_academy.TRUTH_EMPTY_SLOT.match', return_value=True) as plus:
            digit.return_value.ocr.return_value = values
            self.assertEqual(self.reader.read_fleet_levels(image), tuple(values))
            digit.assert_called_once_with(
                truth_academy.TRUTH_LEVEL_ROIS, name='TRUTH_FLEET_LEVELS', lang='azur_lane',
                letter=(214, 232, 255), threshold=128)
            self.assertEqual(plus.call_count, 2)
        with patch('module.coalition.truth_academy.Digit') as digit, \
                patch('module.coalition.truth_academy.TRUTH_EMPTY_SLOT.match', return_value=False):
            digit.return_value.ocr.return_value = values
            self.assertIsNone(self.reader.read_fleet_levels(image))
        for values in ([0, 0, 0, 125, 125, 120], [125, 125, 125, 0, 0, 0],
                       [126, 125, 125, 125, 125, 120]):
            with patch('module.coalition.truth_academy.Digit') as digit, \
                    patch('module.coalition.truth_academy.TRUTH_EMPTY_SLOT.match', return_value=True):
                digit.return_value.ocr.return_value = values
                self.assertIsNone(self.reader.read_fleet_levels(image))

    def test_real_normal_party_levels_and_empty_slot_plus(self):
        ready_images = [load('normal-ready-party.png'), load('recommended-1.png')]
        empty = load('normal-prep-2.png')
        hard_empty = load('hard-prep-2.png')
        for name, image in zip(('normal-ready-party.png', 'recommended-1.png', 'normal-prep-2.png',
                                'hard-prep-2.png'), ready_images + [empty, hard_empty]):
            self.assertIn(self.reader.read(image),
                          ('simple_preparation', 'normal_preparation', 'hard_preparation'), name)
        # Warm the staged templates before switching to Original for its native OCR model files.
        truth_academy.TRUTH_EMPTY_SLOT.ensure_template()
        old_cwd = Path.cwd()
        original_cwd = Path(r'E:\Project\AzurLanAutoScript_Test\AzurLaneAutoScript-Original')
        try:
            import os
            os.chdir(str(original_cwd))
            expected = (125, 125, 125, 125, 125, 120)
            for image in ready_images:
                self.assertEqual(self.reader.read_fleet_levels(image), expected)
            self.assertIsNone(self.reader.read_fleet_levels(empty))
            self.assertIsNone(self.reader.read_fleet_levels(hard_empty))
            self.assertTrue(all(
                truth_academy.TRUTH_EMPTY_SLOT.match(
                    empty, offset=(88 * i - 8, -5, 88 * i + 8, 5), similarity=0.90)
                for i in range(6)
            ))
            self.assertTrue(all(
                truth_academy.TRUTH_EMPTY_SLOT.match(
                    hard_empty, offset=(88 * i - 8, -5, 88 * i + 8, 5), similarity=0.90)
                for i in range(6)
            ))
        finally:
            os.chdir(str(old_cwd))

    def test_entrance_and_battle_count_scope(self):
        self.assertEqual(ui.CoalitionUI.coalition_get_entrance('coalition_20261124', 'normal'),
                         ui.VERITAS_NORMAL)
        self.assertEqual(ui.CoalitionUI.coalition_get_battles('coalition_20261124', 'easy'), 1)
        self.assertEqual(ui.CoalitionUI.coalition_get_battles('coalition_20261124', 'normal'), 2)
        self.assertEqual(ui.CoalitionUI.coalition_get_entrance('coalition_20261124', 'hard'),
                         ui.VERITAS_HARD)
        self.assertEqual(ui.CoalitionUI.coalition_get_battles('coalition_20261124', 'hard'), 3)
        self.assertEqual(ui.CoalitionUI.coalition_get_entrance('coalition_20261124', 'sp'),
                         ui.VERITAS_SP)
        self.assertEqual(ui.CoalitionUI.coalition_get_entrance('coalition_20260723', 'easy'),
                         ui.HORROR_EASY)


class FakeReader:
    def __init__(self, pages, modes, levels):
        self.pages, self.modes, self.levels = pages, modes, levels
        self.index = 0

    def _index(self, image, seq):
        return min(int(image[0, 0, 0]), len(seq) - 1)

    def read(self, image):
        return self.pages[self._index(image, self.pages)]

    def read_fleet_mode(self, image):
        return self.modes[self._index(image, self.modes)]

    def read_fleet_levels(self, image):
        return self.levels[self._index(image, self.levels)]


class FakeDevice:
    def __init__(self, frames):
        self.frames = frames
        self.image = frames[0]
        self.index = 0
        self.screenshot_count = 0
        self.clicks = []

    def screenshot(self):
        self.image = self.frames[min(self.index, len(self.frames) - 1)]
        self.index += 1
        self.screenshot_count += 1

    def click(self, button):
        from module.base.button import Button
        assert isinstance(button, Button), 'native Device.click requires Button, not a tuple'
        assert len(button.button) == 4
        self.clicks.append(button.name)


class FakeSpReader:
    def __init__(self, parties, changing_team=None, level_sequences=None, page_sequence=None):
        self.parties = parties
        self.changing_team = changing_team
        self.level_sequences = level_sequences or {}
        self.page_sequence = page_sequence or {}
        self.party_reads = {}
        self.page_reads = 0

    def read(self, image):
        index = self.page_reads
        self.page_reads += 1
        return self.page_sequence.get(index, 'sp_preparation')

    def read_sp_team_index(self, image):
        index = int(image[0, 0, 0])
        return None if index == 255 else index

    def read_fleet_levels(self, image):
        team = int(image[0, 0, 0])
        count = self.party_reads.get(team, 0)
        self.party_reads[team] = count + 1
        if team in self.level_sequences:
            sequence = self.level_sequences[team]
            return sequence[min(count, len(sequence) - 1)]
        levels = self.parties[team]
        if team == self.changing_team and count >= 1:
            return (125, 125, 125, 0, 0, 0)
        return levels


class FakeSpDevice:
    def __init__(self, start=0, ignore_clicks=False, change_on_screenshot=None):
        self.active = start
        self.ignore_clicks = ignore_clicks
        self.change_on_screenshot = change_on_screenshot or {}
        self.image = np.full((720, 1280, 3), start, dtype=np.uint8)
        self.clicks = []
        self.screenshot_count = 0

    def screenshot(self):
        self.screenshot_count += 1
        if self.screenshot_count in self.change_on_screenshot:
            self.active = self.change_on_screenshot[self.screenshot_count]
        self.image = np.full((720, 1280, 3), self.active, dtype=np.uint8)

    def click(self, button):
        from module.base.button import Button
        assert isinstance(button, Button), 'native Device.click requires Button, not a tuple'
        self.clicks.append(button.name)
        if not self.ignore_clicks:
            self.active = {'TRUTH_SP_TEAM_I': 0, 'TRUTH_SP_TEAM_II': 1,
                           'TRUTH_SP_TEAM_III': 2, 'TRUTH_SP_TEAM_IV': 3}[button.name]

    def sleep(self, seconds):
        pass


class TestTruthAcademyFleetSafety(unittest.TestCase):
    def make_ui(self, stage, mode, page='normal_preparation', levels=(125, 125, 125, 125, 125, 120), repeat=6):
        obj = object.__new__(ui.CoalitionUI)
        obj.config = SimpleNamespace(SERVER='cn')
        obj.device = FakeDevice([np.full((720, 1280, 3), i, dtype=np.uint8) for i in range(repeat)])
        obj._stage, obj._mode, obj._page, obj._levels = stage, mode, page, levels
        return obj

    def run_with_reader(self, obj, pages, modes, levels):
        fake = FakeReader(pages, modes, levels)
        with patch.object(ui, 'TruthAcademyReader', return_value=fake):
            return obj._truth_handle_fleet_preparation(obj._stage, obj._mode)

    def test_single_fleet_returns_without_selector_click(self):
        obj = self.make_ui('normal', 'single')
        self.run_with_reader(obj, ['normal_preparation'], ['single'], [(125, 125, 125, 125, 125, 120)])
        self.assertEqual(obj.device.clicks, [])

    def test_transient_25_then_two_stable_125_reads_recovers_without_actions(self):
        obj = self.make_ui('normal', 'single', repeat=4)
        low = (125, 125, 25, 125, 125, 125)
        stable = (125, 125, 125, 125, 125, 125)
        with patch('module.coalition.ui.time.sleep') as sleep:
            self.run_with_reader(
                obj, ['normal_preparation'], ['single'], [low, stable, stable, stable])
        self.assertEqual(obj.device.screenshot_count, 3)
        self.assertEqual(sleep.call_args_list, [unittest.mock.call(0.3)])
        self.assertEqual(obj.device.clicks, [])

    def test_persistently_alternating_or_unreadable_levels_take_over_after_four_observations(self):
        low = (125, 125, 25, 125, 125, 125)
        stable = (125, 125, 125, 125, 125, 125)
        for levels in ([low, stable, low, stable], [None, None, None, None]):
            obj = self.make_ui('normal', 'single', repeat=4)
            with self.subTest(levels=levels), patch('module.coalition.ui.time.sleep') as sleep:
                with self.assertRaises(RequestHumanTakeover):
                    self.run_with_reader(obj, ['normal_preparation'], ['single'], levels)
                self.assertEqual(obj.device.screenshot_count, 4)
                self.assertEqual(sleep.call_args_list,
                                 [unittest.mock.call(0.3), unittest.mock.call(0.3)])
                self.assertEqual(obj.device.clicks, [])

    def test_unknown_page_or_mode_on_extra_observation_takes_over_immediately(self):
        low = (125, 125, 25, 125, 125, 125)
        stable = (125, 125, 125, 125, 125, 125)
        cases = (
            (['normal_preparation', 'normal_preparation', 'unknown'], ['single'] * 4),
            (['normal_preparation'] * 4, ['single', 'single', 'multi', 'single']),
        )
        for pages, modes in cases:
            obj = self.make_ui('normal', 'single', repeat=4)
            with self.subTest(pages=pages, modes=modes):
                with self.assertRaises(RequestHumanTakeover):
                    self.run_with_reader(obj, pages, modes, [low, stable, stable, stable])
                self.assertEqual(obj.device.screenshot_count, 3)
                self.assertEqual(obj.device.clicks, [])

    def test_multi_to_single_is_bounded_and_validated(self):
        obj = self.make_ui('normal', 'single')
        # initial two frames are multi; selector click changes subsequent state to single.
        fake = FakeReader(['normal_preparation'], ['multi', 'multi', 'single', 'single'],
                          [(125, 125, 125, 125, 125, 120)])
        fake._index = lambda image, seq: 0 if image[0, 0, 0] < 2 else min(image[0, 0, 0], len(seq) - 1)
        with patch.object(ui, 'TruthAcademyReader', return_value=fake):
            self.assertTrue(obj._truth_handle_fleet_preparation('normal', 'single'))
        self.assertEqual(obj.device.clicks, ['TRUTH_SELECT_SINGLE'])

    def test_unknown_changing_and_unsupported_multi_never_click(self):
        for modes in (['unknown'], ['multi', 'single']):
            obj = self.make_ui('normal', 'single')
            with self.assertRaises(RequestHumanTakeover):
                self.run_with_reader(obj, ['normal_preparation'], modes, [(125, 125, 125, 125, 125, 120)])
            self.assertEqual(obj.device.clicks, [])
        obj = self.make_ui('normal', 'multi')
        with self.assertRaises(RequestHumanTakeover):
            self.run_with_reader(obj, ['normal_preparation'], ['single'], [(125, 125, 125, 125, 125, 120)])
        self.assertEqual(obj.device.clicks, [])

    def test_invalid_party_and_wrong_page_fail_closed(self):
        invalid = None
        obj = self.make_ui('normal', 'single')
        with self.assertRaises(RequestHumanTakeover):
            self.run_with_reader(obj, ['normal_preparation'], ['single'], [invalid])
        obj = self.make_ui('normal', 'single')
        with self.assertRaises(RequestHumanTakeover):
            self.run_with_reader(obj, ['unknown'], ['single'], [(125, 125, 125, 125, 125, 120)])
        self.assertEqual(obj.device.clicks, [])

    def test_wrong_server_and_easy_multi_refused(self):
        obj = self.make_ui('easy', 'single')
        obj.config.SERVER = 'en'
        with self.assertRaises(RequestHumanTakeover):
            obj._truth_handle_fleet_preparation('easy', 'single')
        obj.config.SERVER = 'cn'
        with self.assertRaises(RequestHumanTakeover):
            self.run_with_reader(obj, ['simple_preparation'], ['multi'], [(125, 125, 125, 125, 125, 120)])
        self.assertEqual(obj.device.clicks, [])

    def test_normal_stage_requested_on_hard_page_fails_without_click(self):
        obj = self.make_ui('normal', 'single')
        with self.assertRaises(RequestHumanTakeover):
            self.run_with_reader(obj, ['hard_preparation'], ['multi'], [None])
        self.assertEqual(obj.device.clicks, [])

    def make_sp_ui(self, start=0, parties=None, **device_kwargs):
        obj = object.__new__(ui.CoalitionUI)
        obj.config = SimpleNamespace(SERVER='cn')
        obj.device = FakeSpDevice(start=start, **device_kwargs)
        obj.sp_parties = parties or [(125, 125, 125, 125, 125, 125)] * 4
        return obj

    def run_sp(self, obj, changing_team=None, level_sequences=None, page_sequence=None):
        reader = FakeSpReader(obj.sp_parties, changing_team=changing_team,
                              level_sequences=level_sequences, page_sequence=page_sequence)
        with patch.object(ui, 'TruthAcademyReader', return_value=reader):
            return obj._truth_handle_fleet_preparation('sp', 'multi')

    def test_sp_validates_all_four_parties_and_restores_original_tab(self):
        parties = [
            (125, 125, 0, 125, 0, 0), (125, 0, 0, 125, 125, 0),
            (0, 125, 0, 0, 0, 125), (0, 0, 125, 0, 125, 0),
        ]
        obj = self.make_sp_ui(start=2, parties=parties)
        self.assertTrue(self.run_sp(obj))
        self.assertEqual(obj.device.active, 2)
        self.assertEqual(obj.device.clicks, [
            'TRUTH_SP_TEAM_I', 'TRUTH_SP_TEAM_II', 'TRUTH_SP_TEAM_III',
            'TRUTH_SP_TEAM_IV', 'TRUTH_SP_TEAM_III',
        ])
        self.assertEqual(obj.device.screenshot_count, 15)

    def test_sp_restores_each_possible_initial_tab(self):
        for start in range(4):
            obj = self.make_sp_ui(start=start)
            with self.subTest(start=start):
                self.assertTrue(self.run_sp(obj))
                self.assertEqual(obj.device.active, start)

    def test_sp_empty_side_or_changing_party_fails_closed(self):
        empty_side = [(125, 125, 125, 0, 0, 0)] * 4
        obj = self.make_sp_ui(parties=empty_side)
        with self.assertRaises(RequestHumanTakeover):
            self.run_sp(obj)
        obj = self.make_sp_ui()
        with self.assertRaises(RequestHumanTakeover):
            self.run_sp(obj, changing_team=0)

    def test_sp_transient_ocr_recovers_only_after_two_consecutive_stable_reads(self):
        stable = (125, 125, 125, 125, 125, 120)
        transient = (125, 125, 25, 125, 125, 120)
        obj = self.make_sp_ui(start=0)
        with patch('module.coalition.ui.time.sleep') as sleep:
            self.assertTrue(self.run_sp(obj, level_sequences={1: [stable, transient, stable, stable]}))
        self.assertEqual(obj.device.clicks, [
            'TRUTH_SP_TEAM_II', 'TRUTH_SP_TEAM_III', 'TRUTH_SP_TEAM_IV', 'TRUTH_SP_TEAM_I',
        ])
        self.assertEqual(obj.device.active, 0)
        self.assertEqual(obj.device.screenshot_count, 16)
        self.assertEqual(sleep.call_args_list, [unittest.mock.call(0.3), unittest.mock.call(0.3)])

    def test_sp_unstable_invalid_and_changed_state_during_retry_fail_closed(self):
        stable = (125, 125, 125, 125, 125, 120)
        transient = (125, 125, 25, 125, 125, 120)
        for sequence in ([stable, transient, stable, transient], [stable, None, None, stable]):
            obj = self.make_sp_ui(start=0)
            with self.subTest(sequence=sequence), patch('module.coalition.ui.time.sleep'):
                with self.assertRaisesRegex(RequestHumanTakeover, 'empty, unreadable, or changing'):
                    self.run_sp(obj, level_sequences={1: sequence})
                self.assertEqual(obj.device.clicks, ['TRUTH_SP_TEAM_II'])
        obj = self.make_sp_ui(start=0)
        obj.device.change_on_screenshot = {8: 2}
        with patch('module.coalition.ui.time.sleep'):
            with self.assertRaisesRegex(RequestHumanTakeover, 'tab changed during OCR retry'):
                self.run_sp(obj, level_sequences={1: [stable, transient, stable, stable]})
        self.assertEqual(obj.device.clicks, ['TRUTH_SP_TEAM_II'])
        obj = self.make_sp_ui(start=0)
        with patch('module.coalition.ui.time.sleep'):
            with self.assertRaisesRegex(RequestHumanTakeover, 'party tab changed during OCR retry'):
                self.run_sp(obj, level_sequences={1: [stable, transient, stable, stable]},
                            page_sequence={7: 'unknown'})
        self.assertEqual(obj.device.clicks, ['TRUTH_SP_TEAM_II'])

    def test_sp_unacknowledged_tab_click_is_bounded(self):
        obj = self.make_sp_ui(start=0, ignore_clicks=True)
        with self.assertRaisesRegex(RequestHumanTakeover, 'not acknowledged'):
            self.run_sp(obj)
        self.assertEqual(obj.device.clicks, ['TRUTH_SP_TEAM_II'])
        self.assertEqual(obj.device.screenshot_count, 8)

    def test_sp_wrong_server_or_mode_is_refused_without_clicks(self):
        obj = self.make_sp_ui()
        obj.config.SERVER = 'en'
        with self.assertRaises(RequestHumanTakeover):
            self.run_sp(obj)
        self.assertEqual(obj.device.clicks, [])
        obj.config.SERVER = 'cn'
        with patch.object(ui, 'TruthAcademyReader') as reader:
            with self.assertRaises(RequestHumanTakeover):
                obj._truth_handle_fleet_preparation('sp', 'single')
        reader.assert_not_called()
        self.assertEqual(obj.device.clicks, [])


if __name__ == '__main__':
    unittest.main()
