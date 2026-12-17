import random
import time
import discord
from discord.ext import commands

from core_db import (
    COIN_EMOJI,
    MATERIAL_LABELS,
    MINE_COOLDOWN_SECONDS,
    MINE_TREASURE_MAX_XU,
    MINE_TREASURE_MIN_XU,
    add_item,
    best_tool_by_prefix,
    ensure_player,
    get_conn,
    init_db,
)

DIVIDER = "────────────────────────"

RARE_ORE_POOL: list[tuple[str, float, int, int]] = [
    ("ruby_ore", 1.00, 1, 2),
    ("sapphire_ore", 0.75, 1, 2),
    ("emerald_ore", 0.55, 1, 2),
    ("amethyst_ore", 0.40, 1, 1),
    ("mythril_ore", 0.25, 1, 1),
    ("star_crystal", 0.12, 1, 1),
    ("femme_soul_gem", 0.05, 1, 1),
]

FEMME_MINE_LINES = [
    "🍸 *Femme nhấp ly:* Cẩn thận đá rơi nhé, dưới đó nhiều thứ hay ho hơn bạn tưởng đấy.",
    "🔮 *Femme mỉm cười:* Cuốc càng xịn, mạch quặng càng chịu mở lòng với bạn.",
    "✨ *Femme gõ nhẹ móng tay lên quầy:* Nghe tiếng cuốc vang lên nghe vui tai phết đấy!",
    "🔥 *Femme nghiêng đầu:* Sâu thêm chút nữa đi, biết đâu lòi ra thứ lấp lánh.",
]


def _best_pickaxe(user_id: int) -> dict:
    key, info = best_tool_by_prefix(user_id, "pickaxe_")
    if key and info:
        return {"key": key, **info}
    return {
        "key": None,
        "icon": "🤚",
        "name": "Tay Không (Chưa mua cuốc)",
        "tier": 0,
        "mine_min": 1,
        "mine_max": 2,
        "gem_chance": 0.05,
        "treasure_chance": 0.15,
        "desc": "Đào tạm cho vui, ghé /store (mục Công cụ) để mua cuốc bậc cao hơn.",
    }


