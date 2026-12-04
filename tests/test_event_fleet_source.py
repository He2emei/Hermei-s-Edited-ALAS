import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np

import module.config.server as server
from module.event.fleet_source import EventFleetNameOcr, EventFleetSource, normalize_ship_name
from module.event.fleet_preparation import EventFleetPreparation
from module.combat.level import LevelOcr
from module.event.fleet_source import (
    FLEET_HEADER_PREFIX, FLEET_HEADER_PREFIX_AREA, FLEET_NUMBER_FALLBACK_AREA,
    FleetIndexOcr,
)
from module.exception import RequestHumanTakeover
from module.ocr.ocr import Ocr
from module.retire.card_geometry import dock_cards


FIXTURE = Path(__file__).parent / 'fixtures' / 'event_fleet' / 'source-alas5.png'
PINK_NAME_FIXTURE = Path(__file__).parent / 'fixtures' / 'event_fleet' / 'source-alas2-c1.png'
DOCK_FIXTURE = Path(__file__).parent / 'fixtures' / 'event_fleet' / 'dock-calibration.png'
DETAIL_FIXTURE = Path(__file__).parent / 'fixtures' / 'event_fleet' / 'detail-calibration.png'
DECORATED_VANGUARD_FIXTURE = Path(__file__).parent / 'fixtures' / 'event_fleet' / 'source-decorated-vanguard.png'
CURRENT_FLEET_FIXTURE = Path(__file__).resolve().parents[2] / 'code_workflow' / 'docs' / \
    'evidence' / '2026-12-04-6a59b0d5' / 'current.png'
PRIVATE_SOURCE_FIXTURE = Path(__file__).resolve().parents[2] / 'code_workflow' / 'evidence' / \
    '2026-12-04-0610-care' / 'alas-live-normal-source1.png'
PRIVATE_SOURCE2_FIXTURE = Path(__file__).resolve().parents[2] / 'code_workflow' / 'evidence' / \
    '2026-12-04-0610-care' / 'alas2-live-source1.png'


