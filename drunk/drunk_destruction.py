import random
import discord
from .drunk_core import (
    BOT_MAX_CAP,
    CARD_SPECS,
    DESTRUCTION_CARD_SPECS,
    DESTRUCTION_LIVES,
    DESTRUCTION_LOSE_CONSOLATION_COINS,
    DESTRUCTION_NORMAL_CARD_WEIGHT,
    DESTRUCTION_REVIVE_WEIGHT,
    DESTRUCTION_TITLE_LABEL,
    DESTRUCTION_WIN_COINS,
    DIVIDER,
    FEMME_DESTRUCTION_THRESHOLD,
    FEMME_GIF_IDLE,
    FEMME_LETHAL_CARDS,
    GIF_DRAW,
    GIF_LOSE,
    GIF_WIN,
    MAX_HAND_SIZE,
    PLAYER_MAX_CAP,
    TURN_SKIP_SECONDS,
    WINE_GLASS_PARTIAL_EMOJI,
    DrunkDualLobbyView,
    DrunkGameView,
    DrunkStorage,
    coin_text,
    femme_line,
    format_bj_unlock_notice,
    get_card_info,
    get_coin_button_emoji,
    get_drink_pool_for_difficulty,
    get_femme_action_lines,
    get_user_avatar_url,
    register_drunk_lobby,
    sanitize_select_desc,
)

MAX_STACK_MULT = 2.0
DUAL_ONLY_CARDS = {
    "d_revive_ally",
    "d_ally_shield",
    "d_ally_sober",
    "d_ally_share_abv",
    "d_ally_coin_link",
    "d_ally_cleanse_stack",
    "d_ally_haste",
}


