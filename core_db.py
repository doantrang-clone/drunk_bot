import sqlite3

DB_PATH = "drunk_game.db"
COIN_EMOJI = "<a:Cat_coins:1581959418613080095>"
BILL_EMOJI = "💵"
EXCHANGE_RATE = 1000
MAX_FARM_PLOTS = 4
MAX_GROWTH_REDUCTION_SEC = 30 * 60
MAX_HARVEST_MULTIPLIER = 2.0
MINE_COOLDOWN_SECONDS = 10 * 60
MINE_TREASURE_MIN_XU = 50
MINE_TREASURE_MAX_XU = 500

SEED_SHOP_ITEMS = {
    "seed_herb_t1": {
        "icon": "🌱",
        "name": "Hạt Thảo Mộc Non (Bậc 1)",
        "price_coins": 40,
        "grow_seconds": 30 * 60,
        "base_yield": 2,
        "material_key": "herb_leaf",
        "material_name": "🌿 Lá Thảo Mộc",
        "desc": "30p • Sản lượng gốc 2 Lá Thảo Mộc.",
    },
    "seed_herb_t2": {
        "icon": "🍀",
        "name": "Hạt Thảo Mộc Linh (Bậc 2)",
        "price_coins": 90,
        "grow_seconds": 45 * 60,
        "base_yield": 4,
        "material_key": "herb_leaf",
        "material_name": "🌿 Lá Thảo Mộc",
        "desc": "45p • Sản lượng gốc 4 Lá Thảo Mộc.",
    },
    "seed_herb_t3": {
        "icon": "🌾",
        "name": "Hạt Thảo Mộc Cổ (Bậc 3)",
        "price_coins": 160,
        "grow_seconds": 65 * 60,
        "base_yield": 7,
        "material_key": "herb_leaf",
        "material_name": "🌿 Lá Thảo Mộc",
        "desc": "65p • Sản lượng gốc 7 Lá Thảo Mộc.",
    },
    "seed_herb_t4": {
        "icon": "🌺",
        "name": "Hạt Thảo Mộc Thần (Bậc 4)",
        "price_coins": 260,
        "grow_seconds": 90 * 60,
        "base_yield": 11,
        "material_key": "herb_leaf",
        "material_name": "🌿 Lá Thảo Mộc",
        "desc": "90p • Sản lượng gốc 11 Lá Thảo Mộc.",
    },
}

