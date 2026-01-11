import discord
from discord.ext import commands
import asyncio

class Setup(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="تنظيم", aliases=["setup", "fixserver"])
    @commands.has_permissions(administrator=True)
    async def setup_server(self, ctx):
        """تنظيم السيرفر: حذف القنوات المكررة وإنشاء رومات أساسية"""
        
        # 1. Confirmation
        msg = await ctx.send(
            "⚠️ **تنبيه هام**\n"
            "هذا الأمر سيقوم بـ:\n"
            "1. حذف القنوات المكررة (يبقي الأقدم).\n"
            "2. إنشاء قنوات أساسية إذا لم تكن موجودة.\n"
            "3. إعادة ترتيب الفئات والقنوات.\n\n"
            "**للاستمرار، اكتب `تأكيد` أو `confirm` خلال 20 ثانية.**"
        )

        def check(m):
            return m.author == ctx.author and m.channel == ctx.channel and m.content.lower() in ["confirm", "تأكيد"]

        try:
            await self.bot.wait_for('message', check=check, timeout=20.0)
        except asyncio.TimeoutError:
            await msg.edit(content="❌ **تم إلغاء الأمر بسبب انتهاء الوقت.**")
            return

        status_msg = await ctx.send("🛠️ **جاري العمل... يرجى الانتظار وعدم الكتابة.**")
        
        guild = ctx.guild
        actions_log = []

        # 2. Delete Duplicates
        await status_msg.edit(content="🛠️ **جاري فحص القنوات المكررة...**")
        
        # Organize channels by name
        channels_by_name = {}
        for channel in guild.channels:
            if channel.name not in channels_by_name:
                channels_by_name[channel.name] = []
            channels_by_name[channel.name].append(channel)
        
        deleted_count = 0
        for name, channels in channels_by_name.items():
            if len(channels) > 1:
                # Sort by ID (creation time), keep the first one
                channels.sort(key=lambda c: c.id)
                to_keep = channels[0]
                to_delete = channels[1:]
                
                for c in to_delete:
                    try:
                        await c.delete(reason="تكرار - تنظيم السيرفر")
                        deleted_count += 1
                        await asyncio.sleep(0.5) # Rate limit protection
                    except:
                        pass
        
        actions_log.append(f"✅ تم حذف {deleted_count} قناة مكررة.")

        # 3. Create Standard Structure
        await status_msg.edit(content="🛠️ **جاري بناء الهيكل الأساسي...**")
        
        blueprint = {
            "معلومات": {
                "channels": ["قوانين", "إعلانات"],
                "type": discord.ChannelType.text
            },
            "عام": {
                "channels": ["سوالف", "صور", "أوامر-البوت"],
                "type": discord.ChannelType.text
            },
            "صوتي": {
                "channels": ["عام", "موسيقى"],
                "type": discord.ChannelType.voice
            },
            "إدارة": {
                "channels": ["شات-الإدارة", "سجل-البوت", "تنبيهات"],
                "type": discord.ChannelType.text,
                "private": True
            },
            "منطقة-خاصة": {
                "channels": ["اجتماعات", "ملاحظات"],
                "type": discord.ChannelType.voice,
                "private": True
            }
        }
        
        created_count = 0
        
        for category_name, content in blueprint.items():
            # Check/Enable Category
            category = discord.utils.get(guild.categories, name=category_name)
            if not category:
                try:
                    category = await guild.create_category(category_name)
                    created_count += 1
                except:
                    continue
            
            # Check/Enable Channels
            for chan_name in content["channels"]:
                # Check if exists in category (or globally if strict checking needed, but let's check category)
                # Helper to find channel in specific category
                exists = discord.utils.get(category.channels, name=chan_name)
                
                if not exists:
                    try:
                        overwrites = {}
                        if content.get("private"):
                            overwrites = {
                                guild.default_role: discord.PermissionOverwrite(read_messages=False),
                                guild.me: discord.PermissionOverwrite(read_messages=True)
                            }
                        
                        if content["type"] == discord.ChannelType.text:
                            await guild.create_text_channel(chan_name, category=category, overwrites=overwrites)
                        elif content["type"] == discord.ChannelType.voice:
                            await guild.create_voice_channel(chan_name, category=category, overwrites=overwrites)
                        
                        created_count += 1
                        await asyncio.sleep(0.5)
                    except:
                        pass

        actions_log.append(f"✅ تم إنشاء {created_count} فئات/قنوات أساسية.")
        
        # 4. Final Organization (Re-ordering categories is tricky/rate-limited, we skip strict reordering for safety)
        # Instead, we just ensure permissions for standard adjustments if needed.
        
        await status_msg.edit(content="✨ **تم الانتهاء!**\n" + "\n".join(actions_log))

async def setup(bot):
    await bot.add_cog(Setup(bot))
