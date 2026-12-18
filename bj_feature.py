import random
import discord
from discord.ext import commands

from core_db import COIN_EMOJI, ensure_player, get_conn, get_player_row, init_db

RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
SUITS = ["♠", "♥", "♦", "♣"]
DIVIDER = "────────────────"

FEMME_BJ_GIF = "https://media.tenor.com/bDgHy1jjuQUAAAAM/femme-soule-soule.gif"
FEMME_BJ_WIN_GIF = "https://media.tenor.com/m0JrsJ4ZQXIAAAAM/pukey-goddess-shot-trick-femme-soule.gif"
FEMME_BJ_LOSE_GIF = "https://media1.tenor.com/m/UHFBqXX3X1oAAAAd/femme-soule-femme-soule-wtf.gif"

FEMME_LINES = {
    "open": [
        "🃏 *Femme xáo bộ bài bằng một tay:* Đặt cược xong chưa, Darling? Đừng để Femme lấy sạch ví nhé.",
        "🍷 *Femme nghiêng ly:* 21 điểm hay bốc hơi — chọn đi, Darling.",
    ],
    "hit": [
        "✨ *Femme đẩy thêm một lá:* Can đảm đấy, Darling... xem có chạm mốc 21 không.",
        "🔮 *Femme mỉm cười:* Thêm một lá nữa à? Tim đập nhanh chưa, Darling?",
    ],
    "stand": [
        "🕯️ *Femme lật bài chậm rãi:* Đến lượt Femme giữ nhịp bàn rồi, Darling.",
        "🍸 *Femme gõ nhẹ mặt bàn:* Xem ai lì đòn hơn nào, Darling.",
    ],
    "win": [
        "💫 *Femme khẽ cúi đầu:* Hôm nay Darling đỏ thật đấy... cầm lấy phần thưởng đi.",
        "🍷 *Femme cười nhẹ:* Tạm nhường ván này cho Darling vậy.",
    ],
    "lose": [
        "😈 *Femme nhếch môi:* Quá tay rồi phải không, Darling? Quầy của Femme luôn mở.",
        "🔮 *Femme xoay ly:* Cảm ơn món quà hào phóng nhé, Darling.",
    ],
    "tie": [
        "🤝 *Femme bật cười:* Ngang tài ngang sức thật đấy, Darling. Làm lại ván nữa nhé?",
    ],
}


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


def _hand_tag(cards: list[tuple[str, str]], reveal: bool = True) -> str:
    if not reveal:
        return "Đang úp"
    val = _hand_value(cards)
    if val > 21:
        return f"💥 Quắc ({val})"
    if len(cards) == 2 and val == 21:
        return "👑 Blackjack (21)"
    if len(cards) >= 5:
        return f"🌟 Ngũ Linh ({val})"
    if val == 21:
        return "🔥 21"
    return f"`{val}`"


def _fmt_hand(cards: list[tuple[str, str]], hide_second: bool = False) -> str:
    if hide_second and len(cards) >= 2:
        r0, s0 = cards[0]
        badge0 = "🟥" if s0 in ("♥", "♦") else "⬛"
        return f"{badge0} `[{r0}{s0}]`  ⬛ `[??]`"
    parts = []
    for r, s in cards:
        badge = "🟥" if s in ("♥", "♦") else "⬛"
        parts.append(f"{badge} `[{r}{s}]`")
    return "  ".join(parts)


def _score_bar(val: int, cap: int = 21) -> str:
    safe = max(0, min(cap, val))
    filled = int(round((safe / cap) * 7))
    return f"`[{'▓' * filled}{'░' * (7 - filled)}]`"


