"""Exercise the 激斗重燃 duel end to end through the registered task entry point.

The task's own run() already walks the world map, dialog, challenge panel,
mulligan and settlement screens, so this repro only has to nudge the duelist
and then report the HP / energy / summon history a log review needs to tell
whether our units ever damaged the opponent.
"""
from ok import BaseTask
from ok.device.interaction_methods.pynput import PynputInteraction

from src.task.GloryHillTask import GloryHillTask

OPPONENT = '绫'


class Task(BaseTask):
    def reset_to_start(self):
        self.next_frame()

    def verify_start_state(self):
        self.next_frame()
        return True

    def run(self):
        self.next_frame()
        task = self.get_task_by_class(GloryHillTask)
        # run() wires these itself, but the entry probe below needs them first.
        task._click_input = self.executor.interaction
        task._drag_input = PynputInteraction(self.executor.device_manager.capture_method, self.hwnd)
        task._force_foreground()
        self.sleep(.5)
        self.next_frame()
        self.log_info(f'激斗重燃实测起点：生命 {task._rekindled_health()}，'
                      f'部署 {task._rekindled_deployment()}。')
        try:
            task.run(expected_opponent=OPPONENT)
        except RuntimeError as error:
            self.log_info(f'激斗重燃实测中断：{error}')
            self.screenshot('glory_rekindled_error')
            return [f'中断 {error}', f'生命 {task._rekindled_health()}']
        health = task._rekindled_health()
        self.log_info(f'激斗重燃实测结束：生命 {health}。')
        self.screenshot('glory_rekindled_result')
        return [f'生命 {health}']
