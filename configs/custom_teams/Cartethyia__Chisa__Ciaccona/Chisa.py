import time

from src.char.BaseChar import BaseChar, CharType, get_default_buff_time


class Chisa(BaseChar):
    SUPPORT_ACTION_DURATION = 1.2
    SUPPORT_LONG_ACTION_DURATION = 10.0
    INTRO_NORMAL_ATTACK_DURATION = 2.0

    def is_dps_config(self):
        return self.task and self.task.char_config.get("Chisa DPS")

    def get_char_type(self):
        if self.is_dps_config():
            return CharType.MAIN_DPS
        return super().get_char_type()

    def get_buff_time(self):
        if self.is_dps_config():
            return get_default_buff_time(CharType.MAIN_DPS)
        return super().get_buff_time()

    def do_perform(self):
        macro = self.macro()
        if macro.start_loop == 0:
            
            if macro.axis_node == 3:
                #千放大再ea

                self.click_resonance(send_click=True,post_sleep=0.12)
                self.continues_normal_attack(0.12)
                #切大卡a
                if macro.last_loop < 5:
                    macro.axis_node = 4
                else:
                    #尾轮直接让大卡打完全程
                    macro.axis_node = 20
                self.direct_switch(slot=1,assume_intro=False)
                return
            if macro.axis_node == 5:
                #千a
                macro.axis_node = 6
                self.continues_normal_attack(0.8)
                self.direct_switch(slot=1,assume_intro=False)
                return
            if macro.axis_node == 7:
                #千qr
                #self.click_echo()
                #self.sleep(0.2)
                self.click_liberation(send_click=True)
                #self.continues_normal_attack(0.2)
                #切大卡
                macro.axis_node = 8
                self.direct_switch(slot=1,assume_intro=False)
                return
            if macro.axis_node == 10:
                #千e再锯切开始
                #确认强化e亮起，立即切卡提
                self.sleep(1)
                #self.wait_e_lit()
                self.send_resonance_key(post_sleep=0.1)
                self.send_resonance_key(post_sleep=0.1)
                self.send_resonance_key(post_sleep=0.1)
                self.send_resonance_key(post_sleep=0.1)
                #立即切卡提
                macro.axis_node = 11
                self.direct_switch(slot=1,assume_intro=False)
                return
            if macro.axis_node == 12:
                #千a到电锯下砸
                self.continues_normal_attack(0.8)
                #切卡提
                macro.axis_node = 13
                self.direct_switch(slot=1,assume_intro=False)
                return
            if macro.axis_node == 14:
                #千a一下协奏满，切卡提
                self.continues_normal_attack(0.3)
                #检查一下协奏是否为满
                self.must_con_full()
                macro.axis_node = 15
                self.direct_switch(slot=1,assume_intro=True)
                return

        self.continues_normal_attack(3)
        self.direct_switch(slot=1,assume_intro=False)


    def macro(self):
        """拿到持宏的实例。【按能力找, 不按名字找】—— 她那份自定义没启用时
        这里返回 None, 老老实实走原版轮换, 而不是拿着一个没有 perform_loop 的实例崩掉。
        """
        for char in self.task.chars:
            if char is None or char is self:
                continue
            if hasattr(char, 'macro_wait'):
                return char
        return None


    # 下面各自的常量写在这一段【之后】, 所以子类想覆盖哪个直接在下面重写就行。
    #
    # 为什么不用框架的 switch_next_char():
    #   1. 它按 get_switch_priority() 现场挑人, 顺序会漂 —— 这套轴要求死顺序;
    #   2. 它内部有三处补普攻 ("performing too fast add a normal attack"、维持锁定、
    #      切换未检测到时补点击), 打完最后一下想立刻走人时那几下 A 会把节奏拖乱。
    # 代价是框架的交接记账要自己补, 全在 handoff_to() 里。

    SWITCH_TIMEOUT: float = 2.0        # 单程切人的最长尝试时间 (秒)
    SWITCH_KEY_INTERVAL: float = 0.12  # 连按数字键的间隔 (秒)
    # 切到之后等角色站稳的时间 (秒)。很敏感 —— 实测 0.50 / 0.52 会让下一个角色的起手被吞,
    # 0.55 才稳, 别再往下压
    SWITCH_SETTLE: float = 0.55
    SETTLE_ATTACK_INTERVAL: float = 0.42
    HANDOFF_CON_WAIT: float = 0.8      # 交接时等协奏读数稳定的上限 (秒)
    HANDOFF_CON_POLL: float = 0.1
    HOLD_POLL: float = 0.1             # 长按期间轮询条件的间隔 (秒)
    # 切走前按 F 处决 —— 框架 switch_next_char() 里有 current_char.f_break(True), 直接
    # 按数字键切人会绕开它。这套轴里默认【关掉】: handoff_to() 是在 switch_to_index()
    # 之后调的, 那时候下一个角色已经站上场了, 这一下 F 会被他吃掉, 而且发生在他的 R
    # 之前 (千咲"还没按 R 就开处决"就是这么来的)。处决统一由千咲在 R 之后接
    F_BREAK_ON_HANDOFF: bool = False

    # 别人用 handoff_to() 直接切给我时打的标记, 写成类属性省掉 __init__。
    # 不能只靠 has_intro —— reset_state() 每次重读队伍都会把它清成 False, 而战斗判定
    # 一抖动就会重进战斗、重读队伍, 于是角色以为自己空手入场, 跑去走开场那套流程
    intro_pending = False
    # 切人【真正完成】那一刻的时间戳 —— in_team 认出换人成功的那一帧, 不是
    # settle_with_attack 站稳之后。循环轴的落地E 就按这个锚点计时, 差 0.55 秒
    # 就会掉进"E 按在下落段完全没反应"的失败区
    switch_confirmed_at = 0.0
    # ---- 强化E 触发: 读 E 图标的白像素占比, 亮了立刻按 (跟秧秧玄翎同一套) ----
    # 框架判图标亮不亮走的是像素占比 (box_highlighted → calculate_color_percentage),
    # resonance_available() 主动传 check_color=False 把这段跳过了, 所以自己读
    E_LIT_BOX: str = 'box_resonance'
    E_LIT_COLOR = {'r': (200, 255), 'g': (200, 255), 'b': (200, 255)}
    # 0.13, 跟秧秧同一个值。千咲实测亮起时 0.1619, 落在秧秧标定的亮起区间 0.158~0.211 内
    E_LIT_THRESHOLD: float = 0.13
    E_LIT_CONFIRM: int = 2         # 连续这么多次过阈值才认, 挡单点噪声
    E_LIT_POLL: float = 0.05       # 轮询间隔 (秒)
    E_LIT_MAX_WAIT: float = 6    # 等图标亮的上限 (秒), 到点没亮也照按
    # 采样打日志。已标定完关掉 —— 00:23 实测 R 结束那一刻 white=0.1619 就已经过阈,
    # 0.07s 按下强化E。要重新标定 (换角色/换界面) 再打开
    E_LIT_PROBE: bool = False
    E_LIT_PROBE_INTERVAL: float = 0.15
    GAP_ATTACK_INTERVAL: float = 0.22
    CON_CONFIRM: int = 3

    def direct_switch(self, slot=None, assume_intro=False):
        """按数字键直接切到指定队伍位置 (1-based), 并自己补上框架的交接记账。

        Args:
            slot: 不传就用 NEXT_SLOT。
            assume_intro: True 时不读协奏, 直接认定是满的。刚放完大招要用这个 ——
                能量环读数滞后会把 has_intro 误判成 False, 下一个角色就拿不到变奏增益。
        """
   
        if slot is None:
            return False
        target = self.char_at_slot(slot)
        if target is None or target is self:
            return False

        has_intro = assume_intro
        if not self.switch_to_slot(slot):
            self.logger.warning(f'direct switch to slot {slot} failed')
            return False
        self.logger.info(f'direct switched to slot {slot} ({target.char_name}, intro={has_intro})')
        self.handoff_to(target, has_intro)
        return True
        
    def switch_to_slot(self, slot):
        if not 1 <= slot <= len(self.task.chars):
            return False
        target = self.task.chars[slot - 1]
        if not self.task.request_rotation_switch(self, target, self.SWITCH_TIMEOUT):
            return False
        self.switch_confirmed_at = time.time()
        return True
        
    def handoff_to(self, target, has_intro):
        """把场上角色交接给 target —— 复刻 switch_next_char() 内部那套记账。

        直接按数字键切人绕开了框架的交接逻辑, 必须自己补上, 否则:
          - 没人的 is_current_char 是 True → get_current_char() 返回 None → 下一帧崩溃;
          - has_intro / last_outro_time 不更新, 下一个角色拿不到变奏。
        """
        self.task.in_liberation = False
        super().switch_out(con_full=has_intro)
        target.is_current_char = True
        target.has_intro = has_intro
        if has_intro and hasattr(target, 'note_intro_handoff'):
            # has_intro 是易失的, 再给对方补一个它自己保管的持久标记
            target.note_intro_handoff()
        # 用 in_team 确认那一刻, 不是现在 —— 中间隔着 settle_with_attack 那 0.55 秒
        target.last_switch_in_time = self.switch_confirmed_at or time.time()
        self.switch_confirmed_at = 0.0
        if has_intro:
            now = time.time()
            self.task.add_freeze_duration(now, target.intro_motion_freeze_duration, -100)
            self.last_outro_time = now

    def settle_with_attack(self, duration):
        """等 duration 秒, 期间保持点普攻, 不干等。"""
        end = time.time() + duration
        while time.time() < end:
            self.click()
            self.sleep(min(self.SETTLE_ATTACK_INTERVAL, max(0.0, end - time.time())),
                       check_combat=False)
 
    def char_at_slot(self, slot):
        """按队伍位置 (1-based) 取角色, 越界返回 None。"""
        index = slot - 1
        for char in self.task.chars:
            if char is not None and char.index == index:
                return char
        return None
    
    def wait_e_lit(self):
        """等 E 图标变成强化高亮。期间保持点普攻, 不干等。

        返回等了多久 (秒)。超时也返回, 由调用方照样按 —— 识别失灵不该把轴卡死。
        """
        start = time.time()
        hits = 0
        last_click = -1.0
        last_probe = -1.0
        while True:
            elapsed = self.time_elapsed_accounting_for_freeze(start)
            if elapsed >= self.E_LIT_MAX_WAIT:
                self.logger.info(f'chisa: e icon not lit in {self.E_LIT_MAX_WAIT:.1f}s, '
                                 f'pressing anyway')
                return elapsed

            if elapsed - last_click >= self.GAP_ATTACK_INTERVAL:
                last_click = elapsed
                self.click()

            white = self.e_icon_white()
            if self.E_LIT_PROBE and elapsed - last_probe >= self.E_LIT_PROBE_INTERVAL:
                last_probe = elapsed
                self.logger.info(f'chisa probe t={elapsed:.2f}s white={white:.4f}')

            hits = hits + 1 if white >= self.E_LIT_THRESHOLD else 0
            if hits >= self.E_LIT_CONFIRM:
                return elapsed
            self.sleep(self.E_LIT_POLL)

    def e_icon_white(self):
        """E 技能图标框里的白像素占比。读不到时返回 -1, 不让它把轴卡住。"""
        try:
            box = self.task.get_box_by_name(self.E_LIT_BOX)
            return self.task.calculate_color_percentage(self.E_LIT_COLOR, box)
        except Exception as e:
            self.logger.info(f'chisa: e icon probe failed ({e})')
            return -1

    def must_con_full(self):
        #必须协奏满才能继续流程，没大一直普攻到满
        start = time.time()
        hits = 0
        last_click = -1.0
        last_probe = -1.0
        while True:
            elapsed = self.time_elapsed_accounting_for_freeze(start)
            if elapsed >= self.E_LIT_MAX_WAIT:
                self.logger.info(f'cartethyia: e icon not lit in {self.E_LIT_MAX_WAIT:.1f}s, '
                                 f'pressing anyway')
                return elapsed

            if elapsed - last_click >= self.GAP_ATTACK_INTERVAL:
                last_click = elapsed
                self.click()
            #self.logger.info(f'cartethyia 协奏未满')
            if self.con_full_confirmed():
                return
            self.logger.info(f'cartethyia 协奏未满 用时{elapsed}')
            self.sleep(self.E_LIT_POLL)

    def con_full_confirmed(self):
        """协奏满不满 —— 连读 CON_CONFIRM 帧都满才认。

        绕开 BaseChar.is_con_full() 的缓存 (`if self.current_con == 1: return True`)
        直接问 task: 那个缓存一旦被写成 1 就粘住不放, 只有"满协奏离场"才会清零,
        用它做 gate 等于把误判永久化。
        """
        for i in range(self.CON_CONFIRM):
            if not self.task.is_con_full():
                return False
            if i + 1 < self.CON_CONFIRM:
                self.task.next_frame()  # 换一帧再读, 否则读的是同一张图
        return True
 