TOOL_SHOP_ITEMS = {
    "hoe_t1": {"icon": "🪵", "name": "Cuốc Gỗ (Bậc 1)", "price_coins": 60, "tier": 1, "mult": 1.15, "desc": "Nhân sản lượng thu hoạch x1.15."},
    "hoe_t2": {"icon": "🥉", "name": "Cuốc Đồng (Bậc 2)", "price_coins": 140, "tier": 2, "mult": 1.35, "desc": "Nhân sản lượng thu hoạch x1.35."},
    "hoe_t3": {"icon": "⚙️", "name": "Cuốc Sắt (Bậc 3)", "price_coins": 260, "tier": 3, "mult": 1.60, "desc": "Nhân sản lượng thu hoạch x1.60."},
    "hoe_t4": {"icon": "🥈", "name": "Cuốc Bạc (Bậc 4)", "price_coins": 420, "tier": 4, "mult": 1.85, "desc": "Nhân sản lượng thu hoạch x1.85."},
    "hoe_t5": {"icon": "✨", "name": "Cuốc Thần (Bậc 5)", "price_coins": 650, "tier": 5, "mult": 2.00, "desc": "Nhân sản lượng thu hoạch x2.00 (tối đa)."},
    "watering_can_t1": {"icon": "🚿", "name": "Bình Tưới Nhỏ (Bậc 1)", "price_coins": 60, "tier": 1, "reduce_sec": 6 * 60, "desc": "Giảm 6p thời gian lớn khi tưới."},
    "watering_can_t2": {"icon": "💦", "name": "Bình Tưới Đồng (Bậc 2)", "price_coins": 140, "tier": 2, "reduce_sec": 12 * 60, "desc": "Giảm 12p thời gian lớn khi tưới."},
    "watering_can_t3": {"icon": "⛲", "name": "Bình Tưới Sắt (Bậc 3)", "price_coins": 260, "tier": 3, "reduce_sec": 18 * 60, "desc": "Giảm 18p thời gian lớn khi tưới."},
    "watering_can_t4": {"icon": "💧", "name": "Bình Tưới Bạc (Bậc 4)", "price_coins": 420, "tier": 4, "reduce_sec": 24 * 60, "desc": "Giảm 24p thời gian lớn khi tưới."},
    "watering_can_t5": {"icon": "🌊", "name": "Bình Tưới Thần (Bậc 5)", "price_coins": 650, "tier": 5, "reduce_sec": MAX_GROWTH_REDUCTION_SEC, "desc": "Giảm 30p thời gian lớn khi tưới (tối đa)."},
    "pickaxe_t1": {"icon": "⛏️", "name": "Cuốc Đào Đá [Bậc 1]", "price_coins": 120, "tier": 1, "mine_min": 1, "mine_max": 3, "mine_cd": MINE_COOLDOWN_SECONDS, "gem_chance": 0.15, "treasure_chance": 0.25, "desc": "Đào 1-3 Đá Khoáng Thô • 15% ra Vảy Cá • 25% rương xu."},
    "pickaxe_t2": {"icon": "🔨", "name": "Cuốc Thép Gia Cố [Bậc 2]", "price_coins": 280, "tier": 2, "mine_min": 2, "mine_max": 5, "mine_cd": MINE_COOLDOWN_SECONDS, "gem_chance": 0.35, "treasure_chance": 0.34, "desc": "Đào 2-5 Đá • 35% ra Vảy Cá • 34% rương xu."},
    "pickaxe_t3": {"icon": "🪓", "name": "Cuốc Mỏ Tinh Anh [Bậc 3]", "price_coins": 560, "tier": 3, "mine_min": 4, "mine_max": 8, "mine_cd": MINE_COOLDOWN_SECONDS, "gem_chance": 0.60, "treasure_chance": 0.45, "desc": "Đào 4-8 Đá • 60% ra Vảy Cá • 45% rương xu."},
    "fishing_rod_t1": {"icon": "🎣", "name": "Cần Câu Tre [Bậc 1]", "price_coins": 120, "fish_min": 1, "fish_max": 2, "fish_cd": 15, "scale_chance": 0.50, "desc": "Câu 1-2 Cá Sông (15s), 50% ra Vảy Cá."},
    "fishing_rod_t2": {"icon": "🪝", "name": "Cần Câu Trúc Tím [Bậc 2]", "price_coins": 280, "fish_min": 2, "fish_max": 4, "fish_cd": 12, "scale_chance": 0.75, "desc": "Câu 2-4 Cá Sông (12s), 75% ra Vảy Cá."},
    "fishing_rod_t3": {"icon": "🔱", "name": "Cần Câu Thủy Triều [Bậc 3]", "price_coins": 560, "fish_min": 3, "fish_max": 6, "fish_cd": 10, "scale_chance": 1.00, "desc": "Câu 3-6 Cá Sông (10s), luôn kèm +1 Vảy Cá."},
    "bait_t1": {"icon": "🪱", "name": "Mồi Câu Thơm [Bậc 1]", "price_coins": 40, "bait_fish_bonus": 1, "bait_scale_bonus": 1, "desc": "+1 Cá Sông và +1 Vảy Cá khi câu."},
    "bait_t2": {"icon": "🦐", "name": "Mồi Tôm Tươi [Bậc 2]", "price_coins": 95, "bait_fish_bonus": 2, "bait_scale_bonus": 1, "desc": "+2 Cá Sông và +1 Vảy Cá khi câu."},
    "bait_t3": {"icon": "🦑", "name": "Mồi Mực Phát Sáng [Bậc 3]", "price_coins": 190, "bait_fish_bonus": 3, "bait_scale_bonus": 2, "desc": "+3 Cá Sông và +2 Vảy Cá khi câu."},
}

COIN_SHOP_ITEMS = {**SEED_SHOP_ITEMS, **TOOL_SHOP_ITEMS}

READY_BUFF_ITEMS = {
    "rb_01": {"icon": "🧊", "name": "Đá Viên Thanh Khiết", "price_coins": 120, "buff_reduce": 25, "desc": "Giảm 25 điểm say cho /drunk."},
    "rb_02": {"icon": "🍋", "name": "Chanh Muối Giải Rượu", "price_coins": 140, "buff_reduce": 28, "desc": "Giảm 28 điểm say cho /drunk."},
    "rb_03": {"icon": "🥥", "name": "Nước Dừa Xiêm Mát Lạnh", "price_coins": 160, "buff_reduce": 30, "desc": "Giảm 30 điểm say cho /drunk."},
    "rb_04": {"icon": "🍯", "name": "Mật Ong Rừng Nguyên Chất", "price_coins": 180, "buff_reduce": 32, "desc": "Giảm 32 điểm say cho /drunk."},
    "rb_05": {"icon": "🫚", "name": "Gừng Hầm Giải Cảm", "price_coins": 200, "buff_reduce": 35, "desc": "Giảm 35 điểm say cho /drunk."},
}

DOLLAR_DECORATIONS = {
    "femme_crown": {"icon": "👑", "name": "Vương Miện Femme Vàng", "price_usd": 1000, "desc": "Trang trí vương miện kế bên tên."},
    "velvet_chalice": {"icon": "🍷", "name": "Ly Nhung Đỏ Huyền Bí", "price_usd": 1500, "desc": "Trang trí ly nhung đỏ kế bên tên."},
    "astral_lantern": {"icon": "🏮", "name": "Đèn Lồng Đêm Khuya", "price_usd": 2500, "desc": "Trang trí đèn lồng đêm khuya kế bên tên."},
    "title_alcohol_demon": {"icon": "👹", "name": "Quỷ Cồn", "price_usd": 10000, "desc": "Danh hiệu đặc biệt chế độ Huỷ Diệt."},
}

