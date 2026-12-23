import re
from time import monotonic

import cv2
from ok import BaseTask
from src.task.BaseWWTask import binarize_for_matching
from src.task.task_icons import task_icon


class DreamlandTask(BaseTask):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = '梦野寻奇'
        self.group_name = 'Daily Activities'
        self.group_icon = task_icon('category-daily')
        self.supported_languages = ['zh_CN']
        self.description = '从梦野寻奇活动页或当前界碑继续，自动挑战并核对探索任务。'

    def _read(self, x1=0., y1=0., x2=1., y2=1.):
        text = ''.join(b.name for b in self.ocr(x1, y1, x2, y2))
        return text.replace(' ', '').replace('毀', '毁')

    def _tap(self, x, y, delay=.85):
        self.click(x / 1024, y / 576, down_time=.095)
        self.sleep(delay)
        self.next_frame()

    def reset_to_start(self):
        # Resume from the visible checkpoint, including mid-run retries.
        self.next_frame()

    def verify_start_state(self):
        # A liberation cutscene can hide the entire HUD for several seconds.
        for attempt in range(9):
            if attempt:
                self.sleep(.55)
                self.next_frame()
            if self._on_event_screen():
                return True
        return False

    def _on_event_screen(self):
        text = self._read()
        if '未携带' in text and '沉淀物' in text and '取消' in text:
            self._tap(344, 361)
            text = self._read()
        if ('沉淀物列表' in text or
                ('选择共鸣者' in text and '试用角色' in text and '已有角色' in text)):
            self._tap(965, 34, .75)
            text = self._read()
            return '梦野探索' in text and '界碑' in text
        if '剩余时间' in text and '区域' in self._read(0., .205, .23, .335):
            return True
        return any(k in text for k in ('梦野寻奇', '梦野探索', '界碑', '回音之钥', '探索完成',
                                    '下个区域', '本节点', '本界碑', '队伍等级提升',
                                    '已通过节点', '个人之旅', '梦野强化', '开始探索', '请选择敌人类型', '战斗失败'))

    def _begin(self):
        if self._checked_items == '第五' or (self._checked_items == '起始' and self._hero == '相里要'):
            self.send_key('2', down_time=.08, after_sleep=.38)
        # After crossing the key the camera can still face away from it.
        steps = [('w', .85), ('w', .24), ('w', .24)] + [('s', .35)] * 8
        for direction, duration in steps:
            if '挑战' in self._read(.61, .4, .89, .62):
                break
            self.send_key(direction, down_time=duration, after_sleep=.24)
            self.next_frame()
        if '挑战' not in self._read(.61, .4, .89, .62):
            raise RuntimeError('回音之钥附近未识别到开启挑战')
        self.send_key('f', down_time=.08, after_sleep=.65)
        self._fight()

    def _party_health(self):
        # Only the two off-field slots show a number key. Ignore cutscenes.
        x = round(self.width * 2304 / 2560)
        y = round(self.height * 272 / 1440)
        ui = self.frame[y:round(self.height * 752 / 1440), x:round(self.width * 2464 / 2560), :3]
        panel = cv2.resize(ui, (160, 480), interpolation=cv2.INTER_AREA)
        ui = panel.min(axis=2)
        keys = [(ui[top:top + 29, 8:37] > 195).mean() > .55 for top in (9, 185, 361)]
        if sum(keys) != 2:
            return None, ()
        red = cv2.inRange(panel, (0, 0, 124), (90, 90, 255))
        filled = (ui > 164) | (red > 0)
        hp = [filled[row - 2:row + 2, 38:139].mean() for row in (113, 289, 465)]
        return keys.index(False), hp

    def _item_digit(self):
        # Ignore skill animations that hide both the shortcut and count.
        key = self.frame[round(self.height * 796/1440):round(self.height * 825/1440),
                         round(self.width * 2312/2560):round(self.width * 2341/2560), :3]
        if (key.min(axis=2) > 192).mean() < .43:
            return None
        icon = self.frame[round(self.height * 906/1440):round(self.height * 925/1440),
                          round(self.width * 2416/2560):round(self.width * 2430/2560), :3]
        digit = cv2.resize(icon.min(axis=2), (14, 19), interpolation=cv2.INTER_LINEAR) > 212
        if not 26 <= digit.sum() <= 100:
            return None
        if digit[7:13, :5].sum() >= 6:
            return 0
        if digit[3:9, 9:].sum() <= 1:
            return 1
        if digit[10:14, 9:].sum() >= 4:
            return 3
        return 2

    def _carlotta_burst(self):
        # The counter above the liberation skill is visible only during the burst.
        patch = self.frame[round(self.height * 1240 / 1440):round(self.height * 1277 / 1440),
                           round(self.width * 2372 / 2560):round(self.width * 2415 / 2560), :3]
        icon = cv2.resize(patch.min(axis=2), (43, 37), interpolation=cv2.INTER_LINEAR)
        counter = icon[:15, :14] > 211
        if not 16 <= counter.sum() <= 65 or (icon[15:, 16:] > 224).sum() < 55:
            return False, False
        return True, counter[1:10, 9:].sum() < 3

    def _enemy_visible(self):
        image = cv2.resize(self.frame[:, :, :3], (1280, 720), interpolation=cv2.INTER_AREA)
        boss = cv2.cvtColor(image[36:48, 448:822], cv2.COLOR_BGR2HSV)
        if cv2.countNonZero(cv2.inRange(boss, (0, 115, 145), (28, 255, 255))) > 44:
            return True
        hsv = cv2.cvtColor(image[108:607, 24:1132], cv2.COLOR_BGR2HSV)
        red = cv2.inRange(hsv, (0, 105, 121), (10, 255, 255))
        red |= cv2.inRange(hsv, (173, 105, 121), (179, 255, 255))
        bar = cv2.getStructuringElement(cv2.MORPH_RECT, (13, 1))
        segments = cv2.connectedComponentsWithStats(cv2.erode(red, bar))[2][1:]
        return any(2 <= h <= 8 and w >= 6 and area >= .75 * w * h for _, _, w, h, area in segments)

    def _reacquire(self, approach=False):
        self.log_info('重新锁定并靠近敌人' if approach else '未发现敌人血条，转身返回场内')
        if not approach:
            self.send_key('s', down_time=.95)
        self.click(.5, .5, key='middle', down_time=.08, after_sleep=.43)
        self.send_key_down('w')
        try:
            self.send_key('shift', down_time=.08, after_sleep=1.25)
        finally:
            self.send_key_up('w')
        self.middle_click(down_time=.06, after_sleep=.1)

    def _camellya_heavy(self):
        self.mouse_down()
        try:
            end = monotonic() + 2.1
            while monotonic() < end:
                self.sleep(.18)
                self.next_frame()
                active, health = self._party_health()
                if active is not None and (active != 0 or health[0] < .44):
                    break
        finally:
            self.mouse_up()

    def _fight(self):
        deadline = monotonic() + 300
        last_clock = None
        turn = 0
        node = 0
        previous_count = None
        candidate_count = None
        last_item_press = 0
        weaken_until = 0
        next_heavy = 0
        next_support_skill = 0
        next_burst_step = 0
        next_item = 0
        protect_until = 0
        if self._checked_items == '第五':
            protect_until = monotonic() + 6
        elif self._checked_items == '起始' and self._hero == '相里要':
            protect_until = monotonic() + 2.6
        last_switch = 0
        missed = 0
        approach_at = 0
        while monotonic() < deadline:
            self.next_frame()
            if turn % 2 == 0:
                objective = self._read(0., .205, .23, .335)
                if '区域' in objective:
                    if not self._item and re.search(r'第(?:[789]|1[678])节点', objective):
                        self._item = '残破希望'
                    self.log_info('前往下个区域')
                    self._cross()
                    deadline = monotonic() + 300
                    turn = 0
                    continue
                found = re.search(r'第(\d+)节点', objective)
                if found and int(found[1]) != node and ('本节点' in objective or '击败' in objective):
                    node = int(found[1])
                    approach_at = monotonic() + 6
                    if self._checked_items is None and 1 <= node <= 36:
                        stages = ('起始', '第二', '第三', '第四', '第五', '第六', '第七', '第八',
                                  '第九', '第十', '第十一', '第十二')
                        self._checked_items = stages[(node - 1) // 3]
                        if not self._item and self._checked_items in ('第三', '第六'):
                            self._item = '残破希望'
                        self.log_info(f'续跑{self._checked_items}界碑，主力 {self._hero or "待识别"}')
                    missed = 0
                    deadline = monotonic() + 300
                    self.log_info(f'战斗节点 {node}')
                    turn = 0
                    if 1 <= node <= 3 and self._item in ('', '毁灭回响'):
                        count = self._item_digit()
                        if count is not None and count > 3 - node:
                            previous_count = count
                            self.send_key('4', down_time=.07)
                            last_item_press = monotonic()
                            next_item = last_item_press + .35
                    if node == 10 and self._item == '枯朽外壳' and self._item_digit() == 2:
                        previous_count = 2
                        self.send_key('4', down_time=.07)
                        last_item_press = monotonic()
                        next_item = last_item_press + .5
                    if node == 12:
                        self.middle_click(down_time=.06, after_sleep=.15)
                        self.send_key_down('w')
                        try:
                            self.send_key('shift', down_time=.07, after_sleep=.8)
                        finally:
                            self.send_key_up('w')
                        self.next_frame()
                    if node in (2, 3) and self._hero == '相里要':
                        self.send_key('2', down_time=.08, after_sleep=.2)
                        self.send_key('e', down_time=.07)
                        protect_until = monotonic() + 1.5
                if '节点' in objective and turn % 8 == 0:
                    crop = self.frame[round(.164*self.height):round(.202*self.height),
                                      round(.46*self.width):round(.54*self.width), :3]
                    clock = cv2.resize(crop.min(axis=2), (110, 26), interpolation=cv2.INTER_AREA) > 184
                    if clock.sum() > 40 and (last_clock is None or (last_clock != clock).mean() > .026):
                        last_clock = clock
                        deadline = monotonic() + 300
                if '开启挑战' in objective:
                    self.send_key('f', down_time=.08)
                if found and 1 <= node <= 36 and self._party_health()[0] is not None:
                    missed = 0 if self._enemy_visible() else missed + 1
                    if node in (5, 15) and monotonic() >= approach_at:
                        self._reacquire(approach=True)
                        approach_at = monotonic() + (10 if node == 5 else 18)
                        missed = 0
                        continue
                    if missed >= 4:
                        self._reacquire()
                        missed = 0
                        continue
                if '本节点' in objective and turn % 6 == 0:
                    icons = ['has_target', 'no_target']
                    if self.width == 1600:
                        icons = [name + '_169' for name in icons]
                    lock = self.find_best_match_in_box(self.get_box_by_name(icons[0]).scale(1.15),
                                                       icons, threshold=.86)
                    if lock and lock.name == icons[1]:
                        self.middle_click(down_time=.06, after_sleep=.09)
                if '节点' in objective and '挣脱' in self._read(.34, .33, .66, .43):
                    for key in 'adadadad':
                        self.send_key(key, down_time=.06)
                    continue
                if '节点' not in objective:
                    text = self._read(.18, .28, .96, .96)
                    if any(word in text for word in ('再次尝试', '继续探索', '确认', '切换至最后', '退出挑战', '结束探索')):
                        return
            # Keep the main character on field through their burst sequence.
            phase = turn % 24
            active, health = self._party_health()
            now = monotonic()
            support_ready = active == 2 and health[2] >= .44 and now >= next_support_skill
            if (support_ready and self._owned_support == '达妮娅'
                    and self.find_one('denia_end_lib', threshold=.75)):
                next_support_skill = now + 5
                self.log_info('达妮娅尝试二段共鸣解放')
                self.send_key('r', down_time=.08, after_sleep=.25)
                self.send_key('q', down_time=.07)
            if support_ready and self._owned_support == '爱弥斯':
                if self.find_one('aemeath_lib2', threshold=.7):
                    next_support_skill = now + 5
                    self.log_info('爱弥斯施放二段共鸣解放')
                    self.send_key('r', down_time=.08, after_sleep=.23)
                elif self.find_one('aemeath_e1', threshold=.7) or self.find_one('aemeath_e2', threshold=.7):
                    next_support_skill = now + 2
                    for key in 'eqr':
                        self.send_key(key, down_time=.06, after_sleep=.1)
            bursting, last_shot = False, False
            if active == 0 and self._hero == '珂莱塔' and health[0] >= .44:
                bursting, last_shot = self._carlotta_burst()
            if (not bursting and active == 0 and health[0] >= .44 and now >= next_heavy and self._hero in ('长离', '珂莱塔')
                    and self.find_one('mouse_forte', horizontal_variance=.025, vertical_variance=.015,
                                      threshold=.6, frame_processor=binarize_for_matching)):
                self.click(.5, .51, down_time=.62, after_sleep=.08)
                next_heavy = now + 2
                turn += 1
                continue
            if active is not None and not bursting and now - last_switch > 1.2:
                target = active
                if health[active] < .44:
                    self.send_key('shift', down_time=.065)
                    target = max(range(3), key=health.__getitem__)
                    if active == 0 and health[1] > .46:
                        target = 1
                    elif max(health) < .44 and health[1] >= .3:
                        target = 1
                    protect_until = now + 5
                    if target != active:
                        self.log_info(f'低生命值 {active + 1} 切换 {target + 1} 血量 {[round(h * 100) for h in health]}')
                elif phase in (13, 16):
                    support = 1 if phase == 13 else 2
                    if health[support] > .45:
                        target = support
                elif now >= protect_until and phase in (0, 4, 8, 19, 21):
                    if health[0] > .50:
                        target = 0
                    elif health[1] > .45:
                        target = 1
                if target != active:
                    self.send_key(str(target + 1), down_time=.075, after_sleep=.11)
                    last_switch = now
            if turn % 3 == 2:
                self.send_key('shift', down_time=.06)
            if node >= 10:
                self.send_key('f', down_time=.04)
            if node and self._item not in ('无序命运', '残破希望') and monotonic() >= next_item:
                remaining = self._item_digit()
                stable_count = remaining is not None and remaining == candidate_count
                candidate_count = remaining
                if stable_count and (previous_count is None or remaining <= previous_count):
                    if (previous_count is not None and remaining == previous_count - 1
                            and monotonic() - last_item_press < 8):
                        self.log_info(f'已使用沉淀物 {self._item} 剩余 {remaining}')
                        if self._item in ('', '枯朽外壳') and node == 12:
                            weaken_until = monotonic() + 20
                        last_item_press = 0
                    if remaining or previous_count == 1 or previous_count is None:
                        previous_count = remaining
                    reserve = 0
                    if self._item in ('', '毁灭回响') and node <= 3:
                        reserve = 3 - node
                    if self._item in ('', '污浊之境') and 4 <= node <= 6:
                        reserve = 6 - node
                    if self._item in ('', '枯朽外壳') and 7 <= node <= 8:
                        reserve = 1
                    if self._item in ('', '残酷表象', '枯朽外壳') and 10 <= node < 12:
                        reserve = 1 if self._item == '枯朽外壳' else 2
                    if self._item in ('', '渐毁理性') and node in (13, 14, 19, 20):
                        reserve = 3 - node % 3
                    if remaining > reserve and monotonic() >= weaken_until:
                        self.send_key('4', down_time=.07)
                        last_item_press = monotonic()
                        if self._item == '残酷表象' and node == 12:
                            weaken_until = last_item_press + 20
                            self.log_info(f'首领减抗按键 使用前 {remaining}')
                    next_item = monotonic() + 1
            if bursting:
                # Move towards the locked target while firing. E reloads the burst before the finisher.
                if now >= next_burst_step and node >= 10:
                    self.send_key_down('w')
                    try:
                        self.send_key('shift', down_time=.06, after_sleep=.22)
                        self.send_key('r', down_time=.05, after_sleep=.1)
                    finally:
                        self.send_key_up('w')
                    next_burst_step = now + 2.5
                if last_shot:
                    self.log_info(f'节点 {node} 珂莱塔共鸣解放收尾')
                    self.send_key('e', down_time=.06, after_sleep=.16)
                for _ in range(3):
                    self.send_key('r', down_time=.05, after_sleep=.12)
                turn += 1
                continue
            for key in 'reerq':
                self.send_key(key, down_time=.035, after_sleep=.03)
                self.click(.5, .51, down_time=.04, after_sleep=.045)
            if active == 0 and monotonic() >= protect_until:
                if self._hero == '长离' and phase in (1, 4, 7, 10, 20, 23):
                    self.click(.5, .51, down_time=.48, after_sleep=.08)
                elif self._hero in ('珂莱塔', '相里要') and phase in (2, 6, 10, 20):
                    self.click(.5, .51, down_time=.62, after_sleep=.08)
                elif self._hero == '椿' and phase in (1, 5, 9, 21):
                    self._camellya_heavy()
            turn += 1
        raise RuntimeError('战斗超时，请检查当前节点')

    def _waypoint(self):
        # The objective and the world marker share a white glyph at different scales.
        image = cv2.resize(self.frame[:, :, :3], (1280, 720), interpolation=cv2.INTER_AREA)
        white = image.min(axis=2)
        glyph = white[179:199, 12:32]
        area = white[84:573, 185:1095]
        best = (0, 0, 0)
        for size in (17, 19, 20):
            match = cv2.matchTemplate(area, cv2.resize(glyph, (size, size)), cv2.TM_CCOEFF_NORMED)
            _, score, _, (x, y) = cv2.minMaxLoc(match)
            center = x + 185 + size // 2
            if y + 84 > 492:
                center = 225 if center < 640 else 1055
            best = max(best, (score, center, y + 84 + size // 2))
        offset = best[1] - 640 if best[0] > .52 else None
        distance = None
        if offset is not None and abs(offset) < 340:
            x, y = best[1:]
            label = self._read((x - 43) / 1280, (y + 5) / 720, (x + 43) / 1280, (y + 39) / 720)
            meters = re.search(r'(\d{1,3})米', label)
            if meters and 0 < int(meters[1]) <= 250:
                distance = int(meters[1])
        # The water and timer can obscure the bottom of a boost ring.
        if distance is None or distance > 29:
            margin = 0 if offset is None else 96
            blue = cv2.inRange(cv2.cvtColor(image[:475, margin:1280-margin], cv2.COLOR_BGR2HSV),
                               (82, 85, 165), (105, 255, 255))
            mask = cv2.GaussianBlur(blue, (7, 7), 2)
            rings = cv2.HoughCircles(mask, cv2.HOUGH_GRADIENT, 1.35, 85,
                                     param1=130, param2=44, minRadius=42, maxRadius=230)
            if rings is not None:
                x, y, radius = rings[0, 0]
                center = round(float(x)) + margin - 640
                if offset is None and 68 < y < 395 and radius > 58:
                    return center, None, round(float(radius))
                # The direction glyph can drop to the edge while the boost ring is dead ahead.
                straight = abs(center) <= 85 and radius >= 70
                if offset is not None and 55 < y < 396 and abs(center) < 475 and (straight or abs(center - offset) < 400):
                    return center, distance, round(float(radius))
        return offset, distance, 0

    def _turn(self, side, diagonal):
        if diagonal:
            self.send_key_down('w')
        try:
            self.send_key(side, down_time=.36)
        finally:
            if diagonal:
                self.send_key_up('w')
        self.sleep(.1)
        self.click(.5, .5, key='middle', down_time=.08, after_sleep=.56)

    def _cross(self):
        # Camellya may still be suspended after defeating the last enemy.
        self.send_key('2', down_time=.09, after_sleep=.52)
        previous = None
        previous_distance = None
        near_until = 0
        stationary = 0
        boosts = 0
        next_boost = 0
        for index in range(36):
            self.next_frame()
            if '区域' not in self._read(0., .21, .23, .33):
                return
            offset, distance, ring = self._waypoint()
            self.log_info(f'跨区 {index} 偏移 {offset} 距离 {distance} 环 {ring}')
            if offset is None:
                if index % 4 == 3:
                    self._turn('a' if previous is not None and previous < 0 else 'd', index % 8 == 7)
                else:
                    self.sleep(.27)
                continue
            clear_path = (distance is not None and distance > 20 and abs(offset) < 160
                          or distance is None and ring >= 60 and abs(offset) <= 85)
            if self._item == '残破希望' and boosts < 2 and clear_path and monotonic() >= next_boost:
                self.send_key('4', down_time=.08)
                boosts += 1
                next_boost = monotonic() + 8.1
                self.log_info(f'跨区加速 {boosts} 距离 {distance}')
            side = 'd' if offset > 0 else 'a'
            if distance is not None and previous_distance is not None:
                same_place = abs(distance - previous_distance) <= 1
            else:
                same_place = previous is not None and abs(previous - offset) <= 6
            stationary = stationary + 1 if same_place else 0
            reversed_side = (previous is not None and abs(previous) > 315
                             and abs(offset) > 315 and previous * offset < 0)
            previous = offset
            if distance is not None:
                previous_distance = distance
                near_until = monotonic() + 3.2 if distance <= 32 else 0
            if stationary >= (2 if distance is not None else 3):
                self.send_key('3', down_time=.08, after_sleep=.16)
                self.send_key('s', down_time=.7)
                self.send_key(side, down_time=2.2)
                stationary = 0
                previous_distance = None
                near_until = 0
                continue
            if ring:
                self.send_key_down('w')
                try:
                    self.send_key('shift', down_time=.06)
                    if abs(offset) > 25:
                        self.send_key(side, down_time=min(.85, abs(offset) / (1.7 * ring + 112)))
                    self.sleep(.44 if abs(offset) > 90 else .83)
                finally:
                    self.send_key_up('w')
                continue
            if abs(offset) > 315 or (distance is None and abs(offset) > 215):
                # Avoid turning back and forth when the marker is behind the camera.
                if reversed_side:
                    self.send_key('w', down_time=.36, after_sleep=.08)
                self._turn(side, reversed_side or index % 3 == 2)
                continue
            near = distance is not None and distance <= 55 or monotonic() < near_until
            if near and abs(offset) < 315:
                self.send_key_down('w')
                try:
                    self.send_key('shift', down_time=.06)
                    if abs(offset) > 45:
                        self.send_key(side, down_time=min(.58, abs(offset) / 540))
                    if distance is not None and 24 <= distance <= 43:
                        self.send_key('space', down_time=.08, after_sleep=.29)
                        self.send_key('shift', down_time=.07, after_sleep=.24)
                        self.send_key('space', down_time=.08)
                    else:
                        self.sleep(.86)
                finally:
                    self.send_key_up('w')
                continue
            self.send_key_down('w')
            try:
                steer = abs(offset) > 90
                if 35 < abs(offset) <= 90:
                    self.send_key(side, down_time=abs(offset) / 245)
                if steer:
                    self.send_key_down(side)
                try:
                    self.send_key('shift', down_time=.07, after_sleep=.28)
                    self.send_key('space', down_time=.09, after_sleep=.32)
                    self.send_key('shift', down_time=.08, after_sleep=.23)
                    self.send_key('space', down_time=.08)
                    if abs(offset) > 135:
                        self.sleep(min(1.9, (abs(offset) - 135) / 85))
                finally:
                    if steer:
                        self.send_key_up(side)
                self.sleep(1.25)
            finally:
                self.send_key_up('w')
            self.sleep(.14)

    def _empty(self, x):
        icon = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
        tile = icon[516:544, x - 14:x + 14]
        return (tile.max(axis=2) < 57).mean() > .72

    def _open_list(self, x, anchors):
        for _ in range(3):
            self._tap(x, 529, .52)
            for _ in range(5):
                text = self._read(.01, .01, .33, .38)
                if any(word in text for word in anchors):
                    return
                self.sleep(.23)
                self.next_frame()
            if '助力' not in self._read(.08, .86, .36, .98):
                break
        raise RuntimeError('未打开' + anchors[0] + ' ' + text[:40])

    def _equip(self, title):
        self._open_list(434, ('沉淀物列表',))
        self._item = ''
        if '起始' in title:
            # The first slot is the only item granted at the start of a run.
            self._tap(94, 143, .5)
            if ('毁灭回响' in self._read(.64, .11, .96, .25)
                    and '装备' in self._read(.62, .87, .96, .97)):
                self._item = '毁灭回响'
                self.log_info('起始装备 ' + self._item)
                self._items.add(self._item)
                self._tap(812, 529)
                return
        order = {'起始': '毁灭回响', '第二': '污浊之境', '第三': '残破希望',
                 '第四': '枯朽外壳' if self._hero == '椿' else '残酷表象',
                 '第五': '渐毁理性', '第六': '残破希望', '第七': '渐毁理性'}
        preferred = next((name for stage, name in order.items() if stage in title), '')
        image = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
        # The two gold items lack the purple strip. Check their inventory count directly.
        choices = []
        for i in range(9):
            x, y = 94 + 95 * (i % 6), 143 + 103 * (i // 6)
            strip = image[y + 33:y + 40, x - 30:x + 30]
            if strip.max() < 147 and i:
                continue
            name = self._read((x - 44) / 1024, (y + 35) / 576, (x + 44) / 1024, (y + 61) / 576)
            missing = self._collect and name == '虚无盛景' and name not in self._items
            choices.append((not missing, name != preferred, name in self._items, i, name, x, y))
        fallback = None
        selected = None
        for ordinary, _, _, i, name, x, y in sorted(choices):
            if i or len(choices) > 1:
                self._tap(x, y, .34)
            detail = self._read(.64, .115, .96, .41)
            if not re.search(r'拥有[1-9]', detail):
                continue
            actual = detail.split('沉淀物')[0] or name
            if '无序命运' in actual:
                continue
            if actual not in self._described:
                self.log_info(f'沉淀物说明 {actual} ' + self._read(.65, .41, .95, .78))
                self._described.add(actual)
            action = self._read(.62, .87, .96, .97)
            if any(word in action for word in ('卸下', '已装备', '装备中', '取消装备')):
                if preferred and preferred in actual:
                    self.log_info(f'沿用已装备沉淀物 {actual}')
                    self._item = actual
                    self._items.add(actual)
                    self._tap(965, 35)
                    return
                continue
            if '装备' in action:
                if not ordinary or not preferred or preferred in actual:
                    if '第四' in title and ordinary:
                        selected = (actual, x, y)
                        continue
                    self._item = actual
                    break
                if fallback is None or ('第四' in title and '残酷表象' in actual):
                    fallback = (actual, x, y)
        else:
            if selected is None and fallback is None:
                self._tap(965, 35)
                return
            self._item, x, y = selected or fallback
            self._tap(x, y, .4)
        self.log_info(f'选择沉淀物 {self._item} 目标 {preferred}')
        self._tap(812, 529)
        self._items.add(self._item)

    def _party(self, main=False, exhausted=False, rotate=False):
        self._open_list(96 if main else 197, ('选择共鸣者', '试用角色', '已有角色'))
        if main:
            self._tap(112, 122, .26)
        else:
            if exhausted or rotate:
                image = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
                for x, y in ((x, y) for y in (122, 253, 356) for x in (112, 199, 284, 370)):
                    trim = image[y - 32:y + 45, x - 42:x - 35]
                    gold = (trim[:, :, 2] > 184) & (trim[:, :, 1] > 161) & (trim[:, :, 0] < 176)
                    if gold.sum() > 37:
                        self._tap(x, y, .23)
            if self._hero == '珂莱塔':
                # Keep Zhezhi's Glacio and resonance skill outro for the first boss.
                picks = (112, 370) if rotate else (284, 199)
            elif self._hero == '相里要':
                picks = (112, 199) if rotate else (284, 370)
            else:
                picks = (112, 284) if rotate else (199, 370)
            if exhausted:
                image = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
                available = []
                for x in (112, 199, 284, 370):
                    count = image[148:159, x + 25:x + 36]
                    gold = cv2.inRange(count, (0, 148, 182), (163, 255, 255))
                    if cv2.countNonZero(gold) >= 8:
                        available.append(x)
                if len(available) >= 2:
                    picks = sorted(available, key=lambda x: x not in picks)[:2]
                else:
                    self._reserve_party(available)
                    self._tap(889, 529)
                    return
                self.log_info(f'助力可用 {available} 选择 {picks}')
            self._tap(picks[0], 122, .26)
            self._owned_support = None
            if rotate and self._hero not in ('珂莱塔', '椿', '长离'):
                self._owned_support = self._select_owned_support()
            if not self._owned_support:
                self._tap(picks[1], 122, .26)
                detail = self._read(.4, .08, .8, .203)
                self.log_info(f'{self._hero} 试用助力 {picks} {detail[:26]}')
        self._tap(889, 529)

    def _reserve_party(self, available):
        # After four entries the trial and owned versions share the same fatigue.
        self._owned_support = None
        if available:
            self._tap(available[0], 122, .3)
        chosen = len(available)
        for x, y in ((199, 356), (112, 253), (112, 356), (284, 253), (370, 253), (199, 253), (370, 356)):
            image = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
            digit = image[y + 24:y + 40, x + 24:x + 37]
            if cv2.countNonZero(cv2.inRange(digit, (0, 148, 182), (163, 255, 255))) < 8:
                continue
            self._tap(x, y, .42)
            image = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
            trim = image[y - 32:y + 45, x - 42:x - 35]
            if cv2.countNonZero(cv2.inRange(trim, (0, 161, 184), (176, 255, 255))) < 38:
                continue
            name = self._read(.4, .08, .8, .203)
            chosen += 1
            self.log_info(f'候补助力 {chosen} {name[:22]}')
            if chosen == 2:
                self._owned_support = next((s for s in ('达妮娅', '爱弥斯') if s in name), None)
                return
        raise RuntimeError('助力体力不足，未能组齐两位角色')

    def _select_owned_support(self):
        # The order of owned characters depends on the account and level sorting.
        heading = self._read(.05, .3, .28, .388)
        if '已有角色' not in heading:
            self.log_info(f'助力列表未定位到自有角色 {heading[:24]}')
            return False
        image = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
        count = image[380:396, 136:149]
        energy_pixels = cv2.countNonZero(cv2.inRange(count, (0, 148, 182), (163, 255, 255)))
        if energy_pixels < 8:
            self.log_info(f'助力体力未确认 {energy_pixels}')
            return False
        self._tap(112, 372, .65)
        name = self._read(.403, .079, .8, .203)
        self.log_info(f'助力自有角色第二行首位 体力像素 {energy_pixels} 名称 {name[:26]}')
        for support in ('达妮娅', '爱弥斯'):
            if support in name:
                self.log_info(f'第四界碑助力 莫宁 {support}')
                return support
        self._tap(112, 372, .28)
        return False

    def _map(self):
        title = self._read(.65, .11, .98, .19)
        self.log_info('当前界碑 ' + title)
        if self._empty(95):
            self._party(main=True)
            return
        if self._empty(197):
            self._party()
            return
        stage = title.split('界碑')[0]
        match = re.search(r'起始|第[一二三四五六七八九十]+', stage)
        if match:
            stage = match[0]
        if stage == '第四' and self._party_stage != stage:
            if not self._hero:
                self._tap(96, 529, .7)
                roster = self._read(.02, .02, .81, .41)
                if '选择共鸣者' in roster or '试用角色' in roster:
                    self._hero = next((name for name in self.HEROES if name in roster), None)
                    self.log_info(f'地图恢复主力 {self._hero} {roster[:32]}')
                    self._tap(965, 34, .8)
            self._party(rotate=True)
            self._party_stage = stage
            return
        if stage == '第八' and self._party_stage != stage:
            self._party(exhausted=True)
            self._party_stage = stage
            return
        if stage != self._checked_items and (self._collect or self._empty(434) or stage in ('第三', '第四', '第五', '第六', '第七')):
            self._equip(title)
            self._checked_items = stage
            return
        self._tap(892, 530, .46)
        warning = self._read(.23, .13, .77, .26)
        if '疲劳' in warning:
            self.log_info('助力调整 ' + warning)
            self._party(exhausted=True)
        else:
            self.sleep(.85)

    def _claim(self, x, y):
        self._tap(x, y, .78)
        if '获得' in self._read(.36, .15, .64, .37) or '空白' in self._read(.32, .8, .68, .95):
            self._tap(510, 508, .67)

    def _scroll_top(self):
        for attempt in range(5):
            image = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
            # The thin track stays bright even when the thumb is at the bottom.
            if (image[86:96, 930:936].min(axis=2) > 240).sum() >= 12:
                return
            if attempt == 0:
                self.scroll_relative(.56, .48, 12)
                self.sleep(.54)
                self.next_frame()
            else:
                self._tap(933, 84, .48)

    def _rewards(self):
        targets = {}
        for tab in (181, 109):
            self._tap(94, tab, .6)
            self._scroll_top()
            for _ in range(16):
                buttons = self.ocr(.72, .14, .89, .77)
                button = next((b for b in buttons if b.name.replace(' ', '') in ('领取', '领取奖励', '可领取')), None)
                if not button:
                    break
                self.log_info(f'领取探索任务 {button.name} {tab}')
                self._claim(821, round(button.center()[1] * 576 / self.height))
            if tab != 109:
                row = self._read(.26, .135, .68, .48).replace('／', '/')
                self._collect = bool(re.search(r'8种不同|[0-7]/8(?![0-9])', row))
                self.screenshot('梦野_集体任务复查')
                continue
            for pos in (0, 219, 318, 430, 440):
                if pos:
                    self._tap(933, pos, .55)
                rows = [(b.name, round(b.center()[1] * 576 / self.height))
                        for b in self.ocr(.28, .14, .88, .775)]
                for state, y in rows:
                    if '进行中' not in state:
                        continue
                    row = ''.join(s for s, cy in rows if abs(cy - y) < 37)
                    for hero in self.HEROES:
                        if hero in row:
                            goal = 3 if '三界碑' in row else 6 if '六界碑' in row else 8
                            targets[hero] = min(goal, targets.get(hero, 8))
            self._scroll_top()
        self._tap(94, 181, .84)
        self._scroll_top()
        # Rotate through unfinished characters when a single route plateaus.
        self._queue = [hero for hero in ('椿', '长离', '今汐', '相里要', '珂莱塔') if hero in targets]
        if self._collect:
            self._queue = ['长离']
        counts = self._read(.025, .137, .2, .38).replace('／', '/')
        numbers = re.search(r'([0-9]+)/15.*?([0-9]+)/7', counts)
        if not numbers:
            raise RuntimeError('无法读取两项探索进度 ' + counts)
        progress = tuple(map(int, numbers.groups()))
        self.log_info('探索任务 ' + counts + ' 候选 ' + str(targets))
        self.screenshot('梦野_任务进度_' + str(sum(progress)))
        for i, threshold in enumerate((3, 6, 9, 12, 15)):
            if threshold > sum(progress):
                break
            x = 471 + 101 * i
            image = cv2.resize(self.frame[:, :, :3], (1024, 576))
            badge = image[446:477, x + 12:x + 44]
            if ((badge[:, :, 2] > 175) & (badge[:, :, 1] < 125)).sum() > 6:
                self.log_info(f'领取累计完成 {threshold} 项奖励')
                self._claim(x, 484)
        return progress

    HEROES = ('今汐', '珂莱塔', '长离', '椿', '相里要')

    def _choose(self):
        if not self._reviewed:
            self._tap(965, 34, 1.1)
            return
        heroes = self._queue or ('椿', '长离', '今汐')
        hero = min(heroes, key=lambda h: (self._attempts.get(h, 0), -self._best.get(h, 0)))
        y = 114 + 76 * self.HEROES.index(hero)
        self._tap(132, y, 1.05)
        image = cv2.resize(self.frame[:, :, :3], (1024, 576))
        arrow = image[y - 7:y + 8, 31:40].min(axis=2)
        if (arrow > 200).sum() < 22 and hero not in self._read(.66, .065, .96, .25):
            raise RuntimeError('无法确认角色 ' + hero)
        self._pending = hero
        self._tap(836, 528, 1.75)

    @staticmethod
    def _retry_stage(text, retries):
        if '再次尝试' not in text or retries >= 2:
            return False
        clock = re.search(r'剩余时间[：:](\d{2}):(\d{2}):\d{2}', text)
        if not clock:
            return False
        seconds = 60 * int(clock[1]) + int(clock[2])
        if '第1-3节点' in text:
            return seconds < 125 - 15 * retries
        loss = re.search(r'时间变化[：:]-([0-9]{2}):(\d{2})', text)
        if not loss or retries:
            return False
        spent = 60 * int(loss[1]) + int(loss[2])
        return (('第4-6节点' in text and seconds < 150)
                or ('第7-9节点' in text and spent > 24 and seconds < 153)
                or ('第10-12节点' in text and spent > 85 and seconds < 60)
                or ('第16-18节点' in text and spent > 27 and seconds < 95))

    def run(self):
        self.reset_to_start()
        if not self.verify_start_state():
            raise RuntimeError('请打开梦野寻奇活动页或进入界碑')
        retries = 0
        self._checked_items = None
        self._reviewed = False
        self._queue = []
        self._attempts = {}
        self._best = {}
        self._items = set()
        self._described = set()
        self._collect = False
        self._item = ''
        self._pending = None
        self._party_stage = None
        self._owned_support = None
        hero_text = self._read(.90, .17, .99, .30)
        rechecking = False
        self._hero = next((name for name in self.HEROES if name in hero_text), None)
        last_page = ''
        repeats = 0
        idle = monotonic()
        while monotonic() - idle < 40:
            self.next_frame()
            text = self._read()
            if not self._hero and ('本节点' in text or '回音之钥' in text):
                self._hero = next((name for name in self.HEROES if name in text), None)
            signature = re.sub(r'[^一-龥]', '', text)[:28]
            repeats = repeats + 1 if signature == last_page else 0
            last_page = signature
            if signature and repeats > 9 and '加载' not in text and '荒寂梦野' not in text:
                raise RuntimeError('页面连续未推进 ' + signature)
            if '未携带' in text and '沉淀物' in text and '取消' in text:
                self.log_info('空装备提示，返回界碑重选沉淀物')
                self._tap(344, 361)
                self._checked_items = None
            elif '是否仍再次尝试' in text or ('再次尝试' in text and '确认' in text and '取消' in text and '本界碑' in text):
                retries = max(1, retries)
                self._tap(669, 363, 1.8)
            elif '已通过节点' in text and '再次探索' in text:
                self.log_info('探索结算 ' + text[:90])
                # A resumed exploration can start after the character selection screen.
                finished = next((h for h in self.HEROES if h in text.split('已通过节点')[0]), self._hero)
                if finished:
                    self._attempts.setdefault(finished, 1)
                    count = re.search(r'已通过节点\D{0,12}(\d{1,2})\d\d[:：]', text)
                    if count:
                        self._best[finished] = max(self._best.get(finished, 0), int(count[1]))
                        self.log_info(f'{finished} 本次任务最高通过节点 {self._best[finished]}')
                self._reviewed = False
                self._tap(898, 525, 1.6)
            elif '个人之旅' in text and '集体意识' in text:
                progress = self._rewards()
                if progress == (15, 7):
                    self.sleep(.6)
                    self.next_frame()
                    badges = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
                    for x in (471, 572, 673, 774, 875):
                        tile = badges[463:508, x - 21:x + 21]
                        if (tile.min(axis=2) > 235).sum() < 80:
                            raise RuntimeError('累计奖励未确认，请复查探索任务页')
                    totals = self._read(.025, .137, .2, .38).replace('／', '/')
                    if not re.search(r'15/15.*7/7', totals):
                        raise RuntimeError('探索进度复查失败 ' + totals)
                    if rechecking:
                        self.screenshot('梦野_探索任务全完成')
                        return {'个人之旅': '15/15', '集体意识': '7/7', '累计奖励': '5/5'}
                    self.screenshot('梦野_探索任务初验')
                    self._tap(965, 34, 1.3)
                    if '生存训练' not in self._read():
                        raise RuntimeError('未能返回梦野寻奇活动入口复核')
                    rechecking = True
                    self._reviewed = False
                    continue
                if rechecking:
                    raise RuntimeError('两次探索任务核验结果不同')
                self._reviewed = True
                self._tap(965, 34)
            elif '梦野寻奇' in text and '探索任务' in text:
                if '生存训练' in text:
                    if self._reviewed:
                        self._tap(852, 357, 1.3)
                    else:
                        self._tap(213, 461)
                elif '前往' in text:
                    self._tap(891, 528, 1.5)
                else:
                    self.sleep(.5)
            elif '开始探索' in text and '角色强化' in text:
                self._choose()
            elif '请选择敌人' in text or ('分支一' in text and '分支二' in text and '可获得沉淀物' in text):
                # The extra purple item is the first reward on the right.
                image = cv2.resize(self.frame[:, :, :3], (1024, 576), interpolation=cv2.INTER_AREA)
                drop = image[405:440, 563:599]
                purple = (drop[:, :, 2].astype('int16') - drop[:, :, 1] > 25).sum()
                bonus = (self._collect and self._hero == '长离' and self._attempts.get('长离', 0) >= 2
                         and purple > 190
                         and (drop.min(axis=2) > 130).sum() > 235)
                dodge_route = ('第15节点' in text and self._hero == '珂莱塔' and self._item == '渐毁理性'
                               and ('紫羽鹭' in text or '热熔棱镜' in text))
                choose_right = bonus or dodge_route
                self.log_info('选择分支 ' + ('二 ' if choose_right else '一 ') + text[:115])
                if self._collect:
                    self.screenshot('梦野_分支_' + str(self._checked_items))
                self._tap(728 if choose_right else 298, 511, 1.6)
            elif '节点特性' in text and '助力' in text and '界碑' in text:
                if self._pending:
                    hero = self._pending
                    self._hero = hero
                    self._party_stage = None
                    self.log_info('开始探索 ' + hero)
                    self._attempts[hero] = self._attempts.get(hero, 0) + 1
                    self._pending = None
                self._map()
            elif '梦野强化' in text:
                self._tap(974, 140)
            elif '战斗失败' in text and '再次尝试' in text:
                if retries >= 1 and '结算' in text:
                    self._tap(342, 362, 2)
                    if '再次尝试' not in self._read(.52, .55, .82, .72):
                        retries = 0
                else:
                    retries += 1
                    self._tap(671, 362, 2)
            elif '开启挑战' in text or '回音之钥' in text:
                self._begin()
            elif '本节点' in text or ('剩余时间' in text and '区域' in self._read(0., .205, .23, .335)):
                self._fight()
            elif '继续探索' in text:
                self.log_info(text[:120])
                if '队伍等级提升' in text and '主要' in text:
                    hero = next((name for name in self.HEROES if name in text.split('主要', 1)[1][:32]), None)
                    if hero:
                        self._hero = hero
                        self.log_info('确认主力 ' + hero)
                if self._retry_stage(text, retries):
                    retries += 1
                    self.log_info(f'{self._checked_items or "当前"}界碑补时重试 {retries}')
                    self._tap(381, 518, 1.4)
                    continue
                self._checked_items = None
                retries = 0
                buttons = self.ocr(.46, .83, .98, .96)
                button = next((b for b in buttons if '继续探索' in b.name), None)
                if button:
                    self.click(button, down_time=.09, after_sleep=1.55)
                else:
                    self.sleep(.3)
            elif '切换至最后' in text:
                self._tap(773, 464)
            elif '确认' in text and any(s in text for s in ('时刻之环', '沉淀物', '主要角色')):
                self._tap(511, 525)
            else:
                self.sleep(.45)
                continue
            idle = monotonic()
        raise RuntimeError('待识别的梦野画面 ' + text[:150])


Task = DreamlandTask
