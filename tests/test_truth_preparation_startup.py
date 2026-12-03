"""Startup recovery for positively recognized Truth Academy preparation pages."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from module.exception import GamePageUnknownError, RequestHumanTakeover
from module.coalition.truth_academy import (
    TRUTH_BATTLE_STORY_SELECTOR, TRUTH_CLOSE, TRUTH_EASY, TRUTH_HOME,
    TRUTH_MAIN_CHECK, TRUTH_PT_ENTRY, TRUTH_RECOMMEND, TRUTH_SP_PREP_CHECK,
    TRUTH_SP_PROCEED, TRUTH_SP_TEAM_TABS,
)
from module.ui.page import page_coalition_truth
from module.ui.ui import UI
from tests.test_combat_hud_page_unknown import ClickContractDevice


OTHER = np.full((720, 1280, 3), 2, dtype=np.uint8)
PREP_PAGES = ('simple_preparation', 'normal_preparation', 'hard_preparation', 'sp_preparation')


class BoundedTimer:
    def __init__(self, *args, **kwargs):
        self.limit = args[0] if args else 0
        self.calls = 0

    def start(self): return self
    def reached(self):
        self.calls += 1
        return self.calls > 100 if self.limit == 10 else True
    def reset(self): return self


class StartupPoll:
    ui_get_current_page = UI.ui_get_current_page
    ui_page_appear = UI.ui_page_appear
    appear = lambda self, *args, **kwargs: False
    appear_then_click = lambda self, *args, **kwargs: False
    ui_additional = lambda self, *args, **kwargs: False

    def __init__(self, frames, command=''):
        self.config = SimpleNamespace(SERVER='cn', Emulator_ControlMethod='MaaTouch',
                                      Emulator_ScreenshotMethod='test', task=SimpleNamespace(command=command))
        self.frames = list(frames)
        self.device = ClickContractDevice(self.frames[0], on_click=self.dismiss)
        self.device.has_cached_image = False
        self.device.app_is_running = lambda: True
        self.device.get_orientation = lambda: 1
        self.device.uninstall_minicap = lambda: None
        self.device.screenshot = self.screenshot
        self.index = 0

    def dismiss(self):
        self.index = len(self.frames) - 1
        self.device.image = self.frames[self.index]

    def screenshot(self):
        frame = self.frames[self.index]
        if self.index + 1 < len(self.frames):
            self.index += 1
        self.device.image = frame
        return frame


class TruthPreparationStartupTest(unittest.TestCase):
    def run_poll(self, app, method=UI.ui_get_current_page):
        with patch('module.ui.ui.Timer', BoundedTimer), \
                patch('module.ui.page.Page.iter_pages', return_value=[page_coalition_truth]), \
                patch('module.ui.ui.logger.info'), \
                patch('module.ui.ui.handle_android_no_respond', return_value=False), \
                patch('module.ui.ui.handle_os_search_reward', return_value=False), \
                patch('module.ui.ui.handle_combat_hud', return_value=False), \
                patch('module.ui.ui.handle_battle_result_screen', return_value=False), \
                patch('module.ui.ui.handle_settlement_screen', return_value=False):
            return method.__get__(app, StartupPoll)(skip_first_screenshot=False)

    @staticmethod
    def put_template(image, button):
        button.ensure_template()
        x1, y1, x2, y2 = button.area
        image[y1:y2, x1:x2] = button.image

    @classmethod
    def sp_preparation_frame(cls):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        for button in (TRUTH_SP_PREP_CHECK, TRUTH_CLOSE, TRUTH_SP_PROCEED, TRUTH_RECOMMEND):
            cls.put_template(frame, button)
        for index, _tab in enumerate(TRUTH_SP_TEAM_TABS):
            x = (63, 209, 359, 509)[index]
            frame[151:157, x + 5:x + 16] = (230, 230, 230) if index == 1 else (40, 40, 40)
        return frame

    @classmethod
    def main_frame(cls):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        for button in (TRUTH_MAIN_CHECK, TRUTH_HOME, TRUTH_EASY,
                       TRUTH_BATTLE_STORY_SELECTOR, TRUTH_PT_ENTRY):
            cls.put_template(frame, button)
        return frame

    def test_stable_preparation_closes_and_returns_to_supported_event_page(self):
        prep, main = self.sp_preparation_frame(), self.main_frame()
        app = StartupPoll([prep, prep, prep, main])
        page = self.run_poll(app)
        self.assertIs(page, page_coalition_truth)
        self.assertEqual(len(app.device.clicked), 1)
        self.assertEqual(list(app.device.click_record), ['TRUTH_CLOSE'])

    def test_different_fresh_classifications_do_not_close(self):
        prep = self.sp_preparation_frame()
        app = StartupPoll([prep, prep, OTHER])
        with self.assertRaises(GamePageUnknownError):
            self.run_poll(app)
        self.assertEqual(app.device.clicked, [])

    def test_cross_month_fails_closed_before_click(self):
        prep = self.sp_preparation_frame()
        app = StartupPoll([prep], command='OpsiCrossMonth')
        with self.assertRaises(RequestHumanTakeover):
            self.run_poll(app)
        self.assertEqual(app.device.clicked, [])

    def test_three_closes_then_human_takeover(self):
        prep = self.sp_preparation_frame()
        app = StartupPoll([prep])
        with patch('module.ui.ui.time.monotonic', side_effect=[0, 3, 6, 9]):
            with self.assertRaises(RequestHumanTakeover):
                self.run_poll(app)
        self.assertEqual(len(app.device.clicked), 3)

    def test_non_cn_and_malformed_frames_are_not_dismissed(self):
        for server, frame in ((None, self.sp_preparation_frame()), ('en', self.sp_preparation_frame()),
                              ('cn', np.zeros((720, 1280, 4), dtype=np.uint8)),
                              ('cn', np.zeros((10, 10, 3), dtype=np.uint8))):
            app = StartupPoll([frame])
            if server is None:
                del app.config.SERVER
            else:
                app.config.SERVER = server
            with self.assertRaises(GamePageUnknownError):
                self.run_poll(app)
            self.assertEqual(app.device.clicked, [])


if __name__ == '__main__':
    unittest.main()
