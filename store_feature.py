import math
import sqlite3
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

ITEMS_PER_PAGE = 5
MAX_CARD_UPGRADE_LEVEL = 10
DIVIDER = "────────────────────────"

CARD_UPGRADES = {
    "atk_lvl": {
        "name": "Thẻ Công",
        "icon": "⚔️",
        "base_cost": 150,
        "step_cost": 100,
        "desc": "Tăng sát thương / độ say ép lên Femme và hiệu quả thẻ nhóm Công.",
    },
    "heal_lvl": {
        "name": "Thẻ Thủ",
        "icon": "🛡️",
        "base_cost": 150,
        "step_cost": 100,
        "desc": "Tăng khả năng giải say, giảm cồn và hồi phục hiệu quả thẻ nhóm Thủ.",
    },
    "sup_lvl": {
        "name": "Thẻ Trợ",
        "icon": "✨",
        "base_cost": 150,
        "step_cost": 100,
        "desc": "Tăng ngưỡng chịu đựng, buff ly và thưởng Xu/hiệu ứng thẻ nhóm Trợ.",
    },
}

TAB_META = {
    "coins": {"label": "Đồ Xu", "emoji": "🪙"},
    "buffs": {"label": "Giải Rượu", "emoji": "🍹"},
    "decor": {"label": "Danh Hiệu ($)", "emoji": "👑"},
    "craft": {"label": "Chế Tạo", "emoji": "⚗️"},
    "upgrade": {"label": "Nâng Cấp", "emoji": "🃏"},
}


def _upgrade_cost(card_key: str, current_lvl: int) -> int:
    cfg = CARD_UPGRADES[card_key]
    return int(cfg["base_cost"]) + max(0, int(current_lvl)) * int(cfg["step_cost"])


def _ensure_card_upgrade_cols(conn: sqlite3.Connection):
    cols = {
        row[1] if isinstance(row, tuple) else row["name"]
        for row in conn.execute("PRAGMA table_info(players)").fetchall()
    }
    for col in ("atk_lvl", "heal_lvl", "sup_lvl"):
        if col not in cols:
            conn.execute(f"ALTER TABLE players ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0")


