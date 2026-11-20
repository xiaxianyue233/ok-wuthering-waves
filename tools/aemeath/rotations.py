import ast
import re


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected source for {old!r}")
    return text.replace(old, new)


def swap_method(source, name, replacement):
    node, = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == name]
    lines = source.splitlines(keepends=True)
    lines[node.lineno - 1:node.end_lineno] = [replacement.rstrip() + '\n']
    return ''.join(lines)


QUICK_SWITCH = '''    def quick_switch(self, target, click_during=False, time_out=None, read_con=False, assume_con=False):
        if target is None:
            return False
        source = self.cur if self.cur is not None else self
        time_out = self.SWITCH_TIME_OUT if time_out is None else time_out
        start = time.time()
        self.switch_press_at = start
        con_full = assume_con or (read_con and self.task.get_current_con() >= 1)
        if not self.task.request_rotation_switch(source, target, time_out, self.SWITCH_KEY_DOWN_TIME):
            self.macro_mark(f'>{target.name[:3]}FAIL')
            return False
        self.hud_seen_at = time.time()
        if target is not source:
            self.handoff(source, target, con_full)
        self.macro_mark(f'>{target.name[:3]}{"^" if con_full else ""}({time.time() - start:.2f})')
        return True
'''


def optimize_switches(source):
    direct_switch_signature = 'def quick_switch(self, target, click_during=False, time_out=None, read_con=False, assume_con=False):'
    if direct_switch_signature in source and 'def handoff(self, from_char, to_char, con_full):' in source:
        source = swap_method(source, 'quick_switch', QUICK_SWITCH)
        if 'def macro_switch(self, target, hold, gap, tag, required=True):' in source:
            start = source.index('    def macro_switch(')
            prefix, rest = source[:start], source[start:]
            end = rest.index('        cost = time.time() - entry\n')
            begin = rest.index('        if target is self.cur:')
            replacement = '''        if target is None:
            if required:
                self.need(False, f'{tag}: switch target not recognized')
            return False
        source = self.cur if self.cur is not None else self
        entry = time.time()
        self.switch_press_at = entry
        soft = entry + hold + gap
        arrived = self.task.request_rotation_switch(source, target, hold + gap + self.SWITCH_EXTRA, hold)
        if arrived:
            self.hud_seen_at = time.time()
            if target is source:
                self.wait_until_time(soft)
                return True
'''
            source = prefix + rest[:begin] + replacement + rest[end:]
    return source


def optimize_index_switch(source):
    signature = 'def switch_to_index(self, index):'
    if signature not in source:
        return source
    methods = [node for node in ast.walk(ast.parse(source))
               if isinstance(node, ast.FunctionDef) and node.name == 'switch_to_index']
    lines = source.splitlines(keepends=True)
    for method in sorted(methods, key=lambda node: node.lineno, reverse=True):
        body = ast.get_source_segment(source, method)
        if (not body.startswith(signature) or 'self.task.send_key(index + 1)' not in body
                or 'self.settle_with_attack(self.SWITCH_SETTLE)' not in body):
            continue
        confirmed_at = ('        self.switch_confirmed_at = time.time()\n'
                        if 'self.switch_confirmed_at = time.time()' in body else '')
        replacement = '''    def switch_to_index(self, index):
        if not 0 <= index < len(self.task.chars):
            return False
        target = self.task.chars[index]
        if not self.task.request_rotation_switch(self, target, self.SWITCH_TIMEOUT):
            return False
''' + confirmed_at + '''        self.settle_with_attack(self.SWITCH_SETTLE)
        return True
'''
        lines[method.lineno - 1:method.end_lineno] = [replacement]
    return ''.join(lines)


