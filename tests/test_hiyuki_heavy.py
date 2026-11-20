import unittest
from unittest.mock import Mock

from ok import TaskDisabledException
from src.char.Hiyuki import Hiyuki


class TestHiyukiHeavy(unittest.TestCase):
    def setUp(self):
        self.task = Mock(char_config={})
        self.char = Hiyuki(self.task, 0)
        self.char.sleep = Mock()

    def test_heavy_can_confirm_after_release(self):
        icon = Mock(return_value=True)

        def wait(condition, *, time_out):
            if time_out == self.char.FORTE_HOLD_TIMEOUT:
                self.task.mouse_up.assert_not_called()
                return condition()
            self.assertEqual(time_out, self.char.FORTE_RELEASE_CONFIRM_TIMEOUT)
            self.task.mouse_up.assert_called_once_with()
            icon.return_value = False
            return condition()

        self.task.wait_until.side_effect = wait
        self.assertTrue(self.char.heavy_click_forte(icon, 1.2, 0.25))
        self.task.mouse_down.assert_called_once_with()
        self.assertEqual(self.task.wait_until.call_count, 2)

    def test_cancel_during_hold_releases_mouse(self):
        self.task.wait_until.side_effect = TaskDisabledException()

        with self.assertRaises(TaskDisabledException):
            self.char.heavy_click_forte(Mock(return_value=True))

        self.task.mouse_up.assert_called_once_with()
        self.task.wait_until.assert_called_once()

    def test_stance_counts_only_confirmed_heavy(self):
        for confirmed in (False, True):
            with self.subTest(confirmed=confirmed):
                self.char.lib2_count = 0
                self.char.has_long_action2 = Mock(side_effect=[True, False])
                self.char.time_elapsed_accounting_for_freeze = Mock(return_value=0)
                self.char.f_break = Mock()
                self.char.click_echo = Mock()
                self.char.lib_heavy_available = Mock(return_value=True)
                self.char.liberation_available = Mock(return_value=False)
                self.char.click_resonance = Mock(return_value=(False, False))
                self.char.wait_locked = Mock(return_value=True)
                self.char.heavy_click_forte = Mock(return_value=confirmed)
                self.assertFalse(self.char.perform_lib())
                self.assertEqual(self.char.lib2_count, int(confirmed))
