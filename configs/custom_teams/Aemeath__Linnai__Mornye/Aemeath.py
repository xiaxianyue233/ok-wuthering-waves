import time

from src import text_white_color
from src.char.BaseChar import BaseChar, SwitchPriority

# 框架把 char_linnai / char_linnai2 认成同一个琳奈, 只认前者会让爆发分支整个进不去
LINNAI_NAMES = {'char_linnai', 'char_linnai2'}

class Aemeath(BaseChar):
    LIBERATION_COOLDOWN = 25
    LIBERATION_FORCE_DURATION = 30
    LIB2_PREPARE_WINDOW = 8
    INTRO_LIBERATION_DELAY = 14

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.should_wait = False
        self.intro_time = -1
        self.last_liber = -1
        self.last_enhance_e = -1
        self.intro_liberation_time = -1
        self.pending_lib2 = False

    
    @property
    def is_in_25s_cycle(self) -> bool:
        team_members = 0
        for char in self.task.chars:
            if char and char.name in {'Linnai', 'Mornye'}:
                team_members += 1
        return team_members == 2


    def lib2_cooldown_anchor(self):
        if self.last_liber >= 0:
            return self.last_liber
        combat_start = getattr(self.task, 'combat_start', -1)
        return combat_start if combat_start > 0 else -1

    def lib2_cooldown_left(self):
        anchor = self.lib2_cooldown_anchor()
        if anchor < 0:
            return 0
        elapsed = self.time_elapsed_accounting_for_freeze(anchor)
        return max(0, self.LIBERATION_COOLDOWN - elapsed)

    def liberation_cooldown_left(self):
        if self.last_liber < 0:
            return 0
        elapsed = self.time_elapsed_accounting_for_freeze(self.last_liber)
        return max(0, self.LIBERATION_COOLDOWN - elapsed)

    def lib1_unlock_anchor(self):
        if self.last_liber >= 0:
            return self.last_liber
        return getattr(self.task, 'combat_start', -1)

    def record_intro_liberation(self):
        self.intro_liberation_time = time.time()

    def intro_lib1_ready(self):
        return self.intro_liberation_time >= 0 and (
                self.time_elapsed_accounting_for_freeze(self.intro_liberation_time)
                <= self.INTRO_LIBERATION_DELAY)

    def lib1_unlocked(self):
        if self.intro_lib1_ready():
            return True
        anchor = self.lib1_unlock_anchor()
        return anchor >= 0 and (
                self.time_elapsed_accounting_for_freeze(anchor) >= self.LIBERATION_FORCE_DURATION)

    def can_cast_lib1(self):
        return self.liberation_cooldown_left() <= 0 and self.lib1_unlocked()

    def can_cast_liberation(self):
        return self.can_cast_lib1()

    def lib2_available(self):
        return bool(self.task.find_one('aemeath_lib2', threshold=0.7))

    def preparing_lib2(self):
        return self.lib2_cooldown_anchor() >= 0 and (
                self.lib2_cooldown_left() < self.LIB2_PREPARE_WINDOW)

    def should_wait_for_lib2(self):
        return self.pending_lib2 or self.preparing_lib2()

    def should_wait_for_enhance_e(self):
        return self.time_elapsed_accounting_for_freeze(self.last_enhance_e) > 12

    def record_enhance_e(self):
        self.last_enhance_e = time.time()

    def record_heavy_liberation(self):
        self.pending_lib2 = True

    def record_liberation(self, is_lib2):
        if is_lib2:
            self.pending_lib2 = False
            self.last_liber = time.time()
            self.last_enhance_e = self.last_liber
        else:
            self.intro_liberation_time = -1

    def do_perform(self):
        if self.is_in_25s_cycle:
            self.perform_25s_cycle()
        else:
            self.intro_time = -1
            self.should_wait = False
            if self.has_intro:
                self.record_intro_liberation()
                self.continues_normal_attack(1.2)
                if self.check_outro() in LINNAI_NAMES | {'char_lupa'}:
                    self.intro_time = 14
                if self.check_outro() in {'chang_changli', 'char_changli2'}:
                    self.intro_time = 10
            self.perform_everything()
            self.switch_next_char()

    def lib(self):
        is_lib2 = self.lib2_available()
        if not is_lib2 and not self.can_cast_lib1():
            return False
        if not self.click_liberation(wait_if_cd_ready=0):
            return False
        self.record_liberation(is_lib2)
        self.f_break()
        return True

    def continue_in_intro(self):
        return self.time_elapsed_accounting_for_freeze(self.last_liber) < 30 and \
            self.time_elapsed_accounting_for_freeze(self.last_perform) < self.intro_time

    def perform_everything(self):
        start = time.time()
        self.should_wait = self.should_wait_for_lib2() or self.should_wait_for_enhance_e()
        if not self.should_wait:
            self.should_wait = self.has_intro and self.liberation_cooldown_left() < 12
        while self.time_elapsed_accounting_for_freeze(start) < 1.2 or (
                self.should_wait and self.time_elapsed_accounting_for_freeze(start) < 3.6):
            self.cycle_start()
            if self.handle_heavy():
                self.f_break()
                start = time.time()
                self.should_wait = self.should_wait_for_lib2()
                self.task.next_frame()
                continue
            if self.intro_lib1_ready() and self.lib():
                start = time.time()
                self.should_wait = self.should_wait_for_lib2()
            elif self.enhance_e_available():
                if self.click_resonance(has_animation=True, send_click=True, animation_min_duration=0.5,
                                        time_out=1.5)[0]:
                    self.record_enhance_e()
                    self.click_echo(time_out=0)
                    self.f_break()
                    self.task.next_frame()
                if (
                        self.intro_lib1_ready() and self.can_cast_lib1() and self.liberation_available()) or self.has_long_action():
                    start = time.time()
                else:
                    self.click(after_sleep=0.01)
                    return
            elif self.lib():
                start = time.time()
                self.should_wait = self.should_wait_for_lib2()
                continue
            else:
                self.click()
            self.cycle_sleep()
    
    def _wait_cycle_skill(self, ready, seconds, normal_attack=False):
        start = time.monotonic()
        retarget_base = getattr(self.task, '_retarget_wait_total', 0.0)
        while (time.monotonic() - start) - (getattr(self.task, '_retarget_wait_total', 0.0) - retarget_base) < seconds:
            if self.task._combat_team_slot() == self.index:
                if ready():
                    return True
                if normal_attack:
                    self.click()
            self.sleep(0.18)
            self.task.next_frame()
        return False

    def perform_25s_cycle(self):
        if self.check_outro() not in LINNAI_NAMES:
            self.continues_normal_attack(2, interval=0.18)
            return self.switch_next_char()
        if not self.task.use_liberation:
            return self.switch_next_char()
        self.record_intro_liberation()
        echo_cast = False
        charged_for_r1 = False
        if not self.liberation_available():
            self.click_echo(time_out=0)
            echo_cast = True
            charge_budget = 6.5 if self.last_liber < 0 else 4.5
            if not self._charge_for_opening_lib(charge_budget):
                self.logger.info('25s rotation: R1 unavailable, applying available enhanced skill before handoff')
                if self.task._combat_team_slot() == self.index and self.enhance_e_available():
                    self._press_enhance_e()
                return self.switch_next_char()
            charged_for_r1 = True
        if not echo_cast:
            self.click_echo(time_out=0)
        if not charged_for_r1 and not self.cycle_lib2_ready():
            self.continues_normal_attack(0.45, interval=0.16)
        self.f_break()
        started_in_lib2 = self.cycle_lib2_ready()
        if not self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):
            self.logger.info('25s rotation: opening liberation unconfirmed')
            return self.switch_next_char()
        self.logger.info(f'25s rotation: {"R2" if started_in_lib2 else "R1"} confirmed')
        self.record_liberation(started_in_lib2)
        self.f_break()
        r2_done = started_in_lib2
        if not started_in_lib2:
            r2_done = self._execute_r1_to_r2()
            if not r2_done:
                icon = self.task.get_box_by_name('box_liberation')
                white_pct = self.task.calculate_color_percentage(text_white_color, icon)
                self.logger.info(
                    f'25s rotation: R2 unavailable (enhanced E={bool(self.enhance_e_available())}, '
                    f'heavy={bool(self.has_long_action())}, R2 icon={self.lib2_available()}, white={white_pct:.3f})'
                )

        judge = next((c for c in self.task.chars if c is not self and hasattr(c, 'con_both')), None)
        con_ready = self.is_con_full()
        if not con_ready and judge:
            judge.con_both_reset()
            self.task.next_frame()
            con_ready = judge.con_both(self, need=1)
        if con_ready:
            self.current_con = 1
            return self.switch_next_char()

        self.click_resonance(send_click=False, time_out=0.6)
        self.continues_normal_attack(1.4, interval=0.18, until_con_full=True)
        if not self.is_con_full():
            self.send_resonance_key()
            if self.get_current_con() >= 0.78:
                self.continues_normal_attack(1.0, interval=0.16, until_con_full=True)
        if judge:
            judge.con_both_reset()
            self.task.next_frame()
            if judge.con_both(self, need=1):
                self.current_con = 1
        return self.switch_next_char()

    def cycle_lib2_ready(self):
        if not self.lib2_available():
            return False
        icon = self.task.get_box_by_name('box_liberation')
        return self.task.calculate_color_percentage(text_white_color, icon) >= 0.06

    def cast_cycle_lib2(self):
        deadline = time.monotonic() + 2.5
        next_press = 0.0
        attempts = 0
        sent = False
        hidden = 0
        while time.monotonic() < deadline:
            visible, _, _ = self.task.in_team()
            slot = self.task._combat_team_slot()
            if slot is not None and slot != self.index:
                return False
            hidden = hidden + 1 if sent and not visible else 0
            if hidden >= 2:
                self.task.in_liberation = True
                return self.click_liberation(click_f=False, wait_if_cd_ready=0)
            if slot == self.index and self.cycle_lib2_ready() and time.monotonic() >= next_press:
                sent = self.task.send_key(self.get_liberation_key(), down_time=0.04) or sent
                attempts += 1
                next_press = time.monotonic() + 0.22
            self.task.next_frame()
        self.logger.info(f'25s rotation: R2 animation unconfirmed after {attempts} presses')
        return False

    def _charge_for_opening_lib(self, max_seconds=4.5):
        """开场或差少量能量时主动用强化E/普通E/重击+普攻补满 R1 能量，避免白白切走。"""
        start = time.monotonic()
        retarget_base = getattr(self.task, '_retarget_wait_total', 0.0)
        e_used = False
        heavy_tried = False
        while (time.monotonic() - start) - (getattr(self.task, '_retarget_wait_total', 0.0) - retarget_base) < max_seconds:
            if self.task._combat_team_slot() == self.index:
                if self.liberation_available():
                    elapsed = time.monotonic() - start
                    self.logger.info(f'25s rotation: R1 charged in {elapsed:.2f}s')
                    return True
                if self.enhance_e_available():
                    self._press_enhance_e()
                    continue
                if not e_used and self.resonance_available():
                    self.click_resonance(send_click=False, time_out=0.6)
                    e_used = True
                    continue
                if not heavy_tried and self.has_long_action():
                    heavy_tried = True
                    self.heavy_wait_highlight_down(time_out=0.8)
                    continue
                self.click()
            self.sleep(0.14)
            self.task.next_frame()
        ready = self.liberation_available()
        if ready:
            self.logger.info(f'25s rotation: R1 charged in {time.monotonic() - start:.2f}s')
        return ready

    def _press_enhance_e(self, max_seconds=1.3):
        """按下强化E（e1/e2），兼容形态切换后图标直接变化而不进冷却的情况。"""
        is_e1 = bool(self.task.find_one('aemeath_e1', threshold=0.7))
        start = time.monotonic()
        next_press = 0.0
        sent = False
        while time.monotonic() - start < max_seconds:
            slot = self.task._combat_team_slot()
            if slot is not None and slot != self.index:
                return False
            cur_e1 = bool(self.task.find_one('aemeath_e1', threshold=0.7))
            cur_e2 = bool(self.task.find_one('aemeath_e2', threshold=0.7))
            if sent and (slot is None or (not cur_e1 and not cur_e2) or (cur_e1 != is_e1)):
                self.sleep(0.18)
                return True
            if time.monotonic() >= next_press:
                sent = self.task.send_key(self.get_resonance_key(), down_time=0.04) or sent
                next_press = time.monotonic() + 0.18
            self.task.next_frame()
        return sent

    def _execute_r1_to_r2(self, max_seconds=12.0):
        """R1 后状态驱动闭环：实时响应强化E、重击蓄力与 R2 就绪，不受波次死亡/卡肉打乱。"""
        start = time.monotonic()
        retarget_base = getattr(self.task, '_retarget_wait_total', 0.0)
        enhance_e_count = 0
        while (time.monotonic() - start) - (getattr(self.task, '_retarget_wait_total', 0.0) - retarget_base) < max_seconds:
            slot = self.task._combat_team_slot()
            if slot is not None and slot != self.index:
                return False
            if self.cycle_lib2_ready():
                if self.cast_cycle_lib2():
                    self.record_liberation(True)
                    self.logger.info('25s rotation: R2 confirmed')
                    return True
            if self.enhance_e_available():
                if self._press_enhance_e():
                    enhance_e_count += 1
                    self.logger.info(f'25s rotation: enhanced E #{enhance_e_count} cast')
                    if enhance_e_count >= 2 and not self.cycle_lib2_ready():
                        if self._hold_for_lib2(2.6, min_hold=1.1):
                            if self.cast_cycle_lib2():
                                self.record_liberation(True)
                                self.logger.info('25s rotation: R2 confirmed')
                                return True
                continue
            if self.has_long_action():
                if self._hold_for_lib2(2.6, min_hold=0.8, stop_when_no_heavy=True):
                    if self.cast_cycle_lib2():
                        self.record_liberation(True)
                        self.logger.info('25s rotation: R2 confirmed')
                        return True
                continue
            self.click()
            self.sleep(0.14)
            self.task.next_frame()
        if self.cycle_lib2_ready() and self.cast_cycle_lib2():
            self.record_liberation(True)
            self.logger.info('25s rotation: R2 confirmed')
            return True
        return False

    def _hold_for_lib2(self, max_hold, min_hold=2.4, stop_when_no_heavy=False):
        down_at = time.monotonic()
        bright_frames = 0
        no_heavy_frames = 0
        self.task.mouse_down()
        try:
            while time.monotonic() - down_at < max_hold:
                self.task.next_frame()
                slot = self.task._combat_team_slot()
                if slot is not None and slot != self.index:
                    return False
                bright_frames = bright_frames + 1 if slot == self.index and self.cycle_lib2_ready() else 0
                held = time.monotonic() - down_at
                if bright_frames >= 2 and held >= min_hold:
                    self.logger.info(f'25s rotation: R2 icon after {held:.2f}s of heavy input')
                    return True
                if stop_when_no_heavy and held >= 0.8:
                    if not self.has_long_action():
                        no_heavy_frames += 1
                        if no_heavy_frames >= 3:
                            return False
                    else:
                        no_heavy_frames = 0
        finally:
            self.task.mouse_up()
        return self.cycle_lib2_ready()

    def prepare_cycle_lib2(self):
        # The heavy attack is buffered through the enhanced E animation.
        deadline = time.monotonic() + 1.4
        next_press = 0.0
        sent = False
        while time.monotonic() < deadline:
            slot = self.task._combat_team_slot()
            if slot is not None and slot != self.index:
                return
            if slot is None or not self.enhance_e_available():
                if sent:
                    break
            elif time.monotonic() >= next_press:
                sent = self.task.send_key(self.get_resonance_key(), down_time=0.04) or sent
                next_press = time.monotonic() + 0.18
            self.task.next_frame()
        else:
            self.logger.info('25s rotation: enhanced E was not confirmed before heavy')
            return
        self._hold_for_lib2(3.8, min_hold=2.9)

    def lib_cd_eminent(self):
        cd = self.task.get_cd('liberation')
        return self.lib1_unlocked() and (0 < cd < 1.5 or self.liberation_available())

    def enhance_e_available(self):
        return self.task.find_one('aemeath_e1', threshold=0.7) or self.task.find_one('aemeath_e2',
                                                                                     threshold=0.7)

    def heavy_wait_highlight_down(self, time_out=1.2):
        self.task.mouse_down()
        try:
            ret = self.task.wait_until(lambda: not self.has_long_action(), time_out=time_out)
        finally:
            self.task.mouse_up()
        self.sleep(0.01)
        return ret

    def handle_heavy(self):
        if not self.has_long_action():
            return False
        prepares_lib2 = self.preparing_lib2()
        if self.heavy_wait_highlight_down():
            if prepares_lib2:
                self.record_heavy_liberation()
            return True
        return False

    def get_switch_priority(self, current_char=None, has_intro=False, target_low_con=False):
        if self.is_in_25s_cycle:
            if current_char and current_char.char_name in LINNAI_NAMES:
                return SwitchPriority.MUST
            else:
                return SwitchPriority.NO
        elif self.should_wait_for_lib2():
            return SwitchPriority.MUST
        return super().get_switch_priority(current_char, has_intro, target_low_con)

    def on_combat_end(self, chars):
        self.switch_other_char()
