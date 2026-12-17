import random
import time
import discord
from discord.ext import commands

from core_db import (
    MATERIAL_LABELS,
    add_item,
    best_tool_by_prefix,
    ensure_player,
    get_conn,
    get_player_row,
    init_db,
)

DIVIDER = "────────────────────────"


def _best_rod(user_id: int) -> tuple[str | None, dict | None]:
    rod_key, rod = best_tool_by_prefix(user_id, "fishing_rod_")
    if rod_key and rod:
        return rod_key, rod
    return None, None


def execute_fish(user: discord.abc.User | int) -> dict:
    user_id = user.id if hasattr(user, "id") else int(user)
    if hasattr(user, "id"):
        ensure_player(
            user.id,
            username=getattr(user, "name", "") or "",
            display_name=getattr(user, "display_name", "") or "",
            avatar_url=str(user.display_avatar.url) if getattr(user, "display_avatar", None) else "",
        )
    else:
        ensure_player(user_id)

    _, rod = _best_rod(user_id)
    if not rod:
        return {
            "ok": False,
            "reason": "no_rod",
            "msg": "Bạn cần mua **Cần Câu** trong `/store` (mục Công cụ).",
        }

    now = int(time.time())
    player = get_player_row(user_id) or {}
    last_f = int(player.get("last_fish") or 0)
    cd = max(1, int(rod.get("fish_cd", 15)))
    if now - last_f < cd:
        remain = cd - (now - last_f)
        return {
            "ok": False,
            "reason": "cooldown",
            "remain": remain,
            "ready_at": last_f + cd,
            "msg": f"Đợi **`{remain}s`** rồi câu tiếp.",
        }

    with get_conn() as conn:
        conn.execute("UPDATE players SET last_fish = ? WHERE user_id = ?", (now, user_id))
        conn.commit()

    bait_key, bait_info = best_tool_by_prefix(user_id, "bait_")
    b_fish = 0
    b_scale = 0
    bait_used_label = None
    if bait_key and bait_info:
        add_item(user_id, bait_key, -1)
        b_fish = int(bait_info.get("bait_fish_bonus", 0) or 0)
        b_scale = int(bait_info.get("bait_scale_bonus", 0) or 0)
        bait_used_label = f"{bait_info.get('icon', '🪱')} {bait_info.get('name', bait_key)}"

    fish_min = int(rod.get("fish_min", 1) or 1)
    fish_max = max(fish_min, int(rod.get("fish_max", 2) or 2))
    fish_qty = random.randint(fish_min, fish_max) + b_fish

    scale_chance = float(rod.get("scale_chance", 0.5) or 0.5)
    if scale_chance > 1.0:
        scale_chance = scale_chance / 100.0
    scale_qty = (1 if random.random() < scale_chance else 0) + b_scale

    add_item(user_id, "river_fish", fish_qty)
    if scale_qty > 0:
        add_item(user_id, "fish_scale", scale_qty)

    fish_label = MATERIAL_LABELS.get("river_fish", "🐟 Cá Sông")
    scale_label = MATERIAL_LABELS.get("fish_scale", "✨ Vảy Cá")
    loot_lines = [f"• {fish_label}: **`+{fish_qty}`**"]
    if scale_qty > 0:
        loot_lines.append(f"• {scale_label}: **`+{scale_qty}`**")

    extra = f" và **`+{scale_qty}`** {scale_label}" if scale_qty > 0 else ""
    plain_msg = f"Câu được **`+{fish_qty}`** {fish_label}{extra}!"

    return {
        "ok": True,
        "msg": plain_msg,
        "rod": rod,
        "bait_used": bait_used_label,
        "loot_lines": loot_lines,
        "fish_qty": fish_qty,
        "scale_qty": scale_qty,
        "ready_at": now + cd,
        "cd": cd,
    }


def _build_fish_embed(user: discord.abc.User, res: dict) -> discord.Embed:
    rod = res["rod"]
    rod_txt = f"{rod.get('icon', '🎣')} **{rod.get('name', 'Cần Câu')}**"
    bait_line = f"\n• Mồi đã dùng: **{res['bait_used']}**" if res.get("bait_used") else ""

    embed = discord.Embed(
        title="🎣 BỜ SÔNG SAU QUẦY BAR FEMME",
        description=(
            f"**{user.display_name}** thả dây câu bên bờ sông yên tĩnh...\n"
            f"{DIVIDER}"
        ),
        color=discord.Color.teal(),
    )
    embed.add_field(
        name="🐟 Chiến Lợi Phẩm",
        value="\n".join(res["loot_lines"]),
        inline=False,
    )
    embed.add_field(
        name="🛠️ Trang Bị & Lượt Tiếp Theo",
        value=(
            f"• Cần: {rod_txt}{bait_line}\n"
            f"• Lượt kế tiếp: <t:{res['ready_at']}:R>"
        ),
        inline=False,
    )
    embed.set_footer(text="Quầy Bar Femme Soule • Nguyên liệu dùng để chế đồ buff tại /store")
    return embed


class FishView(discord.ui.View):
    def __init__(self, owner: discord.User):
        super().__init__(timeout=180)
        self.owner = owner

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner.id:
            await interaction.response.send_message(
                "Dùng `/fish` để câu cá của riêng bạn.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Câu tiếp", style=discord.ButtonStyle.primary, emoji="🎣")
    async def btn_fish_again(self, interaction: discord.Interaction, _: discord.ui.Button):
        res = execute_fish(interaction.user)
        if not res["ok"]:
            await interaction.response.send_message(f"❌ {res['msg']}", ephemeral=True)
            return
        await interaction.response.edit_message(
            embed=_build_fish_embed(interaction.user, res),
            view=self,
        )


class FishCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    @discord.app_commands.command(name="fish", description="Câu cá sông và vảy cá nhận nguyên liệu chế đồ buff")
    async def fish_cmd(self, interaction: discord.Interaction):
        res = execute_fish(interaction.user)
        if not res["ok"]:
            await interaction.response.send_message(f"❌ {res['msg']}", ephemeral=True)
            return
        await interaction.response.send_message(
            embed=_build_fish_embed(interaction.user, res),
            view=FishView(interaction.user),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(FishCog(bot))