def optimize_script(archive, filename, source):
    original = source
    if 'def send_input_left(up):' in source and 'ctypes.windll.user32.SendInput(' in source:
        marker = '    try:\n        inp = _INPUT(type=_INPUT_MOUSE)'
        start = source.index('def send_input_left(up):')
        end = source.index(marker, start)
        source = source[:end] + '    if not up:\n        _pace_press("mouse", "left")\n' + source[end:]
    if 'Hiyuki_Lucilla_Suisui_' in archive and filename == 'Hiyuki.py' and 'def _send_input(inp):' in source:
        source = re.sub(r'(def si_mouse\(button, up\):\n(?:    """[^\n]*\n)?)',
                        r'\1    if not up:\n        _pace_press("mouse", button)\n', source, count=1)
        source = re.sub(r'(def si_key\(vk, up\):\n(?:    """[^\n]*\n)?)',
                        r'\1    if not up:\n        key = chr(vk) if 48 <= vk <= 57 or 65 <= vk <= 90 else vk\n        _pace_press("key", key)\n', source, count=1)
    if '_pace_press(' in source:
        nodes = ast.parse(source).body
        first_import = next(i for i, n in enumerate(nodes) if isinstance(n, (ast.Import, ast.ImportFrom)))
        while isinstance(nodes[first_import], ast.ImportFrom) and nodes[first_import].module == '__future__':
            first_import += 1
        lines = source.splitlines(keepends=True)
        lines.insert(nodes[first_import].lineno - 1, 'from src.combat.InputPacing import before_press as _pace_press\n')
        source = ''.join(lines)
    if filename == 'Hsin.py' and 'def spam_key(' in source and re.search(r'spam_key\([^\n]+interval=0\.06\b', source):
        source = swap_method(source, 'spam_key', '''    def spam_key(self, send, window, interval=None, tag='key', poke=False, presses=None):
        """Retry inside the configured window with enough time to register each press."""
        interval = max(0.16, self.KEY_INTERVAL if interval is None else interval)
        if presses is not None and presses > 0:
            interval = max(interval, window / presses)
        deadline = time.monotonic() + window
        next_click = time.monotonic()
        count = clicks = 0
        while time.monotonic() + 0.04 <= deadline and (presses is None or count < presses):
            sent_at = time.monotonic()
            send()
            count += 1
            next_press = min(deadline, sent_at + interval)
            while (remaining := next_press - time.monotonic()) > 0:
                now = time.monotonic()
                if poke and now >= next_click and remaining >= 0.10:
                    self.click()
                    clicks += 1
                    next_click = now + max(0.16, self.A_INTERVAL)
                self.macro_wait(min(0.02, next_press - time.monotonic()))
        self.macro_mark(f'{tag}(x{count},A x{clicks})')
        return count
''')
        source = re.sub(r'(spam_key\([^\n]+interval=)0\.06\b', r'\g<1>0.16', source)
    if archive == 'Lucy_Mornye_Rebecca_芝士奶酪_1.0.0.zip' and filename == 'Rebecca.py':
        source = replace(source, 'self._fr_click(interval=0.08)', 'self._fr_click(interval=0.16)')
    if archive == 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip' and filename == 'Aemeath.py':
        source = swap_method(source, 'perform_25s_cycle', '''    def _wait_cycle_skill(self, ready, seconds, normal_attack=False):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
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
        if not self.task.use_liberation or not self._wait_cycle_skill(
                lambda: self.enhance_e_available() and self.liberation_available(), 2.5, normal_attack=True):
            self.logger.debug('25s rotation: opening skills unavailable, rotating out')
            return self.switch_next_char()
        self.click_echo()
        self.f_break()
        if not self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):
            return self.switch_next_char()
        self.f_break()
        self.click_resonance(has_animation=True, time_out=1.5)
        if not self._wait_cycle_skill(self.enhance_e_available, 2.0, normal_attack=True):
            return self.switch_next_char()
        self.click_resonance(has_animation=True, time_out=1.5)
        self.handle_heavy()
        if not self._wait_cycle_skill(self.liberation_available, 1.5):
            return self.switch_next_char()
        if not self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):
            return self.switch_next_char()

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
''')
    if archive == 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip' and filename == 'Linnai.py':
        source = swap_method(source, 'send_intro_e', '''    def send_intro_e(self):
        deadline = time.monotonic() + self.INTRO_E_CAP
        next_press = 0.0
        presses = 0
        while time.monotonic() < deadline:
            self.task.next_frame()
            if self.task._combat_team_slot() != self.index:
                continue
            cd = self.task.get_cd('resonance')
            if self.INTRO_E_CD[0] <= cd <= self.INTRO_E_CD[1]:
                self.logger.info(f'linnai intro E confirmed after {presses} presses, cd {cd:.1f}')
                return True
            if presses < 4 and time.monotonic() >= next_press and self.resonance_available():
                self.send_resonance_key()
                presses += 1
                next_press = time.monotonic() + 0.18
        return False
''')
        source = replace(source, '''            self.task.wait_until(self.is_mouse_forte_full, post_action=self.click, time_out=2)
            self.task.mouse_down()
            if self.task.wait_until(lambda: not self.is_mouse_forte_full(), time_out=5):
                self.task.mouse_up()
''', '''            charged = False
            if self.task.wait_until(self.is_mouse_forte_full, post_action=self.click, time_out=2):
                self.task.mouse_down()
                try:
                    charged = self.task.wait_until(lambda: not self.is_mouse_forte_full(), time_out=5)
                finally:
                    self.task.mouse_up()
            if charged:
''')
        source = replace(source, '''            else:
                self.task.mouse_up()
            self.fill_con_before_switch()
''', '''            self.fill_con_before_switch()
''')
    if archive == 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip' and filename == 'Mornye.py':
        source = replace(source, '''        self.task.mouse_down()
        self.sleep(2)
        if not r_cast and self.liberation_available():
            self.task.mouse_up()
''', '''        self.task.mouse_down()
        try:
            self.sleep(2)
        finally:
            self.task.mouse_up()
        if not r_cast and self.liberation_available():
''')
    if source != original:
        compile(source, filename, 'exec')
    return source