class EventFleetSourceTest(unittest.TestCase):
    def test_dock_identity_signature_excludes_only_animated_card_border(self):
        from module.event.fleet_preparation import EventFleetPreparation
        from module.base.button import Button
        card = Button((100, 70, 238, 274), (0, 0, 0), (100, 70, 238, 274), name='CARD')
        image = np.zeros((720, 1280, 3), dtype=np.uint8)
        base = EventFleetPreparation._dock_page_signature(image, [card])
        border = image.copy();border[230:260,100:115] = 255
        self.assertEqual(base, EventFleetPreparation._dock_page_signature(border, [card]))
        title = image.copy();title[240:245,130:140] = 255
        self.assertNotEqual(base, EventFleetPreparation._dock_page_signature(title, [card]))
        level = image.copy();level[78:84,190:200] = 255
        self.assertNotEqual(base, EventFleetPreparation._dock_page_signature(level, [card]))

    def test_normalize_ship_name_only_removes_presentation_noise(self):
        self.assertEqual(normalize_ship_name(' 威廉 ・ D ・ 波特 '), '威廉D波特')
        self.assertEqual(normalize_ship_name('威廉D波特'), '威廉D波特')
        self.assertEqual(normalize_ship_name('新泽西'), '新泽西')

    @patch('module.event.fleet_c_plan.verified_source_battleships', return_value=())
    def test_read_opens_details_only_when_first_read_is_not_valid(self, _types):
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(click=Mock(), sleep=Mock(), screenshot=Mock(),
                                        image=np.zeros((720, 1280, 3), dtype='uint8'))
        source.ui_ensure = Mock()
        source._select_fleet = Mock()
        source._read_consistent_cards = Mock(side_effect=(
            None,
            (['苏维埃同盟', '武藏', '新泽西', '关岛', '威廉D波特', '莫斯科'], [125] * 6),
        ))

        result = source.read(5)

        source.ui_ensure.assert_called_once()
        source._select_fleet.assert_called_once_with(5)
        detail_button = source.device.click.call_args[0][0]
        self.assertEqual(detail_button.button, (947, 665, 953, 671))
        source.device.sleep.assert_called_once_with(source._DETAILS_LOAD_WAIT)
        source.device.screenshot.assert_called_once()
        self.assertEqual([record['side'] for record in result],
                         ['main', 'main', 'main', 'vanguard', 'vanguard', 'vanguard'])
        self.assertEqual([record['name'] for record in result],
                         ['苏维埃同盟', '武藏', '新泽西', '关岛', '威廉D波特', '莫斯科'])
        self.assertEqual([record['level'] for record in result], [125] * 6)

    def test_fleet_choice_coordinates_and_dropdown_pixel_check(self):
        self.assertEqual(EventFleetSource._fleet_choice_point(1), (245, 607))
        self.assertEqual(EventFleetSource._fleet_choice_point(6), (245, 337))

        before = np.zeros((720, 1280, 3), dtype='uint8')
        after = before.copy()
        after[300:630, 200:500] = 20
        self.assertTrue(EventFleetSource._dropdown_visible(before, after))
        self.assertFalse(EventFleetSource._dropdown_visible(before, before))

    def test_read_gates_server_and_screen_before_ui(self):
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype='uint8'))
        source.ui_ensure = Mock()
        old_server = server.server
        server.server = 'en'
        try:
            with self.assertRaises(RequestHumanTakeover):
                source.read(5)
        finally:
            server.server = old_server
        source.ui_ensure.assert_not_called()

    @patch('module.event.fleet_c_plan.verified_source_battleships', return_value=())
    def test_read_skips_invalid_ocr_frame_without_toggling_visible_details(self, _types):
        # The live Alzas level flickered 125 -> 1255 -> 125 on 2026-10-09.
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(click=Mock(), screenshot=Mock(),
                                        image=np.zeros((720, 1280, 3), dtype='uint8'))
        source.ui_ensure = Mock()
        source._select_fleet = Mock()
        cards = (['新泽西', '苏维埃同盟', '阿尔萨斯', '莫斯科', '岛风', '关岛'],
                 [125, 125, 125, 125, 120, 125])
        source._read_cards = Mock(side_effect=[cards, None, cards, None] * 2)

        result = source.read(4)

        self.assertEqual([ship['level'] for ship in result], cards[1])
        source.device.click.assert_not_called()
        self.assertEqual(source._read_cards.call_count, 3)

    def test_invalid_ocr_does_not_allow_conflicting_complete_rosters(self):
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(screenshot=Mock())
        source._read_cards = Mock(side_effect=[('first', [125]), None,
                                              ('second', [120]), None])
        self.assertIsNone(source._read_consistent_cards())

    def test_real_skin_card_border_does_not_add_digits_to_source_levels(self):
        image = cv2.imread(str(FIXTURE.parent / 'alas2-source-level-border.png'))
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        self.assertEqual(source._read_cards(), (
            ['新泽西', '苏维埃同盟', '阿尔萨斯', '莫斯科', '岛风', '关岛'],
            [125, 125, 125, 125, 120, 125],
        ))

    def test_real_fixture_ocr_reads_all_six_expected_names(self):
        image = cv2.imread(str(FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=image)
        cards = source._read_cards()

        self.assertIsNotNone(cards)
        names, levels = cards
        self.assertEqual(names, ['苏维埃同盟', '武藏', '新泽西', '关岛', '威廉D波特', '莫斯科'])
        self.assertEqual(levels, [125] * 6)

    def test_anonymous_long_name_crop_votes_for_complete_ship_name(self):
        crop = cv2.imread(str(FIXTURE.parent / 'source-long-name.png'), cv2.IMREAD_COLOR)
        self.assertIsNotNone(crop)
        self.assertEqual(crop.shape[:2], (26, 156))
        image = cv2.cvtColor(cv2.imread(str(FIXTURE), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        image[464:490, 435:591] = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=image)
        self.assertEqual(source._read_card_name(435), '葛兹冯伯利欣根')

    def test_anonymous_yorktown_ii_crop_requires_prefix_and_suffix_votes(self):
        crop = cv2.imread(str(FIXTURE.parent / 'source-yorktown-ii.png'), cv2.IMREAD_COLOR)
        self.assertIsNotNone(crop)
        self.assertEqual(crop.shape[:2], (26, 156))
        image = cv2.cvtColor(cv2.imread(str(FIXTURE), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        image[464:490, 248:404] = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=image)
        self.assertEqual(source._read_card_name(248), '约克城II')

    def test_anonymous_decorated_vanguard_crop_requires_independent_catalog_votes(self):
        crop = cv2.imread(str(DECORATED_VANGUARD_FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(crop)
        self.assertEqual(crop.shape[:2], (26, 156))
        image = cv2.cvtColor(cv2.imread(str(FIXTURE), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        image[464:490, 248:404] = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=image)
        self.assertEqual(source._read_card_name(248), '前卫')

    def test_decorated_vanguard_fallback_rejects_conflicting_center_votes(self):
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype='uint8'))
        with patch.object(EventFleetNameOcr, 'ocr', return_value=['一前卫', '一前卫', '|一前卫']), \
                patch.object(Ocr, 'ocr', return_value=['前卫', '别名', '未知']):
            self.assertEqual(source._read_card_name(248), '')

    def test_dock_yorktown_ii_real_card_requires_confirmed_suffix(self):
        image = cv2.cvtColor(cv2.imread(str(DOCK_FIXTURE), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        card = dock_cards(image)[1]
        preparation = object.__new__(EventFleetPreparation)
        preparation.device = SimpleNamespace(image=image)
        self.assertEqual(preparation._read_dock_roman_name(card, '约克城'), '约克城II')

        with patch.object(EventFleetNameOcr, 'ocr', return_value=['II', 'I', 'I']):
            self.assertIsNone(preparation._read_dock_roman_name(card, '约克城'))

    def test_dock_base_yorktown_target_does_not_trigger_roman_gate(self):
        preparation = object.__new__(EventFleetPreparation)
        card = SimpleNamespace(area=(0, 0, 138, 204))
        votes = Counter({'约克城': 2})
        with patch.object(preparation, '_read_dock_roman_name') as read_roman:
            self.assertEqual(preparation._resolve_dock_target_name(
                card, votes, {'name': '约克城'}), '约克城')
            read_roman.assert_not_called()

    def test_dock_truncated_goetz_title_does_not_match_full_source_name(self):
        image = cv2.cvtColor(cv2.imread(str(DOCK_FIXTURE), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        cards = dock_cards(image)
        card = cards[5]
        preparation = object.__new__(EventFleetPreparation)
        preparation.device = SimpleNamespace(image=image)
        votes_by_card = [Counter() for _ in cards]
        for top in (167, 168, 169):
            for inset in (15, 5, 0):
                areas = [(candidate.area[0] + inset, candidate.area[1] + top,
                          candidate.area[2] - inset, candidate.area[1] + top + 19)
                         for candidate in cards]
                for cls in (Ocr, EventFleetNameOcr):
                    names = cls(areas, lang='cnocr', name='DockTruncatedTitle').ocr(image)
                    for votes, name in zip(votes_by_card, names):
                        normalized = normalize_ship_name(name)
                        if normalized:
                            votes[normalized] += 1
        votes = votes_by_card[5]
        level = LevelOcr([(candidate.area[0] + 77, candidate.area[1] + 5,
                           candidate.area[2], candidate.area[1] + 27)
                          for candidate in cards], name='DockTruncatedTitleLevel').ocr(image)[5]
        self.assertEqual(level, 125)
        self.assertNotIn('葛兹冯伯利欣根', votes)
        self.assertTrue(preparation._is_truncated_name_shortlist(
            votes, level, {'name': '葛兹冯伯利欣根', 'level': level}))
        self.assertEqual(preparation._resolve_dock_target_name(
            card, votes, {'name': '葛兹冯伯利欣根'}), '')

    def test_truncated_name_shortlist_requires_strict_prefix_and_exact_level(self):
        prep = object.__new__(EventFleetPreparation)
        target = {'name': '葛兹冯伯利欣根', 'level': 125}
        self.assertTrue(prep._is_truncated_name_shortlist(Counter({'葛兹冯伯利': 2}), 125, target))
        self.assertFalse(prep._resolve_dock_target_name(
            SimpleNamespace(area=(0, 0, 138, 204)), Counter({'葛兹冯伯利': 2}), target))
        self.assertFalse(prep._is_truncated_name_shortlist(Counter({'葛兹冯伯利': 2}), 124, target))
        self.assertFalse(prep._is_truncated_name_shortlist(Counter({'葛兹冯': 2}), 125, target))
        self.assertFalse(prep._is_truncated_name_shortlist(Counter({'葛兹冯伯利': 1}), 125, target))
        self.assertFalse(prep._is_truncated_name_shortlist(Counter({'葛兹冯伯利欣根': 2}), 125, target))

    def test_truncated_name_detail_checks_are_bounded_and_exact(self):
        prep = object.__new__(EventFleetPreparation)
        target = {'name': '葛兹冯伯利欣根', 'level': 125}
        self.assertTrue(prep._detail_identity_matches(target.copy(), target))
        self.assertFalse(prep._detail_identity_matches({'name': '另一艘船', 'level': 125}, target))
        self.assertFalse(prep._detail_identity_matches({'name': target['name'], 'level': 124}, target))
        prep._check_dock_detail_budget(2, 2)
        with self.assertRaises(RequestHumanTakeover):
            prep._check_dock_detail_budget(3, 0)
        with self.assertRaises(RequestHumanTakeover):
            prep._check_dock_detail_budget(1, 4)
        with self.assertRaises(RequestHumanTakeover):
            prep._ensure_unique_detail_match([(None, target), (None, target)], target)

    def test_shared_detail_identity_reader_uses_real_full_title_fixture(self):
        image = cv2.imread(str(DETAIL_FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        prep = object.__new__(EventFleetPreparation)
        prep.device = SimpleNamespace(image=cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        self.assertEqual(prep._read_detail_identity_frame(), {'name': '关岛', 'level': 125})

    def test_truncated_name_probe_requires_unselected_dock_and_returns_without_selecting(self):
        prep = object.__new__(EventFleetPreparation)
        card = SimpleNamespace(area=(0, 0, 138, 204))
        image = np.zeros((720, 1280, 3), dtype='uint8')
        prep.device = SimpleNamespace(image=image, screenshot=Mock(), long_click=Mock(),
                                      click=Mock(), sleep=Mock())
        prep.appear = Mock(return_value=True)
        prep._dock_is_unselected = Mock(return_value=True)
        prep._read_open_detail_identity = Mock(return_value={'name': '其他舰船', 'level': 125})
        prep._dock_page_signature = Mock(return_value='same-page')
        with patch('module.event.fleet_preparation.dock_cards', return_value=[card]):
            identity = prep._inspect_dock_shortlist_card(0, card, 'same-page')
        self.assertEqual(identity, {'name': '其他舰船', 'level': 125})
        prep.device.long_click.assert_called_once_with(card, duration=(1.5, 1.7))
        self.assertEqual(prep.device.click.call_count, 1)
        self.assertIs(prep.device.click.call_args[0][0], __import__(
            'module.ui.assets', fromlist=['BACK_ARROW']).BACK_ARROW)

    def test_truncated_name_probe_refuses_non_dock_or_selected_state(self):
        prep = object.__new__(EventFleetPreparation)
        card = SimpleNamespace(area=(0, 0, 138, 204))
        image = np.zeros((720, 1280, 3), dtype='uint8')
        prep.device = SimpleNamespace(image=image, screenshot=Mock(), long_click=Mock(),
                                      click=Mock(), sleep=Mock())
        prep._dock_is_unselected = Mock(return_value=False)
        with self.assertRaises(RequestHumanTakeover):
            prep._inspect_dock_shortlist_card(0, card, 'same-page')
        prep.device.long_click.assert_not_called()
        prep.device.click.assert_not_called()

    def test_truncated_name_probe_takes_over_if_dock_does_not_return_unselected(self):
        prep = object.__new__(EventFleetPreparation)
        card = SimpleNamespace(area=(0, 0, 138, 204))
        image = np.zeros((720, 1280, 3), dtype='uint8')
        prep.device = SimpleNamespace(image=image, screenshot=Mock(), long_click=Mock(),
                                      click=Mock(), sleep=Mock())
        prep.appear = Mock(return_value=True)
        prep._dock_is_unselected = Mock(side_effect=[True] + [False] * 40)
        prep._read_open_detail_identity = Mock(return_value={'name': '目标', 'level': 125})
        prep._dock_page_signature = Mock(return_value='same-page')
        with patch('module.event.fleet_preparation.dock_cards', return_value=[card]):
            with self.assertRaises(RequestHumanTakeover):
                prep._inspect_dock_shortlist_card(0, card, 'same-page')
        prep.device.long_click.assert_called_once()
        self.assertEqual(prep.device.click.call_count, 1)  # back only; never selects a candidate

    def test_truncated_name_probe_does_not_click_through_unknown_arrival(self):
        prep = object.__new__(EventFleetPreparation)
        card = SimpleNamespace(area=(0, 0, 138, 204))
        image = np.zeros((720, 1280, 3), dtype='uint8')
        prep.device = SimpleNamespace(image=image, screenshot=Mock(), long_click=Mock(),
                                      click=Mock(), sleep=Mock())
        prep._dock_is_unselected = Mock(return_value=True)
        prep.appear = Mock(return_value=False)
        prep._dock_page_signature = Mock(return_value='same-page')
        with patch('module.event.fleet_preparation.dock_cards', return_value=[card]):
            with self.assertRaises(RequestHumanTakeover):
                prep._inspect_dock_shortlist_card(0, card, 'same-page')
        prep.device.long_click.assert_called_once()
        prep.device.click.assert_not_called()

    @unittest.skipUnless(PRIVATE_SOURCE_FIXTURE.exists(), 'private source frame unavailable')
    def test_private_source_frame_preserves_custom_names_and_long_catalog_names(self):
        image = cv2.imread(str(PRIVATE_SOURCE_FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        self.assertEqual(source._read_cards(), (
            ['白菊', '约克城II', '葛兹冯伯利欣根', '金狮麻麻', '海伦娜改', '七省'],
            [125] * 6,
        ))

    @unittest.skipUnless(PRIVATE_SOURCE2_FIXTURE.exists(), 'private second source frame unavailable')
    def test_private_second_source_frame_ignores_verified_left_frame_ornament(self):
        image = cv2.imread(str(PRIVATE_SOURCE2_FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        names, levels = source._read_cards()
        self.assertEqual(names, ['奇尔沙治', '前卫', '英仙座', '马赛曲', '四万十', '七省'])
        self.assertEqual(levels, [125, 120, 125, 120, 120, 125])

    def test_unconfirmed_roman_suffix_never_degrades_to_base_name(self):
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype='uint8'))
        with patch.object(EventFleetNameOcr, 'ocr', side_effect=(
                ['约克城', '约克城', '约克城'], ['II', 'I', 'I'])), \
                patch.object(Ocr, 'ocr', return_value=['约克城', '约克城', '约克城']):
            self.assertEqual(source._read_card_name(248), '')

    def test_real_source_fixture_reads_selected_fleet_five_from_bottom_label(self):
        image = cv2.imread(str(FIXTURE), cv2.IMREAD_COLOR)
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        source = object.__new__(EventFleetSource)
        source.config = SimpleNamespace(SERVER='cn')
        source.device = SimpleNamespace(image=image)

        self.assertEqual(source._read_selected_fleet(), 5)

    def test_anonymous_upper_fleet_prefix_asset_matches_its_native_crop(self):
        from module.ui.page import page_fleet

        self.assertEqual(FLEET_NUMBER_FALLBACK_AREA, (955, 118, 986, 165))
        image = np.zeros((720, 1280, 3), dtype='uint8')
        for button in (page_fleet.check_button, FLEET_HEADER_PREFIX):
            button.ensure_template()
            x1, y1, x2, y2 = button.area
            image[y1:y2, x1:x2] = button.image

        self.assertTrue(FLEET_HEADER_PREFIX.match(image, offset=0, similarity=0.9))
        image[FLEET_HEADER_PREFIX_AREA[1]:FLEET_HEADER_PREFIX_AREA[3],
              FLEET_HEADER_PREFIX_AREA[0]:FLEET_HEADER_PREFIX_AREA[2]] = 0
        self.assertFalse(FLEET_HEADER_PREFIX.match(image, offset=0, similarity=0.9))

    def test_public_header_fixture_reads_selected_fleet_with_real_ocr_and_page_gate(self):
        from module.ui.page import page_fleet
        from module.ui.ui import UI

        header = cv2.imread(str(FIXTURE.parent / 'selected-fleet-header.png'), cv2.IMREAD_COLOR)
        self.assertIsNotNone(header)
        self.assertEqual(header.shape[:2], (47, 91))
        header = cv2.cvtColor(header, cv2.COLOR_BGR2RGB)

        image = np.zeros((720, 1280, 3), dtype='uint8')
        page_fleet.check_button.ensure_template()
        x1, y1, x2, y2 = page_fleet.check_button.area
        image[y1:y2, x1:x2] = page_fleet.check_button.image
        image[118:165, 895:986] = header

        source = object.__new__(EventFleetSource)
        source.config = SimpleNamespace(SERVER='cn')

        class Device:
            def __init__(self):
                self.image = image
                self.screenshots = 0

            def screenshot(self):
                self.screenshots += 1
                self.image = image.copy()

        source.device = Device()
        source.appear = lambda button, **kwargs: button.match(
            source.device.image, offset=kwargs.get('offset', 30))
        source.ui_page_appear = lambda page: UI.ui_page_appear(source, page)

        old_server = server.server
        server.server = 'cn'
        try:
            self.assertEqual(source._read_selected_fleet(), 1)
        finally:
            server.server = old_server
        self.assertEqual(source.device.screenshots, 2)

    @unittest.skipUnless(CURRENT_FLEET_FIXTURE.exists(), 'private fleet frame unavailable')
    def test_private_fleet_frame_uses_two_fresh_verified_upper_reads(self):
        image = cv2.imread(str(CURRENT_FLEET_FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        source = object.__new__(EventFleetSource)
        source.config = SimpleNamespace(SERVER='cn')

        class Device:
            def __init__(self):
                self.image = image
                self.screenshots = 0

            def screenshot(self):
                self.screenshots += 1
                self.image = image.copy()

        source.device = Device()
        source.appear = lambda button, **kwargs: button.match(
            source.device.image, offset=kwargs.get('offset', 30))

        from module.ui.ui import UI
        source.ui_page_appear = lambda page: UI.ui_page_appear(source, page)
        old_server = server.server
        server.server = 'cn'
        try:
            self.assertEqual(source._read_selected_fleet(), 1)
        finally:
            server.server = old_server
        self.assertEqual(source.device.screenshots, 2)

    def test_upper_fallback_rejects_missing_prefix_non_cn_bad_digits_and_conflicts(self):
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype='uint8'),
                                        screenshot=Mock())
        source.ui_page_appear = Mock(return_value=True)
        old_server = server.server
        try:
            server.server = 'en'
            with patch.object(FLEET_HEADER_PREFIX, 'match') as header_match:
                self.assertIsNone(source._read_selected_fleet_fallback())
                header_match.assert_not_called()

            server.server = 'cn'
            source.ui_page_appear.return_value = False
            with patch.object(FLEET_HEADER_PREFIX, 'match') as header_match, \
                    patch.object(FleetIndexOcr, 'ocr') as digit_ocr:
                self.assertIsNone(source._read_selected_fleet_fallback())
                header_match.assert_not_called()
                digit_ocr.assert_not_called()

            source.ui_page_appear.return_value = True
            with patch.object(FLEET_HEADER_PREFIX, 'match', return_value=False), \
                    patch.object(FleetIndexOcr, 'ocr') as digit_ocr:
                self.assertIsNone(source._read_selected_fleet_fallback())
                digit_ocr.assert_not_called()

            with patch.object(FLEET_HEADER_PREFIX, 'match', return_value=True):
                for readings in (('7', '7'), ('12', '12'), ('1', '2'), ('', '')):
                    with patch.object(FleetIndexOcr, 'ocr', side_effect=readings):
                        self.assertIsNone(source._read_selected_fleet_fallback())
        finally:
            server.server = old_server

    def test_real_fixture_ocr_reads_pink_first_name_and_levels(self):
        image = cv2.imread(str(PINK_NAME_FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        source = object.__new__(EventFleetSource)
        source.device = SimpleNamespace(image=cv2.cvtColor(image, cv2.COLOR_BGR2RGB))

        self.assertEqual(source._read_cards(), (
            ['新泽西', '苏维埃同盟', '阿尔萨斯', '莫斯科', '岛风', '关岛'],
            [125, 125, 125, 125, 120, 125],
        ))

    def test_dock_name_calibration_reads_first_three_source_ships(self):
        image = cv2.imread(str(DOCK_FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        cards = dock_cards(image)
        self.assertEqual(len(cards), 14)

        # card_geometry returns two rows of seven cards. The source ships in
        # this calibration screen are cards 1, 5, and 9 in slot order.
        for index, expected in zip((0, 4, 8), ('新泽西', '武藏', '苏维埃同盟')):
            votes = []
            card = cards[index].area
            for offset in (167, 168, 169):
                area = (card[0] + 15, card[1] + offset,
                        card[2] - 15, card[1] + offset + 19)
                for ocr_class in (Ocr, EventFleetNameOcr):
                    value = ocr_class([area], lang='cnocr',
                                      name='EventDockCalibration').ocr(image)
                    votes.append(normalize_ship_name(value))
            counts = Counter(votes)
            winner, winner_count = counts.most_common(1)[0]
            self.assertEqual(winner, expected)
            self.assertGreaterEqual(winner_count, 2)
            self.assertTrue(len(counts) == 1 or
                            winner_count > counts.most_common(2)[1][1])

    def test_detail_name_vote_has_unique_two_vote_minimum(self):
        image = cv2.imread(str(DETAIL_FIXTURE), cv2.IMREAD_COLOR)
        self.assertIsNotNone(image)
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        areas = (
            (210, 88, 400, 115),
            (210, 90, 425, 115),
            (240, 90, 400, 115),
        )
        votes = []
        for area in areas:
            for ocr_class in (Ocr, EventFleetNameOcr):
                value = ocr_class([area], lang='cnocr',
                                  name='EventDetailCalibration').ocr(image)
                votes.append(normalize_ship_name(value))
        counts = Counter(votes)
        winner, winner_count = counts.most_common(1)[0]
        self.assertEqual(winner, '关岛')
        self.assertGreaterEqual(winner_count, 2)
        self.assertTrue(len(counts) == 1 or winner_count > counts.most_common(2)[1][1])


if __name__ == '__main__':
    unittest.main()
