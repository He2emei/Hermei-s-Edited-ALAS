import time

from module.base.button import Button
from module.base.decorator import run_once
from module.base.timer import Timer
from module.combat.assets import GET_ITEMS_1, GET_ITEMS_2, GET_SHIP
from module.combat.battle_result import handle_battle_result_screen, handle_combat_hud, handle_settlement_screen
from module.exception import (GameNotRunningError, GamePageUnknownError,
                              RequestHumanTakeover)
from module.exercise.assets import EXERCISE_PREPARATION
from module.handler.android_no_respond import handle_android_no_respond
from module.handler.assets import (AUTO_SEARCH_MENU_EXIT, BATTLE_PASS_NEW_SEASON, BATTLE_PASS_NOTICE, GAME_TIPS,
                                   LOGIN_ANNOUNCE, LOGIN_ANNOUNCE_2, LOGIN_CHECK, LOGIN_RETURN_SIGN,
                                   MAINTENANCE_ANNOUNCE, MONTHLY_PASS_NOTICE, POPUP_CANCEL)
from module.handler.info_handler import InfoHandler
from module.handler.os_search_reward import handle_os_search_reward, reset_os_search_reward
from module.logger import logger
from module.map.assets import (FLEET_PREPARATION, MAP_PREPARATION,
                               MAP_PREPARATION_HARD, MAP_PREPARATION_CANCEL, WITHDRAW)
from module.meowfficer.assets import MEOWFFICER_BUY
from module.ocr.ocr import Ocr
from module.os_handler.assets import (AUTO_SEARCH_REWARD, EXCHANGE_CHECK, RESET_FLEET_PREPARATION,
                                      RESET_TICKET_POPUP, STRATEGIC_SEARCH_POPUP_CHECK)
from module.raid.assets import *
from module.ui.assets import *
from module.ui.page import Page, page_academy, page_campaign, page_event, page_main, page_main_white, page_sp, \
    page_tactical, page_coalition_truth
from module.ui_white.assets import *


