import math
import re
import time

import cv2
import numpy as np

from ok import Box, Logger, TaskDisabledException
from src.task.BaseCombatTask import BaseCombatTask, CharDeadException, CharRevivedException
from src.task.BaseWWTask import calculate_angle_clockwise
from src.task.WWOneTimeTask import WWOneTimeTask
from src.task.task_icons import task_icon

logger = Logger.get_logger(__name__)

# 自定义怪物选项名
CUSTOM_MATERIAL_OPTION = '自定义怪物'
DEFAULT_MATERIAL_OPTION = '隧花声核（拉海洛/隧群）'

# 常见大世界突破/技能材料 -> F2「敌迹探寻」实测可用怪种列表
MATERIAL_MONSTER_PRESETS = {
    '隧花声核（拉海洛/隧群）': ['莳植熊蜂', '矿岩熊蜂', '探隧重机'],
    '聚方声核（轰鸣/静默种）': ['巡哨机傀', '湮灭棱镜', '衍射棱镜', '冷凝棱镜', '热熔棱镜', '气动棱镜'],
    '潮蚀帆核（黎那汐塔黑潮）': ['暗夜骑士', '幻昼骑士', '巡游骑士'],
    '呓语声核（呓语种）': ['振铎乐师', '奏谕乐师', '梦魇·振铎乐师'],
    '啸叫声核（啸叫种）': ['紫羽鹭', '嚣风戏猿', '躁乱戏猿'],
    '镣环（流放者）': ['流放者首领', '流放者工匠', '流放者'],
    '面具（残星会）': ['残星·重锤造匠', '残星·枭面造匠', '残星·枪肢造匠', '残星·深海造匠'],
}

DEFAULT_CUSTOM_MONSTERS = ', '.join(MATERIAL_MONSTER_PRESETS[DEFAULT_MATERIAL_OPTION])

# 匹配“怪种今日已清剿完毕/未探测到/等待明日刷新”等提示文本
NO_SPAWN_RE = re.compile(
    r'未探测到|暂无可探测|已全部击败|已清剿|清剿完|全部击败|刷新中|等待刷新|重新刷新|'
    r'明日|明天|暂未发现|未发现|暂无目标|暂无可追踪|已达上限|no\s+target|not\s+found',
    re.IGNORECASE,
)
# 右下角“探测”按钮变为倒计时/刷新/已清剿状态时的匹配
EXHAUSTED_BTN_RE = re.compile(
    r'未探测到|暂无可探测|已全部击败|已清剿|清剿完|刷新中|等待刷新|重新刷新|明日|明天|冷却|\d{1,2}:\d{2}',
    re.IGNORECASE,
)
QIANWANG_RE = re.compile(r'^\s*(?:前往|Go)\s*$', re.IGNORECASE)
DETECT_RE = re.compile(r'^\s*(?:探测|探測|Detect)\s*$', re.IGNORECASE)
MAP_PANEL_RE = re.compile(r'前往|导航追踪|導航追蹤|取消追踪|取消追蹤|追踪|追蹤', re.IGNORECASE)
NO_FAST_TRAVEL_RE = re.compile(r'无法快速到达|無法快速到達|暂不可前往|無法前往', re.IGNORECASE)
CANCEL_TRACK_RE = re.compile(r'取消追踪|取消追蹤', re.IGNORECASE)
FAST_TRAVEL_BTN_RE = re.compile(r'^\s*(?:快速旅行|传送|傳送|Fast\s*Travel)\s*$', re.IGNORECASE)

# 左下角实时三维世界坐标水印（例：315,-7123,-236 2026-12-02 16:33:33+8 * UHD）
WORLD_XYZ_RE = re.compile(r'(-?\d{1,6})\s*,\s*(-?\d{1,6})\s*,\s*(-?\d{1,6})')
# 骑乘科考摩托时右下角必然出现的提示文本
MOTORBIKE_HUD_RE = re.compile(r'下车|下車|脱手强袭|脫手強襲|海豚跳|漂移', re.IGNORECASE)


def parse_monster_names(raw: str):
    """解析逗号/顿号/分号/换行分隔的怪物名称列表，去重并保持顺序。"""
    parts = [part.strip() for part in re.split(r'[,，、;；\n]+', str(raw or '').strip()) if part.strip()]
    seen = set()
    ordered = []
    for name in parts:
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def select_best_monster_ocr(results, monster_name: str):
    """从敌迹探寻左侧搜索结果的 OCR 列表中优先匹配精确怪名。"""
    if not results:
        return None
    target = str(monster_name or '').strip()
    if target:
        for item in results:
            if str(getattr(item, 'name', '') or '').strip() == target:
                return item
        for item in results:
            text = str(getattr(item, 'name', '') or '').strip()
            if target in text:
                return item
    return results[0]


def parse_world_xyz(text: str):
    """从左下角水印 OCR 文本中提取实时三维世界坐标 (x, y, z)。"""
    if not text:
        return None
    m = WORLD_XYZ_RE.search(str(text))
    if not m:
        return None
    try:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    except (TypeError, ValueError):
        return None


def xyz_delta(p1, p2):
    """计算两个三维坐标之间的水平位移 dxy 与垂直变化 dz（p2 - p1）。"""
    if p1 is None or p2 is None:
        return None, None
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    dz = p2[2] - p1[2]
    return math.hypot(dx, dy), float(dz)


def is_motorbike_hud_text(text: str) -> bool:
    """根据右下角键位提示 OCR 判断当前是否处于科考摩托骑行态。"""
    return bool(text and MOTORBIKE_HUD_RE.search(str(text)))


