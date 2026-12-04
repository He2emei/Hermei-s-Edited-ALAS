import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call

import numpy as np

from module.exception import RequestHumanTakeover
from module.shop.assets import NAV_MONTHLY, TAB_MEDAL
from module.shop.shop_medal import MedalShop2_250814


class TestMedalMonthlySettlement(unittest.TestCase):
    def _shop(self, cached_page, fresh_pages, balances):
        shop = object.__new__(MedalShop2_250814)
        shop.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype=np.uint8))
        shop.device.screenshot = Mock()
        shop.device.sleep = Mock()
        shop.device.click = Mock()
        fresh_pages = iter(fresh_pages)
        frame = {'selected': cached_page}

        def screenshot():
            frame['selected'] = next(fresh_pages, False)

        shop.device.screenshot.side_effect = screenshot
        shop.status_get_medal = Mock(side_effect=balances)
        shop.match_template_color = Mock(side_effect=lambda template, **kwargs: frame['selected'])
        return shop

    def test_post_purchase_uses_only_fresh_frames_and_waits_through_unknown_frame(self):
        shop = self._shop(True, [False, True, True], [9, 9])

        self.assertEqual(shop._monthly_stable_currency(allow_zero=True), 9)
        self.assertEqual(shop.device.screenshot.call_count, 3)
        self.assertEqual(shop.status_get_medal.call_count, 2)
        self.assertEqual(shop.match_template_color.call_args_list, [
            call(TAB_MEDAL, offset=(20, 20)),
            call(TAB_MEDAL, offset=(20, 20)),
            call(NAV_MONTHLY, offset=(20, 20)),
            call(TAB_MEDAL, offset=(20, 20)),
            call(NAV_MONTHLY, offset=(20, 20)),
        ])
        shop.device.click.assert_not_called()

    def test_cached_page_cannot_replace_six_unknown_fresh_frames(self):
        shop = self._shop(True, [False] * 6, [99])

        with self.assertRaises(RequestHumanTakeover):
            shop._monthly_stable_currency(allow_zero=True)

        self.assertEqual(shop.device.screenshot.call_count, 6)
        shop.status_get_medal.assert_not_called()
        shop.device.click.assert_not_called()

    def test_unknown_frame_breaks_adjacent_balance_pair(self):
        shop = self._shop(False, [True, False, True, True], [9, 9, 9])

        self.assertEqual(shop._monthly_stable_currency(allow_zero=True), 9)
        self.assertEqual(shop.device.screenshot.call_count, 4)
        self.assertEqual(shop.status_get_medal.call_count, 3)

    def test_post_purchase_mismatched_balances_take_over(self):
        shop = self._shop(False, [True, True], [9, 8])

        with self.assertRaises(RequestHumanTakeover):
            shop._monthly_stable_currency(allow_zero=True)

        self.assertEqual(shop.device.screenshot.call_count, 2)
        self.assertEqual(shop.status_get_medal.call_count, 2)

    def test_post_purchase_invalid_currency_takes_over_without_guessing(self):
        for value in (True, -1, '9'):
            with self.subTest(value=value):
                shop = self._shop(False, [True], [value])
                with self.assertRaises(RequestHumanTakeover):
                    shop._monthly_stable_currency(allow_zero=True)
                self.assertEqual(shop.status_get_medal.call_count, 1)

    def test_pre_purchase_path_remains_strict_and_uses_cached_frame_contract(self):
        shop = self._shop(False, [True], [100])

        with self.assertRaises(RequestHumanTakeover):
            shop._monthly_stable_currency(allow_zero=False)

        self.assertEqual(shop.device.screenshot.call_count, 0)
        self.assertEqual(shop.status_get_medal.call_count, 0)


if __name__ == '__main__':
    unittest.main()
