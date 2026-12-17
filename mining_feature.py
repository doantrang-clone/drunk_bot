import random
import time
import sqlite3
import discord
from discord.ext import commands

DB_PATH = "drunk_game.db"
coin_emoji = "<a:Cat_coins:1581959418613080095>"
bill_emoji = "💵"

FEMME_DESTRUCTION_THRESHOLD = 100_000
EXCHANGE_RATE = 1000
MAX_UPGRADE_LEVEL = 10
MAX_PLAYER_LEVEL = 100
ITEMS_PER_PAGE = 5
MAX_GROWTH_REDUCTION_SEC = 30 * 60
MAX_HARVEST_MULTIPLIER = 2.0
MAX_FARM_PLOTS = 4

MINE_COOLDOWN_SECONDS = 10 * 60
MINE_TREASURE_MIN_XU = 50
MINE_TREASURE_MAX_XU = 500


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_expansion_db():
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
                atk_lvl INTEGER NOT NULL DEFAULT 0,
                heal_lvl INTEGER NOT NULL DEFAULT 0,
                sup_lvl INTEGER NOT NULL DEFAULT 0,
                wins INTEGER NOT NULL DEFAULT 0,
                win_streak INTEGER NOT NULL DEFAULT 0,
                max_win_streak INTEGER NOT NULL DEFAULT 0,
                bj_unlocked INTEGER NOT NULL DEFAULT 0,
                last_daily TEXT NOT NULL DEFAULT ''
            )
        """)
        existing_cols = {row["name"] for row in cur.execute("PRAGMA table_info(players)")}
        extra_cols = {
            "dollars": "INTEGER NOT NULL DEFAULT 0",
            "drunk_buff_reduction": "INTEGER NOT NULL DEFAULT 0",
            "last_plant": "INTEGER NOT NULL DEFAULT 0",
            "planted_crop": "TEXT DEFAULT NULL",
            "last_mine": "INTEGER NOT NULL DEFAULT 0",
            "last_fish": "INTEGER NOT NULL DEFAULT 0",
            "mine_count": "INTEGER NOT NULL DEFAULT 0",
            "mine_cd_until": "INTEGER NOT NULL DEFAULT 0",
        }
        for col, col_def in extra_cols.items():
            if col not in existing_cols:
                cur.execute(f"ALTER TABLE players ADD COLUMN {col} {col_def}")

        cur.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                user_id INTEGER,
                item_key TEXT,
                quantity INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, item_key)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS decorations (
                user_id INTEGER,
                deco_key TEXT,
                equipped INTEGER DEFAULT 0,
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
        plot_cols = {row["name"] for row in cur.execute("PRAGMA table_info(farm_plots)")}
        if "planted_at" not in plot_cols:
            cur.execute("ALTER TABLE farm_plots ADD COLUMN planted_at REAL NOT NULL DEFAULT 0")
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
        return dict(row) if row else {
            "user_id": user_id,
            "coins": 0,
            "dollars": 0,
            "level": 1,
            "drunk_buff_reduction": 0,
        }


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
    "rb_06": {"icon": "🧃", "name": "Nước Ép Đào Ướp Lạnh", "price_coins": 230, "buff_reduce": 38, "desc": "Giảm 38 điểm say cho /drunk."},
    "rb_07": {"icon": "🍵", "name": "Trà Oolong Thượng Hạng", "price_coins": 260, "buff_reduce": 42, "desc": "Giảm 42 điểm say cho /drunk."},
    "rb_08": {"icon": "🥛", "name": "Sữa Tươi Hồi Phục", "price_coins": 300, "buff_reduce": 45, "desc": "Giảm 45 điểm say cho /drunk."},
    "rb_09": {"icon": "🍍", "name": "Sinh Tố Dứa Giải Nhiệt", "price_coins": 340, "buff_reduce": 48, "desc": "Giảm 48 điểm say cho /drunk."},
    "rb_10": {"icon": "🌿", "name": "Tinh Dầu Bạc Hà Lạnh", "price_coins": 380, "buff_reduce": 52, "desc": "Giảm 52 điểm say cho /drunk."},
    "rb_11": {"icon": "🥣", "name": "Cháo Giải Rượu Đêm Khuya", "price_coins": 430, "buff_reduce": 56, "desc": "Giảm 56 điểm say cho /drunk."},
    "rb_12": {"icon": "🍶", "name": "Rượu Giải Độc Femme", "price_coins": 480, "buff_reduce": 60, "desc": "Giảm 60 điểm say cho /drunk."},
    "rb_13": {"icon": "🥂", "name": "Ly Sâm Panh Hồi Tỉnh", "price_coins": 540, "buff_reduce": 65, "desc": "Giảm 65 điểm say cho /drunk."},
    "rb_14": {"icon": "🧋", "name": "Trà Sữa Thạch Thảo Mộc", "price_coins": 600, "buff_reduce": 70, "desc": "Giảm 70 điểm say cho /drunk."},
    "rb_15": {"icon": "🩺", "name": "Thuốc Giải Cấp Tốc", "price_coins": 680, "buff_reduce": 75, "desc": "Giảm 75 điểm say cho /drunk."},
    "rb_16": {"icon": "💎", "name": "Viên Pha Lê Thanh Tẩy", "price_coins": 760, "buff_reduce": 82, "desc": "Giảm 82 điểm say cho /drunk."},
    "rb_17": {"icon": "🔮", "name": "Ngọc Tỉnh Táo Huyền Bí", "price_coins": 850, "buff_reduce": 90, "desc": "Giảm 90 điểm say cho /drunk."},
    "rb_18": {"icon": "🌟", "name": "Tinh Chất Sao Băng", "price_coins": 950, "buff_reduce": 100, "desc": "Giảm 100 điểm say cho /drunk."},
    "rb_19": {"icon": "👑", "name": "Thần Dược Quầy Rượu", "price_coins": 1100, "buff_reduce": 110, "desc": "Giảm 110 điểm say cho /drunk."},
    "rb_20": {"icon": "🔥", "name": "Hồ Cam Lộ Vô Cực", "price_coins": 1300, "buff_reduce": 120, "desc": "Giảm 120 điểm say cho /drunk."},
}

DOLLAR_DECORATIONS = {
    "femme_crown": {"icon": "👑", "name": "Vương Miện Femme Vàng", "price_usd": 1000, "desc": "Trang trí vương miện kế bên tên trên /profile."},
    "velvet_chalice": {"icon": "🍷", "name": "Ly Nhung Đỏ Huyền Bí", "price_usd": 1500, "desc": "Trang trí ly nhung đỏ kế bên tên trên /profile."},
    "astral_lantern": {"icon": "🏮", "name": "Đèn Lồng Đêm Khuya", "price_usd": 2500, "desc": "Trang trí đèn lồng đêm khuya kế bên tên trên /profile."},
    "deco_rose": {"icon": "🌹", "name": "Hoa Hồng Đêm Nhung", "price_usd": 800, "desc": "Trang trí hoa hồng kế bên tên trên /profile."},
    "deco_diamond": {"icon": "💎", "name": "Kim Cương Lấp Lánh", "price_usd": 1200, "desc": "Trang trí kim cương kế bên tên trên /profile."},
    "deco_star": {"icon": "⭐", "name": "Ngôi Sao May Mắn", "price_usd": 900, "desc": "Trang trí ngôi sao kế bên tên trên /profile."},
    "deco_moon": {"icon": "🌙", "name": "Trăng Khuyết Huyền Ảo", "price_usd": 1100, "desc": "Trang trí trăng khuyết kế bên tên trên /profile."},
    "deco_flame": {"icon": "🔥", "name": "Ngọn Lửa Bất Diệt", "price_usd": 1600, "desc": "Trang trí ngọn lửa kế bên tên trên /profile."},
    "deco_butterfly": {"icon": "🦋", "name": "Bướm Đêm Phiêu Du", "price_usd": 1300, "desc": "Trang trí bướm đêm kế bên tên trên /profile."},
    "deco_sword": {"icon": "🗡️", "name": "Kiếm Bạc Khách Quen", "price_usd": 1800, "desc": "Trang trí kiếm bạc kế bên tên trên /profile."},
    "deco_shield": {"icon": "🛡️", "name": "Khiên Hộ Mệnh", "price_usd": 1700, "desc": "Trang trí khiên hộ mệnh kế bên tên trên /profile."},
    "deco_fox": {"icon": "🦊", "name": "Cáo Đỏ Quầy Rượu", "price_usd": 2000, "desc": "Trang trí cáo đỏ kế bên tên trên /profile."},
    "deco_cat": {"icon": "🐈‍⬛", "name": "Mèo Đen Bí Ẩn", "price_usd": 1900, "desc": "Trang trí mèo đen kế bên tên trên /profile."},
    "deco_cherry": {"icon": "🍒", "name": "Cherry Rượu Ngọt", "price_usd": 850, "desc": "Trang trí cherry kế bên tên trên /profile."},
    "deco_cocktail": {"icon": "🍸", "name": "Ly Cocktail Đêm Tiệc", "price_usd": 1400, "desc": "Trang trí ly cocktail kế bên tên trên /profile."},
    "deco_music": {"icon": "🎶", "name": "Giai Điệu Quầy Bar", "price_usd": 950, "desc": "Trang trí nốt nhạc kế bên tên trên /profile."},
    "deco_sparkles": {"icon": "✨", "name": "Ánh Sáng Lấp Lánh", "price_usd": 750, "desc": "Trang trí tia sáng kế bên tên trên /profile."},
    "deco_clover": {"icon": "🍀", "name": "Cỏ Bốn Lá Tài Lộc", "price_usd": 1250, "desc": "Trang trí cỏ bốn lá kế bên tên trên /profile."},
    "deco_heart": {"icon": "🖤", "name": "Trái Tim Đêm Đen", "price_usd": 1150, "desc": "Trang trí trái tim đen kế bên tên trên /profile."},
    "deco_lightning": {"icon": "⚡", "name": "Tia Chớp Tốc Độ", "price_usd": 2100, "desc": "Trang trí tia chớp kế bên tên trên /profile."},
    "deco_dragon": {"icon": "🐉", "name": "Rồng Thiêng Quầy Rượu", "price_usd": 3500, "desc": "Trang trí rồng thiêng kế bên tên trên /profile."},
    "deco_crystal": {"icon": "🔮", "name": "Quả Cầu Pha Lê", "price_usd": 2200, "desc": "Trang trí quả cầu pha lê kế bên tên trên /profile."},
    "deco_key": {"icon": "🗝️", "name": "Chìa Khóa Hầm Rượu", "price_usd": 2800, "desc": "Trang trí chìa khóa hầm rượu kế bên tên trên /profile."},
    "title_01": {"icon": "🏅", "name": "Danh Hiệu: Khách Quen Chí Cốt", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_02": {"icon": "🥂", "name": "Danh Hiệu: Chúa Tể Bàn Nhậu", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_03": {"icon": "👑", "name": "Danh Hiệu: Hoàng Gia Femme", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_04": {"icon": "🎭", "name": "Danh Hiệu: Bóng Ma Đêm Khuya", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_05": {"icon": "💰", "name": "Danh Hiệu: Đại Gia Quầy Rượu", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_06": {"icon": "🃏", "name": "Danh Hiệu: Bài Thủ Huyền Thoại", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_07": {"icon": "🧊", "name": "Danh Hiệu: Bất Khả Chiến Bại", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_08": {"icon": "🌙", "name": "Danh Hiệu: Lữ Khách Ánh Trăng", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_09": {"icon": "🌹", "name": "Danh Hiệu: Tri Kỷ Của Femme", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
    "title_10": {"icon": "🌌", "name": "Danh Hiệu: Truyền Thuyết Tối Cao", "price_usd": 10000, "desc": "Danh hiệu (10,000💵) — gắn icon trên /profile."},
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


def get_equipped_name_icons(user_id: int) -> str:
    with get_conn() as conn:
        rows = conn.execute("SELECT deco_key FROM decorations WHERE user_id = ? AND equipped = 1", (user_id,)).fetchall()
    icons = [DOLLAR_DECORATIONS[r["deco_key"]]["icon"] for r in rows if r["deco_key"] in DOLLAR_DECORATIONS]
    return " ".join(icons)


def _best_tool_by_prefix(user_id: int, prefix: str):
    matched = [(k, v) for k, v in TOOL_SHOP_ITEMS.items() if k.startswith(prefix) and get_item_qty(user_id, k) > 0]
    if not matched:
        return None, None
    matched.sort(key=lambda item: (int(item[1].get("tier", 0)), item[0]), reverse=True)
    return matched[0]


def _best_pickaxe_info(user_id: int) -> dict:
    key, info = _best_tool_by_prefix(user_id, "pickaxe_")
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
        "desc": "Đào tạm cho vui, ghé /store (mục Công cụ) sắm cuốc để tăng sản lượng & tỉ lệ rơi hiếm.",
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
            """
            UPDATE players
            SET mine_count = ?, mine_cd_until = ?, last_mine = ?
            WHERE user_id = ?
            """,
            (new_count, next_cd_until, now_ts, user_id),
        )
        conn.commit()


def run_femme_mine(user: discord.abc.User) -> dict:
    ensure_player(
        user.id,
        username=getattr(user, "name", "") or "",
        display_name=getattr(user, "display_name", "") or "",
        avatar_url=str(user.display_avatar.url) if getattr(user, "display_avatar", None) else "",
    )
    now_ts = int(time.time())
    mine_count, cd_until = _get_mine_stats(user.id)
    if cd_until > now_ts:
        return {
            "ok": False,
            "cooldown_until": cd_until,
            "mine_count": mine_count,
        }

    pickaxe = _best_pickaxe_info(user.id)
    stone_qty = random.randint(int(pickaxe.get("mine_min", 1)), int(pickaxe.get("mine_max", 2)))
    add_item(user.id, "stone_chunk", stone_qty)

    loot_lines = [f"• {MATERIAL_LABELS['stone_chunk']}: **`+{stone_qty}`**"]

    if random.random() < float(pickaxe.get("gem_chance", 0.0)):
        add_item(user.id, "fish_scale", 1)
        loot_lines.append(f"• {MATERIAL_LABELS['fish_scale']}: **`+1`**")

    treasure_xu: int | None = None
    treasure_chance = float(pickaxe.get("treasure_chance", 0.25)) + int(pickaxe.get("tier", 0)) * 0.06
    if random.random() < min(0.65, treasure_chance):
        treasure_xu = random.randint(MINE_TREASURE_MIN_XU, MINE_TREASURE_MAX_XU)
        with get_conn() as conn:
            conn.execute(
                "UPDATE players SET coins = coins + ? WHERE user_id = ?",
                (treasure_xu, user.id),
            )
            conn.commit()

    new_count = mine_count + 1
    next_cd_until = now_ts + MINE_COOLDOWN_SECONDS
    _save_mine_stats(user.id, new_count, next_cd_until, now_ts)

    return {
        "ok": True,
        "pickaxe": pickaxe,
        "loot_lines": loot_lines,
        "treasure_xu": treasure_xu,
        "cooldown_until": next_cd_until,
        "mine_count": new_count,
    }


def execute_mine(user_id: int) -> tuple[bool, str]:
    now_ts = int(time.time())
    _, cd_until = _get_mine_stats(user_id)
    if cd_until > now_ts:
        return False, f"Đợi đến <t:{cd_until}:R> mới đào tiếp được."
    pickaxe = _best_pickaxe_info(user_id)
    qty = random.randint(int(pickaxe["mine_min"]), int(pickaxe["mine_max"]))
    add_item(user_id, "stone_chunk", qty)
    bonus_txt = ""
    if random.random() < float(pickaxe.get("gem_chance", 0.0)):
        add_item(user_id, "fish_scale", 1)
        bonus_txt = f" + 1x {MATERIAL_LABELS['fish_scale']}"
    treasure_xu = 0
    if random.random() < float(pickaxe.get("treasure_chance", 0.25)):
        treasure_xu = random.randint(MINE_TREASURE_MIN_XU, MINE_TREASURE_MAX_XU)
        with get_conn() as conn:
            conn.execute("UPDATE players SET coins = coins + ? WHERE user_id = ?", (treasure_xu, user_id))
            conn.commit()
    mine_count, _ = _get_mine_stats(user_id)
    _save_mine_stats(user_id, mine_count + 1, now_ts + MINE_COOLDOWN_SECONDS, now_ts)
    xu_txt = f" + {treasure_xu:,} {coin_emoji}" if treasure_xu > 0 else ""
    return True, f"Đào được {qty}x {MATERIAL_LABELS['stone_chunk']}{bonus_txt}{xu_txt}!"


def execute_fish(user_id: int) -> tuple[bool, str]:
    _, info = _best_tool_by_prefix(user_id, "fishing_rod_")
    if not info:
        return False, "Bạn cần Cần Câu trong /store (mục Công cụ)."
    now = int(time.time())
    u = get_player_row(user_id)
    last_f = int(u.get("last_fish") or 0)
    cd = int(info.get("fish_cd", 15))
    if now - last_f < cd:
        return False, f"Đợi {cd - (now - last_f)}s rồi câu tiếp."
    with get_conn() as conn:
        conn.execute("UPDATE players SET last_fish = ? WHERE user_id = ?", (now, user_id))
        conn.commit()
    bait_key, bait_info = _best_tool_by_prefix(user_id, "bait_")
    b_fish = 0
    b_scale = 0
    if bait_key and bait_info:
        add_item(user_id, bait_key, -1)
        b_fish = int(bait_info.get("bait_fish_bonus", 0))
        b_scale = int(bait_info.get("bait_scale_bonus", 0))
    fish_qty = random.randint(int(info["fish_min"]), int(info["fish_max"])) + b_fish
    scale_qty = (1 if random.random() < float(info.get("scale_chance", 0.5)) else 0) + b_scale
    add_item(user_id, "river_fish", fish_qty)
    if scale_qty > 0:
        add_item(user_id, "fish_scale", scale_qty)
    extra = f" và {scale_qty}x ✨ Vảy Cá Ánh Bạc" if scale_qty > 0 else ""
    return True, f"Câu được {fish_qty}x 🐟 Cá Sông{extra}!"


def execute_use_buff(user_id: int, item_key: str) -> tuple[bool, str]:
    catalog = {**READY_BUFF_ITEMS, **RECIPES}
    if item_key not in catalog:
        return False, "Vật phẩm buff không hợp lệ."
    if get_item_qty(user_id, item_key) < 1:
        return False, "Bạn không có vật phẩm này trong túi."
    info = catalog[item_key]
    add_item(user_id, item_key, -1)
    with get_conn() as conn:
        conn.execute("UPDATE players SET drunk_buff_reduction = drunk_buff_reduction + ? WHERE user_id = ?", (int(info["buff_reduce"]), user_id))
        conn.commit()
    return True, f"Đã dùng {info['icon']} {info['name']} (-{info['buff_reduce']} điểm say cho /drunk)."


class FemmeMineUI:
    """Giao diện Embed đậm chất quầy bar & Femme cho chế độ đào đá."""

    @staticmethod
    def mine_result(
        user: discord.abc.User,
        pickaxe_name: str,
        loot_lines: list[str],
        treasure_xu: int | None,
        cooldown_until: int,
        mine_count: int,
    ) -> discord.Embed:
        has_treasure = treasure_xu is not None and treasure_xu > 0
        embed = discord.Embed(
            title="🍸 TẦNG HẦM QUẦY BAR — CA ĐÀO CỦA FEMME",
            description=(
                f"*Femme lắc nhẹ ly cocktail, hất cằm chỉ cầu thang tối om sau quầy:*\n"
                f"**{user.display_name}** cầm **{pickaxe_name}** nện thẳng vào vách hầm!"
            ),
            color=discord.Color.gold() if has_treasure else discord.Color.from_rgb(155, 27, 48),
        )
        embed.set_author(name="Femme • Chủ Quầy & Giữ Chìa Khóa Hầm")
        if getattr(user, "display_avatar", None):
            embed.set_thumbnail(url=user.display_avatar.url)

        loot_txt = (
            "\n\n".join(loot_lines)
            if loot_lines
            else "• *Bụi mù bay tung tóe... lần này chỉ văng ra mấy cục đá vụn, chưa lọt khoáng sản nào vào mắt Femme.*"
        )
        embed.add_field(
            name="💎 Khoáng Sản Đào Được",
            value=loot_txt,
            inline=False,
        )

        if has_treasure:
            embed.add_field(
                name="🥂 Rương Xu Giấu Sau Thùng Rượu!",
                value=(
                    f"*Femme huýt sáo đầy thích thú:* Ơ kìa, đào trúng hũ xu khách xỉn đánh rơi sau kệ rượu!\n"
                    f"Nhận ngay **`+{treasure_xu:,}`** {coin_emoji}!"
                ),
                inline=False,
            )

        embed.add_field(
            name="⏳ Nghỉ Tay Nhấp Môi",
            value=(
                f"Đào tiếp được <t:{cooldown_until}:R> (<t:{cooldown_until}:t>).\n"
                f"🪨 Tổng ca xuống hầm: **`{mine_count:,}`**"
            ),
            inline=False,
        )
        embed.set_footer(text=f"Dùng nguyên liệu chế đồ buff • Kho báu {MINE_TREASURE_MIN_XU}–{MINE_TREASURE_MAX_XU} xu • Cooldown 10 phút")
        return embed

    @staticmethod
    def cooldown(user: discord.abc.User, cooldown_until: int) -> discord.Embed:
        embed = discord.Embed(
            title="🍸 FEMME CHẶN CỬA HẦM",
            description=(
                f"*Femme tựa khuỷu tay lên quầy bar, mỉm cười nửa miệng:*\n"
                f"Từ từ nào **{user.display_name}**, cuốc chưa kịp nguội đã đòi bổ tiếp à?\n"
                f"Quay lại sau <t:{cooldown_until}:R> (<t:{cooldown_until}:t>) hẵng xuống hầm nhé!"
            ),
            color=discord.Color.dark_gold(),
        )
        embed.set_author(name="Femme • Chủ Quầy & Giữ Chìa Khóa Hầm")
        if getattr(user, "display_avatar", None):
            embed.set_thumbnail(url=user.display_avatar.url)
        embed.set_footer(text="Ngồi quầy làm ngụm nước chờ hết cooldown 10 phút")
        return embed

    @staticmethod
    def mine_info(user: discord.abc.User) -> discord.Embed:
        mine_count, cd_until = _get_mine_stats(user.id)
        now_ts = int(time.time())
        pickaxe = _best_pickaxe_info(user.id)
        cd_status = f"⏳ Hồi chiêu <t:{cd_until}:R>" if cd_until > now_ts else "🟢 Sẵn sàng xuống hầm"

        drop_table = (
            f"• {MATERIAL_LABELS['stone_chunk']} (`stone_chunk`) — Khoáng sản chính mỗi lượt\n"
            f"• {MATERIAL_LABELS['fish_scale']} (`fish_scale`) — Rơi thêm theo tỉ lệ bậc cuốc\n"
            f"• 🥂 **Rương xu giấu sau thùng rượu:** **`{MINE_TREASURE_MIN_XU} – {MINE_TREASURE_MAX_XU}`** {coin_emoji}\n"
            f"• ⏳ **Thời gian hồi chiêu:** **10 phút**"
        )

        embed = discord.Embed(
            title="📜 SỔ TAY HẦM MỎ CỦA FEMME",
            description=(
                f"*Femme mở cuốn sổ bìa nhung dưới gầm quầy bar, liếc qua hồ sơ của **{user.display_name}**:*"
            ),
            color=discord.Color.from_rgb(120, 20, 40),
        )
        embed.set_author(name="Femme • Chủ Quầy & Giữ Chìa Khóa Hầm")
        if getattr(user, "display_avatar", None):
            embed.set_thumbnail(url=user.display_avatar.url)
        embed.add_field(
            name="⛏️ Cuốc Đang Dùng",
            value=f"**{pickaxe['icon']} {pickaxe['name']}**\n*{pickaxe['desc']}*",
            inline=True,
        )
        embed.add_field(
            name="🪨 Số Ca Xuống Hầm",
            value=f"**`{mine_count:,}`** lượt\n{cd_status}",
            inline=True,
        )
        embed.add_field(
            name="🎁 Kho Báu Ngẫu Nhiên",
            value=f"**`{MINE_TREASURE_MIN_XU} – {MINE_TREASURE_MAX_XU}`** {coin_emoji}",
            inline=True,
        )
        embed.add_field(
            name="✨ Cơ Chế & Tỉ Lệ Rơi",
            value=drop_table,
            inline=False,
        )
        embed.set_footer(text="Mua cuốc bậc cao hơn trong /store (mục Công cụ) để đào nhiều & dễ trúng rương xu")
        return embed


class FemmeMineView(discord.ui.View):
    """Nút bấm tương tác dưới tin nhắn /mine và /mineinfo."""

    def __init__(self, owner: discord.User, timeout: float = 180.0):
        super().__init__(timeout=timeout)
        self.owner = owner
        self.refresh_buttons()

    def refresh_buttons(self):
        self.clear_items()

        btn_mine = discord.ui.Button(
            label="Xuống hầm đào tiếp",
            style=discord.ButtonStyle.danger,
            emoji="⛏️",
            row=0,
        )
        btn_mine.callback = self.on_mine_click
        self.add_item(btn_mine)

        btn_info = discord.ui.Button(
            label="Sổ hầm mỏ Femme",
            style=discord.ButtonStyle.secondary,
            emoji="🍸",
            row=0,
        )
        btn_info.callback = self.on_info_click
        self.add_item(btn_info)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner.id:
            await interaction.response.send_message(
                "🍸 *Femme gõ nhẹ lên mặt quầy:* Cuốc này của khách khác, gõ `/mine` để mở hầm của bạn nhé!",
                ephemeral=True,
            )
            return False
        return True

    async def on_mine_click(self, interaction: discord.Interaction):
        res = run_femme_mine(interaction.user)
        if not res["ok"]:
            embed = FemmeMineUI.cooldown(interaction.user, res["cooldown_until"])
            await interaction.response.edit_message(embed=embed, view=self)
            return

        pick = res["pickaxe"]
        embed = FemmeMineUI.mine_result(
            user=interaction.user,
            pickaxe_name=f"{pick['icon']} {pick['name']}",
            loot_lines=res["loot_lines"],
            treasure_xu=res["treasure_xu"],
            cooldown_until=res["cooldown_until"],
            mine_count=res["mine_count"],
        )
        await interaction.response.edit_message(embed=embed, view=self)

    async def on_info_click(self, interaction: discord.Interaction):
        embed = FemmeMineUI.mine_info(interaction.user)
        await interaction.response.edit_message(embed=embed, view=self)


class UnifiedStoreView(discord.ui.View):
    """Cửa hàng tổng hợp /store: Hạt giống, Công cụ, Vật phẩm buff, Trang trí & Danh hiệu."""

    def __init__(self, buyer: discord.User, username: str, display_name: str, avatar_url: str):
        super().__init__(timeout=180)
        self.buyer = buyer
        self.username = username
        self.display_name = display_name
        self.avatar_url = avatar_url
        self.tab = "seeds"
        self.page = 0
        self.selected_key: str | None = None
        self.status_msg = "Chọn mục vật phẩm phía trên để xem và mua."
        self.refresh_ui()

    def _profile(self) -> dict:
        return get_player_row(self.buyer.id, self.username, self.display_name, self.avatar_url)

    def _owned_decos(self) -> dict[str, int]:
        with get_conn() as conn:
            rows = conn.execute("SELECT deco_key, equipped FROM decorations WHERE user_id = ?", (self.buyer.id,)).fetchall()
            return {r["deco_key"]: int(r["equipped"]) for r in rows}

    def _current_catalog(self):
        if self.tab == "seeds":
            return list(SEED_SHOP_ITEMS.items())
        if self.tab == "tools":
            return list(TOOL_SHOP_ITEMS.items())
        if self.tab == "buffs":
            return list(READY_BUFF_ITEMS.items())
        return list(DOLLAR_DECORATIONS.items())

    def _total_pages(self) -> int:
        return max(1, (len(self._current_catalog()) + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE)

    def _page_slice(self):
        items = self._current_catalog()
        self.page = max(0, min(self.page, self._total_pages() - 1))
        start = self.page * ITEMS_PER_PAGE
        return items[start:start + ITEMS_PER_PAGE]

    def build_embed(self) -> discord.Embed:
        p = self._profile()
        coins = int(p.get("coins", 0))
        dollars = int(p.get("dollars", 0))
        total_pages = self._total_pages()
        page_items = self._page_slice()

        tab_titles = {
            "seeds": f"🌱 HẠT GIỐNG ({coin_emoji})",
            "tools": f"🛠️ CÔNG CỤ ({coin_emoji})",
            "buffs": f"🧪 VẬT PHẨM BUFF ({coin_emoji})",
            "deco": f"👑 TRANG TRÍ & DANH HIỆU ({bill_emoji})",
        }

        header = (
            f"*{self.status_msg}*\n"
            f"**Mục:** {tab_titles.get(self.tab, '')} • {coin_emoji}: **`{coins:,}`** • {bill_emoji}: **`{dollars:,}{bill_emoji}`** • Trang `{self.page + 1}/{total_pages}`"
        )
        embed = discord.Embed(title="🛒 CỬA HÀNG TỔNG HỢP (/store)", description=header, color=discord.Color.teal())
        lines = []
        for k, info in page_items:
            if "price_coins" in info:
                qty = get_item_qty(self.buyer.id, k)
                lines.append(f"• {info['icon']} **{info['name']}** — **`{info['price_coins']:,}`** {coin_emoji} *(Có: `{qty}`)*\n  ↳ {info['desc']}")
            else:
                owned = self._owned_decos()
                st = "Đã đeo" if owned.get(k) == 1 else ("Đã mua" if k in owned else f"`{info['price_usd']:,}{bill_emoji}`")
                lines.append(f"• {info['icon']} **{info['name']}** — {st}\n  ↳ {info['desc']}")
        embed.add_field(name="Danh sách vật phẩm", value="\n\n".join(lines) if lines else "Trống", inline=False)
        return embed

    def refresh_ui(self):
        self.clear_items()
        tabs = [
            ("seeds", "🌱 Hạt giống"),
            ("tools", "🛠️ Công cụ"),
            ("buffs", "🧪 Buff"),
            ("deco", f"👑 Trang trí ({bill_emoji})"),
        ]
        for key, label in tabs:
            style = discord.ButtonStyle.primary if self.tab == key else discord.ButtonStyle.secondary
            btn = discord.ui.Button(label=label, style=style, row=0)
            btn.callback = self.make_tab_callback(key)
            self.add_item(btn)

        page_items = self._page_slice()
        if page_items and self.selected_key not in [k for k, _ in page_items]:
            self.selected_key = page_items[0][0]

        if page_items:
            opts = []
            for k, v in page_items:
                p_txt = f"{v['price_coins']:,} xu" if "price_coins" in v else f"{v['price_usd']:,}$"
                raw_emoji = v.get("icon")
                safe_emoji = raw_emoji if (isinstance(raw_emoji, str) and len(raw_emoji) <= 6) else None
                opts.append(
                    discord.SelectOption(
                        label=f"{v['name']} ({p_txt})"[:100],
                        emoji=safe_emoji,
                        value=k,
                        description=v["desc"][:100],
                        default=(k == self.selected_key),
                    )
                )
            sel = discord.ui.Select(placeholder="Chọn vật phẩm...", options=opts, row=1)
            sel.callback = self.on_select_item
            self.add_item(sel)

        prev_btn = discord.ui.Button(label="◀ Trang trước", style=discord.ButtonStyle.secondary, disabled=(self.page <= 0), row=2)
        prev_btn.callback = self.on_prev_page
        self.add_item(prev_btn)

        next_btn = discord.ui.Button(label="Trang sau ▶", style=discord.ButtonStyle.secondary, disabled=(self.page + 1 >= self._total_pages()), row=2)
        next_btn.callback = self.on_next_page
        self.add_item(next_btn)

        if self.tab in ("seeds", "tools", "buffs"):
            for q in (1, 5):
                b = discord.ui.Button(label=f"Mua x{q}", style=discord.ButtonStyle.success, row=3)
                b.callback = self.make_buy_coin_callback(q)
                self.add_item(b)
        else:
            b = discord.ui.Button(label="Mua ($)", style=discord.ButtonStyle.success, emoji="👑", row=3)
            b.callback = self.on_buy_dollar_item
            self.add_item(b)

    def make_tab_callback(self, tab_key: str):
        async def cb(interaction: discord.Interaction):
            self.tab = tab_key
            self.page = 0
            self.selected_key = None
            self.status_msg = "Đã chuyển mục cửa hàng."
            self.refresh_ui()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
        return cb

    async def on_prev_page(self, interaction: discord.Interaction):
        if self.page > 0:
            self.page -= 1
            self.selected_key = None
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_next_page(self, interaction: discord.Interaction):
        if self.page + 1 < self._total_pages():
            self.page += 1
            self.selected_key = None
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_select_item(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values") or []
        if vals:
            self.selected_key = vals[0]
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    def make_buy_coin_callback(self, qty: int):
        async def cb(interaction: discord.Interaction):
            cat = dict(self._current_catalog())
            key = self.selected_key if self.selected_key in cat else next(iter(cat))
            info = cat[key]
            cost = int(info["price_coins"]) * qty
            p = self._profile()
            if int(p.get("coins", 0)) < cost:
                self.status_msg = f"Không đủ {coin_emoji} (cần {cost:,} {coin_emoji})."
            else:
                with get_conn() as conn:
                    conn.execute("UPDATE players SET coins = coins - ? WHERE user_id = ?", (cost, self.buyer.id))
                    conn.commit()
                add_item(self.buyer.id, key, qty)
                self.status_msg = f"Đã mua {qty}x {info['icon']} {info['name']} (-{cost:,} {coin_emoji})."
            self.refresh_ui()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
        return cb

    async def on_buy_dollar_item(self, interaction: discord.Interaction):
        key = self.selected_key if self.selected_key in DOLLAR_DECORATIONS else next(iter(DOLLAR_DECORATIONS))
        info = DOLLAR_DECORATIONS[key]
        p = self._profile()
        owned = self._owned_decos()
        if key in owned:
            self.status_msg = "Bạn đã sở hữu vật phẩm này rồi."
        elif int(p.get("dollars", 0)) < int(info["price_usd"]):
            self.status_msg = f"Cần {int(info['price_usd']):,}{bill_emoji} để mua."
        else:
            with get_conn() as conn:
                conn.execute("UPDATE players SET dollars = dollars - ? WHERE user_id = ?", (int(info["price_usd"]), self.buyer.id))
                conn.execute("INSERT INTO decorations (user_id, deco_key, equipped) VALUES (?, ?, 1)", (self.buyer.id, key))
                conn.commit()
            self.status_msg = f"Đã mua và đeo {info['icon']} {info['name']}."
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class InventoryView(discord.ui.View):
    """Kho đồ /bag — đã bỏ nút & chức năng trồng cây."""

    def __init__(self, owner: discord.User, username: str, display_name: str, avatar_url: str):
        super().__init__(timeout=180)
        self.owner = owner
        self.username = username
        self.display_name = display_name
        self.avatar_url = avatar_url
        self.selected_buff = None
        self.selected_deco = None
        self.status_msg = "Kho đồ cá nhân (dùng /plant để trồng cây)."
        self.refresh_ui()

    def _inv_map(self):
        with get_conn() as conn:
            rows = conn.execute("SELECT item_key, quantity FROM inventory WHERE user_id = ? AND quantity > 0", (self.owner.id,)).fetchall()
            return {r["item_key"]: int(r["quantity"]) for r in rows}

    def _deco_map(self):
        with get_conn() as conn:
            rows = conn.execute("SELECT deco_key, equipped FROM decorations WHERE user_id = ?", (self.owner.id,)).fetchall()
            return {r["deco_key"]: int(r["equipped"]) for r in rows}

    def build_embed(self) -> discord.Embed:
        p = get_player_row(self.owner.id, self.username, self.display_name, self.avatar_url)
        inv = self._inv_map()
        icons = get_equipped_name_icons(self.owner.id)
        suffix = f" {icons}" if icons else ""
        desc = (
            "*" + self.status_msg + "*\n"
            + f"{coin_emoji}: {int(p.get('coins', 0)):,} • {bill_emoji}: {int(p.get('dollars', 0)):,}{bill_emoji} • Buff /drunk: -{int(p.get('drunk_buff_reduction', 0))} ABV"
        )
        embed = discord.Embed(title=f"🎒 KHO ĐỒ • {self.display_name}{suffix}", description=desc, color=discord.Color.purple())
        t_lines = [f"• {v['icon']} {v['name']}: x{inv[k]}" for k, v in COIN_SHOP_ITEMS.items() if inv.get(k, 0) > 0]
        embed.add_field(name="🛠️ Dụng cụ & Hạt giống", value="\n\n".join(t_lines[:10]) if t_lines else "Trống", inline=True)
        m_lines = [f"• {lbl}: x{inv[k]}" for k, lbl in MATERIAL_LABELS.items() if inv.get(k, 0) > 0]
        embed.add_field(name="📦 Nguyên liệu", value="\n\n".join(m_lines) if m_lines else "Trống", inline=True)
        b_lines = []
        for k, v in {**READY_BUFF_ITEMS, **RECIPES}.items():
            if inv.get(k, 0) > 0:
                b_lines.append(f"• {v['icon']} {v['name']}: x{inv[k]} (-{v['buff_reduce']} say)")
        embed.add_field(name="🧪 Đồ Buff", value="\n\n".join(b_lines[:8]) if b_lines else "Trống", inline=False)
        return embed

    def refresh_ui(self):
        self.clear_items()
        inv = self._inv_map()
        decos = self._deco_map()

        for lbl, em, cb in [
            ("Đào đá", "⛏️", self.on_mine),
            ("Câu cá", "🎣", self.on_fish),
        ]:
            b = discord.ui.Button(label=lbl, style=discord.ButtonStyle.secondary, emoji=em, row=0)
            b.callback = cb
            self.add_item(b)

        all_buffs = {**READY_BUFF_ITEMS, **RECIPES}
        owned_buffs = [k for k in all_buffs if inv.get(k, 0) > 0][:25]
        if owned_buffs:
            if self.selected_buff not in owned_buffs:
                self.selected_buff = owned_buffs[0]
            sel_b = discord.ui.Select(
                placeholder="Chọn đồ buff...",
                options=[
                    discord.SelectOption(
                        label=f"{all_buffs[k]['name']} (x{inv[k]})"[:100],
                        emoji=all_buffs[k]["icon"],
                        value=k,
                        default=(k == self.selected_buff),
                    )
                    for k in owned_buffs
                ],
                row=1,
            )
            sel_b.callback = self.on_sel_buff
            self.add_item(sel_b)

        btn_u = discord.ui.Button(label="Dùng Buff", style=discord.ButtonStyle.primary, emoji="🧪", disabled=(not owned_buffs), row=2)
        btn_u.callback = self.on_use_buff
        self.add_item(btn_u)

        owned_decos = [k for k in decos if k in DOLLAR_DECORATIONS][:25]
        if owned_decos:
            if self.selected_deco not in owned_decos:
                self.selected_deco = owned_decos[0]
            sel_d = discord.ui.Select(
                placeholder="Chọn trang trí / danh hiệu...",
                options=[
                    discord.SelectOption(
                        label=f"{DOLLAR_DECORATIONS[k]['name']} ({'Đeo' if decos[k] == 1 else 'Tắt'})"[:100],
                        emoji=DOLLAR_DECORATIONS[k]["icon"],
                        value=k,
                        default=(k == self.selected_deco),
                    )
                    for k in owned_decos
                ],
                row=3,
            )
            sel_d.callback = self.on_sel_deco
            self.add_item(sel_d)
            btn_t = discord.ui.Button(label="Đeo / Tháo", style=discord.ButtonStyle.secondary, emoji="👑", row=4)
            btn_t.callback = self.on_toggle_deco
            self.add_item(btn_t)

    async def on_mine(self, interaction: discord.Interaction):
        _, self.status_msg = execute_mine(self.owner.id)
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_fish(self, interaction: discord.Interaction):
        _, self.status_msg = execute_fish(self.owner.id)
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_sel_buff(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values") or []
        if vals:
            self.selected_buff = vals[0]
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_use_buff(self, interaction: discord.Interaction):
        inv = self._inv_map()
        owned_buffs = [k for k in {**READY_BUFF_ITEMS, **RECIPES} if inv.get(k, 0) > 0]
        if owned_buffs:
            k = self.selected_buff if self.selected_buff in owned_buffs else owned_buffs[0]
            _, self.status_msg = execute_use_buff(self.owner.id, k)
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_sel_deco(self, interaction: discord.Interaction):
        vals = (interaction.data or {}).get("values") or []
        if vals:
            self.selected_deco = vals[0]
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_toggle_deco(self, interaction: discord.Interaction):
        decos = self._deco_map()
        owned_decos = [k for k in decos if k in DOLLAR_DECORATIONS]
        if owned_decos:
            k = self.selected_deco if self.selected_deco in owned_decos else owned_decos[0]
            new_eq = 0 if decos.get(k, 0) == 1 else 1
            with get_conn() as conn:
                conn.execute("UPDATE decorations SET equipped = ? WHERE user_id = ? AND deco_key = ?", (new_eq, self.owner.id, k))
                conn.commit()
            info = DOLLAR_DECORATIONS[k]
            self.status_msg = f"Đã {'đeo' if new_eq == 1 else 'tháo'} {info['icon']} {info['name']}."
        self.refresh_ui()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class FemmeExpansion(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_expansion_db()


class FemmeMiningCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        init_expansion_db()

    @discord.app_commands.command(
        name="mine",
        description="Xuống tầng hầm quầy bar của Femme đào khoáng sản & tìm rương xu (cooldown 10 phút)",
    )
    async def mine_cmd(self, interaction: discord.Interaction):
        res = run_femme_mine(interaction.user)
        view = FemmeMineView(owner=interaction.user)
        if not res["ok"]:
            embed = FemmeMineUI.cooldown(interaction.user, res["cooldown_until"])
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
            return

        pick = res["pickaxe"]
        embed = FemmeMineUI.mine_result(
            user=interaction.user,
            pickaxe_name=f"{pick['icon']} {pick['name']}",
            loot_lines=res["loot_lines"],
            treasure_xu=res["treasure_xu"],
            cooldown_until=res["cooldown_until"],
            mine_count=res["mine_count"],
        )
        await interaction.response.send_message(embed=embed, view=view)

    @discord.app_commands.command(
        name="mineinfo",
        description="Xem sổ tay hầm mỏ của Femme: cuốc hiện tại, số ca đào, kho báu & tỉ lệ rơi",
    )
    async def mineinfo_cmd(self, interaction: discord.Interaction):
        embed = FemmeMineUI.mine_info(interaction.user)
        view = FemmeMineView(owner=interaction.user)
        await interaction.response.send_message(embed=embed, view=view)


async def setup(bot: commands.Bot):
    await bot.add_cog(FemmeMiningCog(bot))
    if bot.get_cog("FemmeExpansion") is None:
        await bot.add_cog(FemmeExpansion(bot))