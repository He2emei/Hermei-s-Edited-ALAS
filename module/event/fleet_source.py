from __future__ import annotations

import re
from copy import deepcopy

from module.combat.level import LevelOcr
from module.exception import RequestHumanTakeover
from module.logger import logger
from module.ocr.ocr import Ocr
from module.base.button import Button
from module.retire.dock import Dock
import module.config.server as server
from module.ui.page import page_fleet
from module.os.training_ui import CATALOG


FLEET_SELECTOR_CLICK = (220, 622)
FLEET_SELECTOR_X = 245
FLEET_SELECTOR_FIRST_Y = 607
FLEET_SELECTOR_DELTA_Y = 54
# Retain the legacy lower-label reads before trying the verified header number.
FLEET_NUMBER_AREA = (145, 650, 355, 705)
FLEET_NUMBER_LEGACY_FALLBACK_AREA = (270, 650, 355, 705)
FLEET_NUMBER_FALLBACK_AREA = (955, 118, 986, 165)
FLEET_HEADER_PREFIX_AREA = (895, 126, 959, 158)
DETAILS_TOGGLE_CLICK = (950, 668)
FLEET_HEADER_PREFIX = Button(
    area=FLEET_HEADER_PREFIX_AREA,
    color=(0, 0, 0),
    button=FLEET_HEADER_PREFIX_AREA,
    file='./assets/cn/event_fleet/FLEET_HEADER_PREFIX.png',
)

CARD_X = (62, 248, 435, 686, 873, 1059)
CARD_WIDTH = 156
CARD_NAME_Y = (464, 490)
CARD_LEVEL_Y = (152, 178)
DROPDOWN_DIFF_AREA = (200, 300, 500, 630)


def point_button(x, y, name):
    return Button((x - 3, y - 3, x + 3, y + 3), (0, 0, 0),
                  (x - 3, y - 3, x + 3, y + 3), name=name)


class FleetIndexOcr(Ocr):
    """Read the yellow/grey selected-fleet label with max-RGB preprocessing."""

    def pre_process(self, image):
        return 255 - image.max(axis=2)


class EventFleetNameOcr(Ocr):
    """Read names whose white or pink text is over a card illustration."""

    def pre_process(self, image):
        return 255 - image.max(axis=2)


def normalize_ship_name(name: str) -> str:
    """Normalize presentation noise without changing the ship spelling."""
    name = re.sub(r'\s+', '', str(name or ''))
    name = name.translate(str.maketrans({'・': '·', '･': '·', '．': '·',
                                         '.': '·', '•': '·', '⋅': '·'}))
    # Presentation middle dots are optional in CN UI OCR. Remove them so
    # source, detail, and dock reads compare the same exact ship spelling.
    name = name.replace('·', '')
    # OCR can include card decoration at either edge. Keep Chinese, Latin,
    # and digits; do not perform identity matching or fuzzy correction.
    return re.sub(r'[^\u3400-\u9fffA-Za-z0-9]', '', name)


KNOWN_EVENT_SHIP_NAMES = {normalize_ship_name(name) for name in CATALOG}


