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
    if 'untrusted_hits >= self.UNTRUSTED_CONFIRM' not in source:
        return source
    method = ATTACK_QUICK_SWITCH
    if 'def quick_switch(self, target, click_during=None, settle=None, time_out=None,' in source:
        if source.count('self._await_switch(') != 1 or 'def _await_switch(' not in source:
            return source
        method = replace(method, 'target, click=False, click_during', 'target, click_during')
        method = replace(method, 'click_first=False', 'click_first=0')
        method = replace(method, '''                if click:
                    self.click()
                    self.macro_mark(f'{target.name[:3]}A')
''', '')
        method = method.rsplit('        return False\n', 1)[0] + '''        if previous_slot is not None and previous_slot == self.task._combat_team_slot():
            self.cur = self.task.chars[previous_slot]
        return False
'''
        source = swap_method(source, '_await_switch', '')
    elif ('def quick_switch(self, target, click=False, click_during=None, settle=None, time_out=None,' not in source
          or '                     click_first=False):' not in source):
        if 'def quick_switch(self, target, click=False, click_during=False, settle=None, time_out=None,' in source:
            method = replace(method, 'click_during=None, settle', 'click_during=False, settle')
            method = replace(method, 'read_con=False, assume_con=False, click_interval=None, click_first=False):',
                             'read_con=False):')
            method = replace(method, '        click_during = self.poking if click_during is None else click_during\n', '')
            method = replace(method, 'max(0.16, self.A_INTERVAL if click_interval is None else click_interval)',
                             'max(0.16, self.M_OPEN_A_INTERVAL)')
            method = replace(method, '        opening_attacks = int(click_first)\n', '        opening_attacks = 0\n')
            method = replace(method, 'assume_con or (read_con and bool(source.is_con_full()))',
                             'read_con and bool(source.is_con_full())')
            method = replace(method, 'self.macro_gap(settle)', 'self.macro_wait(settle)')
        elif ('def quick_switch(self, target, click=False, click_during=None, settle=None, time_out=None,' in source
              and '                     read_con=False, assume_con=False, click_interval=None):' in source):
            method = replace(method, 'click_interval=None, click_first=False):', 'click_interval=None):')
            method = replace(method, '        opening_attacks = int(click_first)\n', '        opening_attacks = 0\n')
            method = replace(method, '            now = time.monotonic()\n',
                             '            if slot is not None:\n                self.hud_seen_at = time.time()\n'
                             '            now = time.monotonic()\n')
        else:
            return source
    source = swap_method(source, 'quick_switch', method)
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


NAMED_SWITCH_TARGET = '''    def switch_target(self):
        return next((char for char in self.task.chars
                     if char is not None and char is not self and char.char_name == self.SWITCH_TARGET_NAME), None)
'''


SUISUI_DPS_TOUCH = '''    def dps_touch(self):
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
'''


def optimize_hiyuki_team(archive, filename, source):
    if archive == 'Hiyuki_Lucilla_Verina_a38999_1.0.0.zip' and filename == 'Hiyuki.py':
        source = replace(source, "SWITCH_TARGET_NAME = 'char_suisui'", "SWITCH_TARGET_NAME = 'char_verina'")
        source = swap_method(source, 'switch_target', NAMED_SWITCH_TARGET)
        return swap_method(source, 'direct_switch', HIYUKI_SWITCH.format(wave_wait=''))
    if archive == '緋穗維_奉眠_1.0.1.zip':
        return optimize_hiyuki_suisui_verina(filename, source)
    if not archive.startswith('Hiyuki_Lucilla_Suisui_'):
        return source
    if archive in {'Hiyuki_Lucilla_Suisui_楽山_1.0.1.zip', 'Hiyuki_Lucilla_Suisui_楽山_1.1.1.zip'}:
        if filename in {'Hiyuki.py', 'Suisui.py'}:
            source = swap_method(source, 'switch_target', NAMED_SWITCH_TARGET)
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
            source = swap_method(source, 'dps_touch', SUISUI_DPS_TOUCH)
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


def optimize_hiyuki_suisui_verina(filename, source):
    if filename not in {'Hiyuki.py', 'Suisui.py', 'Verina.py'}:
        return source
    source = swap_method(source, 'switch_target', NAMED_SWITCH_TARGET)
    if filename == 'Hiyuki.py':
        source = swap_method(source, 'direct_switch',
                             HIYUKI_SWITCH.format(wave_wait=HIYUKI_WAIT_FOR_WAVE) + HIYUKI_WAVE_GATE)
        source = replace(source, 'self.switch_to_index(target.index, self.OPENER_SWITCH_TIMEOUT)',
                         'self.task.request_rotation_switch(self, target, self.OPENER_SWITCH_TIMEOUT)')
    else:
        timeout = 'DPS_TOUCH_OUT_TIMEOUT' if filename == 'Suisui.py' else 'SWITCH_TIMEOUT'
        old_call = 'self.switch_to_index(target.index)'
        new_call = f'self.task.request_rotation_switch(self, target, self.{timeout})'
        expected_calls = 2 if filename == 'Suisui.py' else 1
        if source.count(old_call) != expected_calls:
            raise ValueError(f'Unexpected switch call count in {filename}')
        source = source.replace(old_call, new_call)
        if filename == 'Suisui.py':
            source = swap_method(source, 'dps_touch', SUISUI_DPS_TOUCH)
            start = source.index("            if touch == 'out' and airborne:\n")
            end = source.index('            self.send_echo_key()  # Q\n', start)
            source = source[:start] + """            if touch == 'out' and airborne:
                self.logger.info('suisui: still airborne, re-sending E and retrying the touch')
                self.send_resonance_key()
                self.sleep(self.E_LAND_TO_SWITCH, check_combat=False)
                touch = self.dps_touch()
            if touch == 'back':
                return

""" + source[end:]
    if filename in {'Hiyuki.py', 'Suisui.py'}:
        char = filename.removesuffix('.py').lower()
        start = source.index(f"            self.logger.warning(f'{char}: switch to verina")
        end = source.index('        self.handoff_to(target, False)', start)
        source = source[:start] + '            self.task.abort_rotation()\n' + source[end:]
    return swap_method(source, 'switch_to_index', '')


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


def optimize_axis_handoffs(archive, source):
    if archive in {'Buling_Phrolova_Verina_Desolatehao_1.2.0.zip', '弗卜维施法顺序v1.2.0.zip'}:
        method, = [node for node in ast.walk(ast.parse(source))
                   if isinstance(node, ast.FunctionDef) and node.name == '_axis_switch_to']
        body = '    ' + ast.get_source_segment(source, method) + '\n'
        start = body.index('        slot = target.index + 1\n')
        end = body.index('            self.logger.warning(f\'dpv direct switch failed:', start)
        body = body[:start] + '''        if target is source:
            return self.task.request_rotation_switch(source, target, 2.0)
        if not self.task.request_rotation_switch(source, target, 2.0):
''' + body[end:]
        return swap_method(source, '_axis_switch_to', body)
    if archive == '心锁维矩阵2分4R_Spark_1.0.0.zip' and 'def _switch_to_slot(self, slot):' in source:
        return swap_method(source, '_switch_to_slot', '''    def _switch_to_slot(self, slot):
        if not 1 <= slot <= len(self.task.chars):
            return False
        target = self.task.chars[slot - 1]
        self.has_intro = False
        self.has_sub_dps_intro = False
        self._liberation_available = self.liberation_available()
        self.use_tool_box()
        if not self.task.request_rotation_switch(self, target, self.SWITCH_TIMEOUT):
            self.logger.warning(f'CatPaw 切换到 {slot} 号位超时，阶段计数保持不变。')
            return False
        now = time.time()
        self.last_switch_time = now
        for char in self.task.chars:
            if char is not None:
                char.is_current_char = char is target
        target.last_switch_in_time = now
        return True
''')
    if archive == 'Hsin_Jinhsi_Shorekeeper_阿瞎_1.0.21.zip' and 'def switch_to(self, name, intro=False' in source:
        return swap_method(source, 'switch_to', '''    def switch_to(self, name, intro=False, mode=None, timeout=None):
        target = self.find_char(name)
        if target is None:
            self._pending_switch = None
            return False
        timeout = self.SWITCH_TIMEOUT if timeout is None else timeout
        self._pending_switch = (name, intro, mode)
        if not self.task.request_rotation_switch(self, target, timeout, self.SWITCH_KEY_DOWN):
            return False
        self._pending_switch = None
        if self is target:
            return True
        target.has_intro = intro
        if hasattr(target, 'intro_pending'):
            target.intro_pending = intro
        if mode is not None and hasattr(target, '_entry_mode'):
            target._entry_mode = mode
        self.switch_out(con_full=intro)
        target.is_current_char = True
        target.last_switch_in_time = time.time()
        return True
''').replace('timeout=self.SWITCH_TIMEOUT_OPENER1, force_after_timeout=True)',
             'timeout=self.SWITCH_TIMEOUT_OPENER1)')
    if archive == 'Aemeath_Denia_Mornye_绯华永眠_1.0.0.zip' and 'def switch_to_aemeath(self):' in source:
        return swap_method(source, 'switch_to_aemeath', '''    def switch_to_aemeath(self):
        target = next((char for char in self.task.chars if char is not None
                       and char.char_name == 'char_aemeath'), None)
        if target is None:
            return self.switch_next_char()
        has_intro = self.is_con_full()
        self.has_intro = False
        self.has_sub_dps_intro = False
        self._liberation_available = self.liberation_available()
        self.use_tool_box()
        if not self.task.request_rotation_switch(self, target, 3):
            return False
        now = time.time()
        if has_intro:
            if not hasattr(self.task, 'custom_data'):
                self.task.custom_data = {}
            self.task.custom_data['denia_outro_time'] = now
        for char in self.task.chars:
            if char is not None:
                char.is_current_char = char is target
        target.last_switch_in_time = now
        return True
''')
    if archive == 'Cartethyia_Chisa_Ciaccona_rain-z_1.0.0.zip':
        return swap_method(source, 'switch_to_slot', '''    def switch_to_slot(self, slot):
        if not 1 <= slot <= len(self.task.chars):
            return False
        target = self.task.chars[slot - 1]
        if not self.task.request_rotation_switch(self, target, self.SWITCH_TIMEOUT):
            return False
        self.switch_confirmed_at = time.time()
        return True
''')
    if archive == 'Cartethyia_Chisa_Ciaccona_楽山_1.0.0.zip' and "def quick_switch(self, target, tag='切'):" in source:
        return swap_method(source, 'quick_switch', '''    def quick_switch(self, target, tag='切'):
        if target is None:
            return False
        start = time.perf_counter()
        source = self.cur if self.cur is not None else self
        if not self.task.request_rotation_switch(source, target, self.SWITCH_TIME_OUT):
            self.macro_mark(f'{tag}>{target.name[:3]}FAIL')
            return False
        if source is not target:
            self.handoff(source, target)
        self.macro_mark(f'{tag}>{target.name[:3]}({time.perf_counter() - start:.2f}s)')
        return True
''')
    if archive == '速刷4C_奉眠_1.0.1.zip' and 'def _switch_to(self, char_cls):' in source:
        return swap_method(source, '_switch_to', '''    def _switch_to(self, char_cls):
        target = self.task.has_char(char_cls)
        if target is None or target is self:
            return False
        if not self.task.request_rotation_switch(self, target, self.SWITCH_TIMEOUT):
            self.logger.info(f'Phrolova switch to {char_cls.__name__} failed')
            return False
        for char in self.task.chars:
            if char is not None:
                char.is_current_char = char is target
        return True
''')
    return source


