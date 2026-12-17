import math
import time
import sqlite3
import discord
from discord.ext import commands

try:
    from femme_expansion import (
        DOLLAR_DECORATIONS,
        MATERIAL_LABELS,
        READY_BUFF_ITEMS,
        RECIPES,
        SEED_SHOP_ITEMS,
        TOOL_SHOP_ITEMS,
        add_item,
        ensure_player,
        execute_fish,
        execute_mine,
        execute_use_buff,
        get_conn,
        get_item_qty,
        get_player_row,
        init_expansion_db,
    )
except ImportError:
    from mining_feature import (
        DOLLAR_DECORATIONS,
        MATERIAL_LABELS,
        READY_BUFF_ITEMS,
        RECIPES,
        SEED_SHOP_ITEMS,
        TOOL_SHOP_ITEMS,
        add_item,
        ensure_player,
        execute_fish,
        execute_mine,
        execute_use_buff,
        get_conn,
        get_item_qty,
        get_player_row,
        init_expansion_db,
    )

MAX_GROWTH_REDUCTION_SEC = 30 * 60
MAX_HARVEST_MULTIPLIER = 2.0
MAX_FARM_PLOTS = 4


def _format_duration(seconds: int) -> str:
    sec = max(0, int(seconds))
    if sec == 0:
        return "0s"
    mins, rem_sec = divmod(sec, 60)
    hours, rem_mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}g {rem_mins}p {rem_sec}s"
    if mins > 0:
        return f"{mins}p {rem_sec}s"
    return f"{rem_sec}s"


def _make_bar(current: int, maximum: int, width: int = 10) -> str:
    safe_max = max(1, int(maximum))
    safe_cur = max(0, min(safe_max, int(current)))
    filled = int(round((safe_cur / safe_max) * width))
    filled = max(0, min(width, filled))
    return f"`[{'▓' * filled}{'░' * (width - filled)}]`"


