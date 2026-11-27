import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import numpy as np
from dataclasses import replace

from src.task.GloryHillTask import (
    AUTO_PRESET, CLASSIC_DECK_RECIPES, DECK_SLOT_POSITIONS, REKINDLED_BIPOLAR_DECK, REKINDLED_CORE_DISMISS,
    REKINDLED_BURST_DECK, REKINDLED_BURST_TRIAL_DECK, REKINDLED_BURST_TUNE_RESERVE, REKINDLED_GOD_KING_CORE, REKINDLED_JUNK,
    REKINDLED_MAP_OPPONENT, REKINDLED_PLANS,
    REKINDLED_SUMMON_DECK,
    REKINDLED_TUNING_DECK, REKINDLED_TUNING_KEEP, REKINDLED_WANBIAN_BASE, REKINDLED_WANBIAN_DECK, RESULT_RANK,
    REKINDLED_RECIPES, REKINDLED_RETURN_PICKER, RESULT_RANK_TITLE,
    GloryHillTask, RekindledRecipeUnavailable, classic_opening_keep, rekindled_card_value,
)
from src.task.rekindled_playbook import REKINDLED_BASES
from src.task.glory_hill import (
    BEAR, CHIME, CHOP, CLERIC, CONSTRUCT, CORE, LIZARD, MACHINE, MORPH, NOBLE, PIG, PUFFER, ROCK,
    APE, HAND_Y, HERON, HUNTER, PUPPET, RECYCLE, RIPPER, SCORPION, SLOT_Y, SLOTS, TURTLE, VANGUARD, Board, Card, Move,
    BRANT_PLAN, CLASSIC_RULES, FUSION_PLAN, RULES_BY_EVENT, challenge_plan, challenge_plans,
    detect_duel_event,
    choose_fusion_move, choose_move, choose_ripper_move, hand_headers, same_card_art,
)


class TestGloryHill(unittest.TestCase):
    def setUp(self):
        self.rock = Card(800, 1, 1, ROCK)
        self.pig = Card(638, 1, 1, PIG)
        self.bear = Card(962, 3, 3, BEAR)
        self.board = Board(
            round=3, count=4, energy=2,
            occupied=(True, True, True, False, True, False, False),
            hand=(self.pig, self.rock, self.bear),
            stages=(1, 1, 1, None, 1, None, None),
            field_names=(SCORPION, LIZARD, CLERIC, '', SCORPION, '', ''),
        )

    def test_wing_guard_combo_replans_after_each_play(self):
        self.assertEqual(choose_move(self.board), Move('morph', self.pig))
        energised = replace(self.board, energy=4, hand=(self.rock, self.bear))
        self.assertEqual(choose_move(energised), Move('tune', self.rock, 1))
        staged = replace(energised, energy=3, hand=(self.bear,), stages=(1, 2, 1, None, 1, None, None),
                         field_names=(SCORPION, ROCK, CLERIC, '', SCORPION, '', ''), wing_guard=frozenset({1}))
        self.assertEqual(choose_move(staged), Move('tune', self.bear, 1))

    def test_core_uses_open_slot_even_with_zero_energy(self):
        core = Card(800, 8, 0, CORE)
        full = replace(self.board, hand=(core,))
        self.assertEqual(choose_move(full), Move('recycle_board', None, 4))
        open_board = replace(full, count=3, energy=0, occupied=(True, True, True, False, False, False, False),
                             stages=(1, 1, 1, None, None, None, None),
                             field_names=(SCORPION, LIZARD, CLERIC, '', '', '', ''))
        self.assertEqual(choose_move(open_board), Move('core', core, 4))

    def test_unknown_one_cost_card_does_not_inherit_default_strategy(self):
        unknown = replace(self.board, hand=(Card(800, 1, 1, '未验证卡牌'), Card(962, 1, 1, CHOP)))
        with self.assertRaisesRegex(ValueError, 'unsupported'):
            choose_move(unknown)


class TestGloryHillDeckBuilder(unittest.TestCase):
    def setUp(self):
        self.task = Mock(spec=GloryHillTask)
        self.task._deck_slots.return_value = DECK_SLOT_POSITIONS
        self.task._rekindled_named_deck_tile.return_value = None
        self.task._find_rekindled_named_deck.return_value = None
        self.task._build_confirmation.return_value = None
        self.task._quick_build_open.return_value = False
        self.task._wait_visible.side_effect = lambda check, **kwargs: check()

    def test_existing_deck_is_left_untouched(self):
        self.task._deck_editor_counts.return_value = (1, 1, 20)
        with self.assertRaisesRegex(RuntimeError, '空卡组'):
            GloryHillTask._build_deck(self.task, AUTO_PRESET)

    def test_saved_rekindled_recipe_is_found_after_the_list_scrolls(self):
        def box(name, x, y):
            return SimpleNamespace(name=name, center=lambda: (x, y))

        self.task.width, self.task.height = 2560, 1440
        self.task._exact.side_effect = lambda region, text: text == '卡组构筑'
        tile = box('热熔召集', 1410, 804)
        self.task.ocr.return_value = [
            box('1/1□20/20', 2211, 456), tile, box('Φ1/1', 1990, 802),
            box('1/1□20/20', 2212, 802),
        ]
        self.assertIs(GloryHillTask._rekindled_named_deck_tile(self.task, '热熔召集'), tile)
        self.task._click_visible.assert_not_called()

    def test_missing_cards_prevent_confirmation(self):
        name = SimpleNamespace(name='战锋重铸')
        self.task._deck_editor_counts.return_value = (0, 0, 0)
        self.task._quick_build_open.side_effect = [False, True]
        self.task._read_presets.return_value = [(name, object(), 21, 22)]
        with self.assertRaisesRegex(RuntimeError, '集齐 22 张'):
            GloryHillTask._build_deck(self.task, AUTO_PRESET)
        self.task._click_visible.assert_called_once()
        self.task._confirm_quick_build.assert_not_called()

    def test_saved_deck_must_match_selected_slot(self):
        self.task._selected_deck_slot.return_value = 0
        self.assertFalse(GloryHillTask._saved_deck_visible(self.task, 1))
        self.task._read.assert_not_called()

    def test_saved_preset_must_match_slot_title(self):
        self.task._exact.side_effect = lambda region, text: text == '卡组构筑'
        self.task._selected_deck_slot.return_value = 3
        self.task._deck_slot_counts.return_value = (1, 1, 20)
        self.task._deck_slot_named.return_value = None
        self.assertFalse(GloryHillTask._saved_deck_visible(self.task, 3, '战锋重铸'))
        self.assertTrue(GloryHillTask._saved_deck_visible(self.task, 3))
        self.task._deck_slot_named.return_value = object()
        self.assertTrue(GloryHillTask._saved_deck_visible(self.task, 3, '战锋重铸'))

    def test_rekindled_builder_names_the_draft_before_saving(self):
        preset = '战锋重铸'
        name = SimpleNamespace(name=preset)
        save = object()
        self.task._deck_editor_counts.side_effect = [(0, 0, 0), (1, 1, 20)]
        self.task._quick_build_open.side_effect = [False, True]
        self.task._read_presets.return_value = [(name, object(), 22, 22)]
        self.task._exact.side_effect = lambda region, text: save if text == '保存卡组' else object()

        self.assertEqual(GloryHillTask._build_deck(self.task, preset), preset)

        self.assertIn(call._name_deck(preset), self.task.mock_calls)
        self.assertLess(self.task.mock_calls.index(call._name_deck(preset)),
                        self.task.mock_calls.index(call._click_visible(save, down_time=.12)))
        self.task._saved_deck_visible.assert_called_once_with(None, preset)

    def test_challenge_build_can_use_the_fourth_slot(self):
        self.task._empty_deck_slot.side_effect = [False, False, False, True]
        self.task._build_deck.return_value = '战锋重铸'
        self.assertEqual(GloryHillTask._build_in_empty_slot(self.task, AUTO_PRESET), '战锋重铸')
        self.task._choose_deck_slot.assert_called_once_with(3)
        self.task._build_deck.assert_called_once_with(AUTO_PRESET)

    def test_rekindled_loadout_builds_and_equips_only_when_needed(self):
        self.task._rekindled_player_deck_complete.side_effect = [False, True]
        self.task._deck_slot_named.return_value = None
        self.task._exact.return_value = object()
        self.assertTrue(GloryHillTask._prepare_rekindled_deck(self.task, '战锋重铸'))
        self.task._build_in_empty_slot.assert_called_once_with('战锋重铸')
        self.task._click_visible.assert_called_once()

    def test_rekindled_loadout_keeps_the_current_complete_deck_if_preset_is_missing(self):
        self.task._rekindled_player_deck_complete.return_value = True
        self.task._deck_slot_named.return_value = None
        self.task._exact.return_value = None
        self.assertFalse(GloryHillTask._prepare_rekindled_deck(self.task, '战锋重铸'))
        self.task._inspection_click.assert_called_once_with(1508, 53)
        self.task._build_in_empty_slot.assert_not_called()
        self.task._click_visible.assert_not_called()

    def test_rekindled_ragnhild_rotates_deck_and_duelist_after_loss(self):
        plan = REKINDLED_PLANS['拉格希尔德']
        self.task._prepare_rekindled_deck.return_value = True
        self.task._select_rekindled_duelist.return_value = True

        first_deck = GloryHillTask._prepare_rekindled_loadout(self.task, plan, None)
        retry_deck = GloryHillTask._prepare_rekindled_loadout(self.task, plan, first_deck)

        self.assertEqual((first_deck, retry_deck), (REKINDLED_SUMMON_DECK, '战锋重铸'))
        self.assertEqual(self.task._prepare_rekindled_deck.call_args_list, [
            call(REKINDLED_SUMMON_DECK, build_missing=True), call('战锋重铸', build_missing=True),
        ])
        self.assertEqual(self.task._select_rekindled_duelist.call_args_list, [call('尤诺'), call('尤诺')])

    def test_missing_preferred_recipe_is_built_and_selected_even_with_a_complete_current_deck(self):
        self.task._rekindled_player_deck_complete.return_value = True
        self.task._exact.side_effect = lambda region, name: name in ('卡组构筑', '选择卡组')
        tile = Mock()
        self.task._rekindled_named_deck_tile.return_value = tile
        self.task._wait_visible.side_effect = [tile, object(), True]

        self.assertTrue(GloryHillTask._prepare_rekindled_deck(self.task, REKINDLED_SUMMON_DECK))

        self.task._build_rekindled_recipe.assert_called_once_with(REKINDLED_SUMMON_DECK, search_existing=False)
        self.task._rekindled_editor_click.assert_called_once_with(tile.center())
        self.task._build_in_empty_slot.assert_not_called()

    def test_unaffordable_preferred_recipe_leaves_editor_and_returns_to_challenge(self):
        self.task._rekindled_player_deck_complete.return_value = True
        self.task._build_rekindled_recipe.side_effect = RekindledRecipeUnavailable('配方余额不足')
        self.task._exact.side_effect = [False, True, True, True, False]

        self.assertFalse(GloryHillTask._prepare_rekindled_deck(self.task, REKINDLED_SUMMON_DECK))

        self.task._rekindled_editor_click.assert_called_once_with(self.task._screen_point(1508, 53))
        self.task._inspection_click.assert_called_once_with(1508, 53)
        self.task._click_visible.assert_not_called()

    def test_rekindled_nana_skips_unavailable_alternate_without_building_it(self):
        self.task._prepare_rekindled_deck.side_effect = [False, True]
        plan = REKINDLED_PLANS['N.A.N.A.']

        self.assertEqual(GloryHillTask._prepare_rekindled_loadout(self.task, plan, '战锋重铸'), '战锋重铸')

        self.assertEqual(self.task._prepare_rekindled_deck.call_args_list, [
            call(REKINDLED_SUMMON_DECK, build_missing=False), call('战锋重铸', build_missing=True),
        ])
        self.task._select_rekindled_duelist.assert_called_once_with('尤诺')

    def test_late_rekindled_opponents_require_their_trait_and_use_the_bipolar_deck(self):
        recipe, prices = REKINDLED_RECIPES[REKINDLED_BIPOLAR_DECK]
        self.assertEqual((recipe['倒转之塔'], recipe['海维夏'], sum(recipe.values())), (1, 1, 22))
        for reward in ('双极·渊陨重锋', '双极·星升辉铳'):
            self.assertEqual(recipe[reward], 2)
            self.assertNotIn(reward, prices)

        plan = REKINDLED_PLANS['伊温德']
        self.task.ocr.return_value = [SimpleNamespace(name='失去生命时，失去的'), SimpleNamespace(name='生命 − １。')]
        self.assertTrue(GloryHillTask._rekindled_trait_matches(self.task, plan))
        self.assertFalse(GloryHillTask._rekindled_trait_matches(self.task, REKINDLED_PLANS['伊洛妮']))
        self.task._prepare_rekindled_deck.return_value = True
        self.task._select_rekindled_duelist.return_value = True

        self.assertEqual(GloryHillTask._prepare_rekindled_loadout(self.task, plan, None), REKINDLED_BIPOLAR_DECK)
        self.task._select_rekindled_duelist.assert_called_once_with('赞妮')

    def test_aldo_tries_the_complete_burst_recipe_before_using_the_saved_trial_deck(self):
        recipe, prices = REKINDLED_RECIPES[REKINDLED_BURST_DECK]
        self.assertEqual((recipe['无冠之心'], recipe['罗蕾莱'], sum(recipe.values())), (1, 1, 22))
        self.assertEqual(sum(prices.values()), 6400)
        self.task._prepare_rekindled_deck.side_effect = [False, True]
        self.task._select_rekindled_duelist.return_value = True

        self.assertEqual(GloryHillTask._prepare_rekindled_loadout(
            self.task, REKINDLED_PLANS['阿尔多'], None), REKINDLED_BURST_TRIAL_DECK)
        self.assertEqual(self.task._prepare_rekindled_deck.call_args_list, [
            call(REKINDLED_BURST_DECK, build_missing=True), call(REKINDLED_BURST_TRIAL_DECK, build_missing=False),
        ])
        self.task._select_rekindled_duelist.assert_called_once_with('赞妮')

    def test_rekindled_recipe_checks_total_cost_before_buying_any_card(self):
        self.task._deck_editor_counts.return_value = (0, 0, 0)
        recipe = {'湮灭棱镜': 2, '振铎乐师': 2}
        prices = {'湮灭棱镜': 600, '振铎乐师': 2000}
        self.task._rekindled_catalog_position.return_value = (
            {'湮灭棱镜': (1, 220, 447, None), '振铎乐师': (1, 436, 447, None)}, (1, 1),
        )
        self.task._rekindled_catalog_name.return_value = '湮灭棱镜'
        self.task._rekindled_catalog_page_number.return_value = (1, 1)
        self.task._number.side_effect = [600, 700]
        self.task._check_rekindled_unlock_budget.side_effect = (
            lambda *args: GloryHillTask._check_rekindled_unlock_budget(self.task, *args))

        with self.assertRaisesRegex(RuntimeError, '2600'):
            GloryHillTask._fill_rekindled_recipe(self.task, recipe, REKINDLED_TUNING_DECK, prices)

        self.task._unlock_rekindled_catalog_card.assert_not_called()
        self.assertEqual(self.task._screen_point.call_args_list, [call(220, 447), call(1508, 54)])

    def test_quick_build_cannot_overwrite_another_full_deck_as_the_burst_trial(self):
        self.task._build_confirmation.return_value = None
        self.task._quick_build_open.return_value = None
        self.task._deck_editor_counts.return_value = (1, 1, 20)
        self.task._exact.return_value = None

        with self.assertRaisesRegex(RuntimeError, '试验组'):
            GloryHillTask._build_deck(self.task, REKINDLED_BURST_DECK, replace_burst_trial=True)

        self.task._click_visible.assert_not_called()

    def test_burst_trial_buys_only_iron_shadows_after_budget_and_swap_checks(self):
        incoming, outgoing = '隐迹铁影', '游鳞机枢'
        targets = {incoming: (1, 220, 447, None)}
        prices = REKINDLED_RECIPES[REKINDLED_BURST_DECK][1]
        for balance_ok, outgoing_stock in ((False, 0), (True, 1), (True, 0)):
            with self.subTest(balance_ok=balance_ok, outgoing_stock=outgoing_stock):
                task = Mock(spec=GloryHillTask)
                task._rekindled_catalog_page_number.return_value = (1, 1)
                task._rekindled_catalog_position.return_value = (
                    {**targets, outgoing: (1, 436, 447, outgoing_stock)}, (1, 1))
                task._unlock_rekindled_catalog_card.return_value = 2
                if not balance_ok:
                    task._check_rekindled_unlock_budget.side_effect = RekindledRecipeUnavailable('余额不足')

                saved = GloryHillTask._upgrade_rekindled_burst_trial_iron_shadows(task, targets, prices)

                if balance_ok and outgoing_stock == 0:
                    self.assertTrue(saved)
                    task._unlock_rekindled_catalog_card.assert_called_once_with(incoming, 2000)
                    task._rekindled_replace_cards.assert_called_once_with(outgoing, incoming, 2)
                else:
                    self.assertFalse(saved)
                    task._unlock_rekindled_catalog_card.assert_not_called()
                    task._click_visible.assert_not_called()

    def test_classic_builder_never_starts_with_cards_already_in_the_draft(self):
        self.task._challenge_button.return_value = None
        self.task._classic_deck_editor_counts.return_value = (0, 3)
        with self.assertRaisesRegex(RuntimeError, '旧版空卡组'):
            GloryHillTask._build_classic_deck(self.task, BRANT_PLAN.deck)
        self.task._find_classic_recipe_cards.assert_not_called()
        self.task._click_visible.assert_not_called()

    def test_rekindled_summon_recipe_uses_unlocked_reward_only_with_enough_copies(self):
        recipe = {'风鬃狼': 2}
        for stock, expected in ((None, '风鬃狼'), (1, '风鬃狼'), (2, '魔王河豚')):
            with self.subTest(stock=stock):
                task = Mock(spec=GloryHillTask)
                task._deck_editor_counts.side_effect = [(0, 0, 0), (1, 1, 20)]
                task._rekindled_catalog_position.return_value = (
                    {'风鬃狼': (1, 220, 447, 2), '魔王河豚': (1, 436, 447, stock)}, (1, 1))
                task._rekindled_catalog_name.return_value = expected
                task._rekindled_catalog_page_number.return_value = (1, 1)
                task._rekindled_catalog_stock.side_effect = [1, 0]
                task._wait_visible.side_effect = lambda check, **kwargs: check()
                task._rekindled_named_deck_tile.return_value = True

                self.assertEqual(GloryHillTask._fill_rekindled_recipe(task, recipe, REKINDLED_SUMMON_DECK),
                                 REKINDLED_SUMMON_DECK)
                task._screen_point.assert_any_call(436 if stock == 2 else 220, 447)
                task._unlock_rekindled_catalog_card.assert_not_called()
        self.assertEqual(recipe, {'风鬃狼': 2})

    def test_classic_builder_keeps_save_disabled_when_catalog_cannot_supply_recipe(self):
        self.task._challenge_button.return_value = None
        self.task._classic_deck_editor_counts.return_value = (0, 0)
        self.task._fill_classic_deck.side_effect = (
            lambda core, ordinary, counts=(0, 0): GloryHillTask._fill_classic_deck(
                self.task, core, ordinary, counts))
        self.task._find_classic_recipe_cards.side_effect = RuntimeError('旧版目录未识别到可加入的声骸')
        with self.assertRaisesRegex(RuntimeError, '旧版目录'):
            GloryHillTask._build_classic_deck(self.task, FUSION_PLAN.deck)
        self.task._name_deck.assert_not_called()
        self.task._click_visible.assert_not_called()

    def test_classic_filler_tops_up_an_unfinished_draft_without_rescanning_when_full(self):
        core, ordinary = CLASSIC_DECK_RECIPES[BRANT_PLAN.deck]
        self.task._find_classic_recipe_cards.return_value = {name: (1, .13, .50) for name in (core, *ordinary)}
        # A draft already at 1/1 + 20/20 needs no catalog work and must not scroll the pages.
        self.assertEqual(GloryHillTask._fill_classic_deck(self.task, core, ordinary, (1, 20)), (1, 20))
        self.task._find_classic_recipe_cards.assert_not_called()
        self.task._classic_catalog_turn_page.assert_not_called()

    def test_classic_filler_accepts_a_partial_draft_as_the_baseline(self):
        core, ordinary = CLASSIC_DECK_RECIPES[BRANT_PLAN.deck]
        locations = {name: (1, .13, .50) for name in (core, *ordinary)}
        self.task._find_classic_recipe_cards.return_value = locations
        self.task._classic_catalog_page.return_value = (1, 7)
        # 15 ordinary cards are already in the unfinished draft.
        counts = [(1, n) for n in range(15, 20)] + [(1, 20), (1, 20)]
        self.task._classic_deck_editor_counts.side_effect = counts
        add = Mock()
        self.task._classic_catalog_card.return_value = (object(), add)
        result = GloryHillTask._fill_classic_deck(self.task, core, ordinary, (1, 15))
        self.assertEqual(result, (1, 20))
        self.assertEqual(self.task._click_visible.call_count, 5)
        self.task._find_classic_recipe_cards.assert_called_once_with((core, *ordinary), baseline=(1, 15))

    def test_classic_catalog_scan_accepts_the_draft_baseline(self):
        self.task._read.return_value = (None, None)
        self.task._classic_catalog_page.return_value = (1, 1)
        self.task._classic_catalog_card.return_value = None
        self.task._classic_deck_editor_counts.return_value = (1, 15)
        with self.assertRaisesRegex(RuntimeError, '旧版目录'):
            GloryHillTask._find_classic_recipe_cards(self.task, ('飞廉之猩',), baseline=(1, 15))
        # The unfinished draft is the expected baseline, so no mismatch is reported.
        self.task._close_classic_catalog_card.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, '原卡组计数'):
            GloryHillTask._find_classic_recipe_cards(self.task, ('飞廉之猩',), baseline=(0, 0))

    def test_classic_builder_confirms_twenty_one_cards_before_saving(self):
        deck = BRANT_PLAN.deck
        core, ordinary = CLASSIC_DECK_RECIPES[deck]
        positions = {name: (1, .13, .50) for name in (core, *ordinary)}
        self.task._challenge_button.return_value = None
        self.task._classic_deck_editor_counts.side_effect = [(0, 0), *((1, n) for n in range(21)), (1, 20)]
        self.task._fill_classic_deck.side_effect = (
            lambda core, ordinary, counts=(0, 0): GloryHillTask._fill_classic_deck(
                self.task, core, ordinary, counts))
        self.task._find_classic_recipe_cards.return_value = positions
        self.task._classic_catalog_page.return_value = (1, 4)
        add = Mock()
        self.task._classic_catalog_card.return_value = (object(), add)
        self.assertEqual(GloryHillTask._build_classic_deck(self.task, deck), deck)
        self.assertEqual(self.task._classic_catalog_card.call_count, 21)
        self.task._name_deck.assert_called_once_with(deck)
        self.assertEqual(self.task._click_visible.call_args_list[:-1], [call(add, down_time=.14)] * 21)
        self.task._classic_saved_deck_visible.assert_called_once_with(deck)


