import time
import discord
from discord.ext import commands

from core_db import (
    COIN_EMOJI,
    MAX_FARM_PLOTS,
    MAX_HARVEST_MULTIPLIER,
    SEED_SHOP_ITEMS,
    add_item,
    best_tool_by_prefix,
    ensure_player,
    get_conn,
    get_item_qty,
    init_db,
)

PLOT_SEPARATOR = "___"
PLOT_BAR_WIDTH = 10


def _get_plots(user_id: int) -> list[dict]:
    ensure_player(user_id)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT plot_idx, seed_key, planted_at, ready_at, watered FROM farm_plots WHERE user_id = ? ORDER BY plot_idx",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def _hoe_multiplier(user_id: int) -> float:
    _, hoe = best_tool_by_prefix(user_id, "hoe_")
    if not hoe:
        return 1.0
    return min(MAX_HARVEST_MULTIPLIER, float(hoe.get("mult", 1.0)))


def _watering_reduction(user_id: int) -> int:
    _, can = best_tool_by_prefix(user_id, "watering_can_")
    if not can:
        return 0
    return int(can.get("reduce_sec", 0))


def _plant_seed(user_id: int, seed_key: str) -> tuple[bool, str]:
    info = SEED_SHOP_ITEMS.get(seed_key)
    if not info:
        return False, "Hạt giống không hợp lệ."
    if get_item_qty(user_id, seed_key) <= 0:
        return False, f"Bạn không có **{info['icon']} {info['name']}** trong túi."

    plots = _get_plots(user_id)
    used_indices = {int(p["plot_idx"]) for p in plots}
    free_idx = next((i for i in range(MAX_FARM_PLOTS) if i not in used_indices), None)
    if free_idx is None:
        return False, f"Vườn của bạn đã đầy (**{MAX_FARM_PLOTS}/{MAX_FARM_PLOTS}** ô)."

    now = time.time()
    ready_at = now + float(info["grow_seconds"])
    add_item(user_id, seed_key, -1)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO farm_plots (user_id, plot_idx, seed_key, planted_at, ready_at, watered) VALUES (?, ?, ?, ?, ?, 0)",
            (user_id, free_idx, seed_key, now, ready_at),
        )
        conn.commit()
    return True, f"Đã gieo **{info['icon']} {info['name']}** vào ô **#{free_idx + 1}** (chín sau <t:{int(ready_at)}:R>)."


def _water_plots(user_id: int) -> tuple[bool, str]:
    plots = _get_plots(user_id)
    if not plots:
        return False, "Chưa có ô đất nào đang trồng cây."

    reduce_sec = _watering_reduction(user_id)
    if reduce_sec <= 0:
        return False, "Bạn cần mua **Bình Tưới** trong `/store` để tưới rút ngắn thời gian lớn."

    now = time.time()
    watered_count = 0
    with get_conn() as conn:
        for p in plots:
            if int(p["watered"]) == 0 and float(p["ready_at"]) > now:
                new_ready = max(now, float(p["ready_at"]) - reduce_sec)
                conn.execute(
                    "UPDATE farm_plots SET ready_at = ?, watered = 1 WHERE user_id = ? AND plot_idx = ?",
                    (new_ready, user_id, p["plot_idx"]),
                )
                watered_count += 1
        conn.commit()

    if watered_count == 0:
        return False, "Không có cây nào cần tưới thêm (hoặc đã tưới/đã chín)."
    return True, f"Đã tưới **`{watered_count}`** ô, giảm **`{reduce_sec // 60}p`** thời gian lớn."


def _harvest_plots(user_id: int) -> tuple[bool, str]:
    plots = _get_plots(user_id)
    if not plots:
        return False, "Vườn đang trống."

    now = time.time()
    mult = _hoe_multiplier(user_id)
    rewards: list[tuple[str, str, int]] = []
    ready_indices: list[int] = []
    kept = 0

    for p in plots:
        if float(p["ready_at"]) <= now:
            ready_indices.append(int(p["plot_idx"]))
            seed = SEED_SHOP_ITEMS.get(p["seed_key"])
            if seed:
                qty = max(1, round(int(seed["base_yield"]) * mult))
                rewards.append((seed["material_key"], seed["material_name"], qty))
        else:
            kept += 1

    if not ready_indices:
        return False, "Chưa có cây nào chín để thu hoạch."

    with get_conn() as conn:
        for idx in ready_indices:
            conn.execute(
                "DELETE FROM farm_plots WHERE user_id = ? AND plot_idx = ?",
                (user_id, idx),
            )
        conn.commit()

    harvested: dict[str, int] = {}
    for mat_key, mat_name, qty in rewards:
        add_item(user_id, mat_key, qty)
        harvested[mat_name] = harvested.get(mat_name, 0) + qty

    summary = ", ".join(f"**`+{v}`** {k}" for k, v in harvested.items())
    extra = f" (Còn **`{kept}`** cây đang lớn)" if kept > 0 else ""
    return True, f"Thu hoạch thành công: {summary}{extra}!"


def _make_plot_bar(pct: int, width: int = PLOT_BAR_WIDTH) -> str:
    safe_pct = max(0, min(100, int(pct)))
    filled = max(0, min(width, int(round((safe_pct / 100) * width))))
    return f"`[{'▓' * filled}{'░' * (width - filled)}]` **{safe_pct}%**"