class GatheringStore:

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._ensure_tables()

    def _ensure_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS inventory (
                    user_id INTEGER NOT NULL,
                    item_key TEXT NOT NULL,
                    quantity INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, item_key)
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS decorations (
                    user_id INTEGER NOT NULL,
                    deco_key TEXT NOT NULL,
                    equipped INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, deco_key)
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS farm_plots (
                    user_id INTEGER NOT NULL,
                    plot_idx INTEGER NOT NULL,
                    seed_key TEXT NOT NULL,
                    planted_at REAL NOT NULL DEFAULT 0,
                    ready_at REAL NOT NULL,
                    watered INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, plot_idx)
                )
            """)

    def get_inv_map(self, user_id: int) -> dict[str, int]:
        ensure_player(user_id)
        rows = self.conn.execute(
            "SELECT item_key, quantity FROM inventory WHERE user_id = ? AND quantity > 0",
            (user_id,),
        ).fetchall()
        return {r["item_key"]: int(r["quantity"]) for r in rows}

    def add_inv_item(self, user_id: int, item_key: str, delta: int):
        add_item(user_id, item_key, delta)

    def get_best_hoe(self, inv: dict[str, int]) -> dict:
        best = {"tier": 0, "name": "Tay Không (Bậc 0)", "mult": 1.0}
        for k, cfg in TOOL_SHOP_ITEMS.items():
            if k.startswith("hoe_") and inv.get(k, 0) > 0:
                tier = int(cfg.get("tier", 0))
                if tier > best["tier"]:
                    best = {
                        "tier": tier,
                        "name": cfg["name"],
                        "mult": min(MAX_HARVEST_MULTIPLIER, float(cfg.get("mult", 1.0))),
                    }
        return best

    def get_best_watering_can(self, inv: dict[str, int]) -> dict:
        best = {"tier": 0, "name": "Bình Thường (Bậc 0)", "reduce_sec": 3 * 60}
        for k, cfg in TOOL_SHOP_ITEMS.items():
            if k.startswith("watering_can_") and inv.get(k, 0) > 0:
                tier = int(cfg.get("tier", 0))
                if tier > best["tier"]:
                    best = {
                        "tier": tier,
                        "name": cfg["name"],
                        "reduce_sec": min(MAX_GROWTH_REDUCTION_SEC, int(cfg.get("reduce_sec", 0))),
                    }
        return best

    def get_farm_plots(self, user_id: int) -> dict[int, dict]:
        self._ensure_tables()
        rows = self.conn.execute(
            """
            SELECT plot_idx, seed_key, planted_at, ready_at, watered
            FROM farm_plots WHERE user_id = ?
            ORDER BY plot_idx ASC
            """,
            (user_id,),
        ).fetchall()
        return {int(r["plot_idx"]): dict(r) for r in rows}

    def plant_seed(self, user_id: int, plot_idx: int, seed_key: str) -> tuple[bool, str]:
        if plot_idx < 0 or plot_idx >= MAX_FARM_PLOTS:
            return False, "Ô trồng cây không hợp lệ."
        cfg = SEED_SHOP_ITEMS.get(seed_key)
        if not cfg:
            return False, "Hạt giống không hợp lệ."
        inv = self.get_inv_map(user_id)
        if inv.get(seed_key, 0) <= 0:
            return False, f"Bạn không có **{cfg['name']}** trong túi."
        plots = self.get_farm_plots(user_id)
        if plot_idx in plots:
            return False, f"**Ô #{plot_idx + 1}** đang có cây, hãy thu hoạch trước."
        now = time.time()
        grow_sec = int(cfg["grow_seconds"])
        ready_at = now + grow_sec
        self.add_inv_item(user_id, seed_key, -1)
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO farm_plots (user_id, plot_idx, seed_key, planted_at, ready_at, watered)
                VALUES (?, ?, ?, ?, ?, 0)
                ON CONFLICT(user_id, plot_idx) DO UPDATE SET
                    seed_key = excluded.seed_key,
                    planted_at = excluded.planted_at,
                    ready_at = excluded.ready_at,
                    watered = 0
                """,
                (user_id, plot_idx, seed_key, now, ready_at),
            )
        return True, f"Đã gieo **{cfg['name']}** vào **Ô #{plot_idx + 1}** (chín sau **{_format_duration(grow_sec)}**)."

    def water_plot(self, user_id: int, plot_idx: int) -> tuple[bool, str]:
        plots = self.get_farm_plots(user_id)
        plot = plots.get(plot_idx)
        if not plot:
            return False, f"**Ô #{plot_idx + 1}** đang trống."
        now = time.time()
        rem = max(0.0, float(plot["ready_at"]) - now)
        if rem <= 0:
            return False, f"Cây ở **Ô #{plot_idx + 1}** đã chín rồi, hãy thu hoạch!"
        if int(plot.get("watered") or 0) == 1:
            return False, f"**Ô #{plot_idx + 1}** đã được tưới nước trong chu kỳ này rồi."
        inv = self.get_inv_map(user_id)
        can = self.get_best_watering_can(inv)
        reduce_sec = min(MAX_GROWTH_REDUCTION_SEC, int(can["reduce_sec"]), int(math.ceil(rem)))
        new_ready_at = max(now, float(plot["ready_at"]) - reduce_sec)
        with self.conn:
            self.conn.execute(
                "UPDATE farm_plots SET ready_at = ?, watered = 1 WHERE user_id = ? AND plot_idx = ?",
                (new_ready_at, user_id, plot_idx),
            )
        return True, f"Dùng **{can['name']}** tưới **Ô #{plot_idx + 1}**, giảm **{_format_duration(reduce_sec)}** thời gian lớn!"

    def harvest_plot(self, user_id: int, plot_idx: int) -> tuple[bool, str]:
        plots = self.get_farm_plots(user_id)
        plot = plots.get(plot_idx)
        if not plot:
            return False, f"**Ô #{plot_idx + 1}** đang trống."
        now = time.time()
        rem = max(0.0, float(plot["ready_at"]) - now)
        if rem > 0:
            return False, f"Cây ở **Ô #{plot_idx + 1}** chưa chín (còn **{_format_duration(int(math.ceil(rem)))}**)."
        cfg = SEED_SHOP_ITEMS.get(plot["seed_key"])
        if not cfg:
            with self.conn:
                self.conn.execute("DELETE FROM farm_plots WHERE user_id = ? AND plot_idx = ?", (user_id, plot_idx))
            return False, "Dữ liệu hạt giống cũ đã được dọn."
        inv = self.get_inv_map(user_id)
        hoe = self.get_best_hoe(inv)
        mult = min(MAX_HARVEST_MULTIPLIER, float(hoe["mult"]))
        base_yield = int(cfg["base_yield"])
        harvested = max(1, int(round(base_yield * mult)))
        mat_key = cfg["material_key"]
        mat_name = cfg["material_name"]
        self.add_inv_item(user_id, mat_key, harvested)
        with self.conn:
            self.conn.execute("DELETE FROM farm_plots WHERE user_id = ? AND plot_idx = ?", (user_id, plot_idx))
        return True, f"Thu hoạch **Ô #{plot_idx + 1}**: nhận **`+{harvested}` {mat_name}** (Cuốc `{hoe['name']}` ×`{mult:.2f}`)."

    def harvest_all_ready(self, user_id: int) -> tuple[int, str]:
        plots = self.get_farm_plots(user_id)
        now = time.time()
        ready_indices = [idx for idx, p in plots.items() if float(p["ready_at"]) <= now]
        if not ready_indices:
            return 0, "Chưa có ô nào chín để thu hoạch."
        total_qty = 0
        mat_label = "🌿 Lá Thảo Mộc"
        for idx in ready_indices:
            ok, _ = self.harvest_plot(user_id, idx)
            if ok:
                cfg = SEED_SHOP_ITEMS.get(plots[idx]["seed_key"])
                if cfg:
                    inv = self.get_inv_map(user_id)
                    hoe = self.get_best_hoe(inv)
                    mult = min(MAX_HARVEST_MULTIPLIER, float(hoe["mult"]))
                    total_qty += max(1, int(round(int(cfg["base_yield"]) * mult)))
                    mat_label = cfg["material_name"]
        return len(ready_indices), f"Đã thu hoạch **`{len(ready_indices)}`** ô, nhận tổng **`+{total_qty}` {mat_label}**!"


