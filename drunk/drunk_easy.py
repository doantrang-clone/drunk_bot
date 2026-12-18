import random
import discord
from .drunk_core import (
    DIVIDER,
    GIF_DRAW,
    GIF_LOSE,
    GIF_WIN,
    DrunkGameView,
    DrunkStorage,
    coin_text,
    format_bj_unlock_notice,
    get_femme_action_lines,
)


class DrunkEasyView(DrunkGameView):
    def __init__(self, storage: DrunkStorage, player: discord.User, profile: dict):
        super().__init__(
            storage=storage,
            player=player,
            profile=profile,
            difficulty="easy",
            partner=None,
            partner_profile=None,
        )

    def effective_drink_coins(self, g: dict, mod_coins: int = 0) -> int:
        return min(5, max(0, g["coins"] + mod_coins))

    def apply_femme_lethal_card(self) -> str | None:
        return None

    def consume_life_if_needed(self) -> list[str]:
        return []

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
            win_bonus = 25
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
            embed.title = f"💀 GỤC NGÃ  •  {self.diff_cfg['label']}"
            embed.description = (
                "Femme đã thắng, linh hồn của bạn đã thuộc về Femme\n"
                f"{random.choice(femme_lines['femme_win'])}\n{DIVIDER}"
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