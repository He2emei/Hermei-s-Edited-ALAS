import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np

from module.combat.assets import BATTLE_STATUS_D
from module.combat.combat import (
    CN_ANNIHILATED_D_CONFIRM, CN_ANNIHILATED_D_HEADER, Combat,
)


PRIVATE_FRAME = Path(__file__).resolve().parents[2] / 'AzurLaneAutoScript-Use' / 'log' / 'error' / \
    '1796333943876' / '2026-12-04_05-39-03-813473.png'


def compose_frame(header=True, confirm=True):
    image = np.random.RandomState(17).randint(8, 48, (720, 1280, 3)).astype('uint8')
    for include, button in ((header, CN_ANNIHILATED_D_HEADER),
                            (confirm, CN_ANNIHILATED_D_CONFIRM)):
        if include:
            button.ensure_template()
            x1, y1, x2, y2 = button.area
            image[y1:y2, x1:x2] = button.image
    return image


class FakeDevice:
    def __init__(self, initial, frames=()):
        self.image = initial
        self.frames = list(frames)
        self.screenshots = 0
        self.clicks = []
        self.sleeps = []

    def screenshot(self):
        self.screenshots += 1
        if self.frames:
            self.image = self.frames.pop(0)

    def click(self, button):
        self.clicks.append(button)

    def sleep(self, duration):
        self.sleeps.append(duration)


def combat(image=None, frames=(), server='cn', interval=0):
    app = object.__new__(Combat)
    app.config = SimpleNamespace(SERVER=server)
    app.device = FakeDevice(image if image is not None else compose_frame(), frames)
    app.battle_status_click_interval = interval
    app.is_combat_executing = Mock(return_value=False)
    app.appear_calls = []

    def appear(button, **kwargs):
        app.appear_calls.append(button)
        return button.match(app.device.image, offset=(0, 0), similarity=0.9)

    app.appear = appear
    return app


class CnAnnihilatedStatusTest(unittest.TestCase):
    def test_verified_d_header_and_right_confirm_click_once(self):
        frame = compose_frame()
        app = combat(frame, [frame.copy(), frame.copy()])

        self.assertTrue(Combat.handle_battle_status(app))
        self.assertEqual(app.device.screenshots, 2)
        self.assertEqual(app.device.clicks, [CN_ANNIHILATED_D_CONFIRM])
        self.assertEqual(CN_ANNIHILATED_D_CONFIRM.button, (1090, 632, 1266, 696))
        self.assertEqual(BATTLE_STATUS_D.button, (1000, 631, 1055, 689))
        self.assertEqual(app.appear_calls, [CN_ANNIHILATED_D_HEADER])

    def test_missing_confirm_or_inconsistent_fresh_frame_has_no_click(self):
        cases = (
            [compose_frame(header=True, confirm=False), compose_frame()],
            [compose_frame(), compose_frame(header=False, confirm=True)],
            [compose_frame(), compose_frame(header=True, confirm=False)],
        )
        for fresh_frames in cases:
            app = combat(compose_frame(), fresh_frames)
            self.assertFalse(Combat.handle_battle_status(app))
            self.assertEqual(app.device.clicks, [])
            self.assertEqual(app.appear_calls, [CN_ANNIHILATED_D_HEADER])

    def test_missing_header_does_not_use_confirm_as_a_diagnosis(self):
        app = combat(compose_frame(header=False, confirm=True),
                     [compose_frame(header=False, confirm=True)] * 2)
        self.assertFalse(Combat.handle_battle_status(app))
        self.assertEqual(app.device.clicks, [])
        self.assertNotIn(CN_ANNIHILATED_D_HEADER, app.appear_calls)

    def test_uniform_unknown_header_regions_cannot_match_by_correlation_artifact(self):
        image = np.zeros((720, 1280, 3), dtype='uint8')
        app = combat(image)
        app.appear = Mock(return_value=False)

        self.assertFalse(Combat.handle_battle_status(app))
        self.assertNotIn(CN_ANNIHILATED_D_HEADER,
                         [call[0][0] for call in app.appear.call_args_list])
        self.assertEqual(app.device.clicks, [])

    def test_legacy_d_without_annihilated_header_keeps_original_click(self):
        app = combat(compose_frame(header=False, confirm=False))

        def legacy_appear(button, **_kwargs):
            app.appear_calls.append(button)
            return button is BATTLE_STATUS_D

        app.appear = legacy_appear
        self.assertTrue(Combat.handle_battle_status(app))
        self.assertEqual(app.device.clicks, [BATTLE_STATUS_D])

    def test_non_cn_and_executing_combat_keep_existing_behavior(self):
        frame = compose_frame()
        non_cn = combat(frame, [frame.copy(), frame.copy()], server='en')
        self.assertFalse(Combat.handle_battle_status(non_cn))
        self.assertEqual(non_cn.device.clicks, [])
        self.assertNotIn(CN_ANNIHILATED_D_HEADER, non_cn.appear_calls)

        executing = combat(frame, [frame.copy(), frame.copy()])
        executing.is_combat_executing.return_value = True
        self.assertFalse(Combat.handle_battle_status(executing))
        self.assertEqual(executing.device.screenshots, 0)
        self.assertEqual(executing.device.clicks, [])

    def test_native_interval_suppression_does_not_fall_through_to_legacy_d_click(self):
        frame = compose_frame()
        app = combat(frame, [frame.copy(), frame.copy()], interval=7)
        app.appear = Mock(return_value=False)

        self.assertFalse(Combat.handle_battle_status(app))
        app.appear.assert_called_once_with(
            CN_ANNIHILATED_D_HEADER, interval=7, offset=(0, 0), similarity=0.9)
        self.assertEqual(app.device.screenshots, 0)
        self.assertEqual(app.device.clicks, [])

    @unittest.skipUnless(PRIVATE_FRAME.exists(), 'private D settlement frame unavailable')
    def test_private_d_frame_uses_right_confirm_not_legacy_report_button(self):
        image = cv2.imread(str(PRIVATE_FRAME), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        app = combat(image, [image.copy(), image.copy()])

        self.assertTrue(Combat.handle_battle_status(app))
        self.assertEqual(app.device.screenshots, 2)
        self.assertEqual([button.button for button in app.device.clicks],
                         [(1090, 632, 1266, 696)])


if __name__ == '__main__':
    unittest.main()
