from datetime import datetime, timezone
import math
import sqlite3
import discord
from discord.ext import commands

from core_db import (
    BILL_EMOJI,
    COIN_EMOJI,
    EXCHANGE_RATE,
    ensure_player,
    get_conn,
    get_player_row,
    init_db,
)

DIVIDER = "────────────────────────"
XP_BAR_WIDTH = 12
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
RANK_PAGE_SIZE = 5

DECO_LABELS: dict[str, tuple[str, str]] = {
    "title_alcohol_demon": ("👹", "Quỷ Cồn"),
}

RANK_CATEGORIES = {
    "wealth": {
        "label": "Gia Tài",
        "emoji": "💰",
        "title": "💰 BẢNG XẾP HẠNG GIA TÀI",
        "subtitle": "Xếp hạng theo tổng Đô ($) và Xu tích luỹ",
        "order_by": "dollars DESC, coins DESC, wins DESC",
        "color": discord.Color.gold(),
    },
    "wins": {
        "label": "Số Lần Thắng",
        "emoji": "⚔️",
        "title": "⚔️ BẢNG XẾP HẠNG SỐ LẦN THẮNG",
        "subtitle": "Xếp hạng theo tổng số ván chiến thắng",
        "order_by": "wins DESC, coins DESC",
        "color": discord.Color.from_rgb(220, 53, 69),
    },
    "streak": {
        "label": "Chuỗi Thắng",
        "emoji": "🔥",
        "title": "🔥 BẢNG XẾP HẠNG CHUỖI THẮNG",
        "subtitle": "Xếp hạng theo kỷ lục chuỗi thắng cao nhất",
        "order_by": "max_win_streak DESC, win_streak DESC, wins DESC",
        "color": discord.Color.orange(),
    },
}


def _xp_needed(level: int) -> int:
    return max(1, int(level or 1)) * 100


def _make_xp_bar(current_xp: int, needed_xp: int, width: int = XP_BAR_WIDTH) -> str:
    safe_need = max(1, int(needed_xp))
    safe_cur = max(0, min(safe_need, int(current_xp)))
    filled = max(0, min(width, int(round((safe_cur / safe_need) * width))))
    return f"`[{'▓' * filled}{'░' * (width - filled)}]`"


def _format_deco_key(deco_key: str) -> str:
    if deco_key in DECO_LABELS:
        icon, label = DECO_LABELS[deco_key]
        return f"{icon} **{label}**"
    clean = deco_key.replace("title_", "").replace("deco_", "").replace("_", " ").strip()
    return f"✨ **{clean.title() if clean else deco_key}**"


def _fetch_single_equipped_decoration(conn: sqlite3.Connection, user_id: int) -> str | None:
    try:
        table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='decorations'"
        ).fetchone()
        if not table_exists:
            return None
        row = conn.execute(
            "SELECT deco_key FROM decorations WHERE user_id = ? AND equipped = 1 ORDER BY deco_key ASC LIMIT 1",
            (user_id,),
        ).fetchone()
        if not row:
            return None
        key = row["deco_key"] if not isinstance(row, tuple) else row[0]
        return _format_deco_key(str(key)) if key else None
    except sqlite3.Error:
        return None


def _resolve_avatar_url(target: discord.abc.User, player_row: dict) -> str:
    db_avatar = str(player_row.get("avatar_url") or "").strip()
    if db_avatar.startswith(("http://", "https://")):
        return db_avatar
    return target.display_avatar.url


def _rank_prefix(idx: int) -> str:
    return MEDALS.get(idx, f"**#{idx}**")


def _row_name(r: dict) -> str:
    return (
        str(r.get("display_name") or "").strip()
        or str(r.get("username") or "").strip()
        or f"User {r.get('user_id')}"
    )


def _fetch_all_ranked(conn: sqlite3.Connection, category_key: str) -> list[dict]:
    cfg = RANK_CATEGORIES[category_key]
    cols = {
        row[1] if isinstance(row, tuple) else row["name"]
        for row in conn.execute("PRAGMA table_info(players)").fetchall()
    }
    has_streak = "win_streak" in cols
    has_max_streak = "max_win_streak" in cols
    has_avatar = "avatar_url" in cols

    select_cols = ["user_id", "display_name", "username", "coins", "dollars", "wins"]
    select_cols.append("win_streak" if has_streak else "0 AS win_streak")
    select_cols.append("max_win_streak" if has_max_streak else "0 AS max_win_streak")
    select_cols.append("avatar_url" if has_avatar else "'' AS avatar_url")

    safe_order = cfg["order_by"]
    if (not has_streak or not has_max_streak) and "streak" in safe_order:
        safe_order = "wins DESC, coins DESC"

    rows = conn.execute(
        f"SELECT {', '.join(select_cols)} FROM players ORDER BY {safe_order}"
    ).fetchall()
    return [dict(r) for r in rows]


class RankLeaderboardView(discord.ui.View):
    def __init__(self, bot: commands.Bot, author_id: int, initial_category: str = "wealth"):
        super().__init__(timeout=180)
        self.bot = bot
        self.author_id = author_id
        self.category = initial_category if initial_category in RANK_CATEGORIES else "wealth"
        self.page = 1
        self.avatar_cache: dict[int, str] = {}
        self.rows: list[dict] = []
        self.reload_data()
        self.sync_buttons()

    def reload_data(self):
        with get_conn() as conn:
            self.rows = _fetch_all_ranked(conn, self.category)
        total_pages = self.total_pages
        if self.page > total_pages:
            self.page = total_pages
        if self.page < 1:
            self.page = 1

    @property
    def total_pages(self) -> int:
        return max(1, math.ceil(len(self.rows) / RANK_PAGE_SIZE))

    async def resolve_top3_avatars(self):
        """Đảm bảo Top 1, 2, 3 luôn có URL avatar hợp lệ."""
        for r in self.rows[:3]:
            uid = int(r.get("user_id") or 0)
            if not uid or uid in self.avatar_cache:
                continue
            db_url = str(r.get("avatar_url") or "").strip()
            if db_url.startswith(("http://", "https://")):
                self.avatar_cache[uid] = db_url
                continue
            user = self.bot.get_user(uid)
            if user is None:
                try:
                    user = await self.bot.fetch_user(uid)
                except discord.HTTPException:
                    user = None
            if user is not None:
                url = user.display_avatar.url
                self.avatar_cache[uid] = url
                try:
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE players SET avatar_url = ? WHERE user_id = ?",
                            (url, uid),
                        )
                        conn.commit()
                except sqlite3.Error:
                    pass

    def _format_entry(self, rank_idx: int, r: dict) -> str:
        prefix = _rank_prefix(rank_idx)
        name = _row_name(r)
        if self.category == "wealth":
            dollars = int(r.get("dollars") or 0)
            coins = int(r.get("coins") or 0)
            return (
                f"{prefix} **{name}**\n"
                f"  └ **`{dollars:,}`** {BILL_EMOJI}  •  **`{coins:,}`** {COIN_EMOJI}"
            )
        if self.category == "wins":
            wins = int(r.get("wins") or 0)
            coins = int(r.get("coins") or 0)
            return (
                f"{prefix} **{name}**\n"
                f"  └ **`{wins:,}`** ván thắng  •  **`{coins:,}`** {COIN_EMOJI}"
            )
        max_s = int(r.get("max_win_streak") or 0)
        cur_s = int(r.get("win_streak") or 0)
        return (
            f"{prefix} **{name}**\n"
            f"  └ Kỷ lục: **`{max_s:,}`** chuỗi  •  Hiện tại: **`{cur_s:,}`**"
        )

    def _format_metric_short(self, r: dict) -> str:
        if self.category == "wealth":
            return f"**`{int(r.get('dollars') or 0):,}`** {BILL_EMOJI} • **`{int(r.get('coins') or 0):,}`** {COIN_EMOJI}"
        if self.category == "wins":
            return f"**`{int(r.get('wins') or 0):,}`** ván thắng"
        return f"Kỷ lục **`{int(r.get('max_win_streak') or 0):,}`** • Hiện tại **`{int(r.get('win_streak') or 0):,}`**"

    def build_embeds(self) -> list[discord.Embed]:
        cfg = RANK_CATEGORIES[self.category]
        total = len(self.rows)
        total_pages = self.total_pages
        start_idx = (self.page - 1) * RANK_PAGE_SIZE
        page_slice = self.rows[start_idx : start_idx + RANK_PAGE_SIZE]

        if page_slice:
            lines = [
                self._format_entry(start_idx + offset + 1, row)
                for offset, row in enumerate(page_slice)
            ]
            body = "\n\n".join(lines)
        else:
            body = "*Chưa có dữ liệu người chơi nào.*"

        main_embed = discord.Embed(
            title=cfg["title"],
            description=f"*{cfg['subtitle']}*\n{DIVIDER}\n\n{body}",
            color=cfg["color"],
        )

        # Gắn avatar Top 1 vào thumbnail của embed chính
        if self.rows:
            top1_uid = int(self.rows[0].get("user_id") or 0)
            top1_avatar = self.avatar_cache.get(top1_uid)
            if top1_avatar:
                main_embed.set_thumbnail(url=top1_avatar)

        your_rank_txt = ""
        for idx, r in enumerate(self.rows, start=1):
            if int(r.get("user_id") or 0) == self.author_id:
                your_rank_txt = f" • Hạng của bạn: #{idx}"
                break

        main_embed.set_footer(
            text=f"Trang {self.page}/{total_pages} • Tổng {total} người chơi{your_rank_txt}"
        )

        embeds = [main_embed]

        # Ở trang 1, hiển thị thêm thẻ avatar nổi bật cho Top 2 và Top 3
        if self.page == 1 and len(self.rows) >= 2:
            podium_colors = {
                2: discord.Color.light_grey(),
                3: discord.Color.from_rgb(205, 127, 50),
            }
            for rank_pos in (2, 3):
                if len(self.rows) < rank_pos:
                    break
                r = self.rows[rank_pos - 1]
                uid = int(r.get("user_id") or 0)
                av_url = self.avatar_cache.get(uid)
                card = discord.Embed(
                    title=f"{MEDALS[rank_pos]} Hạng {rank_pos} — {_row_name(r)}",
                    description=self._format_metric_short(r),
                    color=podium_colors[rank_pos],
                )
                if av_url:
                    card.set_thumbnail(url=av_url)
                embeds.append(card)

        return embeds

    def sync_buttons(self):
        self.clear_items()

        # Hàng 0: 3 nút danh mục
        for cat_key, cfg in RANK_CATEGORIES.items():
            is_active = cat_key == self.category
            btn = discord.ui.Button(
                label=cfg["label"],
                emoji=cfg["emoji"],
                style=discord.ButtonStyle.primary if is_active else discord.ButtonStyle.secondary,
                disabled=is_active,
                row=0,
            )
            btn.callback = self._make_category_callback(cat_key)
            self.add_item(btn)

        # Hàng 1: Phân trang (5 người / trang)
        total_pages = self.total_pages

        btn_prev = discord.ui.Button(
            label="Trang trước",
            emoji="◀️",
            style=discord.ButtonStyle.secondary,
            disabled=(self.page <= 1),
            row=1,
        )
        btn_prev.callback = self._on_prev_page
        self.add_item(btn_prev)

        btn_indicator = discord.ui.Button(
            label=f"Trang {self.page}/{total_pages}",
            style=discord.ButtonStyle.secondary,
            disabled=True,
            row=1,
        )
        self.add_item(btn_indicator)

        btn_next = discord.ui.Button(
            label="Trang sau",
            emoji="▶️",
            style=discord.ButtonStyle.secondary,
            disabled=(self.page >= total_pages),
            row=1,
        )
        btn_next.callback = self._on_next_page
        self.add_item(btn_next)

    def _make_category_callback(self, cat_key: str):
        async def callback(interaction: discord.Interaction):
            self.category = cat_key
            self.page = 1
            self.reload_data()
            await self.resolve_top3_avatars()
            self.sync_buttons()
            await interaction.response.edit_message(embeds=self.build_embeds(), view=self)

        return callback

    async def _on_prev_page(self, interaction: discord.Interaction):
        if self.page > 1:
            self.page -= 1
        self.sync_buttons()
        await interaction.response.edit_message(embeds=self.build_embeds(), view=self)

    async def _on_next_page(self, interaction: discord.Interaction):
        if self.page < self.total_pages:
            self.page += 1
        self.sync_buttons()
        await interaction.response.edit_message(embeds=self.build_embeds(), view=self)


class SocialEconomyCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    @discord.app_commands.command(name="daily", description="Nhận quà điểm danh hằng ngày từ Femme")
    async def daily_cmd(self, interaction: discord.Interaction):
        ensure_player(interaction.user.id, interaction.user.name, interaction.user.display_name)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        p = get_player_row(interaction.user.id)
        if p.get("last_daily") == today:
            await interaction.response.send_message(
                "Hôm nay bạn đã nhận quà `/daily` rồi. Quay lại vào ngày mai nhé!",
                ephemeral=True,
            )
            return

        bonus_xu = 500
        with get_conn() as conn:
            conn.execute(
                "UPDATE players SET coins = coins + ?, last_daily = ?, xp = xp + 20 WHERE user_id = ?",
                (bonus_xu, today, interaction.user.id),
            )
            conn.commit()
        await interaction.response.send_message(
            f"🎁 Femme gửi bạn **`+{bonus_xu:,}`** {COIN_EMOJI} cho hôm nay!"
        )

    @discord.app_commands.command(name="exchange", description="Đổi Xu sang Đô ($) tại quầy Femme")
    @discord.app_commands.describe(xu="Số xu muốn đổi (tỉ lệ 1,000 Xu = 1 $)")
    async def exchange_cmd(self, interaction: discord.Interaction, xu: int):
        ensure_player(interaction.user.id, interaction.user.name, interaction.user.display_name)
        if xu < EXCHANGE_RATE:
            await interaction.response.send_message(
                f"Cần ít nhất **`{EXCHANGE_RATE:,}`** {COIN_EMOJI} để đổi **`1`** {BILL_EMOJI}.",
                ephemeral=True,
            )
            return
        p = get_player_row(interaction.user.id)
        if int(p["coins"]) < xu:
            await interaction.response.send_message("Bạn không đủ Xu để thực hiện giao dịch.", ephemeral=True)
            return
        usd_out = xu // EXCHANGE_RATE
        xu_spent = usd_out * EXCHANGE_RATE
        with get_conn() as conn:
            conn.execute(
                "UPDATE players SET coins = coins - ?, dollars = dollars + ? WHERE user_id = ?",
                (xu_spent, usd_out, interaction.user.id),
            )
            conn.commit()
        await interaction.response.send_message(
            f"💱 Đổi thành công **`{xu_spent:,}`** {COIN_EMOJI} ➔ **`+{usd_out:,}`** {BILL_EMOJI}!"
        )

    @discord.app_commands.command(name="profile", description="Xem hồ sơ, số dư, chuỗi thắng và danh hiệu")
    async def profile_cmd(self, interaction: discord.Interaction, member: discord.Member = None):
        target = member or interaction.user
        avatar_url = target.display_avatar.url
        try:
            ensure_player(target.id, target.name, target.display_name, avatar_url)
        except TypeError:
            ensure_player(target.id, target.name, target.display_name)

        p = get_player_row(target.id) or {}
        level = max(1, int(p.get("level") or 1))
        xp = max(0, int(p.get("xp") or 0))
        xp_next = _xp_needed(level)
        pct = min(100, int((xp / max(1, xp_next)) * 100))
        xp_bar = _make_xp_bar(xp, xp_next)

        coins = int(p.get("coins") or 0)
        dollars = int(p.get("dollars") or 0)
        wins = int(p.get("wins") or 0)
        win_streak = int(p.get("win_streak") or 0)
        max_win_streak = int(p.get("max_win_streak") or 0)
        bj_status = "Đã mở khoá (`/bj`)" if int(p.get("bj_unlocked") or 0) else "Chưa mở khoá (cần 1,000 Xu)"

        with get_conn() as conn:
            equipped_badge = _fetch_single_equipped_decoration(conn, target.id)

        badge_part = f"  •  {equipped_badge}" if equipped_badge else ""

        embed = discord.Embed(
            title=f"🪪 {target.display_name}",
            description=(
                f"{target.mention}  •  **Cấp độ `Lv.{level}`**{badge_part}\n"
                f"{xp_bar} **`{xp:,}` / `{xp_next:,}` XP** (`{pct}%`)\n"
                f"{DIVIDER}"
            ),
            color=discord.Color.from_rgb(185, 38, 62),
        )
        embed.set_thumbnail(url=_resolve_avatar_url(target, p))

        embed.add_field(
            name="💰 Tài Sản & Mở Khoá",
            value=(
                f"• **Xu:** **`{coins:,}`** {COIN_EMOJI}\n"
                f"• **Đô:** **`{dollars:,}`** {BILL_EMOJI}\n"
                f"• **Xì Dách:** {bj_status}"
            ),
            inline=False,
        )
        embed.add_field(
            name="🏆 Thành Tích Quầy Rượu",
            value=(
                f"• **Tổng thắng:** **`{wins:,}`** ván\n"
                f"• **Chuỗi thắng hiện tại:** **`{win_streak:,}`**\n"
                f"• **Kỷ lục chuỗi thắng:** **`{max_win_streak:,}`**"
            ),
            inline=False,
        )
        embed.set_footer(text="Quầy Bar Femme Soule")

        await interaction.response.send_message(embed=embed)

    @discord.app_commands.command(name="rank", description="Xem bảng xếp hạng Gia tài, Số lần thắng và Chuỗi thắng")
    async def rank_cmd(self, interaction: discord.Interaction):
        await interaction.response.defer()
        view = RankLeaderboardView(self.bot, interaction.user.id, initial_category="wealth")
        await view.resolve_top3_avatars()
        await interaction.followup.send(embeds=view.build_embeds(), view=view)

    @discord.app_commands.command(name="give", description="Chuyển Xu cho người chơi khác")
    async def give_cmd(self, interaction: discord.Interaction, member: discord.Member, amount: int):
        if member.bot or member.id == interaction.user.id:
            await interaction.response.send_message("Người nhận không hợp lệ.", ephemeral=True)
            return
        if amount <= 0:
            await interaction.response.send_message("Số xu chuyển phải lớn hơn 0.", ephemeral=True)
            return
        ensure_player(interaction.user.id, interaction.user.name, interaction.user.display_name)
        ensure_player(member.id, member.name, member.display_name)
        p = get_player_row(interaction.user.id)
        if int(p["coins"]) < amount:
            await interaction.response.send_message("Bạn không đủ Xu để chuyển.", ephemeral=True)
            return
        with get_conn() as conn:
            conn.execute("UPDATE players SET coins = coins - ? WHERE user_id = ?", (amount, interaction.user.id))
            conn.execute("UPDATE players SET coins = coins + ? WHERE user_id = ?", (amount, member.id))
            conn.commit()
        await interaction.response.send_message(
            f"💸 **{interaction.user.display_name}** đã chuyển **`{amount:,}`** {COIN_EMOJI} cho **{member.display_name}**."
        )

    @discord.app_commands.command(name="help", description="Danh sách toàn bộ lệnh của bot")
    async def help_cmd(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="📖 HƯỚNG DẪN LỆNH FEMME BOT",
            description=(
                "**Thu thập & Chế tạo:** `/mine`, `/mineinfo`, `/fish`, `/plant`, `/store`, `/shop`, `/craft`, `/bag`\n"
                "**Minigames:** `/drunk`, `/bj`\n"
                "**Tiền tệ & Xã hội:** `/daily`, `/exchange`, `/profile`, `/rank`, `/give`"
            ),
            color=discord.Color.from_rgb(155, 27, 48),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(SocialEconomyCog(bot))