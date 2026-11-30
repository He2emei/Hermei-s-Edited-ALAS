import ast
import unittest
from pathlib import Path


SOURCE = Path(__file__).parents[1] / 'module' / 'device' / 'app_control.py'


class Logger:
    def attr(self, *_args):
        pass


def load_methods():
    tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
    class_node = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'AppControl')
    helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_top_resumed_package')
    methods = [node for node in class_node.body if isinstance(node, ast.FunctionDef) and node.name in ('app_current', 'app_is_running')]
    module = ast.Module(body=[helper, *methods], type_ignores=[])
    namespace = {'re': __import__('re'), 'AppControl': type('AppControl', (), {'_app_u2_family': ['uiautomator2']}), 'logger': Logger()}
    exec(compile(ast.fix_missing_locations(module), str(SOURCE), 'exec'), namespace)
    return namespace['app_current'], namespace['app_is_running']


app_current, app_is_running = load_methods()


class FakeControl:
    package = 'com.bilibili.azurlane'
    is_wsa = False
    config = type('Config', (), {'Emulator_ControlMethod': 'adb'})()

    def __init__(self, current='app.lawnchair', dumps=None):
        self.current = current
        self.dumps = list(dumps or [])
        self.queries = 0

    def app_current_adb(self):
        return self.current

    def app_current_uiautomator2(self):
        return self.current

    def app_current_wsa(self):
        return self.current

    def adb_shell(self, cmd):
        self.queries += 1
        assert cmd == ['dumpsys', 'activity', 'activities']
        result = self.dumps.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


FakeControl.app_current = app_current


RESUMED = '  topResumedActivity=ActivityRecord{35e0d63 u0 com.bilibili.azurlane/com.manjuu.azurlane.MainActivity t1024}\n'


class AppCurrentForegroundTest(unittest.TestCase):
    def test_two_real_format_reads_confirm_cn_game(self):
        control = FakeControl(dumps=[RESUMED, RESUMED])
        self.assertTrue(app_is_running(control))
        self.assertEqual(control.queries, 2)

    def test_maatouch_branch_confirms_cn_game(self):
        control = FakeControl(dumps=[RESUMED, RESUMED])
        control.config.Emulator_ControlMethod = 'MaaTouch'
        self.assertTrue(app_is_running(control))
        self.assertEqual(control.queries, 2)

    def test_uncertain_double_reads_keep_launcher(self):
        cases = [
            [RESUMED, 'topResumedActivity=ActivityRecord{abc u0 com.other/.Main t1}'],
            [RESUMED, 'no resumed activity'],
            [RESUMED, 'topResumedActivity=garbled'],
            [RESUMED, 'topResumedActivity=ActivityRecord{abc u0 com.bilibili.azurlane/.Main'],
            [RESUMED, 'topResumedActivity=ActivityRecord{abc u0 com.bilibili.azurlane/.Main}'],
            [RESUMED, 'prefix topResumedActivity=ActivityRecord{abc u0 com.bilibili.azurlane/.Main t1}'],
            [RESUMED, 'topResumedActivity=ActivityRecord{abc u0 com.bilibili.azurlane/.Main t1} trailing'],
            [RESUMED, RESUMED + 'topResumedActivity=malformed\n'],
            [RESUMED + RESUMED, RESUMED],
            [RESUMED + RESUMED, RESUMED + RESUMED],
        ]
        for dumps in cases:
            with self.subTest(dumps=dumps):
                control = FakeControl(dumps=dumps)
                self.assertFalse(app_is_running(control))
                self.assertEqual(control.queries, 2)

    def test_other_app_non_cn_and_wsa_do_not_query(self):
        for package, is_wsa in [('com.other.game', False), ('com.bilibili.azurlane', True)]:
            control = FakeControl()
            control.package = package
            control.is_wsa = is_wsa
            self.assertFalse(app_is_running(control))
            self.assertEqual(control.queries, 0)

    def test_correct_game_result_does_not_query(self):
        control = FakeControl(current='com.bilibili.azurlane')
        self.assertTrue(app_is_running(control))
        self.assertEqual(control.queries, 0)

    def test_other_current_foreground_does_not_query(self):
        control = FakeControl(current='com.android.settings')
        self.assertFalse(app_is_running(control))
        self.assertEqual(control.queries, 0)

    def test_adb_error_propagates(self):
        control = FakeControl(dumps=[RuntimeError('adb failed')])
        with self.assertRaisesRegex(RuntimeError, 'adb failed'):
            app_current(control)


if __name__ == '__main__':
    unittest.main()
