import discord
from discord import app_commands
from discord.ext import commands

from .drunk_core import (
    DESTRUCTION_LIVES,
    DIVIDER,
    DRUNK_DIFFICULTIES,
    FEMME_GIF_IDLE,
    DrunkStorage,
    get_user_avatar_url,
    register_drunk_menu,
    unregister_drunk_menu,
)
from .drunk_destruction import DrunkDestructionLobbyView
from .drunk_easy import DrunkEasyView
from .drunk_lethal import DrunkLethalView


class DrunkDifficultySelectView(discord.ui.View):
    def __init__(self, storage: DrunkStorage, player: discord.User, profile: dict):
        super().__init__(timeout=300)
        self.storage = storage
        self.player = player
        self.profile = profile
        self.message: discord.Message | None = None
        self.cancelled: bool = False

        btn_easy = discord.ui.Button(label="🟢 Dễ", style=discord.ButtonStyle.success, row=0)
        btn_easy.callback = self.make_start_callback("easy")
        self.add_item(btn_easy)

        btn_lethal = discord.ui.Button(label="💀 Chết Chóc", style=discord.ButtonStyle.danger, row=0)
        btn_lethal.callback = self.make_start_callback("lethal")
        self.add_item(btn_lethal)

        btn_destruction = discord.ui.Button(
            label="💥 Huỷ Diệt", style=discord.ButtonStyle.danger, row=0
        )
        btn_destruction.callback = self.make_start_callback("destruction")
        self.add_item(btn_destruction)

        register_drunk_menu(self, player.id)

    def bind_message(self, message: discord.Message | None) -> None:
        self.message = message
        if message is not None:
            register_drunk_menu(self, self.player.id, message.id)

    def destroy_menu(self) -> None:
        self.cancelled = True
        self.clear_items()
        unregister_drunk_menu(self)
        self.stop()

    def build_select_embed(self) -> discord.Embed:
        embed = discord.Embed(
            title="🍷 CHỌN ĐỘ KHÓ BÀN RƯỢU",
            description=(
                f"Khách mời: {self.player.mention}  •  **Lv.{self.profile['level']}**\n"
                f"{DIVIDER}"
            ),
            color=discord.Color.gold(),
        )
        embed.add_field(
            name=f"{DRUNK_DIFFICULTIES['easy']['label']}  •  Khởi Đầu Thoải Mái",
            value=DRUNK_DIFFICULTIES["easy"]["desc"],
            inline=False,
        )
        embed.add_field(
            name=f"{DRUNK_DIFFICULTIES['lethal']['label']}  •  Rủi Ro Cao",
            value=DRUNK_DIFFICULTIES["lethal"]["desc"],
            inline=False,
        )
        embed.add_field(
            name=(
                f"{DRUNK_DIFFICULTIES['destruction']['label']}  •  "
                f"Solo / Dual • {DESTRUCTION_LIVES} Mạng"
            ),
            value=DRUNK_DIFFICULTIES["destruction"]["desc"],
            inline=False,
        )
        embed.set_thumbnail(url=FEMME_GIF_IDLE)
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if self.cancelled:
            await interaction.response.send_message(
                "Lệnh `/drunk` này đã bị huỷ.", ephemeral=True
            )
            return False
        if interaction.user.id != self.player.id:
            await interaction.response.send_message(
                "Hãy gõ `/drunk` để mở bàn rượu của riêng bạn!", ephemeral=True
            )
            return False
        return True

    async def on_timeout(self) -> None:
        if self.cancelled:
            unregister_drunk_menu(self)
            return
        msg = self.message
        self.destroy_menu()
        if msg is None:
            return
        embed = discord.Embed(
            title="🛑 LỆNH ĐÃ BỊ HUỶ",
            description=(
                "Lệnh `/drunk` bị huỷ vì người chơi không tương tác trong **5 phút**.\n"
                "Gõ `/drunk` để mở lại giao diện chọn độ khó."
            ),
            color=discord.Color.dark_grey(),
        )
        embed.set_thumbnail(url=FEMME_GIF_IDLE)
        try:
            await msg.edit(embed=embed, view=None)
        except discord.HTTPException:
            pass

    def make_start_callback(self, diff_key: str):
        async def callback(interaction: discord.Interaction):
            msg = interaction.message or self.message
            self.destroy_menu()
            if diff_key == "easy":
                view = DrunkEasyView(self.storage, self.player, self.profile)
                await interaction.response.edit_message(embed=view.build_embed(), view=view)
                view.bind_message(msg or await interaction.original_response())
                return
            if diff_key == "lethal":
                view = DrunkLethalView(self.storage, self.player, self.profile)
                await interaction.response.edit_message(embed=view.build_embed(), view=view)
                view.bind_message(msg or await interaction.original_response())
                return
            lobby = DrunkDestructionLobbyView(self.storage, self.player, self.profile)
            await interaction.response.edit_message(embed=lobby.build_lobby_embed(), view=lobby)
            lobby.bind_message(msg or await interaction.original_response())

        return callback


class DrunkFeatureCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.storage = DrunkStorage(bot)

    @app_commands.command(
        name="drunk",
        description="Bắt đầu ván đấu với Femme (chọn độ khó: Dễ, Chết Chóc hoặc Huỷ Diệt)",
    )
    async def drunk_command(self, interaction: discord.Interaction):
        self.storage.ensure_ready()
        profile = self.storage.get_player(
            interaction.user.id,
            interaction.user.display_name,
            get_user_avatar_url(interaction.user),
            username=interaction.user.name,
        )
        select_view = DrunkDifficultySelectView(self.storage, interaction.user, profile)
        await interaction.response.send_message(
            embed=select_view.build_select_embed(), view=select_view
        )
        select_view.bind_message(await interaction.original_response())


async def setup(bot: commands.Bot):
    cog = DrunkFeatureCog(bot)
    cog.storage.ensure_ready()
    await bot.add_cog(cog)