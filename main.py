import discord
from discord.ext import commands
import os
from dotenv import load_dotenv
import sqlite3
import aiosqlite
import argparse
from datetime import datetime
import asyncio
import signal
import sys

# Load environment variables
load_dotenv()
TOKEN = os.getenv("TOKEN")

# Setup Database
def setup_database():
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    # Users table for Leveling
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        xp INTEGER DEFAULT 0,
        level INTEGER DEFAULT 1,
        coins INTEGER DEFAULT 0
    )""")
    # Tickets table
    c.execute("""CREATE TABLE IF NOT EXISTS tickets (
        channel_id INTEGER PRIMARY KEY,
        user_id INTEGER
    )""")
    # Settings table for bot configuration
    c.execute("""CREATE TABLE IF NOT EXISTS settings (
        guild_id INTEGER PRIMARY KEY,
        prefix TEXT DEFAULT '!',
        disabled_cogs TEXT DEFAULT ''
    )""")
    # Custom commands table
    c.execute("""CREATE TABLE IF NOT EXISTS custom_commands (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id INTEGER,
        command_name TEXT,
        response TEXT,
        created_by INTEGER
    )""")
    # Whitelist table for dashboard access
    c.execute("""CREATE TABLE IF NOT EXISTS whitelist (
        user_id INTEGER PRIMARY KEY
    )""")
    # Command aliases table
    c.execute("""CREATE TABLE IF NOT EXISTS command_aliases (
        guild_id INTEGER,
        original_name TEXT,
        alias_name TEXT,
        PRIMARY KEY (guild_id, original_name)
    )""")
    # Log settings table
    c.execute("""CREATE TABLE IF NOT EXISTS log_settings (
        guild_id INTEGER PRIMARY KEY,
        joins_channel INTEGER,
        voice_channel INTEGER,
        messages_channel INTEGER,
        admin_channel INTEGER
    )""")
    # Admin roles table
    c.execute("""CREATE TABLE IF NOT EXISTS admin_roles (
        guild_id INTEGER,
        role_id INTEGER,
        PRIMARY KEY (guild_id, role_id)
    )""")
    # Premium subscriptions table
    c.execute("""CREATE TABLE IF NOT EXISTS premium_subscriptions (
        guild_id INTEGER PRIMARY KEY,
        subscription_type TEXT DEFAULT 'monthly',
        start_date TEXT,
        end_date TEXT,
        payment_method TEXT,
        transaction_id TEXT,
        status TEXT DEFAULT 'active',
        added_by INTEGER,
        owner_id INTEGER,
        custom_bot_name TEXT,
        custom_bot_avatar TEXT
    )""")
    # Roulette items table
    c.execute("""CREATE TABLE IF NOT EXISTS roulette_items (
        user_id INTEGER,
        item_type TEXT,
        quantity INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, item_type)
    )""")
    # Roulette stats table
    c.execute("""CREATE TABLE IF NOT EXISTS roulette_stats (
        user_id INTEGER PRIMARY KEY,
        games_played INTEGER DEFAULT 0,
        games_won INTEGER DEFAULT 0,
        games_lost INTEGER DEFAULT 0,
        total_kills INTEGER DEFAULT 0
    )""")
    # Auto-moderation settings table
    c.execute("""CREATE TABLE IF NOT EXISTS automod_settings (
        guild_id INTEGER PRIMARY KEY,
        anti_links INTEGER DEFAULT 0
    )""")
    # Blacklisted words table
    c.execute("""CREATE TABLE IF NOT EXISTS blacklisted_words (
        guild_id INTEGER,
        word TEXT,
        PRIMARY KEY (guild_id, word)
    )""")
    # Welcome settings table
    c.execute("""CREATE TABLE IF NOT EXISTS welcome_settings (
        guild_id INTEGER PRIMARY KEY,
        welcome_channel_id INTEGER,
        welcome_message TEXT
    )""")
    # Sports settings table
    c.execute("""CREATE TABLE IF NOT EXISTS sports_settings (
        guild_id INTEGER PRIMARY KEY,
        allowed_channel_id INTEGER,
        allowed_role_id INTEGER
    )""")
    # Warnings table
    c.execute("""CREATE TABLE IF NOT EXISTS warnings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id INTEGER,
        user_id INTEGER,
        moderator_id INTEGER,
        reason TEXT,
        timestamp TEXT,
        active INTEGER DEFAULT 1
    )""")
    # Filter settings table
    c.execute("""CREATE TABLE IF NOT EXISTS filter_settings (
        guild_id INTEGER PRIMARY KEY,
        word_filter INTEGER DEFAULT 0,
        link_filter INTEGER DEFAULT 0,
        spam_filter INTEGER DEFAULT 0,
        mention_filter INTEGER DEFAULT 0,
        mention_limit INTEGER DEFAULT 5,
        caps_filter INTEGER DEFAULT 0,
        caps_percentage INTEGER DEFAULT 70,
        emoji_filter INTEGER DEFAULT 0,
        emoji_limit INTEGER DEFAULT 10,
        repeat_filter INTEGER DEFAULT 0,
        repeat_limit INTEGER DEFAULT 5
    )""")
    # Filter words table
    c.execute("""CREATE TABLE IF NOT EXISTS filter_words (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id INTEGER,
        word TEXT,
        added_by INTEGER,
        added_at TEXT
    )""")
    # Filter whitelist table
    c.execute("""CREATE TABLE IF NOT EXISTS filter_whitelist (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id INTEGER,
        type TEXT,
        value TEXT
    )""")
    # Filter violations table
    c.execute("""CREATE TABLE IF NOT EXISTS filter_violations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id INTEGER,
        user_id INTEGER,
        violation_type TEXT,
        content TEXT,
        timestamp TEXT,
        action_taken TEXT
    )""")
    conn.commit()
    conn.close()
    print("[OK] Database initialized")

setup_database()

# Bot Setup
intents = discord.Intents.all()

async def get_prefix(bot, message):
    if not message.guild:
        return "!"
    
    # Check cache first
    guild_id = message.guild.id
    prefix = "!"
    if guild_id in bot.prefix_cache:
        prefix = bot.prefix_cache[guild_id]
    else:
        # If not in cache, try fetching from DB
        try:
            async with aiosqlite.connect(bot.db_path) as db:
                async with db.execute("SELECT prefix FROM settings WHERE guild_id = ?", (guild_id,)) as cursor:
                    row = await cursor.fetchone()
                    if row:
                        prefix = row[0]
                        bot.prefix_cache[guild_id] = prefix
                        print(f"[DEBUG] Loaded prefix '{prefix}' for guild {guild_id} from DB")
        except:
            pass
            
    # Return unique prefixes
    prefixes = {prefix, "!"}
    return list(prefixes)

# Remove default help to use custom one
bot = commands.Bot(command_prefix=get_prefix, intents=intents, help_command=None)
bot.db_path = "database.db"
bot.command_aliases_cache = {} # guild_id: {alias: original}
bot.prefix_cache = {} # guild_id: prefix_string

async def is_guild_allowed(guild):
    if not guild: return True
    is_premium_bot = getattr(bot, "is_premium_mode", False)
    is_premium_guild = False
    try:
        async with aiosqlite.connect(bot.db_path) as db:
            async with db.execute(
                "SELECT status, end_date FROM premium_subscriptions WHERE guild_id = ? AND status = 'active'",
                (guild.id,)
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    _, end_date = row
                    if end_date:
                        try:
                            end = datetime.fromisoformat(end_date)
                            if datetime.now() < end:
                                is_premium_guild = True
                        except: is_premium_guild = True
                    else: is_premium_guild = True
    except: pass
    
    if is_premium_bot: return is_premium_guild
    return not is_premium_guild

bot.is_guild_allowed = is_guild_allowed

# Load Cogs
initial_extensions = [
    'cogs.moderation',
    'cogs.leveling',
    'cogs.tickets',
    'cogs.utility',
    'cogs.games',
    'cogs.dashboard',
    'cogs.custom_commands',
    'cogs.kat',
    'cogs.help',
    'cogs.logs',
    'cogs.setup',
    'cogs.premium',
    'cogs.premium_features',
    'cogs.sports',
    'cogs.automod',
    'cogs.welcome',
    'cogs.filters',
    # 'cogs.economy' # File missing
]

@bot.event
async def on_ready():
    print("[INFO] Bot is logged in as", bot.user.id)
    print("-" * 6)
    
    # Auto-whitelist owner
    try:
        app_info = await bot.application_info()
        owner_id = app_info.owner.id
        async with aiosqlite.connect(bot.db_path) as db:
            await db.execute("INSERT OR IGNORE INTO whitelist (user_id) VALUES (?)", (owner_id,))
            await db.commit()
        print(f"[OK] Owner {owner_id} whitelisted")
    except Exception as e:
        print(f"[ERR] Failed to auto-whitelist owner: {e}")
    
    # Load Aliases and Prefixes Cache
    try:
        async with aiosqlite.connect(bot.db_path) as db:
            # Load Aliases
            async with db.execute("SELECT guild_id, alias_name, original_name FROM command_aliases") as cursor:
                async for row in cursor:
                    guild_id, alias, original = row
                    if guild_id not in bot.command_aliases_cache:
                        bot.command_aliases_cache[guild_id] = {}
                    bot.command_aliases_cache[guild_id][alias] = original
            
            # Load Prefixes
            async with db.execute("SELECT guild_id, prefix FROM settings") as cursor:
                async for row in cursor:
                    guild_id, prefix = row
                    bot.prefix_cache[guild_id] = prefix
                    
        print(f"[OK] Caches loaded: {sum(len(v) for v in bot.command_aliases_cache.values())} aliases, {len(bot.prefix_cache)} prefixes")
    except Exception as e:
        print(f"[ERR] Failed to cache data: {e}")
        
    # Get dashboard URL (prefer Cloudflare, fallback to local IP)
    dashboard_url = None
    
    # Try to detect Cloudflare Tunnel URL
    try:
        import subprocess
        import re
        
        # Get running cloudflared processes
        if os.name == 'nt':  # Windows
            result = subprocess.run(
                ['powershell', '-Command', 
                 'Get-Process cloudflared -ErrorAction SilentlyContinue | Select-Object Id, @{Name="CommandLine";Expression={(Get-WmiObject Win32_Process -Filter "ProcessId = $($_.Id)").CommandLine}}'],
                capture_output=True, text=True, timeout=5
            )
            
            # Look for trycloudflare.com URLs in the output
            matches = re.findall(r'https://[a-zA-Z0-9-]+\.trycloudflare\.com', result.stdout)
            if matches:
                # Find the one for port 5000 (dashboard)
                for match in matches:
                    # Assume first match is for dashboard (port 5000)
                    dashboard_url = match
                    print(f"[INFO] Detected Cloudflare URL: {dashboard_url}")
                    break
    except Exception as e:
        print(f"[WARN] Could not detect Cloudflare URL: {e}")
    
    # Fallback to shortened URL if available
    if not dashboard_url:
        try:
            import json
            if os.path.exists('shortened_urls.json'):
                with open('shortened_urls.json', 'r', encoding='utf-8') as f:
                    urls = json.load(f)
                    bot_key = 'premium_bot' if getattr(bot, "is_premium_mode", False) else 'free_bot'
                    if bot_key in urls:
                        dashboard_url = urls[bot_key].get('short_url') or urls[bot_key].get('long_url')
                        if dashboard_url:
                            print(f"[INFO] Using saved URL: {dashboard_url}")
        except Exception as e:
            print(f"[WARN] Could not load shortened URLs: {e}")
    
    # Final fallback to local IP
    if not dashboard_url:
        try:
            import socket
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.1)
            try:
                s.connect(("8.8.8.8", 80))
                local_ip = s.getsockname()[0]
            except:
                local_ip = "localhost"
            finally:
                s.close()
        except:
            local_ip = "localhost"
        
        dashboard_url = f"http://{local_ip}:5000"
        print(f"[INFO] Using local URL: {dashboard_url}")
    
    # Set distinct status
    is_premium = getattr(bot, "is_premium_mode", False)
    if is_premium:
        activity = discord.Activity(type=discord.ActivityType.playing, name="!help | 👑 Premium")
    else:
        activity = discord.Streaming(name="!help | Free Bot", url=dashboard_url)

    await bot.change_presence(activity=activity)
    
    print(f"[INFO] Bot status set. Premium: {is_premium}")
    print("[INFO] Bot is ready.")

@bot.check
async def global_check(ctx):
    # Allow owner to bypass checks always
    if await bot.is_owner(ctx.author):
        return True
    return await bot.is_guild_allowed(ctx.guild)

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("🚫 **ليس لديك صلاحية لاستخدام هذا الأمر.**")
    elif isinstance(error, commands.NotOwner):
        await ctx.send("👑 **هذا الأمر متاح لمالك البوت فقط!**")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"⚠️ **ينقص حجة للأمر:** {error}")
    elif isinstance(error, commands.CommandNotFound):
        # Check for custom aliases in the cache
        if ctx.guild:
            invoked_with = ctx.invoked_with
            guild_id = ctx.guild.id
            
            guild_cache = bot.command_aliases_cache.get(guild_id, {})
            original_command_name = guild_cache.get(invoked_with)
            
            if original_command_name:
                command = bot.get_command(original_command_name)
                if command:
                    # Mark as processed to prevent recursion
                    ctx.processed_as_alias = True
                    # Re-invoke the command with the original name
                    new_content = f"{ctx.prefix}{original_command_name}{ctx.message.content[len(ctx.prefix) + len(invoked_with):]}"
                    ctx.message.content = new_content
                    await bot.process_commands(ctx.message)
                    return
        return # Silently ignore
    else:
        # Avoid sending generic errors for things that might be handled in cogs
        print(f"[ERR] {error}")


async def load_extensions():
    bot.loading_errors = {}
    print("[INFO] Loading extensions...")
    for extension in initial_extensions:
        try:
            await bot.load_extension(extension)
            print(f"[OK] Loaded {extension}")
        except Exception as e:
            print(f"[ERR] Failed to load {extension}: {e}")
            bot.loading_errors[extension] = str(e)
    print("[INFO] All extensions load attempt finished.")

async def main():
    async with bot:
        await load_extensions()
        
        # Check for premium mode
        if args.premium:
            print("[INFO] Starting in PREMIUM MODE")
            token = os.getenv("PREMIUM_TOKEN")
            if not token:
                print("[ERR] PREMIUM_TOKEN not found in .env")
                return
            
            # Add premium enforcement
            async def check_premium_guilds():
                await bot.wait_until_ready()
                while not bot.is_closed():
                    for guild in bot.guilds:
                        try:
                            # Check if guild has active premium
                            is_premium = False
                            async with aiosqlite.connect(bot.db_path) as db:
                                async with db.execute(
                                    "SELECT status, end_date FROM premium_subscriptions WHERE guild_id = ? AND status = 'active'",
                                    (guild.id,)
                                ) as cursor:
                                    row = await cursor.fetchone()
                                    if row:
                                        # Check expiry
                                        _, end_date = row
                                        if end_date:
                                            end = datetime.fromisoformat(end_date)
                                            if datetime.now() < end:
                                                is_premium = True
                                        else:
                                            is_premium = True
                            
                            if not is_premium:
                                print(f"[kV] Leaving non-premium guild: {guild.name} ({guild.id})")
                                await guild.leave()
                        except Exception as e:
                            print(f"[ERR] Error checking guild {guild.id}: {e}")
                    await asyncio.sleep(600)
            
            bot.loop.create_task(check_premium_guilds())

            @bot.event
            async def on_guild_join(guild):
                # Premium Bot: Leave if not premium
                async with aiosqlite.connect(bot.db_path) as db:
                    async with db.execute(
                        "SELECT status FROM premium_subscriptions WHERE guild_id = ? AND status = 'active'", (guild.id,)
                    ) as cursor:
                        if not await cursor.fetchone():
                            print(f"[INFO] Premium Bot leaving newly joined non-premium guild: {guild.name}")
                            await guild.leave()
            
        else:
            print("[INFO] Starting in STANDARD MODE")
            token = os.getenv("TOKEN")
            premium_bot_id = int(os.getenv("PREMIUM_CLIENT_ID", 0))
            
            async def check_leave_premium_guilds():
                await bot.wait_until_ready()
                while not bot.is_closed():
                    for guild in bot.guilds:
                        try:
                            has_active_sub = False
                            # 1. Check DB for Premium
                            async with aiosqlite.connect(bot.db_path) as db:
                                async with db.execute(
                                    "SELECT status, end_date FROM premium_subscriptions WHERE guild_id = ? AND status = 'active'",
                                    (guild.id,)
                                ) as cursor:
                                    row = await cursor.fetchone()
                                    if row:
                                        _, end_date = row
                                        if end_date:
                                            end = datetime.fromisoformat(end_date)
                                            if datetime.now() < end:
                                                has_active_sub = True
                                        else:
                                            has_active_sub = True
                            
                            # 2. Check if Premium Bot is actually in the server
                            if not has_active_sub and premium_bot_id:
                                if guild.get_member(premium_bot_id):
                                    has_active_sub = True # Treat as "should leave" if the other bot is here
                            
                            if has_active_sub:
                                print(f"[INFO] Free Bot leaving premium/occupied guild: {guild.name} ({guild.id})")
                                await guild.leave()
                        except Exception as e:
                            print(f"[ERR] Free Bot check error for {guild.id}: {e}")
                    await asyncio.sleep(300)
            
            bot.loop.create_task(check_leave_premium_guilds())

            @bot.event
            async def on_guild_join(guild):
                # Free Bot: Leave if premium OR if premium bot is present
                has_active_sub = False
                async with aiosqlite.connect(bot.db_path) as db:
                    async with db.execute(
                        "SELECT status FROM premium_subscriptions WHERE guild_id = ? AND status = 'active'", (guild.id,)
                    ) as cursor:
                        if await cursor.fetchone():
                            has_active_sub = True
                
                if not has_active_sub and premium_bot_id:
                    if guild.get_member(premium_bot_id):
                        has_active_sub = True
                
                if has_active_sub:
                    print(f"[INFO] Free Bot leaving newly joined premium/occupied guild: {guild.name}")
                    await guild.leave()

        if not token:
             print("[ERR] Token not found!")
             return

        await bot.start(token)

def manage_pid_file(mode):
    """Ensure only one instance of the bot runs per mode"""
    pid_file = f"bot_{'premium' if mode else 'standard'}.pid"
    
    # Check if PID file exists
    if os.path.exists(pid_file):
        try:
            with open(pid_file, 'r') as f:
                old_pid = int(f.read().strip())
            
            # Try to kill the old process
            if os.name == 'nt': # Windows
                import subprocess
                subprocess.run(['taskkill', '/F', '/PID', str(old_pid), '/T'], capture_output=True)
            else: # Linux/Mac
                os.kill(old_pid, signal.SIGTERM)
            
            print(f"[INFO] Killed old instance (PID: {old_pid}) for mode: {'PREMIUM' if mode else 'STANDARD'}")
        except Exception:
            pass
            
    # Write current PID
    with open(pid_file, 'w', encoding='utf-8') as f:
        f.write(str(os.getpid()))
        
    # Cleanup on exit
    def cleanup(sig=None, frame=None):
        if os.path.exists(pid_file):
            try: os.remove(pid_file)
            except: pass
        sys.exit(0)
        
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, cleanup)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--premium", action="store_true", help="Run in Premium Bot mode")
    args = parser.parse_args()
    
    # Manage instances
    manage_pid_file(args.premium)
    
    # Set attribute for cogs to check
    bot.is_premium_mode = args.premium
    
    asyncio.run(main())