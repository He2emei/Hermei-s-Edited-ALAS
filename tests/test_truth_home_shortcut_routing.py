import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from module.base.utils import load_image
from module.coalition.coalition import Coalition
from module.coalition.truth_academy import (
    TRUTH_MAIN_ENTRANCE, TruthHomeShortcutReader,
)
from module.exception import RequestHumanTakeover
from module.ui.page import page_coalition, page_main, page_main_white


EVENT = 'coalition_20261124'
EVIDENCE = Path(__file__).resolve().parents[2] / 'code_workflow' / 'evidence' / \
    '2026-12-04-amahara-pt-start'
ALAS_HOME = EVIDENCE / 'alas' / 'home-recovered-1.png'
ALAS2_HOME = EVIDENCE / 'alas2' / 'home-final.png'


class FakeDevice:
    def __init__(self, images):
        self.images = list(images)
        self.image = None
        self.clicks = []
        self.screenshots = 0

    def screenshot(self):
        self.image = self.images[min(self.screenshots, len(self.images) - 1)]
        self.screenshots += 1

    def click(self, button):
        self.clicks.append(button)

    def sleep(self, _seconds):
        pass


def route_coalition(images, server='cn', event=EVENT, current_truth=False):
    app = object.__new__(Coalition)
    app.config = SimpleNamespace(SERVER=server, Campaign_Event=event)
    app.device = FakeDevice(images)
    app.ui_page_appear = Mock(return_value=current_truth)
    app.ui_goto_main = Mock(return_value=True)
    return app


class TruthHomeShortcutRoutingTest(unittest.TestCase):
    @staticmethod
    def synthetic_home(include_truth=True, wrong_region_only=False):
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        buttons = [page_main_white.check_button]
        if include_truth or wrong_region_only:
            buttons.append(TRUTH_MAIN_ENTRANCE)
        for button in buttons:
            button.ensure_template()
            x1, y1, x2, y2 = button.area
            if button is TRUTH_MAIN_ENTRANCE and wrong_region_only:
                x1, y1, x2, y2 = 1120, 355, 1208, 418
            image[y1:y2, x1:x2] = button.image
        return image

    def test_reader_matches_native_template_composite_and_rejects_missing_or_wrong_region(self):
        reader = TruthHomeShortcutReader()
        self.assertTrue(reader.read(self.synthetic_home()))
        self.assertFalse(reader.read(self.synthetic_home(include_truth=False)))
        self.assertFalse(reader.read(self.synthetic_home(include_truth=False, wrong_region_only=True)))

    def test_real_coalition_callsite_clicks_only_dedicated_truth_shortcut(self):
        home_a = self.synthetic_home()
        home_b = self.synthetic_home()
        app = route_coalition([home_a, home_b, home_a])
        with patch('module.coalition.ui.TruthAcademyReader') as reader:
            reader.return_value.read.return_value = 'main'
            self.assertTrue(Coalition.ui_goto_coalition(app))

        app.ui_goto_main.assert_called_once_with()
        self.assertEqual(app.device.screenshots, 3)
        self.assertEqual(app.device.clicks, [TRUTH_MAIN_ENTRANCE])

    def test_missing_or_ambiguous_home_shortcut_takes_over_without_clicking(self):
        positive_home = self.synthetic_home()
        for uncertain in (self.synthetic_home(include_truth=False),
                          self.synthetic_home(include_truth=False, wrong_region_only=True)):
            app = route_coalition([positive_home, uncertain, uncertain, uncertain])
            with self.assertRaises(RequestHumanTakeover):
                Coalition.ui_goto_coalition(app)
            self.assertEqual(app.device.clicks, [])

    def test_already_recognized_truth_interior_is_left_untouched(self):
        app = route_coalition([self.synthetic_home()], current_truth=True)
        self.assertFalse(Coalition.ui_goto_coalition(app))
        app.ui_goto_main.assert_not_called()
        self.assertEqual(app.device.clicks, [])

    def test_unknown_arrival_is_bounded_and_never_reclicks_entry(self):
        home = self.synthetic_home()
        app = route_coalition([home], current_truth=False)
        with patch('module.coalition.ui.TruthAcademyReader') as reader:
            reader.return_value.read.return_value = 'unknown'
            with self.assertRaises(RequestHumanTakeover):
                Coalition.ui_goto_coalition(app)
        self.assertEqual(app.device.clicks, [TRUTH_MAIN_ENTRANCE])
        self.assertEqual(app.device.screenshots, 22)

    def test_non_cn_or_other_event_keeps_existing_native_route(self):
        for server, event in (('en', EVENT), ('cn', 'coalition_20260723')):
            app = route_coalition([], server=server, event=event)
            app.ui_get_current_page = Mock(return_value=page_main)
            app.ui_goto = Mock()
            app.ui_goto_main = Mock()
            app.appear = Mock(return_value=True)
            app.ui_click = Mock()
            app.ui_page_appear = Mock(return_value=True)
            app.ui_additional = Mock()
            app.is_event_entrance_available = Mock(return_value=True)
            with patch('module.campaign.campaign_event.page_campaign_menu', object()):
                self.assertTrue(Coalition.ui_goto_coalition(app))
            app.ui_goto_main.assert_called_once_with()
            app.ui_click.assert_called_once()
            self.assertIs(app.ui_click.call_args[1]['check_button'], page_coalition.check_button)
            self.assertEqual(app.device.clicks, [])

    @unittest.skipUnless(ALAS_HOME.exists() and ALAS2_HOME.exists(), 'private recorded home frames unavailable')
    def test_private_recorded_profile_homes_match_shortcut(self):
        reader = TruthHomeShortcutReader()
        self.assertTrue(reader.read(load_image(str(ALAS_HOME))))
        self.assertTrue(reader.read(load_image(str(ALAS2_HOME))))


if __name__ == '__main__':
    unittest.main()
