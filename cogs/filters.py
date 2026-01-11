import discord
from discord.ext import commands
import re
import aiosqlite
from datetime import datetime, timedelta
from collections import defaultdict
import asyncio

class Filters(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.spam_tracker = defaultdict(list)  # user_id -> [timestamps]
        self.message_tracker = defaultdict(list)  # user_id -> [message_content]
        
    async def get_filter_settings(self, guild_id):
        """Get filter settings for a guild"""
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute(
                "SELECT * FROM filter_settings WHERE guild_id = ?",
                (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                return {
                    'word_filter': row[1],
                    'link_filter': row[2],
                    'spam_filter': row[3],
                    'mention_filter': row[4],
                    'mention_limit': row[5],
                    'caps_filter': row[6],
                    'caps_percentage': row[7],
                    'emoji_filter': row[8],
                    'emoji_limit': row[9],
                    'repeat_filter': row[10],
                    'repeat_limit': row[11]
                }
    
    async def is_whitelisted(self, member):
        """Check if member has whitelisted role"""
        if member.guild_permissions.administrator:
            return True
        
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute(
                "SELECT value FROM filter_whitelist WHERE guild_id = ? AND type = 'role'",
                (member.guild.id,)
            ) as cursor:
                async for row in cursor:
                    role_id = int(row[0])
                    if member.get_role(role_id):
                        return True
        return False
    
    async def log_violation(self, guild_id, user_id, violation_type, content, action):
        """Log a filter violation"""
        async with aiosqlite.connect(self.bot.db_path) as db:
            timestamp = datetime.now().isoformat()
            await db.execute(
                "INSERT INTO filter_violations (guild_id, user_id, violation_type, content, timestamp, action_taken) VALUES (?, ?, ?, ?, ?, ?)",
                (guild_id, user_id, violation_type, content[:200], timestamp, action)
            )
            await db.commit()
    
    async def get_violation_count(self, guild_id, user_id, hours=24):
        """Get violation count for user in last X hours"""
        cutoff = (datetime.now() - timedelta(hours=hours)).isoformat()
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM filter_violations WHERE guild_id = ? AND user_id = ? AND timestamp > ?",
                (guild_id, user_id, cutoff)
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else 0
    
    async def take_action(self, message, violation_type):
        """Take automatic action based on violation count"""
        count = await self.get_violation_count(message.guild.id, message.author.id)
        
        try:
            await message.delete()
        except:
            pass
        
        action = ""
        if count == 0:
            action = "تحذير"
            await message.channel.send(
                f"⚠️ {message.author.mention} **تحذير:** {violation_type}",
                delete_after=5
            )
        elif count == 1:
            action = "كتم 5 دقائق"
            until = discord.utils.utcnow() + timedelta(minutes=5)
            await message.author.timeout(until, reason=f"مخالفة فلتر: {violation_type}")
            await message.channel.send(
                f"🔇 {message.author.mention} **تم إسكاتك لمدة 5 دقائق** بسبب: {violation_type}",
                delete_after=5
            )
        elif count == 2:
            action = "كتم 30 دقيقة"
            until = discord.utils.utcnow() + timedelta(minutes=30)
            await message.author.timeout(until, reason=f"مخالفة فلتر: {violation_type}")
            await message.channel.send(
                f"🔇 {message.author.mention} **تم إسكاتك لمدة 30 دقيقة** بسبب: {violation_type}",
                delete_after=5
            )
        elif count == 3:
            action = "كتم يوم"
            until = discord.utils.utcnow() + timedelta(days=1)
            await message.author.timeout(until, reason=f"مخالفة فلتر: {violation_type}")
            await message.channel.send(
                f"🔇 {message.author.mention} **تم إسكاتك لمدة يوم** بسبب: {violation_type}",
                delete_after=5
            )
        elif count >= 4:
            action = "طرد"
            await message.author.kick(reason=f"مخالفات فلتر متكررة: {violation_type}")
            await message.channel.send(
                f"👢 **تم طرد {message.author.name}** بسبب المخالفات المتكررة",
                delete_after=10
            )
        
        await self.log_violation(message.guild.id, message.author.id, violation_type, message.content, action)
        return action
    
    async def check_word_filter(self, message, settings):
        """Check for banned words"""
        if not settings['word_filter']:
            return False
        
        content_lower = message.content.lower()
        # Normalize text (remove special chars for bypass detection)
        normalized = re.sub(r'[^a-zA-Z0-9\u0600-\u06FF\s]', '', content_lower)
        
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute(
                "SELECT word FROM filter_words WHERE guild_id = ?",
                (message.guild.id,)
            ) as cursor:
                async for row in cursor:
                    word = row[0].lower()
                    if word in content_lower or word in normalized:
                        await self.take_action(message, f"كلمة محظورة: {word}")
                        return True
        return False
    
    async def check_link_filter(self, message, settings):
        """Check for links"""
        if not settings['link_filter']:
            return False
        
        # Regex for URLs
        url_pattern = r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+'
        discord_invite = r'discord(?:\.gg|app\.com/invite)/[a-zA-Z0-9]+'
        
        has_link = re.search(url_pattern, message.content, re.IGNORECASE)
        has_invite = re.search(discord_invite, message.content, re.IGNORECASE)
        
        if settings['link_filter'] == 2:  # Invites only
            if has_invite:
                await self.take_action(message, "رابط دعوة Discord")
                return True
        elif settings['link_filter'] == 1:  # All links
            if has_link:
                # Check whitelist
                async with aiosqlite.connect(self.bot.db_path) as db:
                    async with db.execute(
                        "SELECT value FROM filter_whitelist WHERE guild_id = ? AND type = 'link'",
                        (message.guild.id,)
                    ) as cursor:
                        async for row in cursor:
                            if row[0] in message.content:
                                return False
                
                await self.take_action(message, "رابط")
                return True
        return False
    
    async def check_spam_filter(self, message, settings):
        """Check for spam"""
        if not settings['spam_filter']:
            return False
        
        user_id = message.author.id
        now = datetime.now().timestamp()
        
        # Clean old timestamps (older than 10 seconds)
        self.spam_tracker[user_id] = [t for t in self.spam_tracker[user_id] if now - t < 10]
        self.spam_tracker[user_id].append(now)
        
        # Check for rapid messages (more than 5 in 10 seconds)
        if len(self.spam_tracker[user_id]) > 5:
            await self.take_action(message, "سبام (رسائل سريعة)")
            return True
        
        # Check for duplicate messages
        self.message_tracker[user_id].append(message.content)
        self.message_tracker[user_id] = self.message_tracker[user_id][-5:]  # Keep last 5
        
        if len(self.message_tracker[user_id]) >= 3:
            if len(set(self.message_tracker[user_id][-3:])) == 1:  # Same message 3 times
                await self.take_action(message, "سبام (رسائل مكررة)")
                return True
        
        return False
    
    async def check_mention_filter(self, message, settings):
        """Check for mention spam"""
        if not settings['mention_filter']:
            return False
        
        mention_count = len(message.mentions) + len(message.role_mentions)
        
        if mention_count > settings['mention_limit']:
            await self.take_action(message, f"منشن زائد ({mention_count} منشن)")
            return True
        
        # Check for @everyone/@here
        if '@everyone' in message.content or '@here' in message.content:
            if not message.author.guild_permissions.mention_everyone:
                await self.take_action(message, "استخدام @everyone/@here")
                return True
        
        return False
    
    async def check_caps_filter(self, message, settings):
        """Check for excessive caps"""
        if not settings['caps_filter']:
            return False
        
        if len(message.content) < 10:  # Ignore short messages
            return False
        
        caps_count = sum(1 for c in message.content if c.isupper())
        total_letters = sum(1 for c in message.content if c.isalpha())
        
        if total_letters > 0:
            caps_percentage = (caps_count / total_letters) * 100
            if caps_percentage > settings['caps_percentage']:
                await self.take_action(message, f"أحرف كبيرة زائدة ({int(caps_percentage)}%)")
                return True
        
        return False
    
    async def check_emoji_filter(self, message, settings):
        """Check for excessive emojis"""
        if not settings['emoji_filter']:
            return False
        
        # Count custom emojis
        custom_emoji_count = len(re.findall(r'<a?:\w+:\d+>', message.content))
        # Count unicode emojis (approximate)
        unicode_emoji_count = len(re.findall(r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF]', message.content))
        
        total_emojis = custom_emoji_count + unicode_emoji_count
        
        if total_emojis > settings['emoji_limit']:
            await self.take_action(message, f"إيموجي زائد ({total_emojis} إيموجي)")
            return True
        
        return False
    
    async def check_repeat_filter(self, message, settings):
        """Check for repeated characters"""
        if not settings['repeat_filter']:
            return False
        
        # Find repeated characters
        pattern = r'(.)\1{' + str(settings['repeat_limit']) + r',}'
        if re.search(pattern, message.content):
            await self.take_action(message, "أحرف مكررة")
            return True
        
        return False
    
    @commands.Cog.listener()
    async def on_message(self, message):
        """Main filter listener"""
        if message.author.bot or not message.guild:
            return
        
        # Check if user is whitelisted
        if await self.is_whitelisted(message.author):
            return
        
        # Get filter settings
        settings = await self.get_filter_settings(message.guild.id)
        if not settings:
            return
        
        # Run all filters
        try:
            if await self.check_word_filter(message, settings):
                return
            if await self.check_link_filter(message, settings):
                return
            if await self.check_spam_filter(message, settings):
                return
            if await self.check_mention_filter(message, settings):
                return
            if await self.check_caps_filter(message, settings):
                return
            if await self.check_emoji_filter(message, settings):
                return
            if await self.check_repeat_filter(message, settings):
                return
        except Exception as e:
            print(f"[ERR] Filter error: {e}")

async def setup(bot):
    await bot.add_cog(Filters(bot))
