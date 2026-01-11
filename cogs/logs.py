import discord
from discord.ext import commands
import aiosqlite
import datetime

class Logs(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_path = bot.db_path

    async def get_log_channels(self, guild_id):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT joins_channel, voice_channel, messages_channel, admin_channel FROM log_settings WHERE guild_id = ?", (guild_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    return {
                        'joins': row[0],
                        'voice': row[1],
                        'messages': row[2],
                        'admin': row[3]
                    }
                return None

    async def send_log(self, guild, embed, log_type):
        channels = await self.get_log_channels(guild.id)
        if not channels:
            return
            
        channel_id = channels.get(log_type)
        if not channel_id:
            return
            
        channel = guild.get_channel(channel_id)
        if channel:
            try:
                await channel.send(embed=embed)
            except:
                pass

    @commands.command(name="إعداد_السجلات", aliases=["setup_logs", "log_setup"])
    @commands.has_permissions(administrator=True)
    async def setup_logs(self, ctx):
        """إنشاء قنوات السجلات المتخصصة (إجمالي 4 قنوات)"""
        try:
            guild = ctx.guild
            category_name = "📊 نظم السجلات"
            channels_info = {
                'joins': "دخول-خروج",
                'voice': "سجلات-الصوت",
                'messages': "سجلات-الرسائل",
                'admin': "سجلات-الإدارة"
            }

            category = discord.utils.get(guild.categories, name=category_name)
            if not category:
                category = await guild.create_category(category_name)
                await category.set_permissions(guild.default_role, read_messages=False)
                await category.set_permissions(guild.me, read_messages=True, send_messages=True)

            created_channels = {}
            for key, name in channels_info.items():
                channel = discord.utils.get(category.text_channels, name=name)
                if not channel:
                    channel = await guild.create_text_channel(name, category=category)
                created_channels[key] = channel.id

            async with aiosqlite.connect(self.db_path) as db:
                await db.execute("""
                    INSERT OR REPLACE INTO log_settings 
                    (guild_id, joins_channel, voice_channel, messages_channel, admin_channel) 
                    VALUES (?, ?, ?, ?, ?)
                """, (guild.id, created_channels['joins'], created_channels['voice'], created_channels['messages'], created_channels['admin']))
                await db.commit()

            embed = discord.Embed(
                title="✅ تم إعداد نظام السجلات المتكامل",
                description="تم إنشاء وتنظيم 4 قنوات متخصصة للسجلات:",
                color=discord.Color.green(),
                timestamp=datetime.datetime.now()
            )
            embed.add_field(name="1️⃣ حركة الأعضاء", value=f"<#{created_channels['joins']}>", inline=True)
            embed.add_field(name="2️⃣ السجلات الصوتية", value=f"<#{created_channels['voice']}>", inline=True)
            embed.add_field(name="3️⃣ سجلات الرسائل", value=f"<#{created_channels['messages']}>", inline=True)
            embed.add_field(name="4️⃣ سجلات الإدارة", value=f"<#{created_channels['admin']}>", inline=True)
            
            await ctx.send(embed=embed)
        except Exception as e:
            import traceback
            traceback.print_exc()
            await ctx.send(f"❌ **حدث خطأ أثناء إعداد السجلات:**\n`{e}`")

    @commands.Cog.listener()
    async def on_member_join(self, member):
        embed = discord.Embed(
            title="📥 دخول عضو جديد",
            description=f"**{member.mention}** انضم إلى السيرفر.",
            color=discord.Color.blue(),
            timestamp=datetime.datetime.now()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="الآيدي", value=member.id)
        embed.add_field(name="تاريخ الحساب", value=member.created_at.strftime("%Y-%m-%d"))
        await self.send_log(member.guild, embed, 'joins')

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        embed = discord.Embed(
            title="📤 خروج عضو",
            description=f"**{member.mention}** غادر أو طُرد من السيرفر.",
            color=discord.Color.red(),
            timestamp=datetime.datetime.now()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="الآيدي", value=member.id)
        await self.send_log(member.guild, embed, 'joins')

    @commands.Cog.listener()
    async def on_message_delete(self, message):
        if message.author.bot:
            return
        
        embed = discord.Embed(
            title="🗑️ حذف رسالة",
            description=f"حذفت رسالة في {message.channel.mention}",
            color=discord.Color.orange(),
            timestamp=datetime.datetime.now()
        )
        embed.set_author(name=message.author, icon_url=message.author.display_avatar.url)
        embed.add_field(name="المحتوى", value=message.content or "رسالة فارغة (ربما صورة)", inline=False)
        embed.add_field(name="الكاتب", value=message.author.mention)
        await self.send_log(message.guild, embed, 'messages')

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        guild = member.guild
        embed = discord.Embed(color=discord.Color.light_grey(), timestamp=datetime.datetime.now())
        embed.set_author(name=member, icon_url=member.display_avatar.url)

        if not before.channel and after.channel:
            embed.title = "🔊 دخول قناة صوتية"
            embed.description = f"**{member.mention}** دخل القناة: `{after.channel.name}`"
        elif before.channel and not after.channel:
            embed.title = "🔇 خروج من قناة صوتية"
            embed.description = f"**{member.mention}** خرج من القناة: `{before.channel.name}`"
        elif before.channel and after.channel and before.channel != after.channel:
            embed.title = "🔄 انتقال بين القنوات"
            embed.description = f"**{member.mention}** انتقل\nمن: `{before.channel.name}`\nإلى: `{after.channel.name}`"
        else:
            return
        
        await self.send_log(guild, embed, 'voice')

async def setup(bot):
    await bot.add_cog(Logs(bot))
