import time

from src.char.BaseChar import BaseChar, SwitchPriority

HIYUKI_NAME = 'char_hiyuki'
RETURN_TIMEOUT = 2.0


def return_to_hiyuki(char):
    task = char.task
    hiyuki = next((member for member in task.chars
                   if member is not None and member.char_name == HIYUKI_NAME), None)
    if not task.request_rotation_switch(char, hiyuki, RETURN_TIMEOUT):
        task.abort_rotation(f'{char}: 绯雪未确认到场')
    char.switch_out(con_full=False)
    hiyuki.is_current_char = True
    hiyuki.has_intro = hiyuki.has_sub_dps_intro = False
    hiyuki.last_switch_in_time = time.time()
    return True


class Chixia(BaseChar):
    """绯雪单人轴里的凑数队友: 从不主动上场。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bullets = 0

    def get_switch_priority(self, current_char=None, has_intro=False, target_low_con=False):
        return SwitchPriority.NO

    def do_perform(self):
        if not return_to_hiyuki(self):
            self.continues_normal_attack(0.5)