def optimize_combo_handoffs(archive, filename, source):
    if (archive == 'Hsin_Rover_Suisui_心雷穗标准轴_Alchemisttt_1.0.0.zip'
            and filename in {'Hsin.py', 'Rover.py', 'Suisui.py'}):
        return optimize_hsin_rover_suisui_handoffs(filename, source)
    if archive.startswith('Aemeath_Chisa_Denia_楽山') and filename == 'Denia.py':
        return optimize_aemeath_chisa_denia_handoffs(source)
    if archive == 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' and filename == 'Denia.py':
        return optimize_denia_qingxiao_handoffs(source)
    return source


def optimize_hsin_rover_suisui_handoffs(filename, source):
    source = swap_method(source, '_mux_switch', '''    def _mux_switch(self, target, window=None, tag='', settle=True):
        """False allows the original fallback. None means the active role is uncertain."""
        if target is None:
            return False if self.task.request_rotation_switch(self, self, 0.25) else None
        window = self.MUX_WINDOW if window is None else window
        self._mark_busy(window + 1.5)
        start = time.time()
        has_intro = self.task._combat_team_slot() == self.index and self._con_full()
        arrived, sent = self.task.try_rotation_switch(self, target, window)
        self._perf('mux', tag=tag, target=target.index + 1,
                   t=f'{self._elapsed(start):.2f}', ok=int(arrived))
        if arrived:
            if self is not target:
                self._handoff_to(target, has_intro)
            if settle:
                target._settle_with_attack(self.MUX_SETTLE)
            return True
        if not sent and self.task.request_rotation_switch(self, self, 0.25):
            return False
        self.logger.warning(f'xrs {ME} 合轴 {tag} 未确认，暂停当前轮转')
        return None
''')
    source = swap_method(source, '_switch_to_index', '')
    source = swap_method(source, '_switch_out', '''    def _switch_out(self, skip_con=False, mash=False):
        st = team_state(self.task)
        who = st.get('next')
        target = self._char_by_name(who)
        if target is None:
            return self.switch_next_char()
        window = self.ULT_MASH_SWITCH_WINDOW if mash else self.SWITCH_TIMEOUT
        self._mark_busy(window + 1.0)
        if not mash:
            self._wait_team_visible()
        has_intro = not skip_con and self._wait_con_full()
        if not self.task.request_rotation_switch(self, target, window):
            self.logger.warning(f'xrs 直切 {who} 未确认，暂停当前轮转')
            return False
        if self is not target:
            self._handoff_to(target, has_intro)
            target._settle_with_attack(self.SWITCH_SETTLE)
        return True
''')
    target, tag = {'Hsin.py': ('rover', 'b7'), 'Rover.py': ('suisui', 'b4'),
                   'Suisui.py': ('rover', 'b3')}[filename]
    call = f"self._mux_switch({target}, tag='{tag}')"
    source = replace(source, f'if not {call}:', f'if {call} is False:')
    return replace(source, '''            if self._mux_switch(target, window=self.SKIP_SWITCH_WINDOW, tag='skip'):
                return True
''', '''            result = self._mux_switch(target, window=self.SKIP_SWITCH_WINDOW, tag='skip')
            if result is not False:
                return result
''')


def optimize_aemeath_chisa_denia_handoffs(source):
    source = swap_method(source, 'switch_into_lib', '')
    start = source.index('        # 疯狂切达 + 预输入 R。')
    end = source.index("            self.note_lib2()", start)
    source = source[:start] + '''        if not self.quick_switch(self, click_during=False):
            self.task.abort_rotation()
        if self.fire_lib(self, tag='denR2'):
''' + source[end:]
    call = '''        self.switch_out_while_key(self, aem, aem.send_resonance_key,
                                  click=True, read_con=True, tag='>Den+aemE')
'''
    if call in source:
        start = source.index('        # 【切达的瞬间开始连续普攻】')
        end = source.index(call, start) + len(call)
        source = source[:start] + '''        if not self.switch_out_while_key(self, aem, aem.send_resonance_key,
                                         click=True, read_con=True, tag='>Den+aemE'):
            self.task.abort_rotation()
''' + source[end:]
        source = swap_method(source, 'switch_out_while_key', '''    def switch_out_while_key(self, target, source, key_send, click=True,
                             read_con=False, time_out=None, tag=None):
        if target is None or not self.task.request_rotation_switch(source, source, 0.35):
            return False
        con_full = bool(source.is_con_full()) if read_con else False
        key_send()
        timeout = self.SWITCH_TIME_OUT if time_out is None else time_out
        if not self.task.request_rotation_switch(source, target, timeout, self.SWITCH_KEY_DOWN_TIME):
            return False
        self.handoff(source, target, con_full)
        if click:
            self.click()
        self.macro_mark(f'{tag or target.name}{"^" if con_full else ""}')
        return True
''')
    return source


def optimize_denia_qingxiao_handoffs(source):
    start = source.index('        last_key = -100.0\n', source.index('    def _switch(self'))
    end = source.index('        self._release()\n        raise AxisFault(f\'switch', start)
    source = source[:start] + '''        next_key = start
        previous_slot = None
        attempts = 0
        sent = False
        while time.monotonic() - start < self.LIMIT['switch']:
            slot = self.task._combat_team_slot()
            now = time.monotonic()
            if slot == target.index == previous_slot and sent:
                self._commit_switch(source, target, con_full, start, 2, prehold,
                                    outro_echo=outro_echo)
                return
            if slot == source.index == previous_slot and attempts < 3 and now >= next_key:
                if attack_while_waiting and not sent:
                    con_full = self._full_con(source)
                    self._attack(fast=True)
                accepted = self.task.send_key(str(target.index + 1), down_time=self.FAST_DOWN)
                sent = accepted or sent
                attempts += 1
                next_key = time.monotonic() + switch_retry_interval()
                if accepted and prehold and not self._holding:
                    self.task.mouse_down()
                    self._holding = True
                    self._mark('Qingxiao-preinput-A', input='hold', during_intro=True)
            previous_slot = slot
            self._fast_tick()
''' + source[end:]
    source = swap_method(source, '_switch_denia_r1', '''    def _switch_denia_r1(self, source_name='Qingxiao'):
        if (source_name not in ('Qingxiao', 'Mornye') or self.cur.name != source_name
                or self.axis_state().denia_form != 'white'):
            raise AxisFault(f'Opening R1 requires {source_name} -> white Denia')
        self._switch(self.name)
        self._cast_r(form='R1')
        self._until(self._denia_r1_black, self.LIMIT['R_ready'], 'Denia entry R1 black form')
''')
    return 'from src.combat.InputPacing import switch_retry_interval\n\n' + source


def ensure_qingxiao_opener_airborne(archive, filename, source):
    if archive != 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' or filename != 'Denia.py':
        return source
    return replace(source, '        self._opener_morn_e_z2(mor)\n',
                   '        self._opener_morn_air_ready(mor)\n        self._opener_morn_e_z2(mor)\n')


def use_builtin_on_qingxiao_failure(archive, filename, source):
    if archive != 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' or filename != 'Denia.py':
        return source
    return replace(source, '''            self.logger.warning(f'QDM: {exc}; native rotation for the rest of this battle')
            self._reconcile()
''', '''            if hasattr(self.task, 'fall_back_to_builtin_rotation'):
                self.task.abort_rotation(str(exc))
            else:
                self.logger.warning(f'QDM: {exc}; native rotation for the rest of this battle')
                self._reconcile()
''')


def recover_qingxiao_opener_heavy(archive, filename, source):
    if archive != 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' or filename != 'Denia.py':
        return source
    return replace(source, '''        if mor.has_cd('resonance'):
            raise AxisFault('Opening Mornye E already on cooldown before paired input')
''', '''        if mor.has_cd('resonance'):
            if not mor.on_air():
                raise AxisFault('Opening Mornye lost airborne state before Z2')
            self._mark('Mornye-opener-Z2-recovery', acknowledgement='E-on-cooldown-charge-before-Z2')
            self._morn_heavy(mor)
            return
''')


