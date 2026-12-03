import json
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from module.campaign.campaign_event import CampaignEvent


TRUTH = 'coalition_20261124'
AMAHARA = 'event_20250912_cn'


def event_helper(server, command, current_event, enabled, folders):
    config = SimpleNamespace(
        SERVER=server,
        Scheduler_Command=command,
        Campaign_Event=current_event,
        is_task_enabled=lambda task: task in enabled,
        cross_get=lambda keys, default=None: folders.get(keys, default),
        multi_set=nullcontext,
    )
    app = object.__new__(CampaignEvent)
    app.config = config
    app._disable_tasks = Mock()
    app._reset_gems_farming = Mock()
    return app


class CampaignEventCoexistTest(unittest.TestCase):
    def test_registered_amahara_rerun_is_only_the_cn_latest_option(self):
        args_path = Path(__file__).resolve().parents[1] / 'module' / 'config' / 'argument' / 'args.json'
        with args_path.open(encoding='utf-8') as file:
            args = json.load(file)
        for task in ('Event', 'EventSp', 'GemsFarming'):
            event = args[task]['Campaign']['Event']
            self.assertIn(AMAHARA, event['option_cn'])
            self.assertNotIn(AMAHARA, event.get('option_en', []))
            self.assertNotIn(AMAHARA, event.get('option_jp', []))
            self.assertNotIn(AMAHARA, event.get('option_tw', []))

    def test_amahara_keeps_only_truth_coalition_tasks_when_event_runs(self):
        app = event_helper(
            'cn', 'Event', AMAHARA,
            {'Raid', 'Coalition', 'CoalitionSp'},
            {'Coalition.Campaign.Event': 'coalition_20260723', 'CoalitionSp.Campaign.Event': TRUTH},
        )
        self.assertTrue(CampaignEvent.disable_raid_on_event(app))
        app._disable_tasks.assert_called_once_with(['Raid', 'Coalition'])

    def test_truth_coalition_keeps_only_tasks_selected_for_amahara(self):
        app = event_helper(
            'cn', 'CoalitionSp', TRUTH,
            {'Event', 'EventSp', 'GemsFarming'},
            {'Event.Campaign.Event': AMAHARA,
             'EventSp.Campaign.Event': 'event_20261022_cn',
             'GemsFarming.Campaign.Event': AMAHARA},
        )
        self.assertTrue(CampaignEvent.disable_event_on_raid(app))
        app._disable_tasks.assert_called_once_with(['EventSp'])
        app._reset_gems_farming.assert_not_called()

    def test_non_cn_or_other_event_folders_keep_mutual_exclusion(self):
        cases = (
            ('en', AMAHARA, TRUTH),
            ('cn', 'event_20261022_cn', TRUTH),
            ('cn', AMAHARA, 'coalition_20260723'),
        )
        for server, event_folder, coalition_folder in cases:
            app = event_helper(
                server, 'Event', event_folder, {'CoalitionSp'},
                {'CoalitionSp.Campaign.Event': coalition_folder},
            )
            self.assertTrue(CampaignEvent.disable_raid_on_event(app))
            app._disable_tasks.assert_called_once_with(['CoalitionSp'])

    def test_unknown_coalition_event_still_disables_selected_event_tasks(self):
        app = event_helper(
            'cn', 'CoalitionSp', 'coalition_unknown',
            {'Event', 'GemsFarming'},
            {'Event.Campaign.Event': AMAHARA, 'GemsFarming.Campaign.Event': AMAHARA},
        )
        self.assertTrue(CampaignEvent.disable_event_on_raid(app))
        app._disable_tasks.assert_called_once_with(['Event'])
        app._reset_gems_farming.assert_called_once_with(['GemsFarming'])


if __name__ == '__main__':
    unittest.main()
