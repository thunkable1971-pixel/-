import discord
from discord.ext import commands

class HelpSelect(discord.ui.Select):
    def __init__(self, bot):
        self.bot = bot
        options = [
            discord.SelectOption(label="الرئيسية", description="العودة للقائمة الرئيسية", emoji="🏠", value="home"),
            discord.SelectOption(label="الإشراف", description="أوامر إدارة السيرفر", emoji="🛡️", value="moderation"),
            discord.SelectOption(label="الموسيقى", description="أوامر تشغيل الموسيقى", emoji="🎵", value="music"),
            discord.SelectOption(label="المستويات", description="نظام النقاط واللفل", emoji="📈", value="leveling"),
            discord.SelectOption(label="التذاكر", description="نظام تذاكر الدعم الفني", emoji="🎫", value="tickets"),
            discord.SelectOption(label="الألعاب", description="ألعاب ترفيهية ومراهنات", emoji="🎮", value="games"),
            discord.SelectOption(label="نظام الكت", description="ألعاب جماعية وأسئلة", emoji="📱", value="kat"),
            discord.SelectOption(label="المباريات", description="نتائج ومواعيد المباريات", emoji="⚽", value="sports"),
            discord.SelectOption(label="أدوات", description="أوامر عامة ومفيدة", emoji="🔧", value="utility"),
        ]
        super().__init__(placeholder="اختر فئة الأوامر...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if self.values[0] == "home":
            embed = HelpView.create_home_embed(self.bot)
            await interaction.response.edit_message(embed=embed, view=self.view)
        else:
            category = self.values[0]
            embed = self.create_category_embed(category)
            await interaction.response.edit_message(embed=embed, view=self.view)

    def create_category_embed(self, category):
        categories = {
            "moderation": {
                "title": "🛡️ أوامر الإشراف",
                "color": discord.Color.red(),
                "commands": {
                    "!طرد (kick)": "طرد عضو من السيرفر",
                    "!حظر (ban)": "حظر عضو من السيرفر",
                    "!اسكت (mute)": "منع عضو من الكتابة والتحدث",
                    "!تكلم (unmute)": "فك الإسكات عن عضو",
                    "!مسح (clear)": "مسح عدد معين من الرسائل",
                    "!قفل (lock)": "قفل القناة الحالية",
                    "!فتح (unlock)": "فتح القناة المقفلة"
                }
            },
            "music": {
                "title": "🎵 أوامر الموسيقى",
                "color": discord.Color.blue(),
                "commands": {
                    "!شغل (play)": "تشغيل رابط أو بحث من اليوتيوب",
                    "!تخطي (skip)": "تخطي الأغنية الحالية",
                    "!قف (stop)": "إيقاف الموسيقى ومسح القائمة",
                    "!صوت (vol)": "رفع أو خفض مستوى الصوت (0-200)",
                    "!قائمة (queue)": "عرض قائمة الانتظار",
                    "!ادخل (join)": "دخول البوت إلى القناة الصوتية",
                    "!غادر (leave)": "خروج البوت من القناة الصوتية"
                }
            },
            "leveling": {
                "title": "📈 نظام المستويات",
                "color": discord.Color.green(),
                "commands": {
                    "!رتبة (rank)": "عرض مستوى المستخدم الحالي",
                    "!توب (top)": "عرض قائمة المتصدرين في السيرفر"
                }
            },
            "tickets": {
                "title": "🎫 نظام التذاكر",
                "color": discord.Color.orange(),
                "commands": {
                    "!تذاكر": "إنشاء رسالة فتح التذاكر (للإدارة)"
                }
            },
            "games": {
                "title": "🎮 الألعاب والترفيه",
                "color": discord.Color.purple(),
                "commands": {
                    "!حجرة (rps)": "لعبة حجرة ورقة مقص",
                    "!عملة (flip)": "لعبة رمي العملة",
                    "!نرد (roll)": "رمي النرد",
                    "!تخمين (guess)": "تخمين الرقم الصحيح",
                    "!كرة (8ball)": "سؤال الكرة السحرية",
                    "!روليت (roulette)": "مراهنة النقاط على الروليت"
                }
            },
            "kat": {
                "title": "📱 نظام الكت والفعاليات",
                "color": discord.Color.fuchsia(),
                "commands": {
                    "!كت (kat)": "سؤال عشوائي من نظام الكت",
                    "!تويت (tweet)": "تغريدة عشوائية",
                    "!لو_خيروك (wyb)": "لعبة لو خيروك",
                    "!صراحة (truth)": "سؤال صراحة"
                }
            },
            "sports": {
                "title": "⚽ المباريات الرياضية",
                "color": discord.Color.green(),
                "commands": {
                    "!مباريات (لايف)": "عرض المباريات المباشرة حالياً",
                    "!مواعيد [أيام]": "عرض مواعيد المباريات القادمة",
                    "!فريق <اسم>": "البحث عن فريق ومبارياته",
                    "!دوري <اسم>": "عرض مباريات دوري معين",
                    "!تتبع_مباريات": "تحديث تلقائي كل 10 ثواني (رسالة مثبتة)",
                    "!إيقاف_تتبع": "إيقاف التحديث التلقائي"
                }
            },
            "automod": {
                "title": "🛡️ الحماية التلقائية",
                "color": discord.Color.red(),
                "commands": {
                    "!إضافة_كلمة_ممنوعة \u003cكلمة\u003e": "إضافة كلمة للقائمة السوداء",
                    "!حذف_كلمة_ممنوعة \u003cكلمة\u003e": "حذف كلمة من القائمة",
                    "!قائمة_الكلمات_الممنوعة": "عرض جميع الكلمات الممنوعة",
                    "!تفعيل_حماية_الروابط": "منع إرسال الروابط",
                    "!إيقاف_حماية_الروابط": "السماح بالروابط",
                    "!حالة_الحماية": "عرض حالة نظام الحماية"
                }
            },
            "utility": {
                "title": "🔧 الأدوات العامة",
                "color": discord.Color.light_grey(),
                "commands": {
                    "!بنج (ping)": "قياس سرعة استجابة البوت",
                    "!معلومات (user)": "عرض معلومات مستخدم",
                    "!سيرفر (server)": "عرض معلومات السيرفر",
                    "!إعداد_السجلات": "إعداد نظام سجلات الدخول والخروج"
                }
            }
        }

        data = categories.get(category)
        embed = discord.Embed(title=data["title"], color=data["color"])
        
        description = ""
        for cmd, desc in data["commands"].items():
            description += f"**{cmd}**\n└ {desc}\n\n"
        
        embed.description = description
        embed.set_footer(text="استخدم الاختصار لمشاهدة فئة أخرى")
        return embed

class HelpView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=120)
        self.add_item(HelpSelect(bot))

    @staticmethod
    def create_home_embed(bot):
        embed = discord.Embed(
            title="✨ Ultimate Bot | قائمة المساعدة",
            description="مرحباً بك في قائمة المساعدة التفاعلية! استخدم القائمة المنسدلة أدناه للتنقل بين الفئات ومعرفة الأوامر المتاحة.",
            color=discord.Color.gold()
        )
        
        embed.add_field(name="❓ كيف تستخدم البوت؟", value="اختر فئة من القائمة لرؤية الأوامر الخاصة بها وشرح مفصل لكل أمر.", inline=False)
        embed.add_field(name="🌐 لوحة التحكم", value="يمكنك التحكم في البوت عبر الويب من خلال الداشبورد الخاص بنا.", inline=False)
        
        embed.set_thumbnail(url=bot.user.display_avatar.url)
        embed.set_footer(text="Ultimate Bot System", icon_url=bot.user.display_avatar.url)
        return embed

class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.group(name="مساعدة", aliases=["help", "awamer", "أوامر"], invoke_without_command=True)
    async def help_command(self, ctx):
        view = HelpView(self.bot)
        embed = HelpView.create_home_embed(self.bot)
        await ctx.send(embed=embed, view=view)

    @commands.command(name="أوامر_الإدارة", aliases=["admin_commands", "أوامر_المسؤولين", "admin"])
    @commands.has_permissions(administrator=True)
    async def admin_commands(self, ctx):
        """عرض جميع الأوامر المتاحة للمسؤولين فقط"""
        
        embed = discord.Embed(
            title="🛡️ أوامر الإدارة والمسؤولين",
            description="هذه جميع الأوامر المتاحة للمسؤولين فقط (تتطلب صلاحية Administrator)",
            color=discord.Color.gold()
        )
        
        embed.add_field(
            name="⚔️ أوامر الإشراف",
            value="`!طرد` `!حظر` `!اسكت` `!تكلم` `!مسح` `!قفل` `!فتح`",
            inline=False
        )
        
        embed.add_field(
            name="🛡️ الحماية التلقائية",
            value="`!إضافة_كلمة_ممنوعة` `!حذف_كلمة_ممنوعة` `!قائمة_الكلمات_الممنوعة`\n`!تفعيل_حماية_الروابط` `!إيقاف_حماية_الروابط` `!حالة_الحماية`",
            inline=False
        )
        
        embed.add_field(
            name="⚙️ إعداد السيرفر",
            value="`!تنظيم` `!إعداد_السجلات` `!تحديد_اي_بي`",
            inline=False
        )
        
        embed.add_field(
            name="🔧 الأوامر المخصصة",
            value="`!إضافة_أمر` `!حذف_أمر` `!قائمة_الأوامر`",
            inline=False
        )
        
        embed.add_field(
            name="🌐 لوحة التحكم",
            value="`!الموقع` - رابط لوحة التحكم\n**يمكنك إدارة كل شيء من الموقع!**",
            inline=False
        )
        
        embed.set_footer(text="💡 جميع هذه الأوامر تتطلب صلاحية Administrator")
        
        await ctx.send(embed=embed)

    @commands.command(name="جميع_الأوامر", aliases=["all_commands", "كل_الأوامر", "owner_commands"])
    @commands.is_owner()
    async def all_commands(self, ctx):
        """عرض جميع أوامر البوت (مالك البوت فقط)"""
        
        # Collect all commands from all cogs
        all_cmds = {}
        
        for cog_name, cog in self.bot.cogs.items():
            commands_list = []
            for command in cog.get_commands():
                # Get command name and aliases
                cmd_names = [command.name] + list(command.aliases)
                # Take first 2 names only to avoid clutter
                display_names = cmd_names[:2]
                commands_list.append(display_names)
            
            if commands_list:
                all_cmds[cog_name] = commands_list
        
        # Create embed
        embed = discord.Embed(
            title="👑 جميع أوامر البوت (Owner Only)",
            description=f"**إجمالي الأوامر:** {sum(len(cmds) for cmds in all_cmds.values())} أمر\n"
                       f"**عدد الـ Cogs:** {len(all_cmds)}\n\n"
                       "هذه قائمة بجميع الأوامر المتاحة في البوت:",
            color=discord.Color.gold()
        )
        
        # Add fields for each cog
        for cog_name, commands_list in sorted(all_cmds.items()):
            cog = self.bot.get_cog(cog_name)
            cmd_text = ""
            
            for command in sorted(cog.get_commands(), key=lambda x: x.name):
                # Markers
                prefix = ""
                # Check for is_owner check
                is_owner_only = any(check.__qualname__.startswith('is_owner') for check in command.checks)
                # Check for admin perms
                is_admin_only = any(hasattr(check, '__closure__') and any(isinstance(c.cell_contents, dict) and c.cell_contents.get('administrator') for c in check.__closure__) for check in command.checks if check.__qualname__.startswith('has_permissions'))
                
                if is_owner_only:
                    prefix = "👑 "
                elif is_admin_only or "admin" in command.name or "إدارة" in command.name:
                    prefix = "🛡️ "
                
                # Command names
                names = [command.name] + list(command.aliases)
                names_str = " | ".join(f"`{n}`" for n in names[:2])
                
                # Description
                desc = command.help or "لا يوجد وصف"
                if len(desc) > 50:
                    desc = desc[:47] + "..."
                
                line = f"{prefix}{names_str}\n└ {desc}\n"
                
                # Check field length limit
                if len(cmd_text) + len(line) > 1000:
                    embed.add_field(
                        name=f"📦 {cog_name} (تابع)",
                        value=cmd_text,
                        inline=False
                    )
                    cmd_text = line
                else:
                    cmd_text += line
            
            if cmd_text:
                embed.add_field(
                    name=f"📦 {cog_name} ({len(cog.get_commands())} أمر)",
                    value=cmd_text,
                    inline=False
                )
        
        embed.set_footer(text="💡 هذا الأمر متاح فقط لمالك البوت")
        
        # Send in chunks if too large
        if len(embed.fields) > 25:
            # Discord limit is 25 fields per embed
            await ctx.send("⚠️ **عدد الأوامر كبير جداً! سيتم إرسالها على عدة رسائل...**")
            
            # Split into multiple embeds
            fields = list(embed.fields)
            for i in range(0, len(fields), 25):
                chunk_embed = discord.Embed(
                    title=f"👑 جميع أوامر البوت (جزء {i//25 + 1})",
                    description=embed.description if i == 0 else "",
                    color=discord.Color.gold()
                )
                
                for field in fields[i:i+25]:
                    chunk_embed.add_field(name=field.name, value=field.value, inline=False)
                
                chunk_embed.set_footer(text=f"صفحة {i//25 + 1} | 💡 هذا الأمر متاح فقط لمالك البوت")
                await ctx.send(embed=chunk_embed)
        else:
            await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Help(bot))
