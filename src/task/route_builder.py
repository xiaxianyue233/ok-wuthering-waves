"""基于社区官方 3D 信标 + 怪物坐标库与实机沉淀轨迹，自动合成完整大世界材料刷取路线。"""

import json
import math
from pathlib import Path

from src.task.material_route import (
    RouteStore,
    horizontal_distance,
    sanitize_waypoint_z_outliers,
)

# 预设材料 -> 默认生成的正式路线文件名
MATERIAL_ROUTE_SPECS = {
    '隧花声核_拉海洛': {
        'material': '隧花声核（拉海洛/隧群）',
        'monsters': ['莳植熊蜂', '矿岩熊蜂', '探隧重机'],
    },
    '聚方声核_轰鸣静默种': {
        'material': '聚方声核（轰鸣/静默种）',
        'monsters': ['巡哨机傀', '湮灭棱镜', '衍射棱镜', '冷凝棱镜', '热熔棱镜', '气动棱镜'],
    },
    '潮蚀帆核_黑潮骑士': {
        'material': '潮蚀帆核（黎那汐塔黑潮）',
        'monsters': ['暗夜骑士', '幻昼骑士', '巡游骑士'],
    },
    '呓语声核_乐师': {
        'material': '呓语声核（呓语种）',
        'monsters': ['振铎乐师', '奏谕乐师', '梦魇·振铎乐师'],
    },
    '啸叫声核_紫羽鹭戏猿': {
        'material': '啸叫声核（啸叫种）',
        'monsters': ['紫羽鹭', '嚣风戏猿', '躁乱戏猿'],
    },
}


def dedupe_monster_packs(points: list, pack_radius: float = 16.0) -> list:
    """将同一波怪物（相距 <= pack_radius 米）聚合成单个战斗点，取质心坐标。"""
    clusters = []
    for pt in points:
        placed = False
        for c in clusters:
            if c['monster'] == pt['monster'] and horizontal_distance((c['x'], c['y']), (pt['x'], pt['y'])) <= pack_radius:
                c['pts'].append(pt)
                n = len(c['pts'])
                c['x'] = int(round(sum(p['x'] for p in c['pts']) / n))
                c['y'] = int(round(sum(p['y'] for p in c['pts']) / n))
                placed = True
                break
        if not placed:
            clusters.append({
                'monster': pt['monster'],
                'stateId': pt.get('stateId'),
                'levelId': pt.get('levelId'),
                'x': pt['x'],
                'y': pt['y'],
                'pts': [pt],
            })
    return clusters


def is_underground_level(level_id) -> bool:
    """判断官方导航点是否属于地下/室内分层（levelId 非空且非 '0'）。"""
    return level_id not in (None, '', '0', 0)


def plan_beacon_chains(
    packs: list,
    beacons: list,
    max_beacon_dist: float = 340.0,
    max_hop_dist: float = 200.0,
    bike_leg_threshold: float = 65.0,
) -> list:
    """将怪物群分配给同层最近 3D 信标（默认排除地下层 levelId 信标），并按最近邻 TSP 生成连刷路段。"""
    if not packs or not beacons:
        return []

    def _is_standard_beacon(b):
        return (
            b.get('pointType') in ('small-beacon', 'nexus', 'central-beacon', 'resonance-beacon', 'resonance-nexus')
            or '信标' in str(b.get('name') or '')
            or '中枢' in str(b.get('name') or '')
        )

    # 优先同层标准地表信标（排除地下/洞穴 levelId=-1/xx 错层锚点，避免地表怪被误绑进封闭溶洞）
    surface_beacons = [b for b in beacons if not is_underground_level(b.get('levelId'))]
    primary_surface = [b for b in surface_beacons if _is_standard_beacon(b)]

    by_beacon = {}
    for pk in packs:
        pk_lvl = pk.get('levelId')
        pk_ug = is_underground_level(pk_lvl)
        if pk_ug:
            # 怪物本身明确标注在地下层时，优先匹配同一 levelId 的地下信标
            same_lvl = [b for b in beacons if b.get('levelId') == pk_lvl]
            pool = [b for b in same_lvl if _is_standard_beacon(b)] or same_lvl
        else:
            same_primary = [b for b in primary_surface if b.get('stateId') == pk.get('stateId')]
            same_surface = [b for b in surface_beacons if b.get('stateId') == pk.get('stateId')]
            pool = same_primary or same_surface or primary_surface or surface_beacons

        if not pool:
            continue
        best_b = min(pool, key=lambda b: horizontal_distance((b['x'], b['y']), (pk['x'], pk['y'])))
        d = horizontal_distance((best_b['x'], best_b['y']), (pk['x'], pk['y']))
        # 若同区标准地表信标过远，允许回退到同区其他地表快速旅行点（但绝不回退到地下层信标！）
        if not pk_ug and d > max_beacon_dist:
            same_surface_all = [b for b in surface_beacons if b.get('stateId') == pk.get('stateId')]
            if same_surface_all:
                alt_b = min(same_surface_all, key=lambda b: horizontal_distance((b['x'], b['y']), (pk['x'], pk['y'])))
                alt_d = horizontal_distance((alt_b['x'], alt_b['y']), (pk['x'], pk['y']))
                if alt_d < d:
                    best_b, d = alt_b, alt_d
        if d > max_beacon_dist:
            continue
        key = (best_b['x'], best_b['y'], best_b['z'], best_b.get('name', ''))
        by_beacon.setdefault(key, {'beacon': best_b, 'packs': []})['packs'].append(pk)

    segments = []
    seg_num = 0
    # 优先输出怪物最密集的高收益信标簇
    ordered_groups = sorted(by_beacon.values(), key=lambda g: -len(g['packs']))
    for group in ordered_groups:
        b = group['beacon']
        remaining = list(group['packs'])
        while remaining:
            # 按最近邻贪心串链
            cur_xy = (b['x'], b['y'])
            chain = []
            while remaining:
                nxt = min(remaining, key=lambda p: horizontal_distance(cur_xy, (p['x'], p['y'])))
                hop = horizontal_distance(cur_xy, (nxt['x'], nxt['y']))
                if chain and hop > max_hop_dist:
                    break
                remaining.remove(nxt)
                chain.append(nxt)
                cur_xy = (nxt['x'], nxt['y'])

            if not chain:
                break

            seg_num += 1
            first_hop = horizontal_distance((b['x'], b['y']), (chain[0]['x'], chain[0]['y']))
            waypoints = [{
                'x': int(b['x']),
                'y': int(b['y']),
                'z': int(b.get('z', 0)),
                'mode': 'bike' if first_hop >= bike_leg_threshold else 'foot',
                'action': 'move',
            }]
            prev_xy = (b['x'], b['y'])
            for pk in chain:
                hop = horizontal_distance(prev_xy, (pk['x'], pk['y']))
                waypoints.append({
                    'x': int(pk['x']),
                    'y': int(pk['y']),
                    'z': 0,  # 社区官方坐标无 Z，回放时忽略 Z 差并自动沉淀补齐实测 3D Z
                    'mode': 'bike' if hop >= bike_leg_threshold else 'foot',
                    'action': 'combat',
                })
                prev_xy = (pk['x'], pk['y'])

            # 主怪种取该链中最多的怪名
            primary_monster = chain[0]['monster']
            segments.append({
                'id': f'comm_{seg_num:03d}',
                'source': 'community_coords',
                'monster': primary_monster,
                'beacon_name': b.get('name', ''),
                'start_xyz': [int(b['x']), int(b['y']), int(b.get('z', 0))],
                'end_xyz': [int(chain[-1]['x']), int(chain[-1]['y']), 0],
                'waypoints': waypoints,
            })
    return segments


