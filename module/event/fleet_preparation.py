"""CN event hard-fleet preparation, grounded in the 2026-09 fleet/dock UI."""
import re
from collections import Counter
import cv2

from module.combat.level import LevelOcr
from module.awaken.assets import OCR_SHIP_LEVEL
from module.equipment.assets import EQUIPMENT_OPEN
from module.event.fleet_source import EventFleetNameOcr, normalize_ship_name
from module.exception import RequestHumanTakeover
from module.logger import logger
from module.map.assets import FLEET_PREPARATION
from module.ocr.ocr import Ocr, Digit
from module.os.training_ui import CATALOG, point_button
from module.retire.assets import DOCK_CHECK, DOCK_EMPTY, SHIP_CONFIRM
from module.retire.card_geometry import dock_cards
from module.retire.dock import Dock, DOCK_SCROLL, OCR_DOCK_SELECTED
from module.ui.assets import BACK_ARROW


EVENT_TASKS = {'Event', 'Event2', 'EventC', 'EventD', 'EventSp'}
SLOT_X = (391, 494, 597, 707, 810, 911)
SLOT_Y = (178, 292)
KNOWN_SHIP_NAMES = {normalize_ship_name(name) for name in CATALOG}
KNOWN_MAIN_SHIP_NAMES = {normalize_ship_name(name) for name, data in CATALOG.items()
                         if data.get('type') in (4, 5, 6, 7, 10, 12, 13)}
SHIP_TYPE_BY_NAME = {normalize_ship_name(name): data.get('type') for name, data in CATALOG.items()}
KNOWN_HEAVY_CRUISER_NAMES = {name for name, ship_type in SHIP_TYPE_BY_NAME.items() if ship_type == 3}


def event_fleet_stage(config):
    if not getattr(config, 'EventFleet_AutoPrepare', False) \
            or config.Scheduler_Command not in EVENT_TASKS \
            or not str(config.Campaign_Event).startswith('event_'):
        return None
    stage = str(config.Campaign_Name).lower()
    return stage if re.fullmatch(r'[cd][1-3]|sp', stage) else None


def c_roster_matches(current, source, *, require_heavy_cruiser=False):
    """Validate the C standby fleet and exact normal-source roster."""
    if len(current) != 12 or len(source) != 6:
        return False
    mains = [ship for ship in current[:3] if ship]
    fronts = [ship for ship in current[3:6] if ship]
    if len(mains) != 1:
        return False
    if require_heavy_cruiser:
        if len(fronts) != 2 or not current[3] or not current[4] or current[5] \
                or not is_auxiliary_destroyer(current[3]['name']) \
                or normalize_ship_name(current[4]['name']) not in KNOWN_HEAVY_CRUISER_NAMES:
            return False
    elif len(fronts) != 1 or not is_auxiliary_destroyer(fronts[0]['name']):
        return False
    return all(actual and actual['name'] == wanted['name'] and actual['level'] == wanted['level']
               for actual, wanted in zip(current[6:], source))


def is_auxiliary_destroyer(name):
    return re.sub(r'[.·]?改$', '', normalize_ship_name(name)) in {'唐斯', '卡辛'}


def c_standby_identity_eligible(actual, chosen, auxiliary, excluded, *, heavy_cruiser=False):
    """No specific name was requested: validate the actual full detail identity/role."""
    name = actual.get('name', '')
    if auxiliary:
        role_ok = is_auxiliary_destroyer(name)
    elif heavy_cruiser:
        role_ok = normalize_ship_name(name) in KNOWN_HEAVY_CRUISER_NAMES
    else:
        role_ok = normalize_ship_name(name) in KNOWN_MAIN_SHIP_NAMES
    return bool(role_ok and name not in excluded and actual.get('level') == chosen.get('level')
                and isinstance(actual.get('level'), int) and 1 <= actual['level'] <= 125)


