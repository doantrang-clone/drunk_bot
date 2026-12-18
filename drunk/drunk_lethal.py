import random
import discord
from .drunk_core import (
    DIVIDER,
    FEMME_LETHAL_CARDS,
    GIF_DRAW,
    GIF_LOSE,
    GIF_WIN,
    PLAYER_MAX_CAP,
    DrunkGameView,
    DrunkStorage,
    coin_text,
    format_bj_unlock_notice,
    get_card_info,
    get_coin_emoji,
    get_femme_action_lines,
)


class DrunkLethalView(DrunkGameView):
    def __init__(self, storage: DrunkStorage, player: discord.User, profile: dict):
        super().__init__(
            storage=storage,
            player=player,
            profile=profile,
            difficulty="lethal",
            partner=None,
            partner_profile=None,
        )

    def effective_drink_coins(self, g: dict, mod_coins: int = 0) -> int:
        return min(20, max(0, g["coins"] + mod_coins))

    def apply_femme_lethal_card(self) -> str | None:
        if random.random() > 0.65:
            return None

        candidates = list(FEMME_LETHAL_CARDS)
        if self.b_intox <= self.p_intox + 10:
            candidates = [c for c in candidates if c not in ("mirror_reflux", "equalizer")]
        if self.b_intox < 20:
            candidates = [c for c in candidates if c not in ("cool_off", "nightcap_calm", "sober_sip")]

        ckey = random.choice(candidates or ["double_force", "midnight_pour"])
        cname = get_card_info(ckey)["name"]

        if ckey == "cool_off":
            before = self.b_intox
            self.add_b_intox(-22)
            return f"🃏 Femme dùng **{cname}**: tự giảm **{before - self.b_intox}** độ say."
        if ckey == "soul_transfer":
            if self.b_intox >= 15:
                amt = max(10, int(self.b_intox * 0.25))
                self.add_b_intox(-amt)
                self.add_p_intox(amt, "p1")
                return f"🃏 Femme dùng **{cname}**: chuyển **{amt}** say của Femme sang bạn!"
            self.add_p_intox(16, "p1")
            return f"🃏 Femme dùng **{cname}**: ép **+16 ABV**!"
        if ckey == "sober_sip":
            before = self.b_intox
            self.add_b_intox(-15)
            return f"🃏 Femme dùng **{cname}**: giảm **{before - self.b_intox}** độ say cho Femme."
        if ckey == "mirror_reflux":
            old_p, old_b = self.p_intox, self.b_intox
            self.p_intox = min(PLAYER_MAX_CAP, old_b)
            self.b_intox = min(self.b_max_cap, old_p)
            return f"🃏 Femme dùng **{cname}**: đảo độ say (`{self.p_intox}` ↔ `{self.b_intox}`)!"
        if ckey == "equalizer":
            avg = (self.p_intox + self.b_intox) // 2
            self.p_intox = min(PLAYER_MAX_CAP, max(self.p_intox, avg))
            self.b_intox = min(self.b_max_cap, min(self.b_intox, avg))
            return f"🃏 Femme dùng **{cname}**: đưa độ say về quanh mức **{avg}**."
        if ckey == "nightcap_calm":
            before_b = self.b_intox
            self.add_b_intox(-18)
            self.add_p_intox(6, "p1")
            return f"🃏 Femme dùng **{cname}**: Femme giảm **{before_b - self.b_intox}** say, bạn **+6 ABV**!"

        dmg = {"double_force": 18, "midnight_pour": 20, "viper_sting": 15, "overdrive": 20}.get(ckey, 18)
        self.add_p_intox(dmg, "p1")
        return f"🃏 Femme dùng **{cname}**: ép **+{dmg} ABV**!"

    async def check_game_over(self, interaction: discord.Interaction) -> bool:
        p_lost = self.p_intox >= self.p_max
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
            embed.description = f"Cả hai cùng chạm ngưỡng say ở **Lượt {self.turn}**!\n{DIVIDER}"
            embed.color = discord.Color.light_grey()
            embed.set_image(url=GIF_DRAW)
        elif b_lost:
            outcome = "win"
            win_bonus = 100
            self.p_coins += win_bonus
            earned_xp += 45
            embed.title = f"🏆 CHIẾN THẮNG (+{coin_text(win_bonus)})  •  {self.diff_cfg['label']}"
            embed.description = (
                "Femme đã thua cuộc, linh hồn của Femme đã bị khuất phục.\n"
                f"{random.choice(femme_lines['femme_lose'])}\n{DIVIDER}"
            )
            embed.color = discord.Color.green()
            embed.set_image(url=GIF_WIN)
        else:
            outcome = "lose"
            lost_match_coins = self.p_coins
            self.p_coins = 0
            embed.title = f"💀 GỤC NGÃ  •  {self.diff_cfg['label']}"
            embed.description = (
                "Femme đã thắng, linh hồn của bạn đã thuộc về Femme\n"
                f"{random.choice(femme_lines['femme_win'])}\n"
                f"💸 **{self.diff_cfg['label']}:** Mất trắng {get_coin_emoji()} của ván này "
                f"(**{coin_text(lost_match_coins)}**).\n{DIVIDER}"
            )
            embed.color = discord.Color.red()
            embed.set_image(url=GIF_LOSE)

        updated = self.storage.record_match(
            self.player.id, self.p_coins, earned_xp, outcome=outcome, game_mode="drunk"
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