RECIPES = {
    "herbal_tea": {"icon": "🍵", "name": "Trà Thảo Mộc Giải Nhiệt", "materials": {"herb_leaf": 2, "fish_scale": 1}, "buff_reduce": 15, "desc": "Đồ craft: giảm 15 điểm say khi dùng."},
    "mineral_tonic": {"icon": "💧", "name": "Nước Khoáng Thanh Lọc", "materials": {"stone_chunk": 2, "herb_leaf": 1}, "buff_reduce": 20, "desc": "Đồ craft: giảm 20 điểm say khi dùng."},
    "seafood_broth": {"icon": "🍲", "name": "Súp Cá Hồi Ấm Bụng", "materials": {"river_fish": 2, "stone_chunk": 1}, "buff_reduce": 25, "desc": "Đồ craft: giảm 25 điểm say khi dùng."},
}

MATERIAL_LABELS = {
    "herb_leaf": "🌿 Lá Thảo Mộc",
    "stone_chunk": "🪨 Đá Khoáng Thô",
    "river_fish": "🐟 Cá Sông",
    "fish_scale": "✨ Vảy Cá Ánh Bạc",
}


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS players (
                user_id INTEGER PRIMARY KEY,
                username TEXT NOT NULL DEFAULT '',
                display_name TEXT NOT NULL DEFAULT '',
                avatar_url TEXT NOT NULL DEFAULT '',
                level INTEGER NOT NULL DEFAULT 1,
                xp INTEGER NOT NULL DEFAULT 0,
                coins INTEGER NOT NULL DEFAULT 0,
                dollars INTEGER NOT NULL DEFAULT 0,
                atk_lvl INTEGER NOT NULL DEFAULT 0,
                heal_lvl INTEGER NOT NULL DEFAULT 0,
                sup_lvl INTEGER NOT NULL DEFAULT 0,
                wins INTEGER NOT NULL DEFAULT 0,
                win_streak INTEGER NOT NULL DEFAULT 0,
                max_win_streak INTEGER NOT NULL DEFAULT 0,
                bj_unlocked INTEGER NOT NULL DEFAULT 0,
                last_daily TEXT NOT NULL DEFAULT '',
                drunk_buff_reduction INTEGER NOT NULL DEFAULT 0,
                last_mine INTEGER NOT NULL DEFAULT 0,
                last_fish INTEGER NOT NULL DEFAULT 0,
                mine_count INTEGER NOT NULL DEFAULT 0,
                mine_cd_until INTEGER NOT NULL DEFAULT 0
            )
        """)
        existing = {r["name"] for r in cur.execute("PRAGMA table_info(players)")}
        migrations = {
            "dollars": "INTEGER NOT NULL DEFAULT 0",
            "drunk_buff_reduction": "INTEGER NOT NULL DEFAULT 0",
            "last_mine": "INTEGER NOT NULL DEFAULT 0",
            "last_fish": "INTEGER NOT NULL DEFAULT 0",
            "mine_count": "INTEGER NOT NULL DEFAULT 0",
            "mine_cd_until": "INTEGER NOT NULL DEFAULT 0",
        }
        for col, col_def in migrations.items():
            if col not in existing:
                cur.execute(f"ALTER TABLE players ADD COLUMN {col} {col_def}")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                user_id INTEGER NOT NULL,
                item_key TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, item_key)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS decorations (
                user_id INTEGER NOT NULL,
                deco_key TEXT NOT NULL,
                equipped INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, deco_key)
            )
        """)
        cur.execute("""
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
        conn.commit()


def ensure_player(user_id: int, username: str = "", display_name: str = "", avatar_url: str = ""):
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO players (user_id, username, display_name, avatar_url) VALUES (?, ?, ?, ?)",
            (user_id, username, display_name, avatar_url),
        )
        conn.commit()


def get_player_row(user_id: int, username: str = "", display_name: str = "", avatar_url: str = "") -> dict:
    ensure_player(user_id, username, display_name, avatar_url)
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM players WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else {}


def add_item(user_id: int, item_key: str, qty: int):
    ensure_player(user_id)
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO inventory (user_id, item_key, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, item_key)
            DO UPDATE SET quantity = quantity + excluded.quantity
        """, (user_id, item_key, qty))
        conn.execute("DELETE FROM inventory WHERE user_id = ? AND item_key = ? AND quantity <= 0", (user_id, item_key))
        conn.commit()


def get_item_qty(user_id: int, item_key: str) -> int:
    ensure_player(user_id)
    with get_conn() as conn:
        row = conn.execute("SELECT quantity FROM inventory WHERE user_id = ? AND item_key = ?", (user_id, item_key)).fetchone()
        return int(row["quantity"]) if row else 0


def best_tool_by_prefix(user_id: int, prefix: str):
    matched = [(k, v) for k, v in TOOL_SHOP_ITEMS.items() if k.startswith(prefix) and get_item_qty(user_id, k) > 0]
    if not matched:
        return None, None
    matched.sort(key=lambda item: (int(item[1].get("tier", 0)), item[0]), reverse=True)
    return matched[0]