class DrunkDestructionView(DrunkGameView):
    def __init__(
        self,
        storage: DrunkStorage,
        player: discord.User,
        profile: dict,
        partner: discord.User | None = None,
        partner_profile: dict | None = None,
    ):
        # Khởi tạo trước super().__init__() vì DrunkGameView.__init__ gọi update_components()
        self.p1_hand: list[str] = []
        self.p2_hand: list[str] = []
        self.p1_pending_rewards: list[str] = []
        self.p2_pending_rewards: list[str] = []
        self.p1_drew_this_turn = False
        self.p2_drew_this_turn = False
        self.p1_draws_made = 0
        self.p2_draws_made = 0

        self.nuke_stack_count = 0
        self.nuke_mult = 1.0
        self.coin_mult = 1.0
        self.current_actor_id: int = player.id

        super().__init__(
            storage=storage,
            player=player,
            profile=profile,
            difficulty="destruction",
            partner=partner,
            partner_profile=partner_profile,
        )
        if self.hand and not self.p1_hand:
            self.p1_hand = list(self.hand)
        self.touch_activity()

    def get_card_catalog(self) -> dict[str, tuple]:
        merged = dict(CARD_SPECS)
        merged.update(DESTRUCTION_CARD_SPECS)
        return merged

    def get_drink_pool(self) -> list[dict]:
        return get_drink_pool_for_difficulty(self.difficulty)

    def get_hand_for(self, user_id: int | None = None) -> list[str]:
        if not self.is_dual:
            return self.hand
        return self.p2_hand if (user_id and self.actor_is_p2(user_id)) else self.p1_hand

    def get_pending_rewards_for(self, user_id: int | None = None) -> list[str]:
        if not self.is_dual:
            return self.pending_reward_cards
        return self.p2_pending_rewards if (user_id and self.actor_is_p2(user_id)) else self.p1_pending_rewards

    def get_intox_for(self, user_id: int | None = None) -> int:
        if user_id and self.actor_is_p2(user_id):
            return self.p2_intox
        return self.p_intox

    def get_draws_made_for(self, user_id: int | None = None) -> int:
        if not self.is_dual:
            return self.draws_made
        return self.p2_draws_made if (user_id and self.actor_is_p2(user_id)) else self.p1_draws_made

    def increment_draws_made_for(self, user_id: int | None = None) -> int:
        if not self.is_dual:
            self.draws_made += 1
            return self.draws_made
        if user_id and self.actor_is_p2(user_id):
            self.p2_draws_made += 1
            return self.p2_draws_made
        self.p1_draws_made += 1
        return self.p1_draws_made

    def has_drew_this_turn_for(self, user_id: int | None = None) -> bool:
        if not self.is_dual:
            return self.drew_this_turn
        return self.p2_drew_this_turn if (user_id and self.actor_is_p2(user_id)) else self.p1_drew_this_turn

    def set_drew_this_turn_for(self, user_id: int | None, value: bool) -> None:
        if not self.is_dual:
            self.drew_this_turn = value
            return
        if user_id and self.actor_is_p2(user_id):
            self.p2_drew_this_turn = value
        else:
            self.p1_drew_this_turn = value

    def current_draw_cost(self, user_id: int | None = None) -> int:
        actor_id = user_id if user_id is not None else (self.current_actor_id if self.is_dual else self.player.id)
        return 10 + self.get_draws_made_for(actor_id) * 5

    def can_user_act(self, user_id: int) -> bool:
        if not self.is_dual or not self.partner:
            return user_id == self.player.id
        return user_id == self.current_actor_id

    def pick_reward_card_key(self) -> str:
        pool = list(DESTRUCTION_CARD_SPECS.keys())
        weights = [
            DESTRUCTION_REVIVE_WEIGHT if k == "d_revive_ally" else DESTRUCTION_NORMAL_CARD_WEIGHT
            for k in pool
        ]
        return random.choices(pool, weights=weights, k=1)[0]

    def _current_actor(self) -> discord.User:
        if self.is_dual and self.partner and self.current_actor_id == self.partner.id:
            return self.partner
        return self.player

    def advance_turn_after_skip(self) -> None:
        if not self.is_dual or not self.partner:
            self.turn += 1
            self.phase = "LOCK"
            self.reroll_used = False
            self.drew_this_turn = False
            self.nuke_stack_count = 0
            self.nuke_mult = 1.0
            self.coin_mult = 1.0
            self.deal_glasses()
            return

        if self.current_actor_id == self.player.id:
            self.current_actor_id = self.partner.id
            self.p2_drew_this_turn = False
        else:
            self.current_actor_id = self.player.id
            self.p1_drew_this_turn = False
            self.turn += 1
            self.nuke_stack_count = 0
            self.nuke_mult = 1.0
            self.coin_mult = 1.0

        self.phase = "LOCK"
        self.reroll_used = False
        self.show_drink_gif = False
        self.deal_glasses()

    def _advance_dual_turn(self) -> None:
        self.advance_turn_after_skip()
        self.touch_activity()

    def clear_match_history(self) -> None:
        self.p1_hand.clear()
        self.p2_hand.clear()
        self.p1_pending_rewards.clear()
        self.p2_pending_rewards.clear()
        super().clear_match_history()

    def effective_drink_coins(self, g: dict, mod_coins: int = 0) -> int:
        base = min(40, max(0, g["coins"] + mod_coins))
        return int(round(base * min(MAX_STACK_MULT, self.coin_mult)))

    def _nuke_damage(self, base_dmg: int) -> int:
        stack_bonus = min(2, self.nuke_stack_count) * 15
        mult = min(MAX_STACK_MULT, self.nuke_mult)
        return int(round((base_dmg + stack_bonus) * mult))

    def build_embed(self) -> discord.Embed:
        embed = super().build_embed()
        if self.is_dual:
            actor = self._current_actor()
            embed.description = (
                f"🎯 **Lượt:** {actor.mention} *(auto-skip {TURN_SKIP_SECONDS}s)*\n"
                f"🃏 **P1/P2:** `{len(self.p1_hand)}/{MAX_HAND_SIZE}` • `{len(self.p2_hand)}/{MAX_HAND_SIZE}`  |  "
                f"✖️ **x{self.nuke_mult:.1f}** (`{self.nuke_stack_count}/2`)\n"
                + (embed.description or "")
            )
        return embed

    def add_draw_button(self):
        actor_id = self.current_actor_id if self.is_dual else self.player.id
        cost = self.current_draw_cost(actor_id)
        hand = self.get_hand_for(actor_id)
        pending = self.get_pending_rewards_for(actor_id)
        drew = self.has_drew_this_turn_for(actor_id)
        btn_draw = discord.ui.Button(
            label=f"Rút ({cost} xu)" if not drew else "Đã rút",
            style=discord.ButtonStyle.blurple,
            emoji=get_coin_button_emoji(),
            disabled=(drew or len(hand) >= MAX_HAND_SIZE or bool(pending)),
            row=1,
        )
        btn_draw.callback = self.on_draw_card
        self.add_item(btn_draw)

    async def on_draw_card(self, interaction: discord.Interaction):
        actor_id = interaction.user.id
        hand = self.get_hand_for(actor_id)
        pending = self.get_pending_rewards_for(actor_id)
        if len(hand) >= MAX_HAND_SIZE or self.has_drew_this_turn_for(actor_id) or pending:
            await interaction.response.send_message("❌ Không thể rút thêm thẻ lượt này!", ephemeral=True)
            return

        cost = self.current_draw_cost(actor_id)
        ok, info_msg = self.pay_draw_cost(cost, actor_id=actor_id)
        if not ok:
            await interaction.response.send_message(f"❌ {info_msg}", ephemeral=True)
            return

        self.show_drink_gif = False
        self.increment_draws_made_for(actor_id)
        new_card = self.pick_reward_card_key()
        hand.append(new_card)
        self.set_drew_this_turn_for(actor_id, True)
        self.log = f"🃏 {interaction.user.display_name} rút **{self.get_card_info_any(new_card)['name']}** ({info_msg})."
        self.touch_activity()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    def update_components(self):
        actor_id = self.current_actor_id if self.is_dual else self.player.id
        pending = self.get_pending_rewards_for(actor_id)
        hand = self.get_hand_for(actor_id)

        self.clear_items()
        if pending:
            options = [
                discord.SelectOption(
                    label=f"Xóa: {self.get_card_info_any(k)['name']}"[:100],
                    value=str(idx),
                    description=sanitize_select_desc(self.get_card_info_any(k)["desc"]),
                )
                for idx, k in enumerate(hand)
            ]
            select_discard = discord.ui.Select(
                placeholder="♻️ Chọn 1 thẻ trên tay để đổi thẻ thưởng...", options=options, row=0
            )
            select_discard.callback = self.on_discard_for_reward
            self.add_item(select_discard)

            btn_skip = discord.ui.Button(
                label="Bỏ qua hết thẻ tặng", style=discord.ButtonStyle.secondary, emoji="⏭️", row=1
            )
            btn_skip.callback = self.on_skip_reward_card
            self.add_item(btn_skip)
            return

        if self.phase == "LOCK":
            btn_lock = discord.ui.Button(label="Lock In", style=discord.ButtonStyle.success, emoji="🔒", row=0)
            btn_lock.callback = self.on_lock
            self.add_item(btn_lock)

            btn_change = discord.ui.Button(
                label="Change", style=discord.ButtonStyle.secondary, emoji="🔄", disabled=self.reroll_used, row=0
            )
            btn_change.callback = self.on_change
            self.add_item(btn_change)
            self.add_draw_button()
            return

        if self.pending_glass_card is not None:
            _, card_key = self.pending_glass_card
            tag, emoji = ("Soi", "🔍") if card_key == "check" else ("Tăng", "🔥")
            for i in range(3):
                btn_target = discord.ui.Button(
                    label=f"{tag} Ly {i+1}", style=discord.ButtonStyle.success, emoji=emoji, custom_id=f"target_{i}", row=0
                )
                btn_target.callback = self.make_target_glass_callback(i)
                self.add_item(btn_target)
            btn_cancel = discord.ui.Button(label="Hủy", style=discord.ButtonStyle.secondary, row=1)
            btn_cancel.callback = self.on_cancel_target
            self.add_item(btn_cancel)
            return

        if hand:
            options = [
                discord.SelectOption(
                    label=f"{self.get_card_info_any(k)['name']} (Say ≥{self.get_card_info_any(k)['min_intox']})"[:100],
                    value=f"{idx}:{k}",
                    description=sanitize_select_desc(self.get_card_info_any(k)["desc"]),
                )
                for idx, k in enumerate(hand)
            ]
            select = discord.ui.Select(placeholder="🃏 Chọn thẻ bài (dùng nhiều lần/lượt để nuke)...", options=options, row=0)
            select.callback = self.on_use_card
            self.add_item(select)

        self.add_draw_button()
        for i in range(3):
            btn_glass = discord.ui.Button(
                label=f"Ly {i+1}",
                style=discord.ButtonStyle.primary,
                emoji=WINE_GLASS_PARTIAL_EMOJI,
                custom_id=f"pick_{i}",
                row=2,
            )
            btn_glass.callback = self.make_pick_callback(i)
            self.add_item(btn_glass)

    async def on_discard_for_reward(self, interaction: discord.Interaction):
        hand = self.get_hand_for(interaction.user.id)
        pending = self.get_pending_rewards_for(interaction.user.id)
        values = (interaction.data or {}).get("values") or []
        if values and pending:
            idx = int(values[0])
            if 0 <= idx < len(hand):
                removed = hand.pop(idx)
                incoming = pending.pop(0)
                hand.append(incoming)
                self.log = f"♻️ Xoá **{self.get_card_info_any(removed)['name']}**, nhận **{self.get_card_info_any(incoming)['name']}**."
        pending.clear()
        self._advance_dual_turn()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_skip_reward_card(self, interaction: discord.Interaction):
        pending = self.get_pending_rewards_for(interaction.user.id)
        cnt = len(pending)
        pending.clear()
        self.log = f"⏭️ Đã bỏ qua toàn bộ **{cnt}** thẻ tặng lượt này."
        self._advance_dual_turn()
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_use_card(self, interaction: discord.Interaction):
        values = (interaction.data or {}).get("values") or []
        if not values:
            await interaction.response.defer()
            return
        idx_str, card_key = values[0].split(":")
        card_idx = int(idx_str)
        hand = self.get_hand_for(interaction.user.id)
        if not (0 <= card_idx < len(hand)):
            await interaction.response.defer()
            return

        if card_key in DUAL_ONLY_CARDS and not (self.is_dual and self.partner):
            await interaction.response.send_message(
                "❌ Thẻ có hiệu ứng đồng đội chỉ sử dụng được khi vào **Lobby Dual**!", ephemeral=True
            )
            return

        info = self.get_card_info_any(card_key)
        if self.get_intox_for(interaction.user.id) < info["min_intox"]:
            await interaction.response.send_message(
                f"❌ Cần độ say ≥ {info['min_intox']} để dùng {info['name']}!", ephemeral=True
            )
            return

        if card_key in {"check", "surge"}:
            self.pending_glass_card = (card_idx, card_key)
            self.log = f"🎯 Chọn ly để dùng **{info['name']}**."
            self.update_components()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
            return

        hand.pop(card_idx)
        is_p2 = self.actor_is_p2(interaction.user.id)
        atk_lvl = (self.partner_profile if is_p2 and self.partner_profile else self.profile)["atk_lvl"]

        if card_key == "d_revive_ally" and self.is_dual and self.partner:
            if self.p2_lives <= 0:
                self.p2_lives = 1
                self.p2_intox = 0
                self.log = f"💖 Đã hồi sinh **{self.partner.display_name}** với `1` mạng!"
            elif self.p_lives <= 0:
                self.p_lives = 1
                self.p_intox = 0
                self.log = f"💖 Đã hồi sinh **{self.player.display_name}** với `1` mạng!"
            else:
                self.log = "💖 Đồng đội vẫn còn mạng — thẻ được giữ hiệu ứng an toàn."
        elif card_key == "d_ally_shield" and self.is_dual and self.partner:
            self.p2_max = min(PLAYER_MAX_CAP, self.p2_max + 35)
            self.log = f"🛡️ Ngưỡng chịu đựng của **{self.partner.display_name}** tăng lên **{self.p2_max}**."
        elif card_key == "d_ally_sober" and self.is_dual and self.partner:
            self.p2_intox = max(0, self.p2_intox - 35)
            self.log = f"🌿 Giảm **35** độ say cho **{self.partner.display_name}**."
        elif card_key == "d_ally_share_abv" and self.is_dual and self.partner:
            amt = int(self.p_intox * 0.30)
            self.p_intox = max(0, self.p_intox - amt)
            self.p2_intox = min(PLAYER_MAX_CAP, self.p2_intox + amt)
            self.log = f"🔗 Chuyển **{amt}** độ say sang **{self.partner.display_name}**."
        elif card_key == "d_ally_coin_link" and self.is_dual and self.partner:
            self.p2_coins += 120
            self.p_coins += 60
            self.log = f"🤝 **{self.partner.display_name}** +{coin_text(120)}, bạn +{coin_text(60)}."
        elif card_key == "d_ally_cleanse_stack" and self.is_dual and self.partner:
            self.glass_mods.clear()
            self.p2_intox = max(0, self.p2_intox - 20)
            self.log = f"✨ Xoá buff ly & giảm **20** say cho **{self.partner.display_name}**."
        elif card_key == "d_ally_haste" and self.is_dual and self.partner:
            self.set_drew_this_turn_for(self.partner.id, False)
            self.p2_coins += 50
            self.log = f"⚡ Hoàn lượt rút cho **{self.partner.display_name}** & +{coin_text(50)}."
        elif card_key == "d_nuke_stack":
            self.nuke_stack_count = min(2, self.nuke_stack_count + 1)
            dmg = self._nuke_damage(45 + atk_lvl * 5)
            self.add_b_intox(dmg)
            self.log = f"💣 Nuke cộng dồn (`{self.nuke_stack_count}/2`): Femme **+{dmg} ABV**!"
        elif card_key == "d_nuke_mult":
            self.nuke_mult = min(MAX_STACK_MULT, round(self.nuke_mult * 1.5, 2))
            self.log = f"✖️ Hệ số nuke lên **`x{self.nuke_mult:.1f}`**!"
        elif card_key == "d_nuke_overclock":
            dmg = self._nuke_damage(65)
            self.add_b_intox(dmg)
            self.add_p_intox(25, "p2" if is_p2 else "p1")
            self.log = f"☢️ Femme **+{dmg} ABV**, bạn **+25 ABV**!"
        elif card_key == "d_nuke_hellfire":
            dmg = self._nuke_damage(55)
            self.add_b_intox(dmg)
            self.glass_mods[0] = (self.glass_mods.get(0, (0, 0))[0] + 20, self.glass_mods.get(0, (0, 0))[1])
            self.log = f"🔥 Femme **+{dmg} ABV** & gắn `+20 ABV` vào Ly 1!"
        elif card_key == "d_nuke_shatter":
            dmg = self._nuke_damage(40)
            self.add_b_intox(dmg)
            self.glass_mods.clear()
            self.log = f"🔨 Femme **+{dmg} ABV** & xoá toàn bộ buff ly!"
        elif card_key == "d_nuke_vortex":
            dmg = self._nuke_damage(50)
            self.add_b_intox(dmg)
            self.add_b_intox(-25)
            self.log = f"🌀 Xoáy cồn: Femme biến động **+{dmg - 25} ABV**!"
        elif card_key == "d_nuke_eclipse":
            dmg = self._nuke_damage(80)
            self.add_b_intox(dmg)
            self.add_p_intox(35, "p2" if is_p2 else "p1")
            self.log = f"🌑 Femme **+{dmg} ABV**, bạn **+35 ABV**!"
        elif card_key == "d_nuke_cataclysm":
            dmg = self._nuke_damage(95)
            self.add_b_intox(dmg)
            self.add_coins_for(interaction.user.id, 150)
            self.log = f"☄️ Femme **+{dmg} ABV**, nhận **+{coin_text(150)}**!"
        elif card_key == "d_stack_amp":
            self.coin_mult = min(MAX_STACK_MULT, round(self.coin_mult * 1.5, 2))
            self.add_coins_for(interaction.user.id, 80)
            self.log = f"📈 Thưởng xu lên **`x{self.coin_mult:.1f}`** & +{coin_text(80)}!"
        elif card_key == "d_stack_focus":
            self.peeked_glasses = {0, 1, 2}
            top_idx = max(range(3), key=lambda i: self.glasses[i]["abv"])
            cur_abv, cur_c = self.glass_mods.get(top_idx, (0, 0))
            self.glass_mods[top_idx] = (cur_abv + 20, cur_c)
            self.log = f"🎯 Soi cả 3 ly & +20 ABV cho Ly {top_idx + 1}!"
        elif card_key == "d_stack_purify":
            self.add_p_intox(-40, "p2" if is_p2 else "p1")
            self.add_p_max(-15)
            self.log = "🧊 Giảm **40** say, ngưỡng -15."
        elif card_key == "d_stack_vault":
            self.add_coins_for(interaction.user.id, 200)
            self.add_p_intox(15, "p2" if is_p2 else "p1")
            self.log = f"🏦 Nhận **+{coin_text(200)}**, +15 ABV."
        elif card_key == "d_stack_surge_all":
            for i in range(3):
                a, c = self.glass_mods.get(i, (0, 0))
                self.glass_mods[i] = (a + 25, c + 40)
            self.log = f"🥂 Cả 3 ly nhận `+25 ABV` & **+{coin_text(40)}**!"

        self.touch_activity()
        if await self.check_game_over(interaction):
            return
        self.update_components()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    def make_pick_callback(self, player_choice: int):
        async def callback(interaction: discord.Interaction):
            remaining = [i for i in range(3) if i != player_choice]
            boss_choice = random.choice(remaining)
            p_drink, b_drink = self.glasses[player_choice], self.glasses[boss_choice]
            p_mod_abv, p_mod_coins = self.glass_mods.get(player_choice, (0, 0))
            b_mod_abv, _ = self.glass_mods.get(boss_choice, (0, 0))
            p_abv_gain = p_drink["abv"] + p_mod_abv
            coins_gain = self.effective_drink_coins(p_drink, p_mod_coins)
            b_abv_gain = b_drink["abv"] + b_mod_abv

            is_p2_actor = self.actor_is_p2(interaction.user.id)
            target_key = "p2" if is_p2_actor else "p1"
            self.add_p_intox(p_abv_gain, target_key)
            self.add_b_intox(b_abv_gain)
            if is_p2_actor:
                self.p2_coins += coins_gain
            else:
                self.p_coins += coins_gain

            femme_card_note = self.apply_femme_lethal_card()
            femme_card_line = f"\n{femme_card_note}" if femme_card_note else ""
            self.log = (
                f"**{interaction.user.display_name}** uống **Ly {player_choice+1}** "
                f"({p_drink['name']} `+{p_abv_gain} ABV`, **+{coin_text(coins_gain)}**) • "
                f"Femme **Ly {boss_choice+1}** ({b_drink['name']} `+{b_abv_gain} ABV`).\n"
                f"{femme_line('drink')}{femme_card_line}"
            )
            if await self.check_game_over(interaction):
                return

            self.show_drink_gif = True
            reward_txt = self.collect_reward_cards(actor_id=interaction.user.id)
            self.log = f"{self.log}\n🎁 Thưởng lượt: {reward_txt}"
            pending = self.get_pending_rewards_for(interaction.user.id)
            if not pending:
                self.advance_turn_after_skip()
            self.touch_activity()
            self.update_components()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)

        return callback

    def consume_life_if_needed(self) -> list[str]:
        notes: list[str] = []
        if self.p_intox >= self.p_max and self.p_lives > 0:
            self.p_lives -= 1
            self.p_intox = 0
            notes.append(
                f"💥 **{self.player.display_name}** chạm ngưỡng say và mất **1 mạng**! "
                f"Còn {self.format_lives(self.p_lives)} — độ say reset về `0`."
            )
        if self.is_dual and self.partner and self.p2_intox >= self.p2_max and self.p2_lives > 0:
            self.p2_lives -= 1
            self.p2_intox = 0
            notes.append(
                f"💥 **{self.partner.display_name}** chạm ngưỡng say và mất **1 mạng**! "
                f"Còn {self.format_lives(self.p2_lives)} — độ say reset về `0`."
            )
        return notes

    def apply_femme_lethal_card(self) -> str | None:
        if random.random() > 0.65:
            return None
        ckey = random.choice(FEMME_LETHAL_CARDS)
        cname = get_card_info(ckey, difficulty=self.difficulty)["name"]
        if ckey == "cool_off":
            self.add_b_intox(-22)
            return f"🃏 Femme dùng **{cname}**: tự giảm **22** độ say."
        if ckey == "mirror_reflux":
            self.p_intox, self.b_intox = min(PLAYER_MAX_CAP, self.b_intox), min(BOT_MAX_CAP, self.p_intox)
            return f"🃏 Femme dùng **{cname}**: đảo độ say!"
        dmg = 20
        self.add_p_intox(dmg, "p1")
        if self.is_dual:
            self.add_p_intox(dmg, "p2")
        return f"🃏 Femme dùng **{cname}**: ép **+{dmg} ABV**!"

    async def check_game_over(self, interaction: discord.Interaction) -> bool:
        life_notes = self.consume_life_if_needed()
        if life_notes:
            self.log = self.log + "\n" + "\n".join(life_notes)

        p_lost = (self.p_lives <= 0 and self.p2_lives <= 0) if self.is_dual else (self.p_lives <= 0)
        b_lost = self.b_intox >= self.b_max
        if not p_lost and not b_lost:
            return False

        self.clear_items()
        embed = self.build_embed()
        earned_xp = 25 + (self.p_intox // 5) + (self.b_intox // 5)
        outcome: str | None = None
        femme_lines = get_femme_action_lines()

        if p_lost and b_lost:
            embed.title = f"🤝 HÒA VÁN RƯỢU  •  {self.diff_cfg['label']}"
            embed.description = f"Cả hai cùng gục ngã ở **Lượt {self.turn}**!\n{DIVIDER}"
            embed.color = discord.Color.light_grey()
            embed.set_image(url=GIF_DRAW)
        elif b_lost:
            outcome = "win"
            self.p_coins = DESTRUCTION_WIN_COINS
            if self.is_dual:
                self.p2_coins = DESTRUCTION_WIN_COINS
            t1 = self.storage.grant_destruction_title(self.player.id)
            t2 = self.storage.grant_destruction_title(self.partner.id) if (self.is_dual and self.partner) else False
            earned_xp += 120
            title_line = (
                f"\n🏅 **Danh hiệu nhận được:** **{DESTRUCTION_TITLE_LABEL}**"
                + (" *(Mới mở khoá!)*" if (t1 or t2) else " *(Đã sở hữu)*")
            )
            embed.title = (
                f"🏆 CHIẾN THẮNG (+{coin_text(f'{DESTRUCTION_WIN_COINS:,}')}/người)  •  {self.diff_cfg['label']}"
            )
            embed.description = (
                "Femme đã thua cuộc, linh hồn của Femme đã bị khuất phục.\n"
                f"{random.choice(femme_lines['femme_lose'])}{title_line}\n{DIVIDER}"
            )
            embed.color = discord.Color.green()
            embed.set_image(url=GIF_WIN)
        else:
            outcome = "lose"
            self.p_coins = DESTRUCTION_LOSE_CONSOLATION_COINS
            if self.is_dual:
                self.p2_coins = DESTRUCTION_LOSE_CONSOLATION_COINS
            earned_xp += 20
            embed.title = (
                f"💀 GỤC NGÃ (+{coin_text(DESTRUCTION_LOSE_CONSOLATION_COINS)})  •  {self.diff_cfg['label']}"
            )
            embed.description = (
                f"{random.choice(femme_lines['destruction_mock'])}\n"
                f"🎁 **Quà an ủi:** **+{coin_text(DESTRUCTION_LOSE_CONSOLATION_COINS)}**\n{DIVIDER}"
            )
            embed.color = discord.Color.red()
            embed.set_image(url=GIF_LOSE)

        updated = self.storage.record_match(
            self.player.id, self.p_coins, earned_xp, outcome=outcome, game_mode="drunk"
        )
        if self.is_dual and self.partner:
            self.storage.record_match(
                self.partner.id, self.p2_coins, earned_xp, outcome=outcome, game_mode="drunk"
            )

        lvl_text = f"⬆️ **Lên thêm `+{updated['leveled_up']}` cấp!**\n" if updated["leveled_up"] > 0 else ""
        unlock_line = f"\n{format_bj_unlock_notice(updated['coins'])}" if updated.get("just_unlocked_bj") else ""
        embed.add_field(
            name="💾 Tổng Kết Ván Đấu",
            value=(
                f"{lvl_text}⭐ **Cấp độ:** **Lv.{updated['level']}** (`{updated['xp']}/{updated['xp_next']}` XP)\n"
                f"🎁 **Thưởng ván:** **+{coin_text(self.p_coins)}**  •  💳 **Ví hiện tại:** **{coin_text(updated['coins'])}**\n"
                f"✨ **Kinh nghiệm nhận:** **`+{earned_xp}`** XP{unlock_line}"
            ),
            inline=False,
        )
        await interaction.response.edit_message(embed=embed, view=self)
        self.mark_finished()
        return True


class DrunkDestructionLobbyView(DrunkDualLobbyView):
    def build_lobby_embed(self) -> discord.Embed:
        partner_txt = (
            f"{self.partner.mention} (**Lv.{self.partner_profile['level']}**)"
            if self.partner and self.partner_profile
            else "*Đang chờ người chơi thứ 2 bấm **Tham gia Dual**...*"
        )
        embed = discord.Embed(
            title="💥 CHẾ ĐỘ HUỶ DIỆT  •  CHỌN SOLO / DUAL",
            description=(
                f"Mỗi người: **`{DESTRUCTION_LIVES}` mạng**  •  "
                f"Ngưỡng Femme: **`{FEMME_DESTRUCTION_THRESHOLD:,}`**\n"
                f"Thắng: **+{coin_text(f'{DESTRUCTION_WIN_COINS:,}')}**/người + {DESTRUCTION_TITLE_LABEL}  •  "
                f"Thua: **+{coin_text(DESTRUCTION_LOSE_CONSOLATION_COINS)}**\n"
                f"{DIVIDER}\n"
                f"👑 **Chủ bàn:** {self.host.mention} (**Lv.{self.host_profile['level']}**)\n"
                f"🧑 **Đồng đội Dual:** {partner_txt}"
            ),
            color=discord.Color.red(),
        )
        embed.set_thumbnail(url=FEMME_GIF_IDLE)
        return embed

    async def on_play_solo(self, interaction: discord.Interaction):
        if self.cancelled:
            await interaction.response.send_message("Lobby này đã bị huỷ.", ephemeral=True)
            return
        if interaction.user.id != self.host.id:
            await interaction.response.send_message(
                "Chỉ chủ bàn mới có thể chuyển sang **Chơi Solo**!", ephemeral=True
            )
            return
        msg = interaction.message or self.message
        try:
            game_view = DrunkDestructionView(self.storage, self.host, self.host_profile)
            embed = game_view.build_embed()
        except Exception as e:
            print(f"[on_play_solo ERROR] {type(e).__name__}: {e}")
            await interaction.response.send_message(
                f"❌ Không thể mở ván Solo: `{type(e).__name__}: {e}`", ephemeral=True
            )
            return
        self.destroy_lobby()
        await interaction.response.edit_message(embed=embed, view=game_view)
        game_view.bind_message(msg or await interaction.original_response())

    async def on_start_match(self, interaction: discord.Interaction):
        if self.cancelled:
            await interaction.response.send_message("Lobby này đã bị huỷ.", ephemeral=True)
            return
        if interaction.user.id != self.host.id:
            await interaction.response.send_message(
                "Chỉ chủ bàn mới có thể bắt đầu ván!", ephemeral=True
            )
            return
        partner, partner_profile = self.partner, self.partner_profile
        msg = interaction.message or self.message
        try:
            game_view = DrunkDestructionView(
                self.storage,
                self.host,
                self.host_profile,
                partner=partner,
                partner_profile=partner_profile,
            )
            embed = game_view.build_embed()
        except Exception as e:
            print(f"[on_start_match ERROR] {type(e).__name__}: {e}")
            await interaction.response.send_message(
                f"❌ Không thể bắt đầu ván Dual: `{type(e).__name__}: {e}`", ephemeral=True
            )
            return
        self.destroy_lobby()
        await interaction.response.edit_message(embed=embed, view=game_view)
        game_view.bind_message(msg or await interaction.original_response())

    async def on_join_dual(self, interaction: discord.Interaction):
        if self.cancelled:
            await interaction.response.send_message("Lobby này đã bị huỷ.", ephemeral=True)
            return
        if interaction.user.id == self.host.id:
            await interaction.response.send_message(
                "Bạn đã là chủ bàn rồi! Có thể bấm **Bắt đầu ván** hoặc **Chơi Solo**.", ephemeral=True
            )
            return
        if self.partner is not None:
            await interaction.response.send_message("Bàn Dual đã đủ 2 người chơi!", ephemeral=True)
            return
        self.partner = interaction.user
        self.partner_profile = self.storage.get_player(
            interaction.user.id,
            interaction.user.display_name,
            get_user_avatar_url(interaction.user),
            username=interaction.user.name,
        )
        register_drunk_lobby(self)
        self.refresh_buttons()
        await interaction.response.edit_message(embed=self.build_lobby_embed(), view=self)