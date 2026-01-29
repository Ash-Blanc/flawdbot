import discord
from discord.ext import commands
import asyncio
import json
from redis.asyncio import Redis
from config import settings


intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)
redis_client = Redis.from_url(settings.redis_url)


@bot.event
async def on_ready():
    print(f"FlawdBot ready • {bot.user} • Watching forum {settings.forum_channel_id}")


@bot.event
async def on_thread_create(thread: discord.Thread):
    if not isinstance(thread.parent, discord.ForumChannel):
        return
    if thread.parent.id != settings.forum_channel_id:
        return

    # Fast welcome
    msg = (
        f"Hi {thread.owner.mention}! Welcome to **{thread.name}**.\n\n"
        "Please share:\n"
        "• what you're trying to do\n"
        "• code / error if relevant\n"
        "• what you've already tried"
    )
    await thread.send(msg)


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    if not isinstance(message.channel, discord.Thread):
        return await bot.process_commands(message)

    thread = message.channel
    if thread.parent_id != settings.forum_channel_id:
        return await bot.process_commands(message)

    # Light reactions / quick replies
    lower = message.content.lower()
    if any(x in lower for x in ["solved", "fixed", "thanks"]):
        await message.add_reaction("✅")

    # Queue for AI analysis
    payload = {
        "thread_id": thread.id,
        "message_id": message.id,
        "author": str(message.author),
        "content": message.content,
        "created_at": message.created_at.isoformat(),
    }
    await redis_client.rpush("flawdbot:incoming", json.dumps(payload))

    # Show thinking
    async with thread.typing():
        await asyncio.sleep(1.2)

    await bot.process_commands(message)


@bot.command(name="status")
async def cmd_status(ctx):
    await ctx.send("ClawdBot online • DSPy + Neo4j • Forum mode active")


async def start_bot():
    await bot.start(settings.discord_token)