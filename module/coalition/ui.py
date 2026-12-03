import time

from module.base.timer import Timer
from module.base.button import Button
from module.coalition.assets import *
from module.combat.assets import BATTLE_PREPARATION
from module.combat.combat import Combat
from module.exception import CampaignNameError, RequestHumanTakeover, ScriptError
from module.logger import logger
from module.ui.assets import BACK_ARROW
from module.ui.page import page_coalition
from module.ui.switch import Switch
from module.coalition.truth_academy import (
    TruthAcademyReader, TruthHomeShortcutReader, TRUTH_EASY, TRUTH_PROCEED,
    TRUTH_CLOSE, TRUTH_MAIN_ENTRANCE, TRUTH_SP_TEAM_TABS,
)
from module.ui.page import page_coalition_truth

TRUTH_EVENT = 'coalition_20261124'
TRUTH_SELECT_SINGLE = Button(area=(964, 384, 1056, 407), color=(54, 68, 96),
                             button=(964, 384, 1056, 407), name='TRUTH_SELECT_SINGLE')


class NeoncitySwitch(Switch):
    def get(self, main):
        # check if having red text
        for data in self.state_list:
            if main.image_color_count(data['check_button'], color=(123, 41, 41), threshold=30, count=100):
                return data['state']

        return 'unknown'


class HorrorSwitch(Switch):
    def handle_additional(self, main):
        if main.handle_story_skip():
            return True
        return super().handle_additional(main)


class VeritasSwitch(Switch):
    def get(self, main):
        """
        Args:
            main (ModuleBase):

        Returns:
            str: state name or 'unknown'.
        """
        for data in self.state_list:
            if main.match_template_color(data['check_button'], offset=data['offset']):
                return data['state']

        return 'unknown'

    def set(self, state, main, skip_first_screenshot=True):
        if getattr(self, 'truth_strict_mode', False):
            return self._set_known_truth_mode(state, main)
        return super().set(state, main, skip_first_screenshot=skip_first_screenshot)

    def _set_known_truth_mode(self, state, main, observations=10):
        """Switch only from a known Veritas mode and fail on unknown frames."""
        if state not in ('story', 'battle'):
            raise RequestHumanTakeover('Truth Academy mode request is unverified')
        self.get_data(state)
        current = self.get(main=main)
        if current not in ('story', 'battle'):
            raise RequestHumanTakeover('Truth Academy current mode is unverified')
        if current == state:
            return False
        self.click(state, main=main)
        for _ in range(observations):
            main.device.sleep(0.2)
            main.device.screenshot()
            current = self.get(main=main)
            if current not in ('story', 'battle'):
                raise RequestHumanTakeover('Truth Academy mode transition is unverified')
            if current == state:
                return True
        raise RequestHumanTakeover('Truth Academy mode transition timed out')


