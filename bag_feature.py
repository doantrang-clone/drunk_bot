import discord
from discord.ext import commands

from core_db import (
    BILL_EMOJI,
    COIN_EMOJI,
    COIN_SHOP_ITEMS,
    DOLLAR_DECORATIONS,
    MATERIAL_LABELS,
    READY_BUFF_ITEMS,
    RECIPES,
    add_item,
    ensure_player,
    get_conn,
    get_item_qty,
    get_player_row,
    init_db,
)

DIVIDER = "────────────────────────"

BAG_TAGS: dict[str, tuple[str, str, discord.Color]] = {
    "overview": ("📦 Tổng Quan", "Tóm tắt toàn bộ ngăn đồ & buff hiện tại", discord.Color.blurple()),
    "materials": ("⛏️ Nguyên Liệu", "Khoáng sản, nguyên liệu & gợi ý chế tạo", discord.Color.dark_grey()),
    "buffs": ("🍹 Giải Rượu", "Đồ giải rượu & buff dùng ngay để giảm độ say", discord.Color.teal()),
    "gear": ("🛠️ Công Cụ & Hạt", "Công cụ, hạt giống và vật phẩm cửa hàng", discord.Color.gold()),
    "decor": ("👑 Danh Hiệu", "Danh hiệu & vật phẩm trang trí đã mở khóa", discord.Color.purple()),
}


def _get_usables(user_id: int) -> list[tuple[str, str, str, int]]:
    items: list[tuple[str, str, str, int]] = []
    for k, v in READY_BUFF_ITEMS.items():
        q = get_item_qty(user_id, k)
        if q > 0:
            items.append((k, f"{v['icon']} {v['name']}", f"Giảm {v['buff_reduce']} điểm say", q))
    for rk, rv in RECIPES.items():
        ck = f"crafted_{rk}"
        q = get_item_qty(user_id, ck)
        if q > 0:
            items.append((ck, f"{rv['icon']} {rv['name']}", f"Giảm {rv['buff_reduce']} điểm say", q))
    return items


def _get_material_lines(user_id: int) -> list[str]:
    lines: list[str] = []
    for key, label in MATERIAL_LABELS.items():
        q = get_item_qty(user_id, key)
        if q > 0:
            lines.append(f"• {label}\n  └ Số lượng: **`{q:,}`**")
    return lines


def _get_craftable_preview_lines(user_id: int) -> list[str]:
    lines: list[str] = []
    for _, rv in RECIPES.items():
        materials_map = rv.get("materials") or {}
        can_craft = True
        req_parts: list[str] = []
        for mat_key, req_qty in materials_map.items():
            need = int(req_qty)
            have = int(get_item_qty(user_id, mat_key))
            if have < need:
                can_craft = False
            label = MATERIAL_LABELS.get(mat_key, mat_key)
            req_parts.append(f"{label} (`{have}/{need}`)")

        status_badge = "✅ **Đủ nguyên liệu**" if can_craft else "▫️ *Chưa đủ nguyên liệu*"
        req_txt = ", ".join(req_parts) if req_parts else "*Không yêu cầu nguyên liệu*"
        lines.append(
            f"• {rv['icon']} **{rv['name']}** — {status_badge}\n"
            f"  └ Cần: {req_txt}"
        )
    return lines


def _get_gear_lines(user_id: int) -> list[str]:
    lines: list[str] = []
    for k, v in COIN_SHOP_ITEMS.items():
        if k in READY_BUFF_ITEMS:
            continue
        q = get_item_qty(user_id, k)
        if q > 0:
            lines.append(f"• {v['icon']} **{v['name']}**\n  └ Số lượng: **`{q:,}`**")
    return lines


def _get_deco_rows(user_id: int) -> list[tuple[str, bool, dict]]:
    ensure_player(user_id)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT deco_key, equipped FROM decorations WHERE user_id = ? ORDER BY equipped DESC, deco_key ASC",
            (user_id,),
        ).fetchall()
    result: list[tuple[str, bool, dict]] = []
    for r in rows:
        key = r["deco_key"]
        info = DOLLAR_DECORATIONS.get(key)
        if info:
            result.append((key, bool(int(r["equipped"] or 0)), info))
    return result


def _use_buff_item(user_id: int, item_key: str) -> tuple[bool, str]:
    if get_item_qty(user_id, item_key) <= 0:
        return False, "Vật phẩm không có trong túi."

    reduce_val = 0
    item_name = item_key
    if item_key in READY_BUFF_ITEMS:
        reduce_val = int(READY_BUFF_ITEMS[item_key]["buff_reduce"])
        item_name = f"{READY_BUFF_ITEMS[item_key]['icon']} {READY_BUFF_ITEMS[item_key]['name']}"
    elif item_key.startswith("crafted_"):
        rk = item_key.removeprefix("crafted_")
        if rk in RECIPES:
            reduce_val = int(RECIPES[rk]["buff_reduce"])
            item_name = f"{RECIPES[rk]['icon']} {RECIPES[rk]['name']}"

    if reduce_val <= 0:
        return False, "Vật phẩm này không thể dùng trực tiếp."

    add_item(user_id, item_key, -1)
    with get_conn() as conn:
        conn.execute(
            "UPDATE players SET drunk_buff_reduction = drunk_buff_reduction + ? WHERE user_id = ?",
            (reduce_val, user_id),
        )
        conn.commit()
    p = get_player_row(user_id)
    return True, f"Đã dùng **{item_name}**! Điểm giảm say tích lũy: **`+{int(p['drunk_buff_reduction'])}`**."