def compute_motorbike_steer_pulse(turn_angle: float):
    """根据目标夹角计算科考摩托转向键与点按时长（基于实机实测 ~37°/s 转向速率）。

    控制单次脉冲在 0.10s ~ 0.36s 之间，确保高频重采样小地图朝向、避免高速过冲冲下悬崖。

    Returns:
        tuple[str | None, float]: (steer_key, duration_sec)
    """
    abs_ang = abs(float(turn_angle))
    if abs_ang < 10.0:
        return None, 0.0
    key = 'd' if turn_angle > 0 else 'a'
    dur = max(0.10, min(0.36, abs_ang / 48.0))
    return key, dur


def build_minimap_diamond_template(scale: float):
    """构造与具体怪物图标无关的小地图追踪菱形外框模板（中心头像区域 mask=0）。"""
    half = max(14, int(round(32 * scale)))
    sz = 2 * half + 1
    yy, xx = np.ogrid[:sz, :sz]
    d = (np.abs(xx - half) + np.abs(yy - half)) / scale
    tmpl = np.full((sz, sz), 128, dtype=np.uint8)
    mask = np.zeros((sz, sz), dtype=np.uint8)
    m_in = (d >= 17.0) & (d < 20.5)
    m_w = (d >= 20.5) & (d <= 26.5)
    m_out = (d > 26.5) & (d <= 30.0)
    tmpl[m_in] = 30
    tmpl[m_w] = 225
    tmpl[m_out] = 30
    mask[m_in | m_w | m_out] = 255
    return tmpl, mask


def find_tracked_diamond_on_frame(frame, minimap_box: Box, threshold: float = 0.45):
    """在小地图区域检测官方残象探测的白色菱形追踪标。

    Returns:
        tuple | None: (Box, dist_ratio, confidence)
            - Box: 追踪标在全屏坐标系下的位置框
            - dist_ratio: 距离小地图圆心的归一化半径比例（<0.86 表示在小地图内部较近，>=0.86 表示贴边较远）
            - confidence: 模板匹配置信度
    """
    if frame is None or minimap_box is None:
        return None
    h_frame, w_frame = frame.shape[:2]
    if h_frame <= 0 or w_frame <= 0:
        return None
    scale = h_frame / 1440.0
    pad_x = int(w_frame * 0.015)
    pad_y = int(h_frame * 0.018)
    x1 = max(0, int(minimap_box.x) - pad_x)
    y1 = max(0, int(minimap_box.y) - pad_y)
    x2 = min(w_frame, int(minimap_box.x + minimap_box.width) + pad_x)
    y2 = min(h_frame, int(minimap_box.y + minimap_box.height) + pad_y)
    if x2 <= x1 + 40 or y2 <= y1 + 40:
        return None

    crop = frame[y1:y2, x1:x2]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    mm_cx = minimap_box.x + minimap_box.width / 2.0
    mm_cy = minimap_box.y + minimap_box.height / 2.0
    mm_rad = max(1.0, min(minimap_box.width, minimap_box.height) / 2.0)

    best_score = 0.0
    best_cx = 0.0
    best_cy = 0.0
    best_dist_ratio = 1.0
    best_half = 24

    for mult in (0.95, 1.04, 1.12):
        tmpl, mask = build_minimap_diamond_template(scale * mult)
        th, tw = tmpl.shape[:2]
        if gray.shape[0] < th or gray.shape[1] < tw:
            continue
        res = cv2.matchTemplate(gray, tmpl, cv2.TM_CCOEFF_NORMED, mask=mask)
        rh, rw = res.shape
        c = tw // 2
        ry, rx = np.ogrid[:rh, :rw]
        fx = x1 + rx + c
        fy = y1 + ry + c
        dist = np.hypot(fx - mm_cx, fy - mm_cy)
        # 排除中心玩家箭头（<0.15r）、过远背景（>1.14r）以及小地图左上角世界地球图标
        valid = (dist >= mm_rad * 0.15) & (dist <= mm_rad * 1.14)
        valid &= ~((fx < w_frame * 0.032) & (fy < h_frame * 0.068))
        # 排除小地图下方任务追踪按钮红点区
        valid &= ~((fx < w_frame * 0.036) & (fy > h_frame * 0.185))
        masked_res = np.where(valid, res, -1.0)
        _, max_val, _, max_loc = cv2.minMaxLoc(masked_res)
        if max_val > best_score:
            best_score = float(max_val)
            best_cx = float(x1 + max_loc[0] + c)
            best_cy = float(y1 + max_loc[1] + c)
            best_dist_ratio = float(np.hypot(best_cx - mm_cx, best_cy - mm_cy) / mm_rad)
            best_half = c

    if best_score < threshold:
        return None
    box = Box(
        int(best_cx - best_half),
        int(best_cy - best_half),
        int(best_half * 2),
        int(best_half * 2),
        confidence=best_score,
        name='minimap_tracked_monster',
    )
    return box, best_dist_ratio, best_score


