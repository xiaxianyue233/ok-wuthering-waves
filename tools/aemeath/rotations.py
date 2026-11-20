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


ATTACK_QUICK_SWITCH = '''    def quick_switch(self, target, click=False, click_during=None, settle=None, time_out=None,
                     read_con=False, assume_con=False, click_interval=None, click_first=False):
        if target is None or not 0 <= target.index < len(self.task.chars):
            return False
        if self.task.chars[target.index] is not target:
            return False
        source = self.cur if self.cur is not None else self
        time_out = self.SWITCH_TIME_OUT if time_out is None else time_out
        if target is source:
            return self.task.request_rotation_switch(source, target, time_out)
        settle = self.SWITCH_SETTLE if settle is None else settle
        click_during = self.poking if click_during is None else click_during
        click_interval = max(0.16, self.A_INTERVAL if click_interval is None else click_interval)
        start = time.monotonic()
        next_send = start
        next_attack = start
        previous_slot = None
        attempts = 0
        sent = False
        con_full = False
        opening_attacks = int(click_first)
        while time.monotonic() - start < time_out:
            slot = self.task._combat_team_slot()
            now = time.monotonic()
            if slot == target.index == previous_slot and sent:
                self.handoff(source, target, con_full)
                self.macro_mark(f'>{target.name[:3]}{"^" if con_full else ""}({now - start:.2f})')
                if click:
                    self.click()
                    self.macro_mark(f'{target.name[:3]}A')
                self.macro_gap(settle)
                return True
            if slot == source.index == previous_slot:
                # Finish the departing character's attack only while they are visibly on field.
                if opening_attacks and now >= next_attack:
                    self.click()
                    opening_attacks -= 1
                    next_attack = now + click_interval
                elif not opening_attacks and attempts < 3 and now >= next_send:
                    if not attempts:
                        con_full = assume_con or (read_con and bool(source.is_con_full()))
                        self.switch_press_at = time.time()
                    sent = self.task.send_key(target.index + 1, down_time=self.SWITCH_KEY_DOWN_TIME) or sent
                    attempts += 1
                    next_send = time.monotonic() + max(0.42, self.SWITCH_KEY_INTERVAL)
                elif sent and click_during and now >= next_attack:
                    self.click()
                    next_attack = now + click_interval
            previous_slot = slot
            self.task.next_frame()
        self.logger.warning(f'switch to {target.name} timed out after {attempts} attempts')
        self.macro_mark(f'>{target.name[:3]}FAIL')
        return False
'''


def optimize_attack_switch(source):
    signature = ('def quick_switch(self, target, click=False, click_during=None, settle=None, time_out=None,\n'
                 '                     read_con=False, assume_con=False, click_interval=None,\n'
                 '                     click_first=False):')
    if signature not in source or 'untrusted_hits >= self.UNTRUSTED_CONFIRM' not in source:
        return source
    source = swap_method(source, 'quick_switch', ATTACK_QUICK_SWITCH)
    # A fire-and-forget call would otherwise continue the rotation on the outgoing character.
    calls = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Expr)
             and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute)
             and node.value.func.attr == 'quick_switch'
             and isinstance(node.value.func.value, ast.Name) and node.value.func.value.id == 'self']
    lines = source.splitlines(keepends=True)
    for node in sorted(calls, key=lambda node: node.lineno, reverse=True):
        indent = ' ' * node.col_offset
        line = lines[node.lineno - 1]
        lines[node.lineno - 1] = indent + 'if not ' + line[node.col_offset:]
        # Keep existing arguments and comments on multiline calls.
        final = lines[node.end_lineno - 1]
        end = node.end_col_offset
        if node.end_lineno == node.lineno:
            end += len('if not ')
        # AST columns are byte offsets. Convert before slicing a line with Chinese text.
        end = len(final.encode('utf-8')[:end].decode('utf-8'))
        lines[node.end_lineno - 1] = final[:end] + ':' + final[end:]
        lines.insert(node.end_lineno, indent + '    self.task.abort_rotation()\n')
    return ''.join(lines)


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


HIYUKI_SWITCH = '''    def direct_switch(self, assume_intro=False):
        target = self.switch_target()
        if target is None:
            return False
        has_intro = assume_intro or self.wait_con_full()
{wave_wait}        if not self.task.request_rotation_switch(
                self, target, self.LIB_ANIM_WAIT + self.LEAVE_SWITCH_TIMEOUT):
            return False
        self.handoff_to(target, has_intro)
        return True
'''

HIYUKI_WAIT_FOR_WAVE = '''        if not self.wait_for_outro_target():
            return False
'''