class EventFleetPreparation(Dock):
    def __init__(self, main):
        super().__init__(main.config, main.device)
        self.main = main

    def _wait(self, predicate, description, attempts=35):
        for _ in range(attempts):
            self.device.screenshot()
            if predicate():
                return
            self.device.sleep(0.2)
        raise RequestHumanTakeover('Event fleet: timed out waiting for ' + description)

    def _at_preparation(self):
        return self.appear(FLEET_PREPARATION, offset=(20, 50))

    def _total_stats_satisfied(self):
        """Read the colored total-stat requirements above the CN start button.

        Anchor the crop to the detected start button. Yellow requirement text
        is satisfied and red text is not; missing color evidence fails closed.
        """
        if not self._at_preparation():
            raise RequestHumanTakeover('Event total-stat check is outside fleet preparation')
        image = self.device.image
        y = FLEET_PREPARATION.button[1]
        crop = image[y:y + 50, 120:484]
        if crop.shape[:2] != (50, 364):
            raise RequestHumanTakeover('Event total-stat requirement area is unreadable')
        red, green, blue = (crop[:, :, i].astype('int16') for i in range(3))
        red_mask = (red > 115) & (red > green * 1.5) & (red > blue * 1.35)
        yellow_mask = (red > 90) & (green > 90) & (blue < 110) & (green > blue * 1.25)
        red_count = int(red_mask.sum())
        yellow_count = int(yellow_mask.sum())
        if red_count >= 40:
            return False
        if yellow_count >= 40:
            return True
        raise RequestHumanTakeover('Event total-stat requirement color is unreadable')

    def _stable_total_stats_satisfied(self):
        previous = None
        for _ in range(3):
            self.device.screenshot()
            state = self._total_stats_satisfied()
            if state is previous:
                return state
            previous = state
        raise RequestHumanTakeover('Event total-stat requirement is unstable')

    @staticmethod
    def _slot(index):
        return point_button(SLOT_X[index % 6] + 40, SLOT_Y[index // 6] + 40,
                            f'EVENT_FLEET_SLOT_{index + 1}')

    def levels(self):
        areas = [(x + 20, y, x + 80, y + 23) for y in SLOT_Y for x in SLOT_X]
        return LevelOcr(areas, name='EventPreparedLevels').ocr(self.device.image)

    def empty_slots(self):
        template = cv2.imread('./assets/cn/event_fleet/empty_slot.png', 0)
        if template is None:
            raise RequestHumanTakeover('Event empty-slot template is missing')
        gray = cv2.cvtColor(self.device.image, cv2.COLOR_RGB2GRAY)
        return [cv2.matchTemplate(gray[y:y + 80, x:x + 80], template,
                                  cv2.TM_CCOEFF_NORMED).max() > 0.9
                for y in SLOT_Y for x in SLOT_X]

    def _stable_levels(self):
        previous = None
        for _ in range(35):
            self.device.screenshot()
            levels = self.levels()
            empty = self.empty_slots()
            valid = len(levels) == 12 and all((1 <= v <= 125 and not blank) or (v == 0 and blank)
                                             for v, blank in zip(levels, empty))
            if valid and levels == previous:
                return levels
            previous = levels if valid else None
            self.device.sleep(0.2)
        raise RequestHumanTakeover('Event fleet levels are unstable')

    def _read_roman_title(self):
        # The CN title can drop the Roman suffix when Chinese and Latin are
        # read together. These separate crops are verified on Yorktown II.
        prefixes = Ocr([(275, 88, 350, 120), (280, 90, 350, 117),
                        (285, 91, 352, 118)], lang='cnocr',
                       name='EventPreparedTitlePrefix').ocr(self.device.image)
        votes = Counter(normalize_ship_name(value) for value in prefixes)
        known = [prefix for prefix, count in votes.items()
                 if count >= 2 and prefix + 'II' in KNOWN_SHIP_NAMES]
        if not known:
            return None
        if len(known) != 1:
            return ''
        suffixes = Ocr([(345, 88, 378, 120), (345, 90, 380, 118),
                        (345, 93, 380, 115)], lang='azur_lane',
                       name='EventPreparedRomanSuffix').ocr(self.device.image)
        suffixes = [str(value).strip() for value in suffixes]
        if suffixes.count('II') >= 2:
            return known[0] + 'II'
        # A recognized II-name prefix with an unconfirmed suffix stays unknown.
        return ''

    def _read_slot(self, index):
        if not self._at_preparation():
            raise RequestHumanTakeover('Refusing ship inspection outside fleet preparation')
        for attempt in range(3):
            self.device.sleep(0.35)
            self.device.long_click(self._slot(index), duration=(1.5, 1.7))
            try:
                self._wait(lambda: self.appear(EQUIPMENT_OPEN, offset=(5, 5)), 'ship details', attempts=12)
                break
            except RequestHumanTakeover:
                if self.appear(DOCK_CHECK, offset=(20, 20)):
                    # A long press can be interpreted as opening selection.
                    # Cancel only a verified one-slot dock with nothing selected.
                    if OCR_DOCK_SELECTED.ocr(self.device.image) != (0, 1, 1):
                        raise
                    self.device.click(point_button(800, 670, 'EVENT_DETAIL_DOCK_CANCEL'))
                    self._wait(self._at_preparation, 'return from unintended ship selection')
                    logger.warning('Event ship detail press opened selection; returned to preparation')
                if attempt == 2 or not self._at_preparation():
                    raise
        result = self._read_open_detail_identity()
        self.device.click(BACK_ARROW)
        self._wait(self._at_preparation, 'return from ship details')
        if result is None:
            raise RequestHumanTakeover('Event fleet ship detail is unreadable')
        return result

    def _read_detail_identity_frame(self):
        areas = [(210, 88, 425, 120), (210, 90, 425, 115), (210, 89, 425, 114)]
        texts = Ocr(areas, lang='cnocr', name='EventPreparedName').ocr(self.device.image)
        texts += EventFleetNameOcr(areas, lang='cnocr', name='EventPreparedNameColor').ocr(self.device.image)
        votes = Counter(normalize_ship_name(t) for t in texts if normalize_ship_name(t))
        known = Counter({name: count for name, count in votes.items() if name in KNOWN_SHIP_NAMES})
        ranked = (known or votes).most_common()
        name = ranked[0][0] if ranked and ranked[0][1] >= 2 \
            and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]) else ''
        if not name or name not in KNOWN_SHIP_NAMES:
            roman_title = self._read_roman_title()
            if roman_title is not None:
                name = roman_title
        level = Digit(OCR_SHIP_LEVEL, letter=(255, 255, 255), threshold=128,
                      name='EventPreparedLevel').ocr(self.device.image)
        return {'name': name, 'level': level}

    def _read_open_detail_identity(self):
        """Read a stable full title/level while positively on ship details."""
        previous = None
        result = None
        for _ in range(8):
            self.device.screenshot()
            if not self.appear(EQUIPMENT_OPEN, offset=(5, 5)):
                raise RequestHumanTakeover('Event ship identity read left the verified detail page')
            current = self._read_detail_identity_frame()
            name, level = current['name'], current['level']
            if name and 1 <= level <= 125 and current == previous:
                result = current
                break
            previous = current
        return result

    def read_roster(self):
        levels = self._stable_levels()
        return [self._read_slot(i) if value else None for i, value in enumerate(levels)]

    def _find_ship(self, target, *, auxiliary=False, heavy_cruiser=False,
                   excluded=(), allow_provisional=False):
        if heavy_cruiser:
            stage = event_fleet_stage(self.config)
            if not (stage and stage.startswith('c')):
                raise RequestHumanTakeover('Event heavy-cruiser search is restricted to C stages')
        self.dock_favourite_set(False)
        self.dock_filter_set(index='dd' if auxiliary else
                             ('ca' if heavy_cruiser else ('main' if target is None else 'all')),
                             faction='eagle' if auxiliary else 'all')
        self.dock_sort_method_dsc_set(True)
        DOCK_SCROLL.set_top(main=self)
        previous = None
        for page in range(80):
            self.device.screenshot()
            if self.appear(DOCK_EMPTY, offset=(20, 20)):
                candidate = target['name'] if target else 'Downes/Cassin' if auxiliary else 'main ship'
                raise RequestHumanTakeover('Event fleet candidate not found: ' + candidate + ' (dock is empty)')
            cards = dock_cards(self.device.image)
            if not cards:
                raise RequestHumanTakeover('Event fleet dock card geometry is unreadable')
            page_signature = self._dock_page_signature(self.device.image, cards)
            votes = [Counter() for _ in cards]
            for top in (167, 168, 169):
                for inset in (15, 5, 0):
                    areas = [(b.area[0] + inset, b.area[1] + top,
                              b.area[2] - inset, b.area[1] + top + 19) for b in cards]
                    for cls in (Ocr, EventFleetNameOcr):
                        names = cls(areas, lang='cnocr', name='EventDockNames').ocr(self.device.image)
                        for vote, name in zip(votes, names):
                            normalized = normalize_ship_name(name)
                            if normalized:
                                vote[normalized] += 1
            levels = LevelOcr([(b.area[0] + 77, b.area[1] + 5, b.area[2], b.area[1] + 27)
                               for b in cards], name='EventDockLevels').ocr(self.device.image)
            names = []
            for card_index, vote in enumerate(votes):
                if target:
                    name = self._resolve_dock_target_name(cards[card_index], vote, target)
                elif auxiliary:
                    matches = [n for n in vote if is_auxiliary_destroyer(n)]
                    name = matches[0] if len(matches) == 1 else ''
                elif heavy_cruiser:
                    matches = [n for n in vote
                               if normalize_ship_name(n) in KNOWN_HEAVY_CRUISER_NAMES and n not in excluded]
                    name = matches[0] if len(matches) == 1 else ''
                else:
                    # A clipped base label must not select an excluded II
                    # source ship as the otherwise arbitrary standby main.
                    matches = [n for n in vote if n in KNOWN_SHIP_NAMES and n not in excluded
                               and n + 'II' not in excluded]
                    name = matches[0] if len(matches) == 1 else ''
                names.append(name)
            candidates = []
            for card, name, level in zip(cards, names, levels):
                if not name or name in excluded or not 1 <= level <= 125:
                    continue
                if target and (name != target['name'] or level != target['level']):
                    continue
                if auxiliary and not is_auxiliary_destroyer(name):
                    continue
                candidates.append((card, {'name': name, 'level': level}))
            if candidates:
                if target and len(candidates) != 1:
                    raise RequestHumanTakeover('Ambiguous duplicate event ship: ' + target['name'])
                return candidates[0][0], candidates[0][1], False

            if allow_provisional and target and len(target['name']) >= 6:
                prefix_candidates = []
                for index, (vote, level) in enumerate(zip(votes, levels)):
                    if self._is_truncated_name_shortlist(vote, level, target):
                        prefix_candidates.append((index, cards[index]))
                if len(prefix_candidates) > 1:
                    raise RequestHumanTakeover('Ambiguous truncated event fleet name: ' + target['name'])
                if prefix_candidates:
                    card_index, card = prefix_candidates[0]
                    self._verify_provisional_dock_candidate(card_index, card, page_signature)
                    return card, {'name': target['name'], 'level': target['level']}, True

            signature = tuple((tuple(sorted(vote)), level) for vote, level in zip(votes, levels))
            if DOCK_SCROLL.at_bottom(main=self) or signature == previous:
                break
            previous = signature
            self.device.click_record_clear()
            # The dock's minimum thumb height overstates a page in large docks.
            # Drag one card row in the content so no unseen row is skipped.
            self.device.drag((1068, 560), (1068, 335), point_random=(0, 0, 0, 0),
                             hold_duration=0.2, name='EVENT_DOCK_NEXT_ROW')
            self.device.sleep(0.5)
        raise RequestHumanTakeover('Event fleet candidate not found: ' +
                                   (target['name'] if target else 'Downes/Cassin' if auxiliary else 'main ship'))

    @staticmethod
    def _dock_page_signature(image, cards):
        signature = []
        for card in cards:
            x1, y1, x2, _ = card.area
            signature.append((card.area,
                              # The outer card frame animates even on the
                              # same dock page. Retain the actual central
                              # title band used by OCR, not that decoration.
                              image[y1 + 167:y1 + 186, x1 + 15:x2 - 15].tobytes(),
                              image[y1 + 5:y1 + 27, x1 + 77:x2].tobytes()))
        return tuple(signature)

    def _dock_is_unselected(self):
        return self.appear(DOCK_CHECK, offset=(20, 20)) \
            and OCR_DOCK_SELECTED.ocr(self.device.image) == (0, 1, 1)

    @staticmethod
    def _is_truncated_name_shortlist(votes, level, target):
        name = target['name']
        if len(name) < 6 or level != target['level']:
            return False
        return any(count >= 2 and len(prefix) >= 4 and prefix != name and name.startswith(prefix)
                   for prefix, count in votes.items())

    def _verify_provisional_dock_candidate(self, card_index, card, page_signature):
        self.device.screenshot()
        if not self._dock_is_unselected():
            raise RequestHumanTakeover('Event provisional candidate requires an unselected dock')
        current_cards = dock_cards(self.device.image)
        if not current_cards or self._dock_page_signature(self.device.image, current_cards) != page_signature:
            raise RequestHumanTakeover('Event dock changed before provisional candidate confirmation')
        if not 0 <= card_index < len(current_cards) or current_cards[card_index].area != card.area:
            raise RequestHumanTakeover('Event dock candidate moved before provisional confirmation')

    def _resolve_dock_target_name(self, card, votes, target):
        name = target['name']
        if not name.endswith('II'):
            # Preserve ordinary base-ship matching. Roman suffix checks are
            # only needed when the requested identity itself ends in II.
            return name if votes[name] >= 2 else ''
        prefix = name[:-2]
        # Avoid suffix OCR across unrelated cards in large docks.
        if not any(value.startswith(prefix) for value in votes):
            return ''
        return name if self._read_dock_roman_name(card, prefix) == name else ''

    def _read_dock_roman_name(self, card, expected_prefix):
        x1, y1, x2, _ = card.area
        width = x2 - x1
        # Calibrated against the real dock-calibration.png Yorktown II card.
        prefix_areas = [(x1 + int(width * left), y1 + 167,
                         x1 + int(width * right), y1 + 186)
                        for left, right in ((0.05, 0.65), (0.08, 0.68), (0.23, 0.65))]
        prefixes = Ocr(prefix_areas, lang='cnocr', name='EventDockRomanPrefix').ocr(self.device.image)
        if sum(normalize_ship_name(value) == expected_prefix for value in prefixes) < 2:
            return None
        suffix_areas = [(x1 + left, y1 + top, x1 + right, y1 + bottom)
                        for left, right, top, bottom in ((92, 122, 166, 182),
                                                          (90, 124, 166, 182),
                                                          (91, 123, 166, 184))]
        suffixes = EventFleetNameOcr(suffix_areas, lang='cnocr', name='EventDockRomanSuffix').ocr(self.device.image)
        if sum(str(value).strip() == 'II' for value in suffixes) >= 2:
            return expected_prefix + 'II'
        return None

    def _fill_slot(self, index, target=None, *, auxiliary=False, heavy_cruiser=False,
                   excluded=(), read_index=None,
                   allow_provisional=False):
        if allow_provisional:
            source = getattr(self.config, '_event_source_roster', ())
            allowed = event_fleet_stage(self.config)
            if not (allowed and allowed.startswith('c') and index >= 6 and target and not auxiliary
                    and any((ship.get('name'), ship.get('level')) ==
                            (target.get('name'), target.get('level')) for ship in source)):
                raise RequestHumanTakeover('Provisional event ship selection is restricted to C source slots')
        if heavy_cruiser:
            stage = event_fleet_stage(self.config)
            if not (stage and stage.startswith('c') and index == 4 and target is None
                    and not auxiliary and not allow_provisional):
                raise RequestHumanTakeover('Event heavy-cruiser standby is restricted to a C fleet-one slot four')
        if not self._at_preparation():
            raise RequestHumanTakeover('Refusing ship selection outside fleet preparation')
        for attempt in range(3):
            self.device.sleep(0.5)
            self.device.click(self._slot(index))
            try:
                self._wait(lambda: self.appear(DOCK_CHECK, offset=(20, 20)), 'ship selection', attempts=12)
                break
            except RequestHumanTakeover:
                if attempt == 2 or not self._at_preparation():
                    raise
        card, chosen, provisional = self._find_ship(
            target, auxiliary=auxiliary, heavy_cruiser=heavy_cruiser, excluded=excluded,
            allow_provisional=allow_provisional,
        )
        self.device.click(card)
        self._wait(lambda: OCR_DOCK_SELECTED.ocr(self.device.image)[0] == 1, 'one selected ship')
        # Event selection places Confirm left of the ordinary dock's button.
        self.device.click(point_button(1015, 670, 'EVENT_DOCK_CONFIRM'))
        self._wait(self._at_preparation, 'confirmed ship selection')
        actual = self._read_slot(index if read_index is None else read_index)
        stage = event_fleet_stage(self.config)
        if target is None and stage and stage.startswith('c'):
            if not c_standby_identity_eligible(actual, chosen, auxiliary, excluded,
                                               heavy_cruiser=heavy_cruiser):
                raise RequestHumanTakeover('Event C standby detail identity does not satisfy the requested role')
            return actual
        if provisional and actual != {'name': target['name'], 'level': target['level']}:
            raise RequestHumanTakeover(f'Provisional event source identity differs: expected {target}, got {actual}')
        if actual != chosen:
            raise RequestHumanTakeover(f'Event fleet selection differs: wanted {chosen}, got {actual}')
        return actual

    def _recommend(self, fleet):
        if not self._at_preparation() or not fleet.is_hard():
            raise RequestHumanTakeover('Event recommendation button is unavailable')
        self.device.click(fleet._advice)
        self.device.sleep(0.7)
        for _ in range(20):
            self.device.screenshot()
            if self.handle_popup_confirm('EVENT_FLEET_RECOMMEND'):
                continue
            if self._at_preparation():
                return
        raise RequestHumanTakeover('Event recommendation did not return to preparation')

    def _clear_fleet(self, fleet, row):
        # The old in_use() crop includes the colored hull requirement badge on
        # empty C slots, so it can keep clicking Clear after all ships are gone.
        if not any(self._stable_levels()[row * 6:row * 6 + 6]):
            return
        self.device.click(fleet._clear)
        empty_frames = 0
        for _ in range(35):
            self.device.sleep(0.2)
            self.device.screenshot()
            if self.handle_popup_confirm('EVENT_FLEET_CLEAR'):
                continue
            if not self._at_preparation():
                continue
            empty_frames = empty_frames + 1 if all(self.empty_slots()[row * 6:row * 6 + 6]) else 0
            if empty_frames >= 2:
                return
        raise RequestHumanTakeover('Event fleet clear was not confirmed')

    def run(self, fleet_1, fleet_2, submarine=None):
        stage = event_fleet_stage(self.config)
        if stage is None:
            return False
        if self.config.SERVER != 'cn' or self.device.image.shape[:2] != (720, 1280):
            raise RequestHumanTakeover('Event automatic fleet preparation supports CN 1280x720 only')
        if not fleet_1.is_hard() or not fleet_2.is_hard():
            raise RequestHumanTakeover('Event fleet preparation has no two hard-fleet recommendation buttons')
        if stage.startswith('c'):
            source = getattr(self.config, '_event_source_roster', None)
            if not source or len(source) != 6 or len({s['name'] for s in source}) != 6:
                raise RequestHumanTakeover('Event C requires six distinct verified source ships')
            from module.event.fleet_c_plan import (
                first_fleet_requires_heavy_cruiser, second_fleet_requires_battleship,
                c_source_for_battleship_slot,
            )
            require_heavy_cruiser = first_fleet_requires_heavy_cruiser(self)
            if second_fleet_requires_battleship(self):
                source = c_source_for_battleship_slot(source)
                logger.info('Event C: same source ships ordered for the observed battleship-only slot')
            current = self.read_roster()
            if not c_roster_matches(current, source, require_heavy_cruiser=require_heavy_cruiser):
                excluded = {s['name'] for s in source}
                mains = [s for s in current[:3] if s]
                fronts = [s for s in current[3:6] if s]
                if require_heavy_cruiser:
                    invalid_fronts = len(fronts) > 2 or \
                        (current[3] and not is_auxiliary_destroyer(current[3]['name'])) or \
                        (current[4] and normalize_ship_name(current[4]['name']) not in
                         KNOWN_HEAVY_CRUISER_NAMES) or current[5] is not None
                else:
                    invalid_fronts = len(fronts) > 1 or (fronts and not is_auxiliary_destroyer(fronts[0]['name']))
                if len(mains) > 1 or invalid_fronts or any(s['name'] in excluded for s in mains + fronts):
                    # Release any source ship from fleet 1 before filling fleet 2.
                    self._clear_fleet(fleet_1, 0)
                    current[:6] = [None] * 6
                    mains, fronts = [], []
                # Resume an interrupted fill without disturbing verified ships.
                # A differing occupied source slot requires rebuilding fleet 2.
                if any(actual and (actual['name'], actual['level']) != (wanted['name'], wanted['level'])
                       for actual, wanted in zip(current[6:], source)):
                    self._clear_fleet(fleet_2, 1)
                    current[6:] = [None] * 6
                for index, ship in enumerate(source, 6):
                    if current[index] is None:
                        self._fill_slot(index, ship, allow_provisional=True)
                if not mains:
                    self._fill_slot(0, excluded=excluded)
                # The first empty C vanguard slot can be restricted to cruisers.
                # Use the unrestricted last slot; the game packs the single DD
                # into the first occupied vanguard position after confirmation.
                has_auxiliary = any(is_auxiliary_destroyer(ship['name']) for ship in fronts)
                if not has_auxiliary:
                    self._fill_slot(5, auxiliary=True, excluded=excluded, read_index=3)
                if require_heavy_cruiser and (not current[4] or normalize_ship_name(
                        current[4]['name']) not in KNOWN_HEAVY_CRUISER_NAMES):
                    self._fill_slot(4, heavy_cruiser=True, excluded=excluded, read_index=4)
                if not c_roster_matches(self.read_roster(), source,
                                        require_heavy_cruiser=require_heavy_cruiser):
                    raise RequestHumanTakeover('Event C final roster does not match the plan')
            logger.info('Event C fleet verified: standby roles and source fleet match native requirements')
        else:
            levels = self._stable_levels()
            total_satisfied = self._stable_total_stats_satisfied()
            for index, fleet in enumerate((fleet_1, fleet_2)):
                if not all(levels[index * 6:index * 6 + 6]) or not fleet.is_hard_satisfied() \
                        or total_satisfied is False:
                    self._recommend(fleet)
            if not all(self._stable_levels()):
                raise RequestHumanTakeover('Event recommended fleets do not fill all 12 positions')
            if not self._stable_total_stats_satisfied():
                raise RequestHumanTakeover('Event total stats remain unsatisfied after fleet recommendations')
            logger.info(f'Event {stage.upper()} recommended fleet verified: 12 occupied positions')
        if stage.startswith('c') and not self._stable_total_stats_satisfied():
            raise RequestHumanTakeover('Event C source fleet does not satisfy total-stat requirements')
        fleet_1.raise_hard_not_satisfied()
        fleet_2.raise_hard_not_satisfied()
        # SP has its own submarine roster. Honor the profile's existing request
        # for submarine support, including when that event roster starts empty.
        if submarine is not None and self.config.Submarine_Fleet and submarine.allow() \
                and submarine.is_hard_satisfied() is False:
            self._recommend(submarine)
            submarine.raise_hard_not_satisfied()
        return True