def build_combined_route(
    route_name: str,
    material: str,
    monsters: list,
    official_locations: list,
    beacons: list,
    route_store: RouteStore,
) -> dict:
    """合并实机自动沉淀的完整 3D 路段与社区官方坐标规划路段，写入正式路线 JSON。"""
    monster_set = set(monsters)
    verified_segments = []

    # 1. 导入并清洗已有实机沉淀路段（修复单帧 OCR 丢位 Z 离群值）
    auto_route = route_store.load_route(RouteStore.AUTO_LEARNED_NAME)
    if auto_route and auto_route.get('segments'):
        idx = 0
        for seg in auto_route['segments']:
            if seg.get('monster') and seg['monster'] not in monster_set:
                continue
            wps = sanitize_waypoint_z_outliers(seg.get('waypoints') or [])
            if len(wps) < 2:
                continue
            idx += 1
            verified_segments.append({
                'id': f'ver_{idx:03d}',
                'source': 'recorded',
                'monster': seg.get('monster', ''),
                'start_xyz': [wps[0]['x'], wps[0]['y'], wps[0]['z']],
                'end_xyz': [wps[-1]['x'], wps[-1]['y'], wps[-1]['z']],
                'waypoints': wps,
            })

    # 2. 提取官方坐标库中对应怪种的全部刷新点（rawX/100, rawY/100 实测与游戏坐标 1:1 对齐）
    raw_pts = []
    for item in official_locations or ():
        tname = str(item.get('typeName') or '').strip()
        if tname not in monster_set:
            continue
        coord = item.get('coordinate') or {}
        if 'rawX' not in coord or 'rawY' not in coord:
            continue
        raw_pts.append({
            'monster': tname,
            'stateId': item.get('stateId'),
            'levelId': item.get('levelId'),
            'x': int(round(float(coord['rawX']) / 100.0)),
            'y': int(round(float(coord['rawY']) / 100.0)),
        })

    packs = dedupe_monster_packs(raw_pts, pack_radius=16.0)

    # 过滤掉已被实机 3D 路段覆盖的终点（35m 以内且同怪种）
    uncovered_packs = []
    for pk in packs:
        covered = False
        for vseg in verified_segments:
            if vseg.get('monster') == pk['monster'] and horizontal_distance(vseg['end_xyz'], (pk['x'], pk['y'])) <= 35.0:
                covered = True
                break
        if not covered:
            uncovered_packs.append(pk)

    comm_segments = plan_beacon_chains(uncovered_packs, beacons)
    all_segments = verified_segments + comm_segments
    saved_path = route_store.save_route(route_name, material, all_segments, append=False)
    return {
        'route_name': route_name,
        'path': str(saved_path),
        'verified_segments': len(verified_segments),
        'community_segments': len(comm_segments),
        'total_segments': len(all_segments),
        'total_combat_spots': sum(
            sum(1 for w in s['waypoints'] if w.get('action') == 'combat') for s in all_segments
        ),
    }


def build_all_preset_routes(official_locations_path: str, beacons_path: str, routes_dir: str) -> list:
    official_locations = json.loads(Path(official_locations_path).read_text(encoding='utf-8')).get('echoLocations', [])
    beacons = json.loads(Path(beacons_path).read_text(encoding='utf-8'))
    store = RouteStore(routes_dir=routes_dir)
    summaries = []
    for route_name, spec in MATERIAL_ROUTE_SPECS.items():
        summary = build_combined_route(
            route_name=route_name,
            material=spec['material'],
            monsters=spec['monsters'],
            official_locations=official_locations,
            beacons=beacons,
            route_store=store,
        )
        summaries.append(summary)
    return summaries
