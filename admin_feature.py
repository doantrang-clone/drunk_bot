import os
import sqlite3
import discord
from discord import app_commands
from discord.ext import commands

from core_db import (
    BILL_EMOJI,
    COIN_EMOJI,
    ensure_player,
    get_conn,
    init_db,
)

DIVIDER = "────────────────────────"
USER_DATA_TABLES = ("players", "decorations", "farm_plots", "inventory")
DEFAULT_NOTICE_TITLE = 'THÔNG BÁO TỪ "PANDEMONIUM BAR"'
DEFAULT_NOTICE_EMOJI = "<a:wine_glass_party:1581963217050271764>"
DEFAULT_NOTICE_GIF = "https://i.redd.it/1grkhobano6i1.gif"


def _extra_owner_ids() -> set[int]:
    raw = os.getenv("BOT_OWNER_IDS", "").strip()
    if not raw:
        return set()
    ids: set[int] = set()
    for part in raw.split(","):
        p = part.strip()
        if p.isdigit():
            ids.add(int(p))
    return ids


def _existing_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {row[0] if isinstance(row, tuple) else row["name"] for row in rows}


def _clear_one_user(user_id: int) -> list[str]:
    cleared: list[str] = []
    with get_conn() as conn:
        tables = _existing_tables(conn)
        for tbl in USER_DATA_TABLES:
            if tbl in tables:
                cur = conn.execute(f"DELETE FROM {tbl} WHERE user_id = ?", (user_id,))
                if cur.rowcount and cur.rowcount > 0:
                    cleared.append(f"`{tbl}` ({cur.rowcount} dòng)")
        conn.commit()
    return cleared


def _clear_all_users() -> list[str]:
    cleared: list[str] = []
    with get_conn() as conn:
        tables = _existing_tables(conn)
        for tbl in USER_DATA_TABLES:
            if tbl in tables:
                cur = conn.execute(f"DELETE FROM {tbl}")
                if cur.rowcount and cur.rowcount > 0:
                    cleared.append(f"`{tbl}` ({cur.rowcount} dòng)")
        conn.commit()
    return cleared


class ConfirmClearAllView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=45)
        self.author_id = author_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Chỉ người gọi lệnh mới có thể xác nhận thao tác này.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Xác nhận xoá tất cả", style=discord.ButtonStyle.danger, emoji="⚠️")
    async def btn_confirm(self, interaction: discord.Interaction, _: discord.ui.Button):
        cleared = _clear_all_users()
        detail = "\n".join(f"• {x}" for x in cleared) if cleared else "• *Không có dữ liệu nào để xoá.*"
        embed = discord.Embed(
            title="🗑️ ĐÃ XOÁ TOÀN BỘ DỮ LIỆU",
            description=f"Toàn bộ dữ liệu người chơi đã được làm sạch.\n{DIVIDER}\n{detail}",
            color=discord.Color.red(),
        )
        await interaction.response.edit_message(embed=embed, view=None)

    @discord.ui.button(label="Huỷ bỏ", style=discord.ButtonStyle.secondary, emoji="✖️")
    async def btn_cancel(self, interaction: discord.Interaction, _: discord.ui.Button):
        embed = discord.Embed(
            title="↩️ Đã huỷ thao tác",
            description="Không có dữ liệu nào bị xoá.",
            color=discord.Color.light_grey(),
        )
        await interaction.response.edit_message(embed=embed, view=None)


class AdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    async def _is_bot_owner(self, user: discord.abc.User) -> bool:
        if user.id in _extra_owner_ids():
            return True
        if self.bot.owner_id and user.id == self.bot.owner_id:
            return True
        if self.bot.owner_ids and user.id in self.bot.owner_ids:
            return True
        try:
            app_info = await self.bot.application_info()
            if app_info.owner and app_info.owner.id == user.id:
                return True
            if app_info.team and any(m.id == user.id for m in app_info.team.members):
                return True
        except discord.HTTPException:
            pass
        return await self.bot.is_owner(user)

    @app_commands.command(name="notice", description="[Owner] Gửi thông báo dưới danh nghĩa bot")
    @app_commands.describe(
        message="Nội dung thông báo (dùng \\n để xuống dòng)",
        title="Tiêu đề thông báo (tuỳ chọn)",
        channel="Kênh gửi thông báo (mặc định là kênh hiện tại)",
        gif_url="Link GIF tuỳ chọn (mặc định dùng GIF của Pandemonium Bar)",
    )
    async def notice_cmd(
        self,
        interaction: discord.Interaction,
        message: str,
        title: str = DEFAULT_NOTICE_TITLE,
        channel: discord.TextChannel = None,
        gif_url: str = DEFAULT_NOTICE_GIF,
    ):
        if not await self._is_bot_owner(interaction.user):
            await interaction.response.send_message(
                "❌ Chỉ **Owner** của bot mới có thể dùng lệnh `/notice`.",
                ephemeral=True,
            )
            return

        target_channel = channel or interaction.channel
        if not isinstance(target_channel, discord.TextChannel):
            await interaction.response.send_message(
                "❌ Không thể gửi thông báo vào kênh này.",
                ephemeral=True,
            )
            return

        formatted_msg = message.replace("\\n", "\n").strip()
        if not formatted_msg:
            await interaction.response.send_message(
                "❌ Nội dung thông báo không được để trống.",
                ephemeral=True,
            )
            return

        clean_title = title.strip() or DEFAULT_NOTICE_TITLE
        embed = discord.Embed(
            title=f"{DEFAULT_NOTICE_EMOJI} {clean_title}",
            description=f"{formatted_msg}\n{DIVIDER}",
            color=discord.Color.from_rgb(185, 38, 62),
        )

        chosen_gif = (gif_url or "").strip() or DEFAULT_NOTICE_GIF
        if chosen_gif.startswith(("http://", "https://")):
            embed.set_image(url=chosen_gif)

        embed.set_footer(
            text=f"{self.bot.user.display_name if self.bot.user else 'Pandemonium Bar'} • Thông báo chính thức"
        )

        allowed = discord.AllowedMentions.none()

        try:
            await target_channel.send(embed=embed, allowed_mentions=allowed)
        except discord.Forbidden:
            await interaction.response.send_message(
                f"❌ Bot không có quyền gửi tin nhắn/embed tại {target_channel.mention}.",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"✅ Đã gửi thông báo dưới danh nghĩa bot tới {target_channel.mention}.",
            ephemeral=True,
        )

    @app_commands.command(name="drop", description="[Admin] Ban phát Xu hoặc Đô cho một thành viên")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        member="Thành viên nhận tiền",
        currency="Loại tiền muốn phát",
        amount="Số lượng muốn phát (lớn hơn 0)",
    )
    @app_commands.choices(
        currency=[
            app_commands.Choice(name="Xu (coins)", value="coins"),
            app_commands.Choice(name="Đô ($)", value="dollars"),
        ]
    )
    async def drop_cmd(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        currency: app_commands.Choice[str],
        amount: int,
    ):
        if member.bot:
            await interaction.response.send_message("Không thể ban phát tiền cho bot.", ephemeral=True)
            return
        if amount <= 0:
            await interaction.response.send_message("Số lượng phải lớn hơn 0.", ephemeral=True)
            return

        avatar_url = member.display_avatar.url
        try:
            ensure_player(member.id, member.name, member.display_name, avatar_url)
        except TypeError:
            ensure_player(member.id, member.name, member.display_name)

        col = "coins" if currency.value == "coins" else "dollars"
        emoji = COIN_EMOJI if col == "coins" else BILL_EMOJI
        label = "Xu" if col == "coins" else "Đô ($)"

        with get_conn() as conn:
            conn.execute(
                f"UPDATE players SET {col} = {col} + ? WHERE user_id = ?",
                (amount, member.id),
            )
            conn.commit()

        embed = discord.Embed(
            title="🎁 BAN PHÁT TIỀN (ADMIN DROP)",
            description=(
                f"**{interaction.user.display_name}** đã ban phát **`+{amount:,}`** {emoji} ({label}) "
                f"cho {member.mention}!"
            ),
            color=discord.Color.gold(),
        )
        embed.set_footer(text="Quầy Bar Femme Soule • Lệnh Quản Trị")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="clear_data", description="[Admin] Xoá dữ liệu người chơi (1 người hoặc tất cả)")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        mode="Chọn phạm vi xoá dữ liệu",
        member="Chọn người chơi (bắt buộc nếu chọn 'Xoá data 1 người')",
    )
    @app_commands.choices(
        mode=[
            app_commands.Choice(name="Xoá data 1 người", value="one"),
            app_commands.Choice(name="Xoá data tất cả", value="all"),
        ]
    )
    async def clear_data_cmd(
        self,
        interaction: discord.Interaction,
        mode: app_commands.Choice[str],
        member: discord.Member = None,
    ):
        if mode.value == "one":
            if member is None:
                await interaction.response.send_message(
                    "❌ Bạn cần chọn `member` khi dùng chế độ **Xoá data 1 người**.",
                    ephemeral=True,
                )
                return

            cleared = _clear_one_user(member.id)
            detail = "\n".join(f"• {x}" for x in cleared) if cleared else "• *Người chơi này chưa có dữ liệu.*"
            embed = discord.Embed(
                title="🧹 ĐÃ XOÁ DỮ LIỆU NGƯỜI CHƠI",
                description=(
                    f"Đã xoá dữ liệu của {member.mention} (**{member.display_name}**).\n"
                    f"{DIVIDER}\n{detail}"
                ),
                color=discord.Color.orange(),
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        warn_embed = discord.Embed(
            title="⚠️ XÁC NHẬN XOÁ TOÀN BỘ DỮ LIỆU",
            description=(
                "Thao tác này sẽ **xoá sạch toàn bộ dữ liệu** của **tất cả người chơi** "
                "(tiền, chỉ số, danh hiệu, ô đất trồng, túi đồ...).\n"
                "Không thể hoàn tác! Bạn chắc chắn muốn tiếp tục chứ?"
            ),
            color=discord.Color.red(),
        )
        await interaction.response.send_message(
            embed=warn_embed,
            view=ConfirmClearAllView(interaction.user.id),
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(AdminCog(bot))