class MaterialFarmTask(WWOneTimeTask, BaseCombatTask):
    owns_switch_healer_config = True
    owns_revive_item_config = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = '🌿 大世界材料自动刷取'
        self.description = (
            '根据所选目标材料自动匹配大世界掉落怪种，通过 F2 敌迹探寻 + 前往最近信标 + 小地图/XYZ 追踪循环清剿；'
            '支持拉海洛科考摩托与摩托飞行越障及滑翔防摔，默认不限次数持续刷取直至对应怪种今日清剿完毕。'
        )
        self.icon = task_icon('map')
        self.group_name = 'Daily Activities'
        self.group_icon = task_icon('category-daily')
        self.default_config.update({
            '目标材料': DEFAULT_MATERIAL_OPTION,
            '自定义目标怪物': DEFAULT_CUSTOM_MONSTERS,
            '优先清理当前追踪目标': True,
            '智能使用载具/滑翔寻路': True,
            '最大清剿点位数（0=刷至明日刷新）': 0,
            '单点寻路超时（秒）': 40,
            '战后拾取声骸': False,
            '使用共鸣解放': True,
            '战前后切换治疗': True,
            '阵亡使用复苏道具': False,
        })
        self.config_description.update({
            '目标材料': '选择需要刷取的目标材料，将自动匹配该材料对应的全部掉落怪种；选择「自定义怪物」可手动填写怪名',
            '自定义目标怪物': '仅在目标材料选为「自定义怪物」时生效；填写 F2 敌迹探寻中的怪物名称，多个用逗号分隔',
            '优先清理当前追踪目标': '启动时若小地图已存在追踪标，先清剿当前追踪点位再打开 F2 敌迹探寻',
            '智能使用载具/滑翔寻路': '远距赶路或遇冰裂/深谷/受阻地形时自动召唤科考摩托（含海豚跳与滑翔飞行）及滑翔翼防摔，近距自动按 R 下车开打',
            '最大清剿点位数（0=刷至明日刷新）': '本次最多清理的刷怪点数量；填 0 表示持续刷取，直至所有对应怪种提示清剿完毕、等待明日刷新',
            '单点寻路超时（秒）': '朝追踪标寻路的最长等待时间（秒），超时后判定不可达并尝试切换下一怪种',
            '战后拾取声骸': '清剿完当前点位后是否顺手吸收掉落声骸',
            '使用共鸣解放': '大世界刷材料战斗过程中是否释放共鸣解放（大招）',
            '战前后切换治疗': '战斗前后切出治疗角色，保持队伍血量健康',
            '阵亡使用复苏道具': '角色阵亡时是否使用复苏道具复活（关闭时按默认机制处理）',
        })
        self.config_type['目标材料'] = {
            'type': 'drop_down',
            'options': list(MATERIAL_MONSTER_PRESETS.keys()) + [CUSTOM_MATERIAL_OPTION],
            'sub_configs': {
                CUSTOM_MATERIAL_OPTION: ['自定义目标怪物'],
            },
        }
        self.add_exit_after_config()
        # 移除盲按 T，避免误召唤未知探索工具
        self._stuck_maneuvers = [
            ('space', 0.08),
            ('d', 0.8),
            ('space', 0.08),
            ('a', 0.8),
        ]

    def switch_healer_enabled(self):
        return bool(self.config.get('战前后切换治疗', True))

    def use_revive_item_enabled(self):
        return bool(self.config.get('阵亡使用复苏道具', False))

    def resolve_target_monsters(self):
        """根据界面选择的「目标材料」返回对应的怪物列表。"""
        material = str(self.config.get('目标材料') or DEFAULT_MATERIAL_OPTION).strip()
        if material == CUSTOM_MATERIAL_OPTION:
            return parse_monster_names(self.config.get('自定义目标怪物', ''))
        preset = MATERIAL_MONSTER_PRESETS.get(material)
        if preset is not None:
            return list(preset)
        return parse_monster_names(self.config.get('自定义目标怪物', DEFAULT_CUSTOM_MONSTERS))

    def read_world_xyz(self):
        """读取游戏左下角实时三维世界坐标 (x, y, z)，读不到时返回 None。"""
        try:
            ocr_res = self.ocr(box=self.box_of_screen(0.0, 0.955, 0.30, 1.0))
        except Exception:
            return None
        joined = ' '.join(t.name for t in ocr_res if getattr(t, 'name', None))
        return parse_world_xyz(joined)

    def is_on_motorbike(self) -> bool:
        """通过右下角科考摩托专属键位提示 OCR 判断当前是否处于骑行态。"""
        try:
            ocr_res = self.ocr(box=self.box_of_screen(0.76, 0.72, 0.99, 0.87))
        except Exception:
            return False
        joined = ' '.join(t.name for t in ocr_res if getattr(t, 'name', None))
        return is_motorbike_hud_text(joined)

    def _release_all_nav_keys(self):
        for key in ('w', 'a', 's', 'd', 'lshift', 'space', 'lcontrol'):
            try:
                self.send_key_up(key)
            except Exception:
                pass
        try:
            self.mouse_up(key='right')
        except Exception:
            pass

    def try_summon_motorbike(self) -> bool:
        """尝试按 T 召唤科考摩托，并用右下角 HUD 确认是否成功上车。"""
        if self.is_on_motorbike():
            return True
        self._release_all_nav_keys()
        self.send_key('t', down_time=0.08, after_sleep=1.3)
        self.next_frame()
        mounted = self.is_on_motorbike()
        if mounted:
            self.log_info('已召唤科考摩托，切换载具高速寻路')
        else:
            logger.info('MaterialFarmTask: 召唤科考摩托未生效（当前区域/地形或 T 槽非摩托），保持步行寻路')
        return mounted

    def dismount_motorbike(self) -> bool:
        """若当前在科考摩托上，安全释放方向键并短按 R 下车。"""
        if not self.is_on_motorbike():
            return True
        self._release_all_nav_keys()
        for _ in range(2):
            self.send_key('r', down_time=0.08, after_sleep=0.9)
            self.next_frame()
            if not self.is_on_motorbike():
                self.log_info('已下车切回步行态')
                return True
        return not self.is_on_motorbike()

    def _perform_motorbike_flight_hop(self, glide_seconds: float = 1.1, double_hop: bool = False):
        """在骑行态执行海豚跳 + 滞空滑翔（摩托飞行）+ 车头抬升越障/跨沟。"""
        self.send_key('e', down_time=0.08, after_sleep=0.18)
        if double_hop:
            self.send_key('e', down_time=0.08, after_sleep=0.18)
        self.send_key_down('space')
        self.send_key_down('lcontrol')
        self.sleep(min(0.45, glide_seconds))
        self.send_key_up('lcontrol')
        remaining = max(0.0, glide_seconds - 0.45)
        if remaining > 0:
            self.sleep(remaining)
        self.send_key_up('space')

    def find_minimap_tracked_marker(self, threshold=0.45):
        mm_box = self.get_box_by_name('box_minimap')
        result = find_tracked_diamond_on_frame(self.frame, mm_box, threshold=threshold)
        if result is not None:
            self.draw_boxes('minimap_tracked_monster', result[0], color='green')
        return result

    def _get_minimap_inner_gray(self):
        mm_box = self.get_box_by_name('box_minimap')
        if self.frame is None or mm_box is None:
            return None
        crop = mm_box.crop_frame(self.frame)
        if crop is None or crop.size == 0:
            return None
        h, w = crop.shape[:2]
        # 只取小地图环形地形区域（去掉中心箭头和最外缘），作为无 XYZ 水印时的兜底移动检测
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        y1, y2 = int(h * 0.22), int(h * 0.78)
        x1, x2 = int(w * 0.22), int(w * 0.78)
        sub = gray[y1:y2, x1:x2].copy()
        sh, sw = sub.shape[:2]
        sub[int(sh * 0.35):int(sh * 0.65), int(sw * 0.35):int(sw * 0.65)] = 0
        return sub

    def detect_and_teleport_monster(self, monster_name: str):
        """通过 F2 敌迹探寻搜索目标怪并点击探测，再点击大地图“前往”直达最近信标。

        Returns:
            str:
                - 'teleported': 已点击“前往”并传送落地
                - 'nearby': 地图打开后无需传送（直接关闭地图跑过去）
                - 'exhausted': 该怪种今日已清剿完毕（等待明日刷新）或未搜到
        """
        self.ensure_main(time_out=60)
        self.info_set('当前怪种', monster_name)
        self.log_info(f'F2 敌迹探寻：搜索并探测「{monster_name}」')
        self.openF2Book('gray_book_all_monsters')
        self.sleep(0.4)

        # 若搜索框已有残留文本（右侧清除图标处），先清空
        self.click(0.352, 0.132, after_sleep=0.3)
        self.click(0.20, 0.13, after_sleep=0.3)
        self.input_text(monster_name)
        self.sleep(0.3)
        self.send_key('enter', after_sleep=0.6)

        # 读取左侧搜索结果，优先选中完全匹配的怪名
        results = self.ocr(box=self.box_of_screen(0.08, 0.16, 0.38, 0.45))
        chosen = select_best_monster_ocr(results, monster_name)
        if chosen is None:
            self.log_info(f'敌迹探寻未搜索到「{monster_name}」，跳过')
            self.ensure_main(time_out=15)
            return 'exhausted'
        self.click(chosen, after_sleep=0.5)

        # 点击右下角“探测”前先检查按钮状态（若已显示刷新中/明日刷新/倒计时则直接判定今日已清剿完毕）
        action_area = self.ocr(box=self.box_of_screen(0.72, 0.82, 0.97, 0.95))
        action_text = ' '.join(t.name for t in action_area if getattr(t, 'name', None))
        detect_btns = [t for t in action_area if DETECT_RE.search(getattr(t, 'name', '') or '')]
        if not detect_btns and action_text and EXHAUSTED_BTN_RE.search(action_text):
            self.log_info(f'「{monster_name}」今日已清剿完毕，等待明日刷新（状态：{action_text}）')
            self.ensure_main(time_out=15)
            return 'exhausted'

        if detect_btns:
            self.click(detect_btns[0], after_sleep=1.2)
        else:
            self.click(0.86, 0.88, after_sleep=1.2)

        # 等待大地图探测结果面板出现，或检测“未探测到/今日已清剿完毕/等待明日刷新”提示
        t0 = time.monotonic()
        right_ocr = []
        while time.monotonic() - t0 < 4.0:
            self.next_frame()
            toast = self.ocr(box=self.box_of_screen(0.20, 0.12, 0.80, 0.34))
            toast_text = ' '.join(t.name for t in toast if getattr(t, 'name', None))
            if toast_text and NO_SPAWN_RE.search(toast_text):
                self.log_info(f'「{monster_name}」今日已清剿完毕，等待明日刷新（提示：{toast_text}）')
                self.ensure_main(time_out=15)
                return 'exhausted'
            right_ocr = self.ocr(box=self.box_of_screen(0.65, 0.70, 0.99, 0.97))
            if any(MAP_PANEL_RE.search(t.name) for t in right_ocr):
                break
            self.sleep(0.25)

        if not any(MAP_PANEL_RE.search(t.name) for t in right_ocr):
            # 再核查一次是否仍停留在敌迹探寻页（说明探测无剩余点位）
            still_area = self.ocr(box=self.box_of_screen(0.72, 0.82, 0.97, 0.95))
            still_text = ' '.join(t.name for t in still_area if getattr(t, 'name', None))
            if any(DETECT_RE.search(t.name) for t in still_area) or (still_text and EXHAUSTED_BTN_RE.search(still_text)):
                self.log_info(f'「{monster_name}」点击探测后未跳转大地图，判定今日已清剿完毕（等待明日刷新）')
                self.ensure_main(time_out=15)
                return 'exhausted'
            self.ensure_main(time_out=15)
            return 'nearby'

        # 若大地图明确提示“附近信标无法快速到达”，此时“前往”为灰态不可点；绝不能误点左侧黑色“取消追踪”！
        right_text = ' '.join(t.name for t in right_ocr if getattr(t, 'name', None))
        if NO_FAST_TRAVEL_RE.search(right_text):
            self.log_info(f'「{monster_name}」附近信标无法快速到达，保留追踪标关闭大地图直接前往')
            # 打开右侧信息面板时需按两次 ESC（一次关面板、一次关大地图），用 ensure_main 可靠回到大世界
            self.ensure_main(time_out=15)
            return 'nearby'

        # 优先点击官方“前往”按钮，自动传到离目标最近且同层的信标
        qw = [t for t in right_ocr if QIANWANG_RE.search(t.name)]
        if qw:
            self.log_info(f'点击「前往」传送至「{monster_name}」最近信标')
            self.click(qw[0], after_sleep=1.5)
            self.next_frame()
            if self.in_team_and_world():
                self.sleep(0.6)
                return 'teleported'
            # 若弹出二次确认框或出现了独立的“快速旅行/传送”文字按钮则点掉（绝不再用易误匹配“取消追踪”的 gray_teleport 图标）
            if confirm := self.find_one(
                    ['confirm_btn_hcenter_vcenter', 'confirm_btn_highlight_hcenter_vcenter'], threshold=0.6):
                self.click(confirm, after_sleep=1.0)
            else:
                still_panel = self.ocr(box=self.box_of_screen(0.65, 0.70, 0.99, 0.97))
                travel_btns = [
                    t for t in still_panel
                    if FAST_TRAVEL_BTN_RE.search(t.name) and not CANCEL_TRACK_RE.search(t.name)
                ]
                if travel_btns:
                    self.click(travel_btns[0], after_sleep=1.0)
                elif any(MAP_PANEL_RE.search(t.name) for t in still_panel):
                    # 点击「前往」后仍停在追踪面板（如目标就在当前附近或信标不可达），立刻 ensure_main 回到大世界
                    self.log_info(f'「{monster_name}」点击前往后未触发传送，保留追踪标关闭地图直接前往')
                    self.ensure_main(time_out=15)
                    return 'nearby'
            if self.wait_in_team_and_world(time_out=25, raise_if_not_found=False):
                self.sleep(0.8)
                return 'teleported'
            self.ensure_main(time_out=15)
            return 'teleported'

        # 未出现“前往”（通常说明目标就在附近），关闭大地图直接跑过去
        self.ensure_main(time_out=15)
        return 'nearby'

    def _navigate_motorbike_segment(self, deadline: float):
        """使用科考摩托（含海豚跳与滑翔飞行）朝追踪菱形标高速赶路，靠近目标或卡死时自动下车。

        Returns:
            str: 'combat' | 'dismounted_near' | 'dismounted_fallback' | 'lost' | 'timeout'
        """
        missing_since = None
        last_xyz = self.read_world_xyz()
        last_xyz_time = time.monotonic()
        last_hud_check = last_xyz_time
        last_stuck_xyz = last_xyz
        last_stuck_check = last_xyz_time
        anchor_xyz = last_xyz
        bike_stuck_count = 0
        cumulative_drop = 0.0
        driving = False
        boosting = False

        try:
            while time.monotonic() < deadline:
                self.next_frame()
                if not self.in_team_and_world():
                    self._release_all_nav_keys()
                    driving = False
                    boosting = False
                    self.sleep(0.2)
                    continue

                now = time.monotonic()
                # 每 1.5s 校验是否仍在车上（可能因护盾击破进战或禁行区自动下车）
                if now - last_hud_check >= 1.5:
                    last_hud_check = now
                    if not self.is_on_motorbike():
                        if self.in_combat(target=True):
                            return 'combat'
                        return 'dismounted_fallback'

                if self.has_target() or self.check_health_bar():
                    self.dismount_motorbike()
                    if self.in_combat(target=True):
                        return 'combat'
                    return 'dismounted_near'

                found = self.find_minimap_tracked_marker()
                if found is None:
                    if missing_since is None:
                        missing_since = now
                    elif now - missing_since >= 2.0:
                        self.dismount_motorbike()
                        if self.in_combat(target=True):
                            return 'combat'
                        return 'lost'
                    self.sleep(0.08)
                    continue

                missing_since = None
                marker_box, dist_ratio, _ = found
                # 接近目标（dist_ratio < 0.34）提前安全下车，切回步行中键索敌开打
                if dist_ratio < 0.34:
                    self.log_info(f'科考摩托已抵达目标附近 (dist={dist_ratio:.2f})，下车切回步行索敌')
                    self.dismount_motorbike()
                    if self.in_combat(target=True):
                        return 'combat'
                    return 'dismounted_near'

                mm_box = self.get_box_by_name('box_minimap')
                direction_angle = calculate_angle_clockwise(mm_box, marker_box)
                my_angle = self.get_my_angle()
                turn_angle = self.get_angle_between(my_angle, direction_angle)

                if not driving:
                    self.send_key_down('w')
                    driving = True

                # 仅在朝向精准对准（<=22°）且距离尚远时开启 Shift 动能爆发，避免大角度高速冲出悬崖
                want_boost = abs(turn_angle) <= 22.0 and dist_ratio >= 0.48
                if want_boost and not boosting:
                    self.send_key_down('lshift')
                    boosting = True
                elif not want_boost and boosting:
                    self.send_key_up('lshift')
                    boosting = False

                steer_key, steer_dur = compute_motorbike_steer_pulse(turn_angle)
                if steer_key is not None:
                    self.send_key_down(steer_key)
                    self.sleep(steer_dur)
                    self.send_key_up(steer_key)

                # 高频读取 XYZ：捕捉冲出冰崖/深谷的下坠窗口，启动摩托滑翔；记录累计跌落深度
                if now - last_xyz_time >= 0.65:
                    cur_xyz = self.read_world_xyz()
                    _, dz_short = xyz_delta(last_xyz, cur_xyz)
                    last_xyz = cur_xyz
                    last_xyz_time = now
                    if dz_short is not None and dz_short <= -3.5:
                        cumulative_drop += dz_short
                        self.log_info(f'检测到悬崖/深谷下坠 (ΔZ={dz_short:.1f})，启动摩托滑翔飞行跨越')
                        self.send_key_down('space')
                        self.send_key_down('lcontrol')
                        self.sleep(0.45)
                        self.send_key_up('lcontrol')
                        self.sleep(0.70)
                        self.send_key_up('space')
                    elif dz_short is not None and dz_short > 1.0:
                        cumulative_drop = max(0.0, cumulative_drop + dz_short)

                # 每 2.2s 检查真实水平位移，且只有相对锚点净位移 >= 18 才清零受阻计数（防止原地海豚跳清零计数）
                if now - last_stuck_check >= 2.2:
                    cur_xyz = self.read_world_xyz()
                    dxy, dz = xyz_delta(last_stuck_xyz, cur_xyz)
                    anchor_dxy, _ = xyz_delta(anchor_xyz, cur_xyz)
                    last_stuck_xyz = cur_xyz
                    last_stuck_check = now
                    if anchor_dxy is not None and anchor_dxy >= 18.0:
                        anchor_xyz = cur_xyz
                        bike_stuck_count = 0
                    elif dxy is not None and dxy < 6.0:
                        bike_stuck_count += 1
                        self.log_info(
                            f'科考摩托疑似受阻 #{bike_stuck_count} (ΔXY={dxy:.1f}, 锚点净位移={anchor_dxy if anchor_dxy is not None else -1:.1f}, ΔZ={dz:.1f})'
                        )
                        # 若已跌落深谷并顶在悬崖壁下，摩托无法垂直爬墙，直接下车切步行跑墙爬坡
                        if cumulative_drop <= -18.0 or bike_stuck_count >= 3:
                            self.log_info('科考摩托连续受阻或处于崖壁下方，主动下车切换步行/跑墙脱困')
                            self.dismount_motorbike()
                            return 'dismounted_fallback'
                        if bike_stuck_count == 1:
                            self._perform_motorbike_flight_hop(glide_seconds=0.95, double_hop=False)
                        else:
                            self._perform_motorbike_flight_hop(glide_seconds=1.2, double_hop=True)
                            self.send_key('d', down_time=0.35, after_sleep=0.1)

                self.sleep(0.05)

            self.dismount_motorbike()
            return 'dismounted_fallback'
        finally:
            self._release_all_nav_keys()

    def navigate_to_tracked_monster(self, time_out=40):
        """沿小地图官方追踪菱形标 + 左下角 XYZ 闭环自动寻路（支持科考摩托/摩托飞行与滑翔防摔）。

        Returns:
            str: 'combat' | 'timeout' | 'lost'
        """
        start = time.monotonic()
        deadline = start + time_out
        use_vehicle = bool(self.config.get('智能使用载具/滑翔寻路', True))
        bike_unavailable = False

        # 若开始寻路时已经在车上，或目标较远且开启智能载具，先走科考摩托高速段（上限 22s，预留步行/爬墙时间）
        self.next_frame()
        if use_vehicle and self.in_team_and_world():
            init_marker = self.find_minimap_tracked_marker()
            already_mounted = self.is_on_motorbike()
            should_try_mount = already_mounted or (init_marker is not None and init_marker[1] >= 0.78)
            if should_try_mount:
                if already_mounted or self.try_summon_motorbike():
                    bike_deadline = min(deadline, time.monotonic() + min(22.0, time_out * 0.55))
                    seg_res = self._navigate_motorbike_segment(bike_deadline)
                    if seg_res in ('combat', 'lost'):
                        return seg_res
                    if seg_res == 'dismounted_fallback':
                        bike_unavailable = True
                else:
                    bike_unavailable = True
        elif self.is_on_motorbike():
            self.dismount_motorbike()

        current_direction = None
        current_adjust = None
        missing_since = None
        last_pos_check = time.monotonic()
        last_xyz = self.read_world_xyz()
        last_glide_xyz = last_xyz
        last_glide_check = last_pos_check
        last_minimap_gray = self._get_minimap_inner_gray()
        stuck_count = 0
        maneuver_idx = 0
        last_retarget = 0.0
        gliding = False
        glide_started_at = 0.0

        self.center_camera()
        try:
            while time.monotonic() < deadline:
                self.next_frame()
                if not self.in_team_and_world():
                    self._stop_movement(current_direction)
                    current_direction = None
                    self.sleep(0.2)
                    continue

                now = time.monotonic()
                # 周期中键索敌，怪一进入视野立即拉仇恨开打
                if now - last_retarget >= 1.2:
                    last_retarget = now
                    if self.in_combat(target=True):
                        return 'combat'
                elif self.has_target() or self.check_health_bar():
                    if self.in_combat(target=True):
                        return 'combat'

                found = self.find_minimap_tracked_marker()
                if found is None:
                    if missing_since is None:
                        missing_since = now
                    elif now - missing_since >= 2.2:
                        if self.in_combat(target=True):
                            return 'combat'
                        return 'lost'
                    self.sleep(0.08)
                    continue

                missing_since = None
                marker_box, dist_ratio, _ = found
                mm_box = self.get_box_by_name('box_minimap')
                direction_angle = calculate_angle_clockwise(mm_box, marker_box)
                my_angle = self.get_my_angle()
                turn_angle = self.get_angle_between(my_angle, direction_angle)

                # 全图滑翔防摔/跨崖辅助：利用实时 Z 坐标检测高落差自由落体
                if use_vehicle and now - last_glide_check >= 0.7:
                    cur_xyz_g = self.read_world_xyz()
                    _, dz_g = xyz_delta(last_glide_xyz, cur_xyz_g)
                    last_glide_xyz = cur_xyz_g
                    last_glide_check = now
                    if dz_g is not None and dz_g <= -3.5 and not gliding:
                        self.log_info(f'步行下坠 (ΔZ={dz_g:.1f})，展开滑翔翼防摔并滑向目标')
                        self.send_key('space', down_time=0.06, after_sleep=0.08)
                        gliding = True
                        glide_started_at = now
                    elif gliding:
                        if dist_ratio < 0.25:
                            # 接近目标直接左键下落攻击落地开怪
                            self.click(0.5, 0.5, down_time=0.05, after_sleep=0.2)
                            gliding = False
                            if self.in_combat(target=True):
                                return 'combat'
                        elif (dz_g is not None and abs(dz_g) <= 0.5) or (now - glide_started_at >= 4.5):
                            gliding = False

                # 卡地形检测：优先使用左下角真实 XYZ 水平位移（抗雪原纯白纹理误判），无 XYZ 时回退小地图灰度差
                if now - last_pos_check >= 2.4:
                    cur_xyz = self.read_world_xyz()
                    dxy, dz = xyz_delta(last_xyz, cur_xyz)
                    last_xyz = cur_xyz
                    if dxy is not None:
                        # 正在向上跑墙/攀爬（ΔZ >= 2.0）属于有效位移，切勿因 on_the_wall 打断摔落
                        actively_climbing = dz is not None and dz >= 2.0
                        moved = dxy >= 2.5 or (dz is not None and abs(dz) >= 2.0)
                    else:
                        actively_climbing = False
                        cur_gray = self._get_minimap_inner_gray()
                        moved = True
                        if cur_gray is not None and last_minimap_gray is not None and cur_gray.shape == last_minimap_gray.shape:
                            diff = float(cv2.absdiff(cur_gray, last_minimap_gray).mean())
                            moved = diff >= 3.2
                        last_minimap_gray = cur_gray
                    last_pos_check = now

                    if not moved or (not actively_climbing and self.find_one('on_the_wall', threshold=0.7)):
                        stuck_count += 1
                        logger.info(
                            f'MaterialFarmTask: 步行受阻 #{stuck_count} (dist_ratio={dist_ratio:.2f}, dxy={dxy}, dz={dz})'
                        )
                        self._stop_movement(current_direction)
                        current_direction = None
                        # 若步行遇到深谷/冰裂/大坡等不可步行地形，尝试召唤科考摩托 + 海豚跳/滑翔飞行跨越
                        if use_vehicle and not bike_unavailable and stuck_count == 2 and dist_ratio >= 0.35:
                            if self.try_summon_motorbike():
                                self._perform_motorbike_flight_hop(glide_seconds=1.1, double_hop=False)
                                seg_res = self._navigate_motorbike_segment(deadline)
                                if seg_res in ('combat', 'lost', 'timeout'):
                                    return seg_res
                                bike_unavailable = True
                                stuck_count = 0
                                self.center_camera()
                                continue
                            else:
                                bike_unavailable = True
                        if stuck_count >= 4:
                            return 'timeout'
                        key, dur = self._stuck_maneuvers[maneuver_idx % len(self._stuck_maneuvers)]
                        maneuver_idx += 1
                        self.send_key(key, down_time=dur, after_sleep=0.2)
                        self.send_key('space', down_time=0.06, after_sleep=0.15)
                        continue
                    else:
                        stuck_count = 0

                # 非常靠近目标（dist_ratio < 0.25）时多按中键索敌
                if dist_ratio < 0.25:
                    if self.in_combat(target=True):
                        return 'combat'

                current_direction, current_adjust, should_continue = self._navigate_based_on_angle(
                    turn_angle, current_direction, current_adjust
                )
                if should_continue:
                    continue
                self.sleep(0.05)

            return 'timeout'
        finally:
            self._stop_movement(current_direction)
            if current_adjust:
                self.send_key_up(current_adjust)
            self._release_all_nav_keys()

    def _clear_and_collect_current_spot(self):
        # 开打前确保已经下车（骑行态无法释放共鸣者技能）
        if self.is_on_motorbike():
            self.dismount_motorbike()
        self.use_liberation = bool(self.config.get('使用共鸣解放', True))
        try:
            self.combat_once(wait_combat_time=5, raise_if_not_found=False, target=True)
        except CharRevivedException:
            self.log_info('角色已恢复，继续刷取下一波材料')
        except CharDeadException:
            self.log_error('队伍阵亡且恢复失败，停止刷取', notify=True)
            raise
        self.sleep(0.8)
        if self.config.get('战后拾取声骸', False):
            try:
                dropped, _ = self.yolo_find_echo(use_color=False, turn=False, time_out=4)
                self.incr_drop(dropped)
            except Exception as e:
                logger.debug(f'Pickup echo skipped: {e}')

    def run(self):
        WWOneTimeTask.run(self)
        material_name = str(self.config.get('目标材料') or DEFAULT_MATERIAL_OPTION).strip()
        monsters = self.resolve_target_monsters()
        use_current_first = bool(self.config.get('优先清理当前追踪目标', True))
        max_rounds = max(0, int(self.config.get('最大清剿点位数（0=刷至明日刷新）', 0)))
        nav_timeout = max(10, int(self.config.get('单点寻路超时（秒）', 40)))

        if not monsters and not use_current_first:
            raise RuntimeError('未匹配到任何目标怪物，请选择目标材料或在「自定义目标怪物」中填写怪名')

        self.ensure_main(time_out=60)
        monster_idx = 0
        consecutive_timeouts = 0
        consecutive_lost = 0
        cleared = 0
        attempts = 0
        # max_rounds == 0 时不限次数持续刷取，直到所有对应怪种提示清剿完毕等待明日刷新
        max_attempts = 1000 if max_rounds == 0 else max(max_rounds * 3, max_rounds + 6)
        exhausted_monsters = []
        skipped_monsters = []

        self.info_set('目标材料', material_name)
        self.info_set('已清剿点位', 0)
        self.log_info(
            f'开始刷取「{material_name}」，自动匹配怪种：{"、".join(monsters) if monsters else "仅当前追踪目标"}'
            + ('（模式：不限次数，刷至明日刷新）' if max_rounds == 0 else f'（上限：{max_rounds} 处）')
        )

        try:
            while (max_rounds == 0 or cleared < max_rounds) and attempts < max_attempts:
                attempts += 1
                progress_label = f'{cleared} / 不限（刷至明日刷新）' if max_rounds == 0 else f'{cleared}/{max_rounds}'
                self.info_set('清剿进度', progress_label)
                self.ensure_main(time_out=60)
                self.next_frame()

                marker = self.find_minimap_tracked_marker()
                need_detect = True
                if marker is not None:
                    _, dist_ratio, conf = marker
                    # 首轮若勾选优先跑当前已追踪目标则直接出发；后续轮次若下一波就在小地图圆内（<0.78r）也直接奔跑省去传信标
                    if (attempts == 1 and use_current_first) or (attempts > 1 and dist_ratio < 0.78):
                        need_detect = False
                        logger.info(f'小地图已存在可追踪目标 (dist={dist_ratio:.2f}, conf={conf:.2f})')

                if need_detect:
                    if monster_idx >= len(monsters):
                        if attempts == 1 and marker is not None and use_current_first:
                            need_detect = False
                        else:
                            if monsters and len(exhausted_monsters) == len(monsters) and not skipped_monsters:
                                self.log_info(
                                    f'目标材料「{material_name}」对应的全部怪种（{"、".join(monsters)}）'
                                    f'今日已清剿完毕，请等待明日刷新（共清理 {cleared} 处）',
                                    notify=True,
                                )
                            else:
                                self.log_info(
                                    f'目标材料「{material_name}」全部候选怪种已处理完毕'
                                    f'（已清剿完毕：{len(exhausted_monsters)} 种，地形跳过：{len(skipped_monsters)} 种，共清理 {cleared} 处）',
                                    notify=True,
                                )
                            break
                    if need_detect:
                        cur_monster = monsters[monster_idx]
                        status = self.detect_and_teleport_monster(cur_monster)
                        if status == 'exhausted':
                            if cur_monster not in exhausted_monsters:
                                exhausted_monsters.append(cur_monster)
                            monster_idx += 1
                            consecutive_timeouts = 0
                            consecutive_lost = 0
                            continue

                nav_result = self.navigate_to_tracked_monster(time_out=nav_timeout)
                if nav_result == 'combat':
                    self._clear_and_collect_current_spot()
                    cleared += 1
                    consecutive_timeouts = 0
                    consecutive_lost = 0
                    self.info_set('已清剿点位', cleared)
                    self.log_info(f'已完成第 {cleared} 处材料点清剿')
                    # 等待游戏将追踪标自动切到下一处刷新点
                    self.sleep(1.0)
                elif nav_result == 'lost':
                    consecutive_lost += 1
                    consecutive_timeouts = 0
                    self.log_info(f'当前追踪标已消失（连续第 {consecutive_lost} 次），重新探测下一处目标')
                    if consecutive_lost >= 3:
                        if monster_idx < len(monsters):
                            skipped_name = monsters[monster_idx]
                            if skipped_name not in skipped_monsters:
                                skipped_monsters.append(skipped_name)
                            self.log_info(f'目标「{skipped_name}」连续丢失追踪标，自动切换下一怪种')
                            monster_idx += 1
                        consecutive_lost = 0
                        if monster_idx >= len(monsters):
                            self.log_info(
                                f'目标材料「{material_name}」全部候选怪种已处理完毕，停止刷取（共清理 {cleared} 处）',
                                notify=True,
                            )
                            break
                else:
                    consecutive_timeouts += 1
                    consecutive_lost = 0
                    self.log_info(f'寻路超时（连续第 {consecutive_timeouts} 次），尝试切换目标')
                    if consecutive_timeouts >= 2:
                        if monster_idx < len(monsters):
                            skipped_name = monsters[monster_idx]
                            if skipped_name not in skipped_monsters:
                                skipped_monsters.append(skipped_name)
                            self.log_info(f'跳过疑似地形不可达的目标「{skipped_name}」')
                            monster_idx += 1
                        consecutive_timeouts = 0
                        if monster_idx >= len(monsters):
                            self.log_info(
                                f'目标材料「{material_name}」全部候选怪种已处理完毕，停止刷取（共清理 {cleared} 处）',
                                notify=True,
                            )
                            break
        except TaskDisabledException:
            self.log_info('大世界材料自动刷取已被用户停止')
            raise
        finally:
            self._release_all_nav_keys()
            self.log_info(f'大世界材料自动刷取结束（{material_name}），共清理 {cleared} 处目标点', notify=True)
