from datetime import datetime, timedelta, timezone
import os
import random
import re
import sqlite3
import discord
from discord import app_commands
from discord.ext import commands

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

try:
    from core_db import COIN_EMOJI as _CORE_COIN_EMOJI
except ImportError:
    _CORE_COIN_EMOJI = None

# ==========================================
# 1. CẤU HÌNH HẰNG SỐ, GIF & DỮ LIỆU /drunk
# ==========================================
DB_PATH = os.getenv("SQLITE_DB_PATH", "drunk_game.db")

PLAYER_MAX_CAP = 500
BOT_MAX_CAP = 1000
FEMME_DESTRUCTION_THRESHOLD = 100_000
DESTRUCTION_LIVES = 3
DESTRUCTION_WIN_COINS = 10_000
DESTRUCTION_LOSE_CONSOLATION_COINS = 50
DESTRUCTION_TITLE_KEY = "title_alcohol_demon"
DESTRUCTION_TITLE_LABEL = "👹 Quỷ Cồn"

MAX_HAND_SIZE = 6
DRAW_CARD_BASE_COST = 10
DRAW_CARD_STEP_COST = 5
MAX_UPGRADE_LEVEL = 10

XI_DACH_UNLOCK_COINS = 1000
BAR_WIDTH = 12
DIVIDER = "────────────────────────"

COIN_EMOJI = (
    os.getenv("COIN_EMOJI")
    or _CORE_COIN_EMOJI
    or "🪙"
).strip()
COIN_EMOJI_ID = int(os.getenv("COIN_EMOJI_ID", "1581959418613080095"))
COIN_EMOJI_NAME = os.getenv("COIN_EMOJI_NAME", "Cat_coins")
COIN_EMOJI_ANIMATED = os.getenv("COIN_EMOJI_ANIMATED", "true").lower() in ("1", "true", "yes")


def get_coin_emoji() -> str:
    return (
        os.getenv("COIN_EMOJI")
        or _CORE_COIN_EMOJI
        or COIN_EMOJI
        or "🪙"
    ).strip()


def coin_text(amount: int | str | None = None) -> str:
    emoji = get_coin_emoji()
    if amount is None:
        return emoji
    return f"{amount} {emoji}"


def sanitize_select_desc(text: str) -> str:
    # Discord SelectOption.description không render custom emoji (<:name:id> / <a:name:id>)
    cleaned = re.sub(r"<a?:[A-Za-z0-9_]+:[0-9]+>", "🪙", text)
    cleaned = " ".join(cleaned.split())
    return cleaned[:100]


def get_coin_button_emoji() -> discord.PartialEmoji | str:
    emoji = get_coin_emoji()
    if emoji.startswith("<") and emoji.endswith(">") and ":" in emoji:
        body = emoji[1:-1]
        parts = body.split(":")
        if len(parts) == 3 and parts[2].isdigit():
            animated = parts[0] == "a"
            name = parts[1]
            emoji_id = int(parts[2])
            return discord.PartialEmoji(name=name, id=emoji_id, animated=animated)
    return emoji


FEMME_GIF_IDLE = "https://i.redd.it/dos0yyi6s9wh1.gif"
FEMME_GIF_DRUNK = "https://i.redd.it/dos0yyi6s9wh1.gif"
FEMME_GIF_DRINK = (
    "https://preview.redd.it/femme-soule-kit-v0-5876fdfv5t6i1.gif"
    "?auto=webp&s=4cc850c0e9fd496fd596d28ca9dac90ff2b7ff63"
)
GIF_WIN = "https://i.redd.it/bb04blviqx6i1.gif"
GIF_LOSE = (
    "https://image-proxy.bo3.gg/uploads/news/647734/title_image/"
    "webp-caba5531ebed8b4e687b0b4e5a0c01e1.webp.webp?w=1604"
)
GIF_DRAW = "https://embed.pixiv.net/pixivision/en/a/12157/ogimage.jpg"


def get_femme_action_lines() -> dict[str, list[str]]:
    c50 = coin_text(50)
    return {
        "drink": [
            "🔮 *Femme nhấp nhẹ ly:* Thú vị thật, Darling... xem ai trụ được tới cuối bàn.",
            "🍷 *Femme mỉm cười nửa miệng:* Vị này trôi êm hơn Femme tưởng đấy, Darling.",
            "🍸 *Femme xoay ly:* Cứ từ từ, Darling, cuộc chơi mới bắt đầu nóng lên thôi.",
            "🥃 *Femme khẽ thở ra:* Rượu ngon mà uống vội thì phí mất, Darling.",
            "🥂 *Femme liếm nhẹ môi:* Lựa chọn khéo đấy, Darling, nhưng chưa đủ làm Femme chao đảo đâu.",
        ],
        "forced": [
            "🔔 *Femme nhướng mày:* Chơi ép ly thế này mới ra dáng đối thủ chứ, Darling!",
            "🩸 *Femme cười khẩy:* Tưởng chọc được Femme dễ vậy sao, Darling? Đón nhận đi!",
            "🔮 *Femme nghiêng đầu:* Chuyển qua đây à, Darling? Cảm giác cũng lạ đấy.",
            "😈 *Femme khẽ bật cười:* Bắt đầu dùng chiêu rồi sao, Darling? Hấp dẫn hơn rồi đấy.",
        ],
        "femme_win": [
            "🔮 *Femme chạm nhẹ lên môi:* Ngoan nào, Darling... từ giờ mọi nhịp thở của bạn đều nằm trong tay Femme rồi.",
            "🍷 *Femme mỉm cười dịu dàng mà lạnh lẽo:* Say rồi sao? Đừng lo, Femme sẽ giữ phần linh hồn còn lại của Darling thật cẩn thận.",
            "🍸 *Femme xoay ly thủy tinh:* Ván này Femme thắng rồi, Darling. Hãy ở lại đây mãi nhé.",
        ],
        "femme_lose": [
            "💫 *Femme tựa tay lên mặt quầy:* Hôm nay... có vẻ Femme hơi quá tay rồi, Darling. Lần này Femme chịu thua.",
            "🍷 *Femme khẽ cười gượng:* Cạn ly này... coi như phần thắng thuộc về Darling, nhưng Femme vẫn chưa buông tha đâu.",
            "🕯️ *Femme khẽ nhắm mắt:* Tạm gác phần linh hồn ấy lại cho Darling vậy... lần sau sẽ khác.",
        ],
        "destruction_mock": [
            f"😈 *Femme nhếch môi khinh bỉ:* Hết sạch mạng rồi à, Darling? Tưởng chế độ Huỷ Diệt thì gánh nổi Femme sao? Cầm tạm **{c50}** lẻ đi cho đỡ tủi.",
            f"🍷 *Femme cười mỉa nhìn xuống:* Đổ gục nhanh đến thế cơ à, Darling? Nhìn thảm hại thật đấy... lấy **{c50}** rồi đứng dậy tập thêm đi nhé.",
            f"🔮 *Femme khẽ thở dài đầy khinh miệt:* Mới chút cồn đã nằm đo ván rồi sao, Darling? Thưởng cho **{c50}** làm lộ phí về ngủ nhé.",
        ],
    }


FEMME_ACTION_LINES = get_femme_action_lines()

# ==========================================
# 2. 30 LOẠI ĐỒ UỐNG
# ==========================================
DRINKS = [
    {"name": "Sương Sớm Địa Ngục", "abv": 4, "coins": 2, "emoji": "💦"},
    {"name": "Nước Suối Tro Tàn", "abv": 6, "coins": 2, "emoji": "💧"},
    {"name": "Trà Thảo Mộc Lạnh", "abv": 8, "coins": 3, "emoji": "🍵"},
    {"name": "Nước Ép Lựu Đêm", "abv": 10, "coins": 4, "emoji": "🧃"},
    {"name": "Cider Táo Bóng Tối", "abv": 12, "coins": 4, "emoji": "🍏"},
    {"name": "Bia Lúa Mạch Hoang", "abv": 14, "coins": 5, "emoji": "🍺"},
    {"name": "Bia Đen Pandemonium", "abv": 16, "coins": 6, "emoji": "🍻"},
    {"name": "Rượu Mơ Hầm Mộ", "abv": 18, "coins": 7, "emoji": "🍶"},
    {"name": "Sake Tuyết Lạnh", "abv": 20, "coins": 8, "emoji": "🍶"},
    {"name": "Vang Trắng Ánh Trăng", "abv": 22, "coins": 9, "emoji": "🥂"},
    {"name": "Rượu Vang Huyết", "abv": 25, "coins": 10, "emoji": "🍷"},
    {"name": "Sangria Hoa Hồng Đen", "abv": 27, "coins": 11, "emoji": "🌹"},
    {"name": "Mojito Bạc Hà Ma", "abv": 29, "coins": 12, "emoji": "🌿"},
    {"name": "Cocktail Bóng Đêm", "abv": 32, "coins": 14, "emoji": "🍸"},
    {"name": "Negroni Hổ Phách", "abv": 34, "coins": 15, "emoji": "🍊"},
    {"name": "Gin Rừng Sâu", "abv": 36, "coins": 16, "emoji": "🌲"},
    {"name": "Tequila Xương Rồng Lửa", "abv": 38, "coins": 17, "emoji": "🌵"},
    {"name": "Whisky Lửa Ngục", "abv": 40, "coins": 19, "emoji": "🥃"},
    {"name": "Bourbon Gỗ Cháy", "abv": 43, "coins": 20, "emoji": "🔥"},
    {"name": "Brandy Nho Cổ", "abv": 45, "coins": 22, "emoji": "🍇"},
    {"name": "Rum Cốt Ác Quỷ", "abv": 48, "coins": 24, "emoji": "🏴‍☠️"},
    {"name": "Vodka Băng Giá", "abv": 50, "coins": 25, "emoji": "❄️"},
    {"name": "Cognac Hoàng Gia Đêm", "abv": 53, "coins": 27, "emoji": "👑"},
    {"name": "Absinthe Linh Hồn", "abv": 56, "coins": 29, "emoji": "🧪"},
    {"name": "Rượu Rễ Quỷ Đỏ", "abv": 60, "coins": 32, "emoji": "🩸"},
    {"name": "Nọc Rắn Pandemonium", "abv": 65, "coins": 35, "emoji": "🐍"},
    {"name": "Huyết Thanh Hắc Ám", "abv": 70, "coins": 39, "emoji": "⚗️"},
    {"name": "Tinh Chất Lửa Luyện Ngục", "abv": 75, "coins": 43, "emoji": "🌋"},
    {"name": "Mật Hoa Vực Thẳm", "abv": 80, "coins": 48, "emoji": "🕳️"},
    {"name": "Giọt Lệ Nữ Thần Say", "abv": 85, "coins": 55, "emoji": "💎"},
]