class BlackjackView(discord.ui.View):
    def __init__(self, player: discord.User, bet: int, wallet_coins: int, streak: int = 0):
        super().__init__(timeout=120)
        self.player = player
        self.bet = bet
        self.wallet_coins = wallet_coins
        self.streak = streak
        self.doubled = False
        self.player_cards = [_draw_card(), _draw_card()]
        self.dealer_cards = [_draw_card(), _draw_card()]
        self.done = False
        self.message: discord.Message | None = None
        self._sync_buttons()

    def _sync_buttons(self):
        can_double = (
            (not self.done)
            and (not self.doubled)
            and len(self.player_cards) == 2
            and self.wallet_coins >= self.bet
        )
        for item in self.children:
            if isinstance(item, discord.ui.Button) and item.custom_id == "bj_double":
                item.disabled = not can_double

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.player.id:
            await interaction.response.send_message(
                "Ván Xì Dách này thuộc về người khác.", ephemeral=True
            )
            return False
        return True

    def make_embed(
        self,
        status_text: str,
        reveal_dealer: bool = False,
        mood: str = "open",
        color: discord.Color | None = None,
    ) -> discord.Embed:
        p_val = _hand_value(self.player_cards)
        d_val = _hand_value(self.dealer_cards) if reveal_dealer else None
        quote = random.choice(FEMME_LINES.get(mood, FEMME_LINES["open"]))

        embed_color = color or (
            discord.Color.gold() if reveal_dealer else discord.Color.dark_green()
        )
        double_tag = " • ⚡ **x2**" if self.doubled else ""
        streak_tag = f" • 🔥 Chuỗi `{self.streak}`" if self.streak > 0 else ""

        embed = discord.Embed(
            title="🃏 QUẦY XÌ DÁCH CỦA FEMME",
            description=(
                f"🧑 **{self.player.display_name}** • Cược: **`{self.bet:,}`** {COIN_EMOJI}"
                f"{double_tag}{streak_tag}\n"
                f"{quote}\n{DIVIDER}\n"
                f"📣 {status_text}"
            ),
            color=embed_color,
        )

        d_bar = _score_bar(d_val or 0) if reveal_dealer else "`[░░░░░░░]`"
        d_header = f"😈 Femme • {_hand_tag(self.dealer_cards, reveal=reveal_dealer)}"
        embed.add_field(
            name=d_header,
            value=f"{_fmt_hand(self.dealer_cards, hide_second=not reveal_dealer)}\n{d_bar}",
            inline=False,
        )

        p_header = f"🧑 Bài Của Bạn • {_hand_tag(self.player_cards, reveal=True)}"
        embed.add_field(
            name=p_header,
            value=f"{_fmt_hand(self.player_cards, hide_second=False)}\n{_score_bar(p_val)}",
            inline=False,
        )

        # mood="win" nghĩa là người chơi thắng (Femme thua); mood="lose" nghĩa là Femme thắng
        gif = FEMME_BJ_GIF
        if mood == "win":
            gif = FEMME_BJ_LOSE_GIF
        elif mood == "lose":
            gif = FEMME_BJ_WIN_GIF
        embed.set_thumbnail(url=gif)
        embed.set_footer(text="Pandemonium Lounge • Mục tiêu 21 điểm • Femme rút tới 17")
        return embed

    def _finish_game(self, outcome: str) -> int:
        self.done = True
        self.stop()
        payout = 0
        with get_conn() as conn:
            if outcome == "win":
                payout = self.bet * 2
                conn.execute(
                    """
                    UPDATE players
                    SET coins = coins + ?, wins = wins + 1, win_streak = win_streak + 1,
                        max_win_streak = MAX(max_win_streak, win_streak + 1), xp = xp + 25
                    WHERE user_id = ?
                    """,
                    (payout, self.player.id),
                )
            elif outcome == "tie":
                payout = self.bet
                conn.execute(
                    "UPDATE players SET coins = coins + ? WHERE user_id = ?",
                    (payout, self.player.id),
                )
            else:
                conn.execute(
                    "UPDATE players SET win_streak = 0 WHERE user_id = ?",
                    (self.player.id,),
                )
            conn.commit()
        row = get_player_row(self.player.id)
        if row:
            self.wallet_coins = int(row["coins"])
            self.streak = int(row["win_streak"])
        return payout

    async def on_timeout(self) -> None:
        if self.done or self.message is None:
            return
        self.done = True
        try:
            await self.message.edit(
                embed=self.make_embed(
                    f"⏱️ Hết thời gian chờ — ván tự huỷ, cược **`{self.bet:,}`** {COIN_EMOJI} đã khoá.",
                    reveal_dealer=True,
                    mood="lose",
                    color=discord.Color.dark_grey(),
                ),
                view=None,
            )
        except discord.HTTPException:
            pass

    @discord.ui.button(label="Rút thêm", style=discord.ButtonStyle.primary, emoji="➕", custom_id="bj_hit", row=0)
    async def btn_hit(self, interaction: discord.Interaction, _: discord.ui.Button):
        if self.done:
            return
        self.player_cards.append(_draw_card())
        val = _hand_value(self.player_cards)
        if val > 21:
            self._finish_game("lose")
            await interaction.response.edit_message(
                embed=self.make_embed(
                    f"💥 **Quắc (`{val} > 21`)!** Mất **`{self.bet:,}`** {COIN_EMOJI} • Ví: **`{self.wallet_coins:,}`** {COIN_EMOJI}.",
                    reveal_dealer=True,
                    mood="lose",
                    color=discord.Color.red(),
                ),
                view=None,
            )
            return
        self._sync_buttons()
        await interaction.response.edit_message(
            embed=self.make_embed("Bạn vừa rút thêm bài. Rút tiếp hay Dằn?", mood="hit"),
            view=self,
        )

    @discord.ui.button(label="Dằn bài", style=discord.ButtonStyle.success, emoji="✋", custom_id="bj_stand", row=0)
    async def btn_stand(self, interaction: discord.Interaction, _: discord.ui.Button):
        if self.done:
            return
        await self._resolve_dealer(interaction)

    @discord.ui.button(label="Gấp đôi", style=discord.ButtonStyle.danger, emoji="⚡", custom_id="bj_double", row=0)
    async def btn_double(self, interaction: discord.Interaction, _: discord.ui.Button):
        if self.done or self.doubled or len(self.player_cards) != 2:
            return
        row = get_player_row(self.player.id)
        if not row or int(row["coins"]) < self.bet:
            await interaction.response.send_message(
                f"❌ Không đủ xu để gấp đôi (cần **`{self.bet:,}`** {COIN_EMOJI}).",
                ephemeral=True,
            )
            return
        with get_conn() as conn:
            conn.execute(
                "UPDATE players SET coins = coins - ? WHERE user_id = ?",
                (self.bet, self.player.id),
            )
            conn.commit()
        self.bet *= 2
        self.doubled = True
        self.player_cards.append(_draw_card())
        val = _hand_value(self.player_cards)
        if val > 21:
            self._finish_game("lose")
            await interaction.response.edit_message(
                embed=self.make_embed(
                    f"💥 **Gấp đôi nhưng Quắc (`{val} > 21`)!** Mất **`{self.bet:,}`** {COIN_EMOJI} • Ví: **`{self.wallet_coins:,}`** {COIN_EMOJI}.",
                    reveal_dealer=True,
                    mood="lose",
                    color=discord.Color.red(),
                ),
                view=None,
            )
            return
        await self._resolve_dealer(interaction)

    async def _resolve_dealer(self, interaction: discord.Interaction):
        while _hand_value(self.dealer_cards) < 17:
            self.dealer_cards.append(_draw_card())
        p_val = _hand_value(self.player_cards)
        d_val = _hand_value(self.dealer_cards)

        if d_val > 21 or p_val > d_val:
            payout = self._finish_game("win")
            msg = (
                f"🏆 **Bạn thắng!** Nhận **`+{payout:,}`** {COIN_EMOJI} "
                f"• Ví: **`{self.wallet_coins:,}`** {COIN_EMOJI}."
            )
            mood, color = "win", discord.Color.green()
        elif p_val == d_val:
            payout = self._finish_game("tie")
            msg = (
                f"🤝 **Hoà bài!** Hoàn **`{payout:,}`** {COIN_EMOJI} "
                f"• Ví: **`{self.wallet_coins:,}`** {COIN_EMOJI}."
            )
            mood, color = "tie", discord.Color.light_grey()
        else:
            self._finish_game("lose")
            msg = (
                f"🍸 **Femme thắng** (`{d_val}` vs `{p_val}`). Mất **`{self.bet:,}`** {COIN_EMOJI} "
                f"• Ví: **`{self.wallet_coins:,}`** {COIN_EMOJI}."
            )
            mood, color = "lose", discord.Color.red()

        await interaction.response.edit_message(
            embed=self.make_embed(msg, reveal_dealer=True, mood=mood, color=color),
            view=None,
        )


class BlackjackCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    @discord.app_commands.command(name="bj", description="Chơi Xì Dách cược Xu cùng Femme")
    @discord.app_commands.describe(bet="Số xu muốn đặt cược (mặc định 100)")
    async def bj_cmd(self, interaction: discord.Interaction, bet: int = 100):
        ensure_player(interaction.user.id, interaction.user.name, interaction.user.display_name)
        if bet < 10:
            await interaction.response.send_message(
                "Mức cược tối thiểu là **`10`** xu.", ephemeral=True
            )
            return
        p = get_player_row(interaction.user.id)
        coins = int(p["coins"])
        if coins < bet:
            await interaction.response.send_message(
                f"Bạn không đủ xu (hiện có **`{coins:,}`** {COIN_EMOJI}).", ephemeral=True
            )
            return

        with get_conn() as conn:
            conn.execute(
                "UPDATE players SET coins = coins - ? WHERE user_id = ?",
                (bet, interaction.user.id),
            )
            conn.commit()

        streak = int(p["win_streak"]) if "win_streak" in p.keys() else 0
        view = BlackjackView(interaction.user, bet, wallet_coins=coins - bet, streak=streak)
        await interaction.response.send_message(
            embed=view.make_embed("Chọn **Rút thêm**, **Dằn bài**, hoặc **Gấp đôi**."),
            view=view,
        )
        view.message = await interaction.original_response()


async def setup(bot: commands.Bot):
    await bot.add_cog(BlackjackCog(bot))