class CoalitionUI(Combat):
    def ui_goto_coalition(self):
        if self.config.SERVER != 'cn' or self.config.Campaign_Event != TRUTH_EVENT:
            return super().ui_goto_coalition()

        if self.ui_page_appear(page_coalition_truth):
            logger.info('Already at Truth Academy main page')
            return False

        self.ui_goto_main()
        reader = TruthHomeShortcutReader()
        confirmed = 0
        for _ in range(4):
            self.device.screenshot()
            if reader.read(self.device.image):
                confirmed += 1
                if confirmed == 2:
                    break
            else:
                confirmed = 0
        if confirmed < 2:
            raise RequestHumanTakeover('Truth Academy home shortcut is missing or unverified')

        self.device.click(TRUTH_MAIN_ENTRANCE)
        for _ in range(20):
            self.device.screenshot()
            page = TruthAcademyReader().read(self.device.image)
            if page == 'main':
                logger.info('Page arrive: Truth Academy main')
                return True
            if page != 'unknown':
                raise RequestHumanTakeover('Truth Academy shortcut opened an unexpected page')
            self.device.sleep(0.5)
        raise RequestHumanTakeover('Truth Academy main page did not appear after shortcut entry')

    def in_coalition(self):
        # The same as raid
        if self.config.SERVER == 'cn' and self.config.Campaign_Event == TRUTH_EVENT:
            return TruthAcademyReader().read(self.device.image) == 'main'
        return self.ui_page_appear(page_coalition, offset=(20, 20))

    def in_coalition_20251120_difficulty_selection(self):
        return self.appear(DAL_DIFFICULTY_EXIT, offset=(20, 20))

    def coalition_ensure_mode(self, event, mode):
        """
        Args:
            event (str): Event name.
            mode (str): 'story' or 'battle'

        Pages:
            in: in_coalition
        """
        if event == TRUTH_EVENT and self.config.SERVER == 'cn':
            if mode not in ('story', 'battle'):
                raise RequestHumanTakeover('Truth Academy mode request is unverified')
            if not self.ui_page_appear(page_coalition, offset=(20, 20)):
                raise RequestHumanTakeover('Truth Academy mode/page is unverified')
            mode_switch = VeritasSwitch('CoalitionMode', is_selector=True, offset=(20, 20))
            mode_switch.add_state('story', VERITAS_MODE_STORY)
            mode_switch.add_state('battle', VERITAS_MODE_BATTLE)
            mode_switch.truth_strict_mode = True
            mode_switch.set(mode, main=self)
            return
        elif event == 'coalition_20230323':
            mode_switch = Switch('CoalitionMode', offset=(20, 20))
            # Note that switch button are reversed
            # but TW rerun event at 20260703 does not have button reversed
            if self.config.SERVER == 'tw':
                mode_switch.add_state('story', FROSTFALL_MODE_BATTLE)
                mode_switch.add_state('battle', FROSTFALL_MODE_STORY)
            else:
                mode_switch.add_state('story', FROSTFALL_MODE_STORY)
                mode_switch.add_state('battle', FROSTFALL_MODE_BATTLE)
        elif event == 'coalition_20240627':
            mode_switch = Switch('CoalitionMode', offset=(20, 20))
            mode_switch.add_state('story', ACADEMY_MODE_BATTLE)
            mode_switch.add_state('battle', ACADEMY_MODE_STORY)
        elif event == 'coalition_20250626':
            mode_switch = NeoncitySwitch('CoalitionMode', offset=(20, 20))
            mode_switch.add_state('story', NEONCITY_MODE_STORY)
            mode_switch.add_state('battle', NEONCITY_MODE_BATTLE)
        elif event == 'coalition_20251120':
            logger.info('Coalition event coalition_20251120 has no mode switch')
            return
        elif event == 'coalition_20260122':
            mode_switch = Switch('CoalitionMode', offset=(20, 20))
            mode_switch.add_state('story', FASHION_MODE_STORY)
            mode_switch.add_state('battle', FASHION_MODE_BATTLE)
        elif event == 'coalition_20260723':
            # HORROR mode has appear animation so enlarge search area
            mode_switch = HorrorSwitch('CoalitionMode', offset=(50, 20))
            mode_switch.add_state('story', HORROR_MODE_STORY)
            mode_switch.add_state('battle', HORROR_MODE_BATTLE)
        elif event == 'coalition_20261124':
            # VERITAS uses two separate mode buttons, click the target one to switch
            mode_switch = VeritasSwitch('CoalitionMode', is_selector=True, offset=(20, 20))
            mode_switch.add_state('story', VERITAS_MODE_STORY)
            mode_switch.add_state('battle', VERITAS_MODE_BATTLE)
        else:
            logger.error(f'MODE_SWITCH is not defined in event {event}')
            raise ScriptError

        if mode == 'story':
            mode_switch.set('story', main=self)
        elif mode == 'battle':
            mode_switch.set('battle', main=self)
        else:
            logger.warning(f'Unknown coalition campaign mode: {mode}')

    def coalition_set_fleet(self, event, mode):
        """
        Args:
            event (str): Event name.
            mode (str): 'single' or 'multi'

        Returns:
            bool: If clicked

        Pages:
            in: FLEET_PREPARATION
        """
        fleet_switch = Switch('FleetMode', is_selector=True, offset=0)  # No offset for color match
        if event == 'coalition_20230323':
            fleet_switch.add_state('single', FROSTFALL_SWITCH_SINGLE)
            fleet_switch.add_state('multi', FROSTFALL_SWITCH_MULTI)
        elif event == 'coalition_20240627':
            fleet_switch.add_state('single', ACADEMY_SWITCH_SINGLE)
            fleet_switch.add_state('multi', ACADEMY_SWITCH_MULTI)
        elif event == 'coalition_20250626':
            fleet_switch.add_state('single', NEONCITY_SWITCH_SINGLE)
            fleet_switch.add_state('multi', NEONCITY_SWITCH_MULTI)
        elif event == 'coalition_20251120':
            fleet_switch.add_state('single', DAL_SWITCH_SINGLE)
            fleet_switch.add_state('multi', DAL_SWITCH_MULTI)
        elif event == 'coalition_20260122':
            fleet_switch.add_state('single', FASHION_SWITCH_SINGLE)
            fleet_switch.add_state('multi', FASHION_SWITCH_MULTI)
        elif event == 'coalition_20260723':
            fleet_switch.add_state('single', HORROR_SWITCH_SINGLE)
            fleet_switch.add_state('multi', HORROR_SWITCH_MULTI)
        elif event == 'coalition_20261124':
            fleet_switch.add_state('single', VERITAS_SWITCH_SINGLE)
            fleet_switch.add_state('multi', VERITAS_SWITCH_MULTI)
        else:
            logger.error(f'FLEET_SWITCH is not defined in event {event}')
            raise ScriptError

        if fleet_switch.get(main=self) == mode:
            return False
        if mode == 'single':
            fleet_switch.set('single', main=self)
            return True
        elif mode == 'multi':
            fleet_switch.set('multi', main=self)
            return True
        else:
            logger.warning(f'Unknown coalition fleet mode: {mode}')
            return False

    @staticmethod
    def coalition_get_entrance(event, stage):
        """
        Args:
            event (str): Event name.
            stage (str): Stage name.

        Returns:
            Button: Entrance button
        """
        dic = {
            # FROSTFALL
            ('coalition_20230323', 'tc1'): FROSTFALL_TC1,
            ('coalition_20230323', 'tc2'): FROSTFALL_TC2,
            ('coalition_20230323', 'tc3'): FROSTFALL_TC3,
            ('coalition_20230323', 'sp'): FROSTFALL_SP,
            ('coalition_20230323', 'ex'): FROSTFALL_EX,
            # ACADEMY
            ('coalition_20240627', 'easy'): ACADEMY_EASY,
            ('coalition_20240627', 'normal'): ACADEMY_NORMAL,
            ('coalition_20240627', 'hard'): ACADEMY_HARD,
            ('coalition_20240627', 'sp'): ACADEMY_SP,
            ('coalition_20240627', 'ex'): ACADEMY_EX,
            # NEONCITY
            ('coalition_20250626', 'easy'): NEONCITY_EASY,
            ('coalition_20250626', 'normal'): NEONCITY_NORMAL,
            ('coalition_20250626', 'hard'): NEONCITY_HARD,
            ('coalition_20250626', 'sp'): NEONCITY_SP,
            ('coalition_20250626', 'ex'): NEONCITY_EX,
            # DAL
            ('coalition_20251120', 'area1-normal'): DAL_AREA1,
            ('coalition_20251120', 'area2-normal'): DAL_AREA2,
            ('coalition_20251120', 'area3-normal'): DAL_AREA3,
            ('coalition_20251120', 'area4-normal'): DAL_AREA4,
            ('coalition_20251120', 'area5-normal'): DAL_AREA5,
            ('coalition_20251120', 'area6-normal'): DAL_AREA6,
            ('coalition_20251120', 'area1-hard'): DAL_AREA1,
            ('coalition_20251120', 'area2-hard'): DAL_AREA2,
            ('coalition_20251120', 'area3-hard'): DAL_AREA3,
            ('coalition_20251120', 'area4-hard'): DAL_AREA4,
            ('coalition_20251120', 'area5-hard'): DAL_AREA5,
            ('coalition_20251120', 'area6-hard'): DAL_AREA6,
            # FASHION
            ('coalition_20260122', 'easy'): FASHION_EASY,
            ('coalition_20260122', 'normal'): FASHION_NORMAL,
            ('coalition_20260122', 'hard'): FASHION_HARD,
            ('coalition_20260122', 'sp'): FASHION_SP,
            ('coalition_20260122', 'ex'): FASHION_EX,
            # HORROR
            ('coalition_20260723', 'easy'): HORROR_EASY,
            ('coalition_20260723', 'normal'): HORROR_NORMAL,
            ('coalition_20260723', 'hard'): HORROR_HARD,
            ('coalition_20260723', 'sp'): HORROR_SP,
            ('coalition_20260723', 'ex'): HORROR_EX,
            # VERITAS
            ('coalition_20261124', 'easy'): VERITAS_EASY,
            ('coalition_20261124', 'normal'): VERITAS_NORMAL,
            ('coalition_20261124', 'hard'): VERITAS_HARD,
            ('coalition_20261124', 'sp'): VERITAS_SP,
            ('coalition_20261124', 'ex'): VERITAS_EX,
        }
        stage = stage.lower()
        try:
            return dic[(event, stage)]
        except KeyError as e:
            logger.error(e)
            raise CampaignNameError

    @staticmethod
    def coalition_20251120_get_entrance_difficulty(event, stage):
        """
        Args:
            event (str): Event name.
            stage (str): Stage name.

        Returns:
            Button: Entrance difficulty button
        """
        dic = {
            # DAL
            ('coalition_20251120', 'area1-normal'): DAL_NORMAL,
            ('coalition_20251120', 'area2-normal'): DAL_NORMAL,
            ('coalition_20251120', 'area3-normal'): DAL_NORMAL,
            ('coalition_20251120', 'area4-normal'): DAL_NORMAL,
            ('coalition_20251120', 'area5-normal'): DAL_NORMAL,
            ('coalition_20251120', 'area6-normal'): DAL_NORMAL,
            ('coalition_20251120', 'area1-hard'): DAL_HARD,
            ('coalition_20251120', 'area2-hard'): DAL_HARD,
            ('coalition_20251120', 'area3-hard'): DAL_HARD,
            ('coalition_20251120', 'area4-hard'): DAL_HARD,
            ('coalition_20251120', 'area5-hard'): DAL_HARD,
            ('coalition_20251120', 'area6-hard'): DAL_HARD,
        }
        stage = stage.lower()
        try:
            return dic[(event, stage)]
        except KeyError as e:
            logger.error(e)
            raise CampaignNameError

    @staticmethod
    def coalition_get_battles(event, stage):
        """
        Args:
            event (str): Event name.
            stage (str): Stage name.

        Returns:
            int: Number of battles
        """
        dic = {
            # FROSTFALL
            ('coalition_20230323', 'tc1'): 1,
            ('coalition_20230323', 'tc2'): 2,
            ('coalition_20230323', 'tc3'): 3,
            ('coalition_20230323', 'sp'): 1,
            ('coalition_20230323', 'ex'): 1,
            # ACADEMY
            ('coalition_20240627', 'easy'): 1,
            ('coalition_20240627', 'normal'): 2,
            ('coalition_20240627', 'hard'): 3,
            ('coalition_20240627', 'sp'): 4,
            ('coalition_20240627', 'ex'): 5,
            # NEONCITY
            ('coalition_20250626', 'easy'): 1,
            ('coalition_20250626', 'normal'): 2,
            ('coalition_20250626', 'hard'): 3,
            ('coalition_20250626', 'sp'): 4,
            ('coalition_20250626', 'ex'): 5,
            # DAL
            ('coalition_20251120', 'area1-normal'): 2,
            ('coalition_20251120', 'area2-normal'): 3,
            ('coalition_20251120', 'area3-normal'): 3,
            ('coalition_20251120', 'area4-normal'): 3,
            ('coalition_20251120', 'area5-normal'): 3,
            ('coalition_20251120', 'area6-normal'): 4,
            ('coalition_20251120', 'area1-hard'): 2,
            ('coalition_20251120', 'area2-hard'): 3,
            ('coalition_20251120', 'area3-hard'): 3,
            ('coalition_20251120', 'area4-hard'): 3,
            ('coalition_20251120', 'area5-hard'): 3,
            ('coalition_20251120', 'area6-hard'): 4,
            # FASHION
            ('coalition_20260122', 'easy'): 1,
            ('coalition_20260122', 'normal'): 2,
            ('coalition_20260122', 'hard'): 3,
            ('coalition_20260122', 'sp'): 4,
            ('coalition_20260122', 'ex'): 5,
            # HORROR
            ('coalition_20260723', 'easy'): 1,
            ('coalition_20260723', 'normal'): 2,
            ('coalition_20260723', 'hard'): 3,
            ('coalition_20260723', 'sp'): 4,
            ('coalition_20260723', 'ex'): 5,
            # VERITAS
            ('coalition_20261124', 'easy'): 1,
            ('coalition_20261124', 'normal'): 2,
            ('coalition_20261124', 'hard'): 3,
            ('coalition_20261124', 'sp'): 4,
            ('coalition_20261124', 'ex'): 5,
        }
        stage = stage.lower()
        try:
            return dic[(event, stage)]
        except KeyError as e:
            logger.error(e)
            raise CampaignNameError

    @staticmethod
    def coalition_get_fleet_preparation(event):
        """
        Args:
            event (str): Event name.

        Returns:
            Button:
        """
        if event == 'coalition_20230323':
            return FROSTFALL_FLEET_PREPARATION
        elif event == 'coalition_20240627':
            return ACEDEMY_FLEET_PREPARATION
        elif event == 'coalition_20250626':
            return NEONCITY_FLEET_PREPARATION
        elif event == 'coalition_20251120':
            return DAL_FLEET_PREPARATION
        elif event == 'coalition_20260122':
            # FASHION reuses NEONCITY, just (-12, -12) shifted
            return NEONCITY_FLEET_PREPARATION
        elif event == 'coalition_20260723':
            return HORROR_FLEET_PREPARATION
        elif event == 'coalition_20261124':
            return VERITAS_FLEET_PREPARATION
        else:
            logger.error(f'FLEET_PREPARATION is not defined in event {event}')
            raise ScriptError

    def handle_fleet_preparation(self, event, stage, mode):
        """
        Args:
            event (str): Event name.
            stage (str): Stage name.
            mode (str): 'single' or 'multi'

        Returns:
            bool: If clicked
        """
        stage = stage.lower()

        if event == TRUTH_EVENT and self.config.SERVER == 'cn':
            return self._truth_handle_fleet_preparation(stage, mode)

        if event == 'coalition_20230323':
            # No fleet switch in TC1
            if stage in ['tc1', 'sp']:
                return False
        if event in [
            'coalition_20240627',
            'coalition_20250626',
            'coalition_20260122',
            'coalition_20260723',
            'coalition_20261124',
        ]:
            # easy is single fleet, SP and EX must must multiple fleets
            if stage in ['easy', 'sp', 'ex']:
                return False

        clicked = self.coalition_set_fleet(event, mode)

        if self.appear(FLEET_NOT_PREPARED, offset=(20, 20)):
            logger.critical('FLEET_NOT_PREPARED')
            logger.critical('Please prepare you fleets before running coalition battles')
            raise RequestHumanTakeover
        if self.appear(EMPTY_FLAGSHIP, offset=(20, 20)):
            logger.critical('EMPTY_FLAGSHIP, Please prepare you fleets before running coalition battles')
            raise RequestHumanTakeover
        if self.appear(EMPTY_VANGUARD, offset=(20, 20)):
            logger.critical('EMPTY_VANGUARD, Please prepare you fleets before running coalition battles')
            raise RequestHumanTakeover

        return clicked

    def _truth_handle_fleet_preparation(self, stage, mode):
        """Validate current page and party; never auto-prepare the fleet."""
        if stage == 'sp':
            return self._truth_handle_sp_fleet_preparation(mode)
        if self.config.SERVER != 'cn' or stage not in ('easy', 'normal', 'hard') or mode != 'single':
            raise RequestHumanTakeover('Truth Academy stage/fleet mode is unverified')
        reader = TruthAcademyReader()

        def frame():
            self.device.screenshot()
            return self.device.image

        def read_mode(image):
            page = reader.read(image)
            expected = {
                'easy': 'simple_preparation',
                'normal': 'normal_preparation',
                'hard': 'hard_preparation',
            }[stage]
            if page != expected:
                return None
            return reader.read_fleet_mode(image)

        first, second = frame(), frame()
        first_mode, second_mode = read_mode(first), read_mode(second)
        if first_mode not in ('single', 'multi') or first_mode != second_mode:
            raise RequestHumanTakeover('Truth Academy preparation state is unknown or changing')

        changed = False
        if stage in ('normal', 'hard') and first_mode == 'multi':
            deadline = time.monotonic() + 8
            confirmed = False
            last_click = 0.0
            for _ in range(2):
                if time.monotonic() >= deadline:
                    break
                if last_click:
                    wait = max(0.0, 1.0 - (time.monotonic() - last_click))
                    if wait:
                        time.sleep(wait)
                if time.monotonic() >= deadline:
                    break
                self.device.click(TRUTH_SELECT_SINGLE)
                last_click = time.monotonic()
                changed = True
                after_a, after_b = frame(), frame()
                mode_a, mode_b = read_mode(after_a), read_mode(after_b)
                if mode_a not in ('single', 'multi') or mode_a != mode_b:
                    raise RequestHumanTakeover('Truth Academy fleet selector changed unexpectedly')
                if mode_a == 'single':
                    first, second = after_a, after_b
                    confirmed = True
                    break
            if not confirmed or time.monotonic() > deadline:
                raise RequestHumanTakeover('Truth Academy single fleet selection was not confirmed')
        elif first_mode != 'single':
            raise RequestHumanTakeover('Truth Academy multi fleet is unsupported')

        valid_levels = lambda levels: (
            levels is not None and len(levels) == 6 and
            all(type(level) is int and 0 <= level <= 125 for level in levels) and
            any(level > 0 for level in levels[:3]) and
            any(level > 0 for level in levels[3:])
        )
        levels_a = reader.read_fleet_levels(first)
        levels_b = reader.read_fleet_levels(second)
        if valid_levels(levels_a) and levels_a == levels_b:
            return changed

        previous = levels_b
        # OCR can sample the transition between an animation and its settled
        # party. Keep the page/mode gates strict and accept only two consecutive
        # complete, identical six-ship reads within four total observations.
        for _ in range(2):
            time.sleep(0.3)
            image = frame()
            if read_mode(image) != 'single':
                raise RequestHumanTakeover(
                    'Truth Academy preparation page or single-fleet mode changed during OCR retry')
            current = reader.read_fleet_levels(image)
            if valid_levels(previous) and valid_levels(current) and previous == current:
                return changed
            previous = current

        raise RequestHumanTakeover('Truth Academy party levels are unreadable or changing')

    def _truth_handle_sp_fleet_preparation(self, mode):
        """Verify all four existing SP parties without editing or starting them."""
        if self.config.SERVER != 'cn' or mode != 'multi':
            raise RequestHumanTakeover('Truth Academy SP stage/fleet mode is unverified')
        reader = TruthAcademyReader()

        def frame():
            self.device.screenshot()
            return self.device.image

        def active_team(image):
            if reader.read(image) != 'sp_preparation':
                return None
            return reader.read_sp_team_index(image)

        def valid_sp_party(levels):
            return (
                isinstance(levels, tuple) and len(levels) == 6 and
                all(type(level) is int and 0 <= level <= 125 for level in levels) and
                any(level > 0 for level in levels[:3]) and
                any(level > 0 for level in levels[3:])
            )

        first, second = frame(), frame()
        original_a, original_b = active_team(first), active_team(second)
        if original_a is None or original_a != original_b:
            raise RequestHumanTakeover('Truth Academy SP preparation tab is unknown or changing')
        original = original_a
        current_team = original
        changed = False

        for team in range(4):
            if team != current_team:
                # One native click per destination, then only observe for a
                # bounded acknowledgement. Never repeat an unacknowledged tap.
                self.device.click(TRUTH_SP_TEAM_TABS[team])
                changed = True
                self.device.sleep(0.2)
                acknowledged = False
                for _ in range(4):
                    image = frame()
                    observed = active_team(image)
                    if observed is None:
                        raise RequestHumanTakeover('Truth Academy SP team-tab acknowledgement is unknown')
                    if observed == team:
                        acknowledged = True
                        current_team = team
                        break
                if not acknowledged:
                    raise RequestHumanTakeover('Truth Academy SP team-tab change was not acknowledged')

            first_party, second_party = frame(), frame()
            if active_team(first_party) != team or active_team(second_party) != team:
                raise RequestHumanTakeover('Truth Academy SP party tab changed during validation')
            levels_a = reader.read_fleet_levels(first_party)
            levels_b = reader.read_fleet_levels(second_party)
            if valid_sp_party(levels_a) and levels_a == levels_b:
                continue

            # OCR can catch a transient animation frame. Retry only by reading
            # the already selected team; never click again or infer a level.
            previous = levels_b
            stable = False
            for _ in range(2):
                time.sleep(0.3)
                image = frame()
                if active_team(image) != team:
                    raise RequestHumanTakeover(
                        'Truth Academy SP party tab changed during OCR retry')
                current = reader.read_fleet_levels(image)
                if valid_sp_party(previous) and valid_sp_party(current) and previous == current:
                    stable = True
                    break
                previous = current
            if not stable:
                raise RequestHumanTakeover('Truth Academy SP party is empty, unreadable, or changing')

        if current_team != original:
            self.device.click(TRUTH_SP_TEAM_TABS[original])
            changed = True
            self.device.sleep(0.2)
            restored = False
            for _ in range(4):
                image = frame()
                observed = active_team(image)
                if observed is None:
                    raise RequestHumanTakeover('Truth Academy SP original-tab restoration is unknown')
                if observed == original:
                    restored = True
                    current_team = original
                    break
            if not restored:
                raise RequestHumanTakeover('Truth Academy SP original tab was not restored')

        return changed

    def _truth_academy_map_exit(self):
        """Bounded exit using only verified battle/preparation/main pages."""
        reader = TruthAcademyReader()
        deadline = time.monotonic() + 10
        prep_pages = ('simple_preparation', 'normal_preparation', 'hard_preparation', 'sp_preparation')
        first_frame = True
        last_click_at = None
        transition_until = None
        clicks = {'back_arrow': 0, 'truth_close': 0}

        def click_bounded(kind, button):
            nonlocal last_click_at, transition_until
            if clicks[kind] >= 3:
                raise RequestHumanTakeover('Truth Academy exit exceeded {} clicks'.format(kind))
            now = time.monotonic()
            if last_click_at is not None and now - last_click_at < 2:
                # The already-verified frame must not survive an interval wait.
                # Observe again in the outer loop before any subsequent click.
                self.device.sleep(min(0.25, 2 - (now - last_click_at)))
                return
            if time.monotonic() >= deadline:
                raise RequestHumanTakeover('Truth Academy exit exceeded 10 seconds')
            self.device.click(button)
            clicks[kind] += 1
            last_click_at = time.monotonic()
            transition_until = last_click_at + 3

        for _ in range(100):
            if time.monotonic() >= deadline:
                raise RequestHumanTakeover('Truth Academy exit exceeded 10 seconds')
            if first_frame:
                first_frame = False
            else:
                self.device.screenshot()

            page = reader.read(self.device.image)
            if page == 'main':
                self.device.screenshot()
                if reader.read(self.device.image) == 'main':
                    return True
                continue

            if self.appear(BATTLE_PREPARATION, offset=(20, 20)):
                self.device.screenshot()
                if self.appear(BATTLE_PREPARATION, offset=(20, 20)):
                    click_bounded('back_arrow', BACK_ARROW)
                continue

            if page in prep_pages:
                self.device.screenshot()
                if reader.read(self.device.image) == page:
                    click_bounded('truth_close', TRUTH_CLOSE)
                continue

            if transition_until is not None and time.monotonic() <= transition_until:
                # After our own verified click, wait briefly for the UI transition.
                # Unknown pages outside this narrow window still fail closed.
                self.device.sleep(0.25)
                continue
            raise RequestHumanTakeover('Truth Academy exit encountered an unknown page')

        raise RequestHumanTakeover('Truth Academy exit exceeded bounded retries')

    def coalition_map_exit(self, event):
        """
        Pages:
            in: BATTLE_PREPARATION, or coalition specific fleet_preparation
            out: in_coalition
        """
        if event == TRUTH_EVENT and self.config.SERVER == 'cn':
            self._truth_academy_map_exit()
            return

        logger.info('Coalition map exit')
        fleet_preparation = self.coalition_get_fleet_preparation(event)
        for _ in self.loop():
            if self.in_coalition():
                break
            if self.is_in_main():
                break

            if self.appear(BATTLE_PREPARATION, offset=(20, 20), interval=3):
                logger.info(f'{BATTLE_PREPARATION} -> {BACK_ARROW}')
                self.device.click(BACK_ARROW)
                continue
            if self.appear(fleet_preparation, offset=(20, 20), interval=3):
                logger.info(f'{fleet_preparation} -> {NEONCITY_PREPARATION_EXIT}')
                self.device.click(NEONCITY_PREPARATION_EXIT)
                continue
            if event == 'coalition_20251120':
                if self.appear_then_click(DAL_DIFFICULTY_EXIT, offset=(20, 20), interval=3):
                    logger.info(f'{DAL_DIFFICULTY_EXIT} -> {DAL_DIFFICULTY_EXIT}')
                    continue

    def enter_map(self, event, stage, mode):
        """
        Args:
            event (str): Event name such as 'coalition_20230323'
            stage (str): Stage name such as 'TC3'
            mode (str): 'single' or 'multi'

        Pages:
            in: in_coalition
            out: BATTLE_PREPARATION
        """
        button = self.coalition_get_entrance(event, stage)
        if event in ['coalition_20251120']:
            button_difficulty = self.coalition_20251120_get_entrance_difficulty(event, stage)
        else:
            button_difficulty = None
        fleet_preparation = self.coalition_get_fleet_preparation(event)
        campaign_timer = Timer(5)
        campaign_difficulty_timer = Timer(5)
        fleet_timer = Timer(5)
        campaign_click = 0
        campaign_difficulty_click = 0
        fleet_click = 0

        for _ in self.loop():
            # Check errors
            if campaign_click > 5:
                logger.critical(f"Failed to enter {button}, too many click on {button}")
                logger.critical("Possible reason #1: You haven't cleared previous stage to unlock the stage.")
                raise RequestHumanTakeover
            if campaign_difficulty_click > 5:
                logger.critical(f"Failed to enter {button_difficulty}, too many click on {button_difficulty}")
                logger.critical("Possible reason #1: The difficulty asset is not correct.")
                raise RequestHumanTakeover
            if fleet_click > 5:
                logger.critical(f"Failed to enter {button}, too many click on FLEET_PREPARATION")
                logger.critical("Possible reason #1: "
                                "Your fleets haven't satisfied the stat restrictions of this stage.")
                logger.critical("Possible reason #2: "
                                "This stage can only be farmed once a day, "
                                "but it's the second time that you are entering")
                raise RequestHumanTakeover

            # End
            if self.appear(BATTLE_PREPARATION, offset=(20, 20)):
                break

            if self.handle_guild_popup_cancel():
                continue

            # Enter campaign
            if campaign_timer.reached() and self.in_coalition():
                self.device.click(button)
                campaign_click += 1
                campaign_timer.reset()
                continue
            if event in ['coalition_20251120']:
                if campaign_difficulty_timer.reached() and self.in_coalition_20251120_difficulty_selection() and button_difficulty:
                    self.device.click(button_difficulty)
                    campaign_difficulty_click += 1
                    campaign_difficulty_timer.reset()
                    continue

            # Fleet preparation
            if fleet_timer.reached() and self.appear(fleet_preparation, offset=(20, 50)):
                self.handle_fleet_preparation(event, stage, mode)
                self.device.click(fleet_preparation)
                fleet_click += 1
                fleet_timer.reset()
                campaign_timer.reset()
                continue

            # Auto search continue
            if self.handle_auto_search_continue():
                campaign_timer.reset()
                continue

            # Retire
            if self.handle_retirement():
                continue

            # Emotion
            if self.handle_combat_low_emotion():
                continue

            # Urgent commission
            if self.handle_urgent_commission(drop=None):
                continue

            # Story skip
            if self.handle_story_skip():
                campaign_timer.reset()
                continue

            # Auto confirm
            if self.handle_combat_automation_confirm():
                continue

            # 2026.01.22 coalition FASHION adds popup to load fleet from previous fleet
            # coalition does not allow low emotion battle, so clicking any popup confirm should be safe
            if self.handle_popup_confirm('COALITION'):
                continue