def _toggle_deco(user_id: int, deco_key: str) -> tuple[bool, str]:
    info = DOLLAR_DECORATIONS.get(deco_key)
    if not info:
        return False, "Trang trí không hợp lệ."
    ensure_player(user_id)
    with get_conn() as conn:
        row = conn.execute(
            "SELECT equipped FROM decorations WHERE user_id = ? AND deco_key = ?",
            (user_id, deco_key),
        ).fetchone()
        if not row:
            return False, "Bạn chưa sở hữu trang trí này."
        new_state = 0 if int(row["equipped"]) else 1
        conn.execute(
            "UPDATE decorations SET equipped = ? WHERE user_id = ? AND deco_key = ?",
            (new_state, user_id, deco_key),
        )
        conn.commit()
    action = "Đã đeo" if new_state else "Đã tháo"
    return True, f"{action} **{info['icon']} {info['name']}**."


def _build_bag_embed(user: discord.abc.User, tag: str = "overview") -> discord.Embed:
    active_tag = tag if tag in BAG_TAGS else "overview"
    tag_title, tag_sub, tag_color = BAG_TAGS[active_tag]
    p = get_player_row(user.id) or {}

    coins = int(p.get("coins") or 0)
    dollars = int(p.get("dollars") or 0)
    buff_red = int(p.get("drunk_buff_reduction") or 0)

    mat_lines = _get_material_lines(user.id)
    usables = _get_usables(user.id)
    gear_lines = _get_gear_lines(user.id)
    deco_rows = _get_deco_rows(user.id)

    embed = discord.Embed(
        title=f"🎒 TÚI ĐỒ CỦA {user.display_name.upper()}",
        description=(
            f"*{tag_sub}*\n"
            f"🍹 Buff giảm say đang có: **`+{buff_red}`** điểm  •  "
            f"💳 **`{coins:,}`** {COIN_EMOJI} • **`{dollars:,}`** {BILL_EMOJI}\n"
            f"{DIVIDER}"
        ),
        color=tag_color,
    )
    embed.set_thumbnail(url=user.display_avatar.url)

    if active_tag == "overview":
        equipped_names = [f"{info['icon']} **{info['name']}**" for _, eq, info in deco_rows if eq]
        eq_txt = ", ".join(equipped_names) if equipped_names else "*Chưa đeo danh hiệu nào*"
        embed.add_field(
            name="📊 Thống Kê Các Ngăn",
            value=(
                f"• ⛏️ **Nguyên liệu:** **`{len(mat_lines)}`** loại\n"
                f"• 🍹 **Đồ giải rượu / buff:** **`{len(usables)}`** loại\n"
                f"• 🛠️ **Công cụ & hạt giống:** **`{len(gear_lines)}`** loại\n"
                f"• 👑 **Danh hiệu sở hữu:** **`{len(deco_rows)}`** món\n"
                f"• 🎯 **Đang đeo:** {eq_txt}"
            ),
            inline=False,
        )
        embed.add_field(
            name="💡 Mẹo Sử Dụng",
            value="Bấm các **tag bên dưới** để mở từng ngăn, dùng buff giải rượu hoặc đeo/tháo danh hiệu.",
            inline=False,
        )
    elif active_tag == "materials":
        embed.add_field(
            name=f"{tag_title} (`{len(mat_lines)}`)",
            value="\n\n".join(mat_lines) if mat_lines else "*Ngăn nguyên liệu hiện đang trống.*",
            inline=False,
        )

        craft_lines = _get_craftable_preview_lines(user.id)
        embed.add_field(
            name=f"⚗️ Vật Phẩm Có Thể Chế Tạo (`{len(craft_lines)}`)",
            value="\n\n".join(craft_lines) if craft_lines else "*Chưa có công thức chế tạo.*",
            inline=False,
        )

        embed.add_field(
            name="🧭 Hướng Dẫn Chế Tạo Tại Shop",
            value=(
                "1. Gõ **`/store`** hoặc **`/craft`** (hoặc dùng **`/shop`**).\n"
                "2. Chuyển sang tab **`⚗️ Chế Tạo`** (nếu mở từ `/store`).\n"
                "3. Chọn công thức muốn làm trong menu — vật phẩm sau khi tạo sẽ nằm ở ngăn **Giải Rượu / Buff**."
            ),
            inline=False,
        )
    elif active_tag == "buffs":
        buff_lines = [
            f"• {name} (`x{qty}`)\n  └ *{desc}*"
            for _, name, desc, qty in usables
        ]
        embed.add_field(
            name=f"{tag_title} (`{len(buff_lines)}`)",
            value="\n\n".join(buff_lines) if buff_lines else "*Chưa có đồ giải rượu hoặc buff nào trong túi.*",
            inline=False,
        )
    elif active_tag == "gear":
        embed.add_field(
            name=f"{tag_title} (`{len(gear_lines)}`)",
            value="\n\n".join(gear_lines) if gear_lines else "*Chưa có công cụ hoặc hạt giống nào trong túi.*",
            inline=False,
        )
    elif active_tag == "decor":
        deco_lines = [
            f"• {info['icon']} **{info['name']}**\n  └ Trạng thái: {'✅ **Đang đeo**' if eq else '▫️ *Chưa đeo*'}"
            for _, eq, info in deco_rows
        ]
        embed.add_field(
            name=f"{tag_title} (`{len(deco_lines)}`)",
            value="\n\n".join(deco_lines) if deco_lines else "*Bạn chưa mua danh hiệu hay trang trí nào.*",
            inline=False,
        )

    embed.set_footer(text=f"Tag: {tag_title} • Quầy Bar Femme Soule")
    return embed