HIYUKI_WAVE_GATE = '''
    def wait_for_outro_target(self):
        # Only read enemy and send relock input while Hiyuki's team HUD is stable.
        deadline = time.monotonic() + self.LIB_ANIM_WAIT + self.LEAVE_SWITCH_TIMEOUT
        wave_deadline = None
        next_lock = 0.0
        missing = 0
        previous_slot = None
        while time.monotonic() < deadline:
            self.task.next_frame()
            slot = self.task._combat_team_slot()
            if slot != self.index or slot != previous_slot:
                previous_slot = slot
                missing = 0
                continue
            if self.target_visible():
                return True
            missing += 1
            if missing < self.TARGET_GONE_CONFIRM:
                continue
            now = time.monotonic()
            if wave_deadline is None:
                wave_deadline = now + self.WAVE_WAIT
                deadline += self.WAVE_WAIT
            if now >= wave_deadline:
                return True
            if now >= next_lock:
                self.task.middle_click()
                next_lock = now + self.WAVE_LOCK_INTERVAL
        return False
'''


def optimize_hiyuki_team(archive, filename, source):
    if not archive.startswith('Hiyuki_Lucilla_Suisui_'):
        return source
    if archive in {'Hiyuki_Lucilla_Suisui_楽山_1.0.1.zip', 'Hiyuki_Lucilla_Suisui_楽山_1.1.1.zip'}:
        if filename in {'Hiyuki.py', 'Suisui.py'}:
            source = swap_method(source, 'switch_target', '''    def switch_target(self):
        return next((char for char in self.task.chars
                     if char is not None and char is not self and char.char_name == self.SWITCH_TARGET_NAME), None)
''')
        if filename == 'Hiyuki.py':
            has_wave_gate = archive.endswith('_1.1.1.zip')
            method = HIYUKI_SWITCH.format(wave_wait=HIYUKI_WAIT_FOR_WAVE if has_wave_gate else '')
            if has_wave_gate:
                method += HIYUKI_WAVE_GATE
            source = swap_method(source, 'direct_switch', method)
        elif filename == 'Suisui.py':
            source = replace(source, '        if not self.switch_to_index(target.index):\n',
                             '        if not self.task.request_rotation_switch(self, target, self.DPS_TOUCH_OUT_TIMEOUT):\n')
            source = swap_method(source, 'switch_to_index', '')
            source = swap_method(source, 'dps_touch', '''    def dps_touch(self):
        dps = self.main_dps_teammate()
        if dps is None or dps.char_name != 'char_hiyuki':
            return 'none'
        start = time.monotonic()
        arrived, sent = self.task.try_rotation_switch(self, dps, self.DPS_TOUCH_OUT_TIMEOUT)
        if not arrived:
            # A sent key can still land after the confirmation timeout.
            if sent:
                return 'back'
            before = self.task._combat_team_slot()
            self.task.next_frame()
            if before == self.index == self.task._combat_team_slot():
                return 'out'
            return 'back'
        out_done = time.monotonic()
        if not self.task.request_rotation_switch(dps, self, self.DPS_TOUCH_BACK_TIMEOUT):
            self.logger.warning('suisui: failed to switch back from dps, leave it to the framework')
            return 'back'
        now = time.monotonic()
        self.logger.info(f'suisui: dps touch done in {now - start:.1f}s '
                         f'(out {out_done - start:.2f}s, back {now - out_done:.2f}s)')
        return 'ok'
''')
            start = source.index("            if self.dps_touch() == 'out' and airborne:\n")
            end = source.index('            self.send_echo_key()  # Q\n', start)
            source = source[:start] + '''            touch = self.dps_touch()
            if touch == 'out' and airborne:
                self.logger.info('suisui: still airborne, re-sending E and retrying the touch')
                self.send_resonance_key()
                self.sleep(self.E_LAND_TO_SWITCH, check_combat=False)
                touch = self.dps_touch()
            if touch == 'back':
                return

''' + source[end:]
        elif filename == 'Lucilla.py' and archive.endswith('_1.1.1.zip'):
            source = replace(source,
                             '            self.charge_once(fire_r=self.task.use_liberation and self.e_count + 1 >= target)\n',
                             '''            fire_r = (self.task.use_liberation and self.e_count + 1 >= target
                      and self.task.get_cd('liberation', self.index) <= self.LIBERATION_CD_SKIP)
            self.charge_once(fire_r=fire_r)
''')
            source = replace(source, '''        if not self.task.use_liberation:
            return False
''', '''        if not self.task.use_liberation or not self.liberation_available():
            return False
''')
            source = replace(source, "            if w['off_at'] is None:\n                self.send_liberation_key()\n                sent += 1\n",
                             """            if (w['off_at'] is None and self.task._combat_team_slot() == self.index
                    and self.liberation_available()):
                sent += bool(self.task.send_key(self.get_liberation_key(), down_time=0.04))
""")
            source = replace(source, '                fired_at = self.check_r_fired(w)[1]\n',
                             '                if sent:\n                    fired_at = self.check_r_fired(w)[1]\n')
            source = replace(source, '        last_tap = 0.0\n        # HUD', '        last_tap = 0.0\n        sent = False\n        # HUD')
            source = replace(source, '                    and now - last_tap >= self.LIB_TAP_INTERVAL:\n                self.tap_key_quiet(key)\n',
                             '''                    and now - last_tap >= max(0.16, self.LIB_TAP_INTERVAL) \\
                    and self.task._combat_team_slot() == self.index and self.liberation_available():
                sent = self.tap_key_quiet(key) or sent
''')
            source = replace(source, '            hud, fired_at = self.check_r_fired(w)\n',
                             "            hud, fired_at = self.check_r_fired(w) if sent else (self.task.in_team()[0], None)\n")
            source = replace(source, '        time.sleep(0.01)\n        interaction.send_key_up(vk)\n',
                             '        time.sleep(0.04)\n        interaction.send_key_up(vk)\n')
    elif archive.startswith('Hiyuki_Lucilla_Suisui_进入光明') and filename == 'Hiyuki.py':
        source = swap_method(source, 'direct_switch', '''    def direct_switch(self, slot, assume_intro=False):
        target = self.char_at_slot(slot)
        if target is None or target is self or target.char_name != 'char_suisui':
            return False
        has_intro = assume_intro or self.wait_con_full()
        if not self.task.request_rotation_switch(self, target, self.LIB_ANIM_WAIT + self.LEAVE_SWITCH_TIMEOUT):
            return False
        self.handoff_to(target, has_intro)
        return True
''')
    return source