class PlantHubView(discord.ui.View):

    def __init__(
        self,
        owner: discord.User,
        store: GatheringStore,
        section: str = "grid",
        selected_plot: int = 0,
        selected_seed: str | None = None,
    ):
        super().__init__(timeout=240)
        self.owner = owner
        self.store = store
        self.section = section
        self.selected_plot = max(0, min(MAX_FARM_PLOTS - 1, selected_plot))
        self.selected_seed = selected_seed
        self.status_msg = "Chọn ô đất (0–3), chọn hạt giống, tưới nước hoặc thu hoạch."
        self.refresh_ui()

    def _plot_progress(self, plot: dict, now: float) -> tuple[int, int, int]:
        cfg = SEED_SHOP_ITEMS.get(plot["seed_key"], {})
        total_sec = max(1, int(cfg.get("grow_seconds") or 30 * 60))
        ready_at = float(plot["ready_at"])
        rem = max(0.0, ready_at - now)
        elapsed = max(0.0, total_sec - rem)
        pct = 100 if rem <= 0 else max(0, min(99, int((elapsed / total_sec) * 100)))
        return pct, int(math.ceil(rem)), total_sec

    def _format_grid_summary(self) -> str:
        plots = self.store.get_farm_plots(self.owner.id)
        now = time.time()
        rows_txt = []
        for idx in range(MAX_FARM_PLOTS):
            marker = "👉 " if idx == self.selected_plot else ""
            plot = plots.get(idx)
            if not plot:
                rows_txt.append(f"{marker}**Ô #{idx + 1}:** ⬜ *Đất trống*")
                continue
            cfg = SEED_SHOP_ITEMS.get(plot["seed_key"], {"name": plot["seed_key"]})
            pct, rem_sec, _ = self._plot_progress(plot, now)
            bar = _make_bar(pct, 100, width=8)
            water_tag = "💧 Đã tưới" if int(plot.get("watered") or 0) else "🏜️ Chưa tưới"
            if rem_sec <= 0:
                rows_txt.append(f"{marker}**Ô #{idx + 1}:** ✅ **{cfg['name']}** — **Chín (`100%`)** • {water_tag}")
            else:
                rows_txt.append(
                    f"{marker}**Ô #{idx + 1}:** {cfg['name']} — {bar} **`{pct}%`** *(còn {_format_duration(rem_sec)})* • {water_tag}"
                )
        return "\n\n".join(rows_txt)

    def build_embed(self) -> discord.Embed:
        inv = self.store.get_inv_map(self.owner.id)
        hoe = self.store.get_best_hoe(inv)
        can = self.store.get_best_watering_can(inv)
        seed_counts = [
            f"{cfg['name']}: **`{inv.get(k, 0)}`**"
            for k, cfg in SEED_SHOP_ITEMS.items()
            if inv.get(k, 0) > 0
        ]
        seeds_line = ", ".join(seed_counts) if seed_counts else "*Hết hạt giống (mua tại `/store`)*"

        embed = discord.Embed(
            title=f"🌱 PLANT HUB  •  {self.owner.display_name}",
            description=(
                f"🛠️ **Cuốc:** `{hoe['name']}` (`×{hoe['mult']:.2f}`)  •  "
                f"🚿 **Bình tưới:** `{can['name']}` (`-{_format_duration(can['reduce_sec'])}`)\n"
                f"🌾 **Hạt giống:** {seeds_line}\n"
                f"────────────────────────\n"
                f"{self._format_grid_summary()}\n"
                f"────────────────────────\n"
                f"💬 *{self.status_msg}*"
            ),
            color=discord.Color.green(),
        )
        return embed

    def refresh_ui(self):
        self.clear_items()
        for idx in range(MAX_FARM_PLOTS):
            btn = discord.ui.Button(
                label=f"Ô #{idx + 1}",
                style=discord.ButtonStyle.primary if idx == self.selected_plot else discord.ButtonStyle.secondary,
                row=0,
            )
            btn.callback = self.make_select_plot_callback(idx)
            self.add_item(btn)

        inv = self.store.get_inv_map(self.owner.id)
        owned_seeds = [(k, cfg) for k, cfg in SEED_SHOP_ITEMS.items() if inv.get(k, 0) > 0]
        if owned_seeds:
            if self.selected_seed not in [k for k, _ in owned_seeds]:
                self.selected_seed = owned_seeds[0][0]
            opts = [
                discord.SelectOption(
                    label=f"{cfg['name']} (Có: {inv.get(k, 0)})"[:100],
                    value=k,
                    description=cfg["desc"][:100],
                    default=(k == self.selected_seed),
                )
                for k, cfg in owned_seeds
            ]
            sel = discord.ui.Select(placeholder="🌱 Chọn hạt giống để gieo...", options=opts, row=1)
            sel.callback = self.on_select_seed
            self.add_item(sel)

        btn_plant = discord.ui.Button(
            label="Gieo hạt",
            style=discord.ButtonStyle.success,
            emoji="🌱",
            disabled=not owned_seeds,
            row=2,
        )
        btn_plant.callback = self.on_plant
        self.add_item(btn_plant)

        btn_water = discord.ui.Button(
            label="Tưới nước",
            style=discord.ButtonStyle.primary,
            emoji="💧",
            row=2,
        )
        btn_water.callback = self.on_water
        self.add_item(btn_water)

        btn_harvest = discord.ui.Button(
            label="Thu hoạch ô",
            style=discord.ButtonStyle.success,
            emoji="🧺",
            row=2,
        )
        btn_harvest.callback = self.on_harvest
        self.add_item(btn_harvest)

        btn_harvest_all = discord.ui.Button(
            label="Thu hoạch tất cả",
            style=discord.ButtonStyle.secondary,
            emoji="🌾",
            row=3,
        )
        btn_harvest_all.callback = self.on_harvest_all
        self.add_item(btn_harvest_all)

        btn_refresh = discord.ui.Button(
            label="Làm mới",
            style=discord.ButtonStyle.secondary,
            emoji="🔄",
            row=3,
        )
        btn_refresh.callback = self.on_refresh
        self.add_item(btn_refresh)

    def make_select_plot_callback(self, plot_idx: int):
        async def cb(interaction: discord.Interaction):
            self.selected_plot = plot_idx
            self.status_msg = f"Đã chọn **Ô #{plot_idx + 1}**."
            self.refresh_ui()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
        return cb

    async def on_select_seed(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values") or []
        if vals:
            self.selected_seed = vals[0]
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_plant(self, interaction: discord.Interaction):
        if not self.selected_seed:
            self.status_msg = "Không có hạt giống nào để gieo."
        else:
            ok, msg = self.store.plant_seed(self.owner.id, self.selected_plot, self.selected_seed)
            self.status_msg = ("✅ " if ok else "❌ ") + msg
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_water(self, interaction: discord.Interaction):
        ok, msg = self.store.water_plot(self.owner.id, self.selected_plot)
        self.status_msg = ("✅ " if ok else "❌ ") + msg
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_harvest(self, interaction: discord.Interaction):
        ok, msg = self.store.harvest_plot(self.owner.id, self.selected_plot)
        self.status_msg = ("✅ " if ok else "❌ ") + msg
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_harvest_all(self, interaction: discord.Interaction):
        cnt, msg = self.store.harvest_all_ready(self.owner.id)
        self.status_msg = ("✅ " if cnt > 0 else "ℹ️ ") + msg
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_refresh(self, interaction: discord.Interaction):
        self.status_msg = "Đã cập nhật tiến độ các ô trồng cây."
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner.id:
            await interaction.response.send_message("Gõ `/plant` để mở vườn của riêng bạn!", ephemeral=True)
            return False
        return True


class GatheringHubCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_expansion_db()
        if not hasattr(bot, "gathering_store"):
            bot.gathering_store = GatheringStore(get_conn())

    @discord.app_commands.command(name="mine", description="Đào đá khoáng thô nhận nguyên liệu chế tạo buff")
    async def mine_command(self, interaction: discord.Interaction):
        ok, msg = execute_mine(interaction.user.id)
        await interaction.response.send_message(("✅ " if ok else "❌ ") + msg, ephemeral=not ok)

    @discord.app_commands.command(name="fish", description="Câu cá sông và vảy cá nhận nguyên liệu chế tạo buff")
    async def fish_command(self, interaction: discord.Interaction):
        ok, msg = execute_fish(interaction.user.id)
        await interaction.response.send_message(("✅ " if ok else "❌ ") + msg, ephemeral=not ok)

    @discord.app_commands.command(name="use_buff", description="Kích hoạt vật phẩm buff giảm độ say cho ván /drunk tiếp theo")
    @discord.app_commands.describe(item_key="Mã vật phẩm buff trong túi (ví dụ: rb_01, herbal_tea)")
    async def use_buff_command(self, interaction: discord.Interaction, item_key: str):
        ok, msg = execute_use_buff(interaction.user.id, item_key.strip())
        await interaction.response.send_message(("✅ " if ok else "❌ ") + msg, ephemeral=not ok)


async def setup(bot: commands.Bot):
    init_expansion_db()
    await bot.add_cog(GatheringHubCog(bot))
