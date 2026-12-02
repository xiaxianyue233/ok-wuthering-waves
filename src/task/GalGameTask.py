import re
from collections import deque
from time import monotonic

import cv2
import numpy as np

from ok import BaseTask

from src.task.task_icons import task_icon


DATE = re.compile(r"(0[1-9]|1[0-2])[/／](0[1-9]|[12]\d|3[01])(?:周[一二三四五六日])?")
REWARD_PAGES = ("限时奖励", "常驻奖励")
REWARD_PROGRESS = re.compile(r"(\d+)\s*[/／]\s*(14|15)")
LETTER_PAGE = re.compile(r"[1-9]/[1-9]")
REWARD_GOAL_ALL = "全部奖励"
REWARD_GOAL_ASTRITE = "仅星声奖励"
REWARD_GOAL_ENDING = "解锁指定结局"
ROUTE_AUTO = "自动（按剩余奖励）"
ROUTE_COUNCIL = "学生理事会（长离/学术）"
ROUTE_CLUB = "社团联合（卡提希娅/自由的旅途）"
ROUTE_ABU = "保底休整（我与阿布）"
ROUTE_CLIMBER = "单刷体魄（登山健将）"
ROUTE_INVESTOR = "单刷思维（投资战士）"
ROUTE_TYCOON = "隐藏结局：收购学院（200万徽记）"
ROUTE_IDOL = "隐藏结局：学院偶像（5万人气）"
ROUTE_TRUE = "真结局：迈向明天（全员挚友）"
SAVE_NONE = "不自动存档"
SAVE_SLOT4_NOV1 = "槽位4（11月第1周 控分分支）"
SAVE_SLOT5_NOV4 = "槽位5（11月终局前 高配分支）"
SHOREKEEPER_CHOICES = ("回到原本的世界", "我想回去", "是的")
COMPANION_CHOICES = ("什么时候离开小镇", "离开小镇", "卡提希娅", "自由的旅途", "一起旅行", "与你一起")
COUNCIL_CHOICES = ("理事会组织的学院开放日", "综合素质", "学业与逻辑", "学生理事会", "同时加入")
CLUB_CHOICES = ("社团组织的学院开放日", "自由的舞台", "加入社团联合", "社团联合", "管弦乐社", "综合素质")
BOTH_CHOICES = ("同时加入", "综合素质", "理事会组织的学院开放日", "学生理事会")
TYCOON_CHOICES = ("在天马集团之前", "先一步买下", "买下学院", "收购学院")
IDOL_CHOICES = ("个人影响力", "为学院招生", "品牌影响力", "利用自己的")
COMMON_STORY_CHOICES = (
    "之前在列车", "在列车上", "昨天在列车", "昨天在火车", "昨天在电车",
    "休息一下再回去", "洛可可帮忙",
    "回家吧", "返回标题", "返回首页", "返回主界面",
)
STORY_CHOICES = (*COMMON_STORY_CHOICES, *SHOREKEEPER_CHOICES, *COUNCIL_CHOICES)
ENDING_HEADERS = ("故事结局", "相伴结局", "专属结局", "隐藏结局", "结局：", "自由的旅途", "焰火的温度", "迈向明天", "学院偶像", "我与阿布")
CLUB_WEEKEND_PRIORITY = ("操场", "社团联合", "海滨", "中央广场")
ALL_BOND_ROOMS = (
    "操场", "学生理事会", "社团联合", "理科教室", "文科教室",
    "中央广场", "家庭餐厅", "学院商店", "外事联络中心", "海滨",
)
BOND_LEVELS = ("初遇", "熟识", "相知", "挚友")
COURSES = {
    "理科教室": ("课堂助教", "进阶理科课", "理科课程"),
    "文科教室": ("进阶文科课", "文科课程", "艺术创作"),
    "操场": ("体能训练", "协助训练", "日常锻炼"),
    "家庭餐厅": ("前台收银", "点单服务"),
    "中央广场": ("校园清洁",),
    "学院商店": ("店员帮忙", "商品销售", "货物整理"),
    "外事联络中心": ("赞助洽谈", "物资采购"),
    "学生理事会": ("学院宣传", "文书处理"),
    "社团联合": ("活动统筹", "活动运营", "协助训练"),
    "海滨": ("滨海采风",),
}
OUTINGS = (
    "礼堂", "教学楼", "入学报到", "报到", "百年校庆", "期末综合测验", "期末测验", "预选赛", "暑期作战",
    "检定考试", "成人礼庆典", "成人礼", "全国大赛", "最终考察", "毕业典礼",
)
EXAM_ANSWERS = {
    (7, 1): (r"判断.*(?:感受|立场)", r"斜边的平方", r"(?:两者|二者|都).*(?:一样|相同|相等)"),
    (7, 2): (r"弦乐器", r"表达.*(?:情感|思想)", r"(?:舞台|表演).*(?:生动|统一|完整)"),
    (9, 2): (r"^4倍$", r"^25$", r"^28$"),
    (9, 3): (r"竖琴", r"明暗关系", r"低音提琴"),
    (11, 26): (r"入射角", r"一手.*二手|一次资料.*二次资料"),
    (11, 27): (r"音高.*音量|声音的高低.*声音的大小", r"打击乐器"),
}