def recover_qingxiao_held_entry(archive, filename, source):
    if archive != 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' or filename != 'Denia.py':
        return source
    start = source.index('            # A preheld Z1')
    end = source.index('        else:\n            self._until(lambda: self._label(label), cap', start)
    source = source[:start] + '''            # A valid entry hold can already be in Z1 or its follow-up.
            # A stable normal glyph after the intro allows one bounded reset.
            successor = 0
            normal_since = None
            h1_frames = 0
            recovery_attacks = 0
            recovering = False
            start = time.monotonic()
            next_attack = start
            while time.monotonic()-start < cap:
                now = time.monotonic()
                visible, index, count = self._hud()
                if visible and count == 3 and index != self.cur.index:
                    raise AxisFault(tag + ' ready: lost on-field Qingxiao')
                on_field = visible and count == 3 and index == self.cur.index
                h1 = on_field and self._label(label)
                h1_frames = h1_frames + 1 if h1 else 0
                if h1_frames >= (self.FRAME_CONFIRM if recovering else 1):
                    break
                h2 = on_field and self._label(Labels.qingxiao_h2)
                enhanced = on_field and qing_enhanced_normal_visible(self.task.frame)
                successor = successor+1 if h2 or enhanced else 0
                if successor >= self.FRAME_CONFIRM:
                    self._mark(tag, acknowledgement=('H2-successor' if h2 else
                                                     'enhanced-normal-successor'))
                    if keep_held and not self._holding:
                        self.task.mouse_down()
                        self._holding = True
                    elif not keep_held:
                        self._release()
                    return
                if fill and on_field and not (h1 or h2 or enhanced) and qing_normal_visible(self.task.frame):
                    if normal_since is None:
                        normal_since = now
                    if not recovering and now-normal_since >= .75:
                        self._release()
                        recovering = True
                        next_attack = now + self.A_INTERVAL
                        self._mark(tag+'-entry-recovery', input='release-stale-hold')
                    elif (recovering and recovery_attacks < 4 and now >= next_attack
                          and now-normal_since >= self.A_INTERVAL):
                        self._attack()
                        recovery_attacks += 1
                        next_attack = now + self.A_INTERVAL
                        self._mark(tag+'-entry-recovery', input='normal', attempt=recovery_attacks)
                else:
                    normal_since = None
                self._fast_tick()
            else:
                raise AxisFault(tag+' ready: no H1 or H2/enhanced-normal successor during held entry')
''' + source[end:]
    return replace(source, '''        if already_held:
            if not self._holding:
                raise AxisFault(tag + ': expected continuous held A')
        else:
            self.task.mouse_down()
            self._holding = True
        self._mark(tag + '-input')
''', '''        if not self._holding:
            if already_held and label != Labels.qingxiao_h1:
                raise AxisFault(tag + ': expected continuous held A')
            self.task.mouse_down()
            self._holding = True
        self._mark(tag + '-input')
''')


def recover_mornye_airborne_handoff(archive, filename, source):
    if archive != 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' or filename != 'Denia.py':
        return source
    start = source.index('    def _morn_intro_z2(')
    end = source.index('    def _morn_pair_inputs(', start)
    heavy = source[start:end]
    heavy = replace(heavy, '''        armed_peak = None
''', '''        armed_peak = None
        field_frames = 0
        full_frames = 0
        regripped = False
''')
    heavy = replace(heavy, '''                fill = self._morn_fill(mor, True)
''', '''                on_field = self.task._combat_team_slot() == mor.index
                field_frames = field_frames + 1 if on_field else 0
                fill = self._morn_fill(mor, True)
                ready = (on_field and now-start >= 1.5 and not regripped
                         and mor.on_air() and self._morn_full(mor, True))
                full_frames = full_frames + 1 if ready else 0
                if full_frames >= self.FRAME_CONFIRM:
                    # Replace an entry press swallowed during intro recovery.
                    self._release()
                    self.task.mouse_down()
                    self._holding = True
                    regripped = True
                    self._mark('Mornye-Z2-retry', input='regrip-after-confirmed-full')
''')
    heavy = replace(heavy, '''            raise AxisFault('Mornye intro heavy post-E resource/state transition not observed')
''', '''            if field_frames >= self.FRAME_CONFIRM:
                # E is already confirmed. Let the caller perform the planned
                # switch without crediting the unconfirmed heavy.
                self._mark('Mornye-Z2-unconfirmed', action='continue-to-Denia',
                           regripped=regripped, resource_peak=armed_peak, fill=fill)
                return
            raise AxisFault('Mornye intro heavy post-E resource/state transition not observed')
''')
    source = source[:start] + heavy + source[end:]
    switch_start = source.index('    def _switch(self,')
    switch_end = source.index('    def _switch_denia_r1(', switch_start)
    handoff = source[switch_start:switch_end]
    handoff = replace(handoff, '''        next_key = start
''', '''        next_key = start
        airborne_mornye = source.name == 'Mornye' and source.on_air()
''')
    handoff = replace(handoff, '''                next_key = time.monotonic() + switch_retry_interval()
''', '''                next_key = time.monotonic() + switch_retry_interval()
                if airborne_mornye and attempts == 2:
                    next_key = max(next_key, start + self.LIMIT['switch'] - 1.5)
''')
    return source[:switch_start] + handoff + source[switch_end:]


def keep_qingxiao_echo_relay_moving(archive, filename, source):
    if archive != 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' or filename != 'Denia.py':
        return source
    start = source.index('    def _buffer_outro_echo(')
    end = source.index('    def _commit_switch(', start)
    buffer = source[start:end]
    buffer = replace(buffer, 'def _buffer_outro_echo(self, source):',
                     'def _buffer_outro_echo(self, source, relay=False):')
    buffer = replace(buffer, "        while time.monotonic() - start < self.LIMIT['outro_Q']:",
                     "        limit = .65 if relay else self.LIMIT['outro_Q']\n"
                     "        while time.monotonic() - start < limit:")
    buffer = replace(buffer, '                if now-last_key >= self.FAST_REPEAT:',
                     '                if now-last_key >= self.FAST_REPEAT and (not relay or presses < 3):')
    buffer = replace(buffer, """        raise AxisFault(f'{source.name} outro Q: no confirmed echo CD after {presses} inputs '
                        f'in {self.LIMIT["outro_Q"]:.2f}s')
""", """        if relay:
            return {'presses': presses, 'gap': 0, 'ack': 'not-confirmed',
                    'wait_ms': round((time.monotonic()-start)*1000, 1)}
        raise AxisFault(f'{source.name} outro Q: no confirmed echo CD after {presses} inputs '
                        f'in {limit:.2f}s')
""")
    source = source[:start] + buffer + source[end:]
    return replace(source, '        echo = self._buffer_outro_echo(qing)\n',
                   '        echo = self._buffer_outro_echo(qing, relay=True)\n')


def hand_off_mornye_without_full_concerto(archive, filename, source):
    if archive != 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' or filename != 'Denia.py':
        return source
    source = replace(source, '''        if intro:
            self._until(lambda: self._full_con(source), self.LIMIT['intro_con'],
                        f'{source.name} concerto for {name}', attack=fill)
''', '''        intro_timeout = None
        if intro:
            try:
                self._until(lambda: self._full_con(source), self.LIMIT['intro_con'],
                            f'{source.name} concerto for {name}', attack=fill)
            except AxisFault as exc:
                if (source.name != 'Mornye' or name != 'Qingxiao'
                        or self.task._combat_team_slot() != source.index):
                    raise
                intro_timeout = exc
                prehold = False
                echo = False
                self._mark('Mornye-concerto-unconfirmed', action='switch-then-use-built-in')
''')
    return replace(source, '''                self._commit_switch(source, target, con_full, start, 2, prehold,
                                    outro_echo=outro_echo)
                return
''', '''                self._commit_switch(source, target, con_full, start, 2, prehold,
                                    outro_echo=outro_echo)
                if intro_timeout is not None:
                    raise intro_timeout
                return
''')


def confirm_workshop_handoffs(archive, filename, source):
    if archive == 'Brant_Changli_Lupa_楽山_1.0.0.zip' and filename == 'Changli.py':
        return confirm_lupa_opener(source)
    if archive == 'Cantarella_Galbrena_Phrolova_EEEEEEEEdison_1.1.0.zip':
        if filename in {'Cantarella.py', 'Galbrena.py', 'Phrolova.py'}:
            return confirm_held_heavy_handoff(source)
    if archive == '心卜雷_亦_1.0.0.zip' and filename == 'Hsin.py':
        return confirm_rover_recovery(source)
    if archive == 'Chisa_Hiyuki_Lucilla_coyomii_1.0.0.zip' and filename == 'Hiyuki.py':
        return confirm_hiyuki_chisa_lucilla_handoffs(source)
    if archive == 'Chisa_Suisui_Yangyang__Xuanling_楽山_2.0.0.zip' and filename == 'YangYangSp.py':
        return confirm_yangyang_macro_switch(source)
    if archive == 'Mortefi_Suisui_Yangyang__Xuanling_凡衡_1.0.0.zip' and filename == 'YangYangSp.py':
        source = confirm_yangyang_macro_switch(source)
        source = replace(source, '秧千穗切人未确认', '秧秧工坊切人未确认')
        return replace(source, '''        """Wait for a confirmed switch, then preserve the remainder of the authored gap."""
        source = self.cur if self.cur is not None else self
''', '''        """Wait for a confirmed switch, then preserve the remainder of the authored gap."""
        if target is None:
            self.logger.warning('宏表中的可选切人目标未编入本队，保留当前节奏')
            return False
        source = self.cur if self.cur is not None else self
''')
    if archive == 'Chixia_Hiyuki_Youhu_楽山_1.0.0.zip' and filename in {'Chixia.py', 'Youhu.py'}:
        return confirm_hiyuki_return(source)
    if archive == 'Cartethyia_Ciaccona_Rover_楽山_1.0.1.zip' and filename == 'Cartethyia.py':
        return confirm_cartethyia_a4_handoff(source)
    if (archive in {'Cartethyia_Chisa_Ciaccona_宇哥哥_1.0.0.zip', 'Cartethyia_Chisa_Ciaccona_楽山_1.0.0.zip'}
            and filename == 'Cartethyia.py'):
        return confirm_cartethyia_macro_tokens(source)
    if (archive in {'Aemeath_Lynae_Mornye_楽山_1.1.0.zip', 'Aemeath_Lynae_Mornye_楽山_2.0.0.zip'}
            and filename == 'Mornye.py'):
        return confirm_mornye_linnai_handoffs(source)
    if archive in {'2弗维速刷boss_琉璃_1.0.0.zip', 'Chixia_Phrolova_Verina_琉璃_1.0.1.zip'} and filename == 'Verina.py':
        return confirm_verina_phrolova_handoff(source)
    if (archive in {'Aemeath_Cartethyia_Denia_なななのです_1.1.0.zip', 'Aemeath_Cartethyia_Denia_なななのです_1.1.1.zip'}
            and filename == 'Denia.py'):
        return confirm_denia_combat_end(source)
    return source


