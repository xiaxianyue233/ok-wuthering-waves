import unittest
from unittest.mock import Mock, patch

from ok import TaskDisabledException
from src.char.BaseChar import BaseChar, SwitchPriority
from src.char.CharFactory import get_char_by_pos
from src.char.Denia import Denia
from src.char.Linnai import Linnai
from src.char.Mornye import Mornye
from src.char.Qingxiao import Qingxiao
from src.Labels import Labels
from src.scene.WWScene import WWScene
from src.task.AutoCombatTask import AutoCombatTask


class TestAutoCombatTask(unittest.TestCase):
    def setUp(self):
        self.scene = WWScene()
        self.executor = Mock(scene=self.scene, debug=False)
        self.task = AutoCombatTask(self.executor, None)
        self.task.tr = str
        self.task.scene = self.scene
        self.task.config = dict(self.task.default_config)
        self.task.char_config = {}
        self.task.warm_up_char_features = Mock()
        self.task.in_team_and_world = Mock(return_value=True)
        self.task.in_team = Mock(return_value=(True, 0, 3))
        self.task.in_world = Mock(return_value=True)
        self.task.switch_healer = Mock()
        self.task.combat_end = Mock()

    def seed_combat(self):
        old_char = BaseChar(self.task, 0, char_name='old_team')
        old_char.is_current_char = True
        old_char.perform = Mock(side_effect=TaskDisabledException)
        self.task.chars = [old_char, None, None]
        self.task._in_combat = True
        self.task.in_liberation = True
        self.task.skip_combat_check = True
        self.task.cds = {'resonance': 12}
        self.task.freeze_durations = [(1, 2, 0.1)]
        self.scene.set_in_combat()
        return old_char

    def assert_combat_cleared(self):
        self.assertFalse(self.task._in_combat)
        self.assertFalse(self.task.in_liberation)
        self.assertFalse(self.task.skip_combat_check)
        self.assertFalse(self.task.in_sleep_check)
        self.assertEqual(self.task.chars, [None, None, None])
        self.assertEqual(self.task.cds, {})
        self.assertEqual(self.task.freeze_durations, [])
        self.assertFalse(self.scene.in_combat())

    def test_disable_during_rotation_cleans_up_and_propagates(self):
        old_char = self.seed_combat()

        with self.assertRaises(TaskDisabledException):
            self.task.run()

        old_char.perform.assert_called_once()
        self.assert_combat_cleared()
        self.task.combat_end.assert_not_called()
        self.task.switch_healer.assert_called_once()

    def test_disable_inside_combat_check_cleans_up_and_propagates(self):
        old_char = self.seed_combat()
        self.task.in_liberation = False
        self.scene.reset()
        self.task.check_f_break = Mock()
        self.task.on_combat_check = Mock(return_value=True)
        self.task.has_target = Mock(side_effect=TaskDisabledException)

        with self.assertRaises(TaskDisabledException):
            self.task.run()

        self.assert_combat_cleared()
        old_char.perform.assert_not_called()
        self.task.combat_end.assert_not_called()
        self.task.switch_healer.assert_not_called()

    def test_waits_for_stable_hud_before_reloading_active_character(self):
        old_char = self.seed_combat()
        self.task.load_chars = Mock()
        self.task.in_team.side_effect = [(True, 1, 3), (True, 0, 3)]

        self.task.perform_current_char()

        old_char.perform.assert_not_called()
        self.task.load_chars.assert_not_called()
        self.task.in_team.side_effect = [(True, 1, 3), (True, 1, 3)]

        self.task.perform_current_char()

        old_char.perform.assert_not_called()
        self.task.load_chars.assert_called_once_with()

    def test_direct_switch_ignores_partial_hud_and_waits_for_stable_target(self):
        source = BaseChar(self.task, 0)
        target = BaseChar(self.task, 1)
        self.task.chars = [source, target, BaseChar(self.task, 2)]
        self.task.in_team.side_effect = [
            (True, 0, 2), (True, 0, 3), (True, 0, 3), (True, 1, 3),
            (False, -1, 1), (True, 1, 3), (True, 1, 3),
        ]
        self.task.send_key = Mock(return_value=True)
        self.task.next_frame = Mock()

        self.assertTrue(self.task.request_rotation_switch(source, target, 1))

        self.task.send_key.assert_called_once_with(2, down_time=0.04)
        self.assertEqual(self.task.next_frame.call_count, 6)

    def test_direct_switch_reports_key_sent_before_confirmation_timeout(self):
        source = BaseChar(self.task, 0)
        target = BaseChar(self.task, 1)
        self.task.chars = [source, target, BaseChar(self.task, 2)]
        self.task.send_key = Mock(return_value=True)
        self.task.next_frame = Mock()

        with patch('src.task.BaseCombatTask.time.monotonic', side_effect=[0, 0, 0, 0.98, 0.98, 0.99, 1.01]):
            self.assertEqual(self.task.try_rotation_switch(source, target, 1), (False, True))

        self.task.send_key.assert_called_once_with(2, down_time=0.04)

    def test_direct_mornye_switch_tries_again_after_recovery(self):
        self.seed_workshop_team()
        target, _, mornye = self.task.chars
        self.task.in_team.side_effect = [(True, 2, 3)] * 6 + [(True, 0, 3)] * 2
        now = [100.0]
        sent_at = []
        frames = iter([100.05, 100.2, 100.55, 101.0, 103.5, 103.6, 103.7])
        self.task.send_key = Mock(side_effect=lambda *args, **kwargs: sent_at.append(now[0]) or True)
        self.task.next_frame = Mock(side_effect=lambda: now.__setitem__(0, next(frames)))

        with patch('src.task.BaseCombatTask.time.monotonic', side_effect=lambda: now[0]), \
                patch('src.task.BaseCombatTask.switch_retry_interval', return_value=0.45):
            self.assertTrue(self.task.request_rotation_switch(mornye, target, 5.0))

        self.assertEqual(sent_at, [100.05, 100.55, 103.5])

    def test_confirmed_short_switch_refreshes_workshop_deadline_between_samples(self):
        source = self.seed_workshop_team()
        target = self.task.chars[1]
        self.task._workshop_watch = (0, 0, 1, 24)
        self.task.in_team.side_effect = [(True, slot, 3) for slot in (0, 0, 1, 1)]
        self.task.send_key = Mock(return_value=True)
        self.task.next_frame = Mock()

        with patch('src.task.BaseCombatTask.time.monotonic', return_value=23.8):
            self.assertTrue(self.task.request_rotation_switch(source, target, 1))

        self.assertEqual(self.task._workshop_watch[:3], (1, 1, 23.8))

    def test_aborted_rotation_keeps_combat_context(self):
        current = self.seed_combat()
        self.task.next_frame = Mock()
        current.perform.side_effect = self.task.abort_rotation

        self.task.perform_current_char()

        self.assertTrue(self.task._in_combat)
        self.assertIs(self.task.get_current_char(), current)
        self.task.next_frame.assert_called_once_with()

    def seed_workshop_team(self):
        for index, (native, label) in enumerate((
                (Qingxiao, Labels.char_qingxiao), (Denia, Labels.char_denia), (Mornye, Labels.char_moning))):
            imported = type(native.__name__, (native,), {})
            char = imported(self.task, index, char_name=label)
            char._workshop_rotation = True
            char.is_current_char = index == 0
            char.perform = Mock()
            self.task.chars[index] = char
        self.task.mouse_up = Mock()
        self.task.send_key_up = Mock()
        self.task.get_resonance_key = Mock(return_value='e')
        self.task.get_liberation_key = Mock(return_value='r')
        self.task._in_combat = True
        return self.task.chars[0]

    def test_workshop_abort_waits_for_stable_slot_before_builtin_rotation(self):
        source = self.seed_workshop_team()
        self.task.chars[1].last_res = 12.0
        source.perform.side_effect = self.task.abort_rotation
        self.task.perform_current_char()
        self.task.in_team.side_effect = [(True, 1, 3), (False, -1, 0), (True, 1, 3), (True, 1, 3)]

        self.task.perform_current_char()
        self.assertIs(self.task.chars[0], source)
        self.task.perform_current_char()
        active = self.task.get_current_char()
        self.assertIs(type(active), Denia)
        self.assertEqual(active.last_res, 12.0)
        self.assertEqual([type(c) for c in self.task.chars], [Qingxiao, Denia, Mornye])
        self.task.mouse_up.assert_called_once_with()
        self.assertEqual([c.args[0] for c in self.task.send_key_up.call_args_list], ['e', 'r'])
        self.task.in_team.side_effect = None
        self.task.in_team.return_value = (True, 1, 3)
        with patch.object(Denia, 'do_perform') as native_move:
            self.task.perform_current_char()
            native_move.assert_called_once_with()
        AutoCombatTask.combat_end(self.task)
        self.assertFalse(self.task._use_builtin_rotation)

    def test_two_workshop_turns_without_switch_request_builtin(self):
        source = self.seed_workshop_team()
        self.task.perform_current_char()
        self.assertFalse(self.task._builtin_rotation_pending)
        self.task.perform_current_char()
        self.assertTrue(self.task._builtin_rotation_pending)
        self.assertEqual(source.perform.call_count, 2)

    def test_workshop_frame_loop_is_bounded_and_unwinds(self):
        source = self.seed_workshop_team()
        self.task.executor.next_frame.return_value = object()
        cleanup = Mock()
        def stall():
            try:
                self.task.next_frame()
            except Exception:
                self.fail('The workshop script caught the recovery signal')
            finally:
                cleanup()

        source.perform.side_effect = stall
        with patch('src.task.BaseCombatTask.time.monotonic', side_effect=[1, 26]):
            self.task.perform_current_char()
        cleanup.assert_called_once_with()
        self.assertTrue(self.task._builtin_rotation_pending)
        self.assertIsNone(self.task._workshop_watch)

    def test_workshop_handoffs_allow_long_multi_character_turn(self):
        source = self.seed_workshop_team()
        self.task.executor.next_frame.return_value = object()
        self.task.in_team.side_effect = [(True, slot, 3) for slot in (0, 1, 1, 2, 2, 0)]
        def rotation():
            for _ in range(4):
                self.task.next_frame()

        source.perform.side_effect = rotation
        with patch('src.task.BaseCombatTask.time.monotonic', side_effect=[1, 10, 11, 30, 31]):
            self.task.perform_current_char()
        self.assertFalse(self.task._builtin_rotation_pending)
        self.assertEqual(self.task._workshop_no_switch_turns, 0)

    def test_native_switch_retries_with_another_eligible_teammate(self):
        source = self.seed_workshop_team()
        failed, alternative = self.task.chars[1:]
        for char, priority in ((failed, SwitchPriority.MUST), (alternative, SwitchPriority.NORMAL)):
            char.get_switch_priority = Mock(return_value=priority)
            char.healer_full_con_switch_locked = Mock(return_value=False)
        self.assertIs(self.task._choose_switch_target(source, True), failed)

        self.task._unconfirmed_switch = (source.index, failed.index)
        self.assertIs(self.task._choose_switch_target(source, True), alternative)
        alternative.get_switch_priority.return_value = SwitchPriority.NO
        self.assertIs(self.task._choose_switch_target(source, True), failed)

    def test_mornye_retries_handoff_without_restarting_aerial_combo(self):
        self.seed_workshop_team()
        mornye = self.task.chars[2]
        mornye.switch_next_char = Mock()
        mornye.on_air_actions = Mock()
        mornye.not_on_air_actions = Mock()
        mornye.sleep = Mock()
        self.task.request_rotation_switch = Mock(return_value=True)
        self.task.click = Mock()
        self.task._unconfirmed_switch = (2, 0)

        mornye.do_perform()
        mornye.do_perform()

        self.assertEqual(mornye.switch_next_char.call_count, 2)
        self.task.request_rotation_switch.assert_called_once_with(mornye, mornye, 0.35)
        self.task.click.assert_called_once_with(key='right')
        mornye.on_air_actions.assert_not_called()
        mornye.not_on_air_actions.assert_not_called()
        self.assertFalse(mornye.check_f_on_switch)

    def test_airborne_mornye_keeps_a_late_switch_attempt(self):
        self.seed_workshop_team()
        target, _, mornye = self.task.chars
        target.is_current_char = False
        mornye.is_current_char = True
        mornye.on_air = Mock(return_value=True)
        mornye.f_break = Mock()
        target.wait_switch = Mock(return_value=False)
        self.task._choose_switch_target = Mock(return_value=target)
        self.task.update_lib_portrait_icon = Mock()
        self.task.check_combat = Mock()
        self.task.add_freeze_duration = Mock()
        self.task.switch_char_time_out = 5.0
        self.task.in_team.side_effect = [(True, 2, 3)] * 6 + [(True, 0, 3)] * 2
        sent_at = []
        now = [100.0]
        frames = iter([100.05, 100.2, 100.55, 101.0, 103.5, 103.6, 103.7])
        self.task.send_key = Mock(side_effect=lambda key: sent_at.append(now[0]) or True)
        self.task.next_frame = Mock(side_effect=lambda: now.__setitem__(0, next(frames)))

        with patch('src.task.BaseCombatTask.time.monotonic', side_effect=lambda: now[0]), \
                patch('src.task.BaseCombatTask.switch_retry_interval', return_value=0.45):
            self.task.switch_next_char(mornye, free_intro=True)

        self.assertEqual(sent_at, [100.05, 100.55, 103.5])
        self.assertIs(self.task.get_current_char(), target)

    def test_switch_timeout_retries_rotation_if_combat_is_still_active(self):
        current = self.seed_combat()
        target = BaseChar(self.task, 1, char_name='target')
        self.task.chars[1] = target
        self.task._choose_switch_target = Mock(return_value=target)
        self.task.update_lib_portrait_icon = Mock()
        self.task.in_combat = Mock(return_value=True)
        self.task.next_frame = Mock()
        self.task.raise_not_in_combat = Mock()
        self.task.switch_char_time_out = 1
        current.perform.side_effect = lambda: self.task.switch_next_char(current, free_intro=True)
        self.task.in_team.side_effect = [(True, 0, 3), (False, -1, 0)]

        with patch('src.task.BaseCombatTask.time.monotonic', side_effect=[0, 1.1]):
            self.task.perform_current_char()

        self.task.raise_not_in_combat.assert_not_called()
        self.assertTrue(self.task._in_combat)
        self.assertTrue(current.is_current_char)
        self.assertFalse(target.is_current_char)

    def test_finds_imported_teammate_by_character_class(self):
        imported_linnai = type('Linnai', (BaseChar,), {})(self.task, 1)
        self.task.chars = [BaseChar(self.task, 0), imported_linnai, None]

        self.assertIs(self.task.has_char(Linnai), imported_linnai)

    def test_conflicting_portrait_falls_back_to_generic_character(self):
        self.task.load_hotkey = Mock()
        self.task.get_box_by_name = Mock()
        self.task.next_frame = Mock()
        first = BaseChar(self.task, 0, char_name='first_match', confidence=0.75)
        second = BaseChar(self.task, 0, char_name='different_match', confidence=0.8)
        teammate = BaseChar(self.task, 1, char_name='teammate', confidence=0.95)
        other = BaseChar(self.task, 2, char_name='other', confidence=0.95)
        with patch('src.task.BaseCombatTask.get_char_by_pos', side_effect=[first, teammate, other, second]):
            self.assertTrue(self.task.load_chars())

        active = self.task.get_current_char()
        self.assertIs(type(active), BaseChar)
        self.assertEqual((active.char_name, active.confidence), ('unknown', 0))

    def test_rereads_a_briefly_obscured_portrait_in_a_visible_team(self):
        self.task.load_hotkey = Mock()
        self.task.get_box_by_name = Mock()
        self.task.next_frame = Mock()
        hidden = BaseChar(self.task, 0, char_name='unknown', confidence=0)
        recovered = BaseChar(self.task, 0, char_name='recovered', confidence=0.95)
        teammate = BaseChar(self.task, 1, char_name='teammate', confidence=0.95)
        other = BaseChar(self.task, 2, char_name='other', confidence=0.95)
        with patch('src.task.BaseCombatTask.get_char_by_pos', side_effect=[hidden, teammate, other, recovered]):
            self.assertTrue(self.task.load_chars())

        self.assertIs(self.task.get_current_char(), recovered)

    def test_combat_reload_preserves_one_obscured_member_of_known_team(self):
        self.task.load_hotkey = Mock()
        self.task.get_box_by_name = Mock()
        self.task.next_frame = Mock()
        known = [BaseChar(self.task, index, char_name=name, confidence=0.95)
                 for index, name in enumerate(('first', 'second', 'third'))]
        self.task.chars = known
        self.task._in_combat = True
        missing = BaseChar(self.task, 1, char_name='unknown', confidence=0)
        with patch('src.task.BaseCombatTask.get_char_by_pos', side_effect=[known[0], missing, known[2], missing]):
            self.assertTrue(self.task.load_chars())
        self.assertIs(self.task.chars[1], known[1])

    def test_recent_team_survives_conflicting_portrait_at_combat_start(self):
        self.task.load_hotkey = Mock()
        self.task.get_box_by_name = Mock()
        self.task.next_frame = Mock()
        known = [BaseChar(self.task, index, char_name=name, confidence=0.95)
                 for index, name in enumerate(('first', 'second', 'third'))]
        known[0].confidence = 0.90
        weak_first = BaseChar(self.task, 0, char_name='wrong_first', confidence=0.62)
        weak_second = BaseChar(self.task, 0, char_name='wrong_second', confidence=0.69)
        replacement = BaseChar(self.task, 0, char_name='replacement', confidence=0.93)
        with patch('src.task.BaseCombatTask.get_char_by_pos', side_effect=[
                *known, weak_first, known[1], known[2], weak_second,
                replacement, known[1], known[2]]):
            self.assertTrue(self.task.load_chars())
            self.assertTrue(self.task.load_chars())
            self.assertIs(self.task.chars[0], known[0])
            self.assertTrue(self.task.load_chars())
            self.assertIs(self.task.chars[0], replacement)

    def test_direct_switch_does_not_claim_intro_for_an_already_active_target(self):
        source = BaseChar(self.task, 0)
        target = BaseChar(self.task, 1)
        self.task.chars = [source, target]
        self.task.in_team.return_value = (True, 1, 2)
        self.task.send_key = Mock()
        self.task.next_frame = Mock()

        self.assertFalse(self.task.request_rotation_switch(source, target, 1))
        self.assertTrue(self.task.request_rotation_switch(target, target, 1))
        self.task.send_key.assert_not_called()

    def test_ignores_a_second_switch_requested_by_the_previous_character(self):
        previous = BaseChar(self.task, 0)
        active = BaseChar(self.task, 1)
        active.is_current_char = True
        self.task.chars = [previous, active]
        self.task.update_lib_portrait_icon = Mock()

        self.task.switch_next_char(previous)

        self.task.update_lib_portrait_icon.assert_not_called()

    def test_disable_between_runs_invalidates_chars_before_reentry(self):
        old_char = self.seed_combat()
        self.task._in_combat = False
        self.task.in_liberation = False
        self.task._enabled = True
        self.task.disable()
        self.task.enable()
        self.scene.reset()
        self.task.load_hotkey = Mock()
        self.task.in_team = Mock(return_value=(True, 0, 3))
        self.task.get_box_by_name = Mock()
        self.task.has_target = Mock(return_value=True)
        self.task.find_one = Mock(return_value=None)
        # Simulate an obscured portrait: no match must not revive an old char.
        self.task.find_best_match_in_box = Mock(return_value=None)
        recognized_chars = []

        def recognize(task, box, index, previous):
            self.assertIsNone(previous)
            char = get_char_by_pos(task, box, index, previous)
            char.perform = Mock(side_effect=TaskDisabledException)
            recognized_chars.append(char)
            return char

        with patch('src.task.BaseCombatTask.get_char_by_pos', side_effect=recognize):
            with self.assertRaises(TaskDisabledException):
                self.task.run()

        self.assertEqual([char.char_name for char in recognized_chars], ['unknown'] * 3)
        old_char.perform.assert_not_called()
        recognized_chars[0].perform.assert_called_once()
        self.assert_combat_cleared()

    def test_leaving_world_invalidates_combat_and_chars(self):
        old_char = self.seed_combat()
        self.task.in_team_and_world.return_value = False

        self.assertFalse(self.task.run())

        self.assert_combat_cleared()
        old_char.perform.assert_not_called()
        self.task.switch_healer.assert_not_called()

    def test_normal_polling_preserves_character_cache(self):
        char = BaseChar(self.task, 0, char_name='same_team')
        self.task.chars = [char, None, None]
        self.task.in_combat = Mock(return_value=False)

        self.assertFalse(self.task.run())
        self.scene.reset()
        self.assertFalse(self.task.run())

        self.assertIs(self.task.chars[0], char)

    def test_sleep_restores_skip_flag_after_disable(self):
        char = BaseChar(self.task, 0)
        for previous in (False, True):
            for check_combat in (False, True):
                with self.subTest(previous=previous, check_combat=check_combat):
                    self.task.skip_combat_check = previous

                    def interrupt_sleep(seconds):
                        self.assertEqual(self.task.skip_combat_check, previous or not check_combat)
                        raise TaskDisabledException()

                    self.task.sleep = interrupt_sleep
                    with self.assertRaises(TaskDisabledException):
                        char.sleep(0.1, check_combat=check_combat)
                    self.assertEqual(self.task.skip_combat_check, previous)

    def test_nested_sleep_keeps_outer_combat_check_suppressed(self):
        char = BaseChar(self.task, 0)
        flags = []

        def sleep(seconds):
            flags.append(self.task.skip_combat_check)
            if seconds == 1:
                char.sleep(0.1)
                flags.append(self.task.skip_combat_check)

        self.task.sleep = sleep
        char.sleep(1, check_combat=False)

        self.assertEqual(flags, [True, True, True])
        self.assertFalse(self.task.skip_combat_check)


if __name__ == '__main__':
    unittest.main()
