import os
import discord
from discord.ext import commands
from dotenv import load_dotenv
from core_db import init_db

load_dotenv()

EXTENSIONS = (
    "mine_feature",
    "fish_feature",
    "plant_feature",
    "store_feature",
    "bag_feature",
    "drunk.drunk_feature",
    "bj_feature",
    "social_economy",
    "admin_feature",
)


class BotApp(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        init_db()
        for ext in EXTENSIONS:
            try:
                await self.load_extension(ext)
            except commands.ExtensionNotFound:
                pass
        await self.tree.sync()


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Thiếu DISCORD_TOKEN trong biến môi trường hoặc file .env")
    BotApp().run(token)