def confirm_lupa_opener(source):
    source = swap_method(source, 'switch_with_lib_preinput', '')
    source = replace(source, '''            self.open_1_changli(br)
''', '''            if not self.open_1_changli(br):
                self.task.abort_rotation('三火开场第一段切人未确认')
''')
    source = replace(source, '''        self.press_e_then_switch(self, lu, self.O_CL_E_WINDOW, self.O_CL_E_TO_SWITCH,
                                 interval=self.O_CL_E_INTERVAL, tag='cl1E')
''', '''        if not self.press_e_then_switch(self, lu, self.O_CL_E_WINDOW, self.O_CL_E_TO_SWITCH,
                                        interval=self.O_CL_E_INTERVAL, tag='cl1E'):
            return False
''')
    source = replace(source, '            how = self.open_2_brant(lu)\n            self.open_3_lupa_r(how)\n',
                     '            self.open_2_brant(br, lu)\n            self.open_3_lupa_r(lu)\n')
    source = replace(source, '''    def open_2_brant(self, lu):
''', '''    def open_2_brant(self, br, lu):
''')
    start = source.index('        """', source.index('    def open_2_brant'))
    end = source.index('        self.poking = False', start)
    source = source[:start] + '''        """Keep Brant's grapple held through the confirmed switch to Lupa."""
        if not self.task.request_rotation_switch(br, br, .35):
            self.task.abort_rotation('三火开场船长未在场')
''' + source[end:]
    start = source.index('            how = self.switch_with_lib_preinput(')
    end = source.index('        if fired:\n', start)
    return source[:start] + '''            if not self.task.request_rotation_switch(br, lu, self.SWITCH_TIME_OUT,
                                                     self.SWITCH_KEY_DOWN_TIME):
                self.task.abort_rotation('三火开场船长切露帕未确认')
            self.handoff(br, lu, False)
        finally:
            self.release_attack()
            self.macro_mark('br2松开A')

    def open_3_lupa_r(self, lu):
        """Use liberation after Lupa is confirmed, then attempt her enhanced E."""
        self.poking = False
        fired = self.fire_lib(lu, tag='lu3R')
''' + source[end:]


def confirm_held_heavy_handoff(source):
    start = source.index('    def _switch_holding(self, target):')
    end = source.index('        self.task.in_liberation = False', start)
    return source[:start] + '''    def _switch_holding(self, target):
        """Preserve the heavy attack preinput through a confirmed ordinary switch."""
        tag = self._node or '-'
        start = time.time()
        switched = False
        try:
            if not self.task.request_rotation_switch(self, self, .35):
                self.task.abort_rotation(f'{tag}: held attack source not confirmed')
            if self.is_con_full():
                self._raw_logger.warning(f'[{tag.upper()}] fallback: framework_switch reason=con_full')
                return False
            switched = self.task.request_rotation_switch(self, target, 1.0)
            if not switched:
                self.task.abort_rotation(f'{tag}: held attack destination not confirmed')
        finally:
            if not switched:
                self.task.mouse_up()
''' + source[end:]


def confirm_rover_recovery(source):
    source = swap_method(source, 'lei_force_main', '''    def lei_force_main(self, tag='战斗结束'):
        if not self.LEI_MAIN_ON_COMBAT_END:
            return False
        return self.force_switch(self.teammate('Rover'), tag, wait=self.LEI_MAIN_WAIT)
''')
    source = swap_method(source, 'force_switch', '''    def force_switch(self, target, tag, wait=None):
        if target is None:
            return False
        source = self.cur if self.cur is not None else self
        wait = self.FORCE_SWITCH_WAIT if wait is None else wait
        if not self.task.request_rotation_switch(source, target, wait, self.SWITCH_KEY_DOWN_TIME):
            self.logger.warning(f'{tag}: {target.name}未确认到场')
            return False
        if source is not target:
            self.handoff(source, target, False)
        self.macro_mark(f'>{target.name[:3]}(确认)')
        return True
''')
    source = swap_method(source, 'switch_or_force', '''    def switch_or_force(self, target, tag, **kw):
        if self.quick_switch(target, **kw) or self.force_switch(target, tag):
            return True
        self.task.abort_rotation(f'{tag}: 雷主未确认到场')
''')
    return replace(source, '''        # 【切人失败不再放弃整圈】(用户 2026-10-08): 改成"正常切 -> 不行就按时间强切继续"。
        # 抛 MacroBroken 会让整圈重来, 重开时人还在卜灵身上 -> 又攒卦又重击 -> 被电。
''', '''        # 重试仍未确认雷主到场时，由内置轴接管本场。
''')


def confirm_hiyuki_chisa_lucilla_handoffs(source):
    start = source.index('        self.task.next_frame()\n', source.index('    def axis_switch('))
    end = source.index('        if source is target:', start)
    source = source[:start] + '''        self.task.next_frame()
        slot = self.task._combat_team_slot()
        source = self.task.chars[slot] if slot is not None else self.task.get_current_char()
        if not self.task.request_rotation_switch(source, source, self.SWITCH_TIMEOUT):
            self.task.abort_rotation(f'CHL: source before {target.name} was not confirmed')
''' + source[end:]
    start = source.index('        # 普通切人也可能自然触发变奏', start)
    end = source.index('                source.switch_out(con_full=con_full)', start)
    source = source[:start] + '''        deadline = time.monotonic() + self.SWITCH_TIMEOUT
        next_send = 0.0
        previous_slot = source.index
        sent = False
        attempts = 0
        con_full = False
        while time.monotonic() < deadline:
            self.task.next_frame()
            slot = self.task._combat_team_slot()
            if sent and slot == target.index == previous_slot:
''' + source[end:]
    start = source.index('            if intro and switch_sent and not inside:', start)
    end = source.index('\n    def ', start)
    source = source[:start] + '''            if slot == source.index == previous_slot and attempts < 3 and time.monotonic() >= next_send:
                if attack_handoff is not None:
                    send_at, release_attack = attack_handoff[:2]
                    if len(attack_handoff) > 2:
                        attack_handoff[2](send_at)
                    else:
                        self.axis_wait(max(0.0, send_at - time.time()), combat_check=False)
                    self.task.next_frame()
                    slot = self.task._combat_team_slot()
                    if slot != source.index:
                        self.task.abort_rotation(f'CHL: source changed before switching to {target.name}')
                con_full = self.axis_con_full(source)
                sent_at = time.time()
                sent = self.task.send_key(target.index + 1) or sent
                attempts += 1
                next_send = time.monotonic() + switch_retry_interval()
                if attack_handoff is not None:
                    release_attack(sent_at)
                    attack_handoff = None
            previous_slot = slot
        self.task.abort_rotation(f'CHL: switch from {source.name} to {target.name} was not confirmed')
''' + source[end:]
    source = replace(source, '''                # 预输入按住 E：以"到场"为起点排定松手时刻；松手可以发生在入场冻结内部。
                release_at = None
                if (preinput_hold is not None
                        and getattr(self.task, '_chl_lucila_e_hold_key', None)):
                    release_at = arrive_at + float(preinput_hold)
                    self.axis_mark(f'switch pre-input E held; release at arrive+{preinput_hold:.2f}s')
''', '''                release_at = None
                if preinput_hold is not None:
                    self.axis_key_hold_begin(target.get_resonance_key(), '05 Lucilla arrival E')
                    release_at = time.time() + float(preinput_hold)
''')
    source = replace(source, '''        if (self.LUCILA_E_PREINPUT
                and not getattr(self.task, '_chl_lucila_e_hold_key', None)
                and not getattr(self.task, '_chl_lucila_e_preinput_done', False)):
            self.axis_key_hold_begin(chisa.get_resonance_key(), '04 Chisa enhanced E')
''', '')
    source = replace(source, '''        # E预输入由axis_switch按到场时刻安排释放，不在此重复按下。
        hold = None
        if (self.LUCILA_E_PREINPUT
                and getattr(self.task, '_chl_lucila_e_hold_key', None)):
            hold = self.LUCILA_E_HOLD
            self.axis_mark(f'05 switch to Lucilla with E held; release at arrive+{hold:.2f}s')
''', '''        hold = self.LUCILA_E_HOLD if self.LUCILA_E_PREINPUT else None
''')
    source = replace(source, '''            from src.task.BaseCombatTask import NotInCombatException
            if isinstance(exc, NotInCombatException):
''', '''            from src.task.BaseCombatTask import NotInCombatException, RotationHandoffFailed
            if isinstance(exc, (NotInCombatException, RotationHandoffFailed)):
''')
    source = replace(source, '''        inside, index, _ = self.task.in_team()
        if not inside or index != char.index:
            return None
        char.current_con = 0
''', '''        if self.task._combat_team_slot() != char.index:
            return None
        char.current_con = 0
''')
    # A masked HUD has no concerto reading. Wait without sending filler A.
    source = replace(source, '''            self.axis_recovery_check()
            if lucilla_heavy:
''', '''            self.axis_recovery_check()
            if con is None:
                self.axis_wait(0.03)
                continue
            if lucilla_heavy:
''')
    return 'from src.combat.InputPacing import switch_retry_interval\n\n' + source


def confirm_hiyuki_return(source):
    source = replace(source, 'RETURN_KEY_INTERVAL = 0.12\n', '')
    return swap_method(source, 'return_to_hiyuki', '''def return_to_hiyuki(char):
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
''')


def confirm_cartethyia_a4_handoff(source):
    source = swap_method(source, 'wait_sword2', '''    def wait_sword2(self, cap=None, tag='神权剑'):
        cap = self.SWORD2_POLL_CAP if cap is None else cap
        start = time.monotonic()
        next_click = start
        previous_slot = self.index
        absent_seen = False
        sword_frames = 0
        while time.monotonic() - start < cap:
            self.task.next_frame()
            slot = self.task._combat_team_slot()
            now = time.monotonic()
            if slot == self.index == previous_slot:
                if not self.sword2_probe():
                    absent_seen = True
                    sword_frames = 0
                elif absent_seen and now - start >= self.SWORD2_MIN_A:
                    sword_frames += 1
                    if sword_frames >= 2:
                        self.macro_mark(f'{tag}(出,{now-start:.2f}s)')
                        return True
                if not sword_frames and now >= next_click:
                    self.click()
                    next_click = now + self.A_INTERVAL
            else:
                sword_frames = 0
                absent_seen = False
            previous_slot = slot
        self.macro_mark(f'{tag}(未确认)')
        return False
''')
    return swap_method(source, 'switch_on_a4_launch', '''    def switch_on_a4_launch(self, target, cap=None, tag='A4交棒'):
        """Hand off before Rover's aerial sequence, with a grounded recovery if needed."""
        if not self.task.request_rotation_switch(self, self, .35):
            self.task.abort_rotation(f'{tag}: 卡提希娅未确认在场')
        con_full = bool(self.is_con_full())
        launched = self.wait_sword2(cap=cap)
        self.macro_wait(self.CART_A4_SWORD_TO_SWITCH)
        if not self.quick_switch(target, assume_con=con_full, click_during=False):
            self.task.abort_rotation(f'{tag}: 风主未确认到场')
        if not launched:
            self.rover_needs_lift = True
            self.macro_mark(f'{tag}: 风主自行升空')
        return True
''')


