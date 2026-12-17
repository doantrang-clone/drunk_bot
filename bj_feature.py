import random
import discord
from discord.ext import commands

from core_db import COIN_EMOJI, ensure_player, get_conn, get_player_row, init_db

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUITS = ["♠", "♥", "♦", "♣"]


def _draw_card() -> tuple[str, str]:
    return random.choice(RANKS), random.choice(SUITS)


def _hand_value(cards: list[tuple[str, str]]) -> int:
    total = 0
    aces = 0
    for r, _ in cards:
        if r == "A":
            aces += 1
            total += 11
        elif r in ("K", "Q", "J"):
            total += 10
        else:
            total += int(r)
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


def _fmt_hand(cards: list[tuple[str, str]], hide_second: bool = False) -> str:
    if hide_second and len(cards) >= 2:
        return f"`[{cards[0][0]}{cards[0][1]}]` `[??]`"
    return " ".join(f"`[{r}{s}]`" for r, s in cards)


class BlackjackView(discord.ui.View):
    def __init__(self, player: discord.User, bet: int):
        super().__init__(timeout=120)
        self.player = player
        self.bet = bet
        self.player_cards = [_draw_card(), _draw_card()]
        self.dealer_cards = [_draw_card(), _draw_card()]
        self.done = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.player.id:
            await interaction.response.send_message("Ván Xì Dách này thuộc về người khác.", ephemeral=True)
            return False
        return True

    def make_embed(self, status_text: str, reveal_dealer: bool = False) -> discord.Embed:
        p_val = _hand_value(self.player_cards)
        d_val = _hand_value(self.dealer_cards) if reveal_dealer else "?"
        embed = discord.Embed(
            title="🃏 QUẦY XÌ DÁCH CỦA FEMME",
            description=f"Người chơi: **{self.player.display_name}** • Cược: **`{self.bet:,}`** {COIN_EMOJI}\n\n{status_text}",
            color=discord.Color.dark_green(),
        )
        embed.add_field(name=f"Bài Femme ({d_val})", value=_fmt_hand(self.dealer_cards, hide_second=not reveal_dealer), inline=False)
        embed.add_field(name=f"Bài Của Bạn ({p_val})", value=_fmt_hand(self.player_cards, hide_second=False), inline=False)
        return embed

    def _finish_game(self, outcome: str):
        self.done = True
        self.stop()
        with get_conn() as conn:
            if outcome == "win":
                conn.execute(
                    "UPDATE players SET coins = coins + ?, wins = wins + 1, win_streak = win_streak + 1, max_win_streak = MAX(max_win_streak, win_streak + 1), xp = xp + 25 WHERE user_id = ?",
                    (self.bet * 2, self.player.id),
                )
            elif outcome == "tie":
                conn.execute("UPDATE players SET coins = coins + ? WHERE user_id = ?", (self.bet, self.player.id))
            else:
                conn.execute("UPDATE players SET win_streak = 0 WHERE user_id = ?", (self.player.id,))
            conn.commit()

    @discord.ui.button(label="Rút thêm", style=discord.ButtonStyle.primary, emoji="➕")
    async def btn_hit(self, interaction: discord.Interaction, _: discord.ui.Button):
        if self.done:
            return
        self.player_cards.append(_draw_card())
        val = _hand_value(self.player_cards)
        if val > 21:
            self._finish_game("lose")
            await interaction.response.edit_message(
                embed=self.make_embed(f"Quắc (`{val} > 21`)! Mất **`{self.bet:,}`** {COIN_EMOJI}.", reveal_dealer=True),
                view=None,
            )
            return
        await interaction.response.edit_message(embed=self.make_embed("Bạn vừa rút thêm bài. Rút tiếp hay Dằn?"), view=self)

    @discord.ui.button(label="Dằn bài", style=discord.ButtonStyle.success, emoji="✋")
    async def btn_stand(self, interaction: discord.Interaction, _: discord.ui.Button):
        if self.done:
            return
        while _hand_value(self.dealer_cards) < 17:
            self.dealer_cards.append(_draw_card())
        p_val = _hand_value(self.player_cards)
        d_val = _hand_value(self.dealer_cards)

        if d_val > 21 or p_val > d_val:
            self._finish_game("win")
            msg = f"🏆 Bạn thắng! Nhận **`{self.bet * 2:,}`** {COIN_EMOJI}."
        elif p_val == d_val:
            self._finish_game("tie")
            msg = f"🤝 Hoà bài! Hoàn lại **`{self.bet:,}`** {COIN_EMOJI}."
        else:
            self._finish_game("lose")
            msg = f"🍸 Femme thắng (`{d_val}` vs `{p_val}`). Mất **`{self.bet:,}`** {COIN_EMOJI}."

        await interaction.response.edit_message(embed=self.make_embed(msg, reveal_dealer=True), view=None)


class BlackjackCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    @discord.app_commands.command(name="bj", description="Chơi Xì Dách cược Xu cùng Femme")
    @discord.app_commands.describe(bet="Số xu muốn đặt cược (mặc định 100)")
    async def bj_cmd(self, interaction: discord.Interaction, bet: int = 100):
        ensure_player(interaction.user.id, interaction.user.name, interaction.user.display_name)
        if bet < 10:
            await interaction.response.send_message("Mức cược tối thiểu là **`10`** xu.", ephemeral=True)
            return
        p = get_player_row(interaction.user.id)
        if int(p["coins"]) < bet:
            await interaction.response.send_message(f"Bạn không đủ xu (hiện có **`{int(p['coins']):,}`** {COIN_EMOJI}).", ephemeral=True)
            return

        with get_conn() as conn:
            conn.execute("UPDATE players SET coins = coins - ? WHERE user_id = ?", (bet, interaction.user.id))
            conn.commit()

        view = BlackjackView(interaction.user, bet)
        await interaction.response.send_message(embed=view.make_embed("Chọn **Rút thêm** hoặc **Dằn bài**."), view=view)


async def setup(bot: commands.Bot):
    await bot.add_cog(BlackjackCog(bot))