def _get_card_levels(user_id: int) -> dict[str, int]:
    ensure_player(user_id)
    with get_conn() as conn:
        _ensure_card_upgrade_cols(conn)
        conn.commit()
        row = conn.execute(
            "SELECT atk_lvl, heal_lvl, sup_lvl FROM players WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    if not row:
        return {"atk_lvl": 0, "heal_lvl": 0, "sup_lvl": 0}
    r = dict(row)
    return {
        "atk_lvl": int(r.get("atk_lvl") or 0),
        "heal_lvl": int(r.get("heal_lvl") or 0),
        "sup_lvl": int(r.get("sup_lvl") or 0),
    }


def _upgrade_card(user_id: int, card_key: str) -> tuple[bool, str]:
    cfg = CARD_UPGRADES.get(card_key)
    if not cfg:
        return False, "Loại thẻ nâng cấp không hợp lệ."

    levels = _get_card_levels(user_id)
    cur_lvl = levels[card_key]
    if cur_lvl >= MAX_CARD_UPGRADE_LEVEL:
        return False, f"**{cfg['icon']} {cfg['name']}** đã đạt cấp tối đa (**Lv.{MAX_CARD_UPGRADE_LEVEL}**)."

    cost = _upgrade_cost(card_key, cur_lvl)
    p = get_player_row(user_id)
    if int(p.get("coins") or 0) < cost:
        return False, f"Không đủ xu để nâng **{cfg['icon']} {cfg['name']}** (cần **`{cost:,}`** {COIN_EMOJI})."

    next_lvl = cur_lvl + 1
    with get_conn() as conn:
        _ensure_card_upgrade_cols(conn)
        conn.execute(
            f"UPDATE players SET coins = coins - ?, {card_key} = ? WHERE user_id = ?",
            (cost, next_lvl, user_id),
        )
        conn.commit()

    return True, f"Đã nâng **{cfg['icon']} {cfg['name']}** lên **Lv.{next_lvl}** (tốn **`{cost:,}`** {COIN_EMOJI})."


def _buy_coin_item(user_id: int, item_key: str) -> tuple[bool, str]:
    info = COIN_SHOP_ITEMS.get(item_key)
    if not info:
        return False, "Vật phẩm không tồn tại."
    price = int(info["price_coins"])
    p = get_player_row(user_id)
    if int(p["coins"]) < price:
        return False, f"Không đủ xu (cần **`{price:,}`** {COIN_EMOJI})."
    with get_conn() as conn:
        conn.execute("UPDATE players SET coins = coins - ? WHERE user_id = ?", (price, user_id))
        conn.commit()
    add_item(user_id, item_key, 1)
    return True, f"Đã mua **{info['icon']} {info['name']}** với giá **`{price:,}`** {COIN_EMOJI}."


def _buy_ready_buff(user_id: int, buff_key: str) -> tuple[bool, str]:
    info = READY_BUFF_ITEMS.get(buff_key)
    if not info:
        return False, "Món giải rượu không hợp lệ."
    price = int(info["price_coins"])
    p = get_player_row(user_id)
    if int(p["coins"]) < price:
        return False, f"Không đủ xu (cần **`{price:,}`** {COIN_EMOJI})."
    with get_conn() as conn:
        conn.execute("UPDATE players SET coins = coins - ? WHERE user_id = ?", (price, user_id))
        conn.commit()
    add_item(user_id, buff_key, 1)
    return True, f"Đã mua **{info['icon']} {info['name']}** (vào túi dùng khi cần)."


def _buy_decoration(user_id: int, deco_key: str) -> tuple[bool, str]:
    info = DOLLAR_DECORATIONS.get(deco_key)
    if not info:
        return False, "Danh hiệu/trang trí không tồn tại."
    ensure_player(user_id)
    with get_conn() as conn:
        owned = conn.execute(
            "SELECT 1 FROM decorations WHERE user_id = ? AND deco_key = ?",
            (user_id, deco_key),
        ).fetchone()
        if owned:
            return False, f"Bạn đã sở hữu **{info['icon']} {info['name']}** rồi."
        p = get_player_row(user_id)
        price = int(info["price_usd"])
        if int(p["dollars"]) < price:
            return False, f"Không đủ đô (cần **`{price:,}`** {BILL_EMOJI})."
        conn.execute("UPDATE players SET dollars = dollars - ? WHERE user_id = ?", (price, user_id))
        conn.execute(
            "INSERT INTO decorations (user_id, deco_key, equipped) VALUES (?, ?, 0)",
            (user_id, deco_key),
        )
        conn.commit()
    return True, f"Đã mở khóa **{info['icon']} {info['name']}**! Vào `/bag` để đeo."


def _craft_item(user_id: int, recipe_key: str) -> tuple[bool, str]:
    recipe = RECIPES.get(recipe_key)
    if not recipe:
        return False, "Công thức chế tạo không tồn tại."
    for mat_key, req_qty in recipe["materials"].items():
        if get_item_qty(user_id, mat_key) < int(req_qty):
            label = MATERIAL_LABELS.get(mat_key, mat_key)
            return False, f"Thiếu **{label}** (cần **`{req_qty}`**, đang có **`{get_item_qty(user_id, mat_key)}`**)."
    for mat_key, req_qty in recipe["materials"].items():
        add_item(user_id, mat_key, -int(req_qty))
    add_item(user_id, f"crafted_{recipe_key}", 1)
    return True, f"Chế tạo thành công **{recipe['icon']} {recipe['name']}**! Vào `/bag` để sử dụng."


def _get_tab_entries(user_id: int, tab: str) -> list[tuple[str, str, str, str]]:
    """Trả về danh sách (key, title_line, desc_line, emoji) cho từng tab."""
    if tab == "coins":
        return [
            (
                k,
                f"• {v['icon']} **{v['name']}** — **`{int(v['price_coins']):,}`** {COIN_EMOJI}",
                f"  *{v['desc']}*",
                v["icon"],
            )
            for k, v in COIN_SHOP_ITEMS.items()
        ]
    if tab == "buffs":
        return [
            (
                k,
                f"• {v['icon']} **{v['name']}** — **`{int(v['price_coins']):,}`** {COIN_EMOJI}",
                f"  *{v['desc']}*",
                v["icon"],
            )
            for k, v in READY_BUFF_ITEMS.items()
        ]
    if tab == "decor":
        return [
            (
                k,
                f"• {v['icon']} **{v['name']}** — **`{int(v['price_usd']):,}`** {BILL_EMOJI}",
                f"  *{v['desc']}*",
                v["icon"],
            )
            for k, v in DOLLAR_DECORATIONS.items()
        ]
    if tab == "upgrade":
        lvls = _get_card_levels(user_id)
        entries = []
        for k, cfg in CARD_UPGRADES.items():
            cur_l = lvls[k]
            if cur_l >= MAX_CARD_UPGRADE_LEVEL:
                cost_txt = "**MAX**"
            else:
                cost_txt = f"**`{_upgrade_cost(k, cur_l):,}`** {COIN_EMOJI}"
            entries.append(
                (
                    k,
                    f"• {cfg['icon']} **{cfg['name']}** *(Lv.{cur_l}/{MAX_CARD_UPGRADE_LEVEL})* — {cost_txt}",
                    f"  *{cfg['desc']}*",
                    cfg["icon"],
                )
            )
        return entries

    # tab == "craft"
    entries = []
    for k, v in RECIPES.items():
        req = ", ".join(f"`{q}x` {MATERIAL_LABELS.get(mk, mk)}" for mk, q in v["materials"].items())
        entries.append(
            (
                k,
                f"• {v['icon']} **{v['name']}** — {req}",
                f"  *{v['desc']}*",
                v["icon"],
            )
        )
    return entries


def _total_pages_for_tab(user_id: int, tab: str) -> int:
    total = len(_get_tab_entries(user_id, tab))
    return max(1, math.ceil(total / ITEMS_PER_PAGE))


def _build_store_embed(user: discord.abc.User, tab: str, page: int = 1) -> discord.Embed:
    p = get_player_row(user.id)
    entries = _get_tab_entries(user.id, tab)
    total_pages = max(1, math.ceil(len(entries) / ITEMS_PER_PAGE))
    safe_page = max(1, min(total_pages, page))
    start = (safe_page - 1) * ITEMS_PER_PAGE
    page_items = entries[start : start + ITEMS_PER_PAGE]

    header = (
        f"Số dư: **`{int(p['coins']):,}`** {COIN_EMOJI} • **`{int(p['dollars']):,}`** {BILL_EMOJI}\n"
        f"{DIVIDER}\n\n"
    )

    color_map = {
        "coins": discord.Color.gold(),
        "buffs": discord.Color.teal(),
        "decor": discord.Color.purple(),
        "craft": discord.Color.orange(),
        "upgrade": discord.Color.brand_red(),
    }
    title_map = {
        "coins": "🛒 CỬA HÀNG XU — HẠT GIỐNG & CÔNG CỤ",
        "buffs": "🍹 QUẦY GIẢI RƯỢU FEMME",
        "decor": "👑 DANH HIỆU & TRANG TRÍ ($)",
        "craft": "⚗️ BÀN CHẾ TẠO NGUYÊN LIỆU",
        "upgrade": "🃏 NÂNG CẤP THẺ CÔNG • THỦ • TRỢ",
    }

    embed = discord.Embed(
        title=title_map.get(tab, "🛒 CỬA HÀNG QUẦY FEMME"),
        color=color_map.get(tab, discord.Color.gold()),
    )

    if page_items:
        body = "\n\n".join(f"{t_line}\n{d_line}" for _, t_line, d_line, _ in page_items)
    else:
        body = "*Chưa có vật phẩm nào trong mục này.*"

    embed.description = header + body
    embed.set_footer(text=f"Trang {safe_page}/{total_pages} • Tối đa {ITEMS_PER_PAGE} mục/trang")
    return embed


class StoreView(discord.ui.View):
    def __init__(self, owner: discord.User, tab: str = "coins", page: int = 1):
        super().__init__(timeout=180)
        self.owner = owner
        self.tab = tab if tab in TAB_META else "coins"
        entries = _get_tab_entries(owner.id, self.tab)
        total_pages = max(1, math.ceil(len(entries) / ITEMS_PER_PAGE))
        self.page = max(1, min(total_pages, page))
        self._rebuild_components(entries, total_pages)

    def _rebuild_components(self, entries: list[tuple[str, str, str, str]], total_pages: int):
        self.clear_items()

        start = (self.page - 1) * ITEMS_PER_PAGE
        page_slice = entries[start : start + ITEMS_PER_PAGE]

        if page_slice:
            placeholders = {
                "coins": "Chọn vật phẩm Xu để mua...",
                "buffs": "Chọn món giải rượu để mua...",
                "decor": "Chọn trang trí / danh hiệu ($)...",
                "craft": "Chọn công thức để chế tạo...",
                "upgrade": "Chọn thẻ Công / Thủ / Trợ để nâng cấp...",
            }
            opts = [
                discord.SelectOption(
                    label=discord.utils.remove_markdown(t_line)[:95],
                    value=key,
                    emoji=emo,
                    description=discord.utils.remove_markdown(d_line).strip()[:95] or None,
                )
                for key, t_line, d_line, emo in page_slice
            ]
            sel = discord.ui.Select(
                placeholder=placeholders.get(self.tab, "Chọn mục..."),
                options=opts,
                row=0,
            )
            sel.callback = self._on_select_action
            self.add_item(sel)

        # Hàng 1: Phân trang
        btn_prev = discord.ui.Button(
            label="Trang trước",
            emoji="◀️",
            style=discord.ButtonStyle.secondary,
            disabled=(self.page <= 1),
            row=1,
        )
        btn_prev.callback = self._on_prev_page
        self.add_item(btn_prev)

        btn_page = discord.ui.Button(
            label=f"Trang {self.page}/{total_pages}",
            style=discord.ButtonStyle.secondary,
            disabled=True,
            row=1,
        )
        self.add_item(btn_page)

        btn_next = discord.ui.Button(
            label="Trang sau",
            emoji="▶️",
            style=discord.ButtonStyle.secondary,
            disabled=(self.page >= total_pages),
            row=1,
        )
        btn_next.callback = self._on_next_page
        self.add_item(btn_next)

        # Hàng 2: Các tab chức năng
        for idx, (tab_key, meta) in enumerate(TAB_META.items()):
            is_cur = tab_key == self.tab
            btn = discord.ui.Button(
                label=meta["label"],
                emoji=meta["emoji"],
                style=discord.ButtonStyle.primary if is_cur else discord.ButtonStyle.secondary,
                disabled=is_cur,
                row=2 if idx < 3 else 3,
            )
            btn.callback = self._make_tab_callback(tab_key)
            self.add_item(btn)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner.id:
            await interaction.response.send_message(
                "Dùng `/store` hoặc `/craft` để mở cửa hàng của bạn.",
                ephemeral=True,
            )
            return False
        return True

    async def _refresh_view(self, interaction: discord.Interaction, msg: str | None = None, ok: bool = True):
        new_view = StoreView(self.owner, tab=self.tab, page=self.page)
        await interaction.response.edit_message(
            embed=_build_store_embed(interaction.user, self.tab, self.page),
            view=new_view,
        )
        if msg is not None:
            await interaction.followup.send(("✅ " if ok else "❌ ") + msg, ephemeral=True)

    async def _on_select_action(self, interaction: discord.Interaction):
        chosen = interaction.data["values"][0]
        if self.tab == "coins":
            ok, msg = _buy_coin_item(interaction.user.id, chosen)
        elif self.tab == "buffs":
            ok, msg = _buy_ready_buff(interaction.user.id, chosen)
        elif self.tab == "decor":
            ok, msg = _buy_decoration(interaction.user.id, chosen)
        elif self.tab == "upgrade":
            ok, msg = _upgrade_card(interaction.user.id, chosen)
        else:
            ok, msg = _craft_item(interaction.user.id, chosen)

        await self._refresh_view(interaction, msg=msg, ok=ok)

    async def _on_prev_page(self, interaction: discord.Interaction):
        if self.page > 1:
            self.page -= 1
        await self._refresh_view(interaction)

    async def _on_next_page(self, interaction: discord.Interaction):
        total_pages = _total_pages_for_tab(interaction.user.id, self.tab)
        if self.page < total_pages:
            self.page += 1
        await self._refresh_view(interaction)

    def _make_tab_callback(self, tab_key: str):
        async def callback(interaction: discord.Interaction):
            self.tab = tab_key
            self.page = 1
            await self._refresh_view(interaction)

        return callback


class StoreCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_db()

    @discord.app_commands.command(name="store", description="Mở cửa hàng Xu, giải rượu, danh hiệu ($) và nâng cấp thẻ")
    async def store_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=_build_store_embed(interaction.user, "coins", 1),
            view=StoreView(interaction.user, "coins", 1),
        )

    @discord.app_commands.command(name="shop", description="Lối tắt mở cửa hàng của Femme")
    async def shop_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=_build_store_embed(interaction.user, "coins", 1),
            view=StoreView(interaction.user, "coins", 1),
        )

    @discord.app_commands.command(name="craft", description="Chế tạo vật phẩm buff từ nguyên liệu thu thập")
    async def craft_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            embed=_build_store_embed(interaction.user, "craft", 1),
            view=StoreView(interaction.user, "craft", 1),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(StoreCog(bot))