NAMED_SWITCH_ARCHIVES = {
    'Jiyan_Mortefi_Verina_芝士奶酪_1.0.0.zip',
    'Lucy_Mornye_Rebecca_芝士奶酪_1.0.0.zip',
    'Phoebe_Rover_Zani_芝士奶酪_1.1.1.zip',
}


def optimize_named_switch(archive, source):
    if archive not in NAMED_SWITCH_ARCHIVES:
        return source
    node, = [node for node in ast.walk(ast.parse(source))
             if isinstance(node, ast.FunctionDef) and node.name == '_switch_to']
    method = '    ' + ast.get_source_segment(source, node) + '\n'
    method = replace(method, '        if target is None:\n', '        if target is None or target is self:\n')
    flag_start = method.index('        target.has_intro =')
    flag_end = method.index('        start = time.time()', flag_start)
    flags = method[flag_start:flag_end].rstrip()
    method = method[:flag_start] + method[flag_end:]
    loop = '        while time.time() - start < self.SWITCH_TIMEOUT:\n'
    method = replace(method, loop, '        previous_slot = None\n        sent = False\n\n' + loop)
    read_slot = '''            slot = self.task._combat_team_slot()
            current_index = slot if slot == previous_slot else None
            previous_slot = slot
'''
    if 'untrusted_hits' in method:
        method = replace(method, '        untrusted_hits = 0\n', '')
        method = replace(method, "        team_size = len([c for c in getattr(self.task, 'chars', []) if c is not None])\n", '')
        start = method.index('            try:\n')
        end = method.index('                self.task.in_liberation = False\n', start)
        method = method[:start] + read_slot + '            if sent and current_index == target.index:\n' + method[end:]
        method = replace(method, '            if in_team:\n', '            if current_index == self.index:\n')
        method = replace(method, 'if now - last_send >= self.SWITCH_RETRY:',
                         'if current_index == self.index and now - last_send >= max(0.42, self.SWITCH_RETRY):')
        method = replace(method, ' trusted={trusted}', '')
    else:
        start = method.index('            self.check_combat()\n') + len('            self.check_combat()\n')
        end = method.index('            if in_team and current_index == target.index:\n', start)
        uses_diagnostics = 'last_in_team = in_team' in method[start:end]
        method = method[:start] + read_slot + '            in_team = current_index is not None\n' + (
            '            last_in_team = in_team\n            last_current_index = current_index\n\n'
            if uses_diagnostics else '\n') + method[end:]
        method = replace(method, '            if in_team and current_index == target.index:\n',
                         '            if sent and current_index == target.index:\n')
        method = replace(method, 'if now - last_send >= self.SWITCH_RETRY_INTERVAL:',
                         'if now - last_send >= max(0.42, self.SWITCH_RETRY_INTERVAL):')
    arrived = '            if sent and current_index == target.index:\n'
    method = replace(method, arrived, arrived + '\n'.join('        ' + line for line in flags.splitlines()) + '\n')
    method = replace(method, 'self.task.send_key(target.index + 1)',
                     'sent = self.task.send_key(target.index + 1) or sent')
    return swap_method(source, '_switch_to', method)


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