class EventFleetSource(Dock):
    """Read the six ships in an event formation without changing fleet contents."""

    _READ_ATTEMPTS = 4
    _DETAILS_LOAD_WAIT = 0.4

    @staticmethod
    def _name_areas():
        # Preserve the historical ROI for callers; _read_card_name adds
        # independent full-width and 5px inset reads to avoid truncation.
        return [(x + 15, CARD_NAME_Y[0], x + CARD_WIDTH - 15, CARD_NAME_Y[1]) for x in CARD_X]

    def _read_card_name(self, x):
        y1, y2 = CARD_NAME_Y
        areas = [(x + inset, y1, x + CARD_WIDTH - inset, y2) for inset in (15, 5, 0)]
        values = EventFleetNameOcr(areas, lang='cnocr', name='EventFleetSourceNameVote').ocr(self.device.image)
        votes = {}
        for value in values:
            value = normalize_ship_name(value)
            if value:
                votes[value] = votes.get(value, 0) + 1

        # The left frame ornament is OCRed as the prefix "一" on this one
        # verified source card. Recover only when a separate center crop votes
        # for the exact catalog name; do not strip leading characters generally.
        if votes.get('一前卫', 0) >= 2:
            centers = Ocr([(x + 32, y1, x + 97, y2),
                           (x + 37, y1, x + 102, y2),
                           (x + 37, y1 + 1, x + 104, y2)], lang='cnocr',
                          name='EventFleetSourceDecoratedName').ocr(self.device.image)
            if '前卫' in KNOWN_EVENT_SHIP_NAMES and sum(
                    normalize_ship_name(value) == '前卫' for value in centers) >= 2:
                return '前卫'
            return ''

        # A recognized II-name prefix is never allowed to degrade to the base
        # name when its independent suffix cannot be confirmed.
        roman_prefixes = Ocr([(x + 32, y1, x + 97, y2),
                              (x + 37, y1, x + 102, y2),
                              (x + 30, y1, x + 99, y2)], lang='cnocr',
                             name='EventFleetSourceRomanPrefix').ocr(self.device.image)
        prefix_counts = {}
        for value in roman_prefixes:
            value = normalize_ship_name(value)
            if value:
                prefix_counts[value] = prefix_counts.get(value, 0) + 1
        prefixes = [prefix for prefix, count in prefix_counts.items()
                    if count >= 2 and prefix + 'II' in KNOWN_EVENT_SHIP_NAMES]
        if prefixes:
            if len(prefixes) != 1:
                return ''
            suffixes = EventFleetNameOcr([(x + 87, y1 + 8, x + 137, y2 - 4),
                                          (x + 92, y1 + 8, x + 142, y2 - 4),
                                          (x + 82, y1 + 8, x + 137, y2 - 4)],
                                         lang='cnocr', name='EventFleetSourceRomanSuffix').ocr(self.device.image)
            if sum(str(value).strip() == 'II' for value in suffixes) >= 2:
                return prefixes[0] + 'II'
            return ''

        ranked = sorted(votes.items(), key=lambda item: (-item[1], item[0]))
        if not ranked or ranked[0][1] < 2 or (len(ranked) > 1 and ranked[0][1] <= ranked[1][1]):
            return ''
        # A catalog prefix that is also a distinct II identity is ambiguous
        # unless the suffix reader positively established the full identity.
        if any(name.startswith(ranked[0][0]) and name != ranked[0][0]
               and name.endswith('II') for name in KNOWN_EVENT_SHIP_NAMES):
            return ''
        return ranked[0][0]

    @staticmethod
    def _level_areas():
        # Exclude the animated skin-frame corners beside LV digits (125 -> 1255).
        return [(x + 95, CARD_LEVEL_Y[0], x + 146, CARD_LEVEL_Y[1]) for x in CARD_X]

    def _read_selected_fleet(self):
        for area, alphabet in (
                (FLEET_NUMBER_AREA, '123456'),
                (FLEET_NUMBER_AREA, None),
                (FLEET_NUMBER_LEGACY_FALLBACK_AREA, '123456'),
                (FLEET_NUMBER_LEGACY_FALLBACK_AREA, None)):
            raw = FleetIndexOcr([area], lang='cnocr', alphabet=alphabet,
                                name='EventFleetSourceSelectedFleet').ocr(self.device.image)
            value = raw[0] if isinstance(raw, list) else raw
            matches = re.findall(r'[1-6]', str(value or ''))
            if len(matches) == 1:
                return int(matches[0])
        return self._read_selected_fleet_fallback()

    def _read_selected_fleet_fallback(self):
        """Use the upper number only on two fresh, positively verified CN fleet frames."""
        if server.server != 'cn':
            return None

        values = []
        for _ in range(2):
            self.device.screenshot()
            image = getattr(self.device, 'image', None)
            if image is None or image.shape != (720, 1280, 3):
                return None
            if not self.ui_page_appear(page_fleet) or not FLEET_HEADER_PREFIX.match(
                    image, offset=0, similarity=0.9):
                return None

            raw = FleetIndexOcr(
                [FLEET_NUMBER_FALLBACK_AREA], lang='azur_lane', alphabet='123456',
                name='EventFleetSourceUpperFleetIndex',
            ).ocr(image)
            value = raw[0] if isinstance(raw, list) and len(raw) == 1 else raw
            if not isinstance(value, str) or len(value) != 1 or value not in '123456':
                return None
            values.append(int(value))

        return values[0] if values[0] == values[1] else None

    @staticmethod
    def _fleet_choice_point(fleet_index):
        return (FLEET_SELECTOR_X,
                FLEET_SELECTOR_FIRST_Y - (fleet_index - 1) * FLEET_SELECTOR_DELTA_Y)

    @staticmethod
    def _dropdown_visible(before, after):
        if before is None or after is None or before.shape != after.shape:
            return False
        x1, y1, x2, y2 = DROPDOWN_DIFF_AREA
        difference = abs(after[y1:y2, x1:x2].astype('int16')
                         - before[y1:y2, x1:x2].astype('int16'))
        return float(difference.mean()) >= 2.0

    def _ensure_supported_screen(self):
        if server.server != 'cn':
            raise RequestHumanTakeover('Event fleet source requires the CN client')
        image = getattr(self.device, 'image', None)
        if image is None:
            self.device.screenshot()
            image = self.device.image
        if image.shape[:2] != (720, 1280):
            raise RequestHumanTakeover('Event fleet source requires a 1280x720 screen')

    def _select_fleet(self, fleet_index):
        if not isinstance(fleet_index, int) or not 1 <= fleet_index <= 6:
            raise ValueError('fleet_index must be an integer from 1 through 6')

        if self._read_selected_fleet() == fleet_index:
            return

        before = deepcopy(self.device.image)
        self.device.click(point_button(*FLEET_SELECTOR_CLICK, 'EVENT_FLEET_SELECTOR'))
        self.device.sleep(self._DETAILS_LOAD_WAIT)
        self.device.screenshot()
        if not self._dropdown_visible(before, self.device.image):
            raise RequestHumanTakeover('Unable to verify event fleet selector dropdown')

        self.device.click(point_button(*self._fleet_choice_point(fleet_index),
                                        f'EVENT_FLEET_CHOICE_{fleet_index}'))
        for attempt in range(self._READ_ATTEMPTS):
            if attempt:
                self.device.sleep(self._DETAILS_LOAD_WAIT)
                self.device.screenshot()
            if self._read_selected_fleet() == fleet_index:
                return

        raise RequestHumanTakeover(f'Unable to confirm event fleet {fleet_index}')

    def _read_cards(self):
        names = [self._read_card_name(x) for x in CARD_X]
        levels = LevelOcr(self._level_areas(), name='EventFleetSourceLevels').ocr(self.device.image)
        if len(names) != 6 or len(levels) != 6:
            return None
        if not all(names) or not all(isinstance(level, int) and 1 <= level <= 125 for level in levels):
            return None
        return names, levels

    def _read_consistent_cards(self):
        previous = None
        for attempt in range(self._READ_ATTEMPTS):
            if attempt:
                self.device.screenshot()
            current = self._read_cards()
            if current is None:
                # An unreadable frame (e.g. 125 misread as 1255) is not a
                # conflicting roster. Require matching complete valid reads.
                continue
            if current == previous:
                return current
            previous = current
        return None

    def read(self, fleet_index: int) -> list[dict]:
        """Read six formation cards in slot order: main fleet first, then vanguard."""
        self._ensure_supported_screen()
        self.ui_ensure(page_fleet)
        self._select_fleet(fleet_index)

        cards = self._read_consistent_cards()
        if cards is None:
            logger.info('Event fleet details are not visible, opening details')
            self.device.click(point_button(*DETAILS_TOGGLE_CLICK, 'EVENT_FLEET_DETAILS'))
            self.device.sleep(self._DETAILS_LOAD_WAIT)
            self.device.screenshot()
            cards = self._read_consistent_cards()
        if cards is None:
            raise RequestHumanTakeover('Unable to read six consistent event fleet cards')

        from module.event.fleet_c_plan import verified_source_battleships
        battleships = verified_source_battleships(self, cards)
        names, levels = cards
        return [
            {'name': name, 'level': level, 'side': 'main' if index < 3 else 'vanguard',
             '_event_ship_type': 'battleship' if index in battleships else None}
            for index, (name, level) in enumerate(zip(names, levels))
        ]
