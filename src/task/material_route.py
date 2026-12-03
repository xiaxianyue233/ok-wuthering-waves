"""3D XYZ 路线存储、轨迹抽稀、外部 JSON 导入与每日不可达点位黑名单。"""

from datetime import date, datetime
import json
import math
import os
from pathlib import Path
import re


def world_bearing_clockwise(p1, p2) -> float:
    """计算从三维坐标 p1 指向 p2 的顺时针水平方位角（0..360°，与 BaseWWTask.get_my_angle() 一致）。"""
    dx = float(p2[0] - p1[0])
    dy = float(p2[1] - p1[1])
    return math.degrees(math.atan2(dy, dx)) % 360.0


def horizontal_distance(p1, p2) -> float:
    """两个三维/二维坐标之间的水平距离。"""
    if p1 is None or p2 is None:
        return float('inf')
    return math.hypot(float(p2[0] - p1[0]), float(p2[1] - p1[1]))


def distance_3d(p1, p2) -> float:
    """两个三维坐标之间的欧氏距离。"""
    if p1 is None or p2 is None:
        return float('inf')
    return math.sqrt(
        (float(p2[0] - p1[0])) ** 2
        + (float(p2[1] - p1[1])) ** 2
        + (float(p2[2] - p1[2])) ** 2
    )


def _angle_diff_deg(a: float, b: float) -> float:
    diff = (b - a + 180.0) % 360.0 - 180.0
    return abs(diff)


def _normalize_waypoint(pt: dict):
    if not isinstance(pt, dict):
        return None
    if 'x' not in pt or 'y' not in pt:
        return None
    try:
        x = int(round(float(pt['x'])))
        y = int(round(float(pt['y'])))
        z = int(round(float(pt.get('z', 0))))
    except (TypeError, ValueError):
        return None
    mode = str(pt.get('mode') or 'foot').strip().lower()
    if mode not in ('foot', 'bike'):
        mode = 'bike' if 'bike' in mode or 'motor' in mode else 'foot'
    action = str(pt.get('action') or 'move').strip().lower()
    if action not in ('move', 'glide', 'jump', 'combat', 'teleport'):
        action = 'move'
    return {'x': x, 'y': y, 'z': z, 'mode': mode, 'action': action}


