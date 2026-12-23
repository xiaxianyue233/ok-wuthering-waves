"""大世界材料刷取 3D XYZ 路线一键录制任务（纯后台观测，绝不干扰玩家操作）。"""

import time

from ok import Logger, TaskDisabledException
from src.task.BaseCombatTask import BaseCombatTask
from src.task.MaterialFarmTask import (
    CUSTOM_MATERIAL_OPTION,
    DEFAULT_MATERIAL_OPTION,
    MATERIAL_MONSTER_PRESETS,
    is_motorbike_hud_text,
    parse_world_xyz,
)
from src.task.WWOneTimeTask import WWOneTimeTask
from src.task.material_route import RouteStore, horizontal_distance, simplify_waypoints
from src.task.task_icons import task_icon

logger = Logger.get_logger(__name__)


class RecordMaterialRouteTask(WWOneTimeTask, BaseCombatTask):
    """玩家正常游玩跑图时，后台自动采样左下角 XYZ、载具/滑翔/战斗状态并保存为可回放 JSON 路线。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = '🎥 大世界刷取路线录制'
        self.description = (
            '点击开始后在游戏内正常跑图（传信标、骑摩托、滑翔、打怪），本任务全程不发任何按键，'
            '仅后台自动采样左下角实时 XYZ 坐标与状态；跑完点击停止即自动保存为可回放路线文件。'
        )
        self.icon = task_icon('map')
        self.group_name = 'Daily Activities'
        self.group_icon = task_icon('category-daily')
        self.default_config.update({
            '路线名称': '隧花声核_拉海洛',
            '关联目标材料': DEFAULT_MATERIAL_OPTION,
            '追加到已有路线': False,
            '采样间隔（秒）': 0.4,
            '传送切段阈值': 120,
        })
        self.config_description.update({
            '路线名称': '保存于 routes/<路线名称>.json，随后可在「🌿 大世界材料自动刷取」的路线回放模式中选用',
            '关联目标材料': '记录该路线对应的目标材料标签，方便管理与混合补漏',
            '追加到已有路线': '开启后将本次录制的新路段追加到同名路线末尾；关闭则覆盖同名路线',
            '采样间隔（秒）': '每隔多少秒采样一次左下角 XYZ 坐标与状态（默认 0.4 秒）',
            '传送切段阈值': '相邻采样点水平位移超过该值时判定为传送信标，自动切分新路段',
        })
        self.config_type['关联目标材料'] = {
            'type': 'drop_down',
            'options': list(MATERIAL_MONSTER_PRESETS.keys()) + [CUSTOM_MATERIAL_OPTION],
        }

    def _read_xyz(self):
        try:
            ocr_res = self.ocr(box=self.box_of_screen(0.0, 0.955, 0.30, 1.0))
        except Exception:
            return None
        joined = ' '.join(t.name for t in ocr_res if getattr(t, 'name', None))
        return parse_world_xyz(joined)

    def _is_mounted(self) -> bool:
        try:
            ocr_res = self.ocr(box=self.box_of_screen(0.76, 0.72, 0.99, 0.87))
        except Exception:
            return False
        joined = ' '.join(t.name for t in ocr_res if getattr(t, 'name', None))
        return is_motorbike_hud_text(joined)

    def run(self):
        # 注意：录制任务绝不调用 MouseResetTask 或抢焦点，只做纯画面观测
        route_name = str(self.config.get('路线名称') or '隧花声核_拉海洛').strip()
        material = str(self.config.get('关联目标材料') or DEFAULT_MATERIAL_OPTION).strip()
        append = bool(self.config.get('追加到已有路线', False))
        interval = max(0.2, min(1.5, float(self.config.get('采样间隔（秒）', 0.4))))
        tp_threshold = max(60.0, float(self.config.get('传送切段阈值', 120)))

        raw_segments = []
        current_points = []
        last_xyz = None
        was_in_combat = False
        total_combat_marks = 0

        self.info_set('路线名称', route_name)
        self.info_set('已录路段', 0)
        self.info_set('已采点数', 0)
        self.info_set('战斗点数', 0)
        self.log_info(f'开始后台录制路线「{route_name}」，请在游戏内正常跑图，结束后点击停止自动保存', notify=True)

        try:
            while True:
                t0 = time.monotonic()
                self.next_frame()
                if self.in_team_and_world():
                    xyz = self._read_xyz()
                    if xyz is not None:
                        mounted = self._is_mounted()
                        in_fight = False
                        try:
                            in_fight = bool(self.has_target() or self.check_health_bar())
                        except Exception:
                            in_fight = False

                        # 检测大跨度传送跳变 -> 自动切分新路段
                        if last_xyz is not None and horizontal_distance(last_xyz, xyz) > tp_threshold:
                            if len(current_points) >= 2:
                                raw_segments.append(current_points)
                                self.info_set('已录路段', len(raw_segments))
                                self.log_info(f'检测到传送，已切分第 {len(raw_segments)} 段路线')
                            current_points = []
                            was_in_combat = False

                        action = 'move'
                        if in_fight and not was_in_combat:
                            action = 'combat'
                            total_combat_marks += 1
                            self.info_set('战斗点数', total_combat_marks)
                        elif last_xyz is not None and (xyz[2] - last_xyz[2]) <= -3.0:
                            action = 'glide'

                        was_in_combat = in_fight
                        mode = 'bike' if mounted else 'foot'
                        point = {'x': xyz[0], 'y': xyz[1], 'z': xyz[2], 'mode': mode, 'action': action}
                        current_points.append(point)
                        last_xyz = xyz
                        self.info_set('当前坐标', f'{xyz[0]}, {xyz[1]}, {xyz[2]} ({mode})')
                        self.info_set('已采点数', sum(len(s) for s in raw_segments) + len(current_points))

                elapsed = time.monotonic() - t0
                if elapsed < interval:
                    self.sleep(interval - elapsed)
        except TaskDisabledException:
            self.log_info('录制已停止，正在抽稀并保存路线...')
        finally:
            if len(current_points) >= 2:
                raw_segments.append(current_points)
            built_segments = []
            total_waypoints = 0
            for idx, pts in enumerate(raw_segments):
                simplified = simplify_waypoints(pts)
                if len(simplified) >= 2:
                    built_segments.append({
                        'id': f'rec_{idx + 1:03d}',
                        'source': 'recorded',
                        'monster': '',
                        'start_xyz': [simplified[0]['x'], simplified[0]['y'], simplified[0]['z']],
                        'end_xyz': [simplified[-1]['x'], simplified[-1]['y'], simplified[-1]['z']],
                        'waypoints': simplified,
                    })
                    total_waypoints += len(simplified)
            if built_segments:
                store = RouteStore()
                saved_path = store.save_route(route_name, material, built_segments, append=append)
                self.log_info(
                    f'路线「{route_name}」保存成功：共 {len(built_segments)} 段、{total_waypoints} 个路点、'
                    f'{total_combat_marks} 处战斗点（文件：{saved_path.name}）',
                    notify=True,
                )
            else:
                self.log_info('未采集到足够的有效移动轨迹，未写入路线文件', notify=True)
