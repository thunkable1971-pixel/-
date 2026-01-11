import discord
from discord.ext import commands, tasks
import aiohttp
import asyncio
import aiosqlite
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import traceback

class Sports(commands.Cog):
    """Cog للمباريات الرياضية باستخدام YallaKora Scraping (مجانًا وبدون API Key)"""
    
    def __init__(self, bot):
        self.bot = bot
        self.live_trackers = {} # {channel_id: message_id}
        self.yesterday_trackers = {} # {channel_id: message_id}
        self.cache = []
        self.last_update = None
        
        # Start automatic updates
        self.update_matches_loop.start()
        self.update_yesterday_loop.start()

    def cog_unload(self):
        self.update_matches_loop.cancel()
        self.update_yesterday_loop.cancel()

    async def fetch_yallakora_matches(self, specific_date=None):
        """جلب المباريات من موقع يلاكورة"""
        url = "https://www.yallakora.com/match-center/"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept-Language': 'ar-EG,ar;q=0.9,en-US;q=0.8,en;q=0.7',
            'Referer': 'https://www.google.com/'
        }
        
        async with aiohttp.ClientSession() as session:
            try:
                # Add date parameter to ensure we get today's matches
                if specific_date:
                    date_str = specific_date
                else:
                    date_str = datetime.now().strftime("%m/%d/%Y")
                    
                params = {'date': date_str}
                
                async with session.get(url, headers=headers, params=params) as response:
                    if response.status != 200:
                        print(f"[ERR] Yallakora returned status {response.status}")
                        return []
                    html = await response.text()
            except Exception as e:
                print(f"[ERR] Yallakora Fetch Error: {e}")
                return []

        # Parse HTML
        soup = BeautifulSoup(html, 'html.parser')
        matches_list = []
        
        # New structure: div class="allDayCatch" -> div class="matchCard"
        # Or look for any match item
        
        # Try finding championships containers
        # Updated selector based on recent Yallakora design
        championships = soup.find_all('div', class_='matchesList')
        
        if not championships:
            # Try alternate selector
            championships = soup.select('.matchCard')
            
        for champ in championships:
            try:
                # Championship Title Logic
                league_name = "بطولة غير معروفة"
                title_tag = champ.find('div', class_='title')
                if title_tag:
                     h2 = title_tag.find('h2')
                     if h2: league_name = h2.text.strip()
                
                # Matches List
                matches_ul = champ.find('ul')
                if not matches_ul: 
                    # If using card layout
                    matches_ul = champ
                
                items = matches_ul.find_all('li') if matches_ul.name == 'ul' else matches_ul.find_all('div', class_='item')
                
                for li in items:
                    try:
                        # Teams
                        team_a_tag = li.find('div', class_='teamA')
                        team_b_tag = li.find('div', class_='teamB')
                        
                        team_a = team_a_tag.find('p').text.strip() if team_a_tag else "Unknown"
                        team_b = team_b_tag.find('p').text.strip() if team_b_tag else "Unknown"
                        
                        # Scores
                        result_div = li.find('div', class_='MResult')
                        score_a = "-"
                        score_b = "-"
                        
                        if result_div:
                            scores = result_div.find_all('span', class_='score')
                            if len(scores) >= 2:
                                score_a = scores[0].text.strip()
                                score_b = scores[1].text.strip()
                        
                        # Time/Status
                        time_status = "Unknown"
                        time_div = li.find('span', class_='time')
                        if time_div:
                             time_status = time_div.text.strip()
                        
                        # Status Logic
                        status_type = 'upcoming'
                        is_live = False
                        
                        # Heuristic to detect status
                        if "انتهت" in time_status:
                            status_type = 'finished'
                        elif "جارية" in time_status or "شوط" in time_status or "استراحة" in time_status:
                             status_type = 'live'
                             is_live = True
                        elif ":" in time_status and score_a == "-" and score_b == "-":
                             status_type = 'upcoming'
                        elif score_a != "-":
                             # If there are scores but no "Finished" text, it might be live or just finished
                             status_type = 'live'
                             is_live = True

                        match_info = {
                            'league': league_name,
                            'home': team_a,
                            'away': team_b,
                            'score_home': score_a,
                            'score_away': score_b,
                            'status': time_status,
                            'status_type': status_type,
                            'is_live': is_live
                        }
                        
                        matches_list.append(match_info)
                        
                    except Exception as e:
                        continue
                        
            except Exception as e:
                continue
                
        return matches_list

    async def build_embed(self, matches):
        if not matches:
             return discord.Embed(
                title="📅 مباريات اليوم",
                description="لا توجد مباريات أو فشل في جلب البيانات.",
                color=discord.Color.red()
            )

        embed = discord.Embed(
            title="📅 مباريات اليوم - يلا كورة",
            url="https://www.yallakora.com/match-center/",
            color=discord.Color.from_rgb(33, 33, 33),
            timestamp=datetime.now()
        )
        
        # Group by status
        live = []
        upcoming = []
        finished = []
        
        for m in matches:
            if m['status_type'] == 'live':
                live.append(m)
            elif m['status_type'] == 'upcoming':
                upcoming.append(m)
            else:
                finished.append(m)
                
        # --- LIVE ---
        if live:
            msg = ""
            for m in live:
                msg += f"🔴 **{m['league']}** ({m['status']})\n"
                msg += f"⚽ **{m['home']}** {m['score_home']} - {m['score_away']} **{m['away']}**\n\n"
            if len(msg) > 1000: msg = msg[:1000] + "..."
            embed.add_field(name="🔥 جارية الآن", value=msg, inline=False)
            
        # --- UPCOMING ---
        if upcoming:
            msg = ""
            # Limit to next 10 matches or important leagues
            count = 0
            for m in upcoming:
                # Filter for popular leagues if too many
                if count > 15: break
                msg += f"🕐 `{m['status']}` {m['home']} 🆚 {m['away']} _({m['league']})_\n"
                count += 1
            if len(upcoming) > 15: msg += f"... و {len(upcoming)-15} مباراة أخرى"
            embed.add_field(name="⏳ قريباً", value=msg, inline=False)
            
        # --- FINISHED ---
        if finished:
            msg = ""
            # Show mostly popular leagues or last 5
            count = 0
            for m in finished:
                if count >= 5: break
                msg += f"✅ **{m['home']}** {m['score_home']} - {m['score_away']} **{m['away']}**\n"
                count += 1
            if len(finished) > 5: msg += f"و {len(finished)-5} مباراة أخرى..."
            embed.add_field(name="🏁 انتهت", value=msg, inline=False)
            
        embed.set_footer(text="المصدر: YallaKora.com • تحديث تلقائي")
        return embed

    @tasks.loop(minutes=2) # Update every 2 minutes instead of 10s to be polite to the site
    async def update_matches_loop(self):
        if not self.live_trackers:
            return

        try:
            matches = await self.fetch_yallakora_matches()
            if matches:
                 self.cache = matches
                 embed = await self.build_embed(matches)
                 
                 for ch_id, msg_id in list(self.live_trackers.items()):
                    try:
                        ch = self.bot.get_channel(ch_id)
                        if ch:
                            msg = await ch.fetch_message(msg_id)
                            await msg.edit(embed=embed)
                        else:
                            self.live_trackers.pop(ch_id)
                    except Exception:
                        self.live_trackers.pop(ch_id)
        except Exception as e:
            print(f"[ERR] Match loop error: {e}")

    @update_matches_loop.before_loop
    async def before_update(self):
        await self.bot.wait_until_ready()

    @commands.command(name="اعدادات_المباريات", aliases=["set_sports", "config_matches"])
    @commands.has_permissions(administrator=True)
    async def set_matches_config(self, ctx, channel: discord.TextChannel, role: discord.Role):
        """تحديد قناة ورتبة تتبع المباريات"""
        async with aiosqlite.connect(self.bot.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO sports_settings (guild_id, allowed_channel_id, allowed_role_id) VALUES (?, ?, ?)",
                (ctx.guild.id, channel.id, role.id)
            )
            await db.commit()
        
        await ctx.send(f"✅ **تم تحديث إعدادات المباريات:**\nالقناة: {channel.mention}\nالرتبة المطلوبة: {role.mention}")

    @commands.command(name="تتبع_مباريات", aliases=["تتبع", "مباريات"])
    async def track_matches(self, ctx):
        """عرض جدول مباريات اليوم (مصدر: يلاكورة)"""
        
        # Check Permissions
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute("SELECT allowed_channel_id, allowed_role_id FROM sports_settings WHERE guild_id=?", (ctx.guild.id,)) as cursor:
                row = await cursor.fetchone()
        
        if row:
            allowed_channel_id, allowed_role_id = row
            
            # Check Channel
            if allowed_channel_id and ctx.channel.id != allowed_channel_id:
                return await ctx.send(f"❌ **هذا الأمر مخصص للقناة <#{allowed_channel_id}> فقط.**")
            
            # Check Role
            if allowed_role_id:
                role = ctx.guild.get_role(allowed_role_id)
                if role and role not in ctx.author.roles:
                    return await ctx.send(f"❌ **يجب أن يكون لديك رتبة {role.mention} لاستخدام هذا الأمر.**")
        else:
            # If no settings, maybe allow admins or show warning? 
            # Let's default to allowing everyone if not configured, OR restrict to admins. 
            # Given the request "determined in a channel ... and dedicated role", implies restriction is key.
            # But if not set, let's warn.
            if not ctx.author.guild_permissions.administrator:
                 return await ctx.send("⚠️ **لم يتم إعداد نظام المباريات بعد. يرجى من المشرفين استخدام `!اعدادات_المباريات` أولاً.**")

        if ctx.channel.id in self.live_trackers:
            await ctx.send("✅ **يتم التتبع في هذه القناة بالفعل.**")
            return
            
        load_msg = await ctx.send("🔄 **جاري جلب المباريات من يلاكورة...**")
        
        matches = await self.fetch_yallakora_matches()
        embed = await self.build_embed(matches)
        
        await load_msg.edit(content=None, embed=embed)
        
        # Add to tracker
        self.live_trackers[ctx.channel.id] = load_msg.id
        try:
            await load_msg.pin()
        except:
            pass

    @commands.command(name="ايقاف_تتبع")
    async def stop_tracking(self, ctx):
        # Check Role for stopping as well
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute("SELECT allowed_role_id FROM sports_settings WHERE guild_id=?", (ctx.guild.id,)) as cursor:
                row = await cursor.fetchone()
                
        if row and row[0]:
             role = ctx.guild.get_role(row[0])
             if role and role not in ctx.author.roles and not ctx.author.guild_permissions.administrator:
                 return await ctx.send(f"❌ **يجب أن يكون لديك رتبة {role.mention} لاستخدام هذا الأمر.**")

        if ctx.channel.id in self.live_trackers:
            del self.live_trackers[ctx.channel.id]
            await ctx.send("🛑 **تم إيقاف التتبع التلقائي.**")
        else:
            await ctx.send("❌ **لا يوجد تتبع نشط هنا.**")

    @commands.command(name="نتائج_امس", aliases=["yesterday_matches"])
    async def yesterday_matches(self, ctx):
        """عرض نتائج مباريات الأمس"""
        # (This is just a one-time view command, kept for convenience but no tracking here)
        await self.track_yesterday_matches(ctx) # Reuse logic

    @commands.command(name="تتبع_نتائج_امس", aliases=["track_yesterday", "تتبع_امس"])
    async def track_yesterday_matches(self, ctx):
        """تتبع وعرض نتائج مباريات الأمس (تحديث تلقائي)"""
        try:
            # Check permissions
            async with aiosqlite.connect(self.bot.db_path) as db:
                async with db.execute("SELECT allowed_channel_id, allowed_role_id FROM sports_settings WHERE guild_id=?", (ctx.guild.id,)) as cursor:
                    row = await cursor.fetchone()
            
            if row:
                allowed_channel_id, allowed_role_id = row
                if allowed_channel_id and ctx.channel.id != allowed_channel_id:
                    return await ctx.send(f"❌ **هذا الأمر مخصص للقناة <#{allowed_channel_id}> فقط.**")
                if allowed_role_id:
                    role = ctx.guild.get_role(allowed_role_id)
                    if role and role not in ctx.author.roles:
                        return await ctx.send(f"❌ **يجب أن يكون لديك رتبة {role.mention} لاستخدام هذا الأمر.**")
            else:
                 if not ctx.author.guild_permissions.administrator:
                     return await ctx.send("⚠️ **يرجى من المشرفين استخدام `!اعدادات_المباريات` أولاً.**")
            
            if ctx.channel.id in self.yesterday_trackers:
                 await ctx.send("✅ **يتم تتبع نتائج الأمس في هذه القناة بالفعل.**")
                 return

            yesterday_obj = datetime.now() - timedelta(days=1)
            yesterday_str = yesterday_obj.strftime("%m/%d/%Y")
            
            msg = await ctx.send(f"🔄 **جاري جلب نتائج مباريات الأمس ({yesterday_str})...**")
            
            try:
                matches = await self.fetch_yallakora_matches(yesterday_str)
                embed = await self.build_embed(matches)
                embed.title = f"📅 نتائج مباريات الأمس - {yesterday_str}"
                
                await msg.edit(content=None, embed=embed)
                
                # Add to yesterday tracker
                self.yesterday_trackers[ctx.channel.id] = msg.id
                try:
                    await msg.pin()
                except: pass
            except Exception as e:
                traceback.print_exc()
                await msg.edit(content=f"❌ **حدث خطأ أثناء جلب البيانات:**\n`{e}`")
                
        except Exception as e:
            traceback.print_exc()
            await ctx.send(f"❌ **حدث خطأ غير متوقع:**\n`{e}`")

    @commands.command(name="ايقاف_تتبع_امس")
    async def stop_yesterday_tracking(self, ctx):
        async with aiosqlite.connect(self.bot.db_path) as db:
            async with db.execute("SELECT allowed_role_id FROM sports_settings WHERE guild_id=?", (ctx.guild.id,)) as cursor:
                row = await cursor.fetchone()
                
        if row and row[0]:
             role = ctx.guild.get_role(row[0])
             if role and role not in ctx.author.roles and not ctx.author.guild_permissions.administrator:
                 return await ctx.send(f"❌ **يجب أن يكون لديك رتبة {role.mention} لاستخدام هذا الأمر.**")

        if ctx.channel.id in self.yesterday_trackers:
            del self.yesterday_trackers[ctx.channel.id]
            await ctx.send("🛑 **تم إيقاف تتبع نتائج الأمس.**")
        else:
            await ctx.send("❌ **لا يوجد تتبع نشط لنتائج الأمس هنا.**")

    @tasks.loop(minutes=60) # Update yesterday matches every hour
    async def update_yesterday_loop(self):
        if not self.yesterday_trackers:
            return

        try:
            yesterday_obj = datetime.now() - timedelta(days=1)
            yesterday_str = yesterday_obj.strftime("%m/%d/%Y")
            
            matches = await self.fetch_yallakora_matches(yesterday_str)
            if matches:
                 embed = await self.build_embed(matches)
                 embed.title = f"📅 نتائج مباريات الأمس - {yesterday_str}"
                 
                 for ch_id, msg_id in list(self.yesterday_trackers.items()):
                    try:
                        ch = self.bot.get_channel(ch_id)
                        if ch:
                            msg = await ch.fetch_message(msg_id)
                            await msg.edit(embed=embed)
                        else:
                            self.yesterday_trackers.pop(ch_id)
                    except Exception:
                        self.yesterday_trackers.pop(ch_id)
        except Exception as e:
            print(f"[ERR] Yesterday loop error: {e}")

    @update_yesterday_loop.before_loop
    async def before_update_yesterday(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(Sports(bot))