def sanitize_waypoint_z_outliers(waypoints: list, max_jump: float = 90.0) -> list:
    """修复偶发单帧左下角 OCR 丢负号（如 -1149 误读为 1149）与丢位导致的 Z 轴离群跳变（如 306 误读为 3）。"""
    if not waypoints or len(waypoints) < 2:
        return list(waypoints or [])
    cleaned = [dict(w) for w in waypoints]
    n = len(cleaned)

    # 1. 修复单帧 OCR 丢负号（x / y / z 均适用）：若取反后与相邻点极近，而原值距离极大则自动恢复负号
    for axis in ('x', 'y', 'z'):
        vals = [w[axis] for w in cleaned]
        # 用多数点的中位数作为符号参考，防止端点丢负号误伤
        nonzero = [v for v in vals if v != 0]
        if not nonzero:
            continue
        sorted_nz = sorted(nonzero)
        med = sorted_nz[len(sorted_nz) // 2]
        for i in range(n):
            v = cleaned[i][axis]
            if v == 0:
                continue
            ref = cleaned[i - 1][axis] if i > 0 and cleaned[i - 1][axis] != 0 else (
                cleaned[i + 1][axis] if i + 1 < n and cleaned[i + 1][axis] != 0 else med
            )
            if abs(v - ref) >= 400.0 and abs((-v) - ref) <= 180.0:
                cleaned[i][axis] = -v

    # 2. 修复单帧 Z 轴丢位跳变（例如 306 误读为 3）
    for i in range(n):
        z_cur = cleaned[i]['z']
        if z_cur == 0:
            continue
        neighbors = []
        if i > 0 and cleaned[i - 1]['z'] != 0:
            neighbors.append(cleaned[i - 1]['z'])
        if i + 1 < n and cleaned[i + 1]['z'] != 0:
            neighbors.append(cleaned[i + 1]['z'])
        if not neighbors:
            continue
        if len(neighbors) == 2:
            if abs(neighbors[0] - neighbors[1]) <= 40.0 and min(abs(z_cur - neighbors[0]), abs(z_cur - neighbors[1])) > max_jump:
                cleaned[i]['z'] = int(round((neighbors[0] + neighbors[1]) / 2.0))
        elif i == 0 and n >= 3:
            z1, z2 = cleaned[1]['z'], cleaned[2]['z']
            if z1 != 0 and z2 != 0 and abs(z1 - z2) <= 40.0 and abs(z_cur - z1) > max_jump:
                cleaned[0]['z'] = z1
        elif i == n - 1 and n >= 3:
            z1, z2 = cleaned[n - 2]['z'], cleaned[n - 3]['z']
            if z1 != 0 and z2 != 0 and abs(z1 - z2) <= 40.0 and abs(z_cur - z1) > max_jump:
                cleaned[n - 1]['z'] = z1
    return cleaned


sanitize_waypoint_outliers = sanitize_waypoint_z_outliers


def simplify_waypoints(
    raw_points,
    min_xy_step: float = 12.0,
    min_z_step: float = 4.5,
    angle_threshold_deg: float = 22.0,
):
    """对密集采样的 3D 轨迹点做抽稀，保留起终点、拐点、高度变化点与模式/动作切换点。"""
    normalized = []
    for pt in raw_points or ():
        n = _normalize_waypoint(pt)
        if n is not None:
            normalized.append(n)
    normalized = sanitize_waypoint_z_outliers(normalized)
    if len(normalized) <= 2:
        return normalized

    kept = [normalized[0]]
    last_bearing = None

    for idx in range(1, len(normalized) - 1):
        cur = normalized[idx]
        prev = kept[-1]
        p_prev = (prev['x'], prev['y'], prev['z'])
        p_cur = (cur['x'], cur['y'], cur['z'])
        dxy = horizontal_distance(p_prev, p_cur)
        dz = abs(cur['z'] - prev['z'])

        # 关键事件点（进战/滑翔/跳跃/载具切换）必须保留
        is_special = (cur['action'] != 'move') or (cur['mode'] != prev['mode'])
        if is_special:
            if dxy >= 2.0 or dz >= 2.0 or cur['action'] != prev['action'] or cur['mode'] != prev['mode']:
                kept.append(cur)
                if dxy >= 2.0:
                    last_bearing = world_bearing_clockwise(p_prev, p_cur)
            continue

        if dxy < 3.0 and dz < min_z_step:
            continue

        bearing = world_bearing_clockwise(p_prev, p_cur) if dxy >= 3.0 else last_bearing
        turned = (
            last_bearing is not None
            and bearing is not None
            and _angle_diff_deg(last_bearing, bearing) >= angle_threshold_deg
            and dxy >= 6.0
        )
        if dxy >= min_xy_step or dz >= min_z_step or turned:
            kept.append(cur)
            if bearing is not None:
                last_bearing = bearing

    last = normalized[-1]
    if kept[-1] != last:
        if (
            horizontal_distance((kept[-1]['x'], kept[-1]['y'], kept[-1]['z']), (last['x'], last['y'], last['z'])) >= 2.0
            or last['action'] != kept[-1]['action']
            or last['mode'] != kept[-1]['mode']
        ):
            kept.append(last)
        elif last['action'] == 'combat':
            kept[-1] = last
    return kept


def _sanitize_route_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', '_', str(name or '').strip())
    return cleaned or 'default_route'


def import_external_route_data(data: dict, fallback_name: str = 'imported_route'):
    """兼容导入本工具原生格式、WutheringWaves-Navigator Graph JSON 或 BetterGI 风格 positions JSON。"""
    if not isinstance(data, dict):
        return None

    # 1. 原生格式（含 segments 列表）
    if isinstance(data.get('segments'), list):
        segments = []
        for idx, seg in enumerate(data['segments']):
            if not isinstance(seg, dict):
                continue
            wps = [_normalize_waypoint(p) for p in (seg.get('waypoints') or [])]
            wps = [w for w in wps if w is not None]
            if not wps:
                continue
            segments.append({
                'id': str(seg.get('id') or f'seg_{idx + 1:03d}'),
                'source': str(seg.get('source') or 'recorded'),
                'monster': str(seg.get('monster') or ''),
                'start_xyz': list(seg.get('start_xyz') or [wps[0]['x'], wps[0]['y'], wps[0]['z']]),
                'end_xyz': list(seg.get('end_xyz') or [wps[-1]['x'], wps[-1]['y'], wps[-1]['z']]),
                'waypoints': wps,
            })
        return {
            'version': 1,
            'name': str(data.get('name') or fallback_name),
            'material': str(data.get('material') or ''),
            'created_at': str(data.get('created_at') or datetime.now().isoformat(timespec='seconds')),
            'segments': segments,
        }

    # 2. BetterGI 风格 positions 列表
    if isinstance(data.get('positions'), list):
        segments = []
        cur_wps = []
        for pos in data['positions']:
            if not isinstance(pos, dict) or 'x' not in pos or 'y' not in pos:
                continue
            ptype = str(pos.get('type') or '').lower()
            move_mode = str(pos.get('move_mode') or 'walk').lower()
            action_raw = str(pos.get('action') or '').lower()
            if ptype == 'teleport' and cur_wps:
                segments.append(cur_wps)
                cur_wps = []
            mode = 'bike' if ('bike' in move_mode or 'motor' in move_mode) else 'foot'
            if 'fight' in action_raw or 'combat' in action_raw:
                action = 'combat'
            elif 'fly' in move_mode or 'glide' in move_mode or 'fly' in action_raw:
                action = 'glide'
            elif 'jump' in move_mode or 'jump' in action_raw:
                action = 'jump'
            else:
                action = 'move'
            wp = _normalize_waypoint({'x': pos['x'], 'y': pos['y'], 'z': pos.get('z', 0), 'mode': mode, 'action': action})
            if wp:
                cur_wps.append(wp)
        if cur_wps:
            segments.append(cur_wps)
        info = data.get('info') if isinstance(data.get('info'), dict) else {}
        return {
            'version': 1,
            'name': str(info.get('name') or data.get('name') or fallback_name),
            'material': str(info.get('material') or ''),
            'created_at': datetime.now().isoformat(timespec='seconds'),
            'segments': [
                {
                    'id': f'bgi_{i + 1:03d}',
                    'source': 'imported_bgi',
                    'monster': '',
                    'start_xyz': [wps[0]['x'], wps[0]['y'], wps[0]['z']],
                    'end_xyz': [wps[-1]['x'], wps[-1]['y'], wps[-1]['z']],
                    'waypoints': wps,
                }
                for i, wps in enumerate(segments) if wps
            ],
        }

    # 3. WutheringWaves-Navigator / Graph JSON（nodes 或 points 列表）
    raw_nodes = data.get('nodes') if isinstance(data.get('nodes'), list) else data.get('points')
    if isinstance(raw_nodes, list):
        wps = []
        for node in raw_nodes:
            if not isinstance(node, dict):
                continue
            pos = node.get('pos') if isinstance(node.get('pos'), dict) else node
            wp = _normalize_waypoint({
                'x': pos.get('x'),
                'y': pos.get('y'),
                'z': pos.get('z', 0),
                'mode': node.get('mode', 'foot'),
                'action': node.get('action', 'move'),
            })
            if wp:
                wps.append(wp)
        if not wps:
            return None
        # 按大跨度位移（>120）自动切分为多段
        seg_lists = [[wps[0]]]
        for wp in wps[1:]:
            prev = seg_lists[-1][-1]
            if horizontal_distance((prev['x'], prev['y']), (wp['x'], wp['y'])) > 120.0:
                seg_lists.append([wp])
            else:
                seg_lists[-1].append(wp)
        return {
            'version': 1,
            'name': str(data.get('name') or fallback_name),
            'material': str(data.get('material') or ''),
            'created_at': datetime.now().isoformat(timespec='seconds'),
            'segments': [
                {
                    'id': f'nav_{i + 1:03d}',
                    'source': 'imported_nav',
                    'monster': '',
                    'start_xyz': [seg[0]['x'], seg[0]['y'], seg[0]['z']],
                    'end_xyz': [seg[-1]['x'], seg[-1]['y'], seg[-1]['z']],
                    'waypoints': seg,
                }
                for i, seg in enumerate(seg_lists) if seg
            ],
        }
    return None


class RouteStore:
    """管理 routes/ 目录下的大世界 3D 刷取路线与自动沉淀轨迹。"""

    AUTO_LEARNED_NAME = '_auto_learned'

    def __init__(self, routes_dir=None):
        if routes_dir is None:
            routes_dir = Path(os.getcwd()) / 'routes'
        self.routes_dir = Path(routes_dir)
        self.routes_dir.mkdir(parents=True, exist_ok=True)

    def route_path(self, name: str) -> Path:
        p = Path(name)
        if p.is_absolute() and p.suffix.lower() == '.json':
            return p
        fname = _sanitize_route_filename(name)
        if not fname.lower().endswith('.json'):
            fname += '.json'
        return self.routes_dir / fname

    def list_route_names(self):
        if not self.routes_dir.exists():
            return []
        names = []
        for p in sorted(self.routes_dir.glob('*.json')):
            if p.stem.startswith('_'):
                continue
            names.append(p.stem)
        return names

    def load_route(self, name: str):
        path = self.route_path(name)
        if not path.is_file():
            return None
        try:
            raw = json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            return None
        return import_external_route_data(raw, fallback_name=path.stem)

    def save_route(self, name: str, material: str, segments: list, append: bool = False) -> Path:
        path = self.route_path(name)
        final_segments = []
        if append and path.is_file():
            existing = self.load_route(str(path))
            if existing and existing.get('segments'):
                final_segments.extend(existing['segments'])
        base_idx = len(final_segments)
        for i, seg in enumerate(segments):
            wps = [_normalize_waypoint(w) for w in (seg.get('waypoints') or [])]
            wps = [w for w in wps if w is not None]
            if not wps:
                continue
            final_segments.append({
                'id': str(seg.get('id') or f'seg_{base_idx + i + 1:03d}'),
                'source': str(seg.get('source') or 'recorded'),
                'monster': str(seg.get('monster') or ''),
                'start_xyz': list(seg.get('start_xyz') or [wps[0]['x'], wps[0]['y'], wps[0]['z']]),
                'end_xyz': list(seg.get('end_xyz') or [wps[-1]['x'], wps[-1]['y'], wps[-1]['z']]),
                'waypoints': wps,
            })
        payload = {
            'version': 1,
            'name': Path(path).stem,
            'material': str(material or ''),
            'updated_at': datetime.now().isoformat(timespec='seconds'),
            'segments': final_segments,
        }
        tmp = path.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(path)
        return path

    def save_auto_learned_segment(self, material: str, monster: str, raw_points: list) -> bool:
        """把自动追踪成功击杀的轨迹抽稀沉淀至 _auto_learned.json，去重覆盖同起终点路段。"""
        simplified = simplify_waypoints(raw_points)
        if len(simplified) < 2:
            return False
        start_xyz = [simplified[0]['x'], simplified[0]['y'], simplified[0]['z']]
        end_xyz = [simplified[-1]['x'], simplified[-1]['y'], simplified[-1]['z']]
        if horizontal_distance(start_xyz, end_xyz) < 10.0:
            return False

        existing = self.load_route(self.AUTO_LEARNED_NAME)
        segments = list(existing['segments']) if existing and existing.get('segments') else []

        # 替换起终点相近（<=20 单位）且同怪种的旧路段
        kept = []
        for seg in segments:
            same_monster = seg.get('monster') == monster
            near_start = horizontal_distance(seg.get('start_xyz'), start_xyz) <= 20.0
            near_end = horizontal_distance(seg.get('end_xyz'), end_xyz) <= 20.0
            if same_monster and near_start and near_end:
                continue
            kept.append(seg)

        kept.append({
            'id': f'auto_{len(kept) + 1:03d}',
            'source': 'auto_learned',
            'monster': str(monster or ''),
            'material': str(material or ''),
            'start_xyz': start_xyz,
            'end_xyz': end_xyz,
            'waypoints': simplified,
        })
        self.save_route(self.AUTO_LEARNED_NAME, material, kept, append=False)
        return True

    def find_matching_segment(self, route_name: str, cur_xyz, monster: str = '', max_start_dist: float = 26.0):
        """在指定路线文件中查找起点接近 cur_xyz 的可回放路段（优先实测 3D 路段，其次社区坐标骨架）。"""
        if cur_xyz is None or not route_name:
            return None
        route = self.load_route(route_name)
        if not route or not route.get('segments'):
            return None
        best = None
        best_key = (99, max_start_dist + 1.0)
        for seg in route['segments']:
            if monster and seg.get('monster') and seg.get('monster') != monster:
                continue
            sxyz = seg.get('start_xyz')
            if not sxyz or len(sxyz) < 3:
                continue
            dxy = horizontal_distance(cur_xyz, sxyz)
            dz = abs(cur_xyz[2] - sxyz[2]) if sxyz[2] != 0 else 0.0
            if dxy <= max_start_dist and dz <= 18.0:
                # 实机录制/自动沉淀的完整 3D 轨迹优先级高于社区 2D 坐标骨架
                prio = 0 if seg.get('source') in ('recorded', 'auto_learned') else 1
                key = (prio, dxy)
                if key < best_key:
                    best = seg
                    best_key = key
        return best

    def find_auto_learned_segment(self, monster: str, cur_xyz, max_start_dist: float = 24.0):
        """查找与当前位置及目标怪匹配的已验证成功轨迹段。"""
        return self.find_matching_segment(
            self.AUTO_LEARNED_NAME, cur_xyz, monster=monster, max_start_dist=max_start_dist
        )


class UnreachableBlacklist:
    """按日期隔离的当日不可达点位黑名单，次日自动清空。"""

    def __init__(self, store_path=None):
        if store_path is None:
            store_path = Path(os.getcwd()) / 'routes' / '_daily_blacklist.json'
        self.store_path = Path(store_path)
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self._date = date.today().isoformat()
        self._entries = []
        self._load()

    def _today(self) -> str:
        return date.today().isoformat()

    def _load(self) -> None:
        today = self._today()
        self._date = today
        self._entries = []
        if not self.store_path.is_file():
            return
        try:
            data = json.loads(self.store_path.read_text(encoding='utf-8'))
            if data.get('date') == today and isinstance(data.get('entries'), list):
                self._entries = list(data['entries'])
        except Exception:
            self._entries = []

    def _save(self) -> None:
        payload = {'date': self._date, 'entries': self._entries}
        try:
            self.store_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass

    def _ensure_today(self) -> None:
        today = self._today()
        if self._date != today:
            self._date = today
            self._entries = []
            self._save()

    def add(self, monster: str, xyz, reason: str = 'timeout') -> None:
        if xyz is None:
            return
        self._ensure_today()
        if self.is_blocked(monster, xyz):
            return
        self._entries.append({
            'monster': str(monster or ''),
            'xyz': [int(xyz[0]), int(xyz[1]), int(xyz[2])],
            'reason': str(reason or ''),
        })
        self._save()

    def is_blocked(self, monster: str, xyz, radius_xy: float = 22.0, radius_z: float = 14.0) -> bool:
        if xyz is None:
            return False
        self._ensure_today()
        for entry in self._entries:
            if entry.get('monster') != str(monster or ''):
                continue
            exyz = entry.get('xyz')
            if not exyz or len(exyz) < 3:
                continue
            if horizontal_distance(xyz, exyz) <= radius_xy and abs(xyz[2] - exyz[2]) <= radius_z:
                return True
        return False

    def count(self) -> int:
        self._ensure_today()
        return len(self._entries)