def _calc_plot_progress(plot: dict, now: float) -> int:
    ready_at = float(plot["ready_at"])
    if ready_at <= now:
        return 100
    planted_at = float(plot.get("planted_at") or 0.0)
    total = ready_at - planted_at
    if total <= 0:
        return 0
    elapsed = max(0.0, now - planted_at)
    return max(0, min(99, int((elapsed / total) * 100)))


def _format_plot_item(idx: int, plot: dict | None, now: float) -> str:
    if not plot:
        return f"🟫 **Ô #{idx + 1}**\n{_make_plot_bar(0)}"

    seed = SEED_SHOP_ITEMS.get(plot["seed_key"], {"icon": "🌱"})
    water_tag = " 💧" if int(plot["watered"]) else ""
    pct = _calc_plot_progress(plot, now)
    return f"{seed['icon']} **Ô #{idx + 1}**{water_tag}\n{_make_plot_bar(pct)}"


def _build_farm_list(plots: dict[int, dict], now: float) -> str:
    items = [_format_plot_item(idx, plots.get(idx), now) for idx in range(MAX_FARM_PLOTS)]
    return f"\n{PLOT_SEPARATOR}\n".join(items)


def _build_farm_embed(user: discord.abc.User) -> discord.Embed:
    plots = {int(p["plot_idx"]): p for p in _get_plots(user.id)}
    now = time.time()

    ready_count = sum(1 for p in plots.values() if float(p["ready_at"]) <= now)
    growing_count = len(plots) - ready_count
    empty_count = max(0, MAX_FARM_PLOTS - len(plots))

    embed = discord.Embed(
        title=f"🌿 KHU VƯỜN CỦA {user.display_name.upper()} SAU QUẦY FEMME",
        description=f"✅ Chín: **`{ready_count}`**  •  🌱 Đang lớn: **`{growing_count}`**  •  🟫 Trống: **`{empty_count}`**",
        color=discord.Color.green(),
    )

    embed.add_field(
        name=f"🌱 Khu vườn ({len(plots)}/{MAX_FARM_PLOTS})",
        value=_build_farm_list(plots, now),
        inline=False,
    )

    seed_inv = [
        f"{v['icon']} **{v['name']}**: `{get_item_qty(user.id, k)}`"
        for k, v in SEED_SHOP_ITEMS.items()
        if get_item_qty(user.id, k) > 0
    ]
    embed.add_field(
        name="🎒 Hạt Giống Trong Túi",
        value="  •  ".join(seed_inv) if seed_inv else f"*Chưa có hạt giống — mua tại `/store` ({COIN_EMOJI}).*",
        inline=False,
    )
    return embed


class PlantHubView(discord.ui.View):
    def __init__(self, owner: discord.User):
        super().__init__(timeout=180)
        self.owner = owner
        options = [
            discord.SelectOption(
                label=f"{v['name']} (Có: {get_item_qty(owner.id, k)})"[:100],
                value=k,
                emoji=v["icon"],
            )
            for k, v in SEED_SHOP_ITEMS.items()
        ]
        self.seed_select = discord.ui.Select(
            placeholder="Chọn hạt giống để gieo vào ô trống...",
            options=options,
        )
        self.seed_select.callback = self.on_select_seed
        self.add_item(self.seed_select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner.id:
            await interaction.response.send_message("Dùng `/plant` để mở vườn của riêng bạn.", ephemeral=True)
            return False
        return True

    async def on_select_seed(self, interaction: discord.Interaction):
        seed_key = self.seed_select.values[0]
        ok, msg = _plant_seed(interaction.user.id, seed_key)
        await interaction.response.edit_message(
            embed=_build_farm_embed(interaction.user),
            view=PlantHubView(interaction.user),
        )
        await interaction.followup.send(("✅ " if ok else "❌ ") + msg, ephemeral=True)

    @discord.ui.button(label="Tưới nước", style=discord.ButtonStyle.primary, emoji="🚿")
    async def btn_water(self, interaction: discord.Interaction, _: discord.ui.Button):
        ok, msg = _water_plots(interaction.user.id)
        await interaction.response.edit_message(
            embed=_build_farm_embed(interaction.user),
            view=PlantHubView(interaction.user),
        )
        await interaction.followup.send(("✅ " if ok else "❌ ") + msg, ephemeral=True)

    @discord.ui.button(label="Thu hoạch", style=discord.ButtonStyle.success, emoji="🧺")
    async def btn_harvest(self, interaction: discord.Interaction, _: discord.ui.Button):
        ok, msg = _harvest_plots(interaction.user.id)
        await interaction.response.edit_message(
            embed=_build_farm_embed(interaction.user),
            view=PlantHubView(interaction.user),
        )
        await interaction.followup.send(("✅ " if ok else "❌ ") + msg, ephemeral=True)

    @discord.ui.button(label="Làm mới", style=discord.ButtonStyle.secondary, emoji="🔄")
    async def btn_refresh(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.edit_message(
            embed=_build_farm_embed(interaction.user),
            view=PlantHubView(interaction.user),
        )


class PlantCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    @discord.app_commands.command(name="plant", description="Quản lý vườn thảo mộc: gieo hạt, tưới nước và thu hoạch")
    async def plant_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=_build_farm_embed(interaction.user),
            view=PlantHubView(interaction.user),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(PlantCog(bot))