def confirm_verina_phrolova_handoff(source):
    start = source.index('    def switch_next_char(')
    end = source.index('        if target_char is not None:', start)
    source = source[:end] + '''        if target_char is not None:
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

''' + source[source.index('        super().switch_next_char(', end):]
    return source


def confirm_denia_combat_end(source):
    return swap_method(source, 'on_combat_end', '''    def on_combat_end(self, chars):
        """Leave Aemeath on field for the next opener after a confirmed switch."""
        aemeath = self.aemeath()
        if aemeath is None:
            return super().on_combat_end(chars)
        if not self.task.request_rotation_switch(self, aemeath, 2.0):
            self.logger.warning('combat end, return to Aemeath unconfirmed')
            return
        self.is_current_char = False
        aemeath.is_current_char = True
        self.logger.info('combat end, confirmed return to Aemeath')
''')


def confirm_cartethyia_macro_tokens(source):
    source = replace(source, 'def press_down(self, token, char_by_token):',
                     'def press_down(self, token, char_by_token, switch_hold=.04):')
    start = source.index('        elif token in SWITCH_TOKENS:', source.index('    def press_down('))
    end = source.index('        else:\n', start)
    source = source[:start] + '''        elif token in SWITCH_TOKENS:
            target = char_by_token.get(token)
            source = self.cur if self.cur is not None else self
            if not self.task.request_rotation_switch(source, target, 2.0, switch_hold):
                self.task.abort_rotation(f'卡夏千切人未确认 {token}')
            if target is not source:
                self.handoff(source, target)
            return
''' + source[end:]
    start = source.index('        elif token in SWITCH_TOKENS:', source.index('    def press_up('))
    end = source.index('        else:\n', start)
    source = source[:start] + '''        elif token in SWITCH_TOKENS:
            return
''' + source[end:]
    source = replace(source, '''        self.press_down(token, chars)
        self.macro_wait(max(hold, self.MIN_KEY_HOLD))
        self.press_up(token, chars)
''', '''        hold = max(hold, self.MIN_KEY_HOLD)
        self.press_down(token, chars, switch_hold=hold)
        if token in SWITCH_TOKENS:
            self.sleep_until(down + hold)
        else:
            self.macro_wait(hold)
        self.press_up(token, chars)
''')
    return replace(source, '''            self.press_down(token, chars)
            worst = max(worst, lag)
''', '''            self.press_down(token, chars, switch_hold=max(self.MIN_KEY_HOLD, up_at - down_at))
            if token in SWITCH_TOKENS:
                t0 += max(0.0, time.perf_counter() - (down_at + hold + gap))
            worst = max(worst, lag)
''')


def confirm_mornye_linnai_handoffs(source):
    start = source.index('    def send_lib_until_animation(')
    end = source.index('\n    def ', start + 1)
    liberation = source[start:end]
    first = liberation.index('            in_team = self.task.in_team()[0]')
    last = liberation.index('            # 【发一阵还没出去', first)
    liberation = liberation[:first] + '''            slot = self.task._combat_team_slot()
            if slot != char.index:
                if slot is not None:
                    return False
                if sent and seen_hud and not self.task.in_team()[0]:
                    return True
                self.task.next_frame()
                continue
            seen_hud = True
''' + liberation[last:]
    source = source[:start] + liberation + source[end:]
    source = swap_method(source, 'mornye_r_rise_into_linnai_r', '''    def mornye_r_rise_into_linnai_r(self, linnai, send_r=True, pre_wait=None,
                                    already_holding=False, hold_through_lib=False,
                                    lib_after_switch=False, switch_to=None,
                                    click_with_r=False):
        """Preserve the heavy preinput and use Lynae's R after confirmed arrival."""
        complete = False
        try:
            if not self.task.request_rotation_switch(self, self, self.RISE_SWITCH_TIME_OUT):
                self.task.abort_rotation('爱琳莫开场：莫宁未确认在场')
            started = time.time()
            if send_r:
                if not self.send_lib_until_animation(self, tag='morR', click=click_with_r):
                    self.task.abort_rotation('爱琳莫开场：莫宁解放未确认')
                self.record_liberation_use()
                self.macro_wait(self.M_R_TO_PREHOLD)
            elif pre_wait:
                self.macro_wait(pre_wait)
            if not already_holding:
                self.task.mouse_down()
                self.holding_attack = True
            if not self.task.request_rotation_switch(self, linnai, self.RISE_SWITCH_TIME_OUT,
                                                     self.SWITCH_KEY_DOWN_TIME):
                self.task.abort_rotation('爱琳莫开场：琳奈未确认到场')
            self.handoff(self, linnai, False)
            if not self.send_lib_until_animation(linnai, tag='linR'):
                self.task.abort_rotation('爱琳莫开场：琳奈解放未确认')
            linnai.record_liberation_use()
            if not hold_through_lib:
                self.release_attack()
                self.click()
            if not self.task.request_rotation_switch(linnai, linnai, self.LIB_ANIM_TIME_OUT):
                self.task.abort_rotation('爱琳莫开场：琳奈解放后未确认在场')
            self.add_freeze_duration(started, time.time() - started)
            complete = True
            return True
        finally:
            if not complete:
                self.release_attack()
''')
    source = swap_method(source, 'mornye_burst_into_linnai', '''    def mornye_burst_into_linnai(self, linnai):
        """Use R and Q on Mornye, then hand off after the animation."""
        try:
            if not self.task.request_rotation_switch(self, self, self.LOOP_BURST_TIME_OUT):
                self.task.abort_rotation('爱琳莫循环：莫宁未确认在场')
            started = time.time()
            if self.send_lib_until_animation(self, tag='morR'):
                self.record_liberation_use()
                if not self.task.request_rotation_switch(self, self, self.LIB_ANIM_TIME_OUT):
                    self.task.abort_rotation('爱琳莫循环：莫宁解放后未确认在场')
                self.add_freeze_duration(started, time.time() - started)
            con_full = bool(self.is_con_full())
            if self.echo_available():
                self.send_echo_key()
                self.task.next_frame()
                if self.task._combat_team_slot() == self.index and self.has_cd('echo'):
                    self.record_echo_use()
            if not self.task.request_rotation_switch(self, linnai, self.LOOP_BURST_TIME_OUT,
                                                     self.SWITCH_KEY_DOWN_TIME):
                self.task.abort_rotation('爱琳莫循环：琳奈未确认到场')
            self.handoff(self, linnai, con_full)
            self.macro_mark(f'>Lin{"^" if con_full else ""}')
            return True
        finally:
            self.release_attack()
''')
    if '    def v6_linnai_r_then_back(' not in source:
        return source
    source = swap_method(source, 'v6_linnai_r_then_back', '''    def v6_linnai_r_then_back(self, linnai):
        """Carry Mornye's held attack through the switch, then use Lynae's R."""
        try:
            if not self.task.request_rotation_switch(self, linnai, self.RISE_SWITCH_TIME_OUT,
                                                     self.SWITCH_KEY_DOWN_TIME):
                self.task.abort_rotation('爱琳莫开场：琳奈未确认到场')
            self.handoff(self, linnai, False)
            self.macro_mark('>Lin')
            started = time.time()
            if not self.send_lib_until_animation(linnai, tag='linR'):
                self.task.abort_rotation('爱琳莫开场：琳奈解放未确认')
            linnai.record_liberation_use()
        finally:
            self.release_attack()
            self.macro_mark('riseHold_up')
        # Buffer the follow-up A within Lynae's confirmed liberation animation.
        self.click()
        if not self.task.request_rotation_switch(linnai, self, self.LIB_ANIM_TIME_OUT,
                                                 self.SWITCH_KEY_DOWN_TIME):
            self.task.abort_rotation('爱琳莫开场：莫宁回场未确认')
        self.handoff(linnai, self, False)
        self.v6_linr_end = time.time()
        self.add_freeze_duration(started, self.v6_linr_end - started)
        self.macro_mark('linR_end(ok)')
        return True
''')
    return source


def confirm_yangyang_macro_switch(source):
    start = source.index('    def macro_switch(self, target, hold, con_full, gap):')
    end = source.index('    def run_macro(', start)
    return source[:start] + '''    def macro_switch(self, target, hold, con_full, gap):
        """Wait for a confirmed switch, then preserve the remainder of the authored gap."""
        source = self.cur if self.cur is not None else self
        entry = time.time()
        self.switch_key_at = entry
        soft = entry + hold + gap
        if not self.task.request_rotation_switch(source, target, hold + gap + self.SWITCH_EXTRA, hold):
            self.task.abort_rotation(f'秧千穗切人未确认 {source.name}->{getattr(target, "name", "?")}')
        self.switch_arrived_at = time.time()
        if target is source:
            return False
        self.handoff(source, target, con_full)
        cost = self.switch_arrived_at - entry
        late = self.switch_arrived_at - soft
        self.macro_mark(f'>{target.name[:3]}{"^" if con_full else ""}'
                        f'({cost:.2f}{f",晚{late:.2f}" if late > 0.05 else ""})')
        if con_full and self.INTRO_GAP_FROM_ARRIVAL:
            by_arrival = self.switch_arrived_at + hold + gap - self.SWITCH_NORMAL_LATENCY
            if by_arrival > soft + 0.02:
                self.macro_mark(f'入场锁从到场算(+{by_arrival - soft:.2f})')
                soft = by_arrival
        left = soft - time.time()
        if left > 0:
            self.macro_wait(left)
        return True

''' + source[end:]


def optimize_yangyang_resource_windows(archive, filename, source):
    if archive != 'Chisa_Suisui_Yangyang__Xuanling_楽山_2.0.0.zip' or filename != 'YangYangSp.py':
        return source
    source = replace(source, """        ('E#',     50,  575, '穗E(按到进CD, 紧跟切人会被入场吞)'),
""", """        ('E1',     50,  575, '穗醒春潮，确认强化图标后释放'),
""")
    source = replace(source, """        self.wait_hud_up(tag=f'{tag}前HUD')
        fired = self.fire_lib(char, tag=tag, window=window)
""", """        if not self.task.request_rotation_switch(char, char, self.HUD_UP_CAP):
            self.macro_mark(f'{tag}_未确认在场')
            return False
        fired = self.fire_lib(char, tag=tag, window=window)
""")
    source = replace(source, """                self.cast_sui_e1(char, tag)
                char.record_resonance_use()
""", """                if self.cast_sui_e1(char, tag):
                    char.record_resonance_use()
""")
    start = source.index('    def fill_sui_e1(')
    end = source.index('    def forte3_full(', start)
    source = source[:start] + '''    def fill_sui_e1(self, char, tag):
        deadline = time.monotonic() + self.SUI_E1_FILL
        previous_slot = None
        next_click = 0.0
        while time.monotonic() < deadline:
            self.task.next_frame()
            slot = self.task._combat_team_slot()
            if slot == char.index == previous_slot:
                if self.sui_e1_lit():
                    return True
                if char.forte2_available() or char.forte3_available():
                    self.macro_mark(f'{tag}已在濯雨时')
                    return False
                now = time.monotonic()
                if now >= next_click:
                    self.click()
                    next_click = now + self.SUI_E1_FILL_INTERVAL
            previous_slot = slot
            self.macro_wait(0.02)
        self.macro_mark(f'{tag}强化E未就绪')
        return False

    def cast_sui_e1(self, char, tag):
        deadline = time.monotonic() + self.SUI_E1_CAST_CAP
        next_press = 0.0
        pressed = False
        previous_slot = None
        consumed = 0
        while time.monotonic() < deadline:
            self.task.next_frame()
            slot = self.task._combat_team_slot()
            if slot == char.index == previous_slot:
                ready = self.sui_e1_lit()
                if pressed and not ready and (char.has_cd('resonance') or char.forte2_available()
                                              or char.forte3_available()):
                    consumed += 1
                    if consumed >= 2:
                        self.macro_mark(f'{tag}强化E出手')
                        return True
                else:
                    consumed = 0
                now = time.monotonic()
                if ready and now >= next_press:
                    char.send_resonance_key(down_time=self.M_E_KEY_DOWN)
                    pressed = True
                    next_press = now + 0.18
            else:
                consumed = 0
            previous_slot = slot
            self.macro_wait(0.02)
        self.macro_mark(f'{tag}强化E未确认')
        return False

''' + source[end:]
    source = replace(source, '''        con_peeked = False
        for i, (act, hold_ms, gap_ms, _note) in enumerate(table):
''', '''        con_peeked = False
        skip_until = 0
        for i, (act, hold_ms, gap_ms, _note) in enumerate(table):
            if i < skip_until:
                continue
''')
    return replace(source, """            if act == 'WIN':
""", """            if self.tight and act == '>YY' and nxt == 'AX' and self.cur is chars['CHI']:
                # Keep Chisa on field through Xuanwu if this ordinary round trip would arrive late.
                elapsed = self.time_elapsed_accounting_for_freeze(self.win_t0)
                attack_hold, attack_gap = table[i + 1][1:3]
                trip = (attack_hold + attack_gap) / 1000.0 * self.MACRO_SPEED + 0.40
                if elapsed + hold + gap + trip >= self.YANLAN_XUANWU:
                    skip_until = i + 3
                    self.macro_mark(f'烟岚窗口缩短短切({elapsed:.2f}s,千咲留场)')
                    continue
            if act == 'WIN':
""")


def retain_yangyang_liuxiang_drain(archive, filename, source):
    if archive != 'Chisa_Suisui_Yangyang__Xuanling_楽山_2.0.0.zip' or filename != 'YangYangSp.py':
        return source
    source = replace(source, '''        skip_until = 0
        for i, (act, hold_ms, gap_ms, _note) in enumerate(table):
''', '''        skip_until = 0
        liuxiang_cleared_before_chisa = False
        for i, (act, hold_ms, gap_ms, _note) in enumerate(table):
''')
    source = replace(source, """            if self.tight and act == '>YY' and nxt == 'AX' and self.cur is chars['CHI']:
""", """            if self.tight and act == '>CHI' and nxt == 'A~' and self.cur is self:
                self.task.next_frame()
                liuxiang_cleared_before_chisa = (self.task._combat_team_slot() == self.index
                                                and bool(self.yy_ex_read()[0]))
            if (self.tight and act == '>YY' and nxt == 'AX'
                    and self.cur is chars['CHI'] and liuxiang_cleared_before_chisa):
""")
    return replace(source, '''                self.macro_mark(f'{tag}强化E跳过(回路没满)')
''', '''                self.macro_mark(f'{tag}跳过强化E')
''')


def preserve_yangyang_yanlan_window(archive, filename, source):
    if archive != 'Chisa_Suisui_Yangyang__Xuanling_楽山_2.0.0.zip' or filename != 'YangYangSp.py':
        return source
    source = replace(source, """            if (self.tight and act == '>YY' and nxt == 'AX'
                    and self.cur is chars['CHI'] and liuxiang_cleared_before_chisa):
                # Keep Chisa on field through Xuanwu if this ordinary round trip would arrive late.
                elapsed = self.time_elapsed_accounting_for_freeze(self.win_t0)
                attack_hold, attack_gap = table[i + 1][1:3]
                trip = (attack_hold + attack_gap) / 1000.0 * self.MACRO_SPEED + 0.40
                if elapsed + hold + gap + trip >= self.YANLAN_XUANWU:
                    skip_until = i + 3
                    self.macro_mark(f'烟岚窗口缩短短切({elapsed:.2f}s,千咲留场)')
                    continue
""", """            if self.tight and act == '>YY' and nxt == 'AX' and self.cur is chars['CHI']:
                elapsed = self.time_elapsed_accounting_for_freeze(self.win_t0)
                attack_hold, attack_gap = table[i + 1][1:3]
                trip = (attack_hold + attack_gap) / 1000.0 * self.MACRO_SPEED + 0.40
                if elapsed + hold + gap + trip >= self.YANLAN_XUANWU:
                    if liuxiang_cleared_before_chisa:
                        skip_until = i + 3
                        self.macro_mark(f'烟岚窗口缩短短切({elapsed:.2f}s,千咲留场)')
                        continue
                    # Keep the resource-building swap, but do it after Chisa receives Xuanwu.
                    early = self.YANLAN_MIN - elapsed
                    if early > 0 and self.task.request_rotation_switch(self.cur, self.cur, self.HUD_UP_CAP):
                        early = self.YANLAN_MIN - self.time_elapsed_accounting_for_freeze(self.win_t0)
                        if early > 0:
                            self.macro_mark(f'千咲留场等翾舞1({early:.2f}s)')
                            self.macro_wait(early)
""")
    source = replace(source, """                        self.win_t0) - (time.time() - self.switch_key_at)))
""", """                        self.win_t0) - (time.time() - self.switch_arrived_at)))
""")
    start = source.index('        # 翾舞1(YANLAN_XUANWU)那一刻场上是谁:')
    end = source.index('        if not con_full:', start)
    source = source[:start] + """        # Use each confirmed arrival, including ordinary swaps after the pulse.
        pulse_actor = next(
            (who for who, arrives in reversed(self.win_log) if arrives <= self.YANLAN_XUANWU),
            'YY',
        )
        on_chi = game >= self.YANLAN_XUANWU and pulse_actor == 'CHI'
        arrivals = ', '.join(f'{who}@{arrives:.2f}' for who, arrives in self.win_log)
        self.macro_mark(f'烟岚窗口({game:.2f}s,翾舞1:推算{pulse_actor})')
        msg = (f'{tag}: 烟岚窗口 游戏时间 {game:.2f}s (墙钟 {wall:.2f}s; '
               f'翾舞1 约 {self.YANLAN_XUANWU:.2f}s; 到场 {arrivals})')
""" + source[end:]
    return replace(source, """            self.logger.warning(msg + ' — 翾舞1 那一刻场上不是千咲, 烟岚前置没挂在她身上, '
                                      '秧秧这一轮吃不到烟岚; 看时间轴里哪一格晚了')
""", """            self.logger.warning(msg + ' — 按到场时间推算，翾舞1 未落在千咲身上')
""")


def optimize_aemeath_team(archive, filename, source):
    if archive != 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip':
        return source
    if filename == 'Aemeath.py':
        source = replace(source, '''            if ready():
                return True
            if normal_attack:
                self.click()
''', '''            if self.task._combat_team_slot() == self.index:
                if ready():
                    return True
                if normal_attack:
                    self.click()
''')
        source = replace(source, '''        if not self.task.use_liberation or not self._wait_cycle_skill(
                lambda: self.enhance_e_available() and self.liberation_available(), 2.5, normal_attack=True):
            self.logger.debug('25s rotation: opening skills unavailable, rotating out')
            return self.switch_next_char()
''', '''        if not self.task.use_liberation:
            return self.switch_next_char()
        self.record_intro_liberation()
        if not self._wait_cycle_skill(self.liberation_available, 2.5, normal_attack=True):
            self.logger.info('25s rotation: R1 unavailable, applying available enhanced skill before handoff')
            if self.task._combat_team_slot() == self.index and self.enhance_e_available():
                self.click_resonance(has_animation=True, time_out=1.2)
            return self.switch_next_char()
''')
        source = replace(source, '''        if not self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):
            return self.switch_next_char()
        self.f_break()
''', '''        started_in_lib2 = self.lib2_available()
        if not self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):
            self.logger.info('25s rotation: opening liberation unconfirmed')
            return self.switch_next_char()
        self.logger.info(f'25s rotation: {"R2" if started_in_lib2 else "R1"} confirmed')
        self.record_liberation(started_in_lib2)
        self.f_break()
''')
        source = replace(source, '''        if not self._wait_cycle_skill(self.enhance_e_available, 2.0, normal_attack=True):
            return self.switch_next_char()
        self.click_resonance(has_animation=True, time_out=1.5)
        self.handle_heavy()
        if not self._wait_cycle_skill(self.liberation_available, 1.5):
            return self.switch_next_char()
        if not self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):
            return self.switch_next_char()
''', '''        if not started_in_lib2:
            enhanced = self._wait_cycle_skill(self.enhance_e_available, 2.0, normal_attack=True)
            if enhanced:
                enhanced = self.click_resonance(has_animation=True, time_out=1.5)[0]
            heavy_ready = self._wait_cycle_skill(self.has_long_action, 1.0, normal_attack=True)
            heavy_confirmed = heavy_ready and self.handle_heavy()
            lib2_ready = self._wait_cycle_skill(
                lambda: self.lib2_available() and self.liberation_available(), 2.4, normal_attack=True)
            if lib2_ready and self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):
                self.record_liberation(True)
                self.logger.info('25s rotation: R2 confirmed')
            else:
                self.logger.info(f'25s rotation: R2 unavailable (enhanced E={bool(enhanced)}, '
                                 f'heavy={bool(heavy_confirmed)}, ready={bool(lib2_ready)})')
''')
        source = replace(source, '''        ret = self.task.wait_until(lambda: not self.has_long_action(), time_out=1.2)
        self.task.mouse_up()
''', '''        try:
            ret = self.task.wait_until(lambda: not self.has_long_action(), time_out=1.2)
        finally:
            self.task.mouse_up()
''')
    elif filename == 'Linnai.py':
        source = replace(source, '    def send_intro_e(self):\n', '''    def try_cycle_liberation(self):
        if (self.task._combat_team_slot() != self.index or not self.liberation_available()
                or self.task.get_cd('liberation', self.index) > 0.2):
            return False
        return self.click_liberation(wait_if_cd_ready=0, input_timeout=1.0, click_f=False)

    def send_intro_e(self):
''')
        start = source.index('    def perform_25s_cycle(self):')
        end = source.index('    def try_cycle_liberation(self):', start)
        segment = source[start:end].replace('self.click_liberation()', 'self.try_cycle_liberation()')
        source = source[:start] + segment + source[end:]
        source = replace(source, '            if self.INTRO_E_CD[0] <= cd <= self.INTRO_E_CD[1]:\n',
                         '            if presses and self.INTRO_E_CD[0] <= cd <= self.INTRO_E_CD[1]:\n')
        source = replace(source, '''            self.send_intro_e()
            self.is_sending_e = True
''', '''            if not self.send_intro_e():
                self.is_sending_e = False
                self.logger.info('linnai intro E unconfirmed, continuing without short swap')
                return self.switch_next_char()
            self.is_sending_e = True
''')
        source = replace(source, '''            self.continues_normal_attack(1.6)
            self.click_liberation()
''', '''            self.continues_normal_attack(1.6)
            self.try_cycle_liberation()
''')
    return source


def recover_aemeath_mornye_handoff(archive, filename, source):
    if archive != 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip':
        return source
    if filename == 'Linnai.py':
        return replace(source, """            if self.is_sending_e or (has_intro and current_char and current_char.char_name in {'char_moning', 'char_moning_new'}):
""", """            if self.is_sending_e or (current_char and current_char.char_name in {'char_moning', 'char_moning_new'}):
                # Match the built-in handoff when Mornye has no intro to give.
""")
    if filename != 'Mornye.py':
        return source
    source = replace(source, """    def do_perform(self):
        if self.has_intro:
""", """    def do_perform(self):
        if self.task.is_retrying_switch(self):
            self.check_f_on_switch = False
            return self.switch_next_char()
        if self.has_intro:
""")
    start = source.index('        # if self.heavy_click_forte(')
    end = source.index('\n    def ', start) + 1
    return source[:start] + """        judge = next((char for char in self.task.chars if hasattr(char, 'con_both')), None)
        if judge is not None:
            judge.con_both_reset()

        def still_active():
            return self.task._combat_team_slot() == self.index

        def full_concerto():
            return still_active() and (judge.con_both(self) if judge is not None else self.is_con_full())

        def fill_concerto():
            if still_active():
                self.click()

        if self.task.wait_until(full_concerto, post_action=fill_concerto, time_out=1.5):
            self.current_con = 1
            self.logger.info(f'mornye con full({getattr(judge, "con_why", "ring")})')
        else:
            self.logger.info('mornye concerto wait ended, handing off to Linnai')
        if still_active():
            self.click_echo(time_out=0.35)

""" + source[end:]


def finish_mornye_workshop_handoffs(archive, filename, source):
    if archive == 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' and filename == 'Denia.py':
        return tune_qingxiao_mornye_handoffs(source)
    if archive == 'Aemeath_Lynae_Mornye_来地球这么久，想过家吗？_1.0.0.zip':
        if filename == 'Mornye.py':
            source = replace(source, '''        self.task.mouse_down()
        self.sleep(2)
''', '''        self.task.mouse_down()
        try:
            self.sleep(2)
        finally:
            self.task.mouse_up()
''')
            source = replace(source, '        self.check_f_on_switch = True\n',
                             '        self.check_f_on_switch = False\n')
        return recover_aemeath_mornye_handoff('Aemeath_Lynae_Mornye_楽山_3.1.0.zip', filename, source)
    if archive in {'Aemeath_Denia_Mornye_绯华永眠_1.0.0.zip',
                   'Denia_Mornye_Qingxiao_Kexeyna_1.0.2.zip'} and filename == 'Mornye.py':
        source = replace(source, '    def do_perform(self):\n', '''    def do_perform(self):
        if self.task.is_retrying_switch(self):
            self.check_f_on_switch = False
            return self.switch_next_char()
''')
        source = replace(source, '    def on_air_actions(self):\n', '''    def on_air_actions(self):
        self.check_f_on_switch = False
''')
        return replace(source, 'self.click_liberation()', 'self.click_liberation(wait_if_cd_ready=0, input_timeout=0.8, click_f=False)')
    if archive == 'Lucy_Mornye_Rebecca_楽山_1.0.0.zip' and filename == 'Lucy.py':
        source = replace(source, '    MOR_CON_CAP = 6.0', '    MOR_CON_CAP = 1.5')
    if archive == 'Lucy_Mornye_Rebecca_芝士奶酪_1.0.0.zip' and filename == 'Mornye.py':
        return bound_lucy_mornye_steps(source)
    if (archive, filename) in {
        ('Cantarella_Mornye_Phrolova_楽山_1.1.1.zip', 'Phrolova.py'),
        ('Denia_Mornye_Qingxiao_楽山_1.0.0.zip', 'Denia.py'),
        ('Denia_Mornye_Qingxiao_楽山_1.0.2.zip', 'Denia.py'),
        ('Lucy_Mornye_Rebecca_楽山_1.0.0.zip', 'Lucy.py'),
    }:
        return replace(source, '''                    next_send = time.monotonic() + max(0.42, self.SWITCH_KEY_INTERVAL)
''', '''                    next_send = time.monotonic() + max(0.42, self.SWITCH_KEY_INTERVAL)
                    if source.name == 'Mornye' and attempts == 2:
                        next_send = max(next_send, start + time_out - 1.5)
''')
    return source


def tune_qingxiao_mornye_handoffs(source):
    source = replace(source, """                self._until(lambda: self._full_con(source), self.LIMIT['intro_con'],
                            f'{source.name} concerto for {name}', attack=fill)
""", """                con_wait = 1.5 if source.name == 'Mornye' else self.LIMIT['intro_con']
                self._until(lambda: self._full_con(source), con_wait,
                            f'{source.name} concerto for {name}', attack=fill)
""")
    source = replace(source, "        airborne_mornye = source.name == 'Mornye' and source.on_air()\n",
                     "        airborne_mornye = source.name == 'Mornye'\n")
    start = source.index('    def _opener_morn_z1_handoff(')
    end = source.index('    def _opener_morn_air_ready(', start)
    handoff = source[start:end]
    handoff = replace(handoff, '        last_key = -100.0\n', '''        next_key = start
        attempts = 0
        camera_buffered = False
        source_frames = 0
''')
    handoff = replace(handoff, '''                if visible and index == target.index:
                    streak += 1
                    if streak >= (1 if count >= 3 else 3):
''', '''                if visible and count == 3 and index == target.index and (camera_buffered or attempts):
                    streak += 1
                    if streak >= self.FRAME_CONFIRM:
''')
    handoff = replace(handoff, """                if visible and index == mor.index:
                    con_full = self._full_con(mor)
                now = time.monotonic()
                if now-last_key >= self.TIMING['opener_morn_slot_repeat']:
                    # Retry the slot during R, including a hidden HUD. Never
                    # pair it with F: Mornye may still own the foreground.
                    self.task.send_key(str(target.index+1), down_time=self.FAST_DOWN)
                    last_key = now
""", """                now = time.monotonic()
                if visible and count == 3 and index == mor.index:
                    source_frames += 1
                    if source_frames >= self.FRAME_CONFIRM and attempts < 3 and now >= next_key:
                        con_full = self._full_con(mor)
                        if attempts == 1:
                            self._release()
                        self.task.send_key(str(target.index+1), down_time=self.FAST_DOWN)
                        attempts += 1
                        next_key = time.monotonic() + switch_retry_interval()
                else:
                    source_frames = 0
                    if not visible and not camera_buffered and not attempts:
                        self.task.send_key(str(target.index+1), down_time=self.FAST_DOWN)
                        camera_buffered = True
                        next_key = time.monotonic() + switch_retry_interval()
""")
    return source[:start] + handoff + source[end:]


def recover_qingxiao_opening_z2(archive, filename, source):
    if archive != 'Denia_Mornye_Qingxiao_伊织x_1.0.0.zip' or filename != 'Denia.py':
        return source
    start = source.index('    def _opener_morn_e_z2(')
    end = source.index('    def _opener_morn_jump_a(', start)
    heavy = source[start:end]
    heavy = replace(heavy, '        e_confirmed = False\n', '''        e_confirmed = False
        regripped = False
        field_frames = 0
''')
    heavy = replace(heavy, '''                air = visible and bool(mor.on_air())
''', '''                on_field = self.task._combat_team_slot() == mor.index
                field_frames = field_frames + 1 if on_field else 0
                air = on_field and bool(mor.on_air())
''')
    heavy = replace(heavy, '''                if not spent_confirmed and aim_at is None and now >= charge_deadline:
                    raise AxisFault('Opening Mornye Z2 has no observed charge spend or aiming overlay')
''', '''                if not spent_confirmed and aim_at is None:
                    charge_left = charge_deadline - now
                    if (not regripped and full_frames >= self.FRAME_CONFIRM
                            and 0.40 < charge_left <= self.LIMIT['mornye_heavy'] - 1.25):
                        self._release()
                        self._mouse_release = z_up
                        self._holding = True
                        z_down()
                        regripped = True
                        self._mark('Mornye-Z2-retry', input='opening-regrip-after-confirmed-full')
                    if charge_left <= 0:
                        if field_frames >= self.FRAME_CONFIRM:
                            self._mark('Mornye-Z2-unconfirmed', action='continue-to-Qingxiao',
                                       regripped=regripped)
                            return
                        raise AxisFault('Opening Mornye Z2 has no observed charge spend or aiming overlay')
''')
    return source[:start] + heavy + source[end:]


def bound_lucy_mornye_steps(source):
    source = replace(source, '    CONCERTO_GATE_FILL_TIMEOUT = 10.0', '    CONCERTO_GATE_FILL_TIMEOUT = 2.0')
    for label in ('P1-3', 'P2-8'):
        source = replace(source, f"""        if not self._cast_liberation_hud(preinput=True, label='{label} Mornye R'):
            return
""", f"""        if not self._cast_liberation_hud(preinput=True, label='{label} Mornye R'):
            self._safe_mouse_up(state)
            self.task.abort_rotation('{label} Mornye liberation unconfirmed')
""")
    return replace(source, """                label='P2-1 Mornye before E',
            ):
                return
""", """                label='P2-1 Mornye before E',
            ):
                self._safe_mouse_up(state)
                self.task.abort_rotation('P2-1 Mornye concerto unavailable')
""")


def optimize_aemeath_heavy(archive, filename, source):
    if archive != 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip' or filename != 'Aemeath.py':
        return source
    source = replace(source, '''            enhanced = self._wait_cycle_skill(self.enhance_e_available, 2.0, normal_attack=True)
            if enhanced:
                enhanced = self.click_resonance(has_animation=True, time_out=1.5)[0]
            heavy_ready = self._wait_cycle_skill(self.has_long_action, 1.0, normal_attack=True)
            heavy_confirmed = heavy_ready and self.handle_heavy()
            lib2_ready = self._wait_cycle_skill(
                lambda: self.lib2_available() and self.liberation_available(), 2.4, normal_attack=True)
''', '''            enhanced = self._wait_cycle_skill(self.enhance_e_available, 2.0, normal_attack=True)
            if enhanced and not self.lib2_available():
                self.prepare_cycle_lib2()
            lib2_ready = self._wait_cycle_skill(
                lambda: self.lib2_available() and self.liberation_available(), 1.4)
''')
    source = replace(source, '''                self.logger.info(f'25s rotation: R2 unavailable (enhanced E={bool(enhanced)}, '
                                 f'heavy={bool(heavy_confirmed)}, ready={bool(lib2_ready)})')
''', '''                self.logger.info(f'25s rotation: R2 unavailable (enhanced E={bool(enhanced)}, '
                                 f'R2 icon={self.lib2_available()}, ready={bool(lib2_ready)})')
''')
    return replace(source, '    def lib_cd_eminent(self):\n', '''    def prepare_cycle_lib2(self):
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
        self.task.mouse_down()
        try:
            while time.monotonic() - down_at < 5.5:
                self.task.next_frame()
                slot = self.task._combat_team_slot()
                if slot is not None and slot != self.index:
                    return
                if slot == self.index and self.lib2_available():
                    self.logger.info(f'25s rotation: R2 icon after {time.monotonic() - down_at:.2f}s of heavy input')
                    return
        finally:
            self.task.mouse_up()

    def lib_cd_eminent(self):
''')


def optimize_aemeath_lib2_icon(archive, filename, source):
    if archive != 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip' or filename != 'Aemeath.py':
        return source
    return replace(source, '    def prepare_cycle_lib2(self):\n', '''    def liberation_available(self, check_color=True):
        if self.task._combat_team_slot() == self.index and self.lib2_available():
            return True
        return super().liberation_available(check_color=check_color)

    def prepare_cycle_lib2(self):
''')


def optimize_aemeath_lib2_cast(archive, filename, source):
    if archive != 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip' or filename != 'Aemeath.py':
        return source
    source = replace(source, '            if lib2_ready and self.click_liberation(wait_if_cd_ready=0, input_timeout=1.2):\n',
                     '            if lib2_ready and self.cast_cycle_lib2():\n')
    return replace(source, '    def prepare_cycle_lib2(self):\n', '''    def cast_cycle_lib2(self):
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
            if slot == self.index and self.lib2_available() and time.monotonic() >= next_press:
                sent = self.task.send_key(self.get_liberation_key(), down_time=0.04) or sent
                attempts += 1
                next_press = time.monotonic() + 0.22
            self.task.next_frame()
        self.logger.info(f'25s rotation: R2 animation unconfirmed after {attempts} presses')
        return False

    def prepare_cycle_lib2(self):
''')


def optimize_aemeath_lib2_readiness(archive, filename, source):
    if archive != 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip' or filename != 'Aemeath.py':
        return source
    source = replace(source, '''    def liberation_available(self, check_color=True):
        if self.task._combat_team_slot() == self.index and self.lib2_available():
            return True
        return super().liberation_available(check_color=check_color)
''', '''    def cycle_lib2_ready(self):
        return self.lib2_available() and self.task.box_highlighted('liberation')
''')
    source = replace(source, '            if enhanced and not self.lib2_available():\n',
                     '            if enhanced and not self.cycle_lib2_ready():\n')
    source = replace(source, '''            lib2_ready = self._wait_cycle_skill(
                lambda: self.lib2_available() and self.liberation_available(), 1.4)
''', '''            lib2_ready = self._wait_cycle_skill(self.cycle_lib2_ready, 1.4)
''')
    source = replace(source, 'if slot == self.index and self.lib2_available() and time.monotonic() >= next_press:',
                     'if slot == self.index and self.cycle_lib2_ready() and time.monotonic() >= next_press:')
    source = replace(source, 'if slot == self.index and self.lib2_available():',
                     'if slot == self.index and self.cycle_lib2_ready():')
    return source


def apply_aemeath_guide(archive, filename, source):
    if archive != 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip':
        return source
    if filename == 'Linnai.py':
        source = replace(source, '''            # 变奏入场
            self.try_cycle_liberation()
            # 原来 R 演完固定等 0.3s 再按 E; 现在连按到进冷却, 不用等
''', '''            # E -> short Aemeath field time -> return for liberation.
''')
        source = replace(source, '''            def post_action(switch_to: BaseChar, has_intro: bool):
                switch_to.continues_normal_attack(1.4)
                switch_to.switch_next_char()
''', '''            def post_action(switch_to: BaseChar, has_intro: bool):
                if switch_to.name != 'Aemeath' or has_intro:
                    self.is_sending_e = False
                    return
                switch_to.continues_normal_attack(1.15, interval=0.18)
                self.task.next_frame()
                if (self.task._combat_team_slot() == switch_to.index and switch_to.resonance_available()
                        and not switch_to.enhance_e_available()):
                    switched_form = switch_to.click_resonance(send_click=False, time_out=0.45)[0]
                    self.logger.info(f'linnai short swap: Aemeath E issued={switched_form}')
                switch_to.switch_next_char()
''')
        source = replace(source, '''            if self.resonance_available():
                self.click_resonance()
                self.sleep(1)
            self.click_echo(time_out=0)
            send_lib = self.try_cycle_liberation()
''', '''            send_lib = self.try_cycle_liberation()
            if not send_lib and self.resonance_available():
                self.click_resonance(send_click=False, time_out=0.8)
''')
        source = replace(source, '''            if charged:
                self.sleep(0.4)
''', '''            self.click_echo(time_out=0)
            if charged:
                self.sleep(0.28)
''')
        source = replace(source, '''        if (self.task._combat_team_slot() != self.index or not self.liberation_available()
                or self.task.get_cd('liberation', self.index) > 0.2):
''', '''        if (self.task._combat_team_slot() != self.index or not self.liberation_available()
                or self.task.get_cd('liberation', self.index) > 0.2
                or self.time_elapsed_accounting_for_freeze(self.last_liberation) < 5):
''')
        return source
    if filename != 'Aemeath.py':
        return source
    source = replace(source, '''        self.click_echo()
        self.f_break()
        started_in_lib2 = self.lib2_available()
''', '''        self.click_echo(time_out=0)
        if not self.cycle_lib2_ready():
            self.continues_normal_attack(1.1, interval=0.18)
        self.f_break()
        started_in_lib2 = self.cycle_lib2_ready()
''')
    source = replace(source, '''        self.click_resonance(has_animation=True, time_out=1.5)
        if not started_in_lib2:
            enhanced = self._wait_cycle_skill(self.enhance_e_available, 2.0, normal_attack=True)
''', '''        if not started_in_lib2:
            if self._wait_cycle_skill(self.enhance_e_available, 1.2, normal_attack=True):
                self.click_resonance(has_animation=True, send_click=False, time_out=1.5)
            self.continues_normal_attack(1.65, interval=0.18)
            enhanced = self._wait_cycle_skill(self.enhance_e_available, 1.8, normal_attack=True)
''')
    source = replace(source, '''                if slot == self.index and self.cycle_lib2_ready():
                    self.logger.info(f'25s rotation: R2 icon after {time.monotonic() - down_at:.2f}s of heavy input')
                    return
''', '''                if slot == self.index and self.cycle_lib2_ready():
                    visible_at = time.monotonic()
                    # Give the queued heavy a short window to deal damage before R2.
                    self.sleep(0.28, check_combat=False)
                    self.logger.info(f'25s rotation: R2 icon after {visible_at - down_at:.2f}s of heavy input')
                    return
''')
    return source


def stabilize_aemeath_lib2_highlight(archive, filename, source):
    if archive != 'Aemeath_Lynae_Mornye_楽山_3.1.0.zip' or filename != 'Aemeath.py':
        return source
    source = replace(source, 'from src.char.BaseChar import BaseChar, SwitchPriority\n',
                     'from src import text_white_color\nfrom src.char.BaseChar import BaseChar, SwitchPriority\n')
    source = replace(source, "        return self.lib2_available() and self.task.box_highlighted('liberation')\n", '''        if not self.lib2_available():
            return False
        icon = self.task.get_box_by_name('box_liberation')
        return self.task.calculate_color_percentage(text_white_color, icon) >= 0.06
''')
    source = replace(source, '''        down_at = time.monotonic()
        self.task.mouse_down()
''', '''        down_at = time.monotonic()
        bright_frames = 0
        self.task.mouse_down()
''')
    return replace(source, '''                if slot == self.index and self.cycle_lib2_ready():
                    visible_at = time.monotonic()
                    # Give the queued heavy a short window to deal damage before R2.
                    self.sleep(0.28, check_combat=False)
                    self.logger.info(f'25s rotation: R2 icon after {visible_at - down_at:.2f}s of heavy input')
                    return
''', '''                bright_frames = bright_frames + 1 if slot == self.index and self.cycle_lib2_ready() else 0
                held = time.monotonic() - down_at
                if bright_frames >= 2 and held >= 2.9:
                    self.logger.info(f'25s rotation: R2 icon after {held:.2f}s of heavy input')
                    return
''')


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
