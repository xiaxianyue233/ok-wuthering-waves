"""Exercise Brant's registered task from preparation or a previous settlement."""

from ok import BaseTask

from src.task.GloryHillTask import DUEL_PROMPT, GloryHillTask


class Task(BaseTask):
    def reset_to_start(self):
        self.next_frame()

    def verify_start_state(self):
        task = self.executor.get_task_by_class(GloryHillTask)
        return bool(task and (task._result() or task._exact(DUEL_PROMPT, '来决斗吧') or task._challenge_button() and task._exact(
            (.72, .105, .996, .163), '神秘的挑战者·布兰特',
        )))

    def run(self):
        task = self.executor.get_task_by_class(GloryHillTask)
        task.run(expected_opponent='布兰特')
        result = task._result()
        if not result or not result.name.endswith(('胜利', '成功')):
            raise RuntimeError('未识别到布兰特胜利结算。')
        self.log_info(f'布兰特实测结算：{result.name}')
        self.screenshot('glory_brant_victory')
