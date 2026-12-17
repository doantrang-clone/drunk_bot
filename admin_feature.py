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

        # mode == "all" -> yêu cầu xác nhận trước khi xoá toàn bộ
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