class TestRekindledProgression(unittest.TestCase):
    def setUp(self):
        self.task = Mock(spec=GloryHillTask)
        self.task._wait_visible.side_effect = lambda check, **kwargs: check()

    def test_ice_map_completed_does_not_start_a_rematch(self):
        self.assertEqual(GloryHillTask._advance_ice_map(self.task, 12), '挑战成功')
        self.task._go_to_rekindled_opponent.assert_not_called()

    def test_ice_map_requires_new_first_win_after_reward(self):
        self.task.ocr.return_value = [SimpleNamespace(name='约翰')]
        self.task._exact.return_value = True
        self.task._run_rekindled_challenge.return_value = '挑战成功'
        self.task._ice_progress.return_value = 11
        with self.assertRaisesRegex(RuntimeError, '未确认冰原首胜计数增加'):
            GloryHillTask._advance_ice_map(self.task, 11)
        self.task._ice_progress.return_value = 12
        self.assertEqual(GloryHillTask._advance_ice_map(self.task, 11), '挑战成功')

    def test_ice_dialogue_can_select_an_answer_without_a_speaker(self):
        self.task._challenge_button.side_effect = [False, True]
        self.task._opponent_name.return_value = '约翰'
        self.task._rekindled_world_hud.return_value = False
        self.task.ocr.return_value = [SimpleNamespace(name='卡利古拉不是被刺杀的吗？')]
        self.task._drag_input = Mock()
        GloryHillTask._ice_dialogue(self.task, '约翰')
        self.task._drag_input.send_key.assert_called_once_with('f', down_time=.14)

    def test_tactic_reward_can_be_the_first_screen_after_victory(self):
        self.task._result.return_value = SimpleNamespace(name='挑战成功')
        self.task._exact.side_effect = lambda region, text: object() if text == '获得战术' else None
        self.task._rekindled_reward_stage.side_effect = lambda: GloryHillTask._rekindled_reward_stage(self.task)

        GloryHillTask._finish_rekindled_victory(self.task)

        self.task.click_relative.assert_called_once()
        self.task._wait_for_input.assert_not_called()
        self.task._claim_rekindled_rewards.assert_called_once()

    def test_crafting_tutorial_resumes_from_card_inspection_hint(self):
        self.task._rekindled_craft_tutorial_step.return_value = 'inspect'
        self.task._rekindled_craft_reward_owned.return_value = True
        self.task._exact.side_effect = lambda region, text: SimpleNamespace(name=text)

        self.assertEqual(GloryHillTask._rekindled_craft_tutorial(self.task), '创生密室')

        self.task._inspection_click.assert_called_once_with(650, 448)
        self.task._click_visible.assert_called_once_with(SimpleNamespace(name='解锁'), down_time=.14)

    def test_map_selection_skips_completed_and_unavailable_opponents(self):
        completed, locked, available = object(), object(), object()
        self.task._open_rekindled_roster.return_value = {
            '卡利斯': completed, '绫': locked, 'N.A.N.A.': available,
        }
        self.task._rekindled_row_completed.side_effect = lambda row: row is completed
        rows = {'绫': locked, 'N.A.N.A.': available}
        selected = None

        def locate(region, text):
            if region == REKINDLED_MAP_OPPONENT:
                return selected if selected is rows.get(text) else None
            if text in rows:
                return rows[text]
            if selected is available and text in ('首胜奖励', '前往'):
                return object()
            return None

        def click(box, **kwargs):
            nonlocal selected
            selected = box

        self.task._exact.side_effect = locate
        self.task._click_visible.side_effect = click

        self.assertEqual(GloryHillTask._next_rekindled_opponent(self.task, set()), 'N.A.N.A.')
        self.assertEqual(self.task._click_visible.call_args_list, [
            call(locked, down_time=.15), call(available, down_time=.15),
        ])

    def test_campaign_keeps_progress_across_a_victory_then_stops_on_defeat(self):
        self.task._rekindled_reward_stage.return_value = None
        self.task._rekindled_craft_tutorial_step.return_value = None
        self.task._rekindled_craft_reward_owned.return_value = False
        self.task._rekindled_anita_objective.return_value = False
        self.task._challenge_button.return_value = None
        self.task._rekindled_campaign_entry.return_value = object()
        self.task._open_rekindled_terminal_after_defeat.return_value = False
        seen = []

        def select(defeated):
            seen.append(set(defeated))
            return '绫' if not defeated else 'N.A.N.A.'

        self.task._next_rekindled_opponent.side_effect = select
        self.task._run_rekindled_campaign.side_effect = ['挑战成功', '挑战失败']

        self.assertEqual(GloryHillTask._advance_rekindled_campaign(self.task), '挑战失败')
        self.assertEqual(seen, [set(), {'绫'}])
        self.assertEqual(self.task._run_rekindled_campaign.call_args_list, [call('绫'), call('N.A.N.A.')])

    def test_campaign_tries_another_opponent_after_leaving_defeat(self):
        self.task._rekindled_reward_stage.return_value = None
        self.task._rekindled_craft_tutorial_step.return_value = False
        self.task._rekindled_craft_reward_owned.return_value = False
        self.task._rekindled_anita_objective.return_value = False
        self.task._challenge_button.return_value = None
        self.task._rekindled_campaign_entry.return_value = object()
        self.task._open_rekindled_terminal_after_defeat.return_value = True
        self.task._next_rekindled_opponent.side_effect = ['绫', 'N.A.N.A.', None]
        self.task._run_rekindled_campaign.side_effect = ['挑战失败', '挑战成功']

        self.assertEqual(GloryHillTask._advance_rekindled_campaign(self.task), '挑战失败')

        self.task._open_rekindled_terminal_after_defeat.assert_called_once_with('绫')
        self.assertEqual(self.task._run_rekindled_campaign.call_args_list, [call('绫'), call('N.A.N.A.')])

    def test_campaign_leaves_the_retry_dialogue_if_it_opens_after_the_world_hud(self):
        self.task._exact.side_effect = [None, object()]
        self.task._challenge_button.side_effect = [None, object()]
        self.task._opponent_name.return_value = '乔娜'
        self.task._rekindled_challenge.return_value = True
        self.task._rekindled_world_hud.return_value = True
        self.task._open_rekindled_terminal.side_effect = [False, True]
        self.task._drag_input = Mock()

        self.assertTrue(GloryHillTask._open_rekindled_terminal_after_defeat(self.task, '乔娜'))
        self.task._follow_rekindled_intro.assert_called_once_with('乔娜')
        self.task._drag_input.send_key.assert_called_once_with('esc', down_time=.18)

    def test_rekindled_terminal_retries_while_world_hud_is_visible(self):
        self.task._exact.return_value = None
        self.task._rekindled_world_hud.return_value = True
        self.task._wait_visible.side_effect = [None, object()]
        self.task._drag_input = Mock()

        self.assertTrue(GloryHillTask._open_rekindled_terminal(self.task))
        self.assertEqual(self.task._drag_input.send_key.call_args_list, [
            call('esc', down_time=.18), call('esc', down_time=.18),
        ])


class TestFusionDeck(unittest.TestCase):
    def test_early_noble_uses_three_energy_only_after_second_tune_level(self):
        noble = Card(800, 3, 3, NOBLE)
        machine = Card(960, 3, 3, MACHINE)
        board = Board(2, 1, 2, (False, False, True, False, False, False, False), (noble, machine),
                      (None, None, 2, None, None, None, None), ('', '', LIZARD, '', '', '', ''))
        self.assertEqual(choose_fusion_move(board), Move('recycle', machine))
        self.assertEqual(choose_fusion_move(replace(board, energy=3, hand=(noble,))), Move('tune', noble, 2))
        self.assertIsNone(choose_fusion_move(replace(board, stages=(None, None, 1, None, None, None, None))))

    def test_machine_inherits_taunt_and_tough_from_same_front_slot(self):
        machine = Card(800, 3, 3, MACHINE)
        noble = Card(960, 3, 3, NOBLE)
        board = Board(2, 1, 3, (False, False, True, False, False, False, False), (machine, noble),
                      (None, None, 2, None, None, None, None), ('', '', PUFFER, '', '', '', ''),
                      tough=frozenset({2}))
        self.assertEqual(choose_fusion_move(board), Move('tune', machine, 2))

    def test_construct_frees_slot_without_recycling_an_upgraded_unit(self):
        core = Card(800, 8, 0, CONSTRUCT)
        board = Board(5, 4, 0, (True, True, True, False, True, False, False), (core,),
                      (5, 2, 5, None, 1, None, None), (NOBLE, LIZARD, BEAR, '', CHIME, '', ''))
        self.assertEqual(choose_fusion_move(board), Move('recycle_board', None, 4))


class TestDoubleRipperDeck(unittest.TestCase):
    def test_rear_ripper_uses_prepared_slot_and_recycles_spare_for_third_energy(self):
        ripper = Card(800, 3, 3, RIPPER)
        bear = Card(960, 3, 3, BEAR)
        board = Board(4, 2, 2, (False, True, False, False, True, False, False), (ripper, bear),
                      (None, 8, None, None, 2, None, None), ('', APE, '', '', VANGUARD, '', ''))
        self.assertEqual(choose_ripper_move(board), Move('recycle', bear))
        self.assertEqual(choose_ripper_move(replace(board, energy=3, hand=(ripper,))), Move('tune', ripper, 4))

    def test_brant_recycles_two_spares_if_ripper_arrives_at_one_energy(self):
        ripper = Card(800, 3, 3, RIPPER)
        bear = Card(960, 3, 3, BEAR)
        puffer = Card(1120, 1, 1, PUFFER)
        board = Board(2, 1, 1, (False, False, False, False, True, False, False),
                      (ripper, bear, puffer), (None, None, None, None, 2, None, None),
                      ('', '', '', '', VANGUARD, '', ''))
        self.assertEqual(choose_ripper_move(board, prioritize_rippers=True), Move('recycle', bear))
        after_first = replace(board, energy=2, hand=(ripper, puffer))
        self.assertEqual(choose_ripper_move(after_first, prioritize_rippers=True), Move('recycle', puffer))
        after_second = replace(board, energy=3, hand=(ripper,))
        self.assertEqual(choose_ripper_move(after_second, prioritize_rippers=True), Move('tune', ripper, 4))
        self.assertIsNone(choose_ripper_move(replace(board, hand=(ripper, bear)), prioritize_rippers=True))

    def test_turtle_is_used_at_most_once_per_deployment(self):
        turtle = Card(800, 1, 1, TURTLE)
        board = Board(3, 1, 1, (False, False, False, False, True, False, False), (turtle,),
                      (None, None, None, None, 1, None, None), ('', '', '', '', HUNTER, '', ''))
        self.assertEqual(choose_ripper_move(board), Move('morph', turtle))
        self.assertNotEqual(choose_ripper_move(board, used_turtle=True), Move('morph', turtle))


    def test_brant_tunes_stealth_onto_durable_rear_base(self):
        hunter = Card(640, 1, 1, HUNTER)
        vanguard = Card(800, 1, 1, VANGUARD)
        board = Board(1, 0, 2, (False,) * 7, (hunter, vanguard), (None,) * 7, ('',) * 7)
        self.assertEqual(choose_ripper_move(board, prioritize_rippers=True), Move('summon', hunter, 4))
        with_hunter = replace(board, count=1, energy=1, hand=(vanguard,),
                              occupied=(False, False, False, False, True, False, False),
                              stages=(None, None, None, None, 1, None, None),
                              field_names=('', '', '', '', HUNTER, '', ''))
        self.assertEqual(choose_ripper_move(with_hunter, prioritize_rippers=True), Move('tune', vanguard, 4))

    def test_ripper_deck_finishes_the_rear_base_with_an_available_one_cost_card(self):
        ripper = Card(800, 3, 3, RIPPER)
        turtle = Card(960, 1, 1, TURTLE)
        board = Board(2, 1, 5, (False, False, False, False, True, False, False), (ripper, turtle),
                      (None, None, None, None, 1, None, None), ('', '', '', '', HUNTER, '', ''))
        self.assertEqual(choose_ripper_move(board), Move('tune', turtle, 4))

    def test_brant_builds_front_taunt_while_looking_for_second_ripper(self):
        puffer = Card(800, 1, 1, PUFFER)
        hunter = Card(960, 1, 1, HUNTER)
        vanguard = Card(1120, 1, 1, VANGUARD)
        board = Board(3, 1, 2, (False, False, False, False, True, False, False),
                      (puffer, hunter, vanguard), (None, None, None, None, 5, None, None),
                      ('', '', '', '', RIPPER, '', ''))
        self.assertEqual(choose_ripper_move(board, prioritize_rippers=True), Move('summon', puffer, 2))
        with_puffer = replace(board, count=2, energy=1, hand=(hunter, vanguard),
                              occupied=(False, False, True, False, True, False, False),
                              stages=(None, None, 1, None, 5, None, None),
                              field_names=('', '', PUFFER, '', RIPPER, '', ''))
        self.assertEqual(choose_ripper_move(with_puffer, prioritize_rippers=True), Move('tune', hunter, 2))
        self.assertEqual(choose_ripper_move(replace(board, energy=1), prioritize_rippers=True),
                         Move('summon', hunter, 5))
        with_ape = replace(board, count=2, occupied=(False, False, True, False, True, False, False),
                           stages=(None, None, 0, None, 5, None, None),
                           field_names=('', '', APE, '', RIPPER, '', ''))
        self.assertEqual(choose_ripper_move(with_ape, prioritize_rippers=True), Move('summon', puffer, 1))

    def test_brant_builds_second_rear_stack_with_existing_ripper(self):
        ripper = Card(650, 3, 3, RIPPER)
        vanguard = Card(800, 1, 1, VANGUARD)
        hunter = Card(960, 1, 1, HUNTER)
        board = Board(2, 1, 2, (False, False, False, False, True, False, False),
                      (ripper, vanguard, hunter), (None, None, None, None, 5, None, None),
                      ('', '', '', '', RIPPER, '', ''))
        self.assertEqual(choose_ripper_move(board, prioritize_rippers=True), Move('summon', hunter, 5))