class GalGameTask(BaseTask):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "3.8 GalGame"
        self.description = (
            "从「推荐活动」或「第二索拉：未名之梦」活动页/当前旅程开始，自动推进学期、"
            "按目标路线完成结局并领取全部活动奖励（含卡提希娅相伴结局等常驻奖励）。仅支持简体中文。"
        )
        self.group_name = "Daily Activities"
        self.group_icon = task_icon("category-daily")
        self.supported_languages = ["zh_CN"]
        self.default_config = {
            "奖励目标": REWARD_GOAL_ALL,
            "路线偏好": ROUTE_AUTO,
            "节点自动存档": SAVE_NONE,
        }
        self.config_description = {
            "奖励目标": "全部奖励：完成限时14/14与常驻15/15；仅星声奖励：仅清空星声任务；解锁指定结局：跑完当前周目直至目标结局达成。",
            "路线偏好": "自动模式按未完成常驻奖励选路；也可指定保底/单属性/200万收购/5万人气/全员挚友真结局等画廊路线。",
            "节点自动存档": "在关键周一自动存入空闲槽位（槽位4/槽位5），便于读档快速刷取分支结局而不覆盖原有存档。",
        }
        self.config_type = {
            "奖励目标": {
                "type": "drop_down",
                "options": [REWARD_GOAL_ALL, REWARD_GOAL_ASTRITE, REWARD_GOAL_ENDING],
            },
            "路线偏好": {
                "type": "drop_down",
                "options": [
                    ROUTE_AUTO, ROUTE_CLUB, ROUTE_COUNCIL,
                    ROUTE_ABU, ROUTE_CLIMBER, ROUTE_INVESTOR,
                    ROUTE_TYCOON, ROUTE_IDOL, ROUTE_TRUE,
                ],
            },
            "节点自动存档": {
                "type": "drop_down",
                "options": [SAVE_NONE, SAVE_SLOT4_NOV1, SAVE_SLOT5_NOV4],
            },
        }

    def _cfg(self, key, default):
        cfg = getattr(self, "config", None)
        return cfg.get(key, default) if isinstance(cfg, dict) else default

    def _is_ending_goal(self):
        return self._cfg("奖励目标", REWARD_GOAL_ALL) == REWARD_GOAL_ENDING

    def _target_route(self):
        pref = self._cfg("路线偏好", ROUTE_AUTO)
        mapping = {
            ROUTE_CLUB: "club",
            ROUTE_COUNCIL: "council",
            ROUTE_ABU: "abu",
            ROUTE_CLIMBER: "climber",
            ROUTE_INVESTOR: "investor",
            ROUTE_TYCOON: "tycoon",
            ROUTE_IDOL: "idol",
            ROUTE_TRUE: "true",
        }
        if pref in mapping:
            return mapping[pref]
        if self._need_cartethyia_ending and not self._need_council_ending:
            return "club"
        return "council"

    def _is_low_stat_route(self):
        return self._target_route() in ("abu", "climber", "investor")

    def _is_all_bond_route(self):
        return self._target_route() in ("tycoon", "idol", "true")

    def _want_shorekeeper_ending(self):
        route = self._target_route()
        if route in ("club", "abu", "climber", "investor", "tycoon", "idol", "true"):
            return False
        if self._rewards_inspected:
            return bool(self._need_shorekeeper_ending)
        return not self._need_cartethyia_ending

    def _story_choices(self):
        route = self._target_route()
        if route == "club":
            route_choices = CLUB_CHOICES
        elif route == "tycoon":
            route_choices = (*TYCOON_CHOICES, *BOTH_CHOICES)
        elif route == "idol":
            route_choices = (*IDOL_CHOICES, *BOTH_CHOICES)
        elif route == "true":
            route_choices = BOTH_CHOICES
        elif route in ("abu", "climber", "investor"):
            route_choices = ()
        else:
            route_choices = (*TYCOON_CHOICES, *COUNCIL_CHOICES)
        if self._want_shorekeeper_ending():
            return (*SHOREKEEPER_CHOICES, *route_choices, *COMMON_STORY_CHOICES)
        if route in ("tycoon", "idol", "true"):
            return (*route_choices, "什么时候离开小镇", "离开小镇", *COMMON_STORY_CHOICES)
        return (*route_choices, *COMPANION_CHOICES, *COMMON_STORY_CHOICES)

    def _read(self):
        self.next_frame()
        return self.ocr(0, 0, 1, .987)

    def _label(self, boxes, label, region=(0, 0, 1, 1), *, contains=False):
        x1, y1, x2, y2 = region
        for box in boxes:
            x, y = box.center()
            text = re.sub(r"\s+", "", box.name)
            if (x1 <= x / self.width <= x2 and y1 <= y / self.height <= y2
                    and (label in text if contains else label == text)):
                return box
        return None

    def _event_overview(self, boxes):
        return (self._label(boxes, "前往「第二索拉学院」", (.68, .84, .99, .97), contains=True)
                or self._label(boxes, "第二索拉学院", (.68, .84, .99, .97), contains=True))

    def _event_tab(self, boxes):
        if self._event_overview(boxes):
            return None
        if self._label(boxes, "推荐活动", (0, 0, .2, .12), contains=True):
            return self._label(boxes, "第二索拉", (.05, .14, .24, .92), contains=True)
        return None

    def _lobby(self, boxes):
        return self._label(boxes, "开始新学期", (.65, .55, .98, .96))

    def _on_map(self, boxes):
        return bool(self._label(boxes, "背包", (.48, .02, .66, .13), contains=True)
                    or self._label(boxes, "角色档案", (.35, .02, .52, .13), contains=True))

    def _date(self, boxes):
        for box in boxes:
            if box.x < .14 * self.width and box.y < .12 * self.height:
                if match := DATE.fullmatch(box.name.replace(" ", "")):
                    return tuple(map(int, match.groups()))
        return None

    def _resume_state(self, boxes):
        return (
            self._event_overview(boxes) or self._event_tab(boxes)
            or self._lobby(boxes) or self._settings(boxes) or self._date(boxes) or self._dialogue_panel(boxes)
            or self._confirm_event(boxes) or self._study_focus(boxes) or self._full_choice(boxes)
            or self._label(boxes, "是否快速跳过剧情", (.23, .3, .8, .58), contains=True)
            or self._label(boxes, "好感度提升", (.25, .24, .55, .36), contains=True)
            or self._label(boxes, "新增物品", (.06, .2, .33, .4), contains=True)
            or self._label(boxes, "属性提升", (.35, .26, .65, .39))
            or self._label(boxes, "本月总结", (.16, .03, .42, .14))
            or self._schedule_save(boxes)
            or self._commission_offer(boxes)
            or self._attribute_check(boxes)
            or self._attribute_result(boxes)
            or self._lottery_screen(boxes)
            or self._label(boxes, "吱吱抽赏", (0, 0, .35, .15), contains=True)
            or self._label(boxes, "向左滑动刮开", (.2, .4, .8, .9), contains=True)
            or self._label(boxes, "再来一张", (.3, .7, .9, .98), contains=True)
            or self._label(boxes, "进行刮奖", (.2, .3, .8, .7), contains=True)
            or self._pending_shop_cancel(boxes)
            or self._shop_screen(boxes)
            or self._label(boxes, "「理科课程」", (.2, .34, .8, .59), contains=True)
            or self._forum(boxes)
            or self._paper_choice(boxes)
            or self._label(boxes, "课题清单", (0, 0, .2, .12), contains=True)
            or self._label(boxes, "角色档案", (0, 0, .2, .12), contains=True)
            or self._label(boxes, "好友簿", (.05, .08, .2, .18), contains=True)
            or self._label(boxes, "学生证", (.05, .08, .2, .18), contains=True)
            or self._label(boxes, "档案管理", (0, 0, .2, .12), contains=True)
            or any(self._label(boxes, title, (0, 0, .2, .13)) for title in REWARD_PAGES)
            or any(self._label(boxes, tag, (.14, .05, .86, .65), contains=True) for tag in ENDING_HEADERS)
            or self._label(boxes, "结束", (.83, .9, .97, .98))
            or self._letter(boxes)
            or self._envelope(boxes)
            or self._black_narration(boxes)
            or bool(self.ocr(.78, .05, .83, .11, match="Tab"))
        )

    def _confirm_event(self, boxes):
        prompts = ("是否外出", "选择该方向后", "是否开始执行", "是否开始日程", "是否执行日程",
                   "将结束今日的地图探索", "是否仍要继续接取")
        if self._starting_semester:
            prompts += ("是否开始新学期", "是否开启新学期")
        if any(self._label(boxes, label, (.2, .34, .8, .59), contains=True) for label in prompts):
            return self._label(boxes, "确认", (.61, .75, .8, .9))
        return None

    def _study_focus(self, boxes):
        if not self._label(boxes, "学业的追求与逻辑的锻炼", (.46, .28, .92, .44), contains=True):
            return None
        focus = self._label(boxes, "综合素质的全面成长与发展", (.46, .68, .92, .84), contains=True)
        locked = self._label(boxes, "后解锁", (.46, .81, .92, .95), contains=True)
        if focus and not locked:
            return focus
        return self._label(boxes, "学业的追求与逻辑的锻炼", (.46, .28, .92, .44), contains=True)

    def _forum(self, boxes):
        return self._label(boxes, "SOLAR-X", (.12, .045, .29, .1), contains=True)

    def _is_full_option_unlocked(self, option):
        _, y = option.center()
        half = round(.009 * self.height)
        fill = self.frame[y - half:y + half, round(.54 * self.width):round(.575 * self.width)]
        return fill.size > 0 and float(np.mean(fill)) > 165

    def _pick_choice(self, options, selected, date=None, *, check_unlocked=False):
        if answer := self._exam_answer(options, date):
            return answer
        route = self._target_route()
        avoid = ["开启下一周目", "开启新周目"]
        if not self._want_shorekeeper_ending():
            avoid.extend(("回到原本的世界", "我想回去"))
        if route == "club":
            avoid.extend(("同时加入", "加入学生理事会", "理事会组织的学院开放日"))
        elif route == "tycoon":
            avoid.extend(("个人影响力", "为学院招生", "品牌影响力"))
        elif route == "idol":
            avoid.extend(("先一步买下", "买下学院", "收购学院", "在天马集团之前"))
        elif route in ("true", "abu", "climber", "investor"):
            avoid.extend(("先一步买下", "买下学院", "收购学院", "在天马集团之前", "个人影响力", "为学院招生", "品牌影响力"))
        for title in self._story_choices():
            if option := self._label(options, title, contains=True):
                if any(bad in option.name for bad in avoid):
                    continue
                if not check_unlocked or self._is_full_option_unlocked(option):
                    return option
        if avoid and selected and any(bad in selected.name for bad in avoid):
            for option in options:
                if any(bad in option.name for bad in (*avoid, "后解锁", "仅限")):
                    continue
                if not check_unlocked or self._is_full_option_unlocked(option):
                    return option
        return selected

    def _full_choice(self, boxes):
        if (self._on_map(boxes)
                or self._label(boxes, "阶段目标", (.72, .11, .91, .22), contains=True)):
            return None
        key = self._label(boxes, "F", (.4, .28, .53, .88))
        options = [b for b in boxes if .57 < b.x / self.width < .88
                   and .28 < b.center()[1] / self.height < .9
                   and re.search(r"[\u4e00-\u9fff\d]", b.name)]
        if not options:
            return None
        selected = self._selected_choice(options, key, .422, .45, .052)
        if not selected:
            return None
        return self._pick_choice(options, selected, self._date(boxes), check_unlocked=True)

    def _letter(self, boxes):
        return any(.47 < b.center()[0] / self.width < .53 and .875 < b.center()[1] / self.height < .93
                   and LETTER_PAGE.fullmatch(b.name) for b in boxes)

    def _envelope(self, boxes):
        return (self._label(boxes, "致:", (.18, .22, .38, .33), contains=True)
                or self._label(boxes, "致：", (.18, .22, .38, .33), contains=True))

    def _black_narration(self, boxes):
        if np.mean(self.frame) >= 25:
            return False
        return any(.15 < b.center()[0] / self.width < .85 and .3 < b.center()[1] / self.height < .7
                   and re.search(r"[\u4e00-\u9fff]", b.name) for b in boxes)

    def _commission_offer(self, boxes):
        if (self._label(boxes, "委托", (.3, .13, .5, .24), contains=True)
                or self._label(boxes, "接取条件", (.2, .17, .85, .75))):
            return self._label(boxes, "接取委托", (.5, .85, .8, .97))
        return None

    def _commission_unmet(self, boxes):
        for box in boxes:
            x, y = box.center()
            if .38 < x / self.width < .88 and .45 < y / self.height < .6:
                if match := re.fullmatch(r"(\d+)\s*[/／]\s*(\d+)", box.name.replace(" ", "")):
                    if int(match[1]) < int(match[2]):
                        return True
        return False

    def _attribute_check(self, boxes):
        if not self._label(boxes, "我的属性", (.81, .105, .96, .19), contains=True):
            return None
        options = [b for b in boxes if .14 < b.x / self.width < .435
                   and .62 < b.center()[1] / self.height < .891
                   and re.search(r"[\u4e00-\u9fff]", b.name)]
        for phrase in ("推理", "知识", "思考"):
            if option := self._label(options, phrase, contains=True):
                return option
        key = self._label(boxes, "F", (.126, .61, .195, .9))
        selected = self._selected_choice(options, key, .175, .197, .05)
        return selected or next(iter(options), None)

    def _attribute_result(self, boxes):
        button = self._label(boxes, "完成", (.43, .805, .58, .91))
        if button:
            paper = self.frame[round(.49 * self.height):round(.74 * self.height),
                               round(.38 * self.width):round(.64 * self.width)]
            if np.mean(paper > 180) > .78:
                return button
        return None

    def _lottery_screen(self, boxes):
        return self._label(boxes, "特别刮奖", (.76, .115, .995, .2), contains=True)

    def _shop_screen(self, boxes):
        return (self._label(boxes, "学院商店", (0, 0, .2, .12))
                and self._label(boxes, "商店刷新", (.85, .14, .99, .22), contains=True))

    def _pending_shop_cancel(self, boxes):
        if any("学院徽记" in b.name for b in boxes) and any("确认购买" in b.name for b in boxes):
            return self._label(boxes, "取消", (.10, .65, .55, .94))

    def _gift_week(self):
        month, day = self._active_date or (1, 1)
        return (sum((31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[:month - 1]) + day) // 7

    def _buy_partner_gifts(self):
        for _ in range(6):
            # Purchased cards move to the end of the grid.
            self.click(.30, .39, after_sleep=.38)
            boxes = self._read()
            if not self._label(boxes, "赠送礼物", (.74, .33, .96, .4), contains=True):
                break
            buy = self._label(boxes, "购买", (.75, .84, .96, .95))
            if not buy:
                break
            self.click(buy, after_sleep=.85)
            boxes = self._read()
            confirm = self._label(boxes, "确认", (.60, .75, .79, .90))
            if confirm:
                self.click(confirm, after_sleep=1)
                boxes = self._read()
            if not self._shop_screen(boxes):
                self.sleep(.45)
                boxes = self._read()
            if ok := self._label(boxes, "确定", (.38, .74, .62, .92)):
                self.click(ok, after_sleep=.75)
            elif not self._shop_screen(boxes):
                break
        self._gift_shop_week = self._gift_week()
        self.click(.954, .068, after_sleep=.75)

    def _give_partner_gifts(self, room, boxes):
        key = (self._active_date, room)
        if key in self._gift_visits or self._friend_levels.get(room) == 3 or self._bond_progress_full(boxes):
            return False
        btn = self._label(boxes, "赠送礼物", (.19, .29, .40, .48), contains=True)
        if not btn:
            return False
        self._gift_visits.add(key)
        self.click(btn, after_sleep=.75)
        gift_count = 1
        for box in boxes:
            if .80 < box.x / self.width < .92 and .15 < box.y / self.height < .22:
                if match := re.search(r"(\d+)\s*[/／]\s*(\d+)", box.name):
                    gift_count = max(1, (int(match[2]) - int(match[1]) + 9) // 10)
                    break
        for _ in range(gift_count):
            bag = self._read()
            if not self._label(bag, "角色礼物", (.49, .18, .70, .3), contains=True):
                return True
            use = self._label(bag, "使用", (.68, .81, .91, .95))
            if not use:
                break
            preferences = self._preferred_gifts.get(room)
            if preferences and self._bond_sweep:
                frame = cv2.resize(self.frame, (960, 540))
                grid = frame[157:433, 278:614]
                score, location = -1, None
                for template in preferences:
                    for size in (37, 41, 45):
                        needle = cv2.resize(template, (size, size))
                        matches = cv2.matchTemplate(grid, needle, cv2.TM_CCOEFF_NORMED)
                        _, value, _, pos = cv2.minMaxLoc(matches)
                        if value > score:
                            score = value
                            location = ((278 + pos[0] + size / 2) / 960,
                                        (157 + pos[1] + size / 2) / 540)
                if score < .78:
                    break
                self.click(*location, after_sleep=.35)
                self.log_info(f"为{self._room_partners.get(room)}选中喜好礼物，匹配度 {score:.2f}")
            self.click(use, after_sleep=.75)
        self.click(.954, .067, after_sleep=.75)
        self._room_attempts[room] = 0
        return True

    def _buy_in_shop(self, boxes):
        slots = ((.30, .68), (.30, .40), (.42, .40), (.54, .40), (.66, .40))
        if self._shop_buys < 3:
            self.click(*slots[self._shop_buys % len(slots)], after_sleep=.35)
            updated = self._read()
            if buy := self._label(updated, "购买", (.75, .84, .95, .94)):
                self.click(buy, after_sleep=.7)
                popup = self._read()
                if confirm := (self._label(popup, "确认", (.43, .7, .8, .92))
                               or self._label(popup, "确定", (.32, .69, .72, .96))):
                    self.click(confirm, after_sleep=.6)
                elif (self._label(popup, "获得", (.4, .18, .6, .4))
                      or self._label(popup, "点击空白处继续", (.36, .82, .64, .96))):
                    self.click(.5, .89, after_sleep=.5)
                self._shop_buys += 1
                return
            self._need_shop_buy = False
        self._need_shop_buy = False
        self.click(.954, .067, after_sleep=.65)

    def _play_lottery(self):
        icon = self.frame[round(.044 * self.height):round(.091 * self.height),
                          round(.788 * self.width):round(.833 * self.width)]
        hue, saturation, value = cv2.split(cv2.cvtColor(icon, cv2.COLOR_BGR2HSV))
        colored = (saturation > 115) & (value > 150)
        if np.mean(colored) < .03:
            self.sleep(.5)
            return
        # The balance switches from a red ticket to a gold coin after the last free draw.
        if np.mean(colored & ((hue < 10) | (hue > 170))) < .02:
            self._finished_lottery = True
            self.click(.942, .067, after_sleep=.75)
            return
        digits = self.ocr(.827, .038, .896, .103, match=re.compile(r"^[1-9]\d?$"), target_height=1440)
        if digits:
            index = self._lottery_index % 28
            self._lottery_index += 1
            self.click(.231 + .0683 * (index % 7), .38 + .121 * (index // 7), after_sleep=.85)
        else:
            self.sleep(.5)

    def _paper_choice(self, boxes):
        if (self._on_map(boxes)
                or self._label(boxes, "阶段目标", (.72, .11, .91, .22), contains=True)):
            return None
        key = self._label(boxes, "F", (.7, .5, .755, .88))
        choices = [b for b in boxes if .28 < b.x / self.width < .67
                   and .53 < b.center()[1] / self.height < .88
                   and re.search(r"[\u4e00-\u9fff\d]", b.name)]
        selected = self._selected_choice(choices, key, .271, .286, .047)
        if selected:
            return self._exam_answer(choices, self._date(boxes)) or selected
        return None

    def _selected_choice(self, options, key, left, right, half_height):
        if key:
            return next((b for b in options
                         if abs(b.center()[1] - key.center()[1]) < .026 * self.height), None)
        if len(options) < 2:
            return None
        x1, x2 = round(left * self.width), round(right * self.width)
        half = round(half_height * self.height)
        for option in options:
            _, y = option.center()
            hsv = cv2.cvtColor(self.frame[y - half:y + half, x1:x2], cv2.COLOR_BGR2HSV)
            gold = (hsv[:, :, 0] > 18) & (hsv[:, :, 0] < 40) & (hsv[:, :, 1] > 80) & (hsv[:, :, 2] > 215)
            if np.mean(np.any(gold, axis=1)) > .55:
                return option
        return None

    def _exam_answer(self, options, date):
        for pattern in EXAM_ANSWERS.get(date or self._active_date, ()):
            if answer := next((b for b in options if re.search(pattern, b.name)), None):
                return answer
        return None

    def _dialogue_panel(self, boxes):
        frame = self.frame
        panel = frame[round(.95 * self.height):round(.975 * self.height),
                      round(.755 * self.width):round(.785 * self.width)]
        levels = panel.mean(axis=2)
        return (np.mean(levels > 155) > .70 and np.mean(levels < 90) > .015
                and any(.24 < b.x / self.width < .76 and .85 < b.center()[1] / self.height < .94
                        and re.search(r"[\u4e00-\u9fff]", b.name) for b in boxes))

    def reset_to_start(self):
        # The activity's current journey is the baseline, including in-progress saves.
        self._claim_log = {}
        self._astrite_remaining = {}
        self._pending_rewards = {}
        self._pending_reward_names = {}
        self._rewards_inspected = False
        self._need_cartethyia_ending = False
        self._need_shorekeeper_ending = False
        self._need_council_ending = False
        self._need_shop_buy = False
        self._shop_buys = 0
        self._friend_levels = {}
        self._room_partners = {}
        self._preferred_gifts = {}
        self._invite_rooms = {}
        self._reward_checkpoints = set()
        self._story_ending = False
        self._schedule_tabs = {}
        self._active_date = None
        self._starting_semester = False
        self._finished_lottery = False
        self._lottery_index = 0
        self._skipped_commissions = set()
        self._too_tired_rooms = set()
        self._room_attempts = {}
        self._map_pan_index = 0
        self._cartethyia_room = "操场"
        self._bond_quest_room = None
        self._bond_checked_date = None
        self._room_init_checked = False
        self._current_room = None
        self._ending_completed = False
        self._bond_sweep = False
        self._rest_after_sweep = False
        self._gift_shop_week = None
        self._book_checked_date = None
        self._gift_visits = set()
        self._gift_shop_pans = 0
        self._auto_saved = False
        self._last_popularity = None
        self._ordered_service_done = False
        self._map_bounced_date = None

    def _save_slot_target(self):
        opt = self._cfg("节点自动存档", SAVE_NONE)
        if opt == SAVE_SLOT4_NOV1:
            return (11, 4), (.30, .64)
        if opt == SAVE_SLOT5_NOV4:
            return (11, 18), (.70, .64)
        return None

    def _do_auto_save(self, slot_xy):
        self.log_info(f"触发节点自动存档至槽位坐标 {slot_xy}")
        self.click(.954, .067, after_sleep=.8)
        boxes = self.wait_until(lambda: (b if self._settings(b := self._read()) else None), time_out=3.5)
        if not boxes:
            return False
        save_btn = self._label(boxes, "档案存储", (.30, .80, .46, .94), contains=True)
        if not save_btn:
            self.click(.954, .067, after_sleep=.7)
            return False
        self.click(save_btn, after_sleep=.9)
        if self.wait_until(lambda: self._label(self._read(), "档案管理", (0, 0, .2, .12), contains=True), time_out=3.5):
            self.click(*slot_xy, after_sleep=.8)
            popup = self._read()
            if confirm := (self._label(popup, "确认", (.43, .65, .80, .92))
                           or self._label(popup, "确定", (.32, .65, .75, .96))):
                self.click(confirm, after_sleep=.8)
            self._auto_saved = True
            self.log_info("节点自动存档完成")
            self.click(.954, .067, after_sleep=.8)
        if self._settings(self._read()):
            self.click(.954, .067, after_sleep=.8)
        return True

    def verify_start_state(self):
        return bool(self.wait_until(lambda: self._resume_state(self._read()), time_out=8))

    def _audit_true_ending(self):
        boxes = self._read()
        if not self._settings(boxes):
            self.click(.902, .068, after_sleep=.85)
        self.click(.087, .80, after_sleep=.85)
        counts = {}
        unlocked = False
        for title, total in (("故事结局", 12), ("日常留影", 55)):
            boxes = self._read()
            tab = self._label(boxes, title, (.03, .15, .23, .36), contains=True)
            if not tab:
                raise RuntimeError(f"学院画廊未显示{title}分页")
            self.click(tab, after_sleep=.6)
            boxes = self._read()
            progress = next((m for b in boxes if .22 < b.x / self.width < .45
                             and b.center()[1] > .87 * self.height
                             and (m := re.search(rf"(\d+)\s*[/／]\s*{total}(?!\d)", b.name))), None)
            if not progress:
                raise RuntimeError(f"未能读取画廊{title}计数")
            counts[title] = f"{progress[1]}/{total}"
            if title == "故事结局":
                unlocked = int(progress[1]) == total or bool(self._label(
                    boxes, "迈向明天", (.23, .15, .95, .86), contains=True))
        self.click(.954, .068, after_sleep=.7)
        self.click(.954, .068, after_sleep=.7)
        self._ending_completed = unlocked
        result = {"状态": "迈向明天已解锁" if unlocked else "迈向明天仍未解锁", **counts}
        self.log_info(f"学院画廊实测 {result}")
        return result

    def _reward_page(self, title):
        return self.ocr(.035, .035, .18, .09, match=title)

    def _settings(self, boxes):
        return self._label(boxes, "设置", (.79, .03, .92, .11)) and self._label(
            boxes, "退出游戏", (.52, .81, .71, .94))

    def _reward_counts(self, boxes):
        for box in boxes:
            if box.x < .15 * self.width and (match := REWARD_PROGRESS.fullmatch(box.name)):
                earned, total = map(int, match.groups())
                self._claim_log[REWARD_PAGES[total - 14]] = f"{earned}/{total}"

    def _all_rewards_earned(self):
        goal = self._cfg("奖励目标", REWARD_GOAL_ALL)
        if goal == REWARD_GOAL_ENDING:
            return self._ending_completed
        if goal == REWARD_GOAL_ASTRITE:
            return (len(self._astrite_remaining) == len(REWARD_PAGES)
                    and all(count == 0 for count in self._astrite_remaining.values()))
        if (len(self._pending_rewards) < len(REWARD_PAGES)
                or any(count > 0 for count in self._pending_rewards.values())):
            return False
        for title in REWARD_PAGES:
            if progress := self._claim_log.get(title):
                if match := REWARD_PROGRESS.fullmatch(progress):
                    if int(match[1]) < int(match[2]):
                        return False
        return True

    def _row_has_astrite(self, cy):
        y1 = max(0, round(cy - .045 * self.height))
        y2 = min(self.height, round(cy + .045 * self.height))
        roi = self.frame[y1:y2, round(.655 * self.width):round(.712 * self.width)]
        if roi.size == 0:
            return False
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        astrite = (hsv[:, :, 0] >= 92) & (hsv[:, :, 0] <= 122) & (hsv[:, :, 1] >= 40) & (hsv[:, :, 2] >= 150)
        return float(np.mean(astrite)) > .03

    def _inspect_reward_tasks(self, title, boxes):
        max_y = .80 if title == "限时奖励" else .92
        rows = [b for b in boxes if .80 < b.center()[0] / self.width < .95
                and .15 < b.center()[1] / self.height < max_y and "进行中" in b.name]
        task_texts = []
        for row in rows:
            ry = row.center()[1]
            titles = [b.name for b in boxes if .35 < b.center()[0] / self.width < .75
                      and abs(b.center()[1] - ry) < .05 * self.height
                      and re.search(r"[\u4e00-\u9fff]", b.name)]
            if titles:
                task_texts.append("".join(titles))
        self._pending_rewards[title] = len(rows)
        self._pending_reward_names[title] = task_texts
        if title == "限时奖励":
            self._need_shop_buy = bool(self._label(boxes, "累计购买商品", (.35, .15, .75, .80), contains=True))
        elif title == "常驻奖励":
            self._rewards_inspected = True
            self._need_cartethyia_ending = any(("卡提希娅" in t or "自由的旅途" in t) for t in task_texts)
            self._need_shorekeeper_ending = any(("真实" in t or "专属结局" in t) for t in task_texts)
            self._need_council_ending = any(("长离" in t or "焰火的温度" in t) for t in task_texts)
        self.log_info(f"{title} 进行中任务({len(rows)}): {', '.join(task_texts) if task_texts else '无'}")
        return sum(1 for row in rows if self._row_has_astrite(row.center()[1]))

    def _claim_rewards(self, title, button):
        opened = False
        for attempt in range(3):
            if attempt > 0:
                boxes = self._read()
                if self._label(boxes, "档案管理", (0, 0, .2, .12), contains=True):
                    self.click(.954, .068, after_sleep=.65)
                    boxes = self._read()
                elif self._tutorial(boxes):
                    boxes = self._read()
                button = self._label(boxes, title, (0, .42, .2, .9)) or button
            self.click(button, after_sleep=.55)
            if self.wait_until(lambda: self._reward_page(title), time_out=2.5):
                opened = True
                break
        if not opened:
            raise RuntimeError(f"无法打开{title}。")

        for _ in range(8):
            boxes = self._read()
            if (self._label(boxes, "获得", (.45, .19, .55, .36)) or
                    self._label(boxes, "点击空白处继续", (.36, .82, .64, .96))):
                self.click(.5, .89, after_sleep=.5)
                continue
            if claim := self._label(boxes, "领取奖励", (.81, .13, .95, .95)):
                self.click(claim, after_sleep=.65)
                continue
            if not self._label(boxes, title, (0, 0, .2, .13)):
                self.sleep(.4)
                continue
            status = self.ocr(.8, .175, .95, .29)
            roi = self.frame[round(.19 * self.height):round(.27 * self.height),
                             round(.84 * self.width):round(.92 * self.width)]
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            checked = np.mean((hsv[:, :, 0] >= 35) & (hsv[:, :, 0] <= 75)
                              & (hsv[:, :, 1] > 80) & (hsv[:, :, 2] > 150)) > .015
            if not checked and not any(re.search(r"进行中|已领取|已完成", b.name) for b in status):
                self.sleep(.4)
                continue
            self._astrite_remaining[title] = self._inspect_reward_tasks(title, boxes)
            # Available tasks sort first, and one button claims all on that page.
            self.click(.954, .067, after_sleep=.7)
            return
        raise RuntimeError(f"无法确认{title}的领取状态。")

    def _collect_rewards(self, boxes, parent):
        self._reward_counts(boxes)
        for title in REWARD_PAGES:
            button = self._label(boxes, title, (0, .42, .2, .9))
            if button:
                self._claim_rewards(title, button)
                boxes = None
                for _ in range(3):
                    boxes = self.wait_until(lambda: (frame if parent(frame := self._read())
                                                     else None), time_out=2.5)
                    if boxes:
                        self.sleep(.35)
                        settled = self._read()
                        if parent(settled):
                            boxes = settled
                        break
                    if self._reward_page(title):
                        self.click(.954, .067, after_sleep=.7)
                if not boxes:
                    raise RuntimeError("领取奖励后无法返回活动菜单。")
        self._reward_counts(boxes)
        if self._claim_log:
            self.info_set("奖励进度", dict(self._claim_log))
            self.log_info(
                f"当前奖励进度 {dict(self._claim_log)} | 路线={self._target_route()} | "
                f"守岸人分支={self._want_shorekeeper_ending()}"
            )
        return boxes

    def _dialogue(self, boxes):
        if self._label(boxes, "是否快速跳过剧情", (.23, .3, .8, .58), contains=True):
            if self._label(boxes, "本次登录不再提醒"):
                self.click(.431, .492, after_sleep=.12)
            self.click(.694, .832, after_sleep=.6)
            return True
        if any(self._label(boxes, label, (.83, .9, .97, .98)) for label in ("结束", "下一页")):
            self.click(.894, .872, after_sleep=.6)
            return True
        options = [b for b in boxes if b.x > .67 * self.width
                   and .25 < b.y / self.height < .75 and re.search(r"[\u4e00-\u9fff]", b.name)]
        key = self._label(boxes, "F", (.65, .25, .7, .76))
        panel = self._dialogue_panel(boxes)
        has_story_hud = bool(self.ocr(.78, .05, .83, .11, match="Tab")) if (options or not panel) else False
        if options and (key or has_story_hud):
            choice = self._pick_choice(options, options[0], self._date(boxes), check_unlocked=False)
            self.click(choice, after_sleep=.65)
            return True
        if self._label(boxes, "长按加速", (.83, .88, 1, .98), contains=True):
            self.click(.954, .068, after_sleep=.55)
            return True
        if self._black_narration(boxes):
            self.click(.954, .068, after_sleep=.55)
            return True
        if panel:
            self.click(.77, .955, after_sleep=.45)
            return True
        if has_story_hud:
            self.click(.954, .068, after_sleep=.55)
            return True
        return False

    def _map_marker(self, boxes):
        # Red exclamation badges are map events. OCR supplies the map context,
        # while the icon remains readable when a building label is obscured.
        frame = self.frame
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        hue, saturation, value = cv2.split(hsv)
        mask = ((hue < 8) | (hue > 170)) & (saturation > 145) & (value > 175)
        _, _, stats, centers = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
        directions = ()
        for (x, y, w, h, area), (cx, cy) in zip(stats[1:], centers[1:]):
            rx, ry = cx / self.width, cy / self.height
            if not (.025 < rx < .985 and .07 < ry < .96
                    and .011 < w / self.width < .042 and .018 < h / self.height < .07
                    and .58 < w / h < 1.45 and area > .35 * w * h):
                continue
            red_icon = hsv[y:y + h, x:x + w]
            white = (red_icon[:, :, 1] < 65) & (red_icon[:, :, 2] > 195)
            if np.count_nonzero(white) <= .07 * w * h:
                continue
            if rx > .70 and ry < .50:
                if w / self.width >= .018 and ry < .14:
                    directions = ("w", "d") if rx > .80 else ("w",)
                continue
            for box in boxes:
                tx, ty = box.center()
                if (tx / self.width > .70 and ty / self.height < .50) or (tx / self.width < .22 and ty / self.height > .52):
                    continue
                if any(word in box.name for word in (
                    "阶段目标", "最终考察", "距离", "还有", "知识", "思考", "艺术", "体魄",
                    "情感", "人气", "资金", "好友", "背包", "档案", "周六", "周日", "回家", "外出",
                )):
                    continue
                if (0 < cx - tx < .09 * self.width and 0 < ty - cy < .065 * self.height
                        and 2 <= len(box.name) <= 10 and re.search(r"[\u4e00-\u9fff]", box.name)):
                    return box, ()
            if w / self.width >= .018:
                horizontal = "a" if rx < .22 else "d" if rx > .84 else ""
                vertical = "w" if ry < .185 else "s" if ry > .865 else ""
                if horizontal or vertical:
                    directions = tuple(horizontal + vertical)
        return None, directions

    def _enter_location(self, location):
        self._map_pan_index = 0
        if self._target_route() == "true" and location.name.strip() in COURSES:
            room = location.name.strip()
            key = ("map", room)
            self._room_attempts[key] = self._room_attempts.get(key, 0) + 1
            if self._room_attempts[key] >= 2:
                self._too_tired_rooms.add(room)
        self.click(location, after_sleep=.75)
        boxes = self._read()
        if self._on_map(boxes):
            same = self._label(boxes, location.name, (.06, .2, .93, .97))
            if same:
                x, y = same.center()
                self.click(int(x - .02 * self.width), int(y - .11 * self.height), after_sleep=.65)
                if (self._target_route() == "true" and location.name in COURSES
                        and self._on_map(self._read())):
                    self._too_tired_rooms.add(location.name)
                    self.log_info(f"{location.name} 当前无法进入，改选其他地点")

    def _tutorial(self, boxes):
        if direction := self._label(boxes, "前往【", (.1, .2, .9, .79), contains=True):
            x, y = direction.center()
            self.click(x / self.width, min(.94, y / self.height + .17), after_sleep=.7)
            return True
        for text, point in (
            ("点击【背包】", (.247, .86)),
            ("使用【日常补给】", (.786, .886)),
            ("在当前周目结束后不会消失", (.58, .45)),
            ("剧情选择会影响属性培养方向", (.115, .77)),
            ("此处会显示当前历程的", (.938, .234)),
            ("可以邀请伙伴外出或赠送礼物", (.326, .5)),
            ("可进行【档案存储】", (.954, .067)),
            ("点击【档案存储】", (.382, .808)),
            ("可查看个人信息与角色好感度", (.246, .68)),
            ("角色会发布【限时】任务", (.655, .49)),
            ("需要连续占用多天的日程", (.516, .27)),
            ("执行【休息】类行为后", (.773, .15)),
        ):
            if self._label(boxes, text, contains=True):
                self.click(*point, after_sleep=.65)
                return True
        if (self._label(boxes, "A", (.22, .75, .30, .86))
                and self._label(boxes, "D", (.70, .75, .78, .86))):
            self.click(.963, .225, after_sleep=.55)
            return True
        return False

    def _stage_goal(self, boxes):
        if not self._label(boxes, "阶段目标", (.72, .11, .91, .22), contains=True):
            return False
        frame = self.frame
        timer = self._label(boxes, "还有", (.75, .27, .94, .55), contains=True)
        bottom = timer.center()[1] / self.height - .035 if timer else .29
        area = frame[round(.17 * self.height):round(bottom * self.height),
                     round(.93 * self.width):round(.97 * self.width)]
        hsv = cv2.cvtColor(area, cv2.COLOR_BGR2HSV)
        badge = ((hsv[:, :, 0] < 23) | (hsv[:, :, 0] > 170)) & (hsv[:, :, 1] > 145)
        badge &= hsv[:, :, 2] > 155
        count, _, stats, centers = cv2.connectedComponentsWithStats(badge.astype(np.uint8))
        for index in range(1, count):
            if stats[index, cv2.CC_STAT_AREA] > self.width * self.height * .00004:
                x, y = centers[index]
                self.click(int(x + .927 * self.width), int(y + .195 * self.height), after_sleep=.65)
                return True
        return False

    def _fatigue(self, boxes):
        for box in boxes:
            x, y = box.center()
            if .57 < x / self.width < .77 and y / self.height < .11:
                if match := re.fullmatch(r"(\d{1,3})\s*[%％]", box.name):
                    return int(match[1])
        return None

    def _stat(self, boxes, name):
        label = self._label(boxes, name, (.035, .58, .12, .95), contains=True)
        if label:
            for b in boxes:
                val = b.name.replace(",", "").strip()
                if (.11 < b.x / self.width < .21
                        and abs(b.center()[1] - label.center()[1]) < .025 * self.height
                        and val.isdecimal()):
                    return int(val)
        return None

    def _course_order(self, boxes):
        route = self._target_route()
        knowledge = self._stat(boxes, "知识")
        thinking = self._stat(boxes, "思维")
        art = self._stat(boxes, "艺术")
        physique = self._stat(boxes, "体魄")
        if route == "climber":
            return ("操场",) if (physique is None or physique < 530) else ()
        if route == "investor":
            return ("学生理事会", "理科教室") if (thinking is None or thinking < 530) else ()
        if route == "abu":
            return ()
        if route in ("tycoon", "idol", "true"):
            unmaxed = sorted(
                (r for r in ALL_BOND_ROOMS if self._friend_levels.get(r, 0) < 3),
                key=lambda r: self._friend_levels.get(r, 0),
            )
            if unmaxed:
                return tuple(unmaxed)
            return ("家庭餐厅", "外事联络中心", "学院商店", "学生理事会", "社团联合")
        if route == "club":
            if art is None or art < 850:
                return ("文科教室", "海滨", "操场", "社团联合", "家庭餐厅")
            if physique is None or physique < 600:
                return ("操场", "社团联合", "文科教室", "家庭餐厅")
            return ("社团联合", "海滨", "家庭餐厅", "操场", "文科教室")
        if knowledge is None or knowledge < 65:
            return ("理科教室", "文科教室", "操场", "家庭餐厅")
        if art is not None and art < 70:
            return ("文科教室", "操场", "理科教室", "家庭餐厅")
        if physique is not None and physique < 35:
            return ("操场", "理科教室", "文科教室", "家庭餐厅")
        if knowledge < 850:
            return ("理科教室", "家庭餐厅", "文科教室", "操场")
        return ("家庭餐厅", "理科教室", "操场", "文科教室")

    def _bond_progress_full(self, boxes):
        for box in boxes:
            cx, cy = box.center()
            if .80 <= cx / self.width <= .95 and .15 <= cy / self.height <= .23:
                if match := re.fullmatch(r"(\d+)\s*[/／]\s*(\d+)", box.name.replace(" ", "")):
                    cur, total = int(match[1]), int(match[2])
                    if total > 0 and cur >= total:
                        return True
        return False

    def _check_friend_book(self, profile):
        self.click(profile, after_sleep=.75)
        self.click(.052, .355, after_sleep=.65)
        boxes = self._read()
        if self._label(boxes, "好友簿", (.05, .08, .20, .18), contains=True):
            for page in range(3):
                if page:
                    self.scroll_relative(.13, .67, -4)
                    self.sleep(.45)
                for y in (.42, .25, .585, .75, .877):
                    self.click(.13, y, after_sleep=.35)
                    for box in self._read():
                        if box.x > .45 * self.width and (match := re.search(r"前往([^，,。、\s「」]+)", box.name)):
                            self._bond_quest_room = match.group(1)
                            self._map_pan_index = 0
                            self.log_info(f"好友簿提示前往 {self._bond_quest_room}")
                            break
                    if self._bond_quest_room:
                        break
                if self._bond_quest_room:
                    break
        self.click(.954, .068, after_sleep=.75)

    def _discover_bond_quest_room(self):
        self.click(.942, .175, after_sleep=1.0)
        quest_room = None
        for _ in range(3):
            boxes = self._read()
            if self._label(boxes, "好友簿", (.05, .08, .22, .18), contains=True):
                for box in boxes:
                    cx, cy = box.center()
                    if .45 <= cx / self.width <= .96 and .22 <= cy / self.height <= .90:
                        if match := re.search(r"前往([^，,。、\s「」]+)", box.name):
                            quest_room = match.group(1)
                self.click(.954, .068, after_sleep=.75)
                break
            self.sleep(.35)
        return quest_room

    def _visit_location(self, boxes):
        if (self._label(boxes, "居家休息", (.7, .4, .99, .98), contains=True)
                or self._label(boxes, "日程安排", (.7, .87, .87, .98), contains=True)
                or self._label(boxes, "阶段目标", (.72, .11, .91, .22), contains=True)):
            return False
        room_names = (*COURSES, "街道", "礼堂") if self._target_route() == "true" else COURSES
        room = next((name for name in room_names
                     if self._label(boxes, name, (.02, .14, .23, .23))), None)
        slot_tag = self._label(boxes, "占用「", (.72, .2, .99, .85), contains=True)
        if not room and not slot_tag and not self._label(boxes, "赠送礼物", (.19, .3, .4, .46), contains=True):
            return False
        if room:
            self._current_room = room
            if not self._is_ending_goal() and not self._rewards_inspected and not self._room_init_checked:
                self._room_init_checked = True
                self.click(.900, .068, after_sleep=.75)
                return True
            self._room_attempts[room] = self._room_attempts.get(room, 0) + 1
            if self._room_attempts[room] > 2:
                self._too_tired_rooms.add(room)
                self.click(.954, .068, after_sleep=.65)
                return True
        if self._label(boxes, "值过高", (.4, .7, .65, .85), contains=True):
            if room:
                self._too_tired_rooms.add(room)
            self.click(.954, .068, after_sleep=.65)
            return True
        need_gifts = self._target_route() == "true" and self._gift_shop_week != self._gift_week()
        if room == "学院商店" and (need_gifts or (self._need_shop_buy and self._shop_buys < 3)):
            if shop := self._label(boxes, "学院商店", (.70, .35, .95, .46)):
                self.click(shop, after_sleep=.75)
                return True
        lottery = (self._label(boxes, "特别刮奖", (.7, .40, .98, .68), contains=True)
                   or self._label(boxes, "幸运抽赏", (.7, .40, .98, .68), contains=True))
        if lottery:
            if self._finished_lottery:
                self.click(.954, .068, after_sleep=.7)
            else:
                self.click(lottery, after_sleep=.85)
            return True
        if room and self._label(boxes, "卡提希娅", (0, 0, 1, 1), contains=True):
            if self._cartethyia_room != room:
                self.log_info(f"定位卡提希娅所在地点: {room}")
            self._cartethyia_room = room
        for level, text in enumerate(BOND_LEVELS):
            if room and self._label(boxes, text, (.7, .125, .93, .205), contains=True):
                if self._friend_levels.get(room) != level:
                    self.log_info(f"房间 {room} 好感度阶段: {text} ({level})")
                self._friend_levels[room] = level
                break
        if (room and self._target_route() == "true" and room not in self._room_partners
                and self._label(boxes, "赠送礼物", (.19, .29, .40, .48), contains=True)):
            self.click(.942, .175, after_sleep=.7)
            book = self._read()
            if self._label(book, "好友簿", (.05, .08, .22, .18), contains=True):
                partner = next((b.name for b in book if .46 < b.x / self.width < .54
                                and .15 < b.center()[1] / self.height < .20), "")
                self._room_partners[room] = partner
                if self._label(book, "喜好", (.16, .69, .27, .78)):
                    frame = cv2.resize(self.frame, (960, 540))
                    self._preferred_gifts[room] = [frame[433:470, x-18:x+19].copy() for x in (212, 285, 358)]
                status = [b.name for b in book if b.x > .45 * self.width and
                          ("/" in b.name or "前往" in b.name)]
                conditions = [b.name for b in book if b.x > .45 * self.width
                              and b.center()[1] > .76 * self.height]
                if any("加入" in line and "解锁" in line for line in conditions):
                    self._gift_visits.add((self._active_date, room))
                    status.extend(conditions)
                self.log_info(f"好友簿核对 {room} {partner} {status} 房间等级 {self._friend_levels.get(room)}")
                self.click(.954, .068, after_sleep=.65)
            self._room_partners.setdefault(room, "")
        if (room and self._target_route() == "true" and self._friend_levels.get(room) in (0, 1, 2)
                and self._label(boxes, "邀约出行", (.20, .30, .52, .66), contains=True)
                and not self._bond_progress_full(boxes)):
            points = next((int(m[1]) for b in boxes if b.x > .79 * self.width
                           and b.y < .23 * self.height
                           and (m := re.search(r"(\d+)\s*[/／]\s*\d+", b.name))), 0)
            self._invite_rooms[room] = (self._friend_levels[room], points)
        if room and self._target_route() == "true" and self._give_partner_gifts(room, boxes):
            return True
        want_bond_check = (
            (room == self._cartethyia_room and self._target_route() == "club")
            or (room is not None and self._is_all_bond_route())
        )
        if (want_bond_check
                and self._friend_levels.get(room, 0) < 3
                and self._bond_progress_full(boxes)
                and self._bond_checked_date != (self._active_date, room)):
            self._bond_checked_date = (self._active_date, room)
            quest_room = self._discover_bond_quest_room()
            if quest_room:
                self._bond_quest_room = quest_room
                self._map_pan_index = 0
                self.log_info(f"检测到 {room} 伙伴好感进阶任务，目标地点: {quest_room}")
                self.click(.954, .068, after_sleep=.75)
                return True
            self.log_info(f"{room} 伙伴好感条已满，当前阶段暂无可前往的进阶地点")
            if self._is_all_bond_route():
                self._too_tired_rooms.add(room)
                self.click(.954, .068, after_sleep=.65)
                return True
        if (self._target_route() == "true" and room and self._active_date
                and (3, 30) <= self._active_date <= (11, 3)
                and self._bond_sweep and not self._label(boxes, "特别委托", (.19, .23, .96, .8))):
            self._too_tired_rooms.add(room)
            self.click(.954, .068, after_sleep=.65)
            return True
        if self._is_all_bond_route() and room and self._friend_levels.get(room, 0) >= 3:
            if not self._label(boxes, "特别委托", (.19, .23, .96, .8)):
                weekend_now = any(self._label(boxes, day, (.035, .085, .11, .14)) for day in ("周六", "周日"))
                if (weekend_now or len(self._too_tired_rooms) < 4) and any(self._friend_levels.get(r, 0) < 3 for r in ALL_BOND_ROOMS):
                    self._too_tired_rooms.add(room)
                    self.click(.954, .068, after_sleep=.65)
                    return True
        commission = None if self._is_low_stat_route() else self._label(boxes, "特别委托", (.19, .23, .96, .8))
        if commission and (self._active_date, room) in self._skipped_commissions:
            commission = None
        locked_faction = self._label(boxes, "后解锁", (.15, .15, .95, .85), contains=True)
        invite = None if self._is_low_stat_route() else self._label(boxes, "邀约出行", (.2, .3, .52, .66), contains=True)
        if invite and locked_faction and abs(invite.center()[1] - locked_faction.center()[1]) < .12 * self.height:
            invite = None
        if (room == "家庭餐厅" and self._target_route() == "tycoon"
                and self._active_date and self._active_date >= (10, 19)):
            if register := self._label(boxes, "前台收银", (.67, .22, .95, .87), contains=True):
                self.click(register, after_sleep=.65)
                return True
        if action := commission or invite:
            self.click(action, after_sleep=.65)
            return True
        if self._target_route() == "abu":
            self.click(.954, .068, after_sleep=.65)
            return True
        fatigue = self._fatigue(boxes)
        if fatigue is None or fatigue < 88:
            for text in COURSES.get(room, ()):
                if action := self._label(boxes, text, (.67, .22, .95, .87), contains=True):
                    if locked_faction and abs(action.center()[1] - locked_faction.center()[1]) < .08 * self.height:
                        continue
                    self.click(action, after_sleep=.65)
                    return True
            if slot_tag and not locked_faction:
                x, y = slot_tag.center()
                self.click(int(x - .08 * self.width), int(y + .04 * self.height), after_sleep=.65)
                return True
        if room and (locked_faction or (fatigue is not None and fatigue >= 88)):
            self._too_tired_rooms.add(room)
        self.click(.954, .068, after_sleep=.65)
        return True

    def _schedule_save(self, boxes):
        if self._label(boxes, "疲劳度预览", (.53, .035, .64, .112), contains=True):
            return (self._label(boxes, "执行日程", (.78, .85, .99, .98))
                    or self._label(boxes, "保存日程", (.78, .85, .99, .98)))
        return None

    def _schedule_stat(self, boxes, x):
        for box in boxes:
            cx, cy = box.center()
            if abs(cx / self.width - x) < .017 and .88 < cy / self.height < .94:
                value = box.name.replace(",", "")
                if value.isdecimal():
                    return int(value)
        return 0

    def _schedule_money(self, boxes):
        for box in boxes:
            cx, cy = box.center()
            if .8 < cx / self.width < .86 and .035 < cy / self.height < .11:
                value = box.name.replace(",", "")
                if value.isdecimal():
                    return int(value)
        return None

    def _schedule_activity(self, tab, activities):
        self.click(tab, .15, after_sleep=.45)
        cards = self._read()
        if self._tutorial(cards):
            self.click(tab, .15, after_sleep=.45)
            cards = self._read()
        for activity in activities:
            if card := self._label(cards, activity, (.66, .2, .83, .74), contains=True):
                _, y = card.center()
                self.click(round(.896 * self.width), y, after_sleep=.55)
                return True
        return False

    def _schedule_activity_any(self, tabs, activities):
        for _ in range(2):
            for tab in tabs:
                if self._schedule_activity(tab, activities):
                    return True
            self.sleep(.35)
        return False

    def _commission_tabs(self, date):
        if date in self._schedule_tabs:
            return self._schedule_tabs[date]
        self.click(.654, .15, after_sleep=.45)
        boxes = self._read()
        if self._tutorial(boxes):
            boxes = self._read()
        tab = self.frame[round(.135 * self.height):round(.177 * self.height),
                         round(.64 * self.width):round(.67 * self.width)]
        hsv = cv2.cvtColor(tab, cv2.COLOR_BGR2HSV)
        gold = (hsv[:, :, 0] >= 13) & (hsv[:, :, 0] <= 33) & (hsv[:, :, 1] > 140)
        has_commissions = np.mean(gold) > .10 or bool(self._label(
            boxes, "待执行次数", (.42, .36, .61, .52), contains=True))
        self._schedule_tabs[date] = has_commissions
        if has_commissions:
            self._schedule_commission(boxes)
        return has_commissions

    def _schedule_commission(self, boxes):
        if not self._label(boxes, "周一", (.045, .035, .24, .09), contains=True):
            return
        cards = [b for b in boxes if .68 < b.x / self.width < .85 and .21 < b.y / self.height < .7
                 and len(re.findall(r"[\u4e00-\u9fff]", b.name)) >= 4]
        daytime = (.11, .24, .25, .7)
        if any(self._label(boxes, card.name, daytime) for card in cards):
            return
        for card in cards:
            _, y = card.center()
            self.click(round(.895 * self.width), y, name=card.name, after_sleep=.65)
            updated = self._read()
            if any(self._label(updated, choice.name, daytime) for choice in cards):
                return

    def _schedule_step(self, boxes, save, date):
        slots = [b for b in boxes if .11 < b.x / self.width < .37
                 and .235 < b.center()[1] / self.height < .7 and "暂无安排" in b.name]
        if not slots:
            self.click(save, after_sleep=.8)
            return

        route = self._target_route()
        offset = 0 if self._is_low_stat_route() else (.059 if self._commission_tabs(date) else 0)
        fatigue = self._fatigue(boxes)
        if (not self._is_low_stat_route() and len(slots) == 5
                and self._label(boxes, "04/01", (.045, .03, .22, .095), contains=True)
                and self._schedule_activity(.654, ("文科课程",))):
            return
        self.click(slots[0], after_sleep=.18)
        if fatigue is None:
            fatigue = self._fatigue(self._read())
        if fatigue is None:
            raise RuntimeError("无法读取日程中的疲劳度预览。")
        if route == "abu":
            if self._schedule_activity_any((.773, .832), ("居家休息",)):
                return
            raise RuntimeError("保底休整模式找不到居家休息。")
        rest_before_weekend = (route == "true" and len(slots) == 1 and fatigue >= 40)
        if fatigue >= 70 or rest_before_weekend:
            if self._schedule_activity_any((.773 + offset, .832, .773), ("居家休息",)):
                return

        knowledge = self._schedule_stat(boxes, .215)
        thinking = self._schedule_stat(boxes, .284)
        art = self._schedule_stat(boxes, .356)
        physique = self._schedule_stat(boxes, .426)
        money = self._schedule_money(boxes)
        science = COURSES["理科教室"]
        work = COURSES["家庭餐厅"]
        study_plan = (.23, .235, .37, .7)
        if route == "climber":
            if physique < 530 and self._schedule_activity_any((.654, .713), COURSES["操场"]):
                return
            if self._schedule_activity_any((.773, .832), ("居家休息",)):
                return
            raise RuntimeError("单刷体魄模式找不到体能训练或居家休息。")
        if route == "investor":
            thinking_courses = ("学院宣传", "文书处理", "进阶理科课", "理科课程", "课堂助教")
            if thinking < 530:
                if self._schedule_activity_any((.654, .713), thinking_courses):
                    return
                if self._schedule_activity_any((.713, .773), ("学院宣传", "文书处理")):
                    return
            if self._schedule_activity_any((.773, .832), ("居家休息",)):
                return
            raise RuntimeError("单刷思维模式找不到思维课程或居家休息。")
        if route in ("tycoon", "idol", "true"):
            if route == "true" and art < 900:
                if self._schedule_activity(.654 + offset, ("进阶文科课", "艺术创作", "活动统筹", "文科课程")):
                    return
            work_best = ("前台收银", "赞助洽谈", "商品销售", "点单服务", "物资采购", "货物整理")
            if not self._ordered_service_done and self._schedule_activity(.713 + offset, ("点单服务",)):
                self._ordered_service_done = True
                return
            if route != "tycoon" and (knowledge < 650 or thinking < 500):
                if self._schedule_activity(.654 + offset, ("学院宣传", "进阶理科课", "理科课程", "课堂助教")):
                    return
            if self._schedule_activity(.713 + offset, work_best):
                return
            if self._schedule_activity(.654 + offset, ("学院宣传", "活动统筹", *science, *COURSES["文科教室"], *COURSES["操场"])):
                return
            raise RuntimeError("高配画廊模式找不到可加入日程的活动。")
        needs_badges = (knowledge >= 65 and money is not None and money < 20000
                        and not any(self._label(boxes, job, study_plan, contains=True) for job in work))
        if route == "club":
            art_courses = COURSES["文科教室"] + COURSES["海滨"]
            physique_courses = COURSES["操场"] + COURSES["社团联合"]
            if (needs_badges or (art >= 850 and physique >= 600)) and self._schedule_activity(
                    .713 + offset, work):
                return
            if art < 850:
                activities = art_courses + physique_courses + science
            elif physique < 600:
                activities = physique_courses + art_courses + science
            else:
                activities = art_courses + physique_courses + science
            if self._schedule_activity(.654 + offset, activities):
                return
            raise RuntimeError("找不到可加入日程的课程。")
        if (needs_badges or (knowledge >= 850 and thinking >= 600)) and self._schedule_activity(
                .713 + offset, work):
            return
        if knowledge < 65:
            activities = science
        elif physique < 35:
            activities = COURSES["操场"] + science
        elif art < 70:
            activities = COURSES["文科教室"] + science
        else:
            activities = science
        if self._schedule_activity(.654 + offset, activities):
            return
        raise RuntimeError("找不到可加入日程的课程。")

    def _play_step(self, boxes, date):
        if self._tutorial(boxes):
            return True
        if self._label(boxes, "本次共获取", (.5, .2, .95, .98), contains=True):
            self.click(.954, .068, after_sleep=.7)
            return True
        if any(self._label(boxes, tag, (.14, .05, .86, .65), contains=True) for tag in ENDING_HEADERS):
            for label in ("返回标题", "返回首页", "返回主界面"):
                if button := self._label(boxes, label, (.25, .7, .99, .98), contains=True):
                    self._story_ending = True
                    self.click(button, after_sleep=1.2)
                    return True
            if self._label(boxes, "点击空白处继续", (.3, .8, .7, .97), contains=True):
                self._story_ending = True
                self.click(.5, .89, after_sleep=.9)
                return True
        if next_month := self._label(boxes, "进入下个月", (.75, .85, .96, .95)):
            self.click(next_month, after_sleep=.8)
            return True
        if offer := self._commission_offer(boxes):
            key = (date or self._active_date, self._current_room)
            if self._commission_unmet(boxes):
                self._skipped_commissions.add(key)
                self.click(.954, .068, after_sleep=.65)
            else:
                self.click(offer, after_sleep=.75)
                if self._commission_offer(self._read()):
                    self._skipped_commissions.add(key)
                    self.click(.954, .068, after_sleep=.65)
            return True
        if option := self._attribute_check(boxes):
            self.click(option, after_sleep=.75)
            return True
        if result := self._attribute_result(boxes):
            self.click(result, after_sleep=.65)
            return True
        if self._lottery_screen(boxes):
            self._play_lottery()
            return True
        if self._label(boxes, "进行刮奖", (.2, .3, .8, .7), contains=True):
            self._finished_lottery = True
            if cancel := self._label(boxes, "取消", (.18, .65, .52, .92), contains=True):
                self.click(cancel, after_sleep=.75)
            else:
                self.click(.942, .067, after_sleep=.75)
            return True
        if self._label(boxes, "向左滑动刮开", (.2, .4, .8, .9), contains=True):
            if skip := self._label(boxes, "跳过", (.75, .01, .99, .16), contains=True):
                self.click(skip, after_sleep=.85)
            else:
                self.swipe_relative(.72, .52, .28, .52, duration=.35)
                self.sleep(.75)
            return True
        if again := self._label(boxes, "再来一张", (.3, .7, .9, .98), contains=True):
            if self._lottery_index < 12 and not self._finished_lottery:
                self._lottery_index += 1
                self.click(again, after_sleep=.85)
            else:
                self._finished_lottery = True
                self.click(.942, .067, after_sleep=.75)
            return True
        if self._label(boxes, "吱吱抽赏", (0, 0, .35, .15), contains=True):
            ticket_boxes = self.ocr(.76, .035, .85, .10, match=re.compile(r"^\d+$"), target_height=1440)
            tickets_left = int(ticket_boxes[0].name) if ticket_boxes else None
            if tickets_left == 0 or self._lottery_index >= 12:
                self._finished_lottery = True
            if not self._finished_lottery and (btn := self._label(boxes, "试试手气", (.70, .76, .98, .92), contains=True)):
                self._lottery_index += 1
                self.click(btn, after_sleep=.85)
            else:
                self._finished_lottery = True
                self.click(.942, .067, after_sleep=.75)
            return True
        if self._shop_screen(boxes):
            if self._target_route() == "true":
                self._buy_partner_gifts()
            else:
                self._buy_in_shop(boxes)
            return True
        if save := self._schedule_save(boxes):
            self._schedule_step(boxes, save, date)
            return True
        if self._settings(boxes):
            self._collect_rewards(boxes, self._settings)
            for _ in range(3):
                self.click(.954, .067, after_sleep=.8)
                if self.wait_until(lambda: not self._settings(self._read()), time_out=2):
                    return True
            raise RuntimeError("无法关闭学院手册。")
        if (self._label(boxes, "角色档案", (0, 0, .2, .12), contains=True)
                or self._label(boxes, "好友簿", (.05, .08, .2, .18), contains=True)
                or self._label(boxes, "学生证", (.05, .08, .2, .18), contains=True)):
            self.click(.954, .067, after_sleep=.65)
            return True
        if self._label(boxes, "档案管理", (0, 0, .2, .12), contains=True):
            self.click(.954, .068, after_sleep=.65)
            return True
        if any(self._label(boxes, title, (0, 0, .2, .13)) for title in REWARD_PAGES):
            self.click(.954, .067, after_sleep=.7)
            return True
        if self._label(boxes, "历程已结束", (0, .45, 1, .85), contains=True):
            self.click(.954, .068, after_sleep=.65)
            return True
        if self._forum(boxes):
            self.click(.81, .876, after_sleep=.3)
            self.click(.857, .095, after_sleep=.55)
            return True
        if self._label(boxes, "课题清单", (0, 0, .2, .12), contains=True):
            claim = self._label(boxes, "领取", (.8, .16, .95, .94), contains=True)
            if claim:
                self.click(claim, after_sleep=.65)
            else:
                self.click(.954, .068, after_sleep=.65)
            return True
        if self._label(boxes, "倍速播放", (.86, .89, .99, .99), contains=True):
            self.send_key("ctrl", down_time=1.4, after_sleep=.25)
            return True
        if (self._target_route() == "true" and self._active_date
                and self._label(boxes, "占用「", (.72, .20, .99, .85), contains=True)
                and not self._label(boxes, "确认执行", (.35, .55, .74, .96))
                and not self._confirm_event(boxes)
                and any(self._label(boxes, name, (.02, .14, .23, .23))
                        for name in (*COURSES, "街道", "礼堂"))
                and self._visit_location(boxes)):
            return True
        if focus := self._study_focus(boxes):
            self.click(focus, after_sleep=.65)
            return True
        if option := self._full_choice(boxes):
            self.click(option, after_sleep=.65)
            return True
        if option := self._paper_choice(boxes):
            self.click(option, after_sleep=.65)
            return True
        if execute := self._label(boxes, "确认执行", (.35, .55, .74, .96)):
            self.click(execute, after_sleep=.65)
            return True
        if confirm := self._confirm_event(boxes):
            self.click(confirm, after_sleep=.6)
            return True
        confirm = self._label(boxes, "确定", (.32, .69, .72, .96))
        confirm = confirm or self._label(boxes, "确认", (.43, .77, .57, .92))
        if confirm:
            self.click(confirm, after_sleep=.55)
            return True
        if self._dialogue(boxes):
            return True
        if self._envelope(boxes):
            self.click(.5, .58, after_sleep=.8)
            return True
        if self._label(boxes, "新增物品", (.06, .2, .33, .4), contains=True):
            self.click(.5, .833, after_sleep=.6)
            return True
        if self._label(boxes, "点击空白处继续", (.30, .80, .70, .97), contains=True):
            self.click(.5, .89, after_sleep=.55)
            return True
        if self._label(boxes, "日常补给") and self._label(boxes, "珍藏道具"):
            self.click(.954, .067, after_sleep=.55)
            return True
        if (self._label(boxes, "截止日期", (.05, .45, .98, .75), contains=True)
                and self._label(boxes, "该历程已结束", (.02, .45, .98, .75), contains=True)):
            self.click(.954, .068, after_sleep=.75)
            return True
        if not date:
            return False
        weekend = any(self._label(boxes, day, (.035, .085, .11, .14)) for day in ("周六", "周日"))
        schedule = self._label(boxes, "日程安排", (.7, .87, .87, .98), contains=True)
        on_map = self._on_map(boxes)
        outing_btn = next((b for b in boxes if .83 <= b.center()[0] / self.width <= .99
                           and .88 <= b.center()[1] / self.height <= .98
                           and re.search(r"[\u4e00-\u9fff]", b.name)
                           and "回家" not in b.name), None)
        event = (any(self._label(boxes, label, (.83, .88, .99, .98), contains=True) for label in OUTINGS)
                 or (not on_map and bool(self._label(boxes, "就是今天啦", (.72, .25, .96, .45), contains=True)))
                 or (not on_map and bool(schedule) and bool(outing_btn) and "外出" not in outing_btn.name))
        outing = event or bool(self._label(boxes, "外出", (.83, .88, .99, .98), contains=True))
        home = self._label(boxes, "回家", (.82, .88, .99, .98), contains=True)
        if schedule or outing or home or on_map:
            if save_target := self._save_slot_target():
                save_date, slot_xy = save_target
                if date >= save_date and not self._auto_saved:
                    if self._do_auto_save(slot_xy):
                        return True
        if not self._is_ending_goal() and (schedule or outing or home or (on_map and not self._rewards_inspected)):
            checkpoint = (date[0], (date[1] - 1) // 7) if date >= (3, 25) else ("init", date)
            need_init_check = not self._rewards_inspected
            if need_init_check or (date >= (3, 25) and checkpoint not in self._reward_checkpoints):
                self._reward_checkpoints.add(checkpoint)
                self.click(.954, .067, after_sleep=.65)
                return True
        if schedule and not (event or weekend or self._label(boxes, "本日暂无法进行", contains=True)):
            self.click(.793, .855, after_sleep=.65)
            return True
        if not on_map and self._stage_goal(boxes):
            return True
        if self._visit_location(boxes):
            return True
        mandatory_outing = any(self._label(boxes, label, (.83, .88, .99, .98), contains=True) for label in OUTINGS)
        if not mandatory_outing and self._target_route() in ("tycoon", "true") and (self._fatigue(boxes) or 0) >= 70:
            if rest := self._label(boxes, "居家休息", (.7, .4, .99, .98), contains=True):
                self.click(rest, after_sleep=.65)
                return True
        if (not mandatory_outing and self._is_low_stat_route()
                and (rest := self._label(boxes, "居家休息", (.7, .4, .99, .98), contains=True))):
            route_now = self._target_route()
            need_train = (
                (route_now == "climber" and (self._stat(boxes, "体魄") or 0) < 530)
                or (route_now == "investor" and (self._stat(boxes, "思维") or 0) < 530)
            )
            if route_now == "abu" or not need_train or (self._fatigue(boxes) or 0) >= 75:
                self.click(rest, after_sleep=.65)
                return True
        if (not weekend or self._too_tired_rooms) and (rest := self._label(boxes, "居家休息", (.7, .4, .99, .98), contains=True)):
            if (self._fatigue(boxes) or 0) >= 75:
                self.click(rest, after_sleep=.65)
                return True
        if self._rest_after_sweep:
            if rest := self._label(boxes, "居家休息", (.7, .4, .99, .98), contains=True):
                self.click(rest, after_sleep=.65)
                return True
        if outing:
            self.click(.908, .919, after_sleep=.75)
            return True
        if self._on_map(boxes):
            if pop := self._stat(boxes, "人气"):
                self._last_popularity = pop
            if self._is_low_stat_route() and home and self._map_bounced_date != date:
                route_now = self._target_route()
                need_train = (
                    (route_now == "climber" and (self._stat(boxes, "体魄") or 0) < 530)
                    or (route_now == "investor" and (self._stat(boxes, "思维") or 0) < 530)
                )
                if route_now == "abu" or not need_train:
                    self._map_bounced_date = date
                    self.click(home, after_sleep=.75)
                    return True
            if home and self._target_route() in ("tycoon", "true") and (self._fatigue(boxes) or 0) >= 70:
                self.click(home, after_sleep=.75)
                return True
            if home and not weekend and (self._fatigue(boxes) or 0) >= 85:
                self.click(home, after_sleep=.75)
                return True
            if not (self._is_low_stat_route() and home):
                marker, directions = self._map_marker(boxes)
                if marker:
                    self._enter_location(marker)
                    return True
                if directions:
                    for key in directions:
                        self.send_key(key, down_time=.55, after_sleep=.17)
                    return True
            if not home:
                for label in OUTINGS:
                    if label in ("百年校庆", "成人礼庆典", "成人礼"):
                        continue
                    for box in boxes:
                        bx, by = box.center()
                        rx, ry = bx / self.width, by / self.height
                        if not (.06 <= rx <= .93 and .18 <= ry <= .92):
                            continue
                        if (rx > .70 and ry < .50) or (rx < .26 and ry < .24):
                            continue
                        if any(word in box.name for word in ("阶段目标", "距离", "还有", "最终考察")):
                            continue
                        if label in re.sub(r"\s+", "", box.name):
                            self._enter_location(box)
                            return True
            if home and (not weekend or date >= (10, 19)) and self._target_route() == "tycoon":
                if restaurant := self._label(boxes, "家庭餐厅", (.06, .18, .93, .96)):
                    self._enter_location(restaurant)
                    return True
            if (home and self._target_route() == "true" and date >= (6, 1)
                    and self._book_checked_date != date and not self._bond_quest_room):
                if profile := self._label(boxes, "角色档案", (.34, .02, .51, .14), contains=True):
                    self._book_checked_date = date
                    self._check_friend_book(profile)
                    return True
            if self._bond_quest_room:
                if quest_loc := self._label(boxes, self._bond_quest_room, (.06, .2, .93, .97)):
                    self.log_info(f"前往好感进阶地点: {self._bond_quest_room}")
                    self._bond_quest_room = None
                    self._enter_location(quest_loc)
                    return True
                quest_pans = ("a", "a", "w", "w", "d", "d", "d", "s", "a", "a", "a", "s", "d", "d", "d")
                if self._map_pan_index < len(quest_pans):
                    pan_key = quest_pans[self._map_pan_index]
                    self._map_pan_index += 1
                    self.send_key(pan_key, down_time=.7, after_sleep=.3)
                    return True
                self.log_info(f"未在地图找到好感进阶地点 {self._bond_quest_room}，放弃本次跳转")
                self._bond_quest_room = None
            target_room = self._cartethyia_room
            if (weekend and self._target_route() == "club"
                    and self._friend_levels.get(target_room, 0) < 3
                    and target_room not in self._too_tired_rooms):
                if club_loc := self._label(boxes, target_room, (.06, .2, .93, .97)):
                    self._enter_location(club_loc)
                    return True
                if self._map_pan_index < 4:
                    pan_key = ("a", "d", "d", "a")[self._map_pan_index]
                    self._map_pan_index += 1
                    self.send_key(pan_key, down_time=.65, after_sleep=.25)
                    return True
            if (home and self._target_route() == "true" and self._gift_shop_week != self._gift_week()
                    and date >= (3, 30) and date <= (11, 3)):
                if shop := self._label(boxes, "学院商店", (.06, .17, .94, .97)):
                    self._enter_location(shop)
                    return True
                if self._gift_shop_pans < 4:
                    direction = ("a", "s", "a", "w")[self._gift_shop_pans]
                    self._gift_shop_pans += 1
                    self.send_key(direction, down_time=.55, after_sleep=.25)
                    return True
            if self._is_all_bond_route() and (self._target_route() != "true" or self._bond_sweep):
                candidates = [
                    r for r in ((*ALL_BOND_ROOMS, "街道", "礼堂") if self._target_route() == "true" else ALL_BOND_ROOMS)
                    if r not in self._too_tired_rooms and self._friend_levels.get(r, 0) < 3
                ]
                candidates.sort(key=lambda r: self._friend_levels.get(r, 0))
                if candidates:
                    for wanted in candidates:
                        if wanted_loc := self._label(boxes, wanted, (.06, .2, .93, .97)):
                            self._enter_location(wanted_loc)
                            return True
                    if self._map_pan_index < 8:
                        pan_key = ("a", "a", "w", "d", "d", "d", "s", "s")[self._map_pan_index]
                        self._map_pan_index += 1
                        self.send_key(pan_key, down_time=.7, after_sleep=.25)
                        return True
            if self._target_route() == "true" and self._bond_sweep:
                self._bond_sweep = False
                self._too_tired_rooms.clear()
                self._room_attempts.clear()
                self._map_pan_index = 0
            if self._target_route() == "true" and not self._bond_sweep:
                for room in sorted(self._invite_rooms.keys() - self._too_tired_rooms,
                                   key=lambda r: (*self._invite_rooms[r], r)):
                    if loc := self._label(boxes, room, (.06, .2, .93, .97)):
                        self._invite_rooms.pop(room)
                        self._gift_visits.discard((self._active_date, room))
                        self._enter_location(loc)
                        return True
            order = self._course_order(boxes)
            if weekend and not self._is_low_stat_route():
                if self._target_route() == "club":
                    order = sorted(
                        COURSES,
                        key=lambda name: (0 if name in CLUB_WEEKEND_PRIORITY else 1,
                                          self._friend_levels.get(name, 0)),
                    )
                elif self._is_all_bond_route():
                    order = sorted(ALL_BOND_ROOMS, key=lambda name: self._friend_levels.get(name, 0))
                else:
                    order = sorted(COURSES, key=lambda name: self._friend_levels.get(name, 0))
            if self._need_shop_buy and self._shop_buys < 3:
                order = ("学院商店", *(name for name in order if name != "学院商店"))
            for name in order:
                if name in self._too_tired_rooms:
                    continue
                if location := self._label(boxes, name, (.06, .2, .93, .97)):
                    self._enter_location(location)
                    return True
            farewell_goal = any(self._label(boxes, tag, (.70, .15, .98, .45), contains=True)
                                for tag in ("道别", "与伙伴们", "逛逛小镇"))
            if self._map_pan_index < 8 and (not home or farewell_goal):
                pan_key = ("d", "d", "s", "w", "a", "a", "s", "d")[self._map_pan_index]
                self._map_pan_index += 1
                self.send_key(pan_key, down_time=.7, after_sleep=.25)
                return True
            if home:
                self._rest_after_sweep = self._target_route() == "true" and not self._bond_sweep
                self.click(home, after_sleep=.75)
                return True
        return False

    def run(self):
        self.reset_to_start()
        if not self.verify_start_state():
            raise RuntimeError("请先打开「推荐活动-第二索拉：未名之梦」或活动首页/当前旅程。")

        last_date = None
        completed_journeys = 0
        recent = deque(maxlen=40)
        entered = False
        idle_since = monotonic()
        try:
            for _ in range(20000):
                boxes = self._read()
                if cancel := self._pending_shop_cancel(boxes):
                    self.click(cancel, after_sleep=.8)
                    idle_since = monotonic()
                    continue
                if tab := self._event_tab(boxes):
                    self.log_info("切换到「第二索拉：未名之梦」活动页")
                    self.click(tab, after_sleep=1.2)
                    idle_since = monotonic()
                    continue
                if enter := self._event_overview(boxes):
                    self.log_info("从活动概览页进入「第二索拉学院」")
                    self.click(enter, after_sleep=2.0)
                    idle_since = monotonic()
                    continue
                date = self._date(boxes)
                if date and date != last_date:
                    if last_date and last_date >= (12, 1) and date < (4, 1):
                        if self._is_ending_goal():
                            if self._target_route() == "true":
                                return self._audit_true_ending()
                            self._ending_completed = True
                            self.log_info(f"指定结局周目已完成（跨周目回卷至 {date[0]:02}/{date[1]:02}）: {self._cfg('路线偏好', ROUTE_AUTO)}")
                            return {"路线偏好": self._cfg("路线偏好", ROUTE_AUTO), "状态": "结局已完成"}
                        self._rewards_inspected = False
                        self._reward_checkpoints.clear()
                        self._friend_levels.clear()
                        self._schedule_tabs.clear()
                        self._skipped_commissions.clear()
                        self._bond_quest_room = None
                        self._bond_checked_date = None
                        self._current_room = None
                        self._room_init_checked = False
                    last_date = date
                    self._rest_after_sweep = False
                    self._active_date = date
                    self._starting_semester = False
                    self._finished_lottery = False
                    self._lottery_index = 0
                    self._gift_shop_pans = 0
                    if self._target_route() == "true":
                        self._friend_levels.clear()
                        self._room_partners.clear()
                        self._preferred_gifts.clear()
                        self._invite_rooms.clear()
                        self._bond_sweep = True
                    self._too_tired_rooms.clear()
                    self._room_attempts.clear()
                    self._map_pan_index = 0
                    self.log_info(f"学期进度 {date[0]:02}/{date[1]:02}")
                    if self._is_all_bond_route() and date[1] in (1, 15, 18, 25):
                        self.log_info(f"高配进度 人气={self._last_popularity} 好感={dict(self._friend_levels)}")
                if self._lobby(boxes):
                    if self._is_ending_goal() and entered and (self._story_ending or (last_date and last_date >= (12, 1))):
                        self._ending_completed = True
                        self.log_info(f"指定结局周目已完成（返回首页）: {self._cfg('路线偏好', ROUTE_AUTO)}")
                        return {"路线偏好": self._cfg("路线偏好", ROUTE_AUTO), "状态": "结局已完成"}
                    if not self._is_ending_goal():
                        boxes = self._collect_rewards(boxes, self._lobby)
                        if self._all_rewards_earned():
                            self.log_info(f"第二索拉目标奖励全部完成: {dict(self._claim_log)}")
                            return dict(self._claim_log)
                    resume = self._label(boxes, "继续旅程", (.65, .6, 1, .95), contains=True)
                    if not resume:
                        candidates = self.ocr(.64, .59, .97, .96, match="继续旅程")
                        resume = candidates[0] if candidates else None
                    if entered:
                        finished = self._story_ending or (not resume and last_date and last_date >= (12, 1))
                        if not finished or completed_journeys >= 2:
                            raise RuntimeError(f"旅程已返回活动首页，奖励进度 {self._claim_log}")
                        completed_journeys += 1
                        self._story_ending = False
                        self._friend_levels.clear()
                        self._reward_checkpoints.clear()
                        self._schedule_tabs.clear()
                        self._finished_lottery = False
                        self._skipped_commissions.clear()
                        self._too_tired_rooms.clear()
                        self._room_attempts.clear()
                        self._map_pan_index = 0
                        self._current_room = None
                        recent.clear()
                        resume = None
                    start = resume or self._lobby(boxes)
                    self._starting_semester = not resume
                    self.click(start, after_sleep=2)
                    entered = True
                    idle_since = monotonic()
                    continue
                entered = entered or date is not None
                signature = tuple(re.sub(r"\s+", "", b.name) for b in boxes
                                  if re.search(r"[\u4e00-\u9fff]|\d/\d", b.name))
                if self._target_route() == "true" and self._on_map(boxes):
                    signature += tuple(sorted(self._too_tired_rooms))
                transition = not date and (len(signature) < 3 or self._letter(boxes))
                if "长按加速" in signature:
                    stuck = len(recent) >= 15 and all(s == signature for s in list(recent)[-15:])
                else:
                    in_lottery = (self._lottery_screen(boxes)
                                  or bool(self._label(boxes, "吱吱抽赏", (0, 0, .35, .15), contains=True))
                                  or bool(self._label(boxes, "向左滑动刮开", (.2, .4, .8, .9), contains=True))
                                  or bool(self._label(boxes, "再来一张", (.3, .7, .9, .98), contains=True)))
                    limit = 35 if in_lottery else 7
                    stuck = bool(signature) and recent.count(signature) >= limit
                if stuck:
                    raise RuntimeError(f"活动界面重复出现：{'，'.join(signature[:12])}")
                if self._play_step(boxes, date):
                    if self._all_rewards_earned():
                        self.log_info(f"第二索拉目标奖励全部完成: {dict(self._claim_log)}")
                        return dict(self._claim_log)
                    recent.append(signature)
                    idle_since = monotonic()
                elif monotonic() - idle_since > (125 if transition else 45):
                    raise RuntimeError(f"无法识别下一步：{'，'.join(signature[:16])}")
                else:
                    self.sleep(.35)
            raise RuntimeError("超过学期操作次数上限。")
        except RuntimeError:
            self.screenshot("galgame_stopped")
            raise