class UI(InfoHandler):
    ui_current: Page

    def ui_page_appear(self, page, offset=(30, 30), interval=0):
        """
        Args:
            page (Page):
            offset:
            interval:
        """
        if page is page_coalition_truth:
            if getattr(self.config, 'SERVER', None) != 'cn':
                return False
            from module.coalition.truth_academy import TruthAcademyReader
            return TruthAcademyReader().read(self.device.image) == 'main'
        if page == page_main:
            if self.appear(page_main_white.check_button, offset=offset, interval=interval):
                return True
            if self.appear(page_main.check_button, offset=(5, 5), interval=interval):
                return True
            return False
        # shitty EN localization changing font width of ACADEMY title,
        # check other buttons also
        if self.config.SERVER == 'en':
            if page == page_academy:
                if self.appear(ACADEMY_GOTO_MUNITIONS, offset=offset, interval=interval):
                    return True
            if page == page_tactical:
                if self.appear(TACTICAL_CHECK_2, offset=offset, interval=interval):
                    return True
        return self.appear(page.check_button, offset=offset, interval=interval)

    def is_in_main(self, offset=(30, 30), interval=0):
        return self.ui_page_appear(page_main, offset=offset, interval=interval)

    def ui_main_appear_then_click(self, page, offset=(30, 30), interval=3):
        """
        Args:
            page: Destination page
            offset:
            interval:

        Returns:
            bool: If clicked
        """
        if self.appear(page_main.check_button, offset=offset, interval=interval):
            button = page_main.links[page]
            self.device.click(button)
            return True
        if self.appear(page_main_white.check_button, offset=(5, 5), interval=interval):
            button = page_main_white.links[page]
            self.device.click(button)
            return True
        return False

    def ensure_button_execute(self, button, offset=0):
        if isinstance(button, Button) and self.appear(button, offset=offset):
            return True
        elif callable(button) and button():
            return True
        else:
            return False

    def ui_click(
            self,
            click_button,
            check_button,
            appear_button=None,
            additional=None,
            confirm_wait=1,
            offset=(30, 30),
            retry_wait=10,
            skip_first_screenshot=False,
    ):
        """
        Args:
            click_button (Button):
            check_button (Button, callable):
            appear_button (Button, callable):
            additional (callable):
            confirm_wait (int, float):
            offset (bool, int, tuple):
            retry_wait (int, float):
            skip_first_screenshot (bool):
        """
        logger.hr("UI click")
        if appear_button is None:
            appear_button = click_button

        click_timer = Timer(retry_wait, count=retry_wait // 0.5)
        confirm_wait = confirm_wait if additional is not None else 0
        confirm_timer = Timer(confirm_wait, count=confirm_wait // 0.5).start()
        while 1:
            if skip_first_screenshot:
                skip_first_screenshot = False
            else:
                self.device.screenshot()

            if self.ui_process_check_button(check_button, offset=offset):
                if confirm_timer.reached():
                    break
            else:
                confirm_timer.reset()

            if click_timer.reached():
                if (isinstance(appear_button, Button) and self.appear(appear_button, offset=offset)) or (
                        callable(appear_button) and appear_button()
                ):
                    self.device.click(click_button)
                    click_timer.reset()
                    continue

            if additional is not None:
                if additional():
                    continue

    def ui_process_check_button(self, check_button, offset=(30, 30)):
        """
        Args:
            check_button (Button, callable, list[Button], tuple[Button]):
            offset:

        Returns:
            bool:
        """
        if isinstance(check_button, Button):
            return self.appear(check_button, offset=offset)
        elif callable(check_button):
            return check_button()
        elif isinstance(check_button, (list, tuple)):
            for button in check_button:
                if self.appear(button, offset=offset):
                    return True
            return False
        else:
            return self.appear(check_button, offset=offset)

    def ui_get_current_page(self, skip_first_screenshot=True):
        """
        Args:
            skip_first_screenshot:

        Returns:
            Page:
        """
        logger.info("UI get current page")

        @run_once
        def app_check():
            if not self.device.app_is_running():
                raise GameNotRunningError("Game not running")

        @run_once
        def minicap_check():
            if self.config.Emulator_ControlMethod == "uiautomator2":
                self.device.uninstall_minicap()

        orientation_timer = Timer(5)
        strategic_popup_attempts = 0
        strategic_popup_timer = Timer(2)

        timeout = Timer(10, count=20).start()
        truth_prep_attempts = 0
        truth_prep_last_close = None
        while 1:
            if skip_first_screenshot:
                skip_first_screenshot = False
                if not self.device.has_cached_image:
                    self.device.screenshot()
            else:
                self.device.screenshot()

            # End
            if timeout.reached():
                break

            # Known pages
            for page in Page.iter_pages():
                if page.check_button is None:
                    continue
                if self.ui_page_appear(page=page):
                    logger.attr("UI", page.name)
                    self.ui_current = page
                    reset_os_search_reward(self)
                    return page

            # Unknown page but able to handle
            logger.info("Unknown ui page")
            # Truth Academy preparation screens have no Page check button. Only
            # dismiss one after two fresh, identical positive CN classifications.
            if getattr(self.config, 'SERVER', None) == 'cn':
                from module.coalition.truth_academy import TRUTH_CLOSE, TruthAcademyReader
                prep_pages = ('simple_preparation', 'normal_preparation',
                              'hard_preparation', 'sp_preparation')
                reader = TruthAcademyReader()
                first = reader.read(getattr(self.device, 'image', None))
                if first in prep_pages:
                    command = getattr(getattr(self.config, 'task', None), 'command', '')
                    if command == 'OpsiCrossMonth':
                        raise RequestHumanTakeover(
                            'Overdue OpsiCrossMonth cannot confirm the old Operation Siren '
                            'map while Truth Academy preparation is open; return to the old '
                            'map or use SkipPendingCatchUp only after confirming old-month work.'
                        )
                    if (reader.read(self.device.screenshot()) == first
                            and reader.read(self.device.screenshot()) == first):
                        if truth_prep_attempts >= 3:
                            raise RequestHumanTakeover(
                                'Truth Academy preparation remained open after three safe '
                                'close attempts; refusing to continue from an unknown page.'
                            )
                        now = time.monotonic()
                        if truth_prep_last_close is None or now - truth_prep_last_close >= 2:
                            self.device.click(TRUTH_CLOSE)
                            truth_prep_attempts += 1
                            truth_prep_last_close = now
                        continue
            # A worker can be stopped while the strategic-search settings
            # popup is open. Only dismiss it when both its native title and
            # native cancel button (template plus color) are present.
            if self.appear(STRATEGIC_SEARCH_POPUP_CHECK, offset=(20, 20)) \
                    and self.match_template_color(POPUP_CANCEL, offset=(20, 20)):
                if strategic_popup_timer.reached():
                    if strategic_popup_attempts >= 3:
                        command = getattr(getattr(self.config, 'task', None), 'command', '')
                        if command == 'OpsiCrossMonth':
                            raise RequestHumanTakeover(
                                'Overdue OpsiCrossMonth cannot confirm the old Operation Siren '
                                'map because the strategic-search settings popup persisted '
                                'after three cancel attempts; finish manual work and return '
                                'to its map before restarting, or use SkipPendingCatchUp only '
                                'after confirming the old-month work is complete or the old '
                                'world is unavailable.'
                            )
                        raise RequestHumanTakeover(
                            'Strategic-search settings popup persisted after three cancel '
                            'attempts; refusing to continue from an unknown page.'
                        )
                    self.device.click(POPUP_CANCEL)
                    strategic_popup_attempts += 1
                    strategic_popup_timer.reset()
                # Wait for another page poll to observe the click response.
                continue
            # The emulator's Android "application not responding" dialog is not a page either, and
            # it swallows every touch of the game while it is up, so every page check fails while
            # it is on the display.  Dismissing it lets the poll see the page the game is really
            # on instead of ending in GamePageUnknownError.
            if handle_android_no_respond(self):
                timeout.reset()
                continue
            # A battle that is still running is not a page either, and its HUD covers the
            # screen until it is left. It is there when a scheduler is restarted during a
            # combat - the guard does exactly that when it finds a stopped scheduler, so the
            # page poll must leave the battle instead of reporting the page.
            if handle_os_search_reward(self):
                timeout.reset()
                continue
            if handle_combat_hud(self):
                timeout.reset()
                continue
            # A battle result screen is not a page, but it covers the screen until it is
            # clicked away. It is left there when a scheduler restarts during a combat.
            if handle_battle_result_screen(self):
                timeout.reset()
                continue
            # The settlement screen that follows that result screen is not a page either, and a
            # scheduler that starts while it is on the display reports the page as unknown instead
            # of closing it: 7 of the 160 archived dumps that reached this branch carry it
            # (2025-12-10, 2026-01-10 x2, 2026-06-10, 2026-08-28, 2026-08-29, 2026-09-18).
            if handle_settlement_screen(self):
                timeout.reset()
                continue
            if self.appear_then_click(GOTO_MAIN, offset=(30, 30), interval=2):
                timeout.reset()
                continue
            if self.appear_then_click(GOTO_MAIN_WHITE, offset=(30, 30), interval=2):
                timeout.reset()
                continue
            if self.appear_then_click(RPG_HOME, offset=(30, 30), interval=2):
                timeout.reset()
                continue
            if self.ui_additional():
                timeout.reset()
                continue

            app_check()
            minicap_check()
            # continuously check rotation
            if orientation_timer.reached():
                self.device.get_orientation()
                orientation_timer.reset()

        # Unknown page, need manual switching
        logger.warning("Unknown ui page")
        logger.attr("EMULATOR__SCREENSHOT_METHOD", self.config.Emulator_ScreenshotMethod)
        logger.attr("EMULATOR__CONTROL_METHOD", self.config.Emulator_ControlMethod)
        logger.attr("SERVER", getattr(self.config, 'SERVER', None))
        logger.warning("Starting from current page is not supported")
        logger.warning(f"Supported page: {[str(page) for page in Page.iter_pages()]}")
        logger.warning('Supported page: Any page with a "HOME" button on the upper-right')
        logger.critical("Please switch to a supported page before starting Alas")
        raise GamePageUnknownError

    def ui_goto(self, destination, get_ship=True, offset=(30, 30), skip_first_screenshot=True):
        """
        Args:
            destination (Page):
            get_ship:
            offset:
            skip_first_screenshot:
        """
        # Create connection
        Page.init_connection(destination)
        self.interval_clear(list(Page.iter_check_buttons()))

        logger.hr(f"UI goto {destination}")
        island_page_detected = False
        while 1:
            GOTO_MAIN.clear_offset()
            if skip_first_screenshot:
                skip_first_screenshot = False
            else:
                self.device.screenshot()

            # Destination page
            if self.ui_page_appear(page=destination, offset=offset):
                logger.info(f'Page arrive: {destination}')
                self.ui_current = destination
                break

            # Other pages
            clicked = False
            for page in Page.iter_pages():
                if page.parent is None or page.check_button is None:
                    continue
                if self.appear(page.check_button, offset=offset, interval=5):
                    self.ui_current = page
                    island_page_detected = page.is_island() or page.parent.is_island()
                    logger.info(f'Page switch: {page} -> {page.parent}')
                    button = page.links[page.parent]
                    self.device.click(button)
                    self.ui_button_interval_reset(button)
                    clicked = True
                    break
            if clicked:
                continue

            # Additional
            if self.ui_additional(get_ship=get_ship and not island_page_detected):
                continue

        # Reset connection
        Page.clear_connection()

    def ui_ensure(self, destination, skip_first_screenshot=True):
        """
        Args:
            destination (Page):
            skip_first_screenshot:

        Returns:
            bool: If UI switched.
        """
        logger.hr("UI ensure")
        self.ui_get_current_page(skip_first_screenshot=skip_first_screenshot)
        if self.ui_current == destination:
            logger.info("Already at %s" % destination)
            return False
        else:
            logger.info("Goto %s" % destination)
            self.ui_goto(destination, skip_first_screenshot=True)
            return True

    def ui_goto_main(self):
        return self.ui_ensure(destination=page_main)

    def ui_goto_campaign(self):
        return self.ui_ensure(destination=page_campaign)

    def ui_goto_event(self):
        return self.ui_ensure(destination=page_event)

    def ui_goto_sp(self):
        return self.ui_ensure(destination=page_sp)

    def ui_ensure_index(
            self,
            index,
            letter,
            next_button,
            prev_button,
            skip_first_screenshot=False,
            fast=True,
            interval=(0.2, 0.3),
    ):
        """
        Args:
            index (int):
            letter (Ocr, callable): OCR button.
            next_button (Button):
            prev_button (Button):
            skip_first_screenshot (bool):
            fast (bool): Default true. False when index is not continuous.
            interval (tuple, int, float): Seconds between two click.
        """
        logger.hr("UI ensure index")
        retry = Timer(1, count=2)
        while 1:
            if skip_first_screenshot:
                skip_first_screenshot = False
            else:
                self.device.screenshot()

            if isinstance(letter, Ocr):
                current = letter.ocr(self.device.image)
            else:
                current = letter(self.device.image)

            logger.attr("Index", current)
            diff = index - current
            if diff == 0:
                break

            if retry.reached():
                button = next_button if diff > 0 else prev_button
                if fast:
                    self.device.multi_click(button, n=abs(diff), interval=interval)
                else:
                    self.device.click(button)
                retry.reset()

    def ui_back(self, check_button, appear_button=None, offset=(30, 30), retry_wait=10, skip_first_screenshot=False):
        return self.ui_click(
            click_button=BACK_ARROW,
            check_button=check_button,
            appear_button=appear_button,
            offset=offset,
            retry_wait=retry_wait,
            skip_first_screenshot=skip_first_screenshot,
        )

    _opsi_reset_fleet_preparation_click = 0

    def ui_page_main_popups(self, get_ship=True):
        """
        Handle popups appear at page_main, page_reward
        """
        # Guild popup
        if self.handle_guild_popup_cancel():
            return True

        # Daily reset
        if self.appear_then_click(LOGIN_ANNOUNCE, offset=(30, 30), interval=3):
            return True
        if self.appear_then_click(LOGIN_ANNOUNCE_2, offset=(30, 30), interval=3):
            return True
        if self.appear_then_click(GET_ITEMS_1, offset=True, interval=3):
            return True
        if self.appear_then_click(GET_ITEMS_2, offset=True, interval=3):
            return True
        if get_ship:
            if self.appear_then_click(GET_SHIP, offset=(20, 20), interval=5):
                return True
        if self.appear_then_click(LOGIN_RETURN_SIGN, offset=(30, 30), interval=3):
            return True
        if self.appear(EVENT_LIST_CHECK, offset=(30, 30), interval=5):
            logger.info(f'UI additional: {EVENT_LIST_CHECK} -> {GOTO_MAIN}')
            if self.appear_then_click(GOTO_MAIN, offset=(30, 30)):
                return True
        # Monthly pass is about to expire
        if self.appear_then_click(MONTHLY_PASS_NOTICE, offset=(30, 30), interval=3):
            return True
        # Battle pass is about to expire and player has uncollected battle pass rewards
        if self.appear_then_click(BATTLE_PASS_NOTICE, offset=(30, 30), interval=3):
            return True
        # Popup that advertise you to buy battle pass
        # 2024.12.19, PURCHASE_POPUP at main page becomes BATTLE_PASS_NEW_SEASON
        # if self.appear_then_click(PURCHASE_POPUP, offset=(44, -77, 84, -37), interval=3):
        #     return True
        # Popup that tells you new battle pass season is aired
        if self.appear(BATTLE_PASS_NEW_SEASON, offset=(30, 30), interval=3):
            logger.info(f'UI additional: {BATTLE_PASS_NEW_SEASON} -> {BACK_ARROW}')
            self.device.click(BACK_ARROW)
            return True
        # Item expired offset=(37, 72), skin expired, offset=(24, 68)
        if self.handle_popup_single(offset=(-6, 48, 54, 88), name='ITEM_EXPIRED'):
            return True
        # Mail full popup
        if self.handle_popup_single_white():
            return True
        # Routed from confirm click
        if self.appear(SHIPYARD_CHECK, offset=(30, 30), interval=5):
            logger.info(f'UI additional: {SHIPYARD_CHECK} -> {GOTO_MAIN}')
            if self.appear_then_click(GOTO_MAIN, offset=(30, 30)):
                return True
        if self.appear(META_CHECK, offset=(30, 30), interval=5):
            logger.info(f'UI additional: {META_CHECK} -> {GOTO_MAIN}')
            if self.appear_then_click(GOTO_MAIN, offset=(30, 30)):
                return True
        # Mistaken click
        if self.appear(PLAYER_CHECK, offset=(30, 30), interval=3):
            logger.info(f'UI additional: {PLAYER_CHECK} -> {GOTO_MAIN}')
            if self.appear_then_click(GOTO_MAIN, offset=(30, 30)):
                return True
            if self.appear_then_click(BACK_ARROW, offset=(30, 30)):
                return True

        return False

    def ui_page_os_popups(self):
        """
        Handle popups appear at page_os
        """
        # Opsi reset
        # - Opsi has reset, handle_story_skip() clicks confirm
        # - RESET_TICKET_POPUP
        # - Open exchange shop? handle_popup_confirm() click confirm
        # - EXCHANGE_CHECK, click BACK_ARROW
        if self._opsi_reset_fleet_preparation_click >= 5:
            logger.critical("Failed to confirm OpSi fleets, too many click on RESET_FLEET_PREPARATION")
            logger.critical("Possible reason #1: You haven't set any fleets in operation siren")
            logger.critical(
                "Possible reason #2: Your fleets haven't satisfied the level restrictions in operation siren")
            raise RequestHumanTakeover
        if self.appear_then_click(RESET_TICKET_POPUP, offset=(30, 30), interval=3):
            return True
        if self.appear_then_click(RESET_FLEET_PREPARATION, offset=(30, 30), interval=3):
            self._opsi_reset_fleet_preparation_click += 1
            self.interval_reset(FLEET_PREPARATION)
            self.interval_reset(RESET_TICKET_POPUP)
            return True
        if self.appear(EXCHANGE_CHECK, offset=(30, 30), interval=3):
            logger.info(f'UI additional: {EXCHANGE_CHECK} -> {GOTO_MAIN}')
            GOTO_MAIN.clear_offset()
            self.device.click(GOTO_MAIN)
            return True

        return False

    # Login page
    # The title screen of a channel client is not a page, and no click can pass it while
    # the game server is unreachable, but it is the only way back into the game, so it is
    # worth more patience than a normal page - `Device.stuck_long_wait_list` exempts
    # LOGIN_CHECK from the 60s stuck check for the same reason. The 12-click guard of
    # `Device.click_record_check()` knows nothing about that patience: it ends the task
    # after 12 clicks on the same button, which the login page reaches after ~36s in the
    # page poll and after ~56s in `LoginHandler._handle_app_login()` (measured against the
    # archived title frames of log/error/1790215533063 and log/error/1790236625054).
    # A login page that is still there after this long is not waiting for a click, so it
    # is handed to the scheduler, which asks the server checker and waits for the
    # maintenance to end instead of restarting the client in a loop.
    login_page_patience = 180
    _login_page_timer = Timer(login_page_patience)

    def handle_login_page(self, interval=3):
        """Click the login page, hand a stalled one over to the scheduler.

        Args:
            interval (int, float): Seconds between two clicks on the login page.

        Returns:
            bool: If the login page is on screen.

        Raises:
            GamePageUnknownError: If the login page did not move on for
                `login_page_patience` seconds.
        """
        if not self.match_template_color(LOGIN_CHECK, offset=(30, 30)):
            self._login_page_timer.clear()
            return False

        if self._login_page_timer.started() and self._login_page_timer.reached():
            logger.warning(f'Login page has not been passed for {self.login_page_patience}s, '
                           f'clicks on it do not move the game on')
            logger.warning('Game server may be under maintenance, check server status now')
            self.device.click_record_clear()
            raise GamePageUnknownError('Login page stalled')

        self._login_page_timer.start()
        timer = self.get_interval_timer(LOGIN_CHECK, interval=interval, renew=True)
        if timer.reached():
            timer.reset()
            # The clicks of this page are not counted by the 12-click guard, the patience
            # above is what ends a stalled login page. Clearing the stuck record keeps the
            # stuck checks quiet as well.
            self.device.stuck_record_clear()
            self.device.click(LOGIN_CHECK, control_check=False)
        return True

    def ui_additional(self, get_ship=True):
        """
        Handle all annoying popups during UI switching.

        Args:
            get_ship:
        """
        from module.ui.known_settings import dismiss_known_voice_settings
        if dismiss_known_voice_settings(self):
            return True

        # Popups appear at page_os
        # Has a popup_confirm variant
        # so must take precedence
        if self.ui_page_os_popups():
            return True

        # Research popup, lost connection popup
        if self.handle_popup_confirm("UI_ADDITIONAL"):
            return True
        if self.handle_urgent_commission():
            return True

        # Popups appear at page_main, page_reward
        # The login page is not page_main: its white artwork passes the colour-only
        # GET_SHIP check of ui_page_main_popups() (the asset area is a 6x20 white strip
        # and appear_then_click() checks it with threshold=30), which clicks a main page
        # button that is not there and puts a second button into the click record.
        # Live incident 2026-09-24 15:57:05, dump log/error/1790236625054:
        # `GameTooManyClickError: Too many click between 2 buttons: LOGIN_CHECK, GET_SHIP`.
        login_page = self.handle_login_page()
        if not login_page and self.ui_page_main_popups(get_ship=get_ship):
            return True

        # Story
        if self.handle_story_skip():
            return True

        # Game tips
        # Event commission in Vacation Lane.
        # 2025.05.29 game tips that infos skin feature when you enter dock
        if self.appear(GAME_TIPS, offset=(30, 30), interval=2):
            logger.info(f'UI additional: {GAME_TIPS} -> {GOTO_MAIN}')
            self.device.click(GOTO_MAIN)
            return True

        # Dorm popup
        if self.appear(DORM_INFO, offset=(30, 30), similarity=0.75, interval=3):
            self.device.click(DORM_INFO)
            return True
        if self.appear_then_click(DORM_FEED_CANCEL, offset=(30, 30), interval=3):
            return True
        if self.appear_then_click(DORM_TROPHY_CONFIRM, offset=(30, 30), interval=3):
            return True
        # The first-floor training roster hides DORM_CHECK and has no HOME button, so
        # no page matches while it is open and every task would die with
        # GamePageUnknownError. It survives an interrupted task, so close it here.
        from module.dorm.training import dismiss_training_roster
        if dismiss_training_roster(self):
            return True

        # Meowfficer popup
        if self.appear_then_click(MEOWFFICER_INFO, offset=(30, 30), interval=3):
            self.interval_reset(GET_SHIP)
            return True
        if self.appear(MEOWFFICER_BUY, offset=(30, 30), interval=3):
            logger.info(f'UI additional: {MEOWFFICER_BUY} -> {BACK_ARROW}')
            self.device.click(BACK_ARROW)
            self.interval_reset(GET_SHIP)
            return True

        # Campaign preparation
        if self.appear(MAP_PREPARATION, offset=(30, 30), interval=3) \
                or self.appear(MAP_PREPARATION_HARD, offset=(30, 30), interval=3) \
                or self.appear(FLEET_PREPARATION, offset=(20, 50), interval=3) \
                or self.appear(RAID_FLEET_PREPARATION, offset=(30, 30), interval=3):
            self.device.click(MAP_PREPARATION_CANCEL)
            return True
        if self.appear_then_click(AUTO_SEARCH_MENU_EXIT, offset=(200, 30), interval=3):
            return True
        if self.appear_then_click(AUTO_SEARCH_REWARD, offset=(50, 50), interval=3):
            return True
        if self.appear(WITHDRAW, offset=(30, 30), interval=3):
            # Poor wait here, to handle a game client bug after the game patch in 2022-04-07
            # To re-produce this game bug (100% success):
            # - Enter any stage, 12-4 for example
            # - Stop and restart game
            # - Run task `Main` in Alas
            # - Alas switches to page_campaign and retreat from an existing stage
            # - Game client freezes at page_campaign W12, clicking anywhere on the screen doesn't get responses
            # - Restart game client again fix the issue
            logger.info("WITHDRAW button found, wait until map loaded to prevent bugs in game client")
            self.device.sleep(2)
            self.device.screenshot()
            if self.appear_then_click(WITHDRAW, offset=(30, 30)):
                self.interval_reset(WITHDRAW)
                return True
            else:
                logger.warning("WITHDRAW button does not exist anymore")
                self.interval_reset(WITHDRAW)

        # Login page is handled above, before the page_main popups
        if self.appear_then_click(MAINTENANCE_ANNOUNCE, offset=(30, 30), interval=3):
            return True
        # rerun event select page
        if self.appear(RERUN_SELECT_CHECK, offset=(30, 30), interval=3):
            logger.info(f'UI additional: {RERUN_SELECT_CHECK} -> {SHOP_BACK_ARROW}')
            self.device.click(SHOP_BACK_ARROW)
            return True

        # Mistaken click
        if self.appear(EXERCISE_PREPARATION, interval=3):
            logger.info(f'UI additional: {EXERCISE_PREPARATION} -> {GOTO_MAIN}')
            self.device.click(GOTO_MAIN)
            return True

        # RPG event (raid_20240328)
        # if self.appear_then_click(RPG_STATUS_POPUP, offset=(30, 30), interval=3):
        #     return True
        # Hospital event (20250327)
        # if self.appear_then_click(HOSIPITAL_CLUE_CHECK, offset=(20, 20), interval=2):
        #     return True
        # if self.appear_then_click(HOSPITAL_BATTLE_EXIT, offset=(20, 20), interval=2):
        #     return True
        # Neon city (coalition_20250626)
        # FASHION (coalition_20260122) reuse NEONCITY
        # if self.appear(NEONCITY_FLEET_PREPARATION, offset=(20, 20), interval=3):
        #     logger.info(f'{NEONCITY_FLEET_PREPARATION} -> {NEONCITY_PREPARATION_EXIT}')
        #     self.device.click(NEONCITY_PREPARATION_EXIT)
        #     return True
        # DATE A LANE (coalition_20251120)
        # if self.appear_then_click(DAL_DIFFICULTY_EXIT, offset=(20, 20), interval=3):
        #     return True

        # Idle page
        if self.handle_idle_page():
            return True
        # Switch on ui_white, no offset just color match
        if self.appear(MAIN_GOTO_MEMORIES_WHITE, interval=3):
            logger.info(f'UI additional: {MAIN_GOTO_MEMORIES_WHITE} -> {MAIN_TAB_SWITCH_WHITE}')
            self.device.click(MAIN_TAB_SWITCH_WHITE)
            return True

        return False

    def handle_idle_page(self):
        """
        Returns:
            bool: If handled
        """
        timer = self.get_interval_timer(IDLE, interval=3)
        if not timer.reached():
            return False
        if IDLE.match_luma(self.device.image, offset=(5, 5)):
            logger.info(f'UI additional: {IDLE} -> {REWARD_GOTO_MAIN}')
            self.device.click(REWARD_GOTO_MAIN)
            timer.reset()
            return True
        if IDLE_2.match_luma(self.device.image, offset=(5, 5)):
            logger.info(f'UI additional: {IDLE_2} -> {REWARD_GOTO_MAIN}')
            self.device.click(REWARD_GOTO_MAIN)
            timer.reset()
            return True
        if IDLE_3.match_luma(self.device.image, offset=(5, 5)):
            logger.info(f'UI additional: {IDLE_3} -> {REWARD_GOTO_MAIN}')
            self.device.click(REWARD_GOTO_MAIN)
            timer.reset()
            return True
        return False

    def ui_button_interval_reset(self, button):
        """
        Reset interval of some button to avoid mistaken clicks

        Args:
            button (Button):
        """
        if button == MEOWFFICER_GOTO_DORMMENU:
            self.interval_reset(GET_SHIP)
        if button == DORMMENU_GOTO_DORM:
            self.interval_reset(GET_SHIP)
        if button == DORMMENU_GOTO_MEOWFFICER:
            self.interval_reset(GET_SHIP)
        for switch_button in page_main.links.values():
            if button == switch_button:
                self.interval_reset(GET_SHIP)
        if button in [MAIN_GOTO_REWARD, MAIN_GOTO_REWARD_WHITE]:
            self.interval_reset(GET_SHIP)
        if button == REWARD_GOTO_TACTICAL:
            self.interval_reset(REWARD_GOTO_TACTICAL_WHITE)
        if button == REWARD_GOTO_TACTICAL_WHITE:
            self.interval_reset(REWARD_GOTO_TACTICAL)
        if button in [MAIN_GOTO_CAMPAIGN, MAIN_GOTO_CAMPAIGN_WHITE]:
            self.interval_reset(GET_SHIP)
            # Shinano event has the same title as raid
            self.interval_reset(RAID_CHECK)
        if button == SHOP_GOTO_SUPPLY_PACK:
            self.interval_reset(EXCHANGE_CHECK)
        if button in [RPG_GOTO_STAGE, RPG_GOTO_STORY, RPG_LEAVE_CITY]:
            self.interval_timer[GET_SHIP.name] = Timer(5).reset()
