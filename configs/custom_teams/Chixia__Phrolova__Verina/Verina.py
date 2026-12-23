import time
from src.char.BaseChar import BaseChar, SwitchPriority

class Verina(BaseChar):
    """Verina 自动战斗
    连招方案：1=（刚需2维5奇幻）（打高血量boss可能加上15加深能刚好把boss秒了则此方案更优）伤害高需要的时间长一点
                       2=（放q吃4c增益）总伤害低一点耗时极短，无奶，可能会死
                       3= qe然后跳a切人（吃奶套和4c）
    """
    # ==================== 连招方案总开关 ====================
    SCHEME_SWITCH: int = 3 #前面这个数字代表用哪个连招
    # =======================================================
    START_WAIT: float = 0.0  # 开局等待时长

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.last_heavy = -1

    def do_perform(self):
        self.sleep(self.START_WAIT) #开局等待
        self.perform_combat()
        self.switch_next_char()

    def perform_combat(self):
        if self.SCHEME_SWITCH == 1:
            self._combat_scheme_1()
        elif self.SCHEME_SWITCH == 2:
            self._combat_scheme_2()
        elif self.SCHEME_SWITCH == 3:
            self._combat_scheme_3()

    def _combat_scheme_1(self):
        """方案1：完整连招"""
        self.cast_echo()
        if self.is_con_full():
            return
        self.continues_normal_attack(1.0)
        if self.is_con_full():
            return
        self.cast_resonance()
        if self.is_con_full():
            return
        self.sleep(0.1)
        if self.is_con_full():
            return
        self.task.send_key("space")
        if self.is_con_full():
            return
        self.continues_normal_attack(1.35)



    def _combat_scheme_2(self):
        """方案2：极简Q连招"""
        self.cast_echo()

    def _combat_scheme_3(self):
        """方案3：qe然后跳a一下切人"""
        self.cast_resonance()
        self.sleep(0.01)
        self.cast_echo()
        self.sleep(0.1)
        self.task.send_key("space")
        self.continues_normal_attack(0.53)

    def cast_resonance(self):
        if self.resonance_available():
            self.click_resonance(send_click=True, time_out=0)

    def cast_echo(self):
        if self.echo_available():
            self.click_echo(time_out=0)

    def can_heavy_attack(self):
        return self.time_elapsed_accounting_for_freeze(self.last_heavy) >= self.HEAVY_ATTACK_INTERVAL

    def switch_next_char(self, post_action=None, free_intro=False, target_low_con=False):
        """
        逻辑规则：
        协奏已满 → 切Phrolova
        协奏未满 → 切Chixia
        """
        self.is_forte_full()
        self.has_intro = False
        self.has_sub_dps_intro = False
        self._liberation_available = self.liberation_available()
        self.use_tool_box()
        target_char = None
        # 满协奏 → Phrolova；未满 → Chixia
        if self.is_con_full():
            target_name = "char_phrolova"
        else:
            target_name = "char_chixia"
        for char in self.task.chars:
            if char is not None and char.char_name == target_name:
                target_char = char
                break
        if target_char is not None:
            has_intro = free_intro or self.is_con_full()
            if not self.task.request_rotation_switch(self, target_char, 2.0, .05):
                self.task.abort_rotation(f'维里奈切{target_char.name}未确认')
            self.task.in_liberation = False
            self.task._apply_intro_flags(self, target_char, has_intro)
            self.switch_out(con_full=has_intro)
            target_char.is_current_char = True
            now = time.time()
            target_char.last_switch_in_time = now
            if has_intro:
                self.last_outro_time = now
                self.task.add_freeze_duration(now, target_char.intro_motion_freeze_duration, -100)
            if post_action is not None:
                post_action()
            return

        super().switch_next_char(
            post_action=post_action,
            free_intro=free_intro,
            target_low_con=target_low_con
        )

    def get_switch_priority(self, current_char=None, has_intro=False, target_low_con=False):
        if has_intro and current_char and current_char.char_name in {'char_hiyuki'}:
            return SwitchPriority.MUST
        return super().get_switch_priority(current_char, has_intro, target_low_con)
