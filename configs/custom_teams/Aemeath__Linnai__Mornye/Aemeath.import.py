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
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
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
        if not self._wait_cycle_skill(self.liberation_available, 2.5, normal_attack=True):
            self.logger.info('25s rotation: R1 unavailable, applying available enhanced skill before handoff')
            if self.task._combat_team_slot() == self.index and self.enhance_e_available():
                self.click_resonance(has_animation=True, time_out=1.2)
            return self.switch_next_char()
        self.click_echo(time_out=0)
        if not self.cycle_lib2_ready():
            self.continues_normal_attack(1.1, interval=0.18)
        self.f_break()
        started_in_lib2 = self.cycle_lib2_ready()
        if not self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):
            self.logger.info('25s rotation: opening liberation unconfirmed')
            return self.switch_next_char()
        self.logger.info(f'25s rotation: {"R2" if started_in_lib2 else "R1"} confirmed')
        self.record_liberation(started_in_lib2)
        self.f_break()
        if not started_in_lib2:
            if self._wait_cycle_skill(self.enhance_e_available, 1.2, normal_attack=True):
                self.click_resonance(has_animation=True, send_click=False, time_out=1.5)
            self.continues_normal_attack(1.65, interval=0.18)
            enhanced = self._wait_cycle_skill(self.enhance_e_available, 1.8, normal_attack=True)
            if enhanced and not self.cycle_lib2_ready():
                self.prepare_cycle_lib2()
            lib2_ready = self._wait_cycle_skill(self.cycle_lib2_ready, 1.4)
            if lib2_ready and self.cast_cycle_lib2():
                self.record_liberation(True)
                self.logger.info('25s rotation: R2 confirmed')
            else:
                self.logger.info(f'25s rotation: R2 unavailable (enhanced E={bool(enhanced)}, '
                                 f'R2 icon={self.lib2_available()}, ready={bool(lib2_ready)})')

        self.click_resonance()
        self.continues_normal_attack(2, interval=0.18)
        self.send_resonance_key()
        judge = next((c for c in self.task.chars if c is not self and hasattr(c, 'con_both')), None)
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
        down_at = time.monotonic()
        bright_frames = 0
        self.task.mouse_down()
        try:
            while time.monotonic() - down_at < 5.5:
                self.task.next_frame()
                slot = self.task._combat_team_slot()
                if slot is not None and slot != self.index:
                    return
                bright_frames = bright_frames + 1 if slot == self.index and self.cycle_lib2_ready() else 0
                held = time.monotonic() - down_at
                if bright_frames >= 2 and held >= 2.9:
                    self.logger.info(f'25s rotation: R2 icon after {held:.2f}s of heavy input')
                    return
        finally:
            self.task.mouse_up()

    def lib_cd_eminent(self):
        cd = self.task.get_cd('liberation')
        return self.lib1_unlocked() and (0 < cd < 1.5 or self.liberation_available())

    def enhance_e_available(self):
        return self.task.find_one('aemeath_e1', threshold=0.7) or self.task.find_one('aemeath_e2',
                                                                                     threshold=0.7)

    def heavy_wait_highlight_down(self):
        self.task.mouse_down()
        try:
            ret = self.task.wait_until(lambda: not self.has_long_action(), time_out=1.2)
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