class BagView(discord.ui.View):
    def __init__(self, owner: discord.User, tag: str = "overview"):
        super().__init__(timeout=180)
        self.owner = owner
        self.tag = tag if tag in BAG_TAGS else "overview"
        self._rebuild_items()

    def _rebuild_items(self):
        self.clear_items()

        # Hàng 0: Chọn dùng buff giải rượu (nếu có)
        usables = _get_usables(self.owner.id)
        if usables:
            sel_use = discord.ui.Select(
                placeholder="🍹 Chọn đồ giải rượu / buff để dùng ngay...",
                options=[
                    discord.SelectOption(
                        label=f"{discord.utils.remove_markdown(name)[:78]} (x{qty})",
                        value=key,
                        description=desc[:95],
                    )
                    for key, name, desc, qty in usables[:25]
                ],
                row=0,
            )
            sel_use.callback = self._on_use
            self.add_item(sel_use)

        # Hàng 1: Đeo / tháo danh hiệu & trang trí (nếu có)
        deco_rows = _get_deco_rows(self.owner.id)
        if deco_rows:
            sel_deco = discord.ui.Select(
                placeholder="👑 Chọn danh hiệu / trang trí để đeo hoặc tháo...",
                options=[
                    discord.SelectOption(
                        label=info["name"][:90],
                        value=key,
                        emoji=info["icon"],
                        description="Đang đeo — chọn để tháo" if eq else "Chưa đeo — chọn để đeo",
                    )
                    for key, eq, info in deco_rows[:25]
                ],
                row=1,
            )
            sel_deco.callback = self._on_deco
            self.add_item(sel_deco)

        # Hàng 2 & 3: Các tag chuyển ngăn
        tag_items = list(BAG_TAGS.items())
        for idx, (t_key, (t_label, _, _)) in enumerate(tag_items):
            is_cur = t_key == self.tag
            btn = discord.ui.Button(
                label=t_label,
                style=discord.ButtonStyle.primary if is_cur else discord.ButtonStyle.secondary,
                disabled=is_cur,
                row=2 if idx < 3 else 3,
            )
            btn.callback = self._make_tag_callback(t_key)
            self.add_item(btn)

        btn_refresh = discord.ui.Button(
            label="Làm mới",
            emoji="🔄",
            style=discord.ButtonStyle.secondary,
            row=3,
        )
        btn_refresh.callback = self._on_refresh
        self.add_item(btn_refresh)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner.id:
            await interaction.response.send_message(
                "Dùng `/bag` để mở túi đồ của bạn.",
                ephemeral=True,
            )
            return False
        return True

    async def _refresh_msg(self, interaction: discord.Interaction, msg: str | None = None, ok: bool = True):
        new_view = BagView(self.owner, tag=self.tag)
        await interaction.response.edit_message(
            embed=_build_bag_embed(interaction.user, tag=self.tag),
            view=new_view,
        )
        if msg is not None:
            await interaction.followup.send(("✅ " if ok else "❌ ") + msg, ephemeral=True)

    async def _on_use(self, interaction: discord.Interaction):
        ok, msg = _use_buff_item(interaction.user.id, interaction.data["values"][0])
        await self._refresh_msg(interaction, msg=msg, ok=ok)

    async def _on_deco(self, interaction: discord.Interaction):
        ok, msg = _toggle_deco(interaction.user.id, interaction.data["values"][0])
        await self._refresh_msg(interaction, msg=msg, ok=ok)

    def _make_tag_callback(self, t_key: str):
        async def callback(interaction: discord.Interaction):
            self.tag = t_key
            await self._refresh_msg(interaction)

        return callback

    async def _on_refresh(self, interaction: discord.Interaction):
        await self._refresh_msg(interaction)


class BagCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    @discord.app_commands.command(name="bag", description="Xem túi đồ, dùng buff giải rượu và đeo/tháo danh hiệu")
    async def bag_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=_build_bag_embed(interaction.user, tag="overview"),
            view=BagView(interaction.user, tag="overview"),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(BagCog(bot))