# ==========================================
# 3. 28 THẺ BÀI & CẤU HÌNH ĐỘ KHÓ
# ==========================================
GLASS_TARGET_CARDS = {"check", "surge"}

CARD_SPECS = {
    "check": ("🔍 Check", 0, lambda c: f"Chọn 1 ly đã xáo để xem trước đồ uống (+{c} theo cấp Hỗ Trợ)."),
    "cool_off": ("🧊 Cool Off", 20, lambda c: "Giảm 20 độ say (+5/cấp Giải), đổi lại giảm 10 ngưỡng chịu đựng."),
    "soul_transfer": ("🔮 Soul Transfer", 40, lambda c: "Chuyển 25% độ say của bạn sang Femme (+3%/cấp Công, tối đa 60%)."),
    "double_force": ("🔔 Bell of Confusion", 15, lambda c: "Ép Femme nhận thêm 15 độ say (+5/cấp Công)."),
    "surge": ("🔥 Devil's Surge", 10, lambda c: f"Chọn 1 ly để gắn +10 ABV và +10 {c} (+3 ABV & +4 {c}/cấp Hỗ Trợ)."),
    "sober_sip": ("🌿 Bitter Herb", 10, lambda c: f"Giảm 12 độ say (+4/cấp Giải) và nhận +5 {c} (+2 {c}/cấp Giải)."),
    "hex_shot": ("🩸 Blood Hex", 30, lambda c: "Ép Femme +25 ABV (+8/cấp Công), bạn nhận +10 ABV."),
    "cleanse_max": ("🕯️ Candle Blessing", 25, lambda c: "Tăng +15 ngưỡng chịu đựng của bạn (+4/cấp Hỗ Trợ)."),
    "midnight_pour": ("🍸 Midnight Pour", 15, lambda c: "Ép Femme nhận thêm 18 ABV (+5/cấp Công)."),
    "velvet_poison": ("🥀 Velvet Poison", 25, lambda c: "Femme nhận +22 ABV (+7/cấp Công), bạn nhận +6 ABV."),
    "glass_shatter": ("⚡ Glass Shatter", 10, lambda c: f"Xóa mọi buff trên 3 ly và nhận ngay +8 {c}."),
    "frostbite_sip": ("🧊 Frostbite Sip", 15, lambda c: "Giảm 15 độ say (+4/cấp Giải), giảm 6 ngưỡng chịu đựng."),
    "moonlit_dew": ("🍃 Moonlit Dew", 15, lambda c: "Giảm 10 độ say (+3/cấp Giải) và tăng +6 ngưỡng (+2/cấp Hỗ Trợ)."),
    "sovereign_toast": ("👑 Sovereign Toast", 10, lambda c: f"Nhận +15 {c} (+4/cấp Hỗ Trợ), nhưng bạn tăng +8 độ say."),
    "crimson_dividend": ("🪙 Crimson Dividend", 20, lambda c: f"Nhận {c} bằng 10% độ say của bạn (+2%/cấp Hỗ Trợ, tối đa 25 {c})."),
    "mirror_reflux": ("🔄 Mirror Reflux", 35, lambda c: "Đảo ngược mức độ say hiện tại giữa bạn và Femme."),
    "iron_liver": ("🛡️ Iron Liver", 20, lambda c: "Tăng +20 ngưỡng (+5/cấp Hỗ Trợ) và giảm 8 độ say (+2/cấp Giải)."),
    "inferno_shot": ("🔥 Inferno Shot", 35, lambda c: "Ép Femme +30 ABV (+9/cấp Công), bạn nhận +14 ABV."),
    "phantom_veil": ("🌫️ Phantom Veil", 10, lambda c: f"Ẩn lại các ly đã soi và nhận +10 {c} (+3/cấp Hỗ Trợ)."),
    "starlight_drop": ("💎 Starlight Drop", 15, lambda c: f"Nhận +12 {c} (+3/cấp Hỗ Trợ) và giảm 8 độ say (+3/cấp Giải)."),
    "equalizer": ("⚖️ Equalizer", 25, lambda c: "Đưa độ say của người đang cao hơn về mức trung bình 2 bên."),
    "viper_sting": ("🐍 Viper Sting", 15, lambda c: f"Ép Femme +12 ABV (+4/cấp Công) và nhận +8 {c} (+2/cấp Công)."),
    "nightcap_calm": ("🌙 Nightcap Calm", 20, lambda c: "Giảm 18 độ say cho bạn (+5/cấp Giải), Femme cũng giảm 6 độ say."),
    "wild_mix": ("🎲 Wild Mix", 10, lambda c: f"Trộn ngẫu nhiên các hiệu ứng +ABV / +{c} đang gắn trên 3 ly."),
    "ember_ward": ("🕯️ Ember Ward", 15, lambda c: f"Tăng +12 ngưỡng chịu đựng (+3/cấp Hỗ Trợ) và nhận +8 {c}."),
    "blood_moon_sip": ("🍷 Blood Moon Sip", 25, lambda c: f"Cả 2 cùng +14 ABV (+3/cấp Công), bạn nhận +12 {c}."),
    "arctic_tonic": ("❄️ Arctic Tonic", 30, lambda c: "Giảm 25 độ say (+6/cấp Giải), giảm 12 ngưỡng chịu đựng."),
    "overdrive": ("⚡ Overdrive", 20, lambda c: f"Femme +18 ABV (+4/cấp Công) và bạn nhận +14 {c} (+3/cấp Hỗ Trợ)."),
}


def build_cards_dict() -> dict[str, dict]:
    emoji = get_coin_emoji()
    return {
        key: {
            "name": name,
            "desc": desc_fn(emoji),
            "min_intox": min_intox,
        }
        for key, (name, min_intox, desc_fn) in CARD_SPECS.items()
    }


def get_card_info(card_key: str) -> dict:
    name, min_intox, desc_fn = CARD_SPECS[card_key]
    return {
        "name": name,
        "desc": desc_fn(get_coin_emoji()),
        "min_intox": min_intox,
    }


CARDS = build_cards_dict()

DRUNK_DIFFICULTIES = {
    "easy": {
        "label": "🟢 Dễ",
        "max_drink_coins": 5,
        "win_bonus_coins": 25,
        "lose_bonus_coins": 0,
        "lose_wipe_match_coins": False,
        "femme_uses_cards": False,
        "femme_cap_override": None,
        "desc": "siêu dễ, như game gốc",
    },
    "lethal": {
        "label": "💀 Chết Chóc",
        "max_drink_coins": 20,
        "win_bonus_coins": 100,
        "lose_bonus_coins": 0,
        "lose_wipe_match_coins": True,
        "femme_uses_cards": True,
        "femme_cap_override": None,
        "desc": "Femme được dùng thẻ bài, người chơi được ăn cả, ngã mất hết",
    },
    "destruction": {
        "label": "💥 Huỷ Diệt",
        "max_drink_coins": 40,
        "win_bonus_coins": DESTRUCTION_WIN_COINS,
        "lose_bonus_coins": DESTRUCTION_LOSE_CONSOLATION_COINS,
        "lose_wipe_match_coins": False,
        "femme_uses_cards": True,
        "femme_cap_override": FEMME_DESTRUCTION_THRESHOLD,
        "desc": "Femme hoá quỷ, người chơi được ăn cả, ngã mất hết, nhưng thắng thì nhận thưởng cực lớn",
    },
}

FEMME_LETHAL_CARDS = [
    "cool_off",
    "soul_transfer",
    "double_force",
    "sober_sip",
    "midnight_pour",
    "mirror_reflux",
    "equalizer",
    "viper_sting",
    "nightcap_calm",
    "overdrive",
]


# ==========================================
# 4. LỚP TRỢ GIÚP DATABASE & TIỆN ÍCH
# ==========================================
class DrunkStorage:
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._own_conn: sqlite3.Connection | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        external_db = getattr(self.bot, "db", None)
        if external_db is not None and getattr(external_db, "conn", None) is not None:
            return external_db.conn

        external_conn = getattr(self.bot, "conn", None)
        if external_conn is not None:
            return external_conn

        if self._own_conn is None:
            self._own_conn = sqlite3.connect(DB_PATH)
            self._own_conn.row_factory = sqlite3.Row
            self._ensure_schema(self._own_conn)
        return self._own_conn

    def ensure_ready(self):
        c = self.conn
        self._ensure_schema(c)

    @staticmethod
    def _ensure_schema(conn: sqlite3.Connection):
        with conn:
            conn.execute(
                """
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
                    last_daily TEXT NOT NULL DEFAULT '',
                    drunk_buff_reduction INTEGER NOT NULL DEFAULT 0,
                    dollars INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS decorations (
                    user_id INTEGER NOT NULL,
                    deco_key TEXT NOT NULL,
                    equipped INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, deco_key)
                )
                """
            )
            existing_cols = {
                row[1] if isinstance(row, tuple) else row["name"]
                for row in conn.execute("PRAGMA table_info(players)").fetchall()
            }
            extra_cols = {
                "username": "TEXT NOT NULL DEFAULT ''",
                "display_name": "TEXT NOT NULL DEFAULT ''",
                "avatar_url": "TEXT NOT NULL DEFAULT ''",
                "atk_lvl": "INTEGER NOT NULL DEFAULT 0",
                "heal_lvl": "INTEGER NOT NULL DEFAULT 0",
                "sup_lvl": "INTEGER NOT NULL DEFAULT 0",
                "wins": "INTEGER NOT NULL DEFAULT 0",
                "win_streak": "INTEGER NOT NULL DEFAULT 0",
                "max_win_streak": "INTEGER NOT NULL DEFAULT 0",
                "bj_unlocked": "INTEGER NOT NULL DEFAULT 0",
                "last_daily": "TEXT NOT NULL DEFAULT ''",
                "drunk_buff_reduction": "INTEGER NOT NULL DEFAULT 0",
                "dollars": "INTEGER NOT NULL DEFAULT 0",
            }
            for col, col_def in extra_cols.items():
                if col not in existing_cols:
                    conn.execute(f"ALTER TABLE players ADD COLUMN {col} {col_def}")

    @staticmethod
    def xp_needed(level: int) -> int:
        return max(1, level) * 100

    def _sync_bj_unlock_in_tx(
        self, conn: sqlite3.Connection, user_id: int, coins: int, cur_unlocked: int
    ) -> tuple[int, bool]:
        if coins >= XI_DACH_UNLOCK_COINS and not cur_unlocked:
            conn.execute(
                "UPDATE players SET bj_unlocked = 1 WHERE user_id = ?",
                (user_id,),
            )
            return 1, True
        return cur_unlocked, False

    def get_player(
        self,
        user_id: int,
        display_name: str | None = None,
        avatar_url: str | None = None,
        username: str | None = None,
    ) -> dict:
        external_db = getattr(self.bot, "db", None)
        if external_db is not None and hasattr(external_db, "get_player"):
            return external_db.get_player(
                user_id,
                display_name=display_name,
                avatar_url=avatar_url,
                username=username,
            )

        conn = self.conn
        self._ensure_schema(conn)
        row = conn.execute(
            """
            SELECT user_id, username, display_name, avatar_url, level, xp, coins,
                   atk_lvl, heal_lvl, sup_lvl, wins, win_streak, max_win_streak,
                   bj_unlocked, last_daily, drunk_buff_reduction
            FROM players WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        if row is None:
            safe_user = (username or "").strip()
            safe_name = (display_name or safe_user or "").strip()
            safe_avatar = (avatar_url or "").strip()
            with conn:
                conn.execute(
                    """
                    INSERT INTO players (
                        user_id, username, display_name, avatar_url, level, xp, coins,
                        atk_lvl, heal_lvl, sup_lvl, wins, win_streak, max_win_streak,
                        bj_unlocked, last_daily, drunk_buff_reduction
                    )
                    VALUES (?, ?, ?, ?, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, '', 0)
                    """,
                    (user_id, safe_user, safe_name, safe_avatar),
                )
            return {
                "user_id": user_id,
                "username": safe_user,
                "display_name": safe_name,
                "avatar_url": safe_avatar,
                "level": 1,
                "xp": 0,
                "coins": 0,
                "atk_lvl": 0,
                "heal_lvl": 0,
                "sup_lvl": 0,
                "wins": 0,
                "win_streak": 0,
                "max_win_streak": 0,
                "bj_unlocked": 0,
                "last_daily": "",
                "drunk_buff_reduction": 0,
                "just_unlocked_bj": False,
            }

        data = dict(row)
        data["just_unlocked_bj"] = False
        updates = []
        params = []
        if username and username.strip() and username.strip() != data.get("username"):
            updates.append("username = ?")
            params.append(username.strip())
            data["username"] = username.strip()
        if display_name and display_name.strip() and display_name.strip() != data.get("display_name"):
            updates.append("display_name = ?")
            params.append(display_name.strip())
            data["display_name"] = display_name.strip()
        if avatar_url and avatar_url.strip() and avatar_url.strip() != data.get("avatar_url"):
            updates.append("avatar_url = ?")
            params.append(avatar_url.strip())
            data["avatar_url"] = avatar_url.strip()

        with conn:
            if updates:
                params.append(user_id)
                conn.execute(
                    f"UPDATE players SET {', '.join(updates)} WHERE user_id = ?",
                    params,
                )
            new_un, just_un = self._sync_bj_unlock_in_tx(
                conn, user_id, data["coins"], data.get("bj_unlocked", 0)
            )
            data["bj_unlocked"] = new_un
            data["just_unlocked_bj"] = just_un
        return data

    def spend_coins(self, user_id: int, cost: int) -> tuple[bool, int]:
        external_db = getattr(self.bot, "db", None)
        if external_db is not None and hasattr(external_db, "spend_coins"):
            return external_db.spend_coins(user_id, cost)

        data = self.get_player(user_id)
        if data["coins"] < cost:
            return False, data["coins"]
        new_coins = data["coins"] - cost
        with self.conn:
            self.conn.execute(
                "UPDATE players SET coins = ? WHERE user_id = ?",
                (new_coins, user_id),
            )
        return True, new_coins

    def grant_destruction_title(self, user_id: int) -> bool:
        external_db = getattr(self.bot, "db", None)
        if external_db is not None and hasattr(external_db, "grant_destruction_title"):
            return external_db.grant_destruction_title(user_id)

        try:
            with self.conn:
                row = self.conn.execute(
                    "SELECT equipped FROM decorations WHERE user_id = ? AND deco_key = ?",
                    (user_id, DESTRUCTION_TITLE_KEY),
                ).fetchone()
                if row is None:
                    self.conn.execute(
                        "INSERT INTO decorations (user_id, deco_key, equipped) VALUES (?, ?, 1)",
                        (user_id, DESTRUCTION_TITLE_KEY),
                    )
                    return True
                return False
        except sqlite3.Error:
            return False

    def record_match(
        self,
        user_id: int,
        earned_coins: int,
        earned_xp: int,
        outcome: str | None = None,
        game_mode: str = "drunk",
    ) -> dict:
        external_db = getattr(self.bot, "db", None)
        if external_db is not None and hasattr(external_db, "record_match"):
            return external_db.record_match(
                user_id=user_id,
                earned_coins=earned_coins,
                earned_xp=earned_xp,
                outcome=outcome,
                game_mode=game_mode,
            )

        data = self.get_player(user_id)
        level = data["level"]
        xp = data["xp"] + max(0, earned_xp)
        coins = max(0, data["coins"] + max(0, earned_coins))
        wins = data["wins"]
        win_streak = data["win_streak"]
        max_win_streak = data["max_win_streak"]

        if game_mode == "drunk":
            if outcome == "win":
                wins += 1
                win_streak += 1
                if win_streak > max_win_streak:
                    max_win_streak = win_streak
            elif outcome == "lose":
                win_streak = 0

        leveled_up = 0
        while xp >= self.xp_needed(level):
            xp -= self.xp_needed(level)
            level += 1
            leveled_up += 1

        with self.conn:
            self.conn.execute(
                """
                UPDATE players
                SET level = ?, xp = ?, coins = ?, wins = ?, win_streak = ?, max_win_streak = ?
                WHERE user_id = ?
                """,
                (level, xp, coins, wins, win_streak, max_win_streak, user_id),
            )
            new_un, just_un = self._sync_bj_unlock_in_tx(
                self.conn, user_id, coins, data.get("bj_unlocked", 0)
            )

        return {
            "level": level,
            "xp": xp,
            "xp_next": self.xp_needed(level),
            "coins": coins,
            "wins": wins,
            "win_streak": win_streak,
            "max_win_streak": max_win_streak,
            "leveled_up": leveled_up,
            "bj_unlocked": new_un,
            "just_unlocked_bj": just_un or bool(new_un and not data.get("bj_unlocked", 0)),
        }

    def consume_drunk_buff_reduction(self, user_id: int) -> int:
        try:
            row = self.conn.execute(
                "SELECT drunk_buff_reduction FROM players WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            red = int(row["drunk_buff_reduction"] or 0) if row else 0
            if red > 0:
                with self.conn:
                    self.conn.execute(
                        "UPDATE players SET drunk_buff_reduction = 0 WHERE user_id = ?",
                        (user_id,),
                    )
            return red
        except sqlite3.Error:
            return 0


def make_progress_bar(current: int, maximum: int, width: int = BAR_WIDTH) -> str:
    safe_max = max(1, maximum)
    safe_cur = max(0, min(safe_max, current))
    ratio = min(safe_cur / safe_max, 1.0)
    filled = max(0, min(width, int(round(ratio * width))))
    return f"`[{'▓' * filled}{'░' * (width - filled)}]`"


def femme_line(category: str) -> str:
    lines = get_femme_action_lines()
    pool = lines.get(category) or lines["drink"]
    return random.choice(pool)


def calc_player_max_cap(level: int) -> int:
    return min(PLAYER_MAX_CAP, 100 + (level - 1) * 20)


def calc_bot_max_cap(level: int, player_max: int) -> int:
    desired = max(player_max + 40, 150 + (level - 1) * 40)
    return min(BOT_MAX_CAP, max(player_max + 1, desired))


def calc_femme_start_intox(level: int, femme_max: int) -> int:
    return 0


def get_user_avatar_url(user: discord.abc.User) -> str:
    return user.display_avatar.url


def format_bj_unlock_notice(coins: int) -> str:
    return (
        f"🔓 **MỞ KHOÁ CHỨC NĂNG XÌ DÁCH!** Ví của bạn vừa đạt **{coin_text(coins)}** "
        f"(≥ **{coin_text(XI_DACH_UNLOCK_COINS)}**) — từ giờ bạn đã có thể đánh **Xì Dách** cùng **Femme** bằng lệnh `/bj`!"
    )


# ==========================================
# 5. SẢNH DUAL & GIAO DIỆN VÁN ĐẤU (/drunk)
# ==========================================
class DrunkDualLobbyView(discord.ui.View):

    def __init__(
        self,
        storage: DrunkStorage,
        host: discord.User,
        host_profile: dict,
    ):
        super().__init__(timeout=120)
        self.storage = storage
        self.host = host
        self.host_profile = host_profile
        self.partner: discord.User | None = None
        self.partner_profile: dict | None = None
        self.refresh_buttons()

    def build_lobby_embed(self) -> discord.Embed:
        partner_txt = (
            f"{self.partner.mention} (**Lv.{self.partner_profile['level']}**)"
            if self.partner and self.partner_profile
            else "*Đang chờ người chơi thứ 2 bấm **Tham gia Dual**...*"
        )
        embed = discord.Embed(
            title="💥 CHẾ ĐỘ HUỶ DIỆT  •  CHỌN SOLO / DUAL",
            description=(
                f"Mỗi người: **`{DESTRUCTION_LIVES}` mạng**  •  "
                f"Ngưỡng Femme: **`{FEMME_DESTRUCTION_THRESHOLD:,}`**\n"
                f"Thắng: **+{coin_text(f'{DESTRUCTION_WIN_COINS:,}')}**/người + {DESTRUCTION_TITLE_LABEL}  •  "
                f"Thua: **+{coin_text(DESTRUCTION_LOSE_CONSOLATION_COINS)}**\n"
                f"{DIVIDER}\n"
                f"👑 **Chủ bàn:** {self.host.mention} (**Lv.{self.host_profile['level']}**)\n"
                f"🤝 **Đồng đội Dual:** {partner_txt}"
            ),
            color=discord.Color.red(),
        )
        embed.set_thumbnail(url=FEMME_GIF_IDLE)
        return embed

    def refresh_buttons(self):
        self.clear_items()

        btn_join = discord.ui.Button(
            label="Tham gia Dual",
            style=discord.ButtonStyle.primary,
            emoji="👥",
            disabled=(self.partner is not None),
            row=0,
        )
        btn_join.callback = self.on_join_dual
        self.add_item(btn_join)

        btn_start = discord.ui.Button(
            label="Bắt đầu ván",
            style=discord.ButtonStyle.danger,
            emoji="⚔️",
            row=0,
        )
        btn_start.callback = self.on_start_match
        self.add_item(btn_start)

        btn_solo = discord.ui.Button(
            label="Chơi Solo",
            style=discord.ButtonStyle.secondary,
            emoji="👤",
            row=1,
        )
        btn_solo.callback = self.on_play_solo
        self.add_item(btn_solo)

    async def on_join_dual(self, interaction: discord.Interaction):
        if interaction.user.id == self.host.id:
            await interaction.response.send_message(
                "Bạn đã là chủ bàn rồi! Có thể bấm **Bắt đầu ván** hoặc **Chơi Solo**.",
                ephemeral=True,
            )
            return
        if self.partner is not None:
            await interaction.response.send_message(
                "Bàn Dual đã đủ 2 người chơi!",
                ephemeral=True,
            )
            return

        self.partner = interaction.user
        self.partner_profile = self.storage.get_player(
            interaction.user.id,
            interaction.user.display_name,
            get_user_avatar_url(interaction.user),
            username=interaction.user.name,
        )
        self.refresh_buttons()
        await interaction.response.edit_message(
            embed=self.build_lobby_embed(), view=self
        )

    async def on_play_solo(self, interaction: discord.Interaction):
        if interaction.user.id != self.host.id:
            await interaction.response.send_message(
                "Chỉ chủ bàn mới có thể chuyển sang **Chơi Solo**!",
                ephemeral=True,
            )
            return
        self.stop()
        game_view = DrunkGameView(
            self.storage,
            self.host,
            self.host_profile,
            difficulty="destruction",
            partner=None,
            partner_profile=None,
        )
        await interaction.response.edit_message(
            embed=game_view.build_embed(), view=game_view
        )

    async def on_start_match(self, interaction: discord.Interaction):
        if interaction.user.id != self.host.id:
            await interaction.response.send_message(
                "Chỉ chủ bàn mới có thể bắt đầu ván!",
                ephemeral=True,
            )
            return
        self.stop()
        game_view = DrunkGameView(
            self.storage,
            self.host,
            self.host_profile,
            difficulty="destruction",
            partner=self.partner,
            partner_profile=self.partner_profile,
        )
        await interaction.response.edit_message(
            embed=game_view.build_embed(), view=game_view
        )


class DrunkGameView(discord.ui.View):

    def __init__(
        self,
        storage: DrunkStorage,
        player: discord.User,
        profile: dict,
        difficulty: str = "easy",
        partner: discord.User | None = None,
        partner_profile: dict | None = None,
    ):
        super().__init__(timeout=300)
        self.storage = storage
        self.player = player
        self.profile = profile
        self.partner = partner
        self.partner_profile = partner_profile
        self.is_dual = partner is not None and partner_profile is not None
        self.difficulty = difficulty if difficulty in DRUNK_DIFFICULTIES else "easy"
        self.diff_cfg = DRUNK_DIFFICULTIES[self.difficulty]
        self.is_destruction = self.difficulty == "destruction"
        level = profile["level"]

        self.p_intox = 0
        self.p_max = calc_player_max_cap(level)
        self.p_coins = 0
        self.p_lives = DESTRUCTION_LIVES if self.is_destruction else 1

        self.p2_intox = 0
        self.p2_max = (
            calc_player_max_cap(partner_profile["level"])
            if self.is_dual and partner_profile
            else PLAYER_MAX_CAP
        )
        self.p2_coins = 0
        self.p2_lives = (
            DESTRUCTION_LIVES if (self.is_destruction and self.is_dual) else 1
        )

        self.b_max_cap = BOT_MAX_CAP
        self.b_max = BOT_MAX_CAP
        self.b_intox = 0
        self.sync_bot_max()
        self.b_intox = 0

        self.turn = 1
        self.phase = "LOCK"
        self.reroll_used = False
        self.drew_this_turn = False
        self.draws_made = 0
        self.show_drink_gif = False
        self.glasses: list[dict] = []
        self.peeked_glasses: set[int] = set()
        self.glass_mods: dict[int, tuple[int, int]] = {}
        self.pending_glass_card: tuple[int, str] | None = None
        self.pending_reward_cards: list[str] = []
        self.hand: list[str] = []
        mode_tag = "Dual (2 người)" if self.is_dual else "Solo"
        self.log = (
            f"Chế độ **{mode_tag}** đã mở! Chọn **Change** hoặc **Lock In**."
        )

        self.deal_glasses()
        self.update_components()

    def current_draw_cost(self) -> int:
        return DRAW_CARD_BASE_COST + self.draws_made * DRAW_CARD_STEP_COST

    def get_drink_pool(self) -> list[dict]:
        if self.profile["level"] < 5:
            starter_pool = [d for d in DRINKS if d["abv"] <= 25]
            if len(starter_pool) >= 3:
                return starter_pool
        return DRINKS

    def sync_bot_max(self):
        override = self.diff_cfg.get("femme_cap_override")
        if override:
            self.b_max_cap = int(override)
            self.b_max = int(override)
        else:
            self.b_max_cap = BOT_MAX_CAP
            self.b_max = calc_bot_max_cap(self.profile["level"], self.p_max)
        self.b_intox = min(self.b_max_cap, self.b_intox)

    def add_p_intox(self, delta: int, target: str = "p1"):
        if target == "p2" and self.is_dual:
            self.p2_intox = min(PLAYER_MAX_CAP, max(0, self.p2_intox + delta))
        else:
            self.p_intox = min(PLAYER_MAX_CAP, max(0, self.p_intox + delta))

    def add_b_intox(self, delta: int):
        self.b_intox = min(self.b_max_cap, max(0, self.b_intox + delta))

    def format_lives(
        self, lives: int, max_lives: int = DESTRUCTION_LIVES
    ) -> str:
        safe_l = max(0, min(max_lives, lives))
        return (
            "❤️" * safe_l
            + "🖤" * (max_lives - safe_l)
            + f" (`{safe_l}/{max_lives}`)"
        )

    def consume_life_if_needed(self) -> list[str]:
        if not self.is_destruction:
            return []
        notes: list[str] = []
        if self.p_intox >= self.p_max and self.p_lives > 0:
            self.p_lives -= 1
            self.p_intox = 0
            notes.append(
                f"💥 **{self.player.display_name}** chạm ngưỡng say và mất **1 mạng**! "
                f"Còn {self.format_lives(self.p_lives)} — độ say reset về `0`."
            )
        if (
            self.is_dual
            and self.partner
            and self.p2_intox >= self.p2_max
            and self.p2_lives > 0
        ):
            self.p2_lives -= 1
            self.p2_intox = 0
            notes.append(
                f"💥 **{self.partner.display_name}** chạm ngưỡng say và mất **1 mạng**! "
                f"Còn {self.format_lives(self.p2_lives)} — độ say reset về `0`."
            )
        return notes

    def apply_femme_lethal_card(self) -> str | None:
        if not self.diff_cfg["femme_uses_cards"]:
            return None
        if random.random() > 0.65:
            return None

        candidates = list(FEMME_LETHAL_CARDS)
        if self.b_intox <= self.p_intox + 10:
            for risky in ("mirror_reflux", "equalizer"):
                if risky in candidates:
                    candidates.remove(risky)
        if self.b_intox < 20:
            for heal_c in ("cool_off", "nightcap_calm", "sober_sip"):
                if heal_c in candidates:
                    candidates.remove(heal_c)
        if not candidates:
            candidates = ["double_force", "midnight_pour"]

        ckey = random.choice(candidates)
        cname = get_card_info(ckey)["name"]

        if ckey == "cool_off":
            before = self.b_intox
            self.add_b_intox(-22)
            diff_amt = before - self.b_intox
            return f"🃏 Femme dùng **{cname}**: tự giảm **{diff_amt}** độ say."
        if ckey == "soul_transfer":
            if self.b_intox >= 15:
                amt = max(10, int(self.b_intox * 0.25))
                self.add_b_intox(-amt)
                self.add_p_intox(amt, "p1")
                if self.is_dual:
                    self.add_p_intox(amt // 2, "p2")
                return (
                    f"🃏 Femme dùng **{cname}**: chuyển **{amt}** say của Femme "
                    "sang người chơi!"
                )
            dmg = 16
            self.add_p_intox(dmg, "p1")
            if self.is_dual:
                self.add_p_intox(dmg, "p2")
            return f"🃏 Femme dùng **{cname}**: ép **+{dmg} ABV**!"
        if ckey == "double_force":
            dmg = 18
            self.add_p_intox(dmg, "p1")
            if self.is_dual:
                self.add_p_intox(dmg, "p2")
            return f"🃏 Femme dùng **{cname}**: ép thêm **+{dmg} ABV**!"
        if ckey == "sober_sip":
            before = self.b_intox
            self.add_b_intox(-15)
            diff_amt = before - self.b_intox
            return (
                f"🃏 Femme dùng **{cname}**: giảm **{diff_amt}** độ say cho Femme."
            )
        if ckey == "midnight_pour":
            dmg = 20
            self.add_p_intox(dmg, "p1")
            if self.is_dual:
                self.add_p_intox(dmg, "p2")
            return f"🃏 Femme dùng **{cname}**: ép **+{dmg} ABV**!"
        if ckey == "mirror_reflux":
            old_p, old_b = self.p_intox, self.b_intox
            self.p_intox = min(PLAYER_MAX_CAP, old_b)
            self.b_intox = min(self.b_max_cap, old_p)
            return (
                f"🃏 Femme dùng **{cname}**: đảo độ say "
                f"(`{self.p_intox}` ↔ `{self.b_intox}`)!"
            )
        if ckey == "equalizer":
            avg = (self.p_intox + self.b_intox) // 2
            self.p_intox = min(PLAYER_MAX_CAP, max(self.p_intox, avg))
            self.b_intox = min(self.b_max_cap, min(self.b_intox, avg))
            return (
                f"🃏 Femme dùng **{cname}**: đưa độ say về quanh mức **{avg}**."
            )
        if ckey == "viper_sting":
            dmg = 15
            self.add_p_intox(dmg, "p1")
            if self.is_dual:
                self.add_p_intox(dmg, "p2")
            return f"🃏 Femme dùng **{cname}**: cắn **+{dmg} ABV**!"
        if ckey == "nightcap_calm":
            before_b = self.b_intox
            self.add_b_intox(-18)
            self.add_p_intox(6, "p1")
            if self.is_dual:
                self.add_p_intox(6, "p2")
            return (
                f"🃏 Femme dùng **{cname}**: Femme giảm **{before_b - self.b_intox}** say, "
                "người chơi **+6 ABV**!"
            )
        dmg = 20
        self.add_p_intox(dmg, "p1")
        if self.is_dual:
            self.add_p_intox(dmg, "p2")
        return f"🃏 Femme dùng **{cname}**: ép **+{dmg} ABV**!"

    def add_p_max(self, delta: int):
        self.p_max = min(PLAYER_MAX_CAP, max(40, self.p_max + delta))
        self.sync_bot_max()

    def deal_glasses(self):
        self.glasses = random.sample(self.get_drink_pool(), 3)
        self.peeked_glasses.clear()
        self.glass_mods.clear()
        self.pending_glass_card = None

    def collect_reward_cards(self) -> str:
        count = random.randint(1, 2)
        reward_keys = [random.choice(list(CARD_SPECS.keys())) for _ in range(count)]
        added_names = []
        for k in reward_keys:
            if len(self.hand) < MAX_HAND_SIZE:
                self.hand.append(k)
                added_names.append(get_card_info(k)["name"])
            else:
                self.pending_reward_cards.append(k)
        parts = []
        if added_names:
            parts.append(f"+{', '.join(added_names)}")
        if self.pending_reward_cards:
            parts.append(f"chờ chọn/bỏ {len(self.pending_reward_cards)} thẻ")
        return " | ".join(parts)

    def effective_drink_coins(self, g: dict, mod_coins: int = 0) -> int:
        raw = g["coins"] + mod_coins
        return min(self.diff_cfg["max_drink_coins"], max(0, raw))

    def format_glass_line(self, idx: int, revealed: bool) -> str:
        g = self.glasses[idx]
        mod_abv, mod_coins = self.glass_mods.get(idx, (0, 0))
        eff_coins = self.effective_drink_coins(g, mod_coins)
        glass_emoji = "🥂"
        mod_tag = (
            f"\n  ↳ 🔥 *Buff:* `+{mod_abv} ABV` • **+{coin_text(mod_coins)}**"
            if (mod_abv or mod_coins)
            else ""
        )
        if revealed or idx in self.peeked_glasses:
            eye = "👁️ " if (not revealed and idx in self.peeked_glasses) else ""
            return (
                f"• {glass_emoji} **{idx + 1}** — {eye}{g['emoji']} **{g['name']}**\n"
                f"  `+{g['abv'] + mod_abv} ABV`  •  **+{coin_text(eff_coins)}**"
                f"{mod_tag}"
            )
        return f"• {glass_emoji} **{idx + 1}** — ❓ *Đang ẩn*{mod_tag}"

    def render_bar(self, current: int, maximum: int, cap: int) -> str:
        safe_max = max(1, min(cap, maximum))
        safe_cur = min(cap, max(0, current))
        pct = min(100, int((safe_cur / safe_max) * 100))
        bar = make_progress_bar(safe_cur, safe_max)
        return f"{bar}\n**`{safe_cur}` / `{safe_max}`** (`{pct}%`)"

    def current_gif_url(self) -> str:
        if self.show_drink_gif:
            return FEMME_GIF_DRINK
        if self.b_intox >= int(self.b_max * 0.7):
            return FEMME_GIF_DRUNK
        return FEMME_GIF_IDLE

    def build_embed(self) -> discord.Embed:
        coin_icon = get_coin_emoji()
        color = (
            discord.Color.orange()
            if self.pending_reward_cards
            else (
                discord.Color.gold()
                if self.phase == "LOCK"
                else discord.Color.purple()
            )
        )
        short_log = self.log if len(self.log) <= 650 else self.log[:647] + "..."
        phase_label = "🔒 Chốt bàn" if self.phase == "LOCK" else "🍷 Chọn ly"
        mode_tag = "👥 Dual" if self.is_dual else "👤 Solo"
        coins_line = (
            f"{coin_icon} **P1/P2:** `{self.p_coins}` / `{self.p2_coins}`"
            if self.is_dual
            else f"{coin_icon} **ván:** `{self.p_coins}`  •  💳 **Ví:** `{self.profile['coins']}`"
        )
        embed = discord.Embed(
            title=f"🍷 DRUNKEN GODDESS REFLUX  •  {self.diff_cfg['label']} ({mode_tag})",
            description=(
                f"**Lượt {self.turn}**  •  **Giai đoạn:** {phase_label}\n"
                f"{coins_line}  •  "
                f"🃏 **Bài:** `{len(self.hand)}/{MAX_HAND_SIZE}`\n"
                f"{DIVIDER}\n"
                f"💬 {short_log}"
            ),
            color=color,
        )

        p1_val = self.render_bar(self.p_intox, self.p_max, PLAYER_MAX_CAP)
        if self.is_destruction:
            p1_val = f"Mạng: {self.format_lives(self.p_lives)}\n{p1_val}"
        embed.add_field(
            name=f"🧑 {self.player.display_name}  •  Lv.{self.profile['level']}",
            value=p1_val,
            inline=True,
        )
        if self.is_dual and self.partner and self.partner_profile:
            p2_val = self.render_bar(self.p2_intox, self.p2_max, PLAYER_MAX_CAP)
            if self.is_destruction:
                p2_val = f"Mạng: {self.format_lives(self.p2_lives)}\n{p2_val}"
            embed.add_field(
                name=f"🤝 {self.partner.display_name}  •  Lv.{self.partner_profile['level']}",
                value=p2_val,
                inline=True,
            )
        embed.add_field(
            name="😈 Femme  •  Quầy Rượu",
            value=self.render_bar(self.b_intox, self.b_max, self.b_max_cap),
            inline=True,
        )

        if self.pending_reward_cards:
            next_card = get_card_info(self.pending_reward_cards[0])
            embed.add_field(
                name="♻️ Tay Bài Đầy (6/6) — Đổi Hoặc Bỏ Thẻ",
                value=(
                    f"Thẻ tặng: **{next_card['name']}**\n"
                    f"*{next_card['desc']}*\n"
                    f"Còn chờ xử lý: **`{len(self.pending_reward_cards)}`** thẻ"
                ),
                inline=False,
            )

        glass_lines = [
            self.format_glass_line(i, revealed=(self.phase == "LOCK"))
            for i in range(3)
        ]
        glass_title = (
            "🍸 Bàn Rượu (Đang Mở)"
            if self.phase == "LOCK"
            else "❓ Bàn Rượu (Đã Xáo Trộn)"
        )
        embed.add_field(
            name=glass_title,
            value="\n\n".join(glass_lines),
            inline=False,
        )

        if self.hand:
            hand_lines = []
            for c in self.hand[:MAX_HAND_SIZE]:
                cinfo = get_card_info(c)
                hand_lines.append(
                    f"• **{cinfo['name']}** *(Say ≥ `{cinfo['min_intox']}`)*\n"
                    f"  {cinfo['desc']}"
                )
            embed.add_field(
                name=f"🃏 Bài Trên Tay ({len(self.hand)}/{MAX_HAND_SIZE})",
                value="\n".join(hand_lines),
                inline=False,
            )

        embed.set_image(url=self.current_gif_url())
        embed.set_footer(text=f"{self.diff_cfg['desc']}")
        return embed

    def add_draw_button(self):
        cost = self.current_draw_cost()
        btn_draw = discord.ui.Button(
            label=f"Rút ({cost} xu)" if not self.drew_this_turn else "Đã rút",
            style=discord.ButtonStyle.blurple,
            emoji=get_coin_button_emoji(),
            disabled=(
                self.drew_this_turn
                or len(self.hand) >= MAX_HAND_SIZE
                or bool(self.pending_reward_cards)
            ),
            row=1,
        )
        btn_draw.callback = self.on_draw_card
        self.add_item(btn_draw)

    def advance_after_reward_resolved(self):
        if self.pending_reward_cards:
            self.log += f" (Còn `{len(self.pending_reward_cards)}` thẻ thưởng.)"
        else:
            self.turn += 1
            self.phase = "LOCK"
            self.reroll_used = False
            self.drew_this_turn = False
            self.show_drink_gif = False
            self.deal_glasses()

    def update_components(self):
        self.clear_items()

        if self.pending_reward_cards:
            options = [
                discord.SelectOption(
                    label=f"Xóa: {get_card_info(card_key)['name']}"[:100],
                    value=str(idx),
                    description=sanitize_select_desc(get_card_info(card_key)["desc"]),
                )
                for idx, card_key in enumerate(self.hand)
            ]
            select_discard = discord.ui.Select(
                placeholder="♻️ Chọn 1 thẻ trên tay để xóa & nhận thẻ mới...",
                options=options,
                row=0,
            )
            select_discard.callback = self.on_discard_for_reward
            self.add_item(select_discard)

            btn_skip = discord.ui.Button(
                label="Bỏ qua thẻ tặng",
                style=discord.ButtonStyle.secondary,
                emoji="⏭️",
                row=1,
            )
            btn_skip.callback = self.on_skip_reward_card
            self.add_item(btn_skip)
            return

        if self.phase == "LOCK":
            btn_lock = discord.ui.Button(
                label="Lock In",
                style=discord.ButtonStyle.success,
                emoji="🔒",
                row=0,
            )
            btn_lock.callback = self.on_lock
            self.add_item(btn_lock)

            btn_change = discord.ui.Button(
                label="Change",
                style=discord.ButtonStyle.secondary,
                emoji="🔄",
                disabled=self.reroll_used,
                row=0,
            )
            btn_change.callback = self.on_change
            self.add_item(btn_change)

            self.add_draw_button()
            return

        if self.pending_glass_card is not None:
            _, card_key = self.pending_glass_card
            tag = "Soi" if card_key == "check" else "Tăng"
            emoji = "🔍" if card_key == "check" else "🔥"
            for i in range(3):
                btn_target = discord.ui.Button(
                    label=f"{tag} Ly {i+1}",
                    style=discord.ButtonStyle.success,
                    emoji=emoji,
                    custom_id=f"target_{i}",
                    row=0,
                )
                btn_target.callback = self.make_target_glass_callback(i)
                self.add_item(btn_target)

            btn_cancel = discord.ui.Button(
                label="Hủy",
                style=discord.ButtonStyle.secondary,
                row=1,
            )
            btn_cancel.callback = self.on_cancel_target
            self.add_item(btn_cancel)
            return

        if self.hand:
            options = [
                discord.SelectOption(
                    label=(
                        f"{get_card_info(card_key)['name']}"
                        f" (Say ≥{get_card_info(card_key)['min_intox']})"
                    )[:100],
                    value=f"{idx}:{card_key}",
                    description=sanitize_select_desc(get_card_info(card_key)["desc"]),
                )
                for idx, card_key in enumerate(self.hand)
            ]
            select = discord.ui.Select(
                placeholder="🃏 Chọn thẻ bài...",
                options=options,
                row=0,
            )
            select.callback = self.on_use_card
            self.add_item(select)

        self.add_draw_button()

        for i in range(3):
            btn_glass = discord.ui.Button(
                label=f"Ly {i+1}",
                style=discord.ButtonStyle.primary,
                emoji="🥂",
                custom_id=f"pick_{i}",
                row=2,
            )
            btn_glass.callback = self.make_pick_callback(i)
            self.add_item(btn_glass)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        allowed_ids = {self.player.id}
        if self.is_dual and self.partner:
            allowed_ids.add(self.partner.id)
        if interaction.user.id not in allowed_ids:
            await interaction.response.send_message(
                "Đây không phải bàn rượu của bạn!", ephemeral=True
            )
            return False
        return True

    async def on_discard_for_reward(self, interaction: discord.Interaction):
        values = (interaction.data or {}).get("values") or []
        if not values or not self.pending_reward_cards:
            await interaction.response.defer()
            return

        discard_idx = int(values[0])
        if 0 <= discard_idx < len(self.hand):
            removed_key = self.hand.pop(discard_idx)
            incoming_key = self.pending_reward_cards.pop(0)
            self.hand.append(incoming_key)
            self.log = (
                f"♻️ Đã xóa **{get_card_info(removed_key)['name']}**, thêm"
                f" **{get_card_info(incoming_key)['name']}**."
            )

        self.show_drink_gif = False
        self.advance_after_reward_resolved()
        self.update_components()
        await interaction.response.edit_message(
            embed=self.build_embed(), view=self
        )

    async def on_skip_reward_card(self, interaction: discord.Interaction):
        if not self.pending_reward_cards:
            await interaction.response.defer()
            return

        skipped_key = self.pending_reward_cards.pop(0)
        self.log = f"⏭️ Đã bỏ qua thẻ tặng **{get_card_info(skipped_key)['name']}**."

        self.show_drink_gif = False
        self.advance_after_reward_resolved()
        self.update_components()
        await interaction.response.edit_message(
            embed=self.build_embed(), view=self
        )

    def pay_draw_cost(
        self, cost: int, actor_id: int | None = None
    ) -> tuple[bool, str]:
        uid = actor_id or self.player.id
        is_p2 = bool(self.is_dual and self.partner and uid == self.partner.id)
        prof = (
            self.partner_profile
            if is_p2 and self.partner_profile
            else self.profile
        )
        match_coins = self.p2_coins if is_p2 else self.p_coins

        total_available = prof["coins"] + match_coins
        if total_available < cost:
            return (
                False,
                f"Cần **{coin_text(cost)}**, bạn đang có **{coin_text(total_available)}**.",
            )

        from_wallet = min(prof["coins"], cost)
        from_match = cost - from_wallet

        if from_wallet > 0:
            ok, rem_wallet = self.storage.spend_coins(uid, from_wallet)
            if not ok:
                return False, f"Không thể trừ {get_coin_emoji()}."
            prof["coins"] = rem_wallet

        if from_match > 0:
            if is_p2:
                self.p2_coins -= from_match
            else:
                self.p_coins -= from_match

        return True, f"-**{coin_text(cost)}**"

    async def on_cancel_target(self, interaction: discord.Interaction):
        self.pending_glass_card = None
        self.log = "Đã hủy chọn ly."
        self.update_components()
        await interaction.response.edit_message(
            embed=self.build_embed(), view=self
        )

    async def on_draw_card(self, interaction: discord.Interaction):
        if len(self.hand) >= MAX_HAND_SIZE:
            await interaction.response.send_message(
                f"❌ Tối đa **{MAX_HAND_SIZE} thẻ** trên tay!",
                ephemeral=True,
            )
            return

        if self.drew_this_turn:
            await interaction.response.send_message(
                "❌ Lượt này đã rút thẻ rồi!",
                ephemeral=True,
            )
            return

        cost = self.current_draw_cost()
        ok, info_msg = self.pay_draw_cost(cost, actor_id=interaction.user.id)
        if not ok:
            await interaction.response.send_message(
                f"❌ {info_msg}",
                ephemeral=True,
            )
            return

        self.show_drink_gif = False
        self.draws_made += 1
        new_card = random.choice(list(CARD_SPECS.keys()))
        self.hand.append(new_card)
        self.drew_this_turn = True
        self.log = (
            f"🃏 {interaction.user.display_name} rút **{get_card_info(new_card)['name']}** "
            f"({info_msg})."
        )
        self.update_components()
        await interaction.response.edit_message(
            embed=self.build_embed(), view=self
        )

    async def on_change(self, interaction: discord.Interaction):
        self.show_drink_gif = False
        self.reroll_used = True
        self.deal_glasses()
        self.log = "Đã đổi dàn ly mới."
        self.update_components()
        await interaction.response.edit_message(
            embed=self.build_embed(), view=self
        )

    async def on_lock(self, interaction: discord.Interaction):
        self.show_drink_gif = False
        random.shuffle(self.glasses)
        self.peeked_glasses.clear()
        self.glass_mods.clear()
        self.pending_glass_card = None
        self.phase = "PICK"
        self.log = "Đã xáo trộn 3 ly!"
        self.update_components()
        await interaction.response.edit_message(
            embed=self.build_embed(), view=self
        )

    def make_target_glass_callback(self, glass_idx: int):
        async def callback(interaction: discord.Interaction):
            if self.pending_glass_card is None:
                await interaction.response.defer()
                return

            card_idx, card_key = self.pending_glass_card
            self.pending_glass_card = None
            if (
                0 <= card_idx < len(self.hand)
                and self.hand[card_idx] == card_key
            ):
                self.hand.pop(card_idx)

            sup_lvl = self.profile["sup_lvl"]

            if card_key == "check":
                self.peeked_glasses.add(glass_idx)
                g = self.glasses[glass_idx]
                mod_abv, mod_coins = self.glass_mods.get(glass_idx, (0, 0))
                bonus_coins = sup_lvl * 2
                self.p_coins += bonus_coins
                eff_c = self.effective_drink_coins(g, mod_coins)
                self.log = (
                    f"🔍 Soi **Ly {glass_idx+1}**: {g['emoji']} **{g['name']}**"
                    f" (`+{g['abv'] + mod_abv} ABV`,"
                    f" **+{coin_text(eff_c)}**)."
                )
            elif card_key == "surge":
                add_abv = 10 + sup_lvl * 3
                add_coins = 10 + sup_lvl * 4
                cur_abv, cur_coins = self.glass_mods.get(glass_idx, (0, 0))
                self.glass_mods[glass_idx] = (
                    cur_abv + add_abv,
                    cur_coins + add_coins,
                )
                self.log = (
                    f"🔥 Ly {glass_idx+1} nhận `+{add_abv} ABV` &"
                    f" **+{coin_text(add_coins)}."
                )

            self.update_components()
            await interaction.response.edit_message(
                embed=self.build_embed(), view=self
            )

        return callback

    async def on_use_card(self, interaction: discord.Interaction):
        values = (interaction.data or {}).get("values") or []
        if not values:
            await interaction.response.defer()
            return

        raw_val = values[0]
        idx_str, card_key = raw_val.split(":")
        card_idx = int(idx_str)
        card = get_card_info(card_key)

        if self.p_intox < card["min_intox"]:
            await interaction.response.send_message(
                f"❌ Cần độ say ≥ {card['min_intox']} để dùng {card['name']}!",
                ephemeral=True,
            )
            return

        if card_key in GLASS_TARGET_CARDS:
            self.pending_glass_card = (card_idx, card_key)
            self.log = f"🎯 Chọn ly để dùng **."
            self.update_components()
            await interaction.response.edit_message(
                embed=self.build_embed(), view=self
            )
            return

        self.show_drink_gif = False
        self.hand.pop(card_idx)
        atk_lvl = self.profile["atk_lvl"]
        heal_lvl = self.profile["heal_lvl"]
        sup_lvl = self.profile["sup_lvl"]

        if card_key == "cool_off":
            heal_amt = 20 + heal_lvl * 5
            self.add_p_intox(-heal_amt, "p1")
            self.add_p_max(-10)
            self.log = f"🧊 Giảm **{heal_amt}** say, ngưỡng còn **{self.p_max}**."
        elif card_key == "soul_transfer":
            pct = min(0.60, 0.25 + atk_lvl * 0.03)
            transfer = int(self.p_intox * pct)
            self.add_p_intox(-transfer, "p1")
            self.add_b_intox(transfer)
            self.log = (
                f"🔮 Chuyển **{transfer}** say sang Femme!\n{femme_line('forced')}"
            )
        elif card_key == "double_force":
            dmg = 15 + atk_lvl * 5
            self.add_b_intox(dmg)
            self.log = (
                f"🔔 Ép Femme thêm **{dmg} ABV**!\n{femme_line('forced')}"
            )
        elif card_key == "sober_sip":
            heal_amt = 12 + heal_lvl * 4
            gain_coins = 5 + heal_lvl * 2
            self.add_p_intox(-heal_amt, "p1")
            self.p_coins += gain_coins
            self.log = f"🌿 Giảm **{heal_amt}** say, nhận **+{coin_text(gain_coins)}**."
        elif card_key == "hex_shot":
            dmg = 25 + atk_lvl * 8
            self.add_b_intox(dmg)
            self.add_p_intox(10, "p1")
            self.log = (
                f"🩸 Femme **+{dmg} ABV**, bạn **+10 ABV**.\n{femme_line('forced')}"
            )
        elif card_key == "cleanse_max":
            max_gain = 15 + sup_lvl * 4
            self.add_p_max(max_gain)
            self.log = f"🕯️ Ngưỡng chịu đựng lên **{self.p_max}**."
        elif card_key == "midnight_pour":
            dmg = 18 + atk_lvl * 5
            self.add_b_intox(dmg)
            self.log = f"🍸 Ép Femme **+{dmg} ABV**!\n{femme_line('forced')}"
        elif card_key == "velvet_poison":
            dmg = 22 + atk_lvl * 7
            self.add_b_intox(dmg)
            self.add_p_intox(6, "p1")
            self.log = (
                f"🥀 Femme **+{dmg} ABV**, bạn **+6 ABV**.\n{femme_line('forced')}"
            )
        elif card_key == "glass_shatter":
            self.glass_mods.clear()
            self.p_coins += 8
            self.log = f"⚡ Xóa toàn bộ buff trên 3 ly, nhận **+{coin_text(8)}**."
        elif card_key == "frostbite_sip":
            heal_amt = 15 + heal_lvl * 4
            self.add_p_intox(-heal_amt, "p1")
            self.add_p_max(-6)
            self.log = f"🧊 Giảm **{heal_amt}** say, ngưỡng còn **{self.p_max}**."
        elif card_key == "moonlit_dew":
            heal_amt = 10 + heal_lvl * 3
            max_gain = 6 + sup_lvl * 2
            self.add_p_intox(-heal_amt, "p1")
            self.add_p_max(max_gain)
            self.log = f"🍃 Giảm **{heal_amt}** say, ngưỡng lên **{self.p_max}**."
        elif card_key == "sovereign_toast":
            gain_coins = 15 + sup_lvl * 4
            self.p_coins += gain_coins
            self.add_p_intox(8, "p1")
            self.log = f"👑 Nhận **+{coin_text(gain_coins)}**, bạn **+8 ABV**."
        elif card_key == "crimson_dividend":
            pct = 0.10 + sup_lvl * 0.02
            gain_coins = min(25, int(self.p_intox * pct))
            self.p_coins += gain_coins
            self.log = f"🪙 Nhận **+{coin_text(gain_coins)}** từ độ say hiện tại."
        elif card_key == "mirror_reflux":
            old_p = self.p_intox
            old_b = self.b_intox
            self.p_intox = min(PLAYER_MAX_CAP, old_b)
            self.b_intox = min(self.b_max_cap, old_p)
            self.log = (
                f"🔄 Đảo độ say: Bạn `{self.p_intox}` ↔ Femme `{self.b_intox}`. "
                f"{femme_line('forced')}"
            )
        elif card_key == "iron_liver":
            max_gain = 20 + sup_lvl * 5
            heal_amt = 8 + heal_lvl * 2
            self.add_p_max(max_gain)
            self.add_p_intox(-heal_amt, "p1")
            self.log = f"🛡️ Ngưỡng lên **{self.p_max}**, giảm **{heal_amt}** say."
        elif card_key == "inferno_shot":
            dmg = 30 + atk_lvl * 9
            self.add_b_intox(dmg)
            self.add_p_intox(14, "p1")
            self.log = (
                f"🔥 Femme **+{dmg} ABV**, bạn **+14 ABV**.\n{femme_line('forced')}"
            )
        elif card_key == "phantom_veil":
            gain_coins = 10 + sup_lvl * 3
            self.peeked_glasses.clear()
            self.p_coins += gain_coins
            self.log = (
                f"🌫️ Ẩn lại các ly đã soi, nhận **+{coin_text(gain_coins)}**."
            )
        elif card_key == "starlight_drop":
            gain_coins = 12 + sup_lvl * 3
            heal_amt = 8 + heal_lvl * 3
            self.p_coins += gain_coins
            self.add_p_intox(-heal_amt, "p1")
            self.log = f"💎 Nhận **+{coin_text(gain_coins)}**, giảm **{heal_amt}** say."
        elif card_key == "equalizer":
            avg = (self.p_intox + self.b_intox) // 2
            if self.p_intox >= self.b_intox:
                self.p_intox = min(PLAYER_MAX_CAP, avg)
            else:
                self.b_intox = min(self.b_max_cap, avg)
            self.log = (
                f"⚖️ Cân bằng độ say về mức **{avg}**.\n{femme_line('forced')}"
            )
        elif card_key == "viper_sting":
            dmg = 12 + atk_lvl * 4
            gain_coins = 8 + atk_lvl * 2
            self.add_b_intox(dmg)
            self.p_coins += gain_coins
            self.log = (
                f"🐍 Femme **+{dmg} ABV**, nhận **+{coin_text(gain_coins)}**.\n"
                f"{femme_line('forced')}"
            )
        elif card_key == "nightcap_calm":
            heal_amt = 18 + heal_lvl * 5
            self.add_p_intox(-heal_amt, "p1")
            self.add_b_intox(-6)
            self.log = (
                f"🌙 Giảm **{heal_amt}** say cho bạn, Femme giảm **6** say."
            )
        elif card_key == "wild_mix":
            if self.glass_mods:
                items = list(self.glass_mods.values())
                random.shuffle(items)
                keys = list(self.glass_mods.keys())
                self.glass_mods = dict(zip(keys, items))
            self.log = "🎲 Đã trộn ngẫu nhiên các buff trên 3 ly."
        elif card_key == "ember_ward":
            max_gain = 12 + sup_lvl * 3
            self.add_p_max(max_gain)
            self.p_coins += 8
            self.log = f"🕯️ Ngưỡng lên **{self.p_max}**, nhận **+{coin_text(8)}**."
        elif card_key == "blood_moon_sip":
            dmg = 14 + atk_lvl * 3
            self.add_p_intox(dmg, "p1")
            self.add_b_intox(dmg)
            self.p_coins += 12
            self.log = (
                f"🍷 Cả hai **+{dmg} ABV**, nhận **+{coin_text(12)}**.\n{femme_line('forced')}"
            )
        elif card_key == "arctic_tonic":
            heal_amt = 25 + heal_lvl * 6
            self.add_p_intox(-heal_amt, "p1")
            self.add_p_max(-12)
            self.log = f"❄️ Giảm **{heal_amt}** say, ngưỡng còn **{self.p_max}**."
        elif card_key == "overdrive":
            dmg = 18 + atk_lvl * 4
            gain_coins = 14 + sup_lvl * 3
            self.add_b_intox(dmg)
            self.p_coins += gain_coins
            self.log = (
                f"⚡ Femme **+{dmg} ABV**, nhận **+{coin_text(gain_coins)}**.\n"
                f"{femme_line('forced')}"
            )

        if await self.check_game_over(interaction):
            return

        self.update_components()
        await interaction.response.edit_message(
            embed=self.build_embed(), view=self
        )

    def make_pick_callback(self, player_choice: int):
        async def callback(interaction: discord.Interaction):
            remaining = [i for i in range(3) if i != player_choice]
            boss_choice = random.choice(remaining)

            p_drink = self.glasses[player_choice]
            b_drink = self.glasses[boss_choice]

            p_mod_abv, p_mod_coins = self.glass_mods.get(player_choice, (0, 0))
            b_mod_abv, _ = self.glass_mods.get(boss_choice, (0, 0))

            p_abv_gain = p_drink["abv"] + p_mod_abv
            coins_gain = self.effective_drink_coins(p_drink, p_mod_coins)
            b_abv_gain = b_drink["abv"] + b_mod_abv

            is_p2_actor = bool(
                self.is_dual
                and self.partner
                and interaction.user.id == self.partner.id
            )
            actor_uid = (
                self.partner.id
                if is_p2_actor and self.partner
                else self.player.id
            )
            target_key = "p2" if is_p2_actor else "p1"

            buff_note = ""
            red = self.storage.consume_drunk_buff_reduction(actor_uid)
            if red > 0:
                actual_p_gain = max(2, p_abv_gain - red)
                saved_pts = p_abv_gain - actual_p_gain
                p_abv_gain = actual_p_gain
                if saved_pts > 0:
                    buff_note = f" *(Buff nhẹ giảm `-{saved_pts}` ABV)*"

            self.add_p_intox(p_abv_gain, target_key)
            self.add_b_intox(b_abv_gain)
            if is_p2_actor:
                self.p2_coins += coins_gain
            else:
                self.p_coins += coins_gain

            femme_card_note = self.apply_femme_lethal_card()
            femme_card_line = f"\n{femme_card_note}" if femme_card_note else ""

            base_log = (
                f"**{interaction.user.display_name}** uống **Ly {player_choice+1}** "
                f"({p_drink['name']} `+{p_abv_gain} ABV`{buff_note}, "
                f"**+{coin_text(coins_gain)}**) • Femme **Ly {boss_choice+1}** "
                f"({b_drink['name']} `+{b_abv_gain} ABV`).\n"
                f"{femme_line('drink')}{femme_card_line}"
            )

            self.log = base_log
            if await self.check_game_over(interaction):
                return

            self.show_drink_gif = True
            reward_txt = self.collect_reward_cards()
            self.log = f"{self.log}\n🎁 Thưởng lượt: {reward_txt}"

            if not self.pending_reward_cards:
                self.turn += 1
                self.phase = "LOCK"
                self.reroll_used = False
                self.drew_this_turn = False
                self.deal_glasses()

            self.update_components()
            await interaction.response.edit_message(
                embed=self.build_embed(), view=self
            )

        return callback

    async def check_game_over(self, interaction: discord.Interaction) -> bool:
        life_notes = self.consume_life_if_needed()
        if life_notes:
            self.log = self.log + "\n" + "\n".join(life_notes)

        if self.is_destruction:
            p_lost = (
                (self.p_lives <= 0 and self.p2_lives <= 0)
                if self.is_dual
                else (self.p_lives <= 0)
            )
        else:
            p1_lost = self.p_intox >= self.p_max
            p2_lost = self.p2_intox >= self.p2_max if self.is_dual else False
            p_lost = (p1_lost and p2_lost) if self.is_dual else p1_lost

        b_lost = self.b_intox >= self.b_max

        if not p_lost and not b_lost:
            return False

        self.clear_items()
        embed = self.build_embed()

        earned_xp = 25 + (self.p_intox // 5) + (self.b_intox // 5)
        outcome: str | None = None
        title_granted_p1 = False
        title_granted_p2 = False
        femme_lines = get_femme_action_lines()

        if p_lost and b_lost:
            embed.title = f"🤝 HÒA VÁN RƯỢU  •  {self.diff_cfg['label']}"
            embed.description = (
                f"Cả hai cùng chạm ngưỡng say ở **Lượt {self.turn}**!\n{DIVIDER}"
            )
            embed.color = discord.Color.light_grey()
            embed.set_image(url=GIF_DRAW)
        elif b_lost:
            outcome = "win"
            if self.is_destruction:
                self.p_coins = DESTRUCTION_WIN_COINS
                if self.is_dual:
                    self.p2_coins = DESTRUCTION_WIN_COINS
                title_granted_p1 = self.storage.grant_destruction_title(
                    self.player.id
                )
                if self.is_dual and self.partner:
                    title_granted_p2 = self.storage.grant_destruction_title(
                        self.partner.id
                    )
                earned_xp += 120
                title_line = (
                    f"\n🏅 **Danh hiệu nhận được:** **{DESTRUCTION_TITLE_LABEL}**"
                    + (
                        " *(Mới mở khoá!)*"
                        if (title_granted_p1 or title_granted_p2)
                        else " *(Đã sở hữu)*"
                    )
                )
                embed.title = (
                    f"🏆 CHIẾN THẮNG (+{coin_text(f'{DESTRUCTION_WIN_COINS:,}')}"
                    f"/người)  •  {self.diff_cfg['label']}"
                )
            else:
                win_bonus = self.diff_cfg["win_bonus_coins"]
                self.p_coins += win_bonus
                if self.is_dual:
                    self.p2_coins += win_bonus
                earned_xp += 45
                title_line = ""
                embed.title = (
                    f"🏆 CHIẾN THẮNG (+{coin_text(win_bonus)})"
                    f"  •  {self.diff_cfg['label']}"
                )

            embed.description = (
                "Femme đã thua cuộc, linh hồn của Femme đã bị khuất phục.\n"
                f"{random.choice(femme_lines['femme_lose'])}{title_line}\n{DIVIDER}"
            )
            embed.color = discord.Color.green()
            embed.set_image(url=GIF_WIN)
        else:
            outcome = "lose"
            if self.is_destruction:
                self.p_coins = DESTRUCTION_LOSE_CONSOLATION_COINS
                if self.is_dual:
                    self.p2_coins = DESTRUCTION_LOSE_CONSOLATION_COINS
                earned_xp += 20
                mock_line = random.choice(femme_lines["destruction_mock"])
                embed.title = (
                    f"💀 GỤC NGÃ (+{coin_text(DESTRUCTION_LOSE_CONSOLATION_COINS)})"
                    f"  •  {self.diff_cfg['label']}"
                )
                embed.description = (
                    f"{mock_line}\n"
                    f"🎁 **Quà an ủi:** **+{coin_text(DESTRUCTION_LOSE_CONSOLATION_COINS)}**\n{DIVIDER}"
                )
            else:
                lost_match_coins = self.p_coins
                if self.diff_cfg["lose_wipe_match_coins"]:
                    self.p_coins = 0
                    if self.is_dual:
                        self.p2_coins = 0
                    lose_note = (
                        f"\n💸 **{self.diff_cfg['label']}:** Mất trắng "
                        f"{get_coin_emoji()} của ván này "
                        f"(**{coin_text(lost_match_coins)}**)."
                    )
                else:
                    lose_note = ""
                embed.title = f"💀 GỤC NGÃ  •  {self.diff_cfg['label']}"
                embed.description = (
                    "Femme đã thắng, linh hồn của bạn đã thuộc về Femme\n"
                    f"{random.choice(femme_lines['femme_win'])}{lose_note}\n{DIVIDER}"
                )
            embed.color = discord.Color.red()
            embed.set_image(url=GIF_LOSE)

        updated = self.storage.record_match(
            user_id=self.player.id,
            earned_coins=self.p_coins,
            earned_xp=earned_xp,
            outcome=outcome,
            game_mode="drunk",
        )
        if self.is_dual and self.partner:
            self.storage.record_match(
                user_id=self.partner.id,
                earned_coins=self.p2_coins,
                earned_xp=earned_xp,
                outcome=outcome,
                game_mode="drunk",
            )

        lvl_text = (
            f"⬆️ **Lên thêm `+{updated['leveled_up']}` cấp!**\n"
            if updated["leveled_up"] > 0
            else ""
        )
        unlock_line = (
            f"\n{format_bj_unlock_notice(updated['coins'])}"
            if updated.get("just_unlocked_bj")
            else ""
        )
        embed.add_field(
            name="💾 Tổng Kết Ván Đấu",
            value=(
                f"{lvl_text}"
                f"⭐ **Cấp độ:** **Lv.{updated['level']}** "
                f"(`{updated['xp']}/{updated['xp_next']}` XP)\n"
                f"🎁 **Thưởng ván:** **+{coin_text(self.p_coins)}**  •  "
                f"💳 **Ví hiện tại:** **{coin_text(updated['coins'])}**\n"
                f"✨ **Kinh nghiệm nhận:** **`+{earned_xp}`** XP{unlock_line}"
            ),
            inline=False,
        )

        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()
        return True


class DrunkDifficultySelectView(discord.ui.View):

    def __init__(
        self,
        storage: DrunkStorage,
        player: discord.User,
        profile: dict,
    ):
        super().__init__(timeout=60)
        self.storage = storage
        self.player = player
        self.profile = profile

        btn_easy = discord.ui.Button(
            label="🟢 Dễ",
            style=discord.ButtonStyle.success,
            row=0,
        )
        btn_easy.callback = self.make_start_callback("easy")
        self.add_item(btn_easy)

        btn_lethal = discord.ui.Button(
            label="💀 Chết Chóc",
            style=discord.ButtonStyle.danger,
            row=0,
        )
        btn_lethal.callback = self.make_start_callback("lethal")
        self.add_item(btn_lethal)

        btn_destruction = discord.ui.Button(
            label="💥 Huỷ Diệt",
            style=discord.ButtonStyle.danger,
            row=0,
        )
        btn_destruction.callback = self.make_start_callback("destruction")
        self.add_item(btn_destruction)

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
        if interaction.user.id != self.player.id:
            await interaction.response.send_message(
                "Hãy gõ `/drunk` để mở bàn rượu của riêng bạn!", ephemeral=True
            )
            return False
        return True

    def make_start_callback(self, diff_key: str):
        async def callback(interaction: discord.Interaction):
            self.stop()
            if diff_key == "destruction":
                lobby = DrunkDualLobbyView(
                    self.storage, self.player, self.profile
                )
                await interaction.response.edit_message(
                    embed=lobby.build_lobby_embed(), view=lobby
                )
                return
            game_view = DrunkGameView(
                self.storage, self.player, self.profile, difficulty=diff_key
            )
            await interaction.response.edit_message(
                embed=game_view.build_embed(), view=game_view
            )

        return callback


# ==========================================
# 6. COG & ĐIỂM VÀO EXTENSION
# ==========================================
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
        select_view = DrunkDifficultySelectView(
            self.storage, interaction.user, profile
        )
        await interaction.response.send_message(
            embed=select_view.build_select_embed(), view=select_view
        )


async def setup(bot: commands.Bot):
    cog = DrunkFeatureCog(bot)
    cog.storage.ensure_ready()
    await bot.add_cog(cog)