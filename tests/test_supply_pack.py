import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
from unittest.mock import Mock, patch

from module.freebies.assets import BUY_CONFIRM, FREE_SUPPLY_PACK
from module.freebies.supply_pack import (SupplyPack, SupplyPack_250814,
                                         CN_WEEKLY_CATEGORY_CHECK, WEEKLY_FREE_OVERFLOW_CONFIRM,
                                         WEEKLY_FREE_OVERFLOW_FIRST_LINE,
                                         WEEKLY_FREE_OVERFLOW_SECOND_LINE,
                                         SUPPLY_PACK_PREVIEW_CANCEL,
                                         SUPPLY_PACK_PREVIEW_NAME, SUPPLY_PACK_CONFIRM_CANCEL,
                                         SUPPLY_PACK_CONFIRM_BLUE)
from module.combat.assets import GET_ITEMS_1, GET_ITEMS_2
from module.ui.assets import SUPPLY_PACK_CHECK
from module.ui.page import page_supply_pack
from module.exception import GamePageUnknownError


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests' / 'fixtures' / 'supply_pack'


def frame_with_tab(fragment_name):
    fragment = np.asarray(Image.open(FIXTURES / fragment_name).convert('RGB'))
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    frame[294:350, 0:181] = fragment
    return frame


def preview_frame(fragment_name):
    panel = np.asarray(Image.open(FIXTURES / fragment_name).convert('RGB'))
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    if 'confirm' in fragment_name:
        frame[163:558, 338:942] = panel
    else:
        frame[167:638, 245:1035] = panel
    return frame


class SupplyPackEntryRegressionTest(unittest.TestCase):
    def test_actual_selected_weekly_category_is_not_legacy_offer_tab(self):
        frame = np.asarray(Image.open(FIXTURES / 'current-selected-recommend-shop.png').convert('RGB'))
        self.assertFalse(page_supply_pack.check_button.match_template_color(
            frame, offset=(20, 20), similarity=0.85, threshold=30))
        self.assertTrue(CN_WEEKLY_CATEGORY_CHECK.match_template_color(
            frame, offset=(20, 20), similarity=0.85, threshold=30))

    def test_cn_entry_route_recognizes_real_selected_weekly_category(self):
        frame = np.asarray(Image.open(FIXTURES / 'current-selected-recommend-shop.png').convert('RGB'))
        manager = SupplyPack_250814.__new__(SupplyPack_250814)
        manager.config = SimpleNamespace(SERVER='cn')
        manager.device = SimpleNamespace(image=frame)
        manager.loop = lambda **_kwargs: iter((frame,))
        calls = []
        original = manager.weekly_listing_check
        manager.weekly_listing_check = lambda: calls.append('selected-check') or original()
        manager.match_template_color = lambda button, **kwargs: button.match_template_color(
            manager.device.image, similarity=0.85, threshold=30, **kwargs)
        manager.appear_then_click = Mock(return_value=False)
        manager.goto_supply_pack()
        self.assertEqual(calls, ['selected-check'])
        manager.appear_then_click.assert_not_called()

    def test_cn_route_fails_closed_on_unknown_page_and_non_cn_keeps_generic_route(self):
        manager = SupplyPack_250814.__new__(SupplyPack_250814)
        manager.config = SimpleNamespace(SERVER='cn')
        device_clicks = []
        manager.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype=np.uint8),
                                         click=lambda button: device_clicks.append(button))
        manager.loop = lambda **_kwargs: iter((manager.device.image,))
        manager.match_template_color = lambda button, **_kwargs: button.match_template_color(
            manager.device.image, similarity=0.85, threshold=30)
        def appear_then_click(button, **_kwargs):
            if manager.match_template_color(button):
                manager.device.click(button)
                return True
            return False
        manager.appear_then_click = appear_then_click
        with self.assertRaises(GamePageUnknownError):
            manager.goto_supply_pack()
        self.assertEqual(device_clicks, [])

        manager.config.SERVER = 'en'
        manager.loop = Mock(return_value=iter((manager.device.image,)))
        manager.match_template_color = Mock(return_value=False)
        manager.appear_then_click = Mock(return_value=True)
        manager.goto_supply_pack(skip_first_screenshot=False)
        manager.match_template_color.assert_called_once_with(
            page_supply_pack.check_button, offset=(20, 20))
        manager.appear_then_click.assert_called_once_with(
            page_supply_pack.check_button, offset=(20, 20), interval=3)

    def test_cn_cancel_and_receipt_return_checks_use_selected_category(self):
        frame = np.asarray(Image.open(FIXTURES / 'current-selected-recommend-shop.png').convert('RGB'))
        manager = SupplyPack.__new__(SupplyPack)
        manager.config = SimpleNamespace(SERVER='cn')
        manager.device = SimpleNamespace(image=frame, click=Mock())
        checks = []
        manager.appear = lambda button, **_kwargs: button is GET_ITEMS_1
        manager.match_template_color = lambda button, **kwargs: checks.append(button) or button.match_template_color(
            manager.device.image, similarity=0.85, threshold=30, **kwargs)
        manager._preview_controls = Mock(return_value=True)
        manager._wait_for = lambda predicate: predicate()
        self.assertTrue(manager._cancel_pack_preview())
        self.assertTrue(manager._collect_verified_purchase())
        self.assertGreaterEqual(len(checks), 2)
        self.assertTrue(all(button is CN_WEEKLY_CATEGORY_CHECK for button in checks))

    def test_weekly_listing_helper_preserves_generic_non_cn_page(self):
        manager = SupplyPack.__new__(SupplyPack)
        manager.config = SimpleNamespace(SERVER='en')
        checked = []
        manager.match_template_color = lambda button, **_kwargs: checked.append(button) or True
        self.assertTrue(manager.weekly_listing_check())
        self.assertEqual(checked, [page_supply_pack.check_button])

    def test_real_weekly_overflow_warning_requires_two_frames_and_known_controls(self):
        first = np.asarray(Image.open(FIXTURES / 'weekly-overflow-warning-17.png').convert('RGB'))
        second = np.asarray(Image.open(FIXTURES / 'weekly-overflow-warning-18.png').convert('RGB'))
        frames = iter((second,))
        manager = SupplyPack.__new__(SupplyPack)
        manager.device = SimpleNamespace(image=first, screenshot=lambda: setattr(
            manager.device, 'image', next(frames)))
        manager.appear = lambda button, **kwargs: button.match_template_color(
            manager.device.image, offset=kwargs.get('offset', (10, 10)),
            similarity=0.85, threshold=30)
        self.assertTrue(manager._weekly_free_overflow_controls())
        self.assertTrue(manager._read_weekly_free_overflow())
        self.assertIsNot(WEEKLY_FREE_OVERFLOW_CONFIRM, SUPPLY_PACK_CONFIRM_BLUE)
        self.assertEqual(WEEKLY_FREE_OVERFLOW_CONFIRM.name, 'WEEKLY_FREE_OVERFLOW_CONFIRM')

    def test_zero_purchase_dialog_paid_preview_changed_text_and_single_frame_are_rejected(self):
        normal = preview_frame('generic-zero-confirm-panel.png')
        manager = SupplyPack.__new__(SupplyPack)
        manager.device = SimpleNamespace(image=normal, screenshot=Mock())
        manager.appear = lambda button, **kwargs: button.match_template_color(
            manager.device.image, offset=kwargs.get('offset', (10, 10)),
            similarity=0.85, threshold=30)
        self.assertFalse(manager._read_weekly_free_overflow())

        paid = preview_frame('weekly-paid-preview-panel.png')
        manager.device.image = paid
        self.assertFalse(manager._read_weekly_free_overflow())

        warning = np.asarray(Image.open(FIXTURES / 'weekly-overflow-warning-17.png').convert('RGB'))
        normal = preview_frame('generic-zero-confirm-panel.png')
        frames = iter((normal,))
        manager.device.image = warning
        manager.device.screenshot = lambda: setattr(manager.device, 'image', next(frames))
        manager._ocr_text = SupplyPack._ocr_text.__get__(manager, SupplyPack)
        self.assertFalse(manager._read_weekly_free_overflow())

        manager.device.image = warning
        manager.device.screenshot = lambda: setattr(manager.device, 'image', warning)
        answers = iter((WEEKLY_FREE_OVERFLOW_FIRST_LINE,
                        WEEKLY_FREE_OVERFLOW_SECOND_LINE,
                        WEEKLY_FREE_OVERFLOW_FIRST_LINE,
                        '否继续！'))
        manager._ocr_text = lambda *_args, **_kwargs: next(answers)
        self.assertFalse(manager._read_weekly_free_overflow())

    def make_overflow_flow(self, allowed=True, receipt=True, reader=True,
                           old_zero_frames=1, persistent_old_zero=False):
        manager = SupplyPack.__new__(SupplyPack)
        manager.config = SimpleNamespace(SERVER='cn', SupplyPack_DayOfWeek=0)
        state = {'screen': 'preview', 'old_zero_reads': 0}
        clicks = []

        def click(button):
            clicks.append(button)
            if button is SUPPLY_PACK_CONFIRM_BLUE:
                state['screen'] = 'old-zero' if old_zero_frames else 'warning'
            elif button is WEEKLY_FREE_OVERFLOW_CONFIRM:
                state['screen'] = 'receipt' if receipt else 'unknown'
            elif button is SUPPLY_PACK_CONFIRM_CANCEL:
                state['screen'] = 'list'

        manager.device = SimpleNamespace(click=click)
        manager._scan_weekly_free_price = Mock(return_value=True)
        manager._preview_controls = Mock(return_value=True)
        manager._preview_evidence = Mock(return_value=('每周免费礼包', True))
        manager._confirm_controls = Mock(return_value=True)
        manager._read_confirmation = Mock(return_value=True)
        manager._weekly_free_overflow_controls = lambda: state['screen'] == 'warning'

        def read_overflow():
            if state['screen'] == 'old-zero':
                state['old_zero_reads'] += 1
                return False
            return reader

        manager._read_weekly_free_overflow = Mock(side_effect=read_overflow)
        manager._weekly_free_overflow_allowed = Mock(return_value=allowed)
        manager.appear = lambda button, **_kwargs: state['screen'] == 'receipt' and button in (
            GET_ITEMS_1, GET_ITEMS_2)
        manager.weekly_listing_check = lambda: state['screen'] == 'list'
        def wait_for(predicate, **_kwargs):
            for _ in range(6):
                if predicate():
                    return True
                if (state['screen'] == 'old-zero' and not persistent_old_zero
                        and state['old_zero_reads'] >= old_zero_frames):
                    state['screen'] = 'warning'
            return False

        manager._wait_for = wait_for
        manager._collect_verified_purchase = Mock(side_effect=(False, True))
        return manager, state, clicks

    def test_overflow_confirmation_is_one_distinct_click_and_needs_new_receipt(self):
        manager, state, clicks = self.make_overflow_flow()
        self.assertTrue(manager._buy_cn_weekly_free())
        self.assertEqual(clicks.count(SUPPLY_PACK_CONFIRM_BLUE), 1)
        self.assertEqual(clicks.count(WEEKLY_FREE_OVERFLOW_CONFIRM), 1)
        self.assertEqual(state['screen'], 'receipt')
        self.assertEqual(manager._collect_verified_purchase.call_count, 2)
        self.assertGreaterEqual(manager._read_weekly_free_overflow.call_count, 2)

        manager, _state, clicks = self.make_overflow_flow(receipt=False)
        with self.assertRaises(GamePageUnknownError):
            manager._buy_cn_weekly_free()
        self.assertEqual(clicks.count(WEEKLY_FREE_OVERFLOW_CONFIRM), 1)
        self.assertNotIn(SUPPLY_PACK_CONFIRM_CANCEL, clicks)

        manager, _state, clicks = self.make_overflow_flow(persistent_old_zero=True)
        with self.assertRaises(GamePageUnknownError):
            manager._buy_cn_weekly_free()
        self.assertNotIn(WEEKLY_FREE_OVERFLOW_CONFIRM, clicks)
        self.assertNotIn(SUPPLY_PACK_CONFIRM_CANCEL, clicks)

    def test_known_but_unauthorized_warning_is_cancelled_once_unknown_is_not_clicked(self):
        manager, _state, clicks = self.make_overflow_flow(allowed=False)
        self.assertFalse(manager._buy_cn_weekly_free())
        self.assertEqual(clicks.count(SUPPLY_PACK_CONFIRM_CANCEL), 1)
        self.assertNotIn(WEEKLY_FREE_OVERFLOW_CONFIRM, clicks)

        manager, _state, clicks = self.make_overflow_flow(reader=False)
        with self.assertRaises(GamePageUnknownError):
            manager._buy_cn_weekly_free()
        self.assertNotIn(WEEKLY_FREE_OVERFLOW_CONFIRM, clicks)
        self.assertNotIn(SUPPLY_PACK_CONFIRM_CANCEL, clicks)

    def test_overflow_authorization_is_exact_cn_weekend_due_and_pack_name(self):
        manager = SupplyPack.__new__(SupplyPack)
        manager.config = SimpleNamespace(SERVER='cn', SupplyPack_DayOfWeek=4)
        with patch('module.freebies.supply_pack.get_server_weekday', return_value=5):
            self.assertTrue(manager._weekly_free_overflow_allowed('每周免费礼包'))
        with patch('module.freebies.supply_pack.get_server_weekday', return_value=6):
            self.assertTrue(manager._weekly_free_overflow_allowed('每周免费礼包'))
        for server, target, weekday, name in (
                ('cn', 6, 5, '每周免费礼包'), ('en', 0, 6, '每周免费礼包'),
                ('cn', 0, 4, '每周免费礼包'), ('cn', 0, 6, '每周礼包')):
            manager.config = SimpleNamespace(SERVER=server, SupplyPack_DayOfWeek=target)
            with patch('module.freebies.supply_pack.get_server_weekday', return_value=weekday):
                self.assertFalse(manager._weekly_free_overflow_allowed(name))

    def test_whitespace_and_line_break_normalization_is_real_regex_whitespace(self):
        self.assertEqual(
            SupplyPack._normalize_overflow_line('  资源已经达到上限，继续会导致部分资源无法领取,\n是  '),
            WEEKLY_FREE_OVERFLOW_FIRST_LINE)
        self.assertEqual(
            SupplyPack._normalize_overflow_line('\t否\n继续?\r'),
            WEEKLY_FREE_OVERFLOW_SECOND_LINE)

    def test_cancelled_overflow_that_returns_to_preview_closes_preview(self):
        manager = SupplyPack.__new__(SupplyPack)
        state = {'screen': 'warning'}
        clicks = []
        manager._weekly_free_overflow_controls = Mock(return_value=True)
        manager.device = SimpleNamespace(click=lambda button: (
            clicks.append(button), state.update(screen='preview')))
        manager.weekly_listing_check = lambda: state['screen'] == 'list'
        manager._preview_controls = lambda: state['screen'] == 'preview'
        manager._wait_for = lambda predicate: predicate()
        manager._cancel_pack_preview = Mock(side_effect=lambda: (
            state.update(screen='list'), True)[1])
        self.assertFalse(manager._cancel_weekly_free_overflow())
        self.assertEqual(clicks, [SUPPLY_PACK_CONFIRM_CANCEL])
        manager._cancel_pack_preview.assert_called_once_with()
        self.assertEqual(state['screen'], 'list')

    def test_cn_offer_packs_tab_matches_real_selected_frame(self):
        frame = frame_with_tab('alas2-offer-packs-tab-current-tab.png')
        self.assertTrue(SUPPLY_PACK_CHECK.match_template_color(frame, offset=(0, 0), similarity=0.85,
                                                               threshold=30))
        self.assertEqual(SUPPLY_PACK_CHECK.button, (0, 294, 181, 350))

    def test_old_selected_recommendation_tab_does_not_match_supply_pack(self):
        frame = frame_with_tab('alas2-weekly-current-tab.png')
        self.assertFalse(SUPPLY_PACK_CHECK.match_template_color(frame, offset=(0, 0), similarity=0.85,
                                                                threshold=30))

    def test_existing_free_pack_asset_is_preserved(self):
        FREE_SUPPLY_PACK.ensure_template()
        self.assertEqual(FREE_SUPPLY_PACK.area, (264, 615, 312, 641))
        self.assertEqual(FREE_SUPPLY_PACK.image.shape[:2], (26, 48))

    def test_horizontal_scan_is_bounded_and_clears_history_only_on_progress(self):
        manager = SupplyPack.__new__(SupplyPack)
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        swipes = []
        clears = []

        class Device:
            def swipe_vector(self, vector, **kwargs):
                swipes.append(vector)
                if len(swipes) <= 2:
                    image[200:650, 220:980] = len(swipes) * 20

            def sleep(self, _seconds):
                pass

            def screenshot(self):
                manager.device.image = image

            def click_record_clear(self):
                clears.append(True)

        manager.device = Device()
        manager.device.image = image
        manager.appear = lambda button, **_kwargs: button is page_supply_pack.check_button
        manager.match_template_color = lambda button, **_kwargs: button is page_supply_pack.check_button
        self.assertFalse(manager._scan_weekly_free_price(max_swipes=8))
        self.assertEqual(len(swipes), 4)
        self.assertEqual(len(clears), 2)

    def test_stable_free_price_marker_opens_preview_once(self):
        manager = SupplyPack.__new__(SupplyPack)
        manager.device = Mock()
        manager.appear = lambda button, **_kwargs: True
        manager.match_template_color = lambda button, **_kwargs: button is page_supply_pack.check_button
        self.assertTrue(manager._scan_weekly_free_price())
        manager.device.click.assert_called_once_with(FREE_SUPPLY_PACK)
        manager.device.swipe_vector.assert_not_called()

    def test_real_paid_preview_reads_400_and_is_rejected(self):
        manager = SupplyPack.__new__(SupplyPack)
        manager.device = SimpleNamespace(image=preview_frame('weekly-paid-preview-panel.png'),
                                         screenshot=Mock())
        manager.appear = Mock(return_value=True)
        name, free = manager._preview_evidence()
        self.assertTrue(name)
        self.assertFalse(free)
        self.assertTrue(SUPPLY_PACK_PREVIEW_CANCEL.match_template_color(
            manager.device.image, offset=(10, 10), similarity=0.85, threshold=30))

    def test_generic_real_zero_preview_reads_strict_zero(self):
        manager = SupplyPack.__new__(SupplyPack)
        manager.device = SimpleNamespace(image=preview_frame('generic-zero-preview-panel.png'),
                                         screenshot=Mock())
        manager.appear = Mock(return_value=True)
        name, free = manager._preview_evidence()
        self.assertTrue(name)
        self.assertTrue(free)

    def test_generic_confirmation_buttons_match_real_zero_confirm_frame(self):
        frame = preview_frame('generic-zero-confirm-panel.png')
        self.assertTrue(SUPPLY_PACK_CONFIRM_CANCEL.match_template_color(
            frame, offset=(10, 10), similarity=0.85, threshold=30))
        self.assertTrue(SUPPLY_PACK_CONFIRM_BLUE.match_template_color(
            frame, offset=(10, 10), similarity=0.85, threshold=30))

    def test_empty_or_mismatched_price_never_passes_preview_gate(self):
        manager = SupplyPack.__new__(SupplyPack)
        manager.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype=np.uint8), screenshot=Mock())
        manager.appear = Mock(return_value=True)
        readings = iter(['test pack', '', '', 'test pack', '', ''])
        manager._ocr_text = lambda *_args, **_kwargs: next(readings)
        self.assertIsNone(manager._preview_evidence())

    def test_confirmation_requires_exact_zero_and_same_name(self):
        manager = SupplyPack.__new__(SupplyPack)
        decision = manager._confirmation_decision
        self.assertTrue(decision('是否使用购买', '0钻石周礼包', '周礼包'))
        self.assertFalse(decision('是否使用购买', '400钻石周礼包', '周礼包'))
        self.assertFalse(decision('是否使用购买', '0钻石别的礼包', '周礼包'))
        self.assertIsNone(decision('', '', '周礼包'))

    def test_unknown_confirmation_cancels_known_popup_without_retry(self):
        manager = SupplyPack.__new__(SupplyPack)
        manager._scan_weekly_free_price = Mock(return_value=True)
        manager._preview_evidence = Mock(return_value=('周礼包', True))
        manager._collect_verified_purchase = Mock(return_value=False)
        manager._read_confirmation = Mock(return_value=None)
        manager._confirm_controls = Mock(return_value=True)
        manager._preview_controls = Mock(return_value=True)
        manager._wait_for = lambda predicate, **_kwargs: predicate()
        manager._cancel_pack_preview = Mock(return_value=True)
        manager.device = Mock()
        manager.appear = lambda button, **_kwargs: button not in (GET_ITEMS_1, GET_ITEMS_2)
        self.assertFalse(manager._buy_cn_weekly_free())
        manager.device.click.assert_any_call(BUY_CONFIRM)
        manager.device.click.assert_any_call(SUPPLY_PACK_CONFIRM_CANCEL)
        self.assertEqual(manager.device.click.call_count, 2)


if __name__ == '__main__':
    unittest.main()