class TestGloryHillPreparation(unittest.TestCase):
    def test_locked_duelist_returns_to_challenge_when_selection_has_no_confirm_button(self):
        task = Mock(spec=GloryHillTask)
        task._exact.side_effect = lambda region, name: object() if name in ('战术选择', '千咲') and (
            name == '战术选择' or region[0] > .80) else None
        task._screen_point.side_effect = lambda x, y: (x, y)
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertFalse(GloryHillTask._select_rekindled_duelist(task, '千咲'))

        self.assertEqual(task._rekindled_editor_click.call_args_list, [call((126, 419)), call((1508, 53))])
        task._click_visible.assert_not_called()

    def test_heat_tuning_opening_prioritizes_energy_and_search_cards(self):
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._mulligan.return_value.center.return_value = (800, 740)

        self.assertIsNone(GloryHillTask._read_rekindled_turn(task, '荣耀狮像', REKINDLED_TUNING_KEEP))

        keep = task._mulligan_rekindled_machines.call_args.kwargs['keep']
        self.assertTrue({PIG, PUPPET, '裂变幼岩', '欺诈奇藏', '路标刻像', '湮灭棱镜'} <= keep)
        self.assertNotIn('振铎乐师', keep)
        task._drag_input.click.assert_called_once_with(800, 740, down_time=.16)

    def test_rekindled_opening_search_uses_the_strategy_target(self):
        state = (2, 1, 2)
        cases = (
            ('裂变幼岩', '路标刻像', {'tuning_deck': True}),
            ('欺诈奇藏', '转运机XE-01', {'search_transport': True}),
        )
        for card, expected, options in cases:
            with self.subTest(card=card):
                task = Mock(spec=GloryHillTask)
                task._rekindled_deployment.return_value = state
                task._rekindled_occupied.return_value = (True, False, False, False, False, False, False)
                task._rekindled_hand_costs.return_value = ((800, 676, 1), (962, 676, 3))
                task._rekindled_hand_stats.return_value = {}
                task._read_card_details.return_value = (card, set())
                task._rekindled_discover_count.return_value = 0
                task._wait_visible.side_effect = lambda check, **kwargs: check()
                task._choose_rekindled_treasure.return_value = True

                self.assertTrue(GloryHillTask._rekindled_summon(task, state, **options))

                task._drag.assert_called_once_with((800, 750), MORPH)
                task._choose_rekindled_treasure.assert_called_once_with(preferred_name=expected)

    def test_rekindled_transport_search_retries_from_raised_hand_after_drag_timeout(self):
        state = (1, 1, 3)
        task = Mock(spec=GloryHillTask)
        task._rekindled_deployment.return_value = state
        task._rekindled_occupied.return_value = (True, False, False, False, False, False, False)
        task._rekindled_hand_costs.return_value = ((800, 836, 1), (962, 836, 3))
        task._rekindled_hand_stats.return_value = {}
        task._read_card_details.return_value = ('欺诈奇藏', set())
        task._wait_visible.side_effect = [False, True]
        task._retry_rekindled_from_raised_hand.return_value = True
        task._choose_rekindled_treasure.return_value = True

        self.assertTrue(GloryHillTask._rekindled_summon(task, state, search_transport=True))

        task._drag.assert_called_once_with((800, HAND_Y), MORPH)
        task._retry_rekindled_from_raised_hand.assert_called_once_with(800, MORPH, 1)
        task._choose_rekindled_treasure.assert_called_once_with(preferred_name='转运机XE-01')

    def test_rekindled_transport_retries_unchanged_drop_from_raised_hand(self):
        state = (2, 1, 2)
        occupied = (True, False, False, False, False, False, False)
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._read.return_value = (None, '转运机XE-01')
        task._rekindled_hand_costs.return_value = ((800, 836, 1), (962, 836, 3))
        task._rekindled_deployment.side_effect = [state, state, (2, 1, 1)]
        task._rekindled_occupied.side_effect = [occupied, occupied, (True, False, True, *occupied[3:])]
        task._wait_visible.side_effect = lambda check, **kwargs: task._wait_visible.call_count > 1 and check()
        task._retry_rekindled_from_raised_hand.return_value = True
        task._activate_rekindled_transport.return_value = False
        checked = set()

        self.assertTrue(GloryHillTask._use_rekindled_transport(task, state, checked))

        task._drag.assert_called_once_with((800, HAND_Y), (SLOTS[1], SLOT_Y))
        task._retry_rekindled_from_raised_hand.assert_called_once_with(800, (SLOTS[1], SLOT_Y), 1)
        task._activate_rekindled_transport.assert_called_once_with(SLOTS[2], (2, 1, 1), ())
        self.assertEqual(checked, {(2, 2)})

    def test_rekindled_retries_deployment_after_focus_loss_with_unchanged_board(self):
        for during_drag in (False, True):
            with self.subTest(during_drag=during_drag):
                self._check_rekindled_retries_deployment(during_drag)

    def _check_rekindled_retries_deployment(self, during_drag):
        state = (1, 0, 2)
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._drag_input.clickable.return_value = True
        task._wait_for_input.side_effect = lambda *_: setattr(task._drag_input.clickable, 'return_value', True)
        task._start_confirmation.return_value = False
        task._exact.return_value = None
        task._wait_visible.return_value = state
        task._rekindled_deployment_settled.return_value = state
        task._rekindled_field_stats.return_value = ()
        task._rekindled_hand_costs.return_value = ()
        task._wait_battle.return_value = '挑战失败'
        for action in (task._play_rekindled_special_card, task._use_rekindled_domain,
                       task._use_rekindled_transport, task._rekindled_tune, task._charge_rekindled_domain):
            action.return_value = False

        def summon(*args, **kwargs):
            if task._rekindled_summon.call_count == 1:
                task._drag_interrupted = during_drag
                if not during_drag:
                    task._drag_input.clickable.return_value = False
            return False

        task._rekindled_summon.side_effect = summon

        self.assertEqual(GloryHillTask._play_rekindled(task), '挑战失败')
        self.assertEqual(task._rekindled_summon.call_count, 2)
        task._start_rekindled_battle.assert_called_once_with(state)

    def test_heat_prism_skill_accepts_delayed_board_count_without_net_energy_gain(self):
        state = (3, 3, 1)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.side_effect = [(True, True, True), (False, True, True)]
        task._read_card_details.return_value = ('热熔棱镜', {})
        task._rekindled_deployment.side_effect = [state, state, (3, 2, 1)]
        task._wait_visible.side_effect = lambda check, **kwargs: check() or check()
        checked = set()

        self.assertTrue(GloryHillTask._use_rekindled_tuning_field(task, state, checked))
        self.assertFalse(checked)
        task._click_rekindled_field_skill.assert_called_once_with(0)

    def test_wanbian_initial_tune_cannot_use_a_three_cost_card(self):
        state = (1, 1, 3)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, False, False, False, False, False, False)
        task._read_card_details.return_value = (REKINDLED_WANBIAN_BASE, set())
        task._rekindled_deployment.return_value = state
        task._rekindled_hand_costs.return_value = ((800, 676, 3),)

        self.assertFalse(GloryHillTask._tune_rekindled_wanbian(task, state, set()))

        task._drag.assert_not_called()

    def test_wanbian_failed_tune_retries_only_after_the_board_changes(self):
        state = (2, 1, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, False, False, False, False, False, False)
        task._read_card_details.side_effect = [(REKINDLED_WANBIAN_BASE, {'万变'}), ('云海妖精', set())] * 3
        task._rekindled_deployment.return_value = state
        task._rekindled_hand_costs.return_value = ((800, 676, 1),)
        task._exact.return_value = None
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        rejected = set()

        self.assertFalse(GloryHillTask._tune_rekindled_wanbian(task, state, rejected))
        self.assertFalse(GloryHillTask._tune_rekindled_wanbian(task, state, rejected))
        task._drag.assert_called_once()

        new_state = (2, 1, 3)
        task._rekindled_deployment.return_value = new_state
        self.assertFalse(GloryHillTask._tune_rekindled_wanbian(task, new_state, rejected))
        self.assertEqual(task._drag.call_count, 2)

    def test_classic_ripper_keeps_its_win_condition_and_a_base(self):
        hand = (HERON, RIPPER, VANGUARD, PIG)
        self.assertEqual(classic_opening_keep(BRANT_PLAN.deck, hand), {1, 2, 3})

    def test_classic_fusion_keeps_one_upgrade_when_opening_has_no_base(self):
        hand = (BEAR, NOBLE, MACHINE, PIG)
        self.assertEqual(classic_opening_keep(FUSION_PLAN.deck, hand), {1})

    def test_classic_campaign_refuses_to_run_with_an_unreadable_opponent(self):
        task = Mock(spec=GloryHillTask)
        task._result.return_value = None
        task._challenge_button.return_value = True
        task._rekindled_challenge.return_value = False
        task._opponent_name.return_value = ''
        with self.assertRaisesRegex(RuntimeError, '当前对手'):
            GloryHillTask._run_classic_campaign(task)
        task.run.assert_not_called()

    def test_classic_campaign_continues_on_an_existing_rank_settlement(self):
        task = Mock(spec=GloryHillTask)
        task._result.return_value = SimpleNamespace(name='挑战成功')
        task._read.return_value = (None, object())
        self.assertEqual(GloryHillTask._run_classic_campaign(task), '挑战成功')
        task._claim_classic_victory.assert_called_once_with()
        task.run.assert_not_called()

    def test_defeat_rank_screen_can_be_advanced_without_a_confirm_button(self):
        task = SimpleNamespace(
            _result=Mock(return_value=SimpleNamespace(name='挑战失败')),
            _read=Mock(side_effect=[(None, None), (None, object())]),
            _screen_point=Mock(return_value=(1280, 1152)),
        )
        self.assertEqual(GloryHillTask._defeat_action(task), (1280, 1152))
        task._read.assert_called_with(RESULT_RANK, RESULT_RANK_TITLE)
        self.assertIsNotNone(RESULT_RANK_TITLE.fullmatch('巅峰決斗家'))
        task._result.return_value.name = '挑战成功'
        self.assertIsNone(GloryHillTask._defeat_action(task))

    def test_focus_wait_reads_a_fresh_frame_when_game_returns(self):
        task = SimpleNamespace(log_info=Mock(), sleep=Mock(), next_frame=Mock(), _force_foreground=Mock())
        ready = Mock(side_effect=[False, False, False, True])
        GloryHillTask._wait_for_input(task, ready, '等待窗口')
        self.assertEqual(task.sleep.call_count, 2)
        self.assertEqual(task._force_foreground.call_count, 2)
        task.next_frame.assert_called_once_with()

    def test_hand_headers_can_use_different_rows_for_highlighted_cards(self):
        image = np.zeros((900, 1600, 3), dtype=np.uint8)
        for center, y in ((555, 831), (718, 828), (881, 831), (1044, 829)):
            image[y, center - 72:center + 72] = 200
        self.assertEqual(hand_headers(image), ((555, 831), (718, 828), (881, 831), (1044, 829)))
        image[829, 972:1116] = 0
        self.assertEqual(hand_headers(image), ())

    def test_hand_headers_find_card_centers_in_an_overlapping_hand(self):
        image = np.zeros((900, 1600, 3), dtype=np.uint8)
        starts = (322, 457, 592, 728, 863, 999, 1134)
        for start in starts[:-1]:
            image[831, start:start + 131] = 200
        image[831, starts[-1]:starts[-1] + 143] = 200
        self.assertEqual(hand_headers(image), tuple((start + 71, 831) for start in starts))

    def test_brant_retries_with_another_tactic_and_then_another_deck(self):
        first, second, third = challenge_plans('布兰特', '双镰坚守')
        self.assertEqual(first.deck, second.deck)
        self.assertEqual(second.doctrine, '适者生存')
        self.assertNotEqual(first.doctrine, second.doctrine)
        self.assertNotEqual(second.deck, third.deck)
        self.assertNotEqual(second.duelist, third.duelist)

    def test_preparation_uses_the_alternate_saved_deck_and_duelist(self):
        plans = challenge_plans('布兰特', '双镰坚守')
        start = Mock()
        task = SimpleNamespace(
            _can_click=Mock(return_value=True), next_frame=Mock(),
            _challenge_button=Mock(return_value=start), _opponent_name=Mock(return_value='布兰特'),
            _rekindled_challenge=Mock(return_value=False),
            ocr=Mock(side_effect=[[SimpleNamespace(name='在第8回合结束时剩余生命')], []]),
            _read=Mock(return_value=(('双镰坚守',), None)), _select_saved_deck=Mock(return_value=True),
            _select_duelist=Mock(), _exact=Mock(return_value=True), _start_duel=Mock(),
            _wait_visible=Mock(return_value=True), _mulligan=Mock(), log_info=Mock(),
        )
        self.assertEqual(GloryHillTask._prepare_duel(task, 2, '布兰特', plans), ('布兰特', FUSION_PLAN, 2, plans))
        task._select_saved_deck.assert_called_once_with(FUSION_PLAN)
        task._select_duelist.assert_called_once_with(FUSION_PLAN)
        task._start_duel.assert_called_once_with('布兰特')

    def test_start_duel_retries_visible_button_in_foreground(self):
        button = Mock()
        button.center.return_value = (2306, 1334)
        task = SimpleNamespace(
            _challenge_button=Mock(return_value=button), _click_visible=Mock(),
            _wait_visible=Mock(side_effect=[False, True, True]), _opponent_name=Mock(return_value='卡卡罗'),
            _drag_input=Mock(), log_info=Mock(), sleep=Mock(),
        )
        GloryHillTask._start_duel(task, '卡卡罗')
        task._click_visible.assert_called_once_with(button, down_time=.09)
        task._drag_input.click.assert_called_once_with(2306, 1334, down_time=.16)

    def test_defeat_dismissal_accepts_the_duelists_invitation_as_an_exit(self):
        """The result page can hand over to 绫's dialogue, which has neither button."""
        task = SimpleNamespace(
            _challenge_button=Mock(return_value=None),
            _exact=Mock(return_value=None),
            _rekindled_invited=Mock(return_value=True),
            _wait_for_input=Mock(), _defeat_action=Mock(return_value=None),
            send_key=Mock(), next_frame=Mock(), screenshot=Mock(), log_info=Mock(),
            _click_input=Mock(), _drag_input=Mock(),
        )
        self.assertTrue(GloryHillTask._dismiss_defeat(task) is None)
        task.screenshot.assert_not_called()
        task._defeat_action.assert_not_called()

    def test_invitation_line_is_recognised_from_the_dialogue_band(self):
        task = SimpleNamespace(
            ocr=Mock(return_value=[SimpleNamespace(name='你好啊，Yianue! 要来决斗吗？'),
                                   SimpleNamespace(name='当然了。')]),
            _exact=Mock(return_value=None))
        self.assertTrue(GloryHillTask._rekindled_invited(task))

        task.ocr = Mock(return_value=[SimpleNamespace(name='当然了。')])
        self.assertFalse(GloryHillTask._rekindled_invited(task))

    def test_dialogue_after_the_invitation_still_counts_as_the_duelist_screen(self):
        """绫 keeps talking past 要来决斗吗; the speaker name is what identifies her."""
        task = SimpleNamespace(
            ocr=Mock(return_value=[SimpleNamespace(name='太好了，那么——决斗开始！')]),
            _exact=Mock(side_effect=lambda region, name: SimpleNamespace() if name == '绫' else None))
        self.assertTrue(GloryHillTask._rekindled_invited(task))

    def test_opening_reached_without_a_preparation_page_still_keeps_the_machine_hand(self):
        """F-advancing the duelist dialogue starts the duel, so the opening comes first."""
        confirmation = SimpleNamespace(center=lambda: (800, 740))
        task = SimpleNamespace(
            _mulligan=Mock(return_value=confirmation), _mulligan_rekindled_machines=Mock(),
            _drag_input=Mock(), sleep=Mock(), next_frame=Mock(),
        )
        self.assertIsNone(GloryHillTask._read_rekindled_turn(task))
        task._mulligan_rekindled_machines.assert_called_once_with()
        task._drag_input.click.assert_called_once_with(800, 740, down_time=.16)

    def test_defeat_reopens_once_and_victory_keeps_the_settlement(self):
        plans = challenge_plans('布兰特', '双镰坚守')
        task = SimpleNamespace(
            _rules=None, next_frame=Mock(), hwnd=SimpleNamespace(exists=True), frame=object(),
            fusion_deck=False, _prepared_profile=None, config={},
            executor=SimpleNamespace(interaction=object(), device_manager=SimpleNamespace(capture_method=object())),
            _result=Mock(return_value=SimpleNamespace(name='挑战失败')),
            _return_to_challenge=Mock(), _challenge_button=Mock(return_value=True),
            _rekindled_challenge=Mock(return_value=False),
            _prepare_duel=Mock(return_value=('布兰特', plans[1], 1, plans)),
            _play_duel=Mock(return_value='挑战成功'), log_info=Mock(), screenshot=Mock(),
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()), \
                patch('src.task.GloryHillTask.PynputInteraction'):
            self.assertEqual(GloryHillTask.run(task, expected_opponent='布兰特'), '挑战成功')
        task._return_to_challenge.assert_called_once_with()
        task._prepare_duel.assert_called_once_with(1, '布兰特', ())
        task._play_duel.assert_called_once_with(plans[1].profile, plans[1])
        self.assertIsNone(task._prepared_profile)

    def test_known_opponent_can_switch_deck_or_strategy(self):
        self.assertEqual(challenge_plan('布兰特', '冰火调谐'), BRANT_PLAN)
        self.assertEqual(challenge_plan('夏空', '双镰坚守'), FUSION_PLAN)
        self.assertEqual(challenge_plan('其他对手', '冰火调谐'), FUSION_PLAN)
        self.assertIsNone(challenge_plan('其他对手', '未知自定义卡组'))

    def test_rekindled_markers_override_eight_round_victory_condition(self):
        self.assertIs(RULES_BY_EVENT[detect_duel_event('在第 8 回合结束时剩余生命较高')], CLASSIC_RULES)
        event = detect_duel_event('荣耀之丘：激斗重燃 第8回合 领域 奇藏')
        self.assertEqual(event, 'rekindled')
        self.assertNotIn(event, RULES_BY_EVENT)

    def test_rekindled_opponent_is_read_from_the_new_challenge_panel(self):
        task = SimpleNamespace(
            _rekindled_challenge=Mock(return_value=True),
            ocr=Mock(return_value=[SimpleNamespace(name='卡利斯')]),
        )
        self.assertEqual(GloryHillTask._opponent_name(task), '卡利斯')
        self.assertLess(task.ocr.call_args.args[0], .72)

    def test_rekindled_recognises_nana_without_punctuation(self):
        task = SimpleNamespace(
            _rekindled_challenge=Mock(return_value=True),
            ocr=Mock(return_value=[SimpleNamespace(name='N．A N·A')]),
        )
        self.assertEqual(GloryHillTask._opponent_name(task), 'N.A.N.A.')

    def test_rekindled_retry_accepts_nana_confirmation(self):
        affirmative = object()
        task = SimpleNamespace(
            _exact=Mock(side_effect=[None, object()]),
            _read=Mock(return_value=(None, affirmative)),
        )
        self.assertIs(GloryHillTask._rekindled_retry_choice(task), affirmative)

    def test_deployment_requires_new_label_and_keeps_zero_summons(self):
        task = SimpleNamespace(
            _start_button=Mock(return_value=True), _exact=Mock(return_value=True),
            _rekindled_start_enabled=Mock(return_value=True),
            _rekindled_round_number=Mock(return_value=1), _number=Mock(side_effect=[0, 2]),
        )
        self.assertEqual(GloryHillTask._rekindled_deployment(task), (1, 0, 2))
        task._exact.return_value = False
        self.assertIsNone(GloryHillTask._rekindled_deployment(task))

    def test_obscured_round_uses_transition_hint(self):
        task = SimpleNamespace(_number=Mock(return_value=None), _read=Mock(return_value=(None, object())),
                               _rekindled_round_hint=4)
        self.assertEqual(GloryHillTask._rekindled_round_number(task), 4)
        task._number.return_value = 5
        self.assertEqual(GloryHillTask._rekindled_round_number(task), 5)
        task._number.return_value = None
        task._read.return_value = (None, None)
        self.assertIsNone(GloryHillTask._rekindled_round_number(task))

    def test_single_round_icefield_counter(self):
        task = GloryHillTask.__new__(GloryHillTask)
        task._rekindled_round_hint = None
        for label, expected in [('回合：1/1', 1), ('1／1', 1), ('回合：2/1', None), ('1/4', None)]:
            with self.subTest(label=label):
                task.ocr = Mock(return_value=[SimpleNamespace(name=label)])
                self.assertEqual(task._rekindled_round_number(), expected)

    def test_rekindled_field_cost_reads_rightmost_pip(self):
        image = np.zeros((900, 1600, 3), dtype=np.uint8)
        x = SLOTS[1]
        for offset in (41, 52, 63):
            image[503:508, x + offset - 2:x + offset + 3] = (90, 214, 245)
        task = SimpleNamespace(_rekindled_cost_pips=GloryHillTask._rekindled_cost_pips)
        self.assertEqual(GloryHillTask._rekindled_field_cost(task, image, 1), 3)

    def test_rekindled_field_cost_survives_a_pip_row_that_drifted(self):
        """Real boards put the pip row on 502/504, not the hard-coded 505."""
        for row in (500, 502, 504, 510):
            with self.subTest(row=row):
                image = np.zeros((900, 1600, 3), dtype=np.uint8)
                x = SLOTS[2]
                for offset in (41, 52, 63):
                    image[row - 2:row + 3, x + offset - 2:x + offset + 3] = (90, 214, 245)
                task = SimpleNamespace(_rekindled_cost_pips=GloryHillTask._rekindled_cost_pips)
                self.assertEqual(GloryHillTask._rekindled_field_cost(task, image, 2), 3)

    def test_rekindled_field_cost_reads_a_single_pip_base(self):
        """An un-tuned 1 费 base is a legal tune target, so its cost must be readable."""
        image = np.zeros((900, 1600, 3), dtype=np.uint8)
        x = SLOTS[0]
        image[501:506, x + 41 - 2:x + 41 + 3] = (90, 214, 245)
        task = SimpleNamespace(_rekindled_cost_pips=GloryHillTask._rekindled_cost_pips)
        self.assertEqual(GloryHillTask._rekindled_field_cost(task, image, 0), 1)

    def test_a_base_that_already_took_one_tune_asks_for_a_three_cost(self):
        """The pip row is the authority on how far a slot is tuned.

        A slot reading 2 has already paid the 1 费 step, so the next tune must spend a
        3 费. Deciding from the recorded card fingerprint instead meant any slot that had
        changed occupant (a unit dying in combat, or a recycle and re-summon) looked
        untouched, the code tried to tune it again with another 1 费, the game refused,
        and the second tune never happened in a whole duel.
        """
        occupied = (True, False, False, False, False, False, False)
        hand = ((640, 836, 1), (800, 836, 3))
        deployment = (3, 1, 3)
        state = {'level': 2, 'energy': 3}

        def drag(source, target):
            state['level'] = 3
            state['energy'] = 0
            return True

        def wait(check, **kwargs):
            for _ in range(4):
                result = check()
                if result:
                    return result
            return False

        task = SimpleNamespace(
            frame=object(),
            _rekindled_occupied=lambda: occupied,
            _rekindled_hand_costs=lambda: hand,
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _rekindled_field_cost=lambda image, slot: state['level'],
            _rekindled_tune_candidates=lambda current, cards, cost: [(800, '坚岩斗士')],
            _rekindled_deployment=lambda: (3, 1, state['energy']),
            _drag=Mock(side_effect=drag),
            _wait_visible=wait,
            log_info=Mock(),
            _rekindled_recycle_round=None,
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()), \
                patch('src.task.GloryHillTask.card_fingerprint', return_value=b'art'):
            self.assertTrue(GloryHillTask._rekindled_tune(task, deployment, {}))
        task._drag.assert_called_once_with((800, HAND_Y), (SLOTS[0], SLOT_Y))

    def test_rekindled_special_summon_prefers_the_machine_that_refunds_energy(self):
        task = SimpleNamespace(
            _drag_input=Mock(), _screen_point=lambda x, y: (x, y),
            _wait_visible=Mock(return_value=True),
            ocr=Mock(side_effect=[
                [SimpleNamespace(name='角鳄')],
                [SimpleNamespace(name='矿岩机麋')],
            ]),
        )
        GloryHillTask._select_rekindled_summon_candidate(task, [(520, 3), (703, 3), (892, 1)], '倒转之塔')
        self.assertEqual(task._drag_input.click.call_args_list, [
            call(520, 312, down_time=.16), call(520, 312, down_time=.16), call(703, 312, down_time=.16),
        ])

    def test_bipolar_summon_returns_to_best_candidate_after_checking_third_card(self):
        task = SimpleNamespace(
            _drag_input=Mock(), _screen_point=lambda x, y: (x, y),
            _wait_visible=Mock(return_value=True),
            ocr=Mock(side_effect=[
                [SimpleNamespace(name='广岩机麋')],
                [SimpleNamespace(name='又极・星升辉铳')],
                [SimpleNamespace(name='角鳄')],
            ]),
        )
        name = GloryHillTask._select_rekindled_summon_candidate(
            task, [(520, 3), (703, 3), (892, 3)], '倒转之塔',
            priority_names=('双极·渊陨重锋', '双极·星升辉铳'))
        self.assertEqual(name, '双极·星升辉铳')
        self.assertEqual(task._drag_input.click.call_args_list, [
            call(520, 312, down_time=.16), call(520, 312, down_time=.16),
            call(703, 312, down_time=.16), call(703, 312, down_time=.16),
            call(892, 312, down_time=.16), call(892, 312, down_time=.16),
            call(703, 312, down_time=.16),
        ])

    def test_transport_prefers_iron_wall_even_when_the_picker_misreads_its_cost(self):
        task = SimpleNamespace(
            _drag_input=Mock(), _screen_point=lambda x, y: (x, y),
            _wait_visible=Mock(return_value=True),
            ocr=Mock(side_effect=[
                [SimpleNamespace(name='星升辉銃')],
                [SimpleNamespace(name='不破铁壁')],
            ]),
        )
        name = GloryHillTask._select_rekindled_summon_candidate(
            task, [(711, 3), (902, 1)], '转运机XE-01',
            priority_names=('库洛洛·不破铁壁', '双极·星升辉铳'))
        self.assertEqual(name, '库洛洛·不破铁壁')
        self.assertEqual(task._drag_input.click.call_args_list[-1], call(902, 312, down_time=.16))

    def test_bipolar_summon_prefers_the_partner_not_yet_on_the_board(self):
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, False, True, False, False, False, False)
        task._exact.side_effect = [False, True]
        task._read_card_details.return_value = ('双极·渊陨重锋', ())

        self.assertEqual(GloryHillTask._rekindled_bipolar_summon_priority(task),
                         ('双极·星升辉铳', '双极·渊陨重锋'))

    def test_bipolar_summon_prefers_firepower_with_three_assimilation_units_in_one_row(self):
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, True, True, False, False, False, False)
        task._exact.return_value = None
        task._read_card_details.side_effect = [
            ('双极·渊陨重锋', set()), ('海维夏', set()), ('双极·星升辉铳', set()),
        ]

        self.assertEqual(GloryHillTask._rekindled_bipolar_summon_priority(task)[0], '库洛洛·极致火力')

    def test_rekindled_tune_prefers_a_refund_when_both_cards_cost_three(self):
        deployment = (3, 2, 3)
        task = SimpleNamespace(
            _read_card_details=Mock(side_effect=[('荣光节使', set()), ('探隧重机', set())]),
            _rekindled_deployment=lambda: deployment,
        )
        cards = ((553, 836, 3), (718, 836, 1), (883, 836, 3))
        self.assertEqual(GloryHillTask._rekindled_tune_candidates(task, deployment, cards, 3),
                         [(883, '探隧重机'), (553, '荣光节使')])

    def test_rekindled_yuno_can_use_a_pig_to_gain_energy_with_a_full_board(self):
        task = SimpleNamespace(
            _rekindled_occupied=lambda: (True, True, True, False, True, False, False),
            _rekindled_hand_costs=lambda: ((800, 836, 1),),
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _read_card_details=lambda *args, **kwargs: (PIG, set()),
            _rekindled_deployment=Mock(side_effect=[(6, 4, 2), (6, 4, 4)]),
            _drag=Mock(return_value=True), _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )
        task._morph_rekindled_draw_or_energy = GloryHillTask._morph_rekindled_draw_or_energy.__get__(task)
        self.assertTrue(GloryHillTask._rekindled_summon(task, (6, 4, 2), use_yuno=True))
        task._drag.assert_called_once_with((800, HAND_Y), MORPH)

    def test_rekindled_can_draw_with_puppet_while_reserving_core_slot(self):
        deployment = (3, 3, 2)
        hand = ((800, 836, 1),)
        task = SimpleNamespace(
            _rekindled_occupied=lambda: (True, True, True, False, False, False, False),
            _rekindled_hand_costs=Mock(side_effect=[hand, hand, ((635, 836, 1), (800, 836, 3), (965, 836, 1))]),
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _read_card_details=lambda *args, **kwargs: (PUPPET, set()),
            _rekindled_deployment=Mock(side_effect=[deployment, (3, 3, 1)]),
            _drag=Mock(return_value=True), _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )
        task._morph_rekindled_draw_or_energy = GloryHillTask._morph_rekindled_draw_or_energy.__get__(task)
        self.assertTrue(GloryHillTask._rekindled_summon(task, deployment, keep_slot=True, replenish_hand=True))
        task._drag.assert_called_once_with((800, HAND_Y), MORPH)

    def test_aya_recycles_a_spare_card_and_keeps_the_last_three_cost_machine(self):
        deployment = (1, 2, 2)
        hand = ((480, 676, 3), (640, 676, 1), (800, 676, 1), (960, 676, 1))
        task = SimpleNamespace(
            _rekindled_domain_charge=Mock(side_effect=[2, 3]),
            _rekindled_domain_ready=lambda: False,
            _rekindled_hand_costs=lambda: hand,
            _read_card_details=Mock(side_effect=[(PIG, set()), (CLERIC, set()), ('欺诈奇藏', set())]),
            _rekindled_deployment=lambda: deployment,
            _drag=Mock(return_value=True), _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )
        self.assertTrue(GloryHillTask._charge_rekindled_domain(task, deployment, recharge_early=True))
        task._drag.assert_called_once_with((640, 750), RECYCLE, via=(1480, 680))

    def test_transport_opening_keeps_the_search_card_out_of_recycle(self):
        state = (1, 1, 3)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 2
        task._rekindled_domain_ready.return_value = False
        task._rekindled_hand_costs.return_value = ((640, 676, 3), (800, 676, 1))
        task._read_card_details.return_value = ('欺诈奇藏', set())

        self.assertFalse(GloryHillTask._charge_rekindled_domain(task, state, recharge_early=True,
                                                               preserve_transport_search=True))

        task._drag.assert_not_called()

    def test_nana_opening_recycles_a_low_cost_spare_and_keeps_the_puppet_and_last_three(self):
        deployment = (1, 1, 1)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.side_effect = [2, 3]
        task._rekindled_domain_ready.return_value = False
        task._rekindled_hand_costs.return_value = ((640, 676, 3), (800, 676, 1), (962, 676, 1))
        task._read_card_details.side_effect = [(PUPPET, set()), ('赦罪节使', set())]
        task._rekindled_deployment.return_value = deployment
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._charge_rekindled_domain(
            task, deployment, recharge_early=True, recycle_spares=True))

        task._drag.assert_called_once_with((800, 750), RECYCLE, via=(1480, 680))

    def test_bipolar_domain_charge_breaks_four_three_cost_deadlock_and_keeps_iron_wall(self):
        deployment = (2, 2, 2)
        hand = ((480, 676, 3), (640, 676, 3), (800, 676, 3), (960, 676, 3))
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.side_effect = [1, 2]
        task._rekindled_domain_ready.return_value = False
        task._rekindled_hand_costs.return_value = hand
        task._read_card_details.side_effect = [
            ('库洛洛·不破铁壁', set()),
            ('双极·星升辉铳', set()),
            ('双极·渊陨重锋', set()),
            ('库洛洛·极致火力', set()),
        ]
        task._rekindled_deployment.return_value = deployment
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._charge_rekindled_domain(
            task, deployment, recharge_early=True, recycle_spares=True,
            recycle_machines=True, recycle_duplicate_threes=True))
        task._drag.assert_called_once_with((960, 750), RECYCLE, via=(1480, 680))
        self.assertEqual(task._read_card_details.call_count, 4)

    def test_bipolar_domain_charge_finishes_three_of_four_even_with_high_energy(self):
        deployment = (3, 2, 4)
        hand = ((640, 676, 3), (800, 676, 3))
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.side_effect = [3, 0]
        task._rekindled_domain_ready.side_effect = [False, True]
        task._rekindled_hand_costs.return_value = hand
        task._read_card_details.side_effect = [
            ('双极·星升辉铳', set()),
            ('库洛洛·极致火力', set()),
        ]
        task._rekindled_deployment.return_value = deployment
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._charge_rekindled_domain(
            task, deployment, recharge_early=True, recycle_spares=True,
            recycle_machines=True, recycle_duplicate_threes=True))
        task._drag.assert_called_once_with((800, 750), RECYCLE, via=(1480, 680))

    def test_bipolar_align_moves_back_row_haiweixia_to_front_with_single_bipolar(self):
        deployment = (3, 4, 1)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, False)
        task._exact.return_value = None
        slot_names = {
            SLOTS[0]: ('矿岩机麋', set()),
            SLOTS[1]: ('探隧重机', set()),
            SLOTS[2]: ('双极·星升辉铳', set()),
            SLOTS[4]: ('海维夏', set()),
        }
        task._read_card_details.side_effect = lambda x, _y: slot_names.get(x)
        task._move_rekindled_echo.return_value = True

        self.assertTrue(GloryHillTask._align_rekindled_bipolar_front(task, deployment))
        task._move_rekindled_echo.assert_called_once_with(
            deployment, (True, True, True, False, True, False, False), 4, 0)

    def test_bipolar_align_moves_back_row_bipolar_echo_next_to_haiweixia(self):
        deployment = (3, 4, 1)
        occupied = (True, True, True, False, True, False, False)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = occupied
        task._exact.return_value = None
        slot_names = {
            SLOTS[0]: ('探隧重机', set()),
            SLOTS[1]: ('矿岩机麋', set()),
            SLOTS[2]: ('海维夏', set()),
            SLOTS[4]: ('双极·星升辉铳', set()),
        }
        task._read_card_details.side_effect = lambda x, _y: slot_names.get(x)
        task._move_rekindled_echo.return_value = True

        self.assertTrue(GloryHillTask._align_rekindled_bipolar_front(task, deployment))
        task._move_rekindled_echo.assert_called_once_with(deployment, occupied, 4, 0)

    def test_bipolar_align_moves_duplicate_back_row_bipolar_over_machine(self):
        deployment = (3, 4, 1)
        occupied = (True, True, True, False, True, False, False)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = occupied
        task._exact.return_value = None
        slot_names = {
            SLOTS[0]: ('双极·星升辉铳', set()),
            SLOTS[1]: ('矿岩机麋', set()),
            SLOTS[2]: ('海维夏', set()),
            SLOTS[4]: ('双极·星升辉铳', set()),
        }
        task._read_card_details.side_effect = lambda x, _y: slot_names.get(x)
        task._move_rekindled_echo.return_value = True

        self.assertTrue(GloryHillTask._align_rekindled_bipolar_front(task, deployment))
        task._move_rekindled_echo.assert_called_once_with(deployment, occupied, 4, 1)

    def test_bipolar_align_swaps_front_row_firepower_into_back_row_at_full_board(self):
        deployment = (3, 4, 2)
        occupied = (True, True, True, False, True, False, False)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = occupied
        task._exact.return_value = None
        slot_names = {
            SLOTS[0]: ('探隧重机', set()),
            SLOTS[1]: ('库洛洛·极致火力', set()),
            SLOTS[2]: ('双极·星升辉铳', set()),
            SLOTS[4]: ('矿岩机麋', set()),
        }
        task._read_card_details.side_effect = lambda x, _y: slot_names.get(x)
        task._move_rekindled_echo.return_value = True

        self.assertTrue(GloryHillTask._align_rekindled_bipolar_front(task, deployment))
        task._move_rekindled_echo.assert_called_once_with(deployment, occupied, 4, 1)

    def test_bipolar_domain_charge_recycles_duplicate_iron_wall_early(self):
        deployment = (2, 2, 2)
        hand = ((480, 676, 3), (640, 676, 3), (800, 676, 3))
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.side_effect = [1, 2]
        task._rekindled_domain_ready.return_value = False
        task._rekindled_hand_costs.return_value = hand
        task._read_card_details.side_effect = [
            ('库洛洛·不破铁壁', set()),
            ('双极·星升辉铳', set()),
            ('库洛洛·不破铁壁', set()),
        ]
        task._rekindled_deployment.return_value = deployment
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._charge_rekindled_domain(
            task, deployment, recharge_early=True, recycle_spares=True,
            recycle_machines=True, recycle_duplicate_threes=True))
        task._drag.assert_called_once_with((800, 750), RECYCLE, via=(1480, 680))

    def test_bipolar_summon_skips_plain_fraud_chest_so_tower_can_charge(self):
        deployment = (3, 2, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, True, False, False, False, False, False)
        task._rekindled_hand_costs.return_value = ((800, 836, 1),)
        task._rekindled_hand_stats.return_value = {}
        task._read_card_details.return_value = ('欺诈奇藏', set())
        task._rekindled_deployment.return_value = deployment

        self.assertFalse(GloryHillTask._rekindled_summon(task, deployment, bipolar_deck=True))
        task._drag.assert_not_called()

    def test_read_rekindled_turn_restores_foreground_for_core_overlay(self):
        state = {'clickable': False, 'core': True}

        def force_fg():
            state['clickable'] = True
            return True

        def tap(*_args, **_kwargs):
            state['core'] = False

        task = SimpleNamespace(
            _mulligan=lambda: None,
            _dismiss_rekindled_picker=lambda: False,
            _rekindled_core_condition=lambda: '核心挑战：…' if state['core'] else None,
            _exact=lambda region, text: False,
            _drag_input=SimpleNamespace(clickable=lambda: state['clickable'], click=tap, move=Mock(), send_key=Mock()),
            _force_foreground=Mock(side_effect=force_fg),
            _screen_point=Mock(side_effect=lambda x, y: (x, y)),
            sleep=Mock(), next_frame=Mock(), screenshot=Mock(),
            log_info=Mock(), _wait_visible=lambda check, **kwargs: check(),
            _rekindled_deployment=lambda: (1, 0, 2),
            _rekindled_discover_count=lambda: None,
        )
        self.assertEqual(GloryHillTask._read_rekindled_turn(task), (1, 0, 2))
        task._force_foreground.assert_called_once()

    def test_rekindled_domain_can_activate_again_after_charge_rolls_over(self):
        deployment = (1, 2, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.side_effect = [3, 0]
        task._rekindled_domain_ready.side_effect = [False, True]
        task._rekindled_hand_costs.return_value = ((640, 676, 3), (800, 676, 1))
        task._read_card_details.return_value = ('欺诈奇藏', set())
        task._rekindled_deployment.return_value = deployment
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        domain_checks = {(1, 0), (2, 0)}

        self.assertTrue(GloryHillTask._charge_rekindled_domain(
            task, deployment, recharge_early=True, domain_checks=domain_checks))

        self.assertEqual(domain_checks, {(2, 0)})

    def test_bipolar_tower_makes_room_for_a_confirmed_three_cost_target(self):
        deployment = (5, 4, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 0
        task._rekindled_domain_ready.return_value = True
        task._rekindled_hand_costs.return_value = ((800, 836, 3),)
        task._read_card_details.side_effect = [('双极·星升辉铳', set()), (PUPPET, set())]
        task._rekindled_deployment.side_effect = [deployment, deployment, (5, 3, 2)]
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, False)
        task._rekindled_field_cost.return_value = 1
        task._wait_visible.side_effect = lambda check: check()
        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            self.assertTrue(GloryHillTask._make_room_for_rekindled_domain(
                task, deployment, set(), summon_names=('双极·星升辉铳',)))
        task._drag.assert_called_once_with((SLOTS[1], SLOT_Y), RECYCLE, via=(1480, 680))

    def test_firepower_counts_haiweixia_and_reforge_assimilation(self):
        deployment = (4, 4, 3)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, False)
        task._rekindled_hand_costs.return_value = ((800, 676, 3),)
        task._read_card_details.side_effect = [
            ('库洛洛·极致火力', set()), ('海维夏', set()),
            ('双极·渊陨重锋', set()), ('角鳄', set()),
        ]
        task._rekindled_deployment.side_effect = [deployment, (4, 4, 0)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._morph_rekindled_firepower(task, deployment))
        task._drag.assert_called_once_with((800, 750), MORPH)

    def test_bipolar_tower_recycles_back_row_machine_when_no_one_cost_base_exists(self):
        deployment = (5, 4, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 0
        task._rekindled_domain_ready.return_value = True
        task._rekindled_hand_costs.return_value = ((800, 836, 3),)
        task._exact.return_value = None
        board_cards = {
            (800, HAND_Y): ('库洛洛·极致火力', set()),
            (SLOTS[4], SLOT_Y): ('矿岩机麋', set()),
            (SLOTS[0], SLOT_Y): ('双极·渊陨重锋', set()),
            (SLOTS[1], SLOT_Y): ('海维夏', set()),
            (SLOTS[2], SLOT_Y): ('双极·星升辉铳', set()),
        }
        task._read_card_details.side_effect = lambda x, y, hand=False: board_cards[(x, y)]
        current = [deployment]
        task._rekindled_deployment.side_effect = lambda: current[0]
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, False)
        task._rekindled_field_cost.return_value = 3
        def do_drag(*_args, **_kwargs):
            current[0] = (5, 3, 2)
            return True
        task._drag.side_effect = do_drag
        task._wait_visible.side_effect = lambda check: check()
        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            self.assertTrue(GloryHillTask._make_room_for_rekindled_domain(
                task, deployment, set(),
                summon_names=('双极·渊陨重锋', '双极·星升辉铳', '库洛洛·极致火力'),
                allow_non_core_machines=True))
        task._drag.assert_called_once_with((SLOTS[4], SLOT_Y), RECYCLE, via=(1480, 680))

    def test_bipolar_domain_keeps_firepower_and_missing_partner_priority_with_iron_wall_prefix(self):
        deployment = (3, 3, 2)
        task = Mock(spec=GloryHillTask)
        task.width, task.height = 2560, 1440
        task._drag_input = Mock()
        task._drag_input.clickable.return_value = True
        task._rekindled_domain_charge.return_value = 4
        task._rekindled_domain_ready.return_value = True
        task._rekindled_hand_costs.return_value = ((700, 836, 3), (900, 836, 3))
        task._rekindled_deployment.return_value = deployment
        task._rekindled_bipolar_summon_priority.return_value = (
            '库洛洛·极致火力', '双极·渊陨重锋', '双极·星升辉铳')
        task._wait_visible.side_effect = [Mock(center=Mock(return_value=(426, 1187))), True]
        task._confirm_rekindled_special_summon.return_value = True

        self.assertTrue(GloryHillTask._use_rekindled_domain(
            task, deployment, set(), minimum_cost=3,
            priority_names=('库洛洛·不破铁壁', '双极·渊陨重锋', '双极·星升辉铳')))
        task._confirm_rekindled_special_summon.assert_called_once_with(
            deployment, '倒转之塔', preferred_name=None,
            priority_names=('库洛洛·不破铁壁', '库洛洛·极致火力', '双极·渊陨重锋', '双极·星升辉铳'))

    def test_bipolar_charge_recycles_spare_machine_with_two_threes_when_no_transport_search(self):
        deployment = (2, 1, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_ready.return_value = False
        task._rekindled_hand_costs.side_effect = [
            ((700, 836, 3), (900, 836, 3)),
            ((700, 836, 3), (900, 836, 3)),
            ((700, 836, 3), (900, 676, 3)),
        ]
        cards = {
            (700, HAND_Y): ('双极·星升辉铳', set()),
            (900, HAND_Y): ('矿岩机麋', set()),
        }
        task._read_card_details.side_effect = lambda x, y, hand=False: cards[(x, y)]
        task._rekindled_deployment.return_value = deployment
        task._inspection_click.return_value = True
        task._drag.return_value = True
        task._rekindled_domain_charge.side_effect = [0, 1]
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._charge_rekindled_domain(
            task, deployment, recharge_early=True, preserve_transport_search=False,
            recycle_spares=True, recycle_machines=True, recycle_duplicate_threes=True))
        task._drag.assert_called_once_with((900, 750), RECYCLE, via=(1480, 680))

    def test_bipolar_reforge_triggers_for_firepower_or_iron_wall_in_hand(self):
        deployment = (4, 4, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_ready.return_value = True
        task._rekindled_domain_charge.return_value = 4
        task._rekindled_hand_costs.return_value = ((800, 836, 3),)
        task._rekindled_field_stats.return_value = ((0, 5, 5), (4, 2, 6))
        details_map = {
            (800, HAND_Y): ('库洛洛·极致火力', set()),
            (SLOTS[0], SLOT_Y): ('双极·渊陨重锋', set()),
            (SLOTS[4], SLOT_Y): ('矿岩机麋', set()),
        }
        task._read_card_details.side_effect = lambda x, y, hand=False: details_map[(x, y)]
        current = [deployment]
        occupied = [(True, True, True, False, True, False, False)]
        task._rekindled_deployment.side_effect = lambda: current[0]
        task._rekindled_occupied.side_effect = lambda: occupied[0]
        task._click_rekindled_field_skill.return_value = True
        task._inspection_click.return_value = True
        task._exact.return_value = Mock()
        task._read.return_value = ('选择1个目标', Mock())
        def click_confirm(*_args, **_kwargs):
            current[0] = (4, 3, 2)
            occupied[0] = (True, True, True, False, False, False, False)
        task._click_visible.side_effect = click_confirm
        task._wait_visible.side_effect = lambda check, **kwargs: True if callable(check) and check() else True
        frame = np.full((900, 1600, 3), 80, dtype=np.uint8)
        task.frame = frame

        self.assertTrue(GloryHillTask._use_rekindled_bipolar_reforge(task, deployment, set()))
        task._click_rekindled_field_skill.assert_called_once_with(0)
        task._inspection_click.assert_called_once_with(SLOTS[4], SLOT_Y)

    def test_field_iron_wall_retries_once_when_first_drag_misses(self):
        deployment = (4, 4, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 0
        task._rekindled_domain_ready.side_effect = [False, True]
        task._rekindled_hand_costs.return_value = ((800, 836, 3),)
        occupied = [True, True, True, False, True, False, False]
        state = [deployment]
        task._rekindled_deployment.side_effect = lambda: state[0]
        task._rekindled_occupied.side_effect = lambda: tuple(occupied)
        cards = {
            (SLOTS[0], SLOT_Y): ('双极·渊陨重锋', set()),
            (SLOTS[1], SLOT_Y): ('双极·星升辉铳', set()),
            (SLOTS[2], SLOT_Y): ('海维夏', set()),
            (SLOTS[4], SLOT_Y): ('库洛洛·不破铁壁', set()),
        }
        task._read_card_details.side_effect = lambda x, y, hand=False: cards[(x, y)]
        drags = [0]
        def do_drag(*_args, **_kwargs):
            drags[0] += 1
            if drags[0] == 2:
                state[0] = (4, 3, 2)
                occupied[4] = False
            return True
        task._drag.side_effect = do_drag
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._reset_rekindled_tower_from_field(task, deployment, set()))
        self.assertEqual(task._drag.call_count, 2)

    def test_move_rekindled_echo_retries_once_when_first_drag_misses(self):
        deployment = (3, 4, 2)
        occupied = (True, True, True, False, True, False, False)
        task = Mock(spec=GloryHillTask)
        task.frame = np.zeros((900, 1600, 3), dtype=np.uint8)
        task._rekindled_deployment.return_value = deployment
        task._rekindled_occupied.return_value = occupied
        a = np.full((8, 28, 3), 20, dtype=np.uint8)
        b = np.full((8, 28, 3), 120, dtype=np.uint8)
        swapped = [False]
        def fp(_img, x, _y, field=False):
            if x == SLOTS[4]:
                return b if swapped[0] else a
            if x == SLOTS[0]:
                return a if swapped[0] else b
            return None
        drags = [0]
        def do_drag(*_args, **_kwargs):
            drags[0] += 1
            if drags[0] == 2:
                swapped[0] = True
            return True
        task._drag.side_effect = do_drag
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        with patch('src.task.GloryHillTask.card_fingerprint', side_effect=fp):
            self.assertTrue(GloryHillTask._move_rekindled_echo(task, deployment, occupied, 4, 0))
        self.assertEqual(task._drag.call_count, 2)

    def test_field_firepower_retries_once_when_first_drag_misses(self):
        deployment = (3, 4, 2)
        task = Mock(spec=GloryHillTask)
        occupied = (True, True, True, False, True, False, False)
        after_occupied = (True, True, True, False, False, False, False)
        task._exact.return_value = None
        task._read_card_details.side_effect = [
            ('库洛洛·极致火力', set()), ('海维夏', set()),
            ('双极·渊陨重锋', set()), ('双极·星升辉铳', set()),
        ]
        state = [deployment]
        occ = [occupied]
        task._rekindled_deployment.side_effect = lambda: state[0]
        task._rekindled_occupied.side_effect = lambda: occ[0]
        drags = [0]
        def do_drag(*_args, **_kwargs):
            drags[0] += 1
            if drags[0] == 2:
                state[0] = (3, 3, 2)
                occ[0] = after_occupied
            return True
        task._drag.side_effect = do_drag
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._morph_rekindled_field_firepower(task, deployment))
        self.assertEqual(task._drag.call_count, 2)

    def test_ilone_post_win_dialogue_handles_soliskin_speaker_and_choice(self):
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._wait_visible.return_value = True
        soliskin = [True, True, True, False]
        def exact(region, text):
            if text == '它们在说什么？':
                return Mock()
            return None
        def read_fn(region, pattern):
            return ('稳重的日灵', Mock()) if soliskin.pop(0) else ('', None)
        task._exact.side_effect = exact
        task._read.side_effect = read_fn

        GloryHillTask._finish_rekindled_post_win_dialogue(task, '伊洛妮')
        task._drag_input.send_key.assert_called_once_with('f', down_time=.18)

    def test_bipolar_tower_recycles_duplicate_back_row_bipolar_for_firepower(self):
        deployment = (6, 4, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 4
        task._rekindled_domain_ready.return_value = True
        task._rekindled_hand_costs.return_value = ((800, 836, 3),)
        task._exact.return_value = None
        board_cards = {
            (800, HAND_Y): ('库洛洛·极致火力', set()),
            (SLOTS[4], SLOT_Y): ('双极·星升辉铳', set()),
            (SLOTS[0], SLOT_Y): ('双极·渊陨重锋', set()),
            (SLOTS[1], SLOT_Y): ('双极·星升辉铳', set()),
            (SLOTS[2], SLOT_Y): ('海维夏', set()),
        }
        task._read_card_details.side_effect = lambda x, y, hand=False: board_cards[(x, y)]
        current = [deployment]
        task._rekindled_deployment.side_effect = lambda: current[0]
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, False)
        task._rekindled_field_cost.return_value = 3
        def do_drag(*_args, **_kwargs):
            current[0] = (6, 3, 2)
            return True
        task._drag.side_effect = do_drag
        task._wait_visible.side_effect = lambda check: check()
        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            self.assertTrue(GloryHillTask._make_room_for_rekindled_domain(
                task, deployment, set(),
                summon_names=('双极·渊陨重锋', '双极·星升辉铳', '库洛洛·极致火力', '库洛洛·不破铁壁'),
                allow_non_core_machines=True))
        task._drag.assert_called_once_with((SLOTS[4], SLOT_Y), RECYCLE, via=(1480, 680))

    def test_jona_post_win_dialogue_confirms_effort_choice(self):
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._wait_visible.return_value = True
        speaking = [True, True, True, False]
        def exact(region, text):
            if text == '乔娜':
                return Mock() if speaking.pop(0) else None
            if text == '我会努力的。':
                return Mock()
            return None
        task._exact.side_effect = exact

        GloryHillTask._finish_rekindled_post_win_dialogue(task, '乔娜')
        task._drag_input.send_key.assert_called_once_with('f', down_time=.18)

    def test_eivind_post_win_dialogue_confirms_encourage_choice(self):
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._wait_visible.return_value = True
        speaking = [True, True, True, False]
        def exact(region, text):
            if text == '伊温德':
                return Mock() if speaking.pop(0) else None
            if text == '加油。':
                return Mock()
            return None
        task._exact.side_effect = exact

        GloryHillTask._finish_rekindled_post_win_dialogue(task, '伊温德')
        task._drag_input.send_key.assert_called_once_with('f', down_time=.18)

    def test_field_firepower_keeps_the_three_same_row_allies_and_energy(self):
        deployment = (2, 4, 2)
        task = Mock(spec=GloryHillTask)
        occupied = (True, True, True, False, True, False, False)
        task._rekindled_occupied.side_effect = [occupied, occupied, (True, True, True, False, False, False, False)]
        task._exact.return_value = None
        task._read_card_details.side_effect = [
            ('库洛洛·极致火力', set()), ('双极·渊陨重锋', set()),
            ('海维夏', set()), ('双极·星升辉铳', set()),
        ]
        task._rekindled_deployment.side_effect = [deployment, (2, 3, 2)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._morph_rekindled_field_firepower(task, deployment))
        task._drag.assert_called_once_with((SLOTS[4], SLOT_Y), MORPH)

    def test_bipolar_formation_verifies_both_positions_after_a_swap(self):
        deployment = (2, 4, 2)
        task = Mock(spec=GloryHillTask)
        task.frame = np.zeros((900, 1600, 3), dtype=np.uint8)
        task._rekindled_deployment.return_value = deployment
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, False)
        task._exact.return_value = None
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        gun_art, support_art = np.full((8, 28, 3), 20, dtype=np.uint8), np.full((8, 28, 3), 100, dtype=np.uint8)

        for replaceable in ('库洛洛·极致火力', '双极·渊陨重锋'):
            with self.subTest(card=replaceable):
                task._drag.reset_mock()
                task._read_card_details.side_effect = [
                    ('海维夏', set()), (replaceable, set()), ('双极·渊陨重锋', set()), ('双极·星升辉铳', set()),
                ]
                task._move_rekindled_echo.side_effect = (
                    lambda *args: GloryHillTask._move_rekindled_echo(task, *args))
                with patch('src.task.GloryHillTask.card_fingerprint',
                           side_effect=[gun_art, support_art, gun_art, support_art]):
                    self.assertTrue(GloryHillTask._align_rekindled_bipolar_front(task, deployment))
                task._drag.assert_called_once_with((SLOTS[4], SLOT_Y), (SLOTS[2], SLOT_Y))

    def test_move_onto_empty_front_slot_allows_treasure_to_fill_vacated_rear_slot(self):
        deployment = (3, 2, 2)
        occupied = (True, False, False, False, True, False, True)
        after = (True, True, False, False, True, True, False)
        task = Mock(spec=GloryHillTask)
        task.frame = np.zeros((1440, 2560, 3), dtype=np.uint8)
        task._rekindled_deployment.return_value = deployment
        task._rekindled_occupied.side_effect = [occupied, after]
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        core_art = np.zeros((12, 12, 3), dtype=np.uint8)
        treasure_art = np.full_like(core_art, 255)
        with patch('src.task.GloryHillTask.card_fingerprint', side_effect=[core_art, core_art, treasure_art]):
            self.assertTrue(GloryHillTask._move_rekindled_echo(task, deployment, occupied, 4, 1))
        task._drag.assert_called_once_with((SLOTS[4], SLOT_Y), (SLOTS[1], SLOT_Y))

    def test_firepower_retries_from_raised_hand_if_first_drag_does_not_land(self):
        deployment = (5, 4, 4)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, False)
        task._rekindled_hand_costs.return_value = ((800, 836, 3),)
        task._read_card_details.side_effect = [
            ('库洛洛·极致火力', set()), ('海维夏', set()),
            ('双极·渊陨重锋', set()), ('双极·星升辉铳', set()),
        ]
        task._rekindled_deployment.side_effect = [deployment, deployment, deployment, (5, 4, 1)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._morph_rekindled_firepower(task, deployment))
        task._retry_rekindled_from_raised_hand.assert_called_once_with(800, MORPH, 3)

    def test_iron_wall_reset_requires_another_three_cost_and_reopens_the_tower(self):
        deployment = (2, 2, 3)
        task = Mock(spec=GloryHillTask)
        iron_wall = (640, 676, 3)
        task._rekindled_domain_charge.return_value = 2
        task._rekindled_domain_ready.side_effect = [False, False, True]
        task._rekindled_hand_costs.side_effect = [
            (iron_wall, (800, 676, 1)), (iron_wall, (800, 676, 3)),
        ]
        task._find_rekindled_tuning_card.return_value = iron_wall
        task._rekindled_deployment.side_effect = [deployment, (2, 2, 0)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        checks = {(1, 2), (2, 0)}

        self.assertFalse(GloryHillTask._reset_rekindled_tower(task, deployment, checks))
        task._drag.assert_not_called()
        self.assertTrue(GloryHillTask._reset_rekindled_tower(task, deployment, checks))
        task._drag.assert_called_once_with((640, 750), MORPH)
        self.assertEqual(checks, {(1, 2)})

    def test_field_iron_wall_resets_even_when_icon_stays_gold_after_same_turn_use(self):
        deployment = (2, 3, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 0
        task._rekindled_domain_ready.return_value = True
        task._rekindled_hand_costs.return_value = ((800, 676, 3),)
        task._rekindled_occupied.side_effect = [
            (True, True, True, False, False, False, False),
            (True, True, False, False, False, False, False),
        ]
        slot_names = {
            SLOTS[0]: ('双极·渊陨重锋', set()),
            SLOTS[1]: ('矿岩机麋', set()),
            SLOTS[2]: ('库洛洛·不破铁壁', set()),
        }
        task._read_card_details.side_effect = lambda x, _y: slot_names.get(x)
        state = {'dep': deployment}
        task._rekindled_deployment.side_effect = lambda: state['dep']
        task._drag.side_effect = lambda *_args, **_kwargs: state.update(dep=(2, 2, 2)) or True
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        checks = {(2, 0)}

        self.assertTrue(GloryHillTask._reset_rekindled_tower_from_field(task, deployment, checks))
        task._drag.assert_called_once_with((SLOTS[2], SLOT_Y), MORPH)
        self.assertEqual(checks, set())

    def test_field_iron_wall_frees_fourth_slot_when_board_is_full_and_tower_ready(self):
        deployment = (3, 4, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 0
        task._rekindled_domain_ready.return_value = True
        task._rekindled_hand_costs.return_value = ((800, 676, 3),)
        task._rekindled_occupied.side_effect = [
            (True, True, True, False, True, False, False),
            (True, True, True, False, False, False, False),
        ]
        slot_names = {
            SLOTS[0]: ('矿岩机麋', set()),
            SLOTS[1]: ('探隧重机', set()),
            SLOTS[2]: ('碎獠猪', set()),
            SLOTS[4]: ('库洛洛·不破铁壁', set()),
        }
        task._read_card_details.side_effect = lambda x, _y: slot_names.get(x)
        state = {'dep': deployment}
        task._rekindled_deployment.side_effect = lambda: state['dep']
        task._drag.side_effect = lambda *_args, **_kwargs: state.update(dep=(3, 3, 2)) or True
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        checks = set()

        self.assertTrue(GloryHillTask._reset_rekindled_tower_from_field(task, deployment, checks))
        task._drag.assert_called_once_with((SLOTS[4], SLOT_Y), MORPH)

    def test_field_iron_wall_reopens_tower_without_spending_hand_energy(self):
        deployment = (1, 2, 1)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 1
        task._rekindled_domain_ready.side_effect = [False, True]
        task._rekindled_hand_costs.return_value = ((800, 676, 3),)
        task._rekindled_occupied.side_effect = [
            (True, True, False, False, False, False, False),
            (True, False, False, False, False, False, False),
        ]
        task._read_card_details.return_value = ('库洛洛·不破铁壁', set())
        task._rekindled_deployment.side_effect = [deployment, (1, 1, 1)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        checks = {(1, 0)}

        self.assertTrue(GloryHillTask._reset_rekindled_tower_from_field(task, deployment, checks))
        task._drag.assert_called_once_with((SLOTS[1], SLOT_Y), MORPH)
        self.assertEqual(checks, set())

    def test_field_iron_wall_verifies_tower_in_tooltip_when_the_icon_stays_dark(self):
        deployment = (3, 3, 1)
        task = Mock(spec=GloryHillTask)
        task._rekindled_domain_charge.return_value = 2
        task._rekindled_domain_ready.return_value = False
        task._rekindled_hand_costs.return_value = ((800, 676, 3),)
        task._rekindled_occupied.side_effect = [
            (True, True, True, False, False, False, False),
            (True, True, False, False, False, False, False),
        ]
        task._read_card_details.side_effect = [('双极·星升辉铳', set()), ('库洛洛·不破铁壁', set())]
        task._rekindled_deployment.side_effect = [deployment, deployment, (3, 2, 1)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        task._use_rekindled_domain.return_value = True
        checks = {(3, 2)}

        self.assertTrue(GloryHillTask._reset_rekindled_tower_from_field(task, deployment, checks))
        task._drag.assert_called_once_with((SLOTS[2], SLOT_Y), MORPH)
        task._use_rekindled_domain.assert_called_once_with(
            (3, 2, 1), set(), minimum_cost=3,
            priority_names=('双极·渊陨重锋', '双极·星升辉铳'), check_tooltip=True)
        task.screenshot.assert_not_called()

    def test_swire_uses_landmark_and_searches_for_transport_before_charging_tower(self):
        state = (1, 1, 1)
        actions = []
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._start_confirmation.return_value = False
        task._exact.return_value = None
        task._wait_visible.return_value = state
        task._rekindled_deployment_settled.side_effect = lambda **_: state
        task._rekindled_field_stats.return_value = ()
        task._rekindled_hand_costs.return_value = ((800, 676, 3), (900, 676, 1))
        task._rekindled_occupied.return_value = (True, False, False, False, False, False, True)
        task._rekindled_domain_ready.return_value = False
        task._wait_battle.return_value = '挑战失败'
        for action in (task._play_rekindled_special_card, task._use_rekindled_domain,
                       task._make_room_for_rekindled_domain, task._reset_rekindled_tower_from_field,
                       task._reset_rekindled_tower, task._draw_for_rekindled_tower, task._use_rekindled_transport,
                       task._use_rekindled_bipolar_reforge, task._rekindled_tune):
            action.return_value = False

        def use_landmark(deployment, *_args, **_kwargs):
            nonlocal state
            if deployment[2] == 1:
                actions.append(('landmark', deployment[2]))
                state = (1, 1, 3)
                return True
            return False

        def summon(deployment, **options):
            if options.get('only_card') == '欺诈奇藏':
                actions.append(('search', deployment[2]))
            return False

        def charge(deployment, *, preserve_transport_search, **_kwargs):
            actions.append(('charge', deployment[2], preserve_transport_search))
            return False

        task._use_rekindled_tuning_field.side_effect = use_landmark
        task._rekindled_summon.side_effect = summon
        task._charge_rekindled_domain.side_effect = charge

        self.assertEqual(GloryHillTask._play_rekindled(task, '斯威雷', bipolar_deck=True), '挑战失败')
        self.assertEqual(actions, [('landmark', 1), ('search', 3), ('charge', 3, True)])

    def test_rekindled_burst_treasure_detail_only_has_the_durability_label(self):
        for name in ('弥音调律台', '寒冰之茧', '路标刻像', '工头布偶'):
            with self.subTest(name=name):
                task = Mock(spec=GloryHillTask)
                task.ocr.side_effect = [[SimpleNamespace(name='耐久度')], [SimpleNamespace(name=name)]]
                self.assertEqual(GloryHillTask._detail_open(task), name != '工头布偶')

    def test_crownless_draw_accepts_energy_from_the_tuning_table(self):
        task = Mock(spec=GloryHillTask)
        task.width, task.height = 2560, 1440
        task._drag_input = Mock()
        task._read.return_value = ('0/2', None)
        task._exact.return_value = Mock(center=Mock(return_value=(426, 1194)))
        task._rekindled_hand_costs.side_effect = [(1,), (1, 2)]
        task._rekindled_deployment.return_value = (3, 1, 2)
        task._wait_visible.side_effect = lambda check, timeout: check()

        self.assertTrue(GloryHillTask._draw_with_rekindled_god_king_domain(task, (3, 1, 1), set()))
        task._close_rekindled_domain_tooltip.assert_not_called()

    def test_burst_can_play_lorelei_on_an_empty_field(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._play_rekindled_special_card.return_value = True
        deployment = (2, 0, 0)

        self.assertTrue(GloryHillTask._play_rekindled_burst_step(task, deployment, set(), set(), set(), set()))
        self.assertEqual(task._play_rekindled_special_card.call_args.kwargs['core_name'], '罗蕾莱')
        task._draw_with_rekindled_god_king_domain.assert_not_called()

    def test_burst_leaves_the_last_rear_slot_open_for_the_prism(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._play_rekindled_special_card.return_value = False
        task._rekindled_occupied.return_value = (True, True, True, False, False, True, True)
        task._use_rekindled_tuning_field.return_value = False
        task._draw_with_rekindled_god_king_domain.return_value = False
        deployment = (4, 3, 2)

        self.assertTrue(GloryHillTask._play_rekindled_burst_step(task, deployment, set(), set(), set(), set()))
        task._rekindled_summon.assert_called_once_with(deployment, only_card='釉变幼岩')
        task._place_rekindled_god_king_treasure.assert_not_called()
        task._use_rekindled_transport.assert_not_called()

    def test_burst_searcher_adds_the_prism_directly_to_hand(self):
        task = Mock(spec=GloryHillTask)
        deployment = (2, 1, 1)
        task._rekindled_occupied.return_value = (True, False, False, False, False, False, False)
        task._read_card_details.return_value = ('矿岩熊蜂', set())
        task._rekindled_deployment.return_value = deployment
        task._rekindled_hand_costs.side_effect = [(1,), (1, 2)]
        task._wait_visible.side_effect = lambda check, timeout: check()

        self.assertTrue(GloryHillTask._use_rekindled_tuning_field(
            task, deployment, set(), active_names=('矿岩熊蜂',)))
        task._click_rekindled_field_skill.assert_called_once_with(0)
        task._choose_rekindled_treasure.assert_not_called()

    def test_ice_cocoon_recycles_a_duplicate_only_while_on_the_board(self):
        deployment = (2, 2, 0)
        for treasure in ('寒冰之茧', '路标刻像'):
            with self.subTest(treasure=treasure):
                task = Mock(spec=GloryHillTask)
                task._rekindled_hand_costs.return_value = ((640, 676, 3), (800, 676, 3), (960, 676, 3))
                task._rekindled_occupied.return_value = (True, True, False, False, False, False, True)
                task._exact.return_value = True
                task._read_card_details.side_effect = [(treasure, set()), ('持刃贵族', set()),
                                                       ('游鳞机枢', set()), ('游鳞机枢', set())]
                task._rekindled_deployment.return_value = deployment
                task._recycle_rekindled_card.return_value = True

                result = GloryHillTask._charge_rekindled_ice_cocoon(task, deployment)

                if treasure == '寒冰之茧':
                    self.assertTrue(result)
                    task._recycle_rekindled_card.assert_called_once_with(deployment, 960, 3, '游鳞机枢')
                else:
                    self.assertFalse(result)
                    task._recycle_rekindled_card.assert_not_called()

    def test_ice_cocoon_recycles_duplicate_full_burst_three_costs(self):
        deployment = (3, 3, 0)
        task = Mock(spec=GloryHillTask)
        task._rekindled_hand_costs.return_value = ((640, 676, 3), (800, 676, 3))
        task._rekindled_occupied.return_value = (True, True, True, False, False, False, True)
        task._exact.return_value = True
        task._read_card_details.side_effect = [('寒冰之茧', set()), ('隐迹铁影', set()), ('隐迹铁影', set())]
        task._rekindled_deployment.return_value = deployment
        task._recycle_rekindled_card.return_value = True

        self.assertTrue(GloryHillTask._charge_rekindled_ice_cocoon(task, deployment))
        task._recycle_rekindled_card.assert_called_once_with(deployment, 800, 3, '隐迹铁影')

    def test_find_rekindled_tuning_card_handles_hand_reflow_shift(self):
        task = Mock(spec=GloryHillTask)
        hand = ((475, 836, 1), (637, 836, 1), (800, 836, 3), (962, 836, 1), (1125, 836, 1))
        task._read_card_details.side_effect = [('釉变幼岩', set())]
        task._rekindled_hand_costs.return_value = (
            (486, 676, 1), (648, 676, 1), (810, 676, 3), (972, 676, 1), (1137, 676, 1),
        )

        self.assertEqual(GloryHillTask._find_rekindled_tuning_card(task, '釉变幼岩', 1, hand), (1137, 676, 1))

    def test_burst_step_allows_tuning_onto_searcher_while_protecting_core_units(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._play_rekindled_special_card.return_value = False
        task._rekindled_occupied.return_value = (True, True, True, False, False, False, True)
        task._use_rekindled_tuning_field.return_value = False
        task._place_rekindled_god_king_treasure.return_value = False
        task._rekindled_summon.return_value = False
        task._draw_with_rekindled_god_king_domain.return_value = False
        task._use_rekindled_transport.return_value = False
        task._rekindled_hand_costs.return_value = ((640, 676, 1), (800, 676, 3))
        task._find_rekindled_tuning_card.return_value = None
        task._morph_rekindled_blade_noble.return_value = False
        task._rekindled_tune.return_value = True
        deployment = (3, 3, 2)

        self.assertTrue(GloryHillTask._play_rekindled_burst_step(task, deployment, set(), set(), set(), {}))
        kwargs = task._rekindled_tune.call_args.kwargs
        self.assertEqual(kwargs['reserve'], REKINDLED_BURST_TUNE_RESERVE)
        self.assertNotIn('矿岩熊蜂', kwargs['protect_field'])
        self.assertTrue({'罗蕾莱', '霜鳞蜃甲', '隐迹铁影', '持刃贵族'}.issubset(kwargs['protect_field']))

    def test_bipolar_brick_rank_keeps_firepower_over_lone_iron_wall_on_late_turn(self):
        task = Mock(spec=GloryHillTask)
        deployment = (4, 3, 0)
        task._rekindled_domain_charge.return_value = 3
        task._rekindled_domain_ready.return_value = False
        task._rekindled_hand_costs.return_value = ((640, 676, 3), (800, 676, 3))
        task._read_card_details.side_effect = [('极致火力', set()), ('不破铁壁', set())]
        task._rekindled_deployment.return_value = deployment
        task._drag.return_value = True
        task._wait_visible.return_value = True

        self.assertTrue(GloryHillTask._charge_rekindled_domain(task, deployment, recycle_machines=True))
        self.assertEqual(task._drag.call_args.args[0][0], 800)

    def test_burst_skips_crownless_draw_after_turn_one_without_treasure(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._play_rekindled_special_card.return_value = False
        task._rekindled_occupied.return_value = (True, True, True, False, False, False, False)
        task._use_rekindled_tuning_field.return_value = False
        task._place_rekindled_god_king_treasure.return_value = False
        task._rekindled_summon.side_effect = [False, True]
        deployment = (4, 3, 2)

        self.assertTrue(GloryHillTask._play_rekindled_burst_step(task, deployment, set(), set(), set(), {}))
        task._draw_with_rekindled_god_king_domain.assert_not_called()
        self.assertEqual(task._rekindled_summon.call_args.kwargs['only_card'], '釉变幼岩')

    def test_burst_recycles_frost_carapace_at_four_units_for_prism_loop(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._play_rekindled_special_card.return_value = False
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, True)
        task._use_rekindled_tuning_field.return_value = False
        task._place_rekindled_god_king_treasure.return_value = False
        task._draw_with_rekindled_god_king_domain.return_value = False
        task._rekindled_summon.return_value = False
        task._rekindled_hand_costs.return_value = ((640, 676, 1),)
        task._find_rekindled_tuning_card.return_value = (640, 676, 1)
        deployment = (3, 4, 2)
        task._rekindled_deployment.return_value = deployment
        task._recycle_rekindled_weakest.return_value = True

        self.assertTrue(GloryHillTask._play_rekindled_burst_step(task, deployment, set(), set(), set(), {}))
        protected = task._recycle_rekindled_weakest.call_args.args[2]
        self.assertNotIn('霜鳞蜃甲', protected)
        self.assertTrue({'罗蕾莱', '釉变幼岩', '隐迹铁影', '持刃贵族'}.issubset(protected))

    def test_morph_puppet_confirms_when_energy_drops_at_hand_cap(self):
        task = Mock(spec=GloryHillTask)
        task._drag.return_value = True
        task._rekindled_deployment.return_value = (4, 3, 1)
        task._rekindled_hand_costs.return_value = ((400, 676, 1),) * 5
        task._wait_visible.side_effect = lambda fn, timeout=4: fn()

        self.assertTrue(GloryHillTask._morph_rekindled_draw_or_energy(
            task, (4, 3, 2), (640, 676, 1), '工头布偶', 5))

    def test_rekindled_hand_costs_reads_seven_card_compressed_hand_and_recovers_clipped_threes(self):
        # Real pip positions captured from a 7-card hand (16-56-swire-morph-unconfirmed.png).
        raw = ((387, 2), (523, 2), (663, 1), (798, 1), (934, 1), (1064, 2), (1206, 3))
        task = SimpleNamespace(
            frame=object(),
            _rekindled_cost_pips=Mock(side_effect=[(), raw]),
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            cards = GloryHillTask._rekindled_hand_costs(task)
        self.assertEqual(cards, (
            (387, 836, 3), (523, 836, 3), (663, 836, 1), (798, 836, 1),
            (934, 836, 1), (1064, 836, 3), (1206, 836, 3),
        ))
        self.assertEqual(GloryHillTask._rekindled_special_hand_cards(task, cards), ())

    def test_rekindled_hand_costs_ignores_single_noisy_five_pip_cluster(self):
        raw = ((210, 5), (475, 1), (637, 1), (800, 3), (962, 1), (1125, 1))
        task = SimpleNamespace(
            frame=object(),
            _rekindled_cost_pips=Mock(side_effect=[(), raw]),
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            cards = GloryHillTask._rekindled_hand_costs(task)
        self.assertEqual(cards, ((475, 836, 1), (637, 836, 1), (800, 836, 3), (962, 836, 1), (1125, 836, 1)))

    def test_burst_plays_prism_before_crownless_draw_at_five_cards(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._play_rekindled_special_card.return_value = False
        task._rekindled_occupied.return_value = (True, True, True, False, False, False, True)
        task._use_rekindled_tuning_field.return_value = False
        task._place_rekindled_god_king_treasure.return_value = False
        task._rekindled_hand_costs.return_value = ((475, 836, 1),) * 5
        task._rekindled_summon.side_effect = [False, True]
        deployment = (3, 3, 2)

        self.assertTrue(GloryHillTask._play_rekindled_burst_step(task, deployment, set(), set(), set(), {}))
        task._draw_with_rekindled_god_king_domain.assert_not_called()
        self.assertEqual(task._rekindled_summon.call_args.kwargs['only_card'], '釉变幼岩')

    def test_ice_cocoon_recycles_surplus_unplayable_one_cost_on_full_board(self):
        deployment = (4, 3, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_hand_costs.return_value = ((640, 676, 1), (800, 676, 1))
        task._rekindled_occupied.return_value = (True, True, True, False, False, True, True)
        task._exact.return_value = True
        task._read_card_details.side_effect = [('寒冰之茧', set()), ('霜鳞蜃甲', set())]
        task._rekindled_deployment.return_value = deployment
        task._recycle_rekindled_card.return_value = True

        self.assertTrue(GloryHillTask._charge_rekindled_ice_cocoon(task, deployment))
        task._recycle_rekindled_card.assert_called_once_with(deployment, 640, 1, '霜鳞蜃甲')

    def test_burst_morphs_blade_noble_for_direct_damage_at_three_energy(self):
        deployment = (4, 3, 3)
        task = Mock(spec=GloryHillTask)
        task._rekindled_hand_costs.return_value = ((800, 676, 3),)
        task._find_rekindled_tuning_card.return_value = (800, 676, 3)
        task._rekindled_deployment.side_effect = [deployment, (4, 3, 0)]
        task._drag.return_value = True
        task._result.return_value = None
        task._wait_visible.side_effect = lambda fn, timeout=4: fn()

        self.assertTrue(GloryHillTask._morph_rekindled_blade_noble(task, deployment))

    def test_rekindled_hand_costs_reconstructs_seven_card_hand_when_left_one_costs_are_buried(self):
        # Observed live in Aldo V7.3 (19:05:27 & 19:07:33): only rightmost card at x=1206 had an uncovered pip.
        task = SimpleNamespace(
            frame=object(),
            _rekindled_cost_pips=Mock(side_effect=[(), ((1206, 3),), ((1206, 3),)]),
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            cards = GloryHillTask._rekindled_hand_costs(task)
        self.assertEqual(cards, (
            (387, 836, 1), (523, 836, 1), (663, 836, 1), (798, 836, 1),
            (934, 836, 1), (1064, 836, 1), (1206, 836, 3),
        ))

    def test_burst_cycles_prism_before_spending_last_energy_on_treasure(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('1/2', None)
        task._play_rekindled_special_card.return_value = False
        task._rekindled_occupied.return_value = (False, True, True, False, False, False, False)
        task._use_rekindled_tuning_field.return_value = False
        task._rekindled_summon.return_value = True
        deployment = (4, 2, 1)

        self.assertTrue(GloryHillTask._play_rekindled_burst_step(task, deployment, set(), set(), set(), {}))
        task._rekindled_summon.assert_called_once_with(deployment, only_card='釉变幼岩')
        task._place_rekindled_god_king_treasure.assert_not_called()

    def test_burst_burns_blade_noble_before_looping_prism_at_four_plus_energy(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._play_rekindled_special_card.return_value = False
        task._rekindled_occupied.return_value = (True, True, True, False, False, True, True)
        task._use_rekindled_tuning_field.return_value = False
        task._morph_rekindled_blade_noble.return_value = True
        deployment = (3, 3, 4)

        self.assertTrue(GloryHillTask._play_rekindled_burst_step(task, deployment, set(), set(), set(), {}))
        task._morph_rekindled_blade_noble.assert_called_once_with(deployment)
        task._rekindled_summon.assert_not_called()

    def test_blade_noble_finds_buried_copy_in_seven_card_hand_and_accepts_lethal_settlement(self):
        deployment = (3, 3, 5)
        task = Mock(spec=GloryHillTask)
        hand = ((387, 836, 1), (523, 836, 1), (663, 836, 1), (798, 836, 1),
                (934, 836, 1), (1064, 836, 1), (1206, 836, 1))
        task._rekindled_hand_costs.return_value = hand
        task._find_rekindled_tuning_card.side_effect = [None, (663, 836, 1)]
        task._rekindled_deployment.return_value = deployment
        task._drag.return_value = True
        task._result.return_value = SimpleNamespace(name='挑战成功')
        task._wait_visible.side_effect = lambda fn, timeout=4: fn()

        self.assertTrue(GloryHillTask._morph_rekindled_blade_noble(task, deployment))

    def test_opening_tower_draw_preserves_energy_for_the_transport(self):
        deployment = (1, 0, 2)
        task = Mock(spec=GloryHillTask)
        puppet = (640, 676, 1)
        target = (800, 676, 3)
        task._rekindled_domain_charge.return_value = 0
        task._rekindled_deployment.return_value = deployment
        task._find_rekindled_tuning_card.return_value = puppet
        task._rekindled_hand_costs.return_value = (puppet, target)

        self.assertFalse(GloryHillTask._draw_for_rekindled_tower(task, (1, 0, 1), need_second_target=True))
        task._morph_rekindled_draw_or_energy.assert_not_called()
        self.assertTrue(GloryHillTask._draw_for_rekindled_tower(task, deployment, need_second_target=True))
        task._morph_rekindled_draw_or_energy.assert_called_once_with(deployment, puppet, PUPPET, 2)
        task._morph_rekindled_draw_or_energy.reset_mock()
        task._rekindled_hand_costs.return_value = (puppet, target, (962, 676, 3))
        self.assertFalse(GloryHillTask._draw_for_rekindled_tower(task, deployment, need_second_target=True))
        task._morph_rekindled_draw_or_energy.assert_not_called()

    def test_funds_transport_search_only_with_a_search_card_and_summon_target(self):
        deployment = (1, 1, 1)
        task = Mock(spec=GloryHillTask)
        search_card = (640, 676, 1)
        pig = (800, 676, 1)
        target = (960, 676, 3)
        task._rekindled_deployment.return_value = deployment
        task._rekindled_hand_costs.return_value = (search_card, pig)
        self.assertFalse(GloryHillTask._fund_rekindled_transport_search(task, deployment))
        task._rekindled_hand_costs.return_value = (search_card, pig, target)
        task._find_rekindled_tuning_card.return_value = None
        self.assertFalse(GloryHillTask._fund_rekindled_transport_search(task, deployment))
        task._morph_rekindled_draw_or_energy.assert_not_called()

        task._find_rekindled_tuning_card.side_effect = [search_card, pig]
        self.assertTrue(GloryHillTask._fund_rekindled_transport_search(task, deployment))
        task._morph_rekindled_draw_or_energy.assert_called_once_with(deployment, pig, PIG, 3)

    def test_rekindled_deployment_settles_a_summon_picker_from_tuning(self):
        task = Mock(spec=GloryHillTask)
        task._rekindled_discover_count.side_effect = [None, 0, None]
        summon_picker_visible = iter((True, False))
        task._exact.side_effect = lambda region, title: (
            title == '选择想要召唤的手牌' and next(summon_picker_visible, False))
        task._rekindled_deployment.return_value = (3, 4, 1)

        self.assertEqual(GloryHillTask._rekindled_deployment_settled(task), (3, 4, 1))
        task._dismiss_rekindled_picker.assert_called_once()
        task._choose_rekindled_treasure.assert_called_once()
        task._wait_rekindled_reveal.assert_not_called()

    def test_rekindled_deployment_clears_core_reveal_from_same_round(self):
        task = Mock(spec=GloryHillTask)
        task._rekindled_discover_count.return_value = None
        task._exact.side_effect = lambda region, title: title == '海维夏'
        task._read_rekindled_turn.return_value = (4, 4, 1)
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertEqual(GloryHillTask._rekindled_deployment_settled(task, core_name='海维夏'), (4, 4, 1))
        task._read_rekindled_turn.assert_called_once_with('海维夏')

    def test_god_king_uses_revealed_core_in_round_two_before_paying_life(self):
        deployment = (2, 2, 1)
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._draw_with_rekindled_god_king_domain.return_value = False
        task._use_rekindled_tuning_field.return_value = False
        task._use_rekindled_hunting_horn.return_value = False
        task._reset_rekindled_landmark_with_map.return_value = False
        task._reset_rekindled_landmark_with_musician.return_value = False
        task._rekindled_occupied.return_value = (True, True, False, False, True, True, True)
        task._play_rekindled_special_card.return_value = True

        self.assertTrue(GloryHillTask._play_rekindled_god_king_step(
            task, deployment, set(), set(), Mock(), set(), {}, set()))

        task._play_rekindled_special_card.assert_called_once_with(deployment, core_name=REKINDLED_GOD_KING_CORE)
        task._use_rekindled_tuning_prism.assert_not_called()

    def test_god_king_summon_checks_the_new_slot_and_reconstructed_board(self):
        deployment = (2, 3, 1)
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._rekindled_hand_costs.return_value = ((962, 836, 1),)
        task._rekindled_special_hand_cards.return_value = (638,)
        task._screen_point.side_effect = lambda x, y: (x, y)
        task._exact.side_effect = lambda region, name: name == REKINDLED_GOD_KING_CORE
        task._rekindled_deployment.side_effect = [deployment, (2, 1, 1)]
        task._rekindled_occupied.side_effect = [
            (True, False, True, False, True, False, True),
            (False, True, False, False, False, False, False),
        ]
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._play_rekindled_special_card(
            task, deployment, core_name=REKINDLED_GOD_KING_CORE))
        task._drag.assert_called_once_with((638, HAND_Y), (SLOTS[1], SLOT_Y))

    def test_god_king_uses_an_ordinary_base_when_opening_has_no_summoner(self):
        deployment = (1, 0, 5)
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        empty_board = (False,) * len(SLOTS)
        task._rekindled_occupied.return_value = empty_board
        task._rekindled_hand_costs.return_value = [(640, 836, 1)] * 5
        for action in (task._draw_with_rekindled_god_king_domain, task._use_rekindled_tuning_field,
                       task._use_rekindled_hunting_horn, task._reset_rekindled_landmark_with_map,
                       task._reset_rekindled_landmark_with_musician, task._place_rekindled_god_king_treasure,
                       task._find_rekindled_tuning_card):
            action.return_value = False
        task._rekindled_summon.side_effect = lambda state, **options: 'only_card' not in options

        draw = Mock()
        self.assertTrue(GloryHillTask._play_rekindled_god_king_step(
            task, deployment, set(), set(), draw, set(), {}, set()))
        task._place_rekindled_god_king_treasure.assert_not_called()
        self.assertEqual(task._rekindled_summon.call_args.args, (deployment,))
        self.assertNotIn('only_card', task._rekindled_summon.call_args.kwargs)
        draw.assert_not_called()

        deployment = (2, 1, 1)
        task._use_rekindled_tuning_prism.return_value = False
        task._rekindled_hand_costs.return_value = [(640, 836, 1)]
        self.assertTrue(GloryHillTask._play_rekindled_god_king_step(
            task, deployment, set(), set(), draw, set(), {}, set()))
        self.assertEqual(task._rekindled_summon.call_args.args, (deployment,))
        draw.assert_not_called()
        task._use_rekindled_tuning_prism.assert_not_called()

    def test_god_king_reserves_life_after_the_late_special_summon_payment(self):
        deployment = (5, 2, 0)
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        for action in (task._draw_with_rekindled_god_king_domain, task._use_rekindled_tuning_field,
                       task._use_rekindled_hunting_horn, task._reset_rekindled_landmark_with_map,
                       task._reset_rekindled_landmark_with_musician,
                       task._play_rekindled_special_card, task._move_rekindled_god_king_to_front):
            action.return_value = False
        task._use_rekindled_tuning_prism.side_effect = (
            lambda state, summoner, musician, *, minimum_hp, attempted: 22 > minimum_hp)

        self.assertFalse(GloryHillTask._play_rekindled_god_king_step(
            task, deployment, set(), set(), Mock(), set(), {}, set()))
        self.assertEqual(task._use_rekindled_tuning_prism.call_count, 2)

    def test_god_king_does_not_pay_again_when_the_first_summon_confirmation_lags(self):
        deployment = (2, 2, 1)
        task = Mock(spec=GloryHillTask)
        task._rekindled_hand_costs.return_value = [(640, 836, 3)]
        task._rekindled_tuning_musician_ready.return_value = 35
        task._rekindled_occupied.return_value = (True, False, False, False, False, False, False)
        task._read_card_details.return_value = ('噼啪啪', set())
        task._rekindled_deployment.return_value = deployment
        task._rekindled_deployment_settled.return_value = None
        task._rekindled_health.return_value = (27, 70)
        attempted = set()

        for _ in range(2):
            self.assertFalse(GloryHillTask._use_rekindled_tuning_prism(
                task, deployment, '噼啪啪', '奏谕乐师', minimum_hp=28, attempted=attempted))

        task._click_rekindled_field_skill.assert_called_once()

    def test_hologram_reopens_a_confirmed_landmark_once(self):
        deployment = (2, 2, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.return_value = (True, True, False, False, False, True, True)
        task._read_card_details.side_effect = [('全息地图', set()), ('路标刻像', set())]
        task._rekindled_deployment.return_value = deployment
        checked = {(2, 5)}
        confirmed = {(2, 5)}

        self.assertTrue(GloryHillTask._reset_rekindled_landmark_with_map(task, deployment, checked, confirmed))
        task._confirm_rekindled_field_target.assert_called_once_with(deployment, (SLOTS[5],))
        self.assertEqual(checked, {(2, 6)})
        self.assertEqual(confirmed, set())
        self.assertFalse(GloryHillTask._reset_rekindled_landmark_with_map(task, deployment, checked, confirmed))

    def test_musician_moves_only_the_confirmed_landmark_to_its_left_neighbor(self):
        deployment = (2, 2, 2)
        task = Mock(spec=GloryHillTask)
        task._rekindled_occupied.side_effect = [
            (True, False, True, False, False, False, True),
            (True, True, True, False, False, False, False),
        ]
        task._rekindled_field_cost.return_value = 3
        task._read_card_details.side_effect = [('振铎乐师', set()), ('路标刻像', set())]
        task._rekindled_deployment.return_value = deployment
        task._read.return_value = (None, True)
        checked, confirmed = {(2, 6)}, {(2, 6)}
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            self.assertTrue(GloryHillTask._reset_rekindled_landmark_with_musician(task, deployment, checked, confirmed))
        task._drag.assert_called_once_with((SLOTS[6], SLOT_Y), (SLOTS[1], SLOT_Y))
        task._confirm_rekindled_field_target.assert_called_once_with(deployment, (SLOTS[1],))
        self.assertEqual(checked, {(2, 2)})
        self.assertEqual(confirmed, set())

    def test_treasure_drop_can_snap_to_another_empty_slot(self):
        task = Mock(spec=GloryHillTask)
        occupied = (True, False, True, False, False, False, True)
        task._rekindled_deployment.return_value = (2, 2, 2)
        task._rekindled_occupied.return_value = (True, False, True, False, True, False, True)
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._place_rekindled_tuning_treasure(
            task, (2, 2, 3), (800, HAND_Y), occupied, '路标刻像', slots=(6, 5, 4)))
        task._drag.assert_called_once_with((800, HAND_Y), (SLOTS[5], SLOT_Y))
        task._retry_rekindled_from_raised_hand.assert_not_called()

    def test_summon_puffer_checks_life_and_leaves_room_for_the_trigger(self):
        deployment = (2, 2, 2)
        task = Mock(spec=GloryHillTask)
        card = (800, 676, 1)
        task._rekindled_health.return_value = (8, 50)

        self.assertFalse(GloryHillTask._summon_rekindled_puffer(task, deployment))
        self.assertFalse(GloryHillTask._summon_rekindled_puffer(task, (2, 3, 2)))
        task._drag.assert_not_called()

        task._rekindled_health.return_value = (9, 50)
        task._rekindled_occupied.side_effect = [
            (True, True, False, False, False, False, False),
            (True, True, True, False, True, False, False),
        ]
        task._rekindled_hand_costs.return_value = (card,)
        task._find_rekindled_tuning_card.return_value = card
        task._rekindled_deployment.side_effect = [deployment, (2, 4, 1)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._summon_rekindled_puffer(task, deployment))
        task._drag.assert_called_once_with((800, 750), (SLOTS[2], SLOT_Y))

    def test_summon_ape_skill_rechecks_stats_hidden_by_animation(self):
        deployment = (3, 1, 2)
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._rekindled_occupied.return_value = (False, True, False, False, False, False, False)
        task._rekindled_field_cost.return_value = 3
        task._read_card_details.return_value = ('嚣风戏猿', ())
        task._rekindled_deployment.return_value = deployment
        task._rekindled_health.return_value = (43, None)
        task._screen_point.side_effect = lambda x, y: (x, y)
        task.ocr.side_effect = [
            [SimpleNamespace(name='7'), SimpleNamespace(name='10')],
            [],
            [SimpleNamespace(name='9'), SimpleNamespace(name='12')],
        ]
        task._wait_visible.side_effect = lambda check, **kwargs: check() or check()

        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            self.assertTrue(GloryHillTask._use_rekindled_unit_skill(task, deployment, '嚣风戏猿'))
        task._drag_input.click.assert_called_once()

    def test_summon_cycle_leaves_one_ape_and_does_not_recycle_before_confirmed_skills(self):
        deployment = (2, 3, 2)
        for ape_skill_applied in (False, True):
            with self.subTest(ape_skill_applied=ape_skill_applied):
                task = Mock(spec=GloryHillTask)
                task._rekindled_health.return_value = (35, 30)
                task._rekindled_occupied.side_effect = [
                    (True, True, False, False, True, False, False),
                    (True, True, False, False, False, False, False),
                    (True, False, False, False, False, False, False),
                ]
                task._read_card_details.side_effect = [('魔王河豚', ()), ('嚣风戏猿', ()), ('嚣风戏猿', ())]
                task._rekindled_deployment.side_effect = [deployment] * 5 + [(2, 2, 2), (2, 1, 2)]
                task._wait_visible.side_effect = lambda check, **kwargs: check()
                task._use_rekindled_unit_skill.return_value = ape_skill_applied

                result = GloryHillTask._recycle_rekindled_summon_pair(task, deployment, puffer_skill_confirmed=True)

                task._use_rekindled_unit_skill.assert_called_once_with(deployment, '嚣风戏猿', only_slot=4)
                if ape_skill_applied:
                    self.assertEqual(result, 2)
                    self.assertEqual(task._drag.call_args_list, [
                        call((SLOTS[4], SLOT_Y), RECYCLE, via=(1480, 680)),
                        call((SLOTS[1], SLOT_Y), RECYCLE, via=(1480, 680)),
                    ])
                else:
                    self.assertEqual(result, 0)
                    task._drag.assert_not_called()

    @staticmethod
    def _summon_reader(before, after, hand, name, occupied_before, occupied_after):
        """Reader whose board flips to `after` once the card is actually dragged."""
        state = {'deployed': False}

        def drag(*args, **kwargs):
            state['deployed'] = True
            return True

        return SimpleNamespace(
            _rekindled_occupied=lambda: occupied_after if state['deployed'] else occupied_before,
            _rekindled_hand_costs=lambda: hand,
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _read_card_details=lambda *args, **kwargs: (name, set()),
            _rekindled_deployment=lambda: after if state['deployed'] else before,
            _drag=Mock(side_effect=drag), _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )

    def test_rekindled_three_cost_is_never_summoned_straight_into_a_slot(self):
        """A 3-cost only enters play by tuning onto a base, never as a normal summon."""
        task = self._summon_reader(
            (4, 1, 4), (4, 2, 1), ((800, 836, 3),), '探隧重机',
            (True, False, False, False, False, False, False),
            (True, True, False, False, False, False, False),
        )
        self.assertFalse(GloryHillTask._rekindled_summon(task, (4, 1, 4)))
        task._drag.assert_not_called()

    def test_rekindled_one_cost_base_still_lands_when_energy_allows(self):
        """The summon step only lays 1-cost bases now, and those must still deploy."""
        task = self._summon_reader(
            (2, 1, 4), (2, 2, 3), ((556, 836, 1), (718, 836, 3)), '工头布偶',
            (False, True, False, False, False, False, False),
            (False, True, True, False, False, False, False),
        )
        self.assertTrue(GloryHillTask._rekindled_summon(task, (2, 1, 4)))
        task._drag.assert_called_once_with((556, HAND_Y), (SLOTS[2], SLOT_Y))

    def test_rekindled_summoner_resolves_its_picker_before_checking_the_board(self):
        deployment = (1, 0, 3)
        task = Mock(spec=GloryHillTask)
        task._rekindled_hand_costs.return_value = ((800, 836, 1),)
        task._read_card_details.return_value = ('噼啪啪', ())
        task._rekindled_hand_stats.return_value = {}
        task._rekindled_occupied.side_effect = [(False,) * 7, (False, True, False, False, False, False, False)]
        task._rekindled_deployment.side_effect = [deployment, None, (1, 1, 2), (1, 1, 2)]
        task._rekindled_discover_count.side_effect = [0, None]
        task._wait_visible.side_effect = lambda condition, **kwargs: condition()

        self.assertTrue(GloryHillTask._rekindled_summon(task, deployment))
        task._drag.assert_called_once_with((800, HAND_Y), (SLOTS[1], SLOT_Y))
        task._rekindled_deployment_settled.assert_called_once_with(preferred_discover='奏谕乐师')

    def test_rekindled_summon_does_not_starve_a_single_front_base(self):
        task = self._summon_reader(
            (2, 1, 2), (2, 2, 1), ((556, 836, 1), (718, 836, 3)), '工头布偶',
            (False, True, False, False, False, False, False),
            (False, True, True, False, False, False, False),
        )
        self.assertTrue(GloryHillTask._rekindled_summon(task, (2, 1, 2)))
        task._drag.assert_called_once_with((556, HAND_Y), (SLOTS[2], SLOT_Y))

    def test_rekindled_summon_uses_free_front_slot_when_three_cost_is_unaffordable(self):
        task = self._summon_reader(
            (2, 2, 2), (2, 3, 1), ((556, 836, 1), (718, 836, 3)), '工头布偶',
            (False, True, True, False, False, False, False),
            (True, True, True, False, False, False, False),
        )
        self.assertTrue(GloryHillTask._rekindled_summon(task, (2, 2, 2)))
        task._drag.assert_called_once_with((556, HAND_Y), (SLOTS[0], SLOT_Y))

    def test_rekindled_summon_tries_the_next_empty_slot_when_one_refuses(self):
        """The back row rejects ordinary summons, so a single fixed slot deadlocks at 3/4."""
        hand = ((800, 836, 1),)
        occupied_before = (False, True, False, False, False, False, False)
        # Only slot 0 accepts; REKINDLED_SUMMON_ORDER would try 2, 0, 4, ... first.
        accepting = 0
        state = {'deployed': False, 'tried': []}

        def drag(source, target):
            slot = next(index for index, x in enumerate(SLOTS) if (x, SLOT_Y) == target)
            state['tried'].append(slot)
            if slot == accepting and source[1] == HAND_Y:
                state['deployed'] = True
            return True

        task = SimpleNamespace(
            _rekindled_occupied=lambda: (
                (True, True, False, False, False, False, False) if state['deployed'] else occupied_before
            ),
            _rekindled_hand_costs=lambda: hand,
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _read_card_details=lambda *args, **kwargs: ('工头布偶', set()),
            _rekindled_deployment=lambda: (2, 2, 1) if state['deployed'] else (2, 1, 2),
            _drag=Mock(side_effect=drag), _wait_visible=lambda check, **kwargs: check(),
            _retry_rekindled_from_raised_hand=Mock(return_value=False),
            log_info=Mock(),
        )
        self.assertTrue(GloryHillTask._rekindled_summon(task, (2, 1, 2)))
        # Slot 2 is tried at both hand heights before the fallback moves on to slot 0.
        self.assertEqual(state['tried'], [2, 2, 0])

    def test_rekindled_full_board_trades_the_weakest_unit_for_a_three_cost(self):
        """A full board is exactly when a 3-cost has nowhere to be tuned onto."""
        from src.task.glory_hill import RECYCLE

        occupied = (True, True, True, False, True, False, False)
        state = {'recycled': False}

        def drag(source, target, *, via):
            if target == RECYCLE:
                state['recycled'] = True
            return True

        task = SimpleNamespace(
            _rekindled_occupied=lambda: (
                (False, True, True, False, True, False, False) if state['recycled'] else occupied
            ),
            _rekindled_deployment=lambda: (3, 3 if state['recycled'] else 4, 4),
            _rekindled_field_stats=lambda: ((0, 1, 2), (1, 2, 8), (2, 3, 6), (4, 1, 4)),
            _drag=Mock(side_effect=drag),
            _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )
        task._recycle_rekindled_weakest = (
            lambda deployment, cost: GloryHillTask._recycle_rekindled_weakest(task, deployment, cost))
        self.assertTrue(GloryHillTask._recycle_rekindled_weakest(task, (3, 4, 4), 3))
        # Slot 0 holds the flimsiest unit (耐久 2), so that is the one traded away.
        task._drag.assert_called_once_with((SLOTS[0], SLOT_Y), RECYCLE, via=(1480, 680))

    def test_bipolar_core_replaces_a_front_unit_without_recycling_either_bipolar(self):
        deployment = (4, 4, 2)
        protected = ('双极·渊陨重锋', '双极·星升辉铳')
        task = Mock(spec=GloryHillTask)
        task._rekindled_field_stats.return_value = ((0, 3, 6), (1, 4, 6), (2, 2, 8), (4, 2, 3))
        task._rekindled_occupied.return_value = (True, True, True, False, True, False, False)
        task._read_card_details.side_effect = [(protected[0], ()), (protected[1], ()), ('矿岩机麋', ())]
        task._rekindled_deployment.side_effect = [deployment, deployment, deployment, (4, 3, 2)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._recycle_rekindled_weakest(
            task, deployment, 3, protected, prefer_front=True))
        task._drag.assert_called_once_with((SLOTS[2], SLOT_Y), RECYCLE, via=(1480, 680))

    def test_rekindled_full_board_keeps_a_sturdy_unit_over_a_cheap_card(self):
        """Swapping a 耐久 8 unit for another 1-cost is a downgrade, not a trade."""
        from src.task.glory_hill import RECYCLE

        task = SimpleNamespace(
            _rekindled_occupied=lambda: (True, True, True, False, True, False, False),
            _rekindled_field_stats=lambda: ((0, 1, 8), (1, 2, 8), (2, 3, 6), (4, 1, 4)),
            _drag=Mock(return_value=True),
            _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )
        task._recycle_rekindled_weakest = (
            lambda deployment, cost: GloryHillTask._recycle_rekindled_weakest(task, deployment, cost))
        self.assertFalse(GloryHillTask._recycle_rekindled_weakest(task, (3, 4, 1), 1))
        task._drag.assert_not_called()

    def test_rekindled_full_front_row_never_evicts_a_unit_for_another_base(self):
        """Every unit on the board can host a 3-cost, so trading one for a base loses value."""
        from src.task.glory_hill import RECYCLE

        task = SimpleNamespace(
            _rekindled_occupied=lambda: (True, True, True, False, True, False, False),
            _rekindled_field_stats=lambda: ((0, 1, 2), (1, 2, 8), (2, 3, 6), (4, 1, 4)),
            _rekindled_hand_costs=lambda: ((800, 836, 1),),
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _read_card_details=lambda *args, **kwargs: ('工头布偶', set()),
            _rekindled_deployment=lambda: (3, 4, 2),
            _drag=Mock(return_value=True),
            _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )
        task._recycle_rekindled_weakest = (
            lambda deployment, cost: GloryHillTask._recycle_rekindled_weakest(task, deployment, cost))
        self.assertFalse(GloryHillTask._rekindled_summon(task, (3, 4, 2)))
        self.assertFalse(any(call.args[1] == RECYCLE for call in task._drag.call_args_list))

    def test_full_front_row_preserves_finished_units_without_a_confirmed_replacement(self):
        from src.task.glory_hill import RECYCLE

        state = {'occupied': (True, True, True, False, True, False, False)}

        def recycled(source, target):
            if target == RECYCLE:
                state['occupied'] = tuple(
                    used and x != source[0] for x, used in zip(SLOTS, state['occupied']))
            return True

        task = SimpleNamespace(
            frame=object(),
            _rekindled_occupied=lambda: state['occupied'],
            _rekindled_field_stats=lambda: ((0, 2, 8), (1, 9, 26), (2, 3, 6), (4, 3, 6)),
            _rekindled_hand_costs=lambda: ((800, 836, 1), (960, 836, 3)),
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _read_card_details=lambda *args, **kwargs: ('工头布偶', set()),
            _rekindled_field_cost=lambda image, slot: 3,
            _rekindled_deployment=lambda: (4, sum(state['occupied']), 2),
            _drag=Mock(side_effect=recycled),
            _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
            _rekindled_recycle_round=None,
        )
        task._recycle_rekindled_weakest = (
            lambda deployment, cost: GloryHillTask._recycle_rekindled_weakest(task, deployment, cost))
        with patch('src.task.GloryHillTask.board_image', return_value=object()), \
                patch.object(GloryHillTask, '_rekindled_field_cost', return_value=3):
            self.assertFalse(GloryHillTask._rekindled_tune(task, (4, 4, 2), {}))
        task._drag.assert_not_called()

    def test_rekindled_tune_still_finds_a_base_whose_cost_could_not_be_read(self):
        """An unreadable pip row used to disqualify every occupied slot.

        `_rekindled_field_cost` returning None means "could not read", not "not a base".
        Treating it as a non-target skipped the whole tune branch, so a hand holding
        3 费 cards never got one onto the board.
        """
        occupied = (True, True, False, False, False, False, False)
        hand = ((640, 836, 1), (800, 836, 3))

        def drag(source, target):
            return True

        task = SimpleNamespace(
            frame=object(),
            _rekindled_occupied=lambda: occupied,
            _rekindled_hand_costs=lambda: hand,
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _rekindled_field_cost=lambda image, slot: None,
            _read_card_details=lambda x, y: ('裂变幼岩', set()),
            _rekindled_tune_candidates=lambda deployment, cards, cost: [(640, '工头布偶')],
            _rekindled_deployment=Mock(side_effect=[(2, 2, 2), (2, 2, 2), (2, 2, 1)]),
            _drag=Mock(side_effect=drag),
            _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
            _rekindled_recycle_round=None,
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()), \
                patch('src.task.GloryHillTask.card_fingerprint', return_value=b'art'), \
                patch('src.task.GloryHillTask.same_card_art', return_value=False):
            self.assertTrue(GloryHillTask._rekindled_tune(task, (2, 2, 2), {}))
        task._drag.assert_called_once_with((640, HAND_Y), (SLOTS[1], SLOT_Y))

    def test_rekindled_tune_skips_a_confirmed_core_without_pips(self):
        deployment = (6, 1, 2)
        task = Mock(spec=GloryHillTask)
        task.frame = object()
        task._rekindled_hand_costs.return_value = ((640, 836, 1), (800, 836, 3))
        task._rekindled_occupied.return_value = (False, False, True, False, False, False, False)
        task._rekindled_field_cost.return_value = None
        task._read_card_details.return_value = ('海维夏', set())
        task._rekindled_deployment.return_value = deployment

        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            self.assertFalse(GloryHillTask._rekindled_tune(task, deployment, {}))

        task._drag.assert_not_called()

    def test_summon_deck_does_not_tune_over_a_deployed_puffer(self):
        deployment = (2, 1, 2)
        task = Mock(spec=GloryHillTask)
        task.frame = object()
        task._rekindled_hand_costs.return_value = ((640, 836, 1), (800, 836, 3))
        task._rekindled_occupied.return_value = (False, True, False, False, False, False, False)
        task._rekindled_field_cost.return_value = 1
        task._read_card_details.return_value = ('魔王河豚', set())
        task._rekindled_deployment.return_value = deployment

        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            self.assertFalse(GloryHillTask._rekindled_tune(task, deployment, {},
                                                          protect_field={'魔王河豚'}))

        task._drag.assert_not_called()

    def test_rekindled_tune_accepts_card_consumption_when_pip_does_not_update(self):
        deployment = (2, 1, 2)
        hand = [(640, 836, 1), (800, 836, 3)]
        occupied = (True, False, False, False, False, False, False)

        def drag(source, target):
            hand.pop(0)
            return True

        task = SimpleNamespace(
            frame=object(),
            _rekindled_occupied=lambda: occupied,
            _rekindled_hand_costs=lambda: tuple(hand),
            _rekindled_field_cost=lambda image, slot: 1,
            _rekindled_tune_candidates=lambda deployment, cards, cost: [(640, CLERIC)],
            _rekindled_deployment=lambda: (2, 1, 1),
            _drag=Mock(side_effect=drag),
            _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )
        tuned = {}
        image = np.zeros((900, 1600, 3), dtype=np.uint8)
        with patch('src.task.GloryHillTask.board_image', return_value=image), \
                patch('src.task.GloryHillTask.card_fingerprint', return_value=b'art'):
            self.assertTrue(GloryHillTask._rekindled_tune(task, deployment, tuned))
        self.assertEqual(tuned, {0: b'art'})
        task._drag.assert_called_once_with((640, HAND_Y), (SLOTS[0], SLOT_Y))

        # Resuming from the board has no cached fingerprint. The green damage value
        # still identifies a 1-cost unit that took its first tune.
        image[512:524, SLOTS[0] - 63:SLOTS[0] - 56] = (151, 255, 200)
        task._rekindled_tune_candidates = Mock(return_value=[(800, '矿岩机麋')])
        task._rekindled_field_cost = Mock(side_effect=[1, 3])
        task._rekindled_deployment = lambda: (3, 1, 1)
        with patch('src.task.GloryHillTask.board_image', return_value=image):
            self.assertTrue(GloryHillTask._rekindled_tune(task, (3, 1, 3), {}))
        self.assertEqual(task._rekindled_tune_candidates.call_args.args[-1], 3)

    def test_three_cost_junk_never_enters_the_summon_loop(self):
        """3 费 cannot be summoned at all, so summon leaves 荣光节使 for the recycle step."""

        hand = [(800, 836, 3)]
        task = SimpleNamespace(
            _rekindled_occupied=lambda: (True, False, False, False, False, False, False),
            _rekindled_hand_costs=lambda: tuple(hand),
            _rekindled_hand_stats=lambda *args, **kwargs: {},
            _read_card_details=lambda *args, **kwargs: ('荣光节使', set()),
            _rekindled_deployment=Mock(side_effect=[(3, 1, 2)]),
            _drag=Mock(return_value=True),
            _wait_visible=lambda check, **kwargs: check(),
            log_info=Mock(),
        )
        task._recycle_rekindled_card = (
            lambda deployment, x, cost, name: GloryHillTask._recycle_rekindled_card(
                task, deployment, x, cost, name))
        self.assertFalse(GloryHillTask._rekindled_summon(task, (3, 1, 2)))
        task._drag.assert_not_called()

    def test_cleric_is_never_treated_as_junk(self):
        """赦罪节使 prints 伤害 1: it is the deck's only 力量 3 one-cost body."""

        self.assertNotIn(CLERIC, REKINDLED_JUNK)
        self.assertIn(CLERIC, REKINDLED_BASES)

    def test_rekindled_damage_outranks_durability_when_choosing_a_unit(self):
        """Combat subtracts the survivors' total 伤害, so damage is the score to maximise."""
        sturdy = rekindled_card_value({'伤害': 2, '力量': 2, '耐久': 26}, 3)
        hard_hitting = rekindled_card_value({'伤害': 11, '力量': 5, '耐久': 9}, 3)
        self.assertGreater(hard_hitting, sturdy)

    def test_rekindled_special_summon_counts_echoes_separately_from_treasures(self):
        occupied = (True, True, False, False, False, False, False)
        task = SimpleNamespace(
            _rekindled_deployment=lambda: (1, 1, 1),
            _rekindled_occupied=lambda: occupied,
        )
        self.assertEqual(GloryHillTask._rekindled_special_summon_result(task, 1, 0), (1, 1, 1))

    def test_rekindled_domain_art_does_not_count_as_a_hand_cost_pip(self):
        task = SimpleNamespace(
            frame=object(),
            _rekindled_cost_pips=Mock(side_effect=[
                (), ((475, 1), (637, 3), (800, 3), (962, 3), (1039, 1)),
            ]),
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            cards = GloryHillTask._rekindled_hand_costs(task)
        self.assertEqual(GloryHillTask._rekindled_special_hand_cards(task, cards), (1125,))

    def test_rekindled_hand_prefers_the_row_with_multiple_printed_costs(self):
        task = SimpleNamespace(
            frame=object(),
            _rekindled_cost_pips=Mock(side_effect=[
                ((800, 2),), ((556, 1), (719, 3), (881, 1), (1044, 3)),
            ]),
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()):
            cards = GloryHillTask._rekindled_hand_costs(task)
        self.assertEqual(cards, ((556, 836, 1), (719, 836, 3), (881, 836, 1), (1044, 836, 3)))

    def test_a_blank_detail_page_still_names_a_three_cost_for_the_second_tune(self):
        """The 3 费 that stacks the last 3 damage used to be dropped when OCR came back empty."""
        task = SimpleNamespace(
            _read_card_details=Mock(return_value=None),
            _rekindled_hand_stats=lambda x, cost, header: (dict({'伤害': 3, '力量': 3, '耐久': 6})
                                                          if x == 800 else {}),
            _rekindled_deployment=lambda: (2, 2, 2),
            log_info=Mock(),
        )
        self.assertEqual(GloryHillTask._rekindled_tune_candidates(task, (2, 2, 2),
                                                                 ((800, 836, 3),), 3),
                         [(800, '探隧重机')])

    def test_an_ambiguous_three_cost_is_still_tuned_rather_than_skipped(self):
        """矿岩机麋 / 荣光节使 / 幻昼骑士 share 3/2/8; an unreadable name must not block the chain."""
        task = SimpleNamespace(
            _read_card_details=Mock(return_value=None),
            _rekindled_hand_stats=lambda x, cost, header: dict({'伤害': 3, '力量': 2, '耐久': 8}),
            _rekindled_deployment=lambda: (2, 2, 2),
            log_info=Mock(),
        )
        self.assertEqual(GloryHillTask._rekindled_tune_candidates(task, (2, 2, 2),
                                                                 ((800, 836, 3),), 3),
                         [(800, '3 费手牌')])

    def test_a_base_body_is_saved_for_the_board_before_it_is_burned_as_tune_fuel(self):
        """The first tune only adds one damage, so a usable 1 费 must not become fuel."""
        task = SimpleNamespace(
            _read_card_details=Mock(return_value=('矿岩机麋', set())),
            _rekindled_deployment=lambda: (2, 2, 2),
            log_info=Mock(),
        )
        candidates = GloryHillTask._rekindled_tune_candidates(
            task, (2, 2, 2), ((640, 836, 3), (800, 836, 3)), 3)
        self.assertEqual(candidates, [(640, '矿岩机麋')])

    def test_card_art_rejects_lookalike_with_a_local_change(self):
        card = np.full((8, 28, 3), 80, dtype=np.uint8)
        changed = card.copy()
        changed[:, 8:10] = 100
        self.assertFalse(same_card_art(card, changed))
        self.assertTrue(same_card_art(card, card + 2))

    def test_new_round_reuses_matching_hand_but_rechecks_field_skills(self):
        art = np.full((8, 28, 3), 80, dtype=np.uint8)
        new_card = Card(960, 1, 1, '')
        surviving_card = Card(800, 3, 3, '')
        board = Board(2, 1, 2, (False, False, False, False, True, False, False),
                      (surviving_card, new_card), (None, None, None, None, 2, None, None))
        reader = SimpleNamespace(
            frame=object(), _inspections_round=1,
            _hand_inspections=[(art, 3, 3, RIPPER)],
            _field_inspections={4: (art, 2, (VANGUARD, {'嘲讽'}))},
            _read_card_details=Mock(side_effect=[(HUNTER, set()), (VANGUARD, set())]),
            _core_reveal=lambda: False, _detail_open=lambda: False, _read_board=lambda: board,
        )
        with patch('src.task.GloryHillTask.board_image', return_value=object()), \
                patch('src.task.GloryHillTask.hand_headers', return_value=((800, 825), (960, 825))), \
                patch('src.task.GloryHillTask.card_fingerprint', return_value=art):
            named = GloryHillTask._name_board(reader, board)
        self.assertEqual(tuple(card.name for card in named.hand), (RIPPER, HUNTER))
        self.assertEqual(named.taunt, frozenset())
        self.assertEqual([call.args for call in reader._read_card_details.call_args_list],
                         [(960, HAND_Y), (SLOTS[4], SLOT_Y)])

    def test_after_rejected_tune_plan_can_select_another_target(self):
        noble = Card(800, 3, 3, NOBLE)
        board = Board(2, 2, 3, (False, True, True, False, False, False, False), (noble,),
                      (None, 2, 2, None, None, None, None), ('', LIZARD, LIZARD, '', '', '', ''))
        first = choose_fusion_move(board)
        second = choose_fusion_move(board, {(noble.name, first.slot)})
        self.assertEqual(second.kind, 'tune')
        self.assertNotEqual(second.slot, first.slot)

    def test_bare_round_counter_still_reads_the_deployment(self):
        # The HUD sometimes drops the 回合 prefix and shows a bare "3/8"; the shared
        # classic pattern rejects that, which used to empty the whole deployment read.
        task = SimpleNamespace(_rekindled_round_hint=None, _read=lambda region, pattern: (None, None))
        task._number = lambda region, pattern: (
            3 if pattern.pattern == r'^([1-8])\s*[/／]\s*8$' else None)
        self.assertEqual(GloryHillTask._rekindled_round_number(task), 3)

    def test_round_hint_survives_a_counter_hidden_behind_the_opposing_hand(self):
        # A six-card opposing hand slides over the round badge and leaves one sliver of
        # the first digit, so round 2 reads back as "1/8". The counters never move
        # backwards, and the "/8" suffix stays visible, so the pending round wins.
        task = SimpleNamespace(
            _read=lambda region, pattern: (None, SimpleNamespace()),
            _rekindled_round_hint=2)
        task._number = lambda region, pattern: 1
        self.assertEqual(GloryHillTask._rekindled_round_number(task), 2)

    def test_round_hint_steps_aside_once_the_counter_catches_up(self):
        task = SimpleNamespace(
            _read=lambda region, pattern: (None, SimpleNamespace()),
            _rekindled_round_hint=2)
        task._number = lambda region, pattern: 3
        self.assertEqual(GloryHillTask._rekindled_round_number(task), 3)
        self.assertIsNone(task._rekindled_round_hint)

    def test_yuno_re_reads_the_live_energy_before_each_cast(self):
        # The caller's tuple goes stale the moment an earlier action spends energy, and
        # the old loop then bailed out before sending a single key press, reporting
        # "尤诺技能未响应" with two energy still on the counter.
        board = {'energy': 1}

        def cast(*args, **kwargs):
            board['energy'] -= 1

        task = SimpleNamespace(
            _rekindled_deployment=lambda: (4, 4, board['energy']),
            _drag_input=SimpleNamespace(send_key=Mock(side_effect=cast), clickable=lambda: True),
            _wait_visible=lambda check, **kwargs: check(),
            _wait_for_input=Mock(), log_info=Mock(),
        )
        # The stale caller tuple claims one energy; the live counter says otherwise.
        self.assertTrue(GloryHillTask._use_rekindled_stat_tactic(task, (4, 4, 1), '尤诺'))
        self.assertEqual(board['energy'], 0)
        self.assertEqual(task._drag_input.send_key.call_count, 1)

    def test_zani_uses_two_energy_per_cast_and_keeps_the_odd_remainder(self):
        task = Mock(spec=GloryHillTask)
        task._drag_input = Mock()
        task._drag_input.clickable.return_value = True
        task._rekindled_deployment.side_effect = [(4, 4, 5), (4, 4, 3), (4, 4, 3), (4, 4, 1)]
        task._wait_visible.side_effect = lambda check, **kwargs: check()
        self.assertTrue(GloryHillTask._use_rekindled_stat_tactic(task, (4, 4, 5), '赞妮'))
        self.assertEqual(task._drag_input.send_key.call_args_list, [call('e', .14), call('e', .14)])

    def test_core_challenge_card_is_cleared_by_clicking_the_board_behind_it(self):
        # Clicking the card face itself does nothing, so the old single tap left the
        # overlay up and the round spun on this reader until the task aborted with
        # "未识别到激斗重燃的部署页".
        board = {'core': True}
        taps = []

        def tap(x, y, down_time=0):
            taps.append((x, y))
            if (x, y) != REKINDLED_CORE_DISMISS[0]:
                return
            board['core'] = False

        task = SimpleNamespace(
            _mulligan=lambda: None,
            _dismiss_rekindled_picker=lambda: False,
            _rekindled_core_condition=lambda: '核心挑战：…' if board['core'] else None,
            _exact=lambda region, text: False,
            _drag_input=SimpleNamespace(clickable=lambda: True, click=tap, move=Mock(), send_key=Mock()),
            _screen_point=Mock(side_effect=lambda x, y: (x, y)),
            sleep=Mock(), next_frame=Mock(), screenshot=Mock(),
            log_info=Mock(), _wait_visible=lambda check, **kwargs: check(),
            _rekindled_deployment=lambda: (1, 0, 2),
            _rekindled_discover_count=lambda: None,
        )
        self.assertEqual(GloryHillTask._read_rekindled_turn(task), (1, 0, 2))
        self.assertEqual(taps, [REKINDLED_CORE_DISMISS[0]])
        self.assertFalse(task._drag_input.send_key.called)

    def test_core_challenge_card_falls_back_to_escape(self):
        taps = []

        task = SimpleNamespace(
            _mulligan=lambda: None,
            _dismiss_rekindled_picker=lambda: False,
            _rekindled_core_condition=lambda: '核心挑战：…',
            _exact=lambda region, text: False,
            _drag_input=SimpleNamespace(
                clickable=lambda: True,
                click=lambda x, y, down_time=0: taps.append((x, y)),
                move=Mock(), send_key=Mock()),
            _screen_point=Mock(side_effect=lambda x, y: (x, y)),
            sleep=Mock(), next_frame=Mock(), screenshot=Mock(),
            log_info=Mock(), _wait_visible=lambda check, **kwargs: check(),
            _rekindled_deployment=lambda: None,
            _rekindled_discover_count=lambda: None,
        )
        self.assertIsNone(GloryHillTask._read_rekindled_turn(task))
        self.assertEqual(taps, list(REKINDLED_CORE_DISMISS))
        self.assertTrue(task._drag_input.send_key.called)
        self.assertTrue(task.screenshot.called)

    def test_deployment_label_identifies_a_resumed_rekindled_duel(self):
        # A banner can still cover the round counter when a saved run resumes, and the
        # classic loop would then be handed a board it cannot read.
        task = SimpleNamespace(
            _rekindled_discover_count=lambda: None,
            _exact=lambda region, text: text == '已召唤声骸',
            _rekindled_domain_charge=lambda: None,
        )
        self.assertTrue(GloryHillTask._is_rekindled_duel(task))

    def test_domain_meter_identifies_the_duel_before_any_label_is_readable(self):
        # 倒转之塔's N/4 meter is unique to this event; it survives a banner covering
        # both the round counter and the summon label.
        task = SimpleNamespace(
            _rekindled_discover_count=lambda: None,
            _exact=lambda region, text: False,
            _rekindled_domain_charge=lambda: 0,
        )
        self.assertTrue(GloryHillTask._is_rekindled_duel(task))

    def test_stray_summon_picker_counts_as_a_live_duel(self):
        # The picker dims the board, so every counter reads empty; without recognising
        # the picker the entry guard rejects the screen as a broken popup.
        task = SimpleNamespace(
            _rekindled_discover_count=lambda: None,
            _exact=lambda region, text: text == '选择想要召唤的手牌',
            _rekindled_round_number=lambda: None,
            _rekindled_domain_charge=lambda: None,
        )
        self.assertTrue(GloryHillTask._is_rekindled_duel(task))

    def test_stray_picker_is_closed_with_the_confirm_button(self):
        state = {'open': True, 'selected': False}
        clicks = []

        def exact(_region, text):
            if not state['open']:
                return False
            if text == '选择想要召唤的手牌':
                return True
            if text == '确定':
                return SimpleNamespace(center=lambda: (800, 810))
            return text == '1/1' and state['selected']

        def click(*point, **kwargs):
            clicks.append(point)
            if point[1] > 700:
                state['open'] = False
            else:
                state['selected'] = True

        task = SimpleNamespace(
            _exact=exact,
            _drag_input=SimpleNamespace(clickable=lambda: True, click=click),
            _rekindled_picker_costs=lambda: ((527, 3),),
            _rekindled_picker_cards=lambda: (),
            _screen_point=lambda x, y: (x, y),
            _wait_visible=lambda check, **kwargs: check(),
            screenshot=Mock(), log_info=Mock(),
        )
        self.assertTrue(GloryHillTask._dismiss_rekindled_picker(task))
        self.assertFalse(state['open'])
        self.assertGreater(len(clicks), 1)

    def test_return_picker_chooses_a_low_cost_card_and_confirms(self):
        state = {'open': True, 'selected': False}

        def exact(region, text):
            if text == REKINDLED_RETURN_PICKER:
                return state['open']
            if text == '1/1':
                return state['selected']
            if text == '确定':
                return SimpleNamespace(center=lambda: (800, 810))
            return None

        def click(x, y, **kwargs):
            if (x, y) == (800, 810):
                state['open'] = False
            else:
                state['selected'] = True

        task = Mock(spec=GloryHillTask)
        task._exact.side_effect = exact
        task._drag_input = Mock()
        task._drag_input.click.side_effect = click
        task._rekindled_picker_costs.return_value = ((512, 3), (704, 1))
        task._screen_point.side_effect = lambda x, y: (x, y)
        task._wait_visible.side_effect = lambda check, **kwargs: check()

        self.assertTrue(GloryHillTask._dismiss_rekindled_picker(task))
        self.assertEqual(task._drag_input.click.call_args_list,
                         [call(704, 312, down_time=.16), call(800, 810, down_time=.16)])

    def test_missing_picker_is_not_dismissed(self):
        task = SimpleNamespace(
            _exact=lambda region, text: False,
            _drag_input=SimpleNamespace(clickable=lambda: True, click=Mock()),
            screenshot=Mock(), log_info=Mock(),
        )
        self.assertFalse(GloryHillTask._dismiss_rekindled_picker(task))
        task._drag_input.click.assert_not_called()


class TestRekindleCardStats(unittest.TestCase):
    def _box(self, name, x, y, w=80, h=30):
        return SimpleNamespace(name=name, x=x, y=y, width=w, height=h,
                               center=lambda: (x + w / 2, y + h / 2))

    def setUp(self):
        # Geometry copied from a real detail page: labels on one row, values one row below.
        self.boxes = [
            self._box('4', 260, 130),
            self._box('伤害', 388, 155),
            self._box('力量', 578, 157),
            self._box('1', 416, 209),
            self._box('耐久', 767, 155),
            self._box('1', 610, 211),
            self._box('4', 795, 208),
        ]

    def _task(self, boxes=None):
        details = {'open': True}
        return SimpleNamespace(
            height=900, width=1600,
            _inspection_click=Mock(return_value=True),
            _core_reveal=Mock(return_value=None),
            _detail_open=lambda: details['open'],
            _close_details=lambda: details.update(open=False) or True,
            ocr=Mock(return_value=self.boxes if boxes is None else boxes),
        )

    def test_values_are_paired_with_the_label_above_them(self):
        self.assertEqual(GloryHillTask._read_card_stats(self._task(), 483, SLOT_Y),
                         {'伤害': 1, '力量': 1, '耐久': 4})

    def test_unreadable_band_returns_none_instead_of_guessed_numbers(self):
        task = self._task(boxes=[self._box('伤害', 388, 155)])
        self.assertIsNone(GloryHillTask._read_card_stats(task, 483, SLOT_Y))

    def test_circled_digit_is_ignored_in_card_stats(self):
        boxes = self.boxes + [self._box('②', 416, 199)]
        self.assertEqual(GloryHillTask._read_card_stats(self._task(boxes), 483, SLOT_Y),
                         {'伤害': 1, '力量': 1, '耐久': 4})

    def test_v76_odgiel_burst_plan_and_aldo_post_win_dialogue(self):
        from src.task.GloryHillTask import REKINDLED_BURST_DECK, REKINDLED_POST_WIN_DIALOGUES
        self.assertIn('阿尔多', REKINDLED_POST_WIN_DIALOGUES)
        self.assertEqual(REKINDLED_PLANS['奥德吉尔'].deck_order[0], REKINDLED_BURST_DECK)

    def test_v76_find_burst_prism_scans_right_to_left(self):
        task = Mock(spec=GloryHillTask)
        visited = []
        hand = [(387, 836, 1), (798, 836, 1), (1206, 836, 1)]

        def fake_details(x, y, hand=False):
            visited.append(x)
            return ('釉变幼岩', set()) if x == 1206 else ('矿岩熊蜂', set())

        task._read_card_details.side_effect = fake_details
        task._rekindled_hand_costs.return_value = hand
        found = GloryHillTask._find_rekindled_tuning_card(task, '釉变幼岩', 1, hand)
        self.assertEqual(found, (1206, 836, 1))
        self.assertEqual(visited, [1206])

    def test_v76_burst_step_skips_blade_noble_after_two_morphs(self):
        task = Mock(spec=GloryHillTask)
        task._read.return_value = ('0/2', None)
        task._play_rekindled_special_card.return_value = False
        task._rekindled_occupied.return_value = (True, True, True, True, False, True, False)
        task._use_rekindled_tuning_field.return_value = False
        task._place_rekindled_god_king_treasure.return_value = False
        task._draw_with_rekindled_god_king_domain.return_value = False
        task._morph_rekindled_blade_noble.return_value = True
        task._rekindled_hand_costs.return_value = [(1206, 836, 1)] * 7
        task._rekindled_summon.return_value = False
        task._find_rekindled_tuning_card.return_value = None
        task._rekindled_tune.return_value = False
        task._charge_rekindled_ice_cocoon.return_value = False

        domain_checks = {('blade_noble_morph', 0), ('blade_noble_morph', 1)}
        GloryHillTask._play_rekindled_burst_step(task, (4, 3, 6), domain_checks, set(), set(), {})
        task._morph_rekindled_blade_noble.assert_not_called()