def _get_mine_stats(user_id: int) -> tuple[int, int]:
    ensure_player(user_id)
    with get_conn() as conn:
        row = conn.execute(
            "SELECT mine_count, mine_cd_until, last_mine FROM players WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    if not row:
        return 0, 0
    count = int(row["mine_count"] or 0)
    cd_until = int(row["mine_cd_until"] or 0)
    last_m = int(row["last_mine"] or 0)
    if cd_until == 0 and last_m > 0:
        cd_until = last_m + MINE_COOLDOWN_SECONDS
    return count, cd_until


def _save_mine_stats(user_id: int, new_count: int, next_cd_until: int, now_ts: int):
    ensure_player(user_id)
    with get_conn() as conn:
        conn.execute(
            "UPDATE players SET mine_count = ?, mine_cd_until = ?, last_mine = ? WHERE user_id = ?",
            (new_count, next_cd_until, now_ts, user_id),
        )
        conn.commit()


def _depth_info(mine_count: int) -> tuple[int, str]:
    if mine_count >= 50:
        return 4, "Lõi Tinh Thể Của Femme"
    if mine_count >= 25:
        return 3, "Vực Thẳm Ánh Sáng"
    if mine_count >= 10:
        return 2, "Mạch Đá Sâu"
    return 1, "Hầm Rượu Cũ"


def _calc_rare_ore_chance(pick: dict) -> float:
    base_gem = float(pick.get("gem_chance", 0.05) or 0.05)
    if base_gem > 1.0:
        base_gem = base_gem / 100.0
    tier = max(0, int(pick.get("tier", 0) or 0))
    return min(0.85, max(0.03, base_gem + tier * 0.04))


def _calc_treasure_chance(pick: dict) -> float:
    base_tr = float(pick.get("treasure_chance", 0.25) or 0.25)
    if base_tr > 1.0:
        base_tr = base_tr / 100.0
    tier = max(0, int(pick.get("tier", 0) or 0))
    return min(0.75, max(0.05, base_tr + tier * 0.06))


def _get_available_rare_ores() -> list[tuple[str, str, float, int, int]]:
    available: list[tuple[str, str, float, int, int]] = []
    for key, weight, min_q, max_q in RARE_ORE_POOL:
        label = MATERIAL_LABELS.get(key)
        if label:
            available.append((key, label, weight, min_q, max_q))
    if available:
        return available

    fallback: list[tuple[str, str, float, int, int]] = []
    excluded = {"stone_chunk", "fish_scale"}
    for idx, (key, label) in enumerate(MATERIAL_LABELS.items()):
        if key in excluded or "seed" in key:
            continue
        weight = max(0.1, 1.0 - idx * 0.12)
        fallback.append((key, str(label), weight, 1, 2))
    return fallback


def _roll_rare_ore(pick: dict) -> tuple[str, str, int] | None:
    rare_chance = _calc_rare_ore_chance(pick)
    if random.random() >= rare_chance:
        return None

    pool = _get_available_rare_ores()
    if not pool:
        return None

    tier = max(0, int(pick.get("tier", 0) or 0))
    weights = []
    for i, (_, _, base_w, _, _) in enumerate(pool):
        boost = 1.0 + (i * 0.08 * min(tier, 8))
        weights.append(base_w * boost)

    chosen_key, chosen_label, _, min_q, max_q = random.choices(pool, weights=weights, k=1)[0]
    bonus_qty = 1 if (tier >= 4 and random.random() < 0.25) else 0
    qty = random.randint(min_q, max_q) + bonus_qty
    return chosen_key, chosen_label, qty


def run_mine(user: discord.abc.User) -> dict:
    ensure_player(
        user.id,
        username=getattr(user, "name", "") or "",
        display_name=getattr(user, "display_name", "") or "",
        avatar_url=str(user.display_avatar.url) if getattr(user, "display_avatar", None) else "",
    )
    now_ts = int(time.time())
    mine_count, cd_until = _get_mine_stats(user.id)
    if cd_until > now_ts:
        return {"ok": False, "cooldown_until": cd_until, "mine_count": mine_count}

    pick = _best_pickaxe(user.id)
    tier = max(0, int(pick.get("tier", 0) or 0))
    base_min = int(pick.get("mine_min", 1) or 1)
    base_max = max(base_min, int(pick.get("mine_max", 2) or 2))
    tier_bonus = tier // 2

    stone_qty = random.randint(base_min + tier_bonus, base_max + tier_bonus)
    add_item(user.id, "stone_chunk", stone_qty)
    stone_label = MATERIAL_LABELS.get("stone_chunk", "🪨 Đá Hầm Mỏ")
    loot_lines = [f"• {stone_label}: **`+{stone_qty}`**"]

    rare_hit = _roll_rare_ore(pick)
    if rare_hit:
        rare_key, rare_label, rare_qty = rare_hit
        add_item(user.id, rare_key, rare_qty)
        loot_lines.append(f"• ✨ {rare_label}: **`+{rare_qty}`** *(Quặng hiếm!)*")
    elif random.random() < 0.35:
        scale_label = MATERIAL_LABELS.get("fish_scale", "✨ Vảy Lấp Lánh")
        add_item(user.id, "fish_scale", 1)
        loot_lines.append(f"• {scale_label}: **`+1`**")

    treasure_xu = None
    tr_chance = _calc_treasure_chance(pick)
    if random.random() < tr_chance:
        min_xu = int(MINE_TREASURE_MIN_XU) + tier * 5
        max_xu = max(min_xu, int(MINE_TREASURE_MAX_XU) + tier * 15)
        treasure_xu = random.randint(min_xu, max_xu)
        with get_conn() as conn:
            conn.execute("UPDATE players SET coins = coins + ? WHERE user_id = ?", (treasure_xu, user.id))
            conn.commit()

    new_count = mine_count + 1
    next_cd = now_ts + MINE_COOLDOWN_SECONDS
    _save_mine_stats(user.id, new_count, next_cd, now_ts)
    return {
        "ok": True,
        "pickaxe": pick,
        "loot_lines": loot_lines,
        "rare_hit": rare_hit is not None,
        "treasure_xu": treasure_xu,
        "cooldown_until": next_cd,
        "mine_count": new_count,
    }


def build_mine_result_embed(user: discord.abc.User, res: dict) -> discord.Embed:
    pick = res["pickaxe"]
    xu = res["treasure_xu"]
    rare_hit = bool(res.get("rare_hit"))
    floor_num, floor_name = _depth_info(int(res.get("mine_count", 1)))
    quips = random.choice(FEMME_MINE_LINES)

    if rare_hit:
        color = discord.Color.purple()
    elif xu:
        color = discord.Color.gold()
    else:
        color = discord.Color.from_rgb(155, 27, 48)

    highlight_banner = ""
    if rare_hit and xu:
        highlight_banner = "\n🌟 **SONG HỶ LÂM MÔN:** Trúng cả **Quặng Hiếm** lẫn **Rương Xu**!"
    elif rare_hit:
        highlight_banner = "\n💎 **MẠCH QUẶNG HIẾM BẬT SÁNG!** Bạn vừa đào trúng quặng hiếm!"
    elif xu:
        highlight_banner = "\n💰 **RƯƠNG XU LỘ DIỆN!** Đáy hầm giấu đầy xu lấp lánh!"

    embed = discord.Embed(
        title=f"⛏️ TẦNG {floor_num} • {floor_name.upper()}",
        description=(
            f"{quips}\n"
            f"**{user.display_name}** vung **{pick['icon']} {pick['name']}** *(Bậc {pick.get('tier', 0)})*"
            f"{highlight_banner}\n{DIVIDER}"
        ),
        color=color,
    )
    embed.add_field(
        name="💎 Chiến Lợi Phẩm Ca Này",
        value="\n".join(res["loot_lines"]),
        inline=False,
    )
    if xu:
        embed.add_field(
            name="🥂 Rương Xu",
            value=f"Nhận thêm **`+{xu:,}`** {COIN_EMOJI}!",
            inline=False,
        )
    embed.add_field(
        name="⏳ Lượt Tiếp Theo",
        value=f"<t:{res['cooldown_until']}:R>  •  Tổng ca đào: **`{res['mine_count']:,}`**",
        inline=False,
    )
    embed.set_footer(text="Quầy Bar Femme Soule")
    return embed


def build_mine_cooldown_embed(user: discord.abc.User, cd_until: int) -> discord.Embed:
    return discord.Embed(
        title="🍸 FEMME CHẶN CỬA HẦM",
        description=(
            f"*Femme khẽ lắc ly:* Từ từ nào **{user.display_name}**, hầm đang dọn đá...\n"
            f"Quay lại sau <t:{cd_until}:R> nhé!"
        ),
        color=discord.Color.dark_gold(),
    )


def build_mine_info_embed(user: discord.abc.User) -> discord.Embed:
    count, cd_until = _get_mine_stats(user.id)
    now_ts = int(time.time())
    pick = _best_pickaxe(user.id)
    floor_num, floor_name = _depth_info(count)
    status = f"⏳ Hồi <t:{cd_until}:R>" if cd_until > now_ts else "🟢 Sẵn sàng đào"

    rare_list = [f"• {label}" for _, label, _, _, _ in _get_available_rare_ores()]
    rare_preview = "\n".join(rare_list[:6]) if rare_list else "• *Đang cập nhật quặng hiếm*"

    embed = discord.Embed(
        title="📜 SỔ TAY HẦM MỎ FEMME",
        description=f"Khu vực hiện tại: **Tầng {floor_num} — {floor_name}**\n{DIVIDER}",
        color=discord.Color.from_rgb(120, 20, 40),
    )
    embed.add_field(
        name="⛏️ Công Cụ Đang Dùng",
        value=(
            f"**{pick['icon']} {pick['name']}** *(Bậc `{pick.get('tier', 0)}`)*\n"
            f"• Sản lượng đá cơ bản: **`{pick.get('mine_min', 1)} - {pick.get('mine_max', 2)}`**\n"
            f"*{pick['desc']}*"
        ),
        inline=False,
    )
    embed.add_field(
        name="💎 Quặng Hiếm Có Thể Gặp",
        value=rare_preview,
        inline=False,
    )
    embed.add_field(
        name="🪨 Tiến Độ Hầm",
        value=f"Tổng ca đào: **`{count:,}`**  •  Trạng thái: **{status}**",
        inline=False,
    )
    return embed


class MineView(discord.ui.View):
    def __init__(self, owner: discord.User, last_res: dict | None = None):
        super().__init__(timeout=180)
        self.owner = owner
        self.last_res = last_res

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner.id:
            await interaction.response.send_message("Gõ `/mine` để mở hầm của bạn.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Đào tiếp", style=discord.ButtonStyle.danger, emoji="⛏️", row=0)
    async def btn_mine(self, interaction: discord.Interaction, _: discord.ui.Button):
        res = run_mine(interaction.user)
        if not res["ok"]:
            await interaction.response.edit_message(
                embed=build_mine_cooldown_embed(interaction.user, res["cooldown_until"]),
                view=self,
            )
            return
        self.last_res = res
        await interaction.response.edit_message(
            embed=build_mine_result_embed(interaction.user, res),
            view=self,
        )

    @discord.ui.button(label="Sổ hầm mỏ", style=discord.ButtonStyle.secondary, emoji="📜", row=0)
    async def btn_info(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.edit_message(
            embed=build_mine_info_embed(interaction.user),
            view=self,
        )

    @discord.ui.button(label="Ca đào gần nhất", style=discord.ButtonStyle.primary, emoji="💎", row=0)
    async def btn_back_result(self, interaction: discord.Interaction, _: discord.ui.Button):
        if self.last_res and self.last_res.get("ok"):
            await interaction.response.edit_message(
                embed=build_mine_result_embed(interaction.user, self.last_res),
                view=self,
            )
            return
        await interaction.response.edit_message(
            embed=build_mine_info_embed(interaction.user),
            view=self,
        )


class MineCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    @discord.app_commands.command(name="mine", description="Xuống hầm của Femme đào khoáng sản, quặng hiếm & tìm rương xu")
    async def mine_cmd(self, interaction: discord.Interaction):
        res = run_mine(interaction.user)
        if not res["ok"]:
            view = MineView(interaction.user, last_res=None)
            await interaction.response.send_message(
                embed=build_mine_cooldown_embed(interaction.user, res["cooldown_until"]),
                view=view,
                ephemeral=True,
            )
            return
        view = MineView(interaction.user, last_res=res)
        await interaction.response.send_message(
            embed=build_mine_result_embed(interaction.user, res),
            view=view,
        )

    @discord.app_commands.command(name="mineinfo", description="Xem thông tin hầm mỏ, cuốc & tỉ lệ rơi")
    async def mineinfo_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=build_mine_info_embed(interaction.user),
            view=MineView(interaction.user, last_res=None),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(MineCog(bot))
