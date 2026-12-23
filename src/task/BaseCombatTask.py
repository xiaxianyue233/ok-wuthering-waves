import re
import time
import unicodedata

import cv2
import numpy as np

from ok import Logger
from ok import safe_get
from src.combat.InputPacing import CombatInputPacing, switch_retry_interval
from src import text_white_color
from src.char.BaseChar import BaseChar, SwitchPriority, dot_color
from src.char.CharFactory import apply_team_char_classes, get_char_by_pos
from src.combat.CombatCheck import (
    CombatCheck,
    CLOUD_RETARGET_INTERVAL,
    CLOUD_RETARGET_SETTLE,
    RETARGET_CLICK_INTERVAL,
    RETARGET_SETTLE,
)
from src.task.BaseWWTask import BaseWWTask, isolate_white_text_to_black, isolate_dim_text_to_black, binarize_for_matching

logger = Logger.get_logger(__name__)
cd_regex = re.compile(r'\d{1,2}\.\d')


class NotInCombatException(Exception):
    """未处于战斗状态异常。"""
    pass


class CharDeadException(NotInCombatException):
    """角色死亡异常。"""
    pass


class CharRevivedException(CharDeadException):
    """角色已复活，用于中断当前战斗上下文并让任务重新进入。"""
    pass


class RotationHandoffFailed(Exception):
    """Return control to the combat loop after an unconfirmed handoff."""


class WorkshopRotationStalled(BaseException):
    """Unwind a cooperative workshop loop even if it catches ordinary exceptions."""


class WorkshopCombatEnded(BaseException):
    """Unwind a workshop rotation loop when combat has ended mid-macro."""


WORKSHOP_FIELD_TIMEOUT = 24
WORKSHOP_STALL_SAMPLE_INTERVAL = 0.5
WORKSHOP_NO_ENEMY_TIMEOUT = 3.5
WORKSHOP_HUD_LOST_TIMEOUT = 12.0
ABYSS_WAVE_WAIT_TIMEOUT = 10.0
ABYSS_TIMER_RECHECK_INTERVAL = 0.6
REVIVE_ITEM_DEFAULT_COOLDOWN = 60.0
REVIVE_TOAST_COOLDOWN_RE = re.compile(
    r'(?:冷却|冷卻|cooldown)[^\d]{0,12}(\d+)\s*(?:秒|s)|(\d+)\s*(?:秒|s)[^\n]{0,10}(?:后再使用|後再使用|cooldown)',
    re.IGNORECASE,
)
REVIVE_TOAST_COOLDOWN_FALLBACK_RE = re.compile(r'冷却|冷卻|cooldown', re.IGNORECASE)
REVIVE_TOAST_UNAVAILABLE_RE = re.compile(
    r'无法使用|無法使用|不可使用|不能使用|没有可用|沒有可用|cannot\s+use|no\s+reviv|unable\s+to\s+use',
    re.IGNORECASE,
)


mismatched_names = {
    "Douling": "Buling",
    "Xigelika": "Sigrika",
    "Linnai": "Lynae",
    "Luhesi": "Luuk Herssen",
    "Xiangliyao": "Xiangli Yao",
    "ShoreKeeper": "Shorekeeper",
    "Rover": "Rover",
    "YangYangSp": "Yangyang: Xuanling",
}


class BaseCombatTask(CombatCheck):
    owns_switch_healer_config = False
    owns_revive_item_config = False
    """基础战斗任务类，封装了游戏"鸣潮"中角色自动化操作的通用逻辑。"""
    CD_OCR_REFERENCE_ASPECT_RATIO = 16 / 9
    CD_OCR_SLOTS = (
        ('resonance', 0.82, 0.86),
        ('echo', 0.86, 0.91),
        ('liberation', 0.91, 0.97),
    )
    hot_key_verified = False  # 热键是否已验证
    freeze_durations = []  # 记录冻结/卡肉的持续时间

    def __init__(self, *args, **kwargs):
        """初始化战斗任务。

        Args:
            *args: 传递给父类的参数。
            **kwargs: 传递给父类的关键字参数。
        """
        super().__init__(*args, **kwargs)
        self.chars = [None, None, None]  # 角色列表
        self.char_texts = ['char_1_text', 'char_2_text', 'char_3_text']  # 角色文本标识符列表
        self.mouse_pos = None  # 当前鼠标位置
        self.combat_start = 0  # 战斗开始时间戳
        self._team_confirmed_at = None
        self._workshop_no_switch_turns = 0
        self._workshop_watch = None
        self._workshop_no_enemy_since = None
        self._workshop_hud_lost_since = None
        self._in_workshop_watch_check = False
        self._builtin_rotation_pending = False
        self._use_builtin_rotation = False
        self._unconfirmed_switch = None
        self._rotation_pacing = CombatInputPacing(lambda seconds: self.executor.sleep(seconds))
        self._abyss_force_combat_until = 0
        self._abyss_combat_active = False
        self._abyss_timer_checked_at = 0
        self._abyss_timer_value = None

        self.char_texts = ['char_1_text', 'char_2_text', 'char_3_text']
        self.add_text_fix({'Ｅ': 'e'})
        self.use_liberation = True
        # 由副本恢复循环维护: 本轮从信标直接进本时, 退本即回到信标并自动回血
        self.realm_entry_at_heal_point = False
        # 复苏道具冷却在游戏内跨战斗持续生效, 不随 do_reset_to_false 清零
        self._revive_item_cooldown_until = 0.0
        self._revive_disabled_for_combat = False
        self._revive_attempt_blocked_until = 0.0
        self._revive_no_popup_failures = 0
        self._known_dead_slots = set()

    def reset_combat_state(self, reason='combat reset'):
        self.reset_to_false(reason)
        self.chars = [None, None, None]
        self.freeze_durations = []

    def add_freeze_duration(self, start, duration=-1.0, freeze_time=0.1):
        """添加冻结持续时间。用于精确计算技能冷却等。

        Args:
            start (float): 冻结开始时间。
            duration (float, optional): 冻结持续时间。如果为-1.0, 则根据当前时间计算。默认为 -1.0。
            freeze_time (float, optional): 认为发生冻结的最小持续时间。默认为 0.1。
        """
        if duration < 0:
            duration = time.time() - start
        if start > 0 and duration > freeze_time:
            current_time = time.time()
            self.freeze_durations = [item for item in self.freeze_durations if item[0] > current_time - 60]
            self.freeze_durations.append((start, duration, freeze_time))

    def time_elapsed_accounting_for_freeze(self, start, intro_motion_freeze=False):
        """计算扣除冻结时间后经过的时间。

        Args:
            start (float): 开始时间戳。
            intro_motion_freeze (bool, optional): 是否考虑角色入场动画的特殊冻结。默认为 False。

        Returns:
            float: 扣除冻结后实际经过的时间 (秒)。
        """
        if start < 0:
            return 10000
        to_minus = 0
        for freeze_start, duration, freeze_time in self.freeze_durations:
            if start < freeze_start:
                if intro_motion_freeze:
                    if freeze_time == -100:
                        freeze_time = 0
                elif freeze_time == -100:
                    continue
                to_minus += duration - freeze_time
        if to_minus != 0:
            self.log_debug(f'time_elapsed_accounting_for_freeze to_minus {to_minus}')
        return time.time() - start - to_minus

    def send_key_and_wait_animation(self, key, check_function, total_wait=7, enter_animation_wait=0.6):
        """发送按键并等待动画完成。

        Args:
            key (str): 要发送的按键。
            check_function (callable): 检查动画是否结束的函数，返回 True 表示动画已结束。
            total_wait (int, optional): 总等待超时时间 (秒)。默认为 7。
            enter_animation_wait (float, optional): 进入动画的等待时间 (秒)。默认为 0.6。
        """
        start = time.time()
        animation_start = 0
        while time.time() - start < total_wait:
            if check_function():
                if animation_start > 0:
                    self._in_liberation = False
                    logger.debug(f'animation ended')
                    return
                else:
                    if time.time() - start > enter_animation_wait:
                        logger.info(f'send_key_and_wait_animation failed to enter animation')
                        return
                    logger.debug(f'animation not started send key {key}')
                    self.send_key(key, after_sleep=0.1)
            else:
                if animation_start == 0:
                    animation_start = time.time()
                    logger.debug(f'animation started: {animation_start}')
                self._in_liberation = True
            self.next_frame()
        logger.info(f'send_key_and_wait_animation timed out {key}')

    def refresh_cd(self):
        if self.scene.cd_refreshed:
            return
        index = self.get_current_char().index
        cds = self.cds.get(index)
        if cds is None:
            cds = {}
            self.cds[index] = cds
        cds['time'] = time.time()
        cds['resonance'] = 0
        cds['liberation'] = 0
        cds['echo'] = 0
        cd_x = self._cd_ocr_relative_x
        texts = self._cd_ocr_text(cd_x(0.82), 0.86, cd_x(0.97), 0.93)
        resonance_boundary = self.width_of_screen(cd_x(0.86))
        liberation_boundary = self.width_of_screen(cd_x(0.91))
        crossed_slots = set()
        for text in texts:
            left = text.x
            right = left + max(0, getattr(text, 'width', 0))
            if left < resonance_boundary < right or left < liberation_boundary < right:
                for slot_name, slot_x1, slot_x2 in self.CD_OCR_SLOTS:
                    if left < self.width_of_screen(cd_x(slot_x2)) and right > self.width_of_screen(cd_x(slot_x1)):
                        crossed_slots.add(slot_name)
                continue
            cd = convert_cd(text)
            if left < resonance_boundary:
                cds['resonance'] = cd
            elif left > liberation_boundary:
                cds['liberation'] = cd
            else:
                cds['echo'] = cd
        slot_processor = (
            isolate_dim_text_to_black
            if getattr(self, '_cd_dim_text', False)
            else isolate_white_text_to_black
        )
        for slot_name, slot_x1, slot_x2 in self.CD_OCR_SLOTS:
            if slot_name not in crossed_slots:
                continue
            slot_texts = self.ocr(cd_x(slot_x1), 0.86, cd_x(slot_x2), 0.93,
                                  frame_processor=slot_processor, match=cd_regex)
            if slot_texts:
                cds[slot_name] = convert_cd(slot_texts[0])
        self.scene.cd_refreshed = True
        self.log_debug(f'cd refreshed: {cds} {time.time() - cds["time"]}')

    def _cd_ocr_text(self, x1, y1, x2, y2):
        """读取 CD 数字: 先按近白阈值, 一个数字都没有时再按暗态阈值补读。

        技能图标冷却时会被整体压暗, CD 数字从纯白降到约 137 灰度(半透明白);
        近白阈值(240)会把它们和背景一起抹掉, 于是 CD 读成 0、技能被误判为可用
        而空按。命中暗态后记住状态, 稳态下每帧仍然只做一次 OCR。
        """
        dim = getattr(self, '_cd_dim_text', False)
        if dim:
            texts = self.ocr(x1, y1, x2, y2,
                             frame_processor=isolate_dim_text_to_black, match=cd_regex)
            if texts:
                return texts
            self._cd_dim_text = False
            return self.ocr(x1, y1, x2, y2,
                            frame_processor=isolate_white_text_to_black, match=cd_regex)
        texts = self.ocr(x1, y1, x2, y2,
                         frame_processor=isolate_white_text_to_black, match=cd_regex)
        if texts:
            return texts
        dim_texts = self.ocr(x1, y1, x2, y2,
                             frame_processor=isolate_dim_text_to_black, match=cd_regex)
        if dim_texts:
            self._cd_dim_text = True
        return dim_texts

    def _cd_ocr_relative_x(self, x):
        """Translate a 16:9 HUD x-coordinate to the current screen width.

        The skill row keeps its size relative to screen height, so ultrawide
        displays add horizontal space outside the 16:9 HUD layout.
        """
        screen_width = self.width_of_screen(1)
        reference_width = min(screen_width, self.height_of_screen(1) * self.CD_OCR_REFERENCE_ASPECT_RATIO)
        return 1 - (1 - x) * reference_width / screen_width

    def get_cd(self, box_name, char_index=None):
        self.refresh_cd()
        if char_index is None:
            char_index = self.get_current_char().index
        if cds := self.cds.get(char_index):
            time_elapsed = self.time_elapsed_accounting_for_freeze(cds['time'])
            return cds[box_name] - time_elapsed
        else:
            return 0

    def use_revive_item_enabled(self):
        return bool(self.owns_revive_item_config and self.config.get('Use Revive Item', False))

    def can_try_revive_item(self):
        if not self.use_revive_item_enabled() or self._revive_disabled_for_combat or self.in_liberation:
            return False
        now = time.monotonic()
        return now >= self._revive_item_cooldown_until and now >= self._revive_attempt_blocked_until

    def is_slot_dead(self, index):
        """通过离场角色头像灰度化 + 头像下方空血条判定指定槽位是否阵亡。"""
        if self.frame is None or index is None or index < 0:
            return False
        visible, active_slot, count = self.in_team()
        if not visible or index == active_slot or index >= count:
            return False
        box = self.get_box_by_name(f'box_char_{index + 1}')
        if box is None:
            return False
        h_frame, w_frame = self.frame.shape[:2]
        x1 = max(0, int(box.x))
        y1 = max(0, int(box.y))
        x2 = min(w_frame, int(box.x + box.width))
        y2 = min(h_frame, int(box.y + box.height))
        if x2 <= x1 + 4 or y2 <= y1 + 4:
            return False
        crop = self.frame[y1:y2, x1:x2]
        ch, cw = crop.shape[:2]
        yy, xx = np.ogrid[:ch, :cw]
        radius = min(cw, ch) * 0.36
        mask = (xx - cw / 2) ** 2 + (yy - ch / 2) ** 2 <= radius ** 2
        if not np.any(mask):
            return False
        bgr = crop[mask].astype(np.int16)
        chroma = bgr.max(axis=1) - bgr.min(axis=1)
        if float(chroma.mean()) >= 2.2 or float(np.percentile(chroma, 90)) >= 6.0:
            return False
        hp_y1 = max(0, y2)
        hp_y2 = min(h_frame, y2 + max(4, int(h_frame * 0.005)))
        hp_x1 = max(0, x1 + max(2, int(box.width * 0.05)))
        hp_x2 = min(w_frame, x2 - max(2, int(box.width * 0.05)))
        if hp_y2 <= hp_y1 or hp_x2 <= hp_x1:
            return False
        hp_band = self.frame[hp_y1:hp_y2, hp_x1:hp_x2]
        max_row_bright = float((hp_band.max(axis=2) > 170).mean(axis=1).max())
        dead = max_row_bright < 0.02
        if dead:
            self._known_dead_slots.add(index)
        return dead

    def is_slot_known_dead(self, index):
        """判断槽位当前是否阵亡（结合实时视觉检测与本场战斗已知阵亡缓存，防止满协奏光圈等特效遮挡误判）。"""
        if index is None or index < 0:
            return False
        visible, active_slot, count = self.in_team()
        if visible and active_slot == index:
            self._known_dead_slots.discard(index)
            return False
        if self.is_slot_dead(index):
            return True
        if index in self._known_dead_slots:
            # 只有明确看到彩色头像且非纯灰时才解除已知阵亡状态（如外部手动复活）
            if visible and index < count and self.frame is not None:
                box = self.get_box_by_name(f'box_char_{index + 1}')
                if box is not None:
                    h_frame, w_frame = self.frame.shape[:2]
                    x1, y1 = max(0, int(box.x)), max(0, int(box.y))
                    x2, y2 = min(w_frame, int(box.x + box.width)), min(h_frame, int(box.y + box.height))
                    hp_y1, hp_y2 = max(0, y2), min(h_frame, y2 + max(4, int(h_frame * 0.005)))
                    hp_x1 = max(0, x1 + max(2, int(box.width * 0.05)))
                    hp_x2 = min(w_frame, x2 - max(2, int(box.width * 0.05)))
                    if hp_y2 > hp_y1 and hp_x2 > hp_x1:
                        hp_band = self.frame[hp_y1:hp_y2, hp_x1:hp_x2]
                        if float((hp_band.max(axis=2) > 170).mean(axis=1).max()) >= 0.05:
                            self._known_dead_slots.discard(index)
                            return False
            return True
        return False

    def find_revive_item_popup(self):
        return self.find_one('revive_confirm_hcenter_vcenter', threshold=0.8)

    def _check_revive_toast_cooldown(self):
        """检查顶部提示条是否处于复苏道具冷却中或当前模式不可用。"""
        texts = self.ocr(box=self.box_of_screen(0.25, 0.14, 0.75, 0.26), name='revive_toast')
        combined = ' '.join(t.name for t in texts if getattr(t, 'name', None))
        if not combined:
            return None
        if match := REVIVE_TOAST_COOLDOWN_RE.search(combined):
            secs = int(match.group(1) or match.group(2))
            self._revive_item_cooldown_until = time.monotonic() + max(1, secs)
            logger.info(f'Revive item on cooldown for {secs}s ({combined})')
            return 'cooldown'
        if REVIVE_TOAST_COOLDOWN_FALLBACK_RE.search(combined):
            self._revive_item_cooldown_until = time.monotonic() + 10.0
            logger.info(f'Revive item on cooldown ({combined})')
            return 'cooldown'
        if REVIVE_TOAST_UNAVAILABLE_RE.search(combined):
            self._revive_disabled_for_combat = True
            logger.info(f'Revive item unavailable in current combat ({combined})')
            return 'unavailable'
        return None

    def _close_revive_item_popup(self):
        """关闭“选择复苏物品”弹窗（优先点弹窗右上角关闭按钮，再回退通用关弹窗）。"""
        self.click_relative(0.803, 0.194, after_sleep=0.3)
        self.next_frame()
        if self.in_team()[0] or not self.find_revive_item_popup():
            return True
        return self.close_revive_popup()

    def confirm_revive_item_popup(self, confirm_box=None, target_slot=None):
        """点击“选择复苏物品”弹窗的确认按钮，使用默认选中的复苏道具复活角色。"""
        if confirm_box is None:
            confirm_box = self.find_revive_item_popup()
        if confirm_box is None:
            return False
        previous_skip = self.skip_combat_check
        self.skip_combat_check = True
        try:
            click_x = confirm_box.x - confirm_box.width * 0.8
            click_y = confirm_box.y + confirm_box.height * 0.5
            self.click(click_x, click_y, move_back=True)
            t0 = time.monotonic()
            retried = False
            while time.monotonic() - t0 < 2.0:
                self.next_frame()
                if self.in_team()[0]:
                    self._revive_item_cooldown_until = time.monotonic() + REVIVE_ITEM_DEFAULT_COOLDOWN
                    self._revive_no_popup_failures = 0
                    self._revive_attempt_blocked_until = 0.0
                    self._workshop_no_enemy_since = None
                    self._workshop_hud_lost_since = None
                    if target_slot is not None:
                        self._known_dead_slots.discard(target_slot)
                    else:
                        self._known_dead_slots.clear()
                    self.info['Revive Item Used'] = self.info.get('Revive Item Used', 0) + 1
                    self.info_set('Revive', 'Item Used')
                    self.log_info(self.tr('Revived fallen character with item'))
                    # 等待约 0.25s 过渡帧，避免刚复活瞬间 0.2s 切人 CD 吞键
                    self.sleep(0.25)
                    self.next_frame()
                    return True
                if not retried and time.monotonic() - t0 >= 0.8:
                    retry_box = self.find_revive_item_popup()
                    if retry_box is not None:
                        retried = True
                        self.click(retry_box.x - retry_box.width * 0.8,
                                   retry_box.y + retry_box.height * 0.5, move_back=True)
                self.sleep(0.05)
            logger.warning('confirm_revive_item_popup: popup did not close, dismissing and disabling for combat')
            self._close_revive_item_popup()
            self._revive_disabled_for_combat = True
            return False
        finally:
            self.skip_combat_check = previous_skip

    def _prioritize_dead_slots(self, dead_slots, active_slot, count):
        has_alive_healer = any(
            char is not None and char.is_healer and char.index != -1
            and char.index < count and char.index not in dead_slots
            for char in self.chars
        )

        def sort_key(slot):
            char = safe_get(self.chars, slot)
            if char is None:
                return (3, slot)
            if not has_alive_healer and char.is_healer:
                return (0, slot)
            if char.is_main_dps:
                return (1, slot)
            if char.is_sub_dps:
                return (2, slot)
            return (3, slot)

        return sorted(dead_slots, key=sort_key)

    def try_revive_dead_chars(self, slot_index=None):
        """检测到阵亡队友且复苏道具就绪时，切向该槽位并确认使用复苏道具。"""
        if not self.use_revive_item_enabled():
            return False
        if confirm := self.find_revive_item_popup():
            return self.confirm_revive_item_popup(confirm)
        if not self.can_try_revive_item():
            return False
        visible, active_slot, count = self.in_team()
        if not visible or count < 2:
            return False
        if slot_index is not None:
            if not (0 <= slot_index < count and slot_index != active_slot and self.is_slot_known_dead(slot_index)):
                return False
            dead_slots = [slot_index]
        else:
            dead_slots = [i for i in range(count) if i != active_slot and self.is_slot_known_dead(i)]
            if not dead_slots:
                return False
            dead_slots = self._prioritize_dead_slots(dead_slots, active_slot, count)

        target_slot = dead_slots[0]
        previous_skip = self.skip_combat_check
        self.skip_combat_check = True
        try:
            logger.info(f'Detected fallen character in slot {target_slot + 1}, attempting item revive')
            self.send_key(str(target_slot + 1))
            t0 = time.monotonic()
            while time.monotonic() - t0 < 0.9:
                self.next_frame()
                if confirm := self.find_revive_item_popup():
                    return self.confirm_revive_item_popup(confirm, target_slot=target_slot)
                if self._combat_team_slot() == target_slot:
                    # 实际成功切入，说明该槽位并非阵亡
                    self._known_dead_slots.discard(target_slot)
                    return False
                self.sleep(0.05)
            toast = self._check_revive_toast_cooldown()
            if toast in ('cooldown', 'unavailable'):
                return False
            self._revive_no_popup_failures += 1
            self._revive_attempt_blocked_until = time.monotonic() + 3.0
            if self._revive_no_popup_failures >= 2:
                self._revive_disabled_for_combat = True
                logger.info('Revive item popup did not appear repeatedly; disabling item revive for this combat')
            return False
        finally:
            self.skip_combat_check = previous_skip

    def close_revive_popup(self):
        """关闭角色死亡弹窗。

        优先点击弹窗按钮 (避免 ESC 注入偶发不生效)，依次尝试:
        cancel_button → btn_dialog_close → 最后回退 ESC。
        供 BaseCombatTask 与 DomainTask 的死亡恢复共用, 保证关弹窗稳定。

        Returns:
            bool: True 表示通过点击按钮关闭, False 表示回退到了 ESC。
        """
        if self.wait_click_feature(['cancel_button_hcenter_vcenter',
                                    'cancel_button_highlight_hcenter_vcenter'],
                                   raise_if_not_found=False,
                                   time_out=1.2,
                                   click_after_delay=0.2,
                                   threshold=0.7):
            return True
        btn_dialog_close = self.find_one('btn_dialog_close', threshold=0.8)
        if btn_dialog_close:
            self.click(btn_dialog_close, move_back=True)
            return True
        self.send_key('esc', after_sleep=2)
        self.sleep(1)
        return False

    def revive_action(self):
        """角色死亡恢复：关闭弹窗 → 传最近传送点回血。"""
        try:
            self.close_revive_popup()  # ① 关闭复活弹窗 (点按钮优先, esc 兜底)
            if self.realm_entry_at_heal_point and self.in_realm():
                self.ensure_main(time_out=120)  # 退本回到信标, 游戏自动回血
                logger.info('revive_action: left realm at heal point, skip teleport')
                return True
            self.revive_at_tower_and_heal()
            logger.info(f'revive_action success')
            return True
        except Exception as e:
            logger.error(f'revive_action failed', e)
            return False

    def get_revive_search_boss_name(self):
        revive_search_names = {
            'zh_CN': '无冠者',
            'zh_TW': '無冠者',
            'en_US': 'Crownless',
        }
        return revive_search_names.get(self.game_lang, '无冠者')

    def revive_at_tower_and_heal(self):
        """搜索对应语言的无冠者/Crownless→探测打开地图→找最近传送点回血。

        不再依赖已被移除的 go_to_tower。改用 F2 图鉴搜索对应语言的目标名称后点"探测"，
        游戏会把地图定位到固定位置，从该位置寻找传送点回血，结果稳定可复现。
        前提：调用前已回到大世界 (副本内死亡需先退本)。
        """
        for _ in range(2):
            # The party HUD can remain visible inside a timed instance during revival.
            self.ensure_main(time_out=120)
            if not self.wait_until(lambda: self.in_world() and not self.find_one(
                    'revive_confirm_hcenter_vcenter', threshold=0.8), time_out=20, raise_if_not_found=False):
                logger.warning('Open world not detected after revival')
                continue
            gray_book = self.openF2Book("gray_book_all_monsters", select_tab=False)
            # Both the HUD and the revive item dialog can match the guide tab (#1900).
            if self.in_team_and_world() or self.find_one('revive_confirm_hcenter_vcenter', threshold=0.8):
                logger.warning('Party HUD or revive prompt still visible after opening the guide')
                continue
            self.click_box(gray_book, after_sleep=1.5)
            self.click(0.13, 0.14, after_sleep=0.5)  # 搜索图标
            self.input_text(self.get_revive_search_boss_name())
            self.sleep(0.3)
            self.click(0.20, 0.14, after_sleep=0.3)  # 点搜索框确保焦点
            self.send_key('enter', after_sleep=0.5)
            self.click(0.13, 0.24, after_sleep=0.5)  # 选中第一条结果
            self.click(0.89, 0.92, after_sleep=1)
            if self.wait_until(lambda: self.find_best_match_in_box(
                    self.box_of_screen(0.1, 0.1, 0.9, 0.9),
                    ['map_way_point', 'map_way_point_big'], 0.6) is not None,
                    time_out=4, raise_if_not_found=False):
                self._travel_to_nearest_waypoint()
                return
            logger.warning('No waypoint detected after opening the map from the guide')
        raise RuntimeError(self.tr('Can not find a teleport to heal'))

    def teleport_to_heal(self):
        """按 M 开图, 就近找传送点回血 (供 FarmEchoTask 在 boss 点使用)。"""
        self.ensure_main(time_out=10)
        self.log_info(self.tr('click m to open the map'))
        start = time.time()
        while self.in_team_and_world() and time.time() - start < 20:
            self.send_key('m', after_sleep=2)
        self._travel_to_nearest_waypoint()

    def _travel_to_nearest_waypoint(self):
        """在已打开的地图界面上, 按距离从近到远尝试传送点, 等回到大世界。"""
        self.sleep(2)
        area = self.box_of_screen(0.1, 0.1, 0.9, 0.9)
        teleports = []
        for scan in range(3):
            if scan:
                self.sleep(1)
            for name in ('map_way_point', 'map_way_point_big'):
                for box in self.find_feature(name, box=area, threshold=0.6):
                    if all(abs(box.x - other.x) > 30 or abs(box.y - other.y) > 30
                           for other in teleports):
                        teleports.append(box)
            if teleports:
                break
        if not teleports:
            raise RuntimeError(self.tr('Can not find a teleport to heal'))
        center_x, center_y = self.width / 2, self.height / 2
        teleports.sort(key=lambda box: (box.x + box.width / 2 - center_x) ** 2
                       + (box.y + box.height / 2 - center_y) ** 2)
        travel = None
        for teleport in teleports:
            self.click(teleport, after_sleep=1)
            travel = self.wait_feature('gray_teleport', raise_if_not_found=False, time_out=3)
            if travel:
                break
            # 传送点与其它图标重叠时, 游戏会先弹出图标选择列表, 点地图空白关闭后换下一个传送点
            self.click(0.06, 0.5, after_sleep=1)
        if not travel:
            raise RuntimeError(self.tr('Can not find the travel button'))
        self.click_box(travel, relative_x=1.5)
        self.wait_in_team_and_world(time_out=120)
        self.sleep(2)

    def raise_not_in_combat(self, message):
        """抛出未在战斗状态的异常。

        Args:
            message (str): 异常信息。
            exception_type (Exception, optional): 要抛出的异常类型。默认为 NotInCombatException。
        """
        exception_type = None
        logger.info(message)
        if confirm := self.wait_feature('revive_confirm_hcenter_vcenter', threshold=0.8, time_out=2):
            self.log_info(self.tr('raise_not_in_combat char dead'))
            if self.use_revive_item_enabled() and self.confirm_revive_item_popup(confirm):
                raise CharRevivedException(message)
            if self.reset_to_false(reason=message):
                logger.error(f'reset to false failed: {message}')
            from src.task.AutoCombatTask import AutoCombatTask
            if not isinstance(self, AutoCombatTask) and self.revive_action():
                exception_type = CharRevivedException
                self.info_set('Revive', 'Success')
            else:
                exception_type = CharDeadException
                self.info_set('Revive', 'Failed')
        elif self.reset_to_false(reason=message):
            logger.error(f'reset to false failed: {message}')
        if exception_type is None:
            exception_type = NotInCombatException
        raise exception_type(message)

    def do_reset_to_false(self):
        self._workshop_no_switch_turns = 0
        self._builtin_rotation_pending = False
        self._use_builtin_rotation = False
        self._unconfirmed_switch = None
        self.scene.reset_abyss_start()
        self._abyss_force_combat_until = 0
        self._abyss_combat_active = False
        self._abyss_timer_checked_at = 0
        self._abyss_timer_value = None
        self._revive_disabled_for_combat = False
        self._revive_attempt_blocked_until = 0.0
        self._revive_no_popup_failures = 0
        self._known_dead_slots.clear()
        return super().do_reset_to_false()

    def _record_retarget_wait(self, wall_start, elapsed):
        super()._record_retarget_wait(wall_start, elapsed)
        if elapsed >= 0.3:
            self.add_freeze_duration(wall_start, elapsed)
            self._workshop_hud_lost_since = None
            self._workshop_no_enemy_since = None
            if self._workshop_watch is not None:
                stable_slot, previous_slot, switched_at, sample_after = self._workshop_watch
                now = time.monotonic()
                self._workshop_watch = (
                    stable_slot,
                    previous_slot,
                    switched_at + elapsed,
                    min(sample_after, now + WORKSHOP_STALL_SAMPLE_INTERVAL),
                )

    def _has_active_timed_challenge(self, force=False):
        if not self.in_team()[0] or self.in_world():
            return None
        remaining = self.get_abyss_remaining_time(force=force)
        if remaining is not None and remaining > 0:
            return remaining
        return None

    def on_retarget_failed(self):
        """计时挑战（海墟/深塔/矩阵）转波次期间防误脱战，并持续等待下一波刷新后重新锁定。"""
        remaining = self._has_active_timed_challenge(force=True)
        if remaining is None:
            if getattr(self, '_abyss_combat_active', False) and self.in_team()[0] and not self.in_world():
                # 已确认在计时挑战中时，隔 0.35s 复核一次倒计时以防单帧特效遮挡
                super(BaseWWTask, self).sleep(0.35)
                self.next_frame()
                remaining = self._has_active_timed_challenge(force=True)
            if remaining is None:
                return False

        self._abyss_combat_active = True
        wait_start_wall = time.time()
        wait_start_mono = time.monotonic()
        last_timer_check = wait_start_mono
        timer_misses = 0
        is_browser = self.is_browser()
        interval = CLOUD_RETARGET_INTERVAL if is_browser else RETARGET_CLICK_INTERVAL
        settle = CLOUD_RETARGET_SETTLE if is_browser else RETARGET_SETTLE
        logger.info(
            f'Timed challenge active (remaining={remaining:.1f}s), '
            f'waiting for next wave to spawn and lock'
        )
        try:
            while time.monotonic() - wait_start_mono < ABYSS_WAVE_WAIT_TIMEOUT:
                if not self.in_team()[0]:
                    super(BaseWWTask, self).sleep(0.25)
                    self.next_frame()
                    if not self.in_team()[0]:
                        logger.info('Left team HUD during timed wave wait, exiting combat')
                        return False
                if self.middle_click(interval=interval):
                    left = ABYSS_WAVE_WAIT_TIMEOUT - (time.monotonic() - wait_start_mono)
                    if left > 0:
                        super(BaseWWTask, self).sleep(min(settle, left))
                self.next_frame()
                if self.target_visible():
                    waited = time.monotonic() - wait_start_mono
                    logger.info(f'Next wave locked after +{waited:.2f}s (remaining={remaining:.1f}s)')
                    return True
                now = time.monotonic()
                if now - last_timer_check >= ABYSS_TIMER_RECHECK_INTERVAL:
                    last_timer_check = now
                    checked = self._has_active_timed_challenge(force=True)
                    if checked is not None:
                        remaining = checked
                        timer_misses = 0
                    else:
                        timer_misses += 1
                        if timer_misses >= 2:
                            logger.info('Timed challenge countdown ended during wave wait, exiting combat')
                            return False
            checked = self._has_active_timed_challenge(force=True)
            if checked is not None:
                logger.info(
                    f'Timed challenge wave wait reached {ABYSS_WAVE_WAIT_TIMEOUT:.0f}s cap '
                    f'(remaining={checked:.1f}s), staying in combat'
                )
                return True
            return False
        finally:
            waited = time.monotonic() - wait_start_mono
            if waited >= 0.3:
                self._record_retarget_wait(wait_start_wall, waited)

    def do_check_in_combat(self, target):
        if time.monotonic() < self._abyss_force_combat_until:
            return True
        return super().do_check_in_combat(target)

    def get_abyss_remaining_time(self, force=False):
        now = time.monotonic()
        if not force and now - getattr(self, '_abyss_timer_checked_at', 0) < 0.4:
            return self._abyss_timer_value
        self._abyss_timer_checked_at = now
        box = self.box_of_screen_scaled(3840, 2160, 1820, 266, 2100, 340,
                                        name='abyss_remaining_time', hcenter=True)
        self._abyss_timer_value = None
        for item in self.ocr(box=box):
            text = unicodedata.normalize('NFKC', item.name).strip()
            if match := re.fullmatch(r'(\d{1,2}):([0-5]\d)(?:[:.](\d{1,2}))?', text):
                fraction = int(match[3]) / 10 ** len(match[3]) if match[3] else 0
                self._abyss_timer_value = int(match[1]) * 60 + int(match[2]) + fraction
                break
        return self._abyss_timer_value

    def find_abyss_start_marker(self, box=None):
        # Exclude the identical quest icon at the left edge of the HUD.
        if box is None:
            box = self.box_of_screen(0.15, 0.15, 0.85, 0.85)
        return (self.find_one('abyss_start_marker', box=box, threshold=0.75)
                or self.find_one('abyss_tower_start_marker', box=box, threshold=0.75,
                                 frame_processor=binarize_for_matching))

    def check_abyss_start(self, has_f):
        now = time.monotonic()
        last_seen = self.scene.abyss_start_seen_at
        if not has_f:
            if last_seen is None or now - last_seen >= 5:
                self.scene.reset_abyss_start()
                return False
            if self.scene.abyss_f_disappeared_at is None:
                self.scene.abyss_f_disappeared_at = now
            elif now - self.scene.abyss_f_disappeared_at > 0.5:
                self.scene.reset_abyss_start()
                return False
        marker = self.find_abyss_start_marker(box=None if has_f else self.scene.abyss_start_marker_box)
        if has_f:
            self.scene.abyss_start_seen_at = time.monotonic() if marker else None
            self.scene.abyss_f_disappeared_at = None
            # Keep some margin for the marker's motion while it fades out.
            self.scene.abyss_start_marker_box = marker.scale(1.5) if marker else None
            return False
        if marker:
            # F can disappear slightly before the start marker fades out.
            return False
        self.scene.reset_abyss_start()
        if not self.in_team()[0] or not self.load_chars():
            return False
        self.log_info(self.tr('Abyss start prompt disappeared, force enter combat'))
        return self.force_abyss_combat(started_at=last_seen)

    def force_abyss_combat(self, started_at=None):
        self._in_combat = True
        self._abyss_combat_active = True
        self._abyss_force_combat_until = (time.monotonic() if started_at is None else started_at) + 5
        return self.scene.set_in_combat()

    def dismiss_abyss_character_info(self):
        """Close the optional character introduction shown by some Abyss arenas."""
        header = self.ocr(
            box=self.box_of_screen(0.38, 0.16, 0.85, 0.25),
            match=re.compile(
                r'^\s*(?:战斗特色|戰鬥特色|Combat\s+(?:Features|Characteristics|Style))\s*$', re.I))
        if not header:
            return False
        # This overlay's top-right close control skips all introduction pages.
        self.click(0.942, 0.058, after_sleep=0.5)
        self.next_frame()
        return True

    def restart_combat_in_abyss(self):
        """Restart the current Abyss challenge and return with combat active.

        Call from an Abyss arena, its pause/result screen, or its selected floor.
        Combat detection is forced true for five seconds after pressing F;
        subsequent combat loops use the usual checks again.
        """
        rechallenge_text = re.compile(r'^\s*(?:重新挑战|重新挑戰|再次挑战|再次挑戰|Rechallenge)\s*$',
                                      re.IGNORECASE)
        confirm_text = re.compile(r'^\s*(?:确认|確認|确定|確定|Confirm)\s*$', re.IGNORECASE)
        start_text = re.compile(r'^\s*(?:挑战开始|挑戰開始|开始挑战|開始挑戰|开启挑战|開啟挑戰|Start\s*Challenge)\s*$', re.I)

        def dismiss_arena_details():
            if self.dismiss_abyss_character_info():
                return True
            if self.ocr(box=self.box_of_screen(0.02, 0.25, 0.35, 0.4),
                        match=re.compile(r'^\s*(?:环境特性|環境特性|Environment(?:al)?\s*(?:Details|Features))\s*$', re.I)):
                self.send_key('esc', after_sleep=0.5)
                self.next_frame()
                return True
            return False

        def find_start_for_restart():
            # This help overlay may appear after the arena has already loaded.
            dismiss_arena_details()
            marker = self.find_abyss_start_marker()
            if not marker:
                handle_restart_dialog()
            return marker

        def handle_restart_dialog():
            # Result screens ask whether to reuse the current team. A result
            # can also replace the pause menu if its timer expires meanwhile.
            if dismiss_arena_details():
                return
            if buttons := self.ocr(box=self.box_of_screen(0.5, 0.5, 0.8, 0.75), match=confirm_text):
                self.click(buttons[0], after_sleep=1)
            elif buttons := self.ocr(match=rechallenge_text):
                self.click(buttons[0], after_sleep=1)
            elif buttons := self.ocr(box=self.box_of_screen(0.55, 0.75, 0.98, 0.98), match=start_text):
                # Tower success returns to the still-selected floor/team.
                self.click(buttons[0], after_sleep=1)

        previous_skip = self.skip_combat_check
        self.reset_to_false(reason='restart Abyss challenge')
        self.skip_combat_check = True
        try:
            dismiss_arena_details()
            result_confirm_text = re.compile(r'^\s*(?:确认成绩|確認成績|Confirm\s*Results?)\s*$', re.I)
            result_button = self.ocr(box=self.box_of_screen(0.3, 0.7, 0.7, 0.95), match=result_confirm_text)
            if not result_button and self.ocr(box=self.box_of_screen(0.3, 0.2, 0.7, 0.4),
                                              match=re.compile(r'挑战成功|挑戰成功|Challenge\s*(?:Complete|Success)', re.I)):
                result_button = self.wait_ocr(match=result_confirm_text, time_out=5)
            if result_button:
                self.click(result_button[0], after_sleep=1)
                if self.ocr(box=self.box_of_screen(0.2, 0.3, 0.8, 0.6),
                            match=re.compile(r'是否覆盖|是否覆蓋|overwrite', re.I)):
                    self.send_key('esc', after_sleep=0.5)
            rechallenge = self.ocr(match=rechallenge_text)
            if not rechallenge and not self.find_abyss_start_marker():
                if start_buttons := self.ocr(box=self.box_of_screen(0.55, 0.75, 0.98, 0.98), match=start_text):
                    self.click(start_buttons[0], after_sleep=1)
                    self.wait_until(self.find_abyss_start_marker, time_out=30,
                                    raise_if_not_found=True, post_action=handle_restart_dialog)
                else:
                    # Active combat and dead characters both use the pause menu.
                    self.send_key('esc', after_sleep=1)
                    rechallenge = self.wait_ocr(match=rechallenge_text, time_out=5)
            if rechallenge:
                self.click(rechallenge[0], after_sleep=1)
                self.wait_until(self.find_abyss_start_marker, time_out=30,
                                raise_if_not_found=True, post_action=handle_restart_dialog)
            if not self.walk_to_box(find_start_for_restart,
                                    end_condition=self.find_f_with_text, time_out=30):
                raise RuntimeError(self.tr('Could not reach the Abyss challenge start'))
            if not self.load_chars():
                raise RuntimeError(self.tr('Could not load the Abyss team'))
            self.send_key('f')
            return self.force_abyss_combat()
        finally:
            self.skip_combat_check = previous_skip

    def wait_combat(self, target=True, time_out=10, raise_if_not_found=True):
        start = time.time()
        result = None
        while time.time() - start < time_out:
            if result := self.in_combat():
                break
            if target:
                self.middle_click(interval=0.5)
            self.sleep(0.02)

        if raise_if_not_found and not result:
            raise Exception(self.tr('wait condition failed while walking'))
        return result

    def available(self, name, check_color=True, check_cd=True):
        """检查指定名称的技能或动作是否可用 (通过颜色百分比和冷却时间判断)。

        Args:
            name (str): 技能或动作的名称 (例如 'resonance', 'echo')。

        Returns:
            bool: 如果可用则返回 True, 否则 False。
        """
        if check_color:
            current = self.box_highlighted(name)
        else:
            current = 1
        if current > 0 and (not check_cd or not self.has_cd(name)):
            return True

    def box_highlighted(self, name):
        current = self.calculate_color_percentage(text_white_color,
                                                  self.get_box_by_name(f'box_{name}'))
        if current > 0:
            current = 1
        else:
            current = 0
        return current

    def combat_once(self, wait_combat_time=200, raise_if_not_found=True, target=False):
        """执行一次完整的战斗流程。

        Args:
            wait_combat_time (int, optional): 等待进入战斗状态的超时时间 (秒)。默认为 200。
            raise_if_not_found (bool, optional): 如果未找到战斗状态是否抛出异常。默认为 True。
        """
        if wait_combat_time > 0:
            result = self.wait_combat(target=target, time_out=wait_combat_time, raise_if_not_found=raise_if_not_found)
        if self.switch_healer_enabled():
            self.load_chars()
            self.switch_healer()
        self.info['Combat Count'] = self.info.get('Combat Count', 0) + 1
        try:
            while self.in_combat():
                logger.debug(f'combat_once loop {self.chars}')
                self.perform_current_char()
            revive_popup = 'revive_confirm_hcenter_vcenter'
            if self.find_one(revive_popup, threshold=0.8) and not self.in_team()[0]:
                self.next_frame()
                if self.find_one(revive_popup, threshold=0.8) and not self.in_team()[0]:
                    self.raise_not_in_combat('combat_once ended with revive popup')
        except CharDeadException as e:
            raise e
        except NotInCombatException as e:
            logger.info(f'combat_once out of combat break {e}')
        self.combat_end()
        if self.switch_healer_enabled():
            self.switch_healer()
        self.wait_in_team_and_world(time_out=10, raise_if_not_found=False)
        return result

    def run_in_circle_to_find_echo(self, circle_count=3):
        """通过绕圈移动来尝试拾取声骸。

        Args:
            circle_count (int, optional): 绕圈的次数。默认为 3。

        Returns:
            bool: 如果成功拾取到声骸则返回 True, 否则 False。
        """
        directions = ['w', 'a', 's', 'd']
        step = 0.8
        duration = 0.8
        total_index = 0
        for count in range(circle_count):
            logger.debug(f'running first circle_count{circle_count} circle {total_index} duration:{duration}')
            for direction in directions:
                if total_index > 2 and (total_index + 1) % 2 == 0:
                    if not (count == circle_count - 1 and direction == directions[-1]):
                        duration += step

                if self.send_key_and_wait_f(direction, False, time_out=duration, running=True,
                                            target_text=self.absorb_echo_text()):
                    if self.pick_f():
                        return True
                total_index += 1

    def _oldest_switch_target(self, chars):
        chars = [char for char in chars if char is not None]
        if not chars:
            return None
        return min(chars, key=lambda char: (char.last_switch_in_time, char.index))

    def _unbuffed_support_target(self, candidates, allow_healer=True):
        role_order = ('is_healer', 'is_sub_dps') if allow_healer else ('is_sub_dps',)
        for role in role_order:
            target = self._oldest_switch_target([
                char for char in candidates
                if getattr(char, role) and char.buff_time > 0 and not char.has_buff()
            ])
            if target:
                return target
        return None

    def _switch_rule_3_target(self, candidates, allow_healer=True):
        unbuffed_support = self._unbuffed_support_target(candidates, allow_healer)
        if unbuffed_support:
            return unbuffed_support

        main_dps = [char for char in candidates if char.is_main_dps]
        if main_dps:
            return self._oldest_switch_target(main_dps)

        return self._oldest_switch_target(candidates)

    def _target_has_switch_cd(self, char):
        return char.time_elapsed_accounting_for_freeze(char.last_switch_time) <= 1

    def _log_switch_candidate(self, char, priority):
        buff_active = char.has_buff()
        buff_remaining = self._buff_remaining(char) if buff_active else 0
        switch_cd = char.last_switch_time >= 0 and self._target_has_switch_cd(char)
        logger.debug(
            f'switch selection candidate={char} index={char.index} role={char.char_type} '
            f'priority={priority} buff_active={buff_active} buff_remaining={buff_remaining:.2f} '
            f'buff_time={char.buff_time} last_buff_time={char.last_buff_time:.3f} '
            f'switch_cd={switch_cd} last_switch_time={char.last_switch_time:.3f}')

    def _log_switch_choice(self, current_char, target, has_intro, reason):
        logger.info(
            f'switch selection result current={current_char}({current_char.char_type}) '
            f'target={target}({target.char_type}) has_intro={has_intro} reason={reason}')
        return target

    def _buff_remaining(self, char):
        if char.buff_time <= 0 or not char.has_buff():
            return 0
        return max(0, char.buff_time - char.time_elapsed_accounting_for_freeze(char.last_buff_time))

    def _lowest_buff_remaining_target(self, candidates):
        buffers = [char for char in candidates if not char.is_main_dps and char.buff_time > 0]
        if not buffers:
            return None
        return min(buffers, key=lambda char: (self._buff_remaining(char), char.last_switch_in_time, char.index))

    def _unbuffed_non_main_target(self, current_char, candidates):
        if current_char.is_main_dps or current_char.buff_time <= 0:
            return None
        unbuffed_non_main = [
            char for char in candidates
            if not char.is_main_dps and char.buff_time > 0
               and not char.has_buff()
        ]
        return self._oldest_switch_target(unbuffed_non_main)

    def _choose_intro_switch_target(self, candidates):
        unbuffed_support = self._unbuffed_support_target(candidates)
        if unbuffed_support:
            return unbuffed_support

        role_order = ('is_main_dps', 'is_sub_dps', 'is_healer')
        for char_type in role_order:
            target = self._oldest_switch_target([char for char in candidates if getattr(char, char_type)])
            if target:
                return target
        return None

    def _choose_switch_target_by_buff_time(self, current_char, candidates):
        if not candidates:
            return current_char

        if current_char.is_main_dps:
            lowest_buff_remaining = self._lowest_buff_remaining_target(candidates)
            if lowest_buff_remaining:
                return lowest_buff_remaining

        if self._support_chain_limit_reached(current_char):
            main_dps = [char for char in candidates if char.is_main_dps]
            if main_dps:
                return self._oldest_switch_target(main_dps)

        unbuffed_non_main = self._unbuffed_non_main_target(current_char, candidates)
        if unbuffed_non_main:
            return unbuffed_non_main

        if current_char.is_sub_dps or current_char.is_healer:
            main_dps = [char for char in candidates if char.is_main_dps]
            if main_dps:
                return self._oldest_switch_target(main_dps)

        return self._switch_rule_3_target(candidates)

    def _support_chain_limit_reached(self, current_char):
        """True when a support was itself reached by a support-to-support switch without intro.

        Supports only count as buffed after leaving with full concerto. When they keep
        leaving early, unbuffed supports would hand the field to each other and the
        main DPS never gets a turn, so allow one such hand-off and then return.
        """
        return (not current_char.is_main_dps
                and getattr(self, 'support_chain_without_intro', 0) >= MAX_SUPPORT_CHAIN_WITHOUT_INTRO)

    def _record_switch_chain(self, current_char, switch_to, has_intro):
        if has_intro or current_char.is_main_dps or switch_to.is_main_dps:
            self.support_chain_without_intro = 0
        else:
            self.support_chain_without_intro = getattr(self, 'support_chain_without_intro', 0) + 1

    def _choose_switch_target(self, current_char, has_intro, target_low_con=False):
        candidates = [
            char for char in self.chars
            if char is not None and char != current_char
        ]
        if self.owns_revive_item_config and candidates:
            can_revive = self.can_try_revive_item()
            candidates = [
                char for char in candidates
                if not self.is_slot_known_dead(char.index) or can_revive
            ]
        if not candidates:
            return current_char

        prioritized_candidates = []
        locked_healers = []
        for char in candidates:
            switch_priority = char.get_switch_priority(current_char=current_char, has_intro=has_intro,
                                                       target_low_con=target_low_con)
            if char.healer_full_con_switch_locked():
                if switch_priority > SwitchPriority.NO:
                    locked_healers.append(char)
                switch_priority = SwitchPriority.NO
            self._log_switch_candidate(char, switch_priority)
            if switch_priority > SwitchPriority.NO:
                prioritized_candidates.append((switch_priority, char))

        failed = getattr(self, '_unconfirmed_switch', None)
        if failed is not None and failed[0] == current_char.index:
            alternatives = [(priority, char) for priority, char in prioritized_candidates
                            if char.index != failed[1]]
            if alternatives:
                prioritized_candidates = alternatives

        if not prioritized_candidates:
            if locked_healers and (not current_char.is_healer or has_intro):
                target = min(locked_healers, key=lambda char: (
                    char.HEALER_FULL_CON_SWITCH_LOCKOUT
                    - char.time_elapsed_accounting_for_freeze(char.last_full_con_switch_time),
                    char.last_switch_in_time, char.index))
                return self._log_switch_choice(current_char, target, has_intro, 'healer_lockout_fallback')
            return self._log_switch_choice(
                current_char, current_char, has_intro, 'no_candidate_above_no_priority')

        highest_priority = max(priority for priority, _ in prioritized_candidates)
        candidates = [char for priority, char in prioritized_candidates if priority == highest_priority]

        if has_intro:
            if highest_priority >= SwitchPriority.MUST:
                target = self._oldest_switch_target(candidates) or current_char
                return self._log_switch_choice(
                    current_char, target, has_intro, f'priority_{highest_priority}')
            target = self._choose_intro_switch_target(candidates) or current_char
            if target != current_char and not target.is_main_dps and not target.has_buff():
                reason = f'intro_unbuffed_{target.char_type.value.lower()}'
            else:
                reason = 'intro_role_order_main_sub_healer'
            return self._log_switch_choice(current_char, target, has_intro, reason)

        candidates_without_switch_cd = [char for char in candidates if not self._target_has_switch_cd(char)]
        if candidates_without_switch_cd:
            candidates = candidates_without_switch_cd

        chain_limited = self._support_chain_limit_reached(current_char)
        target = self._choose_switch_target_by_buff_time(current_char, candidates)
        if chain_limited and target.is_main_dps:
            reason = 'support_chain_limit_return_to_main_dps'
        elif target != current_char and not target.is_main_dps and not target.has_buff():
            reason = f'unbuffed_{target.char_type.value.lower()}'
        elif current_char.is_main_dps and not target.is_main_dps:
            reason = 'lowest_support_buff_remaining'
        elif not current_char.is_main_dps and target.is_main_dps:
            reason = 'support_buffs_active_return_to_main_dps'
        else:
            reason = 'fallback_role_order'
        return self._log_switch_choice(current_char, target, has_intro, reason)

    def _apply_intro_flags(self, current_char, switch_to, has_intro):
        switch_to.has_intro = has_intro
        switch_to.has_sub_dps_intro = has_intro and current_char.is_sub_dps

    def perform_current_char(self):
        if self.use_revive_item_enabled() and self.try_revive_dead_chars():
            self.next_frame()
        current = self.get_current_char()
        slot = self._combat_team_slot()
        if self._builtin_rotation_pending:
            frame = self.next_frame()
            if frame is not None and slot is not None and slot == self._combat_team_slot():
                retain_intro = current is not None and current.index == slot
                apply_team_char_classes(self, self.chars, builtin_only=True)
                for char in self.chars:
                    if char is not None:
                        char.is_current_char = char.index == slot
                        if not (retain_intro and char.is_current_char):
                            char.has_intro = char.has_sub_dps_intro = False
                self._builtin_rotation_pending = False
            return
        if slot is None or current is None or slot != current.index:
            # A manual switch or a missing number during a transition can leave the
            # cached character behind. Skip input until the HUD agrees on the slot.
            self.next_frame()
            if slot is not None and slot == self._combat_team_slot():
                self._workshop_no_switch_turns = 0
                self.load_chars()
            return
        workshop = not self._use_builtin_rotation and any(
            getattr(char, '_workshop_rotation', False) for char in self.chars)
        if workshop:
            now = time.monotonic()
            self._workshop_watch = (slot, slot, now, now + WORKSHOP_STALL_SAMPLE_INTERVAL)
            self._workshop_no_enemy_since = None
            self._workshop_hud_lost_since = None
        try:
            with self._rotation_pacing.active():
                current.perform()
        except WorkshopCombatEnded as exc:
            self._workshop_watch = None
            self._workshop_no_enemy_since = None
            self._workshop_hud_lost_since = None
            self.in_liberation = False
            self.skip_combat_check = False
            self.mouse_up()
            self.send_key_up(self.get_resonance_key())
            self.send_key_up(self.get_liberation_key())
            # 退出前做一次短重锁复核，避免敌人刚好绕到镜头后方或计时挑战转波次导致误脱战
            if self.in_team()[0] and (
                    self.has_target(allow_bear_fix=False) or self.check_health_bar()
                    or self.target_enemy(wait=True, time_out=1.2)
                    or self._has_active_timed_challenge(force=True) is not None):
                logger.info(f'Workshop combat watchdog ({exc}): enemy re-locked or timed challenge active, continuing combat')
                return
            logger.info(f'Workshop rotation stopped: {exc}')
            self.reset_to_false(reason=str(exc) or 'workshop combat ended')
            raise NotInCombatException(str(exc) or 'workshop combat ended')
        except WorkshopRotationStalled:
            self.fall_back_to_builtin_rotation('field time exceeded without a confirmed switch')
        except RotationHandoffFailed as exc:
            if workshop:
                self.fall_back_to_builtin_rotation(str(exc) or 'workshop handoff unconfirmed')
            else:
                self.next_frame()
        else:
            if workshop and not self._use_builtin_rotation:
                confirmed_slot = self._combat_team_slot()
                no_handoff = confirmed_slot == slot and self._workshop_watch[2] == now
                self._workshop_no_switch_turns = self._workshop_no_switch_turns + 1 if no_handoff else 0
                if self._workshop_no_switch_turns >= 2:
                    self.fall_back_to_builtin_rotation('two workshop turns ended without switching')
        finally:
            self._workshop_watch = None
            self._workshop_no_enemy_since = None
            self._workshop_hud_lost_since = None

    def _check_workshop_combat_alive(self, slot, now):
        """工坊长宏期间（通常 skip_combat_check=True）周期性监测战斗是否已结束。"""
        if slot is None:
            self._workshop_no_enemy_since = None
            if self.in_liberation or self.find_revive_item_popup():
                self._workshop_hud_lost_since = None
                return
            if self._workshop_hud_lost_since is None:
                self._workshop_hud_lost_since = now
            elif now - self._workshop_hud_lost_since >= WORKSHOP_HUD_LOST_TIMEOUT:
                elapsed = now - self._workshop_hud_lost_since
                raise WorkshopCombatEnded(f'HUD hidden for {elapsed:.1f}s during workshop rotation')
            return

        self._workshop_hud_lost_since = None
        if now < self._abyss_force_combat_until:
            self._workshop_no_enemy_since = None
            return
        if self.has_target(allow_bear_fix=False) or self.check_health_bar():
            self._workshop_no_enemy_since = None
            return
        if self._workshop_no_enemy_since is None:
            self._workshop_no_enemy_since = now
            return
        elapsed = now - self._workshop_no_enemy_since
        if elapsed >= 1.0:
            # 仅在连续 1s 无锁定/无血条时才读顶部倒计时（深塔/全息转波次保护，平时零 OCR 开销）
            remaining = self.get_abyss_remaining_time()
            if remaining is not None and remaining > 0:
                self._workshop_no_enemy_since = None
                return
        if elapsed >= WORKSHOP_NO_ENEMY_TIMEOUT:
            raise WorkshopCombatEnded(f'no enemy detected for {elapsed:.1f}s during workshop rotation')

    def next_frame(self):
        frame = super().next_frame()
        if frame is not None and self._workshop_watch is not None and not self._in_workshop_watch_check:
            stable_slot, previous_slot, switched_at, sample_after = self._workshop_watch
            now = time.monotonic()
            if now >= sample_after:
                self._in_workshop_watch_check = True
                try:
                    slot = self._combat_team_slot()
                    if slot is not None and slot == previous_slot and slot != stable_slot:
                        stable_slot, switched_at = slot, now
                    if now - switched_at >= WORKSHOP_FIELD_TIMEOUT:
                        raise WorkshopRotationStalled
                    self._workshop_watch = (stable_slot, slot, switched_at, now + WORKSHOP_STALL_SAMPLE_INTERVAL)
                    self._check_workshop_combat_alive(slot, now)
                finally:
                    self._in_workshop_watch_check = False
        return frame

    def fall_back_to_builtin_rotation(self, reason):
        logger.warning(f'Workshop rotation ended early ({reason}). Using built-in rotation for this battle.')
        self._workshop_watch = None
        self._use_builtin_rotation = True
        self._builtin_rotation_pending = True
        self._workshop_no_switch_turns = 0
        self.in_liberation = False
        self.skip_combat_check = False
        self.mouse_up()
        self.send_key_up(self.get_resonance_key())
        self.send_key_up(self.get_liberation_key())

    def abort_rotation(self, reason=''):
        raise RotationHandoffFailed(reason)

    def is_retrying_switch(self, char):
        failed = self._unconfirmed_switch
        return failed is not None and failed[0] == char.index

    def _combat_team_slot(self):
        visible, slot, count = self.in_team()
        if visible and count == len(self.chars) and 0 <= slot < count:
            return slot
        return None

    def request_rotation_switch(self, source, target, time_out, down_time=0.04):
        """Send a direct switch for a team rotation and wait for a stable arrival."""
        arrived, _ = self.try_rotation_switch(source, target, time_out, down_time)
        return arrived

    def try_rotation_switch(self, source, target, time_out, down_time=0.04):
        """Return both stable arrival and whether a switch key was sent."""
        if (source is None or target is None
                or safe_get(self.chars, source.index) is not source
                or safe_get(self.chars, target.index) is not target):
            return False, False
        if (self.owns_revive_item_config and target is not source
                and self.is_slot_known_dead(target.index) and not self.can_try_revive_item()):
            return False, False
        deadline = time.monotonic() + time_out
        next_attempt = time.monotonic()
        attempts = 0
        sent = False
        toast_checked = False
        previous_slot = None
        mornye_handoff = getattr(source, 'char_name', None) == 'char_moning'
        while time.monotonic() < deadline:
            slot = self._combat_team_slot()
            if sent and slot is None and self.use_revive_item_enabled():
                if confirm := self.find_revive_item_popup():
                    if self.confirm_revive_item_popup(confirm, target_slot=target.index):
                        attempts = 0
                        next_attempt = time.monotonic()
                        deadline = max(deadline, time.monotonic() + max(time_out, 2.0))
                        previous_slot = None
                        toast_checked = False
                        if self._workshop_watch is not None:
                            now = time.monotonic()
                            self._workshop_watch = (
                                self._workshop_watch[0], self._workshop_watch[1],
                                now, now + WORKSHOP_STALL_SAMPLE_INTERVAL,
                            )
                        continue
                    return False, sent
            if slot == previous_slot:
                if slot == target.index:
                    self._known_dead_slots.discard(target.index)
                    if sent and self._workshop_watch is not None:
                        now = time.monotonic()
                        self._workshop_watch = (slot, slot, now, now + WORKSHOP_STALL_SAMPLE_INTERVAL)
                    return target is source or sent, sent
                if (sent and not toast_checked and attempts >= 1 and slot == source.index
                        and time.monotonic() >= next_attempt - 0.05
                        and self.owns_revive_item_config and self.is_slot_known_dead(target.index)):
                    toast_checked = True
                    if self._check_revive_toast_cooldown() in ('cooldown', 'unavailable'):
                        self._known_dead_slots.add(target.index)
                        return False, sent
                if slot == source.index and attempts < 3 and time.monotonic() >= next_attempt:
                    attempts += 1
                    sent = self.send_key(target.index + 1, down_time=down_time) or sent
                    next_attempt = time.monotonic() + switch_retry_interval()
                    if mornye_handoff and attempts == 2:
                        # Keep one retry after aerial recovery even when the air indicator is hidden.
                        next_attempt = max(next_attempt, deadline - 1.5)
            previous_slot = slot
            self.next_frame()
        return False, sent

    def switch_next_char(self, current_char, post_action=None, free_intro=False, target_low_con=False):
        """切换到下一个最优角色。

        Args:
            current_char (BaseChar): 当前角色对象。
            post_action (callable, optional): 切换后执行的动作 (回调函数)。默认为 None。
            free_intro (bool, optional): 是否强制认为拥有入场技 (通常在协奏值满时)。默认为 False。
            target_low_con (bool, optional): 是否优先切换到协奏值较低的角色。默认为 False。
        """
        active_char = self.get_current_char()
        if active_char is not None and active_char is not current_char:
            logger.debug(f'Skip stale switch from {current_char}: {active_char} is already active')
            return
        has_intro = free_intro
        current_con = 0
        self.update_lib_portrait_icon()
        if not has_intro:
            current_con = current_char.get_current_con()
            if current_con > 0.8 and current_con != 1:
                logger.info(f'switch_next_char current_con {current_con:.2f} almost full, sleep and check again')
                self.sleep(0.05)
                self.next_frame()
                current_con = current_char.get_current_con()
            if current_con == 1:
                has_intro = True

        switch_to = self._choose_switch_target(current_char, has_intro, target_low_con=target_low_con)
        if not switch_to or switch_to == current_char:
            logger.warning(f"{current_char} can't find next char to switch to, performing too fast add a normal attack")
            current_char.continues_normal_attack(0.2)
            return
        logger.info(
            f'switch_next_char {current_char}({current_char.char_type}) -> {switch_to}({switch_to.char_type}) '
            f'has_intro {has_intro} current_con {current_con}')
        # if self.debug:
        #     self.screenshot(f'switch_next_char_{current_con}')
        from src.char.ShoreKeeper import ShoreKeeper
        start = time.monotonic()
        deadline = start + self.switch_char_time_out
        mornye_handoff = current_char.char_name == 'char_moning'
        next_attempt = start
        attempts = 0
        toast_checked = False
        previous_slot = None
        while True:
            current_index = self._combat_team_slot()
            if attempts and current_index is None and self.use_revive_item_enabled():
                if confirm := self.find_revive_item_popup():
                    if self.confirm_revive_item_popup(confirm, target_slot=switch_to.index):
                        attempts = 0
                        next_attempt = time.monotonic()
                        deadline = time.monotonic() + self.switch_char_time_out
                        previous_slot = None
                        toast_checked = False
                        continue
                    self.abort_rotation('revive item failed')
            confirmed_slot = current_index if current_index == previous_slot else None
            previous_slot = current_index
            now = time.monotonic()
            if attempts and confirmed_slot == switch_to.index:
                self._known_dead_slots.discard(switch_to.index)
                self._unconfirmed_switch = None
                self.in_liberation = False
                self._apply_intro_flags(current_char, switch_to, has_intro)
                if not has_intro:
                    current_char.f_break(check_f_on_switch=True)
                current_char.switch_out(con_full=has_intro)
                switch_to.is_current_char = True
                switch_to.last_switch_in_time = time.time()
                self._record_switch_chain(current_char, switch_to, has_intro)
                if has_intro:
                    current_time = time.time()
                    self.add_freeze_duration(current_time, switch_to.intro_motion_freeze_duration, -100)
                    current_char.last_outro_time = current_time
                break
            if now >= deadline:
                if self._in_combat and self.in_combat():
                    if attempts and confirmed_slot == current_char.index:
                        self._unconfirmed_switch = (current_char.index, switch_to.index)
                    logger.warning(f'Switch unconfirmed after {attempts} attempts, retrying rotation: '
                                   f'{current_char} -> {switch_to}')
                    self.abort_rotation()
                self.raise_not_in_combat(f'switch not confirmed after {attempts} attempts: {current_char} -> {switch_to}')
            # An intro can hide the HUD. Wait for a visible current role before sending another key.
            if confirmed_slot == current_char.index:
                if (attempts >= 1 and not toast_checked and now >= next_attempt
                        and self.owns_revive_item_config and self.is_slot_known_dead(switch_to.index)):
                    toast_checked = True
                    if self._check_revive_toast_cooldown() in ('cooldown', 'unavailable'):
                        self._known_dead_slots.add(switch_to.index)
                        logger.info(f'Skip switching to fallen {switch_to}: revive item on cooldown/unavailable')
                        self.abort_rotation('revive item on cooldown')
                if not (isinstance(switch_to, ShoreKeeper) and has_intro):
                    wait_before = self._retarget_wait_total
                    self.check_combat()
                    wait_delta = self._retarget_wait_total - wait_before
                    if wait_delta > 0:
                        deadline += wait_delta
                        now = time.monotonic()
                if attempts == 0:
                    self.update_lib_portrait_icon()
                    if not has_intro and current_char.is_con_full():
                        has_intro = True
                        switch_to = self._choose_switch_target(current_char, has_intro, target_low_con=target_low_con)
                        if not switch_to or switch_to == current_char:
                            current_char.continues_normal_attack(0.2)
                            return
                if attempts < 3 and now >= next_attempt and not switch_to.wait_switch():
                    if attempts == 0 and has_intro:
                        current_char.f_break(check_f_on_switch=True)
                    if self.send_key(switch_to.index + 1):
                        attempts += 1
                    next_attempt = time.monotonic() + switch_retry_interval()
                    if mornye_handoff and attempts == 2:
                        # The aerial attack can still be recovering after the first two taps.
                        next_attempt = max(next_attempt, deadline - 1.5)
            self.next_frame()

        if post_action:
            logger.debug(f'post_action {post_action}')
            post_action(switch_to, has_intro)
        logger.info(f'switch_next_char end {time.monotonic() - start:.3f}s')

    def find_mouse_forte(self):
        return self.find_one('mouse_forte', horizontal_variance=0.025, vertical_variance=0.015, threshold=0.6,
                             frame_processor=binarize_for_matching)

    def find_e_forte(self):
        return self.find_one('e_forte', horizontal_variance=0.025, threshold=0.6,
                             frame_processor=lambda img: binarize_for_matching(img, 220))

    def get_liberation_key(self):
        """获取共鸣解放技能的按键。

        Returns:
            str: 共鸣解放技能的按键字符串。
        """
        return self.key_config['Liberation Key']

    def get_echo_key(self):
        """获取声骸技能的按键。

        Returns:
            str: 声骸技能的按键字符串。
        """
        return self.key_config['Echo Key']

    def get_resonance_key(self):
        """获取共鸣技能的按键。

        Returns:
            str: 共鸣技能的按键字符串。
        """
        return self.key_config['Resonance Key']

    def has_resonance_cd(self):
        """检查共鸣技能是否在冷却中。

        Returns:
            bool: 如果在冷却中则返回 True, 否则 False。
        """
        return self.has_cd('resonance')

    def has_cd(self, box_name, char_index=None):
        """检查指定UI区域是否处于冷却状态 (通过检测特定颜色的点和数字)。

        Args:
            box_name (str): UI区域的名称 (例如 'resonance', 'echo', 'liberation')。

        Returns:
            bool: 如果在冷却中则返回 True, 否则 False。
        """
        return self.get_cd(box_name, char_index) > 0.2

    def get_current_char(self, raise_exception=False) -> BaseChar:
        """获取当前操作的角色对象。

        Args:
            raise_exception (bool, optional): 如果找不到当前角色是否抛出异常。默认为 True。

        Returns:
            BaseChar: 当前角色对象 (`BaseChar`) 或 None。
        """
        for char in self.chars:
            if char and char.is_current_char:
                return char
        if raise_exception and not self.in_team()[0]:
            self.raise_not_in_combat('can find current char!!')
        # self.load_chars()
        return None

    def combat_end(self):
        """战斗结束时调用的清理方法。"""
        current_char = self.get_current_char(raise_exception=False)
        if current_char:
            current_char.on_combat_end(self.chars)
        for char in self.chars:
            if char:
                char.reset_state()
        self._workshop_no_switch_turns = 0
        self._builtin_rotation_pending = False
        self._use_builtin_rotation = False
        self._unconfirmed_switch = None

    def switch_healer(self):
        if self.switch_healer_enabled():
            current_char = self.get_current_char()
            has_healer = any(
                char and char.is_healer
                and char.get_switch_priority(current_char=current_char, has_intro=False)
                > SwitchPriority.NO
                for char in self.chars
            )
            if current_char and not current_char.is_healer and has_healer:
                current_char.switch_other_char(allow_auto_combat=True)

    def switch_healer_enabled(self):
        config_task = self
        if not self.owns_switch_healer_config:
            from src.task.AutoCombatTask import AutoCombatTask
            config_task = self.get_task_by_class(AutoCombatTask)
        return bool(config_task and config_task.config.get('Switch to Healer before and after Combat'))

    def sleep_check(self):
        """休眠指定时间, 并在休眠前后检查战斗状态。

        Args:
            timeout (float): 休眠的秒数。
            check_combat (bool, optional): 是否在休眠前检查战斗状态。默认为 True。
        """
        if self.skip_combat_check:
            return
        # self.log_debug(f'sleep_check {self._in_combat}')
        if self._in_combat:
            self.next_frame()
            if not self.in_combat():
                self.raise_not_in_combat('sleep check not in combat')

    def check_combat(self):
        """检查当前是否处于战斗状态, 如果不是则抛出异常。"""
        if self.skip_combat_check:
            return
        if self._in_combat and not self.in_combat():
            # if self.debug:
            #     self.screenshot('not_in_combat_calling_check_combat')
            self.raise_not_in_combat('combat check not in combat')

    def set_key(self, key, box):
        current_key = self.key_config.get(key)
        # If the user explicitly configured mouse4, mouse5 or xbutton, never override it
        if current_key and current_key.lower() in ['mouse4', 'mouse5', 'xbutton1', 'xbutton2']:
            return
        best = self.find_best_match_in_box(box, ['t', 'e', 'r', 'q'], threshold=0.7)
        logger.debug(f'set_key best match {key}: {best}')
        if best and best.name != self.key_config[key]:
            self.key_config[key] = best.name
            self.log_info(self.tr('set_key {key} to {name}').format(key=key, name=best.name))

    def has_short_action(self):
        """是否有短动作条"""
        return self.find_one(self.get_target_names()[0], box='target_box_short', threshold=0.6)

    def load_hotkey(self, force=False):
        """加载或自动设置游戏内技能热键。

        Args:
            force (bool, optional): 是否强制重新加载热键。默认为 False。
        """
        if not self.hot_key_verified or force:
            self.hot_key_verified = True
            scale = 1.2
            if not self.has_short_action():
                # self.set_key('Resonance Key', self.get_box_by_name('e').scale(scale))
                self.set_key('Echo Key', self.get_box_by_name('r').scale(scale))
                self.set_key('Liberation Key', self.get_box_by_name('q').scale(scale))
                # self.set_key('Tool Key', self.get_box_by_name('t').scale(scale))

            self.info_set('Liberation Key', self.get_liberation_key())
            # self.info_set('Resonance Key', self.get_resonance_key())
            self.info_set('Echo Key', self.get_echo_key())
            # self.info_set('Tool Key', self.key_config['Tool Key'])
        return self.key_config

    def has_char(self, char_cls):
        for char in self.chars:
            # Imported rotations can define the same character without subclassing its built-in code.
            if isinstance(char, char_cls) or (char and char.name == char_cls.__name__):
                return char

    def load_chars(self):
        """加载队伍中的角色信息。"""
        self.load_hotkey()
        in_team, current_index, count = self.in_team()
        if not in_team:
            return
        previous_char_identity = self._char_identity(self.chars)
        # self.log_info('load chars')
        boxes = [self.get_box_by_name(f'box_char_{index + 1}') for index in range(count)]
        chars = [get_char_by_pos(self, box, index, safe_get(self.chars, index)) for index, box in enumerate(boxes)]
        uncertain = [char.index for char in chars if char.confidence < 0.88]
        weak_portraits = []
        if uncertain and any(char.confidence for char in chars):
            self.next_frame()
            if self.in_team() != (in_team, current_index, count):
                return
            for index in uncertain:
                previous = chars[index]
                observed = get_char_by_pos(self, boxes[index], index, None)
                if observed.confidence < 0.88:
                    weak_portraits.append(index)
                if observed.char_name == previous.char_name or (not previous.confidence and observed.confidence >= 0.88):
                    chars[index] = observed
                else:
                    chars[index] = BaseChar(self, index, char_name='unknown', confidence=0)
        confirmed_recently = (self._team_confirmed_at is not None
                              and time.monotonic() - self._team_confirmed_at < 3)
        reused_portrait = False
        if (self._in_combat or confirmed_recently) and weak_portraits:
            for index in list(weak_portraits):
                cached = safe_get(self.chars, index)
                if (cached is not None and cached.confidence >= 0.6 and cached.char_name != 'unknown'
                        and self.is_slot_known_dead(index)):
                    # 阵亡角色头像灰度化导致模板置信度下降, 保留已知角色对象以免丢失配队与轮切
                    chars[index] = cached
                    weak_portraits.remove(index)
                    reused_portrait = True
        if (self._in_combat or confirmed_recently) and count == len(self.chars) == 3 and len(weak_portraits) == 1:
            index, = weak_portraits
            cached = self.chars[index]
            cache_confidence = 0.88 if confirmed_recently else 0.92
            if (cached is not None and cached.confidence >= cache_confidence
                    and all(old is not None and new.confidence >= 0.88 and new.char_name == old.char_name
                            for old, new in zip(self.chars, chars) if new.index != index)):
                # An obscured portrait during a switch does not clear the known team code.
                chars[index] = cached
                reused_portrait = True
        names = [char.char_name for char in chars if char.confidence]
        self.chars = [
            BaseChar(self, char.index, char_name='unknown', confidence=0)
            if names.count(char.char_name) > 1 else char
            for char in chars
        ]
        if not reused_portrait and count == 3:
            self._team_confirmed_at = (time.monotonic()
                                       if all(char.confidence >= 0.88 for char in self.chars) else None)

        apply_team_char_classes(self, self.chars, builtin_only=self._use_builtin_rotation)

        for char in self.chars:
            if char is not None:
                char.reset_state()
                if char.index == current_index:
                    char.is_current_char = True
                else:
                    char.is_current_char = False
        self.combat_start = time.time()
        self.support_chain_without_intro = 0
        if len(self.chars) >= 2:
            if self._char_identity(self.chars) != previous_char_identity:
                translated_names = []
                for c in self.chars:
                    if c is not None:
                        if hasattr(c, 'ensure_display_form'):
                            c.ensure_display_form()
                        official_name = getattr(c, 'display_name', None) or mismatched_names.get(
                            c.name, c.name
                        )
                        # 单元测试时 self._app 为 None，此时不进行翻译，直接回传原名
                        translated_name = self.tr(official_name) if self._app is not None else official_name
                        translated_names.append(translated_name)
                self.info_set('Chars', ', '.join(translated_names))
                for c in self.chars:
                    self.log_info(self.tr('loaded chars success {c} {confidence}').format(c=c, confidence=c.confidence))
            return True

    @staticmethod
    def _char_identity(chars):
        return tuple((char.char_name, char.name) if char is not None else None for char in chars)

    @staticmethod
    def should_update(the_char, old_char):
        """判断是否应该更新角色对象 (例如, 识别到新角色或角色类型变化)。

        Args:
            the_char (BaseChar): 新的角色对象。
            old_char (BaseChar): 旧的角色对象。

        Returns:
            bool: 如果需要更新则返回 True, 否则 False。
        """
        return (type(the_char) is BaseChar and old_char is None) or (
                type(the_char) is not BaseChar and old_char != the_char)

    def box_resonance(self):
        """获取共鸣技能冷却UI区域的盒子对象。

        Returns:
            Box: 盒子对象。
        """
        return self.get_box_by_name('box_resonance_cd')

    def get_resonance_cd_percentage(self):
        """获取共鸣技能冷却UI区域白色像素百分比。

        Returns:
            float: 白色像素百分比。
        """
        return self.calculate_color_percentage(white_color, self.get_box_by_name('box_resonance_cd'))

    def get_resonance_percentage(self):
        """获取共鸣技能UI区域可用状态的白色像素百分比。

        Returns:
            float: 白色像素百分比。
        """
        return self.calculate_color_percentage(white_color, self.get_box_by_name('box_resonance'))

    def is_con_full(self):
        """检查当前角色的协奏值是否已满。

        Returns:
            bool: 如果协奏值已满则返回 True, 否则 False。
        """
        return self.get_current_con() == 1

    def _ensure_ring_index(self):
        """确保当前角色协奏值环的颜色索引已识别。

        Returns:
            int: 协奏值环的颜色索引。
        """
        if self.get_current_char().ring_index < 0:
            box = self.get_con_box()

            best_index = 0
            best_percentage = 0
            for i in range(len(con_colors)):
                percent = self.calculate_color_percentage(con_colors[i], box)
                if percent > best_percentage:
                    best_percentage = percent
                    best_index = i
            self.get_current_char().ring_index = best_index
            self.log_debug(
                f'_ensure_ring_index {self.get_current_char()} to {self.get_current_char().ring_index} {con_templates[best_index]}')
        return self.get_current_char().ring_index

    def get_con_box(self):
        """获取协奏值能量环的UI区域盒子对象。

        Returns:
            Box: 盒子对象。
        """
        return self.box_of_screen_scaled(3840, 2160, 1431, 1942, 1557, 2068, name='con_full',
                                         hcenter=True)

    def get_current_con(self):
        """获取当前角色的协奏值百分比。

        The concerto bar is a coloured arc on a grey track. It does not fill as a
        single clockwise sweep, so the value is the share of the ring's angle
        covered by element-coloured pixels. This needs no per-resolution
        calibration and counts short arcs that a minimum-area filter would drop.

        Returns:
            float: 协奏值百分比 (0.0 到 1.0)。只有整圈都被覆盖时才返回 1。
        """
        box = self.get_con_box()
        target_index = self._ensure_ring_index()
        percent = self.measure_con_arc(box.crop_frame(self.frame), target_index)
        box.confidence = percent
        self.draw_boxes(f'is_con_full_{self}', box)
        return percent

    def measure_con_arc(self, image, ring_index):
        """Return the fraction (0..1) of the concerto ring covered by its element colour.

        Args:
            image (numpy.ndarray): BGR crop of the con box (``get_con_box``).
            ring_index (int): Index into ``con_colors`` / ``Elements``.
        """
        if image is None or image.size == 0 or ring_index < 0:
            return 0
        h, w = image.shape[:2]
        center_y, center_x = (h - 1) / 2, (w - 1) / 2
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        yy, xx = np.mgrid[0:h, 0:w]
        distance = np.hypot(yy - center_y, xx - center_x)
        band = (distance >= h * CON_RING_INNER_RATIO) & (distance <= h * CON_RING_OUTER_RATIO + 1)
        hue_diff = np.abs(hsv[..., 0].astype(np.int16) - con_hues[ring_index])
        hue_diff = np.minimum(hue_diff, 180 - hue_diff)
        mask = (band & (hue_diff <= CON_HUE_TOLERANCE) & (hsv[..., 1] >= CON_MIN_SATURATION)
                & (hsv[..., 2] >= CON_MIN_VALUE))
        angles = (np.degrees(np.arctan2(xx - center_x, center_y - yy)) + 360) % 360
        bin_size = 360 / CON_ANGLE_BINS
        counts = np.bincount((angles[mask] / bin_size).astype(int) % CON_ANGLE_BINS,
                             minlength=CON_ANGLE_BINS)
        covered = counts >= CON_MIN_PIXELS_PER_BIN
        if covered.all():
            return 1
        if not covered.any():
            return 0
        # Bridge single-bin gaps left by the white tick marks crossing the ring.
        bridged = covered.copy()
        for i in range(CON_ANGLE_BINS):
            if not covered[i] and covered[i - 1] and covered[(i + 1) % CON_ANGLE_BINS]:
                bridged[i] = True
        if bridged.all():
            return 1
        return min(float(bridged.sum()) / CON_ANGLE_BINS, 0.99)

    def update_lib_portrait_icon(self):
        # self.ensure_con_lib_boxes()
        for i in range(len(self.chars)):
            char_index = i + 1
            char = self.chars[i]
            if not char.is_current_char and char.ring_index >= 0 and not char._liberation_available:
                box = self.get_box_by_name("lib_mark_char_{}".format(char_index))
                match = self.find_one(lib_ready_templates[char.ring_index], box=box, threshold=0.8)
                if match:
                    char._liberation_available = True
                    self.log_debug('checking liberation_available by template {} {}'.format(char, match))
                    # self.screenshot('liberation_available_{}_{}_{}'.format(char, match.name, match.confidence))


white_color = {  # 用于检测UI元素可用状态的白色颜色范围。
    'r': (253, 255),  # Red range
    'g': (253, 255),  # Green range
    'b': (253, 255)  # Blue range
}

con_colors = [  # 不同角色属性的协奏值能量环的颜色范围列表。
    {
        'r': (205, 235),
        'g': (190, 222),  # for yellow spectro
        'b': (90, 130)
    },
    {
        'r': (150, 190),  # Red range
        'g': (95, 140),  # Green range for purple electric
        'b': (210, 249)  # Blue range
    },
    {
        'r': (200, 230),  # Red range
        'g': (100, 130),  # Green range    for red fire
        'b': (75, 105)  # Blue range
    },
    {
        'r': (60, 95),  # Red range
        'g': (150, 180),  # Green range    for blue ice
        'b': (210, 245)  # Blue range
    },
    {
        'r': (70, 110),  # Red range
        'g': (215, 250),  # Green range    for green wind
        'b': (155, 190)  # Blue range
    },
    {
        'r': (190, 220),  # Red range
        'g': (65, 105),  # Green range    for havoc
        'b': (145, 175)  # Blue range
    }
]

def _con_color_hue(color_range):
    center = np.uint8([[[sum(color_range['b']) // 2, sum(color_range['g']) // 2, sum(color_range['r']) // 2]]])
    return int(cv2.cvtColor(center, cv2.COLOR_BGR2HSV)[0, 0, 0])


con_hues = [_con_color_hue(color_range) for color_range in con_colors]  # OpenCV hue (0-179) per element
MAX_SUPPORT_CHAIN_WITHOUT_INTRO = 1  # support-to-support switches without intro before returning to main DPS
CON_RING_INNER_RATIO = 0.35119  # ring band radius as a fraction of the con box height
CON_RING_OUTER_RATIO = 0.42261
CON_ANGLE_BINS = 72  # 5 degrees per bin
CON_HUE_TOLERANCE = 8
CON_MIN_SATURATION = 100  # filled arc ~130-160; the empty grey track is ~40-65
CON_MIN_VALUE = 170  # filled arc ~215-235; the empty track is ~120-170
CON_MIN_PIXELS_PER_BIN = 3

con_templates = [  # 协奏值能量环的模板名称列表 (对应 `con_colors`)。
    'con_spectro',
    'con_electric',
    'con_fire',
    'con_ice',
    'con_wind',
    'con_havoc',
]

lib_ready_templates = [  # 头像右边大招可用对号
    'lib_ready_spectro',  # 3
    'lib_ready_electric',  # 3
    'lib_ready_fire',  # 2
    'lib_ready_ice',  # 2
    'lib_ready_wind',  # 1
    'lib_ready_havoc',  # 3
]

con_full_templates = [  # 头像右边表示当前角色 协奏满
    'con_full_spectro',  # 3
    'con_full_electric',  # 3
    'con_full_fire',  # 2
    'con_full_ice',  # 2
    'con_full_wind',  # 1
    'con_full_havoc',  # 3
]


def convert_cd(text):
    """
    Strips a string to only keep the first part that matches the regex pattern.
    Args:
      text: The input string.
      pattern: The regex pattern to match.
    Returns:
      The first matching substring, or None if no match is found.
    """
    try:
        return float(text.name)
    except ValueError:
        match = re.search(cd_regex, text.name)
        if match:
            return float(match.group(0))
        else:
            return 1
