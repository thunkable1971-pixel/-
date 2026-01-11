import discord
from discord.ext import commands
from discord import ui
from quart import Quart, render_template, request, session, redirect, url_for
import os
import aiohttp
from functools import wraps
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)

# Global variable to store manually set IP
MANUAL_IP = None

def get_local_ips():
    import socket
    ips = []
    
    if MANUAL_IP:
        return [MANUAL_IP]

    try:
        # 1. Try connecting to Google DNS to find the interface used for internet
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.1)
        try:
            s.connect(("8.8.8.8", 80))
            primary_ip = s.getsockname()[0]
            ips.append(primary_ip)
        except:
            pass
        finally:
            s.close()
            
        # 2. Get all other IPs
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None):
            ip = info[4][0]
            if "." in ip and ip != "127.0.0.1" and ip not in ips:
                ips.append(ip)
    except:
        pass
    
    if not ips:
        ips = ["127.0.0.1"]
    return ips

def get_local_ip():
    return get_local_ips()[0]

app = Quart(__name__, 
            template_folder=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'templates'),
            static_folder=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static'))

# Use persistent session secret from .env
SESSION_SECRET = os.getenv("SESSION_SECRET")
if SESSION_SECRET:
    app.secret_key = SESSION_SECRET
else:
    app.secret_key = os.urandom(24)
    print("[WARN] SESSION_SECRET not found in .env, using random key (sessions will reset on restart)")

# Load config
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
CONFIG_REDIRECT_URI = os.getenv("REDIRECT_URI") or "http://localhost:5000/callback"
API_BASE_URL = 'https://discord.com/api/v10'

# Security: Rate limiting storage
from collections import defaultdict
from datetime import datetime, timedelta

rate_limit_storage = defaultdict(list)

def check_rate_limit(identifier, max_requests=5, window_minutes=1):
    """Simple rate limiting check"""
    now = datetime.now()
    window_start = now - timedelta(minutes=window_minutes)
    
    # Clean old requests
    rate_limit_storage[identifier] = [
        req_time for req_time in rate_limit_storage[identifier]
        if req_time > window_start
    ]
    
    # Check if limit exceeded
    if len(rate_limit_storage[identifier]) >= max_requests:
        return False
    
    # Add current request
    rate_limit_storage[identifier].append(now)
    return True

# Security: Logging
import logging
security_logger = logging.getLogger('security')
security_handler = logging.FileHandler('security.log')
security_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
security_logger.addHandler(security_handler)
security_logger.setLevel(logging.INFO)

# Security: CSRF Protection
import secrets

def generate_csrf_token():
    """Generate CSRF token for session"""
    return secrets.token_hex(32)

def validate_csrf_token(provided_token):
    """Validate CSRF token"""
    expected_token = session.get('csrf_token')
    return expected_token and secrets.compare_digest(expected_token, provided_token)

def login_required(f):
    @wraps(f)
    async def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return await f(*args, **kwargs)
    return decorated_function

def owner_required(f):
    @wraps(f)
    async def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('index'))
        
        bot = app.config['BOT']
        user_id = int(session['user_id'])
        
        # Strictly check if user is the bot owner
        app_info = await bot.application_info()
        if user_id != app_info.owner.id:
            return "Unauthorized: Owner only.", 403
            
        return await f(*args, **kwargs)
    return decorated_function

async def verify_server_access(user_id, guild_id):
    """
    Verify user has access to a server:
    1. Bot must be in the server
    2. User must be a member of the server
    """
    bot = app.config['BOT']
    guild = bot.get_guild(int(guild_id))
    
    if not guild:
        return False
    
    member = guild.get_member(int(user_id))
    if not member:
        try:
            member = await guild.fetch_member(int(user_id))
        except:
            return False
    
    return member is not None

async def verify_server_admin(user_id, guild_id):
    """
    Verify user has admin permissions in a server:
    1. Must be a member (via verify_server_access)
    2. Must have Administrator OR Manage Server permission
    """
    if not await verify_server_access(user_id, guild_id):
        return False
    
    bot = app.config['BOT']
    guild = bot.get_guild(int(guild_id))
    member = guild.get_member(int(user_id))
    
    if not member:
        return False
    
    return member.guild_permissions.administrator or member.guild_permissions.manage_guild

def server_member_required(f):
    """Decorator to ensure user is a member of the specified server"""
    @wraps(f)
    async def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        
        guild_id = kwargs.get('guild_id')
        if not guild_id:
            return "Server ID required", 400
        
        user_id = int(session['user_id'])
        
        if not await verify_server_access(user_id, guild_id):
            return await render_template('error.html', 
                error_title="⛔ Access Denied",
                error_message="You don't have access to this server. The bot must be in your server and you must be a member.",
                session=session
            ), 403
        
        return await f(*args, **kwargs)
    return decorated_function

def server_admin_required(f):
    """Decorator to ensure user has admin permissions in the specified server"""
    @wraps(f)
    async def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        
        guild_id = kwargs.get('guild_id')
        if not guild_id:
            return "Server ID required", 400
        
        user_id = int(session['user_id'])
        
        if not await verify_server_admin(user_id, guild_id):
            return await render_template('error.html',
                error_title="⛔ Admin Access Required",
                error_message="You need Administrator or Manage Server permissions to access this page.",
                session=session
            ), 403
        
        return await f(*args, **kwargs)
    return decorated_function


class Dashboard(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.app = app
        self._server_task = None
        
        # Pass bot instance to app config to access it in routes if needed
        app.config['BOT'] = self.bot
        
        @app.context_processor
        def inject_global_vars():
            return {
                'is_premium_bot': getattr(self.bot, "is_premium_mode", False),
                'bot': self.bot
            }

    def cog_unload(self):
        if self._server_task:
            self._server_task.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        # Start Quart app when bot is ready
        if not self._server_task:
            # Check for PORT env var (common in hosting)
            env_port = os.getenv("PORT")
            if env_port:
                port = int(env_port)
            else:
                port = 5001 if getattr(self.bot, "is_premium_mode", False) else 5000
                
            try:
                self._server_task = self.bot.loop.create_task(app.run_task(host='0.0.0.0', port=port, debug=False))
                print(f"[INFO] Dashboard attempt on port {port}")
            except Exception as e:
                print(f"[WARN] Failed to start dashboard on port {port}: {e}")
            print(f"[INFO] Dashboard running on http://{get_local_ip()}:{port}")

    @commands.command(name="تحديد_اي_بي", aliases=["setip"])
    @commands.has_permissions(administrator=True)
    async def set_ip(self, ctx, ip: str):
        """تحديد عنوان الـ IP يدوياً (لإصلاح رابط الجوال)"""
        global MANUAL_IP
        if ip.lower() == "auto":
            MANUAL_IP = None
            await ctx.send("✅ **تم إعادة تعيين الـ IP إلى الوضع التلقائي.**")
        else:
            # Simple validation
            parts = ip.split('.')
            if len(parts) != 4:
                 await ctx.send("❌ **يرجى كتابة IP صحيح (مثال: 192.168.1.5).**")
                 return
            
            MANUAL_IP = ip
            await ctx.send(f"✅ **تم تحديد الـ IP يدوياً إلى:** `{ip}`\nالآن جرب أمر `!الموقع`.")

    @commands.command(name="الموقع", aliases=["رابط", "site", "dashboard", "dash"])
    async def dashboard_link(self, ctx):
        # 1. Check for configured Public URL first (Hosted Mode)
        public_url = os.getenv("APP_PUBLIC_URL")
        
        # 2. If not set, check if we have a generated Cloudflare URL (Local Global Mode)
        if not public_url:
            try:
                import json
                json_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'current_oauth_urls.json')
                if os.path.exists(json_path):
                    with open(json_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        # Determine if we are premium or free to pick the right URL
                        key = 'premium_bot' if getattr(self.bot, "is_premium_mode", False) else 'free_bot'
                        if key in data and data[key].get('long_url'):
                            public_url = data[key]['long_url']
            except:
                pass

        if public_url:
             # Hosted Mode (Discloud, VPS, etc) OR Cloudflare Tunnel
             final_url = public_url.rstrip('/')
             description = "اضغط على الزر أدناه للدخول إلى لوحة التحكم:"
             footer = "🌍 هذا الرابط يعمل من أي مكان في العالم"
        else:
             # Local Mode (Development)
             local_ip = get_local_ip()
             port = 5001 if getattr(self.bot, "is_premium_mode", False) else 5000
             final_url = f"http://{local_ip}:{port}"
             description = "⚠️ يعمل هذا الرابط وأنت على نفس الشبكة فقط (Localhost)"
             footer = "🏠 وضع التطوير المحلي"
        
        embed = discord.Embed(
            title="🌐 FALCON BOT | لوحة التحكم",
            description=description,
            color=discord.Color.from_rgb(99, 102, 241)
        )
        
        embed.add_field(name="🔗 الرابط", value=f"[اضغط هنا لفتح الموقع]({final_url})", inline=False)
        embed.set_footer(text=footer)
        
        view = ui.View()
        view.add_item(ui.Button(label="فتح الموقع 🌐", url=final_url, style=discord.ButtonStyle.link))
        
        await ctx.send(embed=embed, view=view)

    @commands.command(name="موقع_مختصر", aliases=["رابط_مختصر", "short_url", "global_link"])
    async def shortened_dashboard_link(self, ctx):
        """عرض الرابط المختصر للوصول العالمي"""
        import json
        import os
        
        is_premium = getattr(self.bot, "is_premium_mode", False)
        bot_type = 'premium_bot' if is_premium else 'free_bot'
        
        # Try to load shortened URLs
        shortened_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shortened_urls.json')
        
        embed = discord.Embed(
            title="🌍 FALCON BOT | الوصول العالمي",
            description="يمكن لأي شخص في العالم فتح هذا الرابط!",
            color=discord.Color.from_rgb(34, 197, 94)
        )
        
        if os.path.exists(shortened_file):
            try:
                with open(shortened_file, 'r', encoding='utf-8') as f:
                    urls_data = json.load(f)
                
                if bot_type in urls_data:
                    short_url = urls_data[bot_type]['short_url']
                    long_url = urls_data[bot_type]['long_url']
                    
                    embed.add_field(
                        name="🔗 الرابط المختصر",
                        value=f"[{short_url}]({short_url})",
                        inline=False
                    )
                    
                    embed.add_field(
                        name="📱 كيفية الاستخدام",
                        value="1. انسخ الرابط أعلاه\n2. افتحه من أي متصفح في العالم\n3. سجل دخول بحساب Discord\n4. استمتع بلوحة التحكم!",
                        inline=False
                    )
                    
                    embed.set_footer(text="✅ آمن | يتطلب تسجيل دخول Discord")
                    
                    view = ui.View()
                    view.add_item(ui.Button(label="🌐 فتح الموقع", url=short_url, style=discord.ButtonStyle.link))
                    
                    await ctx.send(embed=embed, view=view)
                    return
            except Exception as e:
                print(f"[ERR] Failed to load shortened URLs: {e}")
        
        # If no shortened URL found
        embed.description = "⚠️ لم يتم إنشاء رابط مختصر بعد!"
        embed.add_field(
            name="📝 كيفية الإنشاء",
            value="1. شغّل Cloudflare Tunnel\n2. نفذ الأمر: `python shorten_urls.py`\n3. أدخل الروابط الطويلة\n4. جرب هذا الأمر مرة أخرى",
            inline=False
        )
        
        await ctx.send(embed=embed)


    @commands.command(name="فحص_الشبكة", aliases=["check_network", "debug_ip"])
    @commands.has_permissions(administrator=True)
    async def debug_network(self, ctx):
        """فحص إعدادات الشبكة وحل مشاكل الاتصال من الجوال"""
        local_ip = get_local_ip()
        
        embed = discord.Embed(
            title="🔍 فحص إعدادات الشبكة",
            description="إذا لم يعمل الموقع على الجوال، جرب الخطوات التالية:",
            color=discord.Color.orange()
        )
        
        embed.add_field(
            name="1️⃣ التأكد من الـ IP",
            value=f"عنوان جهازك الحالي هو: `{local_ip}`\nتأكد أنك تكتبه في متصفح الجوال بهذا الشكل: `http://{local_ip}:{port}`",
            inline=False
        )
        
        embed.add_field(
            name="2️⃣ جدار الحماية (Firewall)",
            value="قد يقوم ويندوز بمنع الاتصال. لحل ذلك، قم بتشغيل هذا الأمر في **PowerShell** كمسؤول:\n```powershell\nNew-NetFirewallRule -DisplayName 'Discord Bot' -Direction Inbound -LocalPort 5000 -Protocol TCP -Action Allow\n```",
            inline=False
        )
        
        embed.add_field(
            name="3️⃣ نفس الشبكة",
            value="تأكد أن الجوال والكمبيوتر متصلان بنفس شبكة الواي فاي (Wi-Fi).",
            inline=False
        )
        
        await ctx.send(embed=embed)

    @commands.command(name="فحص_اوث", aliases=["check_oauth", "oauth_debug"])
    @commands.has_permissions(administrator=True)
    async def debug_oauth(self, ctx):
        """فحص إعدادات OAuth وعرض الروابط المطلوبة"""
        import json
        local_ip = get_local_ip()
        port = 5001 if getattr(self.bot, "is_premium_mode", False) else 5000
        is_premium = getattr(self.bot, "is_premium_mode", False)
        
        embed = discord.Embed(
            title="🔐 فحص إعدادات OAuth",
            description="تأكد من تسجيل هذه الروابط في Discord Developer Portal",
            color=discord.Color.blue()
        )
        
        # Try to load Cloudflare URLs
        cloudflare_url = None
        oauth_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'current_oauth_urls.json')
        
        if os.path.exists(oauth_file):
            try:
                with open(oauth_file, 'r', encoding='utf-8') as f:
                    oauth_data = json.load(f)
                    bot_key = 'premium_bot' if is_premium else 'free_bot'
                    if bot_key in oauth_data:
                        cloudflare_url = oauth_data[bot_key].get('long_url')
            except:
                pass
        
        required_uris = [
            f"http://localhost:{port}/callback",
            f"http://127.0.0.1:{port}/callback",
            f"http://{local_ip}:{port}/callback"
        ]
        
        # Add Cloudflare URL if available
        if cloudflare_url and not cloudflare_url.startswith('Check'):
            required_uris.append(f"{cloudflare_url.rstrip('/')}/callback")
        
        embed.add_field(
            name="📋 Redirect URIs المطلوبة",
            value="\n".join([f"`{uri}`" for uri in required_uris]),
            inline=False
        )
        
        if cloudflare_url and not cloudflare_url.startswith('Check'):
            embed.add_field(
                name="🌐 رابط Cloudflare الحالي",
                value=f"[{cloudflare_url}]({cloudflare_url})",
                inline=False
            )
        
        embed.add_field(
            name="📍 كيفية التسجيل",
            value=(
                "1. اذهب إلى https://discord.com/developers/applications\n"
                f"2. اختر تطبيقك (ID: `{CLIENT_ID}`)\n"
                "3. اذهب إلى **OAuth2** → **Redirects**\n"
                "4. أضف جميع الروابط أعلاه\n"
                "5. احفظ التغييرات"
            ),
            inline=False
        )
        
        embed.add_field(
            name="💡 نصيحة",
            value=f"لعرض جميع التفاصيل، شغّل: `python update_oauth_urls.py`",
            inline=False
        )
        
        embed.set_footer(text="⚠️ روابط Cloudflare تتغير عند كل إعادة تشغيل")
        
        await ctx.send(embed=embed)

@app.route('/')
async def index():
    try:
        bot = app.config['BOT']
        guild_count = len(bot.guilds)
        member_count = sum(g.member_count for g in bot.guilds)
        command_count = len(bot.commands)
        
        return await render_template(
            'index.html', 
            session=session, 
            guild_count=guild_count,
            member_count=member_count,
            command_count=command_count
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        return f"An error occurred: {e}", 500

@app.route('/oauth-setup')
async def oauth_setup():
    """Display OAuth setup instructions with current URLs"""
    import json
    
    # Load current OAuth URLs
    oauth_data = {}
    oauth_file = 'current_oauth_urls.json'
    if os.path.exists(oauth_file):
        try:
            with open(oauth_file, 'r', encoding='utf-8') as f:
                oauth_data = json.load(f)
        except:
            pass
    
    # Get CLIENT_IDs
    free_client_id = os.getenv("CLIENT_ID")
    premium_client_id = os.getenv("PREMIUM_CLIENT_ID")
    
    # Prepare data for template
    free_bot_data = {
        'client_id': free_client_id,
        'cloudflare_url': oauth_data.get('free_bot', {}).get('long_url'),
        'callback_url': oauth_data.get('free_bot', {}).get('callback_url'),
        'portal_link': f"https://discord.com/developers/applications/{free_client_id}/oauth2" if free_client_id else None
    }
    
    premium_bot_data = {
        'client_id': premium_client_id,
        'cloudflare_url': oauth_data.get('premium_bot', {}).get('long_url'),
        'callback_url': oauth_data.get('premium_bot', {}).get('callback_url'),
        'portal_link': f"https://discord.com/developers/applications/{premium_client_id}/oauth2" if premium_client_id else None
    }
    
    return await render_template(
        'oauth_setup.html',
        session=session,
        free_bot=free_bot_data,
        premium_bot=premium_bot_data
    )

@app.route('/admin')
@owner_required
async def admin_panel():
    bot = app.config['BOT']
    import sqlite3
    
    # Get global statistics
    guild_count = len(bot.guilds)
    member_count = sum(g.member_count for g in bot.guilds)
    
    # Get whitelist
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("SELECT user_id FROM whitelist")
    whitelist_ids = [row[0] for row in c.fetchall()]
    conn.close()
    
    whitelisted_users = []
    for uid in whitelist_ids:
        u = bot.get_user(uid)
        whitelisted_users.append({'id': uid, 'name': u.name if u else f"User {uid}"})
        
    return await render_template(
        'admin.html',
        session=session,
        guild_count=guild_count,
        member_count=member_count,
        whitelisted_users=whitelisted_users,
        guilds=bot.guilds
    )

@app.route('/api/admin/broadcast', methods=['POST'])
@owner_required
async def admin_broadcast():
    bot = app.config['BOT']
    form = await request.form
    message = form.get('message')
    
    if not message:
        return "Message is empty", 400
        
    count = 0
    for guild in bot.guilds:
        # Find the best channel to send message
        channel = guild.system_channel
        if not channel or not channel.permissions_for(guild.me).send_messages:
            for c in guild.text_channels:
                if c.permissions_for(guild.me).send_messages:
                    channel = c
                    break
        
        if channel:
            try:
                embed = discord.Embed(
                    title="📢 إعلان من إدارة البوت",
                    description=message,
                    color=discord.Color.gold()
                )
                embed.set_footer(text="FALCON Global Announcement")
                await channel.send(embed=embed)
                count += 1
            except:
                continue
                
    return redirect(url_for('admin_panel'))

@app.route('/login')
async def login():
    # Rate limiting
    client_ip = request.remote_addr
    if not check_rate_limit(f"login_{client_ip}", max_requests=5, window_minutes=1):
        security_logger.warning(f"Rate limit exceeded for login from IP: {client_ip}")
        return "Too many login attempts. Please try again later.", 429
    
    if not CLIENT_ID or not CLIENT_SECRET or CLIENT_SECRET == "YOUR_CLIENT_SECRET_HERE":
        return "Configuration Error: Check .env file", 500
        
    # Determine current host (Manual Override or Automatic)
    public_url = os.getenv("APP_PUBLIC_URL")
    if public_url:
        current_host = public_url.rstrip('/')
    else:
        current_host = request.host_url.rstrip('/')
        
    redirect_uri = f"{current_host}/callback"
    
    import urllib.parse as _urlparse
    scope = 'identify guilds'
    encoded_redirect = _urlparse.quote(redirect_uri, safe='')
    encoded_scope = _urlparse.quote(scope, safe='')
    discord_login_url = (
        f"{API_BASE_URL}/oauth2/authorize?client_id={CLIENT_ID}&redirect_uri={encoded_redirect}&response_type=code&scope={encoded_scope}"
    )
    
    security_logger.info(f"Login initiated from IP: {client_ip}")
    return redirect(discord_login_url)

@app.route('/callback')
async def callback():
    # Rate limiting
    client_ip = request.remote_addr
    if not check_rate_limit(f"callback_{client_ip}", max_requests=10, window_minutes=1):
        security_logger.warning(f"Rate limit exceeded for callback from IP: {client_ip}")
        return "Too many requests. Please try again later.", 429
    
    code = request.args.get('code')
    if not code:
        security_logger.warning(f"Callback without code from IP: {client_ip}")
        return redirect(url_for('index'))

    # Determine current host (Manual Override or Automatic)
    public_url = os.getenv("APP_PUBLIC_URL")
    if public_url:
        current_host = public_url.rstrip('/')
    else:
        current_host = request.host_url.rstrip('/')
        
    redirect_uri = f"{current_host}/callback"
    
    data = {
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': redirect_uri,
        'scope': 'identify guilds'
    }

    try:
        async with aiohttp.ClientSession() as session_http:
            async with session_http.post(f'{API_BASE_URL}/oauth2/token', data=data) as resp:
                if resp.status != 200:
                    security_logger.error(f"OAuth token failed from IP: {client_ip}, status: {resp.status}")
                    return f"Failed to get token: {await resp.text()}", resp.status
                token_data = await resp.json()
                access_token = token_data['access_token']

            # Get User Info
            headers = {'Authorization': f"Bearer {access_token}"}
            async with session_http.get(f'{API_BASE_URL}/users/@me', headers=headers) as resp:
                if resp.status != 200:
                    security_logger.error(f"Failed to get user info from IP: {client_ip}")
                    return redirect(url_for('login'))
                user_data = await resp.json()
                session['user_id'] = user_data['id']
                session['username'] = user_data['username']
                session['avatar'] = user_data['avatar']
                
                # Generate CSRF token for session
                session['csrf_token'] = generate_csrf_token()
                
                # Check if this user is the owner to set as admin in session
                bot = app.config['BOT']
                app_info = await bot.application_info()
                session['is_owner'] = (int(user_data['id']) == app_info.owner.id)
                
                security_logger.info(f"Successful login: user_id={user_data['id']}, username={user_data['username']}, IP={client_ip}")

    except Exception as e:
        security_logger.error(f"Error in callback from IP {client_ip}: {e}")
        print(f"Error in callback: {e}")
        return redirect(url_for('index'))
    
    return redirect(url_for('dashboard'))

@app.route('/logout')
async def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/servers')
@login_required
async def server_list():
    """Show list of servers where user has access"""
    bot = app.config['BOT']
    user_id = int(session['user_id'])
    
    # Get all servers where user is a member and bot is present
    user_servers = []
    for guild in bot.guilds:
        member = guild.get_member(user_id)
        if not member:
            try:
                member = await guild.fetch_member(user_id)
            except:
                continue
        
        # Check if user has admin permissions
        perms = member.guild_permissions
        has_admin = perms.administrator or perms.manage_guild
        
        user_servers.append({
            'id': guild.id,
            'name': guild.name,
            'icon': guild.icon.url if guild.icon else None,
            'member_count': guild.member_count,
            'has_admin': has_admin,
            'owner': guild.owner_id == user_id
        })
    
    return await render_template(
        'servers.html',
        session=session,
        servers=user_servers
    )

@app.route('/server/<int:guild_id>')
@server_member_required
async def server_dashboard(guild_id):
    """Server-specific dashboard (view only for members)"""
    bot = app.config['BOT']
    guild = bot.get_guild(guild_id)
    user_id = int(session['user_id'])
    member = guild.get_member(user_id)
    
    # Check if user has admin permissions
    has_admin = member.guild_permissions.administrator or member.guild_permissions.manage_guild
    
    import aiosqlite
    
    # Fetch Stats
    total_messages = 0
    total_voice_seconds = 0
    top_text_data = []
    top_voice_data = []
    
    try:
        async with aiosqlite.connect("database.db") as db:
            # 1. Global Stats
            async with db.execute("SELECT total_messages, total_voice_seconds FROM guild_stats WHERE guild_id=?", (guild_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    total_messages = row[0]
                    total_voice_seconds = row[1]
            
            # 2. Top Text (XP)
            async with db.execute("SELECT user_id, xp, level FROM guild_levels WHERE guild_id=? ORDER BY xp DESC LIMIT 10", (guild_id,)) as cursor:
                top_text_rows = await cursor.fetchall()
                
            # 3. Top Voice (Time)
            async with db.execute("SELECT user_id, total_seconds FROM guild_voice_stats WHERE guild_id=? ORDER BY total_seconds DESC LIMIT 10", (guild_id,)) as cursor:
                top_voice_rows = await cursor.fetchall()
                
        # Format Data
        async def resolve_user(user_id):
            member = guild.get_member(user_id)
            if member:
                return member.display_name, member.display_avatar.url
            try:
                user = await bot.fetch_user(user_id)
                return user.name, user.display_avatar.url
            except:
                return "مستخدم غير موجود", "https://cdn.discordapp.com/embed/avatars/0.png"

        # Process Top Text
        top_text = []
        for uid, xp, level in top_text_rows:
            name, avatar = await resolve_user(uid)
            top_text.append({'name': name, 'avatar_url': avatar, 'xp': f"{xp:,}", 'level': level})

        # Process Top Voice
        top_voice = []
        for uid, seconds in top_voice_rows:
            name, avatar = await resolve_user(uid)
            
            # Format time
            m, s = divmod(seconds, 60)
            h, m = divmod(m, 60)
            if h > 0:
                time_str = f"{h}س {m}د"
            else:
                time_str = f"{m}د {s}ث"
                
            top_voice.append({'name': name, 'avatar_url': avatar, 'time_str': time_str})
            
    except Exception as e:
        print(f"[ERR] Dashboard stats error: {e}")
        import traceback
        traceback.print_exc()

    
    
    # Calculate detailed stats
    # Calculate detailed stats
    online_count = sum(1 for m in guild.members if m.status == discord.Status.online)
    idle_count = sum(1 for m in guild.members if m.status == discord.Status.idle)
    dnd_count = sum(1 for m in guild.members if m.status == discord.Status.dnd)
    offline_count = sum(1 for m in guild.members if m.status == discord.Status.offline)
    
    bot_count = sum(1 for m in guild.members if m.bot)
    human_count = guild.member_count - bot_count
    admin_count = sum(1 for m in guild.members if m.guild_permissions.administrator)
    
    # Top Roles (excluding @everyone)
    roles = [r for r in guild.roles if not r.is_default()]
    roles.sort(key=lambda x: len(x.members), reverse=True)
    top_roles = [{'name': r.name, 'color': str(r.color), 'count': len(r.members)} for r in roles[:5]]
    
    # Calculate interacting members count (Unique users in DB)
    interacting_count = 0
    try:
         async with aiosqlite.connect("database.db") as db:
            # Union of text and voice users to get unique count
            query = """
            SELECT COUNT(*) FROM (
                SELECT user_id FROM guild_levels WHERE guild_id=?
                UNION
                SELECT user_id FROM guild_voice_stats WHERE guild_id=?
            )
            """
            async with db.execute(query, (guild_id, guild_id)) as cursor:
                 row = await cursor.fetchone()
                 if row: interacting_count = row[0]
    except Exception as e:
        print(f"[ERR] Failed to count interacting users: {e}")

    # -- LIVE ACTIVITY FEATURES --
    
    # 1. Active Voice Participants (Real-time)
    live_voice_users = []
    for vc in guild.voice_channels:
        for member in vc.members:
            live_voice_users.append({
                'name': member.display_name,
                'avatar_url': member.display_avatar.url,
                'channel': vc.name,
                'is_mute': member.voice.self_mute or member.voice.mute,
                'is_deaf': member.voice.self_deaf or member.voice.deaf
            })
    
    # 2. Recent Text Activity (From Leveling Cog Cache)
    recent_text_users = []
    leveling_cog = bot.get_cog('Leveling')
    if leveling_cog:
        # cooldowns keys are f"{guild_id}-{user_id}"
        # Filter for this guild
        current_time = __import__('time').time()
        recent = [] 
        for key, timestamp in leveling_cog.cooldowns.items():
            if key.startswith(f"{guild_id}-"):
                # Check if active in last 15 minutes (900s)
                if current_time - timestamp < 900:
                   try:
                       uid = int(key.split('-')[1])
                       recent.append((uid, timestamp))
                   except: 
                       pass
        
        # Sort by most recent
        recent.sort(key=lambda x: x[1], reverse=True)
        
        # Resolve members (limit 10)
        for uid, ts in recent[:10]:
            member = guild.get_member(uid)
            if member:
                algo_minutes = int((current_time - ts) / 60)
                time_ago = f"منذ {algo_minutes} دقيقة" if algo_minutes > 0 else "الآن"
                
                recent_text_users.append({
                    'name': member.display_name,
                    'avatar_url': member.display_avatar.url,
                    'time_ago': time_ago
                })

    # Format totals
    total_voice_time = f"{total_voice_seconds // 3600:.1f}"

    return await render_template(
        'server_dashboard.html',
        session=session,
        guild=guild,
        has_admin=has_admin,
        total_messages=f"{total_messages:,}",
        total_voice_time=total_voice_time,
        top_text=top_text,
        top_voice=top_voice,
        online_count=f"{online_count:,}",
        idle_count=idle_count,
        dnd_count=dnd_count,
        offline_count=offline_count,
        human_count=human_count,
        top_roles=top_roles,
        bot_count=f"{bot_count:,}",
        admin_count=f"{admin_count:,}",
        interacting_count=f"{interacting_count:,}",
        live_voice_users=live_voice_users,
        recent_text_users=recent_text_users
    )

@app.route('/server/<int:guild_id>/admin')
@server_admin_required
async def server_admin(guild_id):
    """Server-specific admin page (admin only)"""
    import sqlite3
    bot = app.config['BOT']
    guild = bot.get_guild(guild_id)
    user_id = int(session['user_id'])
    member = guild.get_member(user_id)
    
    # Get server settings from database
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    # Get prefix
    c.execute("SELECT prefix, disabled_cogs FROM settings WHERE guild_id=?", (guild_id,))
    result = c.fetchone()
    prefix = result[0] if result else '!'
    disabled_cogs = result[1].split(',') if result and result[1] else []
    
    # Get custom commands
    c.execute("SELECT id, command_name, response FROM custom_commands WHERE guild_id=?", (guild_id,))
    custom_commands = [{'id': cmd[0], 'name': cmd[1], 'response': cmd[2]} for cmd in c.fetchall()]
    
    # Get welcome settings
    c.execute("SELECT welcome_channel_id, welcome_message FROM welcome_settings WHERE guild_id=?", (guild_id,))
    welcome_data = c.fetchone()
    welcome_channel = welcome_data[0] if welcome_data else None
    welcome_message = welcome_data[1] if welcome_data else None
    
    # Get automod settings
    c.execute("SELECT anti_links FROM automod_settings WHERE guild_id=?", (guild_id,))
    automod_data = c.fetchone()
    anti_links = automod_data[0] if automod_data else 0
    
    conn.close()
    
    return await render_template(
        'server_admin.html',
        session=session,
        guild=guild,
        member=member,
        prefix=prefix,
        disabled_cogs=disabled_cogs,
        custom_commands=custom_commands,
        welcome_channel=welcome_channel,
        welcome_message=welcome_message,
        anti_links=anti_links
    )


@app.route('/dashboard')
@login_required
async def dashboard():
    bot = app.config['BOT']
    guild_count = len(bot.guilds)
    user_count = sum(guild.member_count for guild in bot.guilds)
    ping = round(bot.latency * 1000) if bot.latency else 0
    
    user_id = int(session['user_id'])
    
    # Pre-process guilds for the channel selector
    processed_guilds = []
    for guild in bot.guilds:
        member = guild.get_member(user_id)
        if not member:
            # Try fetching if not in cache
            try:
                member = await guild.fetch_member(user_id)
            except:
                continue
        
        # Check permissions: Administrator or Manage Server
        perms = member.guild_permissions
        if not (perms.administrator or perms.manage_guild):
            continue

        processed_guilds.append({
            'name': guild.name,
            'id': guild.id,
            'icon': guild.icon.url if guild.icon else None,
            'member_count': guild.member_count,
            'channels': [{'id': c.id, 'name': c.name} for c in guild.text_channels]
        })
    
    # If user has no accessible guilds, show helpful message
    no_access = len(processed_guilds) == 0

    return await render_template(
        'dashboard.html', 
        session=session,
        guild_count=guild_count, 
        user_count=user_count, 
        ping=ping,
        guilds=processed_guilds,
        no_access=no_access
    )

@app.route('/send_message', methods=['POST'])
@login_required
async def send_message():
    bot = app.config['BOT']
    form = await request.form
    try:
        recipient_type = form.get('recipient_type', 'channel')
        recipient_id = form.get('recipient_id')
        message_content = form.get('message')
        
        print(f"[DEBUG] send_message: type={recipient_type}, id={recipient_id}, message={message_content}")
        
        if not recipient_id or not message_content:
            print("[DEBUG] send_message: Missing recipient_id or message_content")
            return "Missing recipient ID or message content", 400
            
        target_id = int(recipient_id)
        
        if recipient_type == 'channel':
            channel = bot.get_channel(target_id)
            if not channel:
                print(f"[DEBUG] send_message: Channel {target_id} not in cache, fetching...")
                try:
                    channel = await bot.fetch_channel(target_id)
                except Exception as e:
                    print(f"[DEBUG] send_message: Fetch channel failed: {e}")
                    return "Channel not found or bot lacks access.", 404
            
            await channel.send(message_content)
            print(f"[DEBUG] send_message: Successfully sent to channel {target_id}")
            
        else: # user (DM)
            user = bot.get_user(target_id)
            if not user:
                print(f"[DEBUG] send_message: User {target_id} not in cache, fetching...")
                try:
                    user = await bot.fetch_user(target_id)
                except Exception as e:
                    print(f"[DEBUG] send_message: Fetch user failed: {e}")
                    return "User not found.", 404
            
            await user.send(message_content)
            print(f"[DEBUG] send_message: Successfully sent DM to user {target_id}")
            
        return redirect(url_for('dashboard')) 
        
    except ValueError:
        return "Invalid Recipient ID", 400
    except discord.Forbidden:
        return "Bot cannot send message to this channel/user (Permissions/DMs closed).", 403
    except Exception as e:
        return f"Error sending message: {e}", 500

# Settings page
@app.route('/settings')
@app.route('/settings/<int:guild_id>')
@login_required
async def settings(guild_id=None):
    import sqlite3
    bot = app.config['BOT']
    
    # Get first guild if not specified
    if not guild_id and bot.guilds:
        guild_id = bot.guilds[0].id
    
    # Get current prefix from database
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("SELECT prefix, disabled_cogs FROM settings WHERE guild_id=?", (guild_id,))
    result = c.fetchone()
    
    if result:
        prefix, disabled_cogs_str = result
        disabled_cogs = disabled_cogs_str.split(',') if disabled_cogs_str else []
    else:
        prefix = '!'
        disabled_cogs = []
    
    # Get cogs info
    cog_descriptions = {
        'moderation': 'أوامر الإشراف (طرد، حظر، مسح)',
        'leveling': 'نظام المستويات والـ XP',
        'tickets': 'نظام التذاكر للدعم',
        'utility': 'أدوات متنوعة',
        'games': 'ألعاب ترفيهية'
    }
    
    cogs_data = []
    for cog_name in ['moderation', 'leveling', 'tickets', 'utility', 'games']:
        cogs_data.append({
            'name': cog_name,
            'description': cog_descriptions.get(cog_name, ''),
            'enabled': cog_name not in disabled_cogs
        })
    
    # Get commands grouped by cog
    command_groups = {}
    for cog_name, cog in bot.cogs.items():
        if cog_name.lower() in ['dashboard']:
            continue
        commands_list = []
        for cmd in cog.get_commands():
            commands_list.append({
                'name': cmd.name,
                'aliases': cmd.aliases
            })
        if commands_list:
            command_groups[cog_name] = commands_list
    
    # Get whitelisted users
    c.execute("SELECT user_id FROM whitelist")
    whitelist_data = c.fetchall()
    
    # Get bot status settings
    c.execute("""
        SELECT custom_status, activity_type, activity_text 
        FROM bot_customization WHERE guild_id=?
    """, (guild_id,))
    status_data = c.fetchone()
    
    if status_data:
        custom_status, activity_type, activity_text = status_data
    else:
        custom_status = 'online'
        activity_type = 'playing'
        activity_text = ''
    
    conn.close()
    
    whitelisted_users = []
    for uid in whitelist_data:
        u = bot.get_user(uid[0])
        whitelisted_users.append({'id': uid[0], 'name': u.name if u else f"User {uid[0]}"})
    
    # Pre-process guilds for the server selector
    processed_guilds = []
    for g in bot.guilds:
        processed_guilds.append({
            'name': g.name,
            'id': g.id,
            'icon': g.icon.url if g.icon else None
        })
    
    return await render_template(
        'settings.html',
        session=session,
        guild_id=guild_id,
        current_guild=bot.get_guild(guild_id),
        guilds=processed_guilds,
        prefix=prefix,
        cogs=cogs_data,
        command_groups=command_groups,
        whitelisted_users=whitelisted_users,
        custom_status=custom_status,
        activity_type=activity_type,
        activity_text=activity_text
    )

# API: Update prefix
@app.route('/api/prefix', methods=['POST'])
@login_required
async def update_prefix():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    new_prefix = form.get('prefix', '').strip()
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings (guild_id, prefix, disabled_cogs) VALUES (?, ?, COALESCE((SELECT disabled_cogs FROM settings WHERE guild_id=?), ''))", 
              (guild_id, new_prefix, guild_id))
    conn.commit()
    conn.close()
    
    # Update bot prefix cache
    bot = app.config['BOT']
    bot.prefix_cache[guild_id] = new_prefix
    
    return redirect(url_for('settings', guild_id=guild_id))

# API: Toggle cog
@app.route('/api/cogs', methods=['POST'])
@login_required
async def toggle_cog():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    cog_name = form.get('cog_name')
    action = form.get('action')  # 'enable' or 'disable'
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("SELECT disabled_cogs FROM settings WHERE guild_id=?", (guild_id,))
    result = c.fetchone()
    
    disabled_cogs = result[0].split(',') if result and result[0] else []
    disabled_cogs = [c for c in disabled_cogs if c]  # Remove empty strings
    
    if action == 'disable' and cog_name not in disabled_cogs:
        disabled_cogs.append(cog_name)
    elif action == 'enable' and cog_name in disabled_cogs:
        disabled_cogs.remove(cog_name)
    
    disabled_cogs_str = ','.join(disabled_cogs)
    c.execute("INSERT OR REPLACE INTO settings (guild_id, prefix, disabled_cogs) VALUES (?, COALESCE((SELECT prefix FROM settings WHERE guild_id=?), '!'), ?)",
              (guild_id, guild_id, disabled_cogs_str))
    conn.commit()
    conn.close()
    
    return redirect(url_for('settings', guild_id=guild_id))

# Commands page
@app.route('/commands')
@app.route('/commands/<int:guild_id>')
@login_required
async def commands_page(guild_id=None):
    import sqlite3
    bot = app.config['BOT']
    
    # Get first guild if not specified
    if not guild_id and bot.guilds:
        guild_id = bot.guilds[0].id
    
    # Get prefix
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("SELECT prefix FROM settings WHERE guild_id=?", (guild_id,))
    result = c.fetchone()
    prefix = result[0] if result else "!"
    
    # Get custom commands (the ones the user created)
    c.execute("SELECT id, command_name, response FROM custom_commands WHERE guild_id=?", (guild_id,))
    commands_data = c.fetchall()
    custom_commands_list = [{'id': cmd[0], 'name': cmd[1], 'response': cmd[2]} for cmd in commands_data]
    
    # Get official bot commands and their aliases
    c.execute("SELECT original_name, alias_name FROM command_aliases WHERE guild_id=?", (guild_id,))
    alias_data = c.fetchall()
    aliases_dict = {row[0]: row[1] for row in alias_data}
    
    official_commands_grouped = {}
    for cog_name, cog in bot.cogs.items():
        if cog_name.lower() in ['dashboard']:
            continue
        cmds = []
        for cmd in cog.get_commands():
            cmds.append({
                'name': cmd.name,
                'current_alias': aliases_dict.get(cmd.name, ''),
                'description': cmd.help or "لا يوجد وصف"
            })
        if cmds:
            official_commands_grouped[cog_name] = cmds
            
    # Pre-process guilds for the server selector
    processed_guilds = []
    for g in bot.guilds:
        processed_guilds.append({
            'name': g.name,
            'id': g.id,
            'icon': g.icon.url if g.icon else None
        })
            
    conn.close()
    
    return await render_template(
        'commands.html',
        session=session,
        guild_id=guild_id,
        current_guild=bot.get_guild(guild_id),
        guilds=processed_guilds,
        prefix=prefix,
        custom_commands=custom_commands_list,
        official_commands=official_commands_grouped
    )

# API: Update official command alias (Renaming)
@app.route('/api/commands/rename', methods=['POST'])
@login_required
async def rename_command():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    original_name = form.get('original_name')
    alias_name = form.get('alias_name', '').strip()
    
    bot = app.config['BOT']
    
    # Remove prefix if user included it (any single character or common ones)
    if alias_name and not alias_name.isalnum():
        # If it starts with a common prefix-like character, strip it
        if alias_name[0] in ['!', '?', '.', '#', '$', '/']:
            alias_name = alias_name[1:]
            
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    if not alias_name:
        # If empty, delete the alias (revert to original)
        c.execute("DELETE FROM command_aliases WHERE guild_id=? AND original_name=?", (guild_id, original_name))
        # Update cache
        if guild_id in bot.command_aliases_cache:
            # We need to find and remove the alias that points to this original_name
            keys_to_delete = [k for k, v in bot.command_aliases_cache[guild_id].items() if v == original_name]
            for k in keys_to_delete:
                del bot.command_aliases_cache[guild_id][k]
    else:
        c.execute("INSERT OR REPLACE INTO command_aliases (guild_id, original_name, alias_name) VALUES (?, ?, ?)",
                  (guild_id, original_name, alias_name))
        # Update cache
        if guild_id not in bot.command_aliases_cache:
            bot.command_aliases_cache[guild_id] = {}
            
        # Remove any OLD alias for this original command first
        keys_to_delete = [k for k, v in bot.command_aliases_cache[guild_id].items() if v == original_name]
        for k in keys_to_delete:
            del bot.command_aliases_cache[guild_id][k]
            
        bot.command_aliases_cache[guild_id][alias_name] = original_name
                  
    conn.commit()
    conn.close()
    
    return redirect(url_for('commands_page', guild_id=guild_id))

# API: Add custom command
@app.route('/api/commands/add', methods=['POST'])
@login_required
async def add_command():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    command_name = form.get('command_name', '').strip()
    response = form.get('response', '').strip()
    
    if not command_name or not response:
        return redirect(url_for('commands_page', guild_id=guild_id))
    
    # Remove prefix if user included it
    if command_name.startswith('!'):
        command_name = command_name[1:]
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("INSERT INTO custom_commands (guild_id, command_name, response, created_by) VALUES (?, ?, ?, ?)",
              (guild_id, command_name, response, session.get('user_id')))
    conn.commit()
    conn.close()
    
    return redirect(url_for('commands_page', guild_id=guild_id))

# API: Delete custom command
@app.route('/api/commands/delete', methods=['POST'])
@login_required
async def delete_command():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    command_id = int(form.get('command_id'))
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("DELETE FROM custom_commands WHERE id=? AND guild_id=?", (command_id, guild_id))
    conn.commit()
    conn.close()
    
    return redirect(url_for('commands_page', guild_id=guild_id))

# API: Update custom command
@app.route('/api/commands/update', methods=['POST'])
@login_required
async def update_command():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    command_id = int(form.get('command_id'))
    new_name = form.get('command_name', '').strip()
    new_response = form.get('response', '').strip()
    
    if not new_name or not new_response:
        return redirect(url_for('commands_page', guild_id=guild_id))
    
    if new_name.startswith('!'):
        new_name = new_name[1:]
        
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("UPDATE custom_commands SET command_name=?, response=? WHERE id=? AND guild_id=?", 
              (new_name, new_response, command_id, guild_id))
    conn.commit()
    conn.close()
    
    return redirect(url_for('commands_page', guild_id=guild_id))

# API: Whitelist Add
@app.route('/api/whitelist/add', methods=['POST'])
@owner_required
async def add_whitelist():
    import sqlite3
    form = await request.form
    user_id = form.get('user_id', '').strip()
    if not user_id.isdigit():
        return "Invalid User ID", 400
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO whitelist (user_id) VALUES (?)", (int(user_id),))
    conn.commit()
    conn.close()
    
    return redirect(url_for('settings'))

# API: Whitelist Delete
@app.route('/api/whitelist/delete', methods=['POST'])
@owner_required
async def delete_whitelist():
    import sqlite3
    form = await request.form
    user_id = int(form.get('user_id'))
    
    # Don't allow self-deletion to prevent lockout
    if user_id == int(session['user_id']):
        return "Cannot delete yourself from whitelist", 400
        
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("DELETE FROM whitelist WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()
    
    return redirect(url_for('settings'))

# API: Update user level/XP (Admin only)
@app.route('/api/levels/update', methods=['POST'])
@owner_required
async def update_levels():
    import sqlite3
    form = await request.form
    try:
        user_id = int(form.get('user_id'))
        new_level = int(form.get('level', 1))
        new_xp = int(form.get('xp', 0))
        
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        
        # Check if user exists
        c.execute("SELECT id FROM users WHERE id=?", (user_id,))
        if not c.fetchone():
            c.execute("INSERT INTO users (id, xp, level, coins) VALUES (?, ?, ?, 0)", (user_id, new_xp, new_level))
        else:
            c.execute("UPDATE users SET xp=?, level=? WHERE id=?", (new_xp, new_level, user_id))
            
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[ERR] Level update API failed: {e}")
        return f"Error: {e}", 400
        
    return redirect(url_for('admin_panel'))

# AutoMod page
@app.route('/automod')
@app.route('/automod/<int:guild_id>')
@login_required
async def automod_page(guild_id=None):
    import sqlite3
    bot = app.config['BOT']
    
    # Get first guild if not specified
    if not guild_id and bot.guilds:
        guild_id = bot.guilds[0].id
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    # Get automod settings
    c.execute("SELECT anti_links FROM automod_settings WHERE guild_id=?", (guild_id,))
    result = c.fetchone()
    anti_links_enabled = bool(result[0]) if result else False
    
    # Get blacklisted words
    c.execute("SELECT word FROM blacklisted_words WHERE guild_id=?", (guild_id,))
    words_data = c.fetchall()
    blacklisted_words = [word[0] for word in words_data]
    
    conn.close()
    
    # Pre-process guilds for the server selector
    processed_guilds = []
    for g in bot.guilds:
        processed_guilds.append({
            'name': g.name,
            'id': g.id,
            'icon': g.icon.url if g.icon else None
        })
    
    return await render_template(
        'automod.html',
        session=session,
        guild_id=guild_id,
        current_guild=bot.get_guild(guild_id),
        guilds=processed_guilds,
        anti_links_enabled=anti_links_enabled,
        blacklisted_words=blacklisted_words
    )

# API: Toggle anti-links
@app.route('/api/automod/antilinks', methods=['POST'])
@login_required
async def toggle_antilinks():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    action = form.get('action')  # 'enable' or 'disable'
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    value = 1 if action == 'enable' else 0
    c.execute("INSERT OR REPLACE INTO automod_settings (guild_id, anti_links) VALUES (?, ?)",
              (guild_id, value))
    
    conn.commit()
    conn.close()
    
    return redirect(url_for('automod_page', guild_id=guild_id))

# API: Add blacklisted word
@app.route('/api/automod/words/add', methods=['POST'])
@login_required
async def add_blacklisted_word():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    word = form.get('word', '').strip().lower()
    
    if not word:
        return "Word cannot be empty", 400
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    try:
        c.execute("INSERT INTO blacklisted_words (guild_id, word) VALUES (?, ?)",
                  (guild_id, word))
        conn.commit()
    except sqlite3.IntegrityError:
        # Word already exists
        pass
    except Exception as e:
        print(f"[ERR] Failed to add word: {e}")
    
    conn.close()
    
    return redirect(url_for('automod_page', guild_id=guild_id))

# API: Remove blacklisted word
@app.route('/api/automod/words/remove', methods=['POST'])
@login_required
async def remove_blacklisted_word():
    import sqlite3
    try:
        form = await request.form
        guild_id = int(form.get('guild_id'))
        word = form.get('word', '').strip().lower()
        
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        c.execute("DELETE FROM blacklisted_words WHERE guild_id=? AND word=?",
                  (guild_id, word))
        conn.commit()
        conn.close()
        
        return redirect(url_for('automod_page', guild_id=guild_id))
    except Exception as e:
        print(f"[ERR] Failed to remove word: {e}")
        import traceback
        traceback.print_exc()
        return f"Error: {e}", 500

# Premium page
@app.route('/premium')
@app.route('/premium/<int:guild_id>')
@login_required
async def premium_page(guild_id=None):
    import sqlite3
    from datetime import datetime
    bot = app.config['BOT']
    
    # Get first guild if not specified
    if not guild_id and bot.guilds:
        guild_id = bot.guilds[0].id
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    # Check premium status
    c.execute("""
        SELECT subscription_type, start_date, end_date, status 
        FROM premium_subscriptions 
        WHERE guild_id=? AND status='active'
    """, (guild_id,))
    premium_data = c.fetchone()
    
    is_premium = premium_data is not None
    start_date = None
    end_date = None
    days_remaining = 0
    
    if is_premium:
        start_date = premium_data[1]
        end_date = premium_data[2]
        
        # Calculate days remaining
        try:
            end_dt = datetime.fromisoformat(end_date)
            now = datetime.now()
            days_remaining = (end_dt - now).days
        except:
            days_remaining = 0
    
    conn.close()
    
    # Pre-process guilds for the server selector
    processed_guilds = []
    for g in bot.guilds:
        processed_guilds.append({
            'name': g.name,
            'id': g.id,
            'icon': g.icon.url if g.icon else None
        })
    
    return await render_template(
        'premium.html',
        session=session,
        guild_id=guild_id,
        current_guild=bot.get_guild(guild_id),
        guilds=processed_guilds,
        is_premium=is_premium,
        start_date=start_date,
        end_date=end_date,
        days_remaining=days_remaining
    )

async def setup(bot):
    await bot.add_cog(Dashboard(bot))


# Premium Customization Routes - Add these before setup()

# Premium customize page
@app.route('/premium/customize')
@app.route('/premium/customize/<int:guild_id>')
@login_required
async def premium_customize(guild_id=None):
    import sqlite3
    bot = app.config['BOT']
    
    if not guild_id and bot.guilds:
        guild_id = bot.guilds[0].id
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    # Check premium status
    c.execute("SELECT status FROM premium_subscriptions WHERE guild_id=? AND status='active'", (guild_id,))
    is_premium = c.fetchone() is not None
    
    # Get customization settings
    c.execute("""
        SELECT custom_name, custom_prefix
        FROM bot_customization WHERE guild_id=?
    """, (guild_id,))
    custom_data = c.fetchone()
    
    custom_name = custom_data[0] if custom_data else None
    custom_prefix = custom_data[1] if custom_data else '!'
    
    conn.close()
    
    # Pre-process guilds
    processed_guilds = []
    for g in bot.guilds:
        processed_guilds.append({
            'name': g.name,
            'id': g.id,
            'icon': g.icon.url if g.icon else None
        })
    
    return await render_template(
        'premium_customize.html',
        session=session,
        guild_id=guild_id,
        current_guild=bot.get_guild(guild_id),
        guilds=processed_guilds,
        is_premium=is_premium,
        custom_name=custom_name,
        custom_prefix=custom_prefix
    )

# API: Update bot profile (name & avatar)
@app.route('/api/premium/bot/profile', methods=['POST'])
@login_required
async def update_bot_profile():
    import sqlite3
    import discord
    
    form = await request.form
    guild_id = int(form.get('guild_id'))
    custom_name = form.get('custom_name', '').strip()
    
    bot = app.config['BOT']
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    # Save to database
    c.execute("""
        INSERT OR REPLACE INTO bot_customization (guild_id, custom_name)
        VALUES (?, ?)
    """, (guild_id, custom_name if custom_name else None))
    
    conn.commit()
    conn.close()
    
    # Apply changes to bot nickname in this specific server
    try:
        guild = bot.get_guild(guild_id)
        if guild:
            # Set nickname in this server only (None = reset to default)
            await guild.me.edit(nick=custom_name if custom_name else None)
            print(f"[OK] Updated bot nickname in guild {guild_id} to: {custom_name or 'default'}")
    except Exception as e:
        print(f"[ERR] Failed to update bot nickname: {e}")
    
    return redirect(url_for('premium_customize', guild_id=guild_id))

# Note: Bot status/activity removed - Discord API doesn't support per-server customization

# API: Update custom prefix
@app.route('/api/premium/bot/prefix', methods=['POST'])
@login_required
async def update_bot_prefix():
    import sqlite3
    
    form = await request.form
    guild_id = int(form.get('guild_id'))
    custom_prefix = form.get('custom_prefix', '!').strip()[:5]
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    c.execute("""
        INSERT OR REPLACE INTO bot_customization (guild_id, custom_prefix)
        VALUES (?, ?)
    """, (guild_id, custom_prefix))
    
    conn.commit()
    conn.close()
    
    return redirect(url_for('premium_customize', guild_id=guild_id))

# API: Update bot status (for all users)
@app.route('/api/bot/status', methods=['POST'])
@login_required
async def update_bot_status():
    import sqlite3
    import discord
    
    form = await request.form
    guild_id = int(form.get('guild_id'))
    custom_status = form.get('custom_status', 'online')
    activity_type = form.get('activity_type', 'playing')
    activity_text = form.get('activity_text', '').strip()
    
    bot = app.config['BOT']
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    # Save to database - preserve existing custom_name and custom_prefix
    c.execute("""
        INSERT INTO bot_customization (guild_id, custom_status, activity_type, activity_text)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(guild_id) DO UPDATE SET
            custom_status = excluded.custom_status,
            activity_type = excluded.activity_type,
            activity_text = excluded.activity_text
    """, (guild_id, custom_status, activity_type, activity_text if activity_text else None))
    
    conn.commit()
    conn.close()
    
    # Apply changes to bot
    try:
        status_map = {
            'online': discord.Status.online,
            'idle': discord.Status.idle,
            'dnd': discord.Status.dnd,
            'invisible': discord.Status.invisible
        }
        
        activity_map = {
            'playing': discord.ActivityType.playing,
            'watching': discord.ActivityType.watching,
            'listening': discord.ActivityType.listening,
            'streaming': discord.ActivityType.streaming
        }
        
        status = status_map.get(custom_status, discord.Status.online)
        act_type = activity_map.get(activity_type, discord.ActivityType.playing)
        
        if activity_text:
            activity = discord.Activity(type=act_type, name=activity_text)
            await bot.change_presence(status=status, activity=activity)
        else:
            await bot.change_presence(status=status)
            
        print(f"[INFO] Bot status updated: {custom_status} | {activity_type}: {activity_text}")
    except Exception as e:
        print(f"[ERR] Failed to update bot status: {e}")
    
    return redirect(url_for('settings', guild_id=guild_id))


# API: Reset customization
@app.route('/api/premium/bot/reset', methods=['POST'])
@login_required
async def reset_bot_customization():
    import sqlite3
    
    form = await request.form
    guild_id = int(form.get('guild_id'))
    
    bot = app.config['BOT']
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    c.execute("DELETE FROM bot_customization WHERE guild_id=?", (guild_id,))
    
    conn.commit()
    conn.close()
    
    # Reset bot nickname in this server
    try:
        guild = bot.get_guild(guild_id)
        if guild:
            await guild.me.edit(nick=None)
            print(f"[OK] Reset bot nickname in guild {guild_id}")
    except Exception as e:
        print(f"[ERR] Failed to reset bot nickname: {e}")
    
    return redirect(url_for('premium_customize', guild_id=guild_id))
# Commands Management Routes

# Commands page
@app.route('/premium/commands')
@app.route('/premium/commands/<int:guild_id>')
@login_required
async def premium_commands(guild_id=None):
    import sqlite3
    bot = app.config['BOT']
    
    if not guild_id and bot.guilds:
        guild_id = bot.guilds[0].id
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    # Check premium
    c.execute("SELECT status FROM premium_subscriptions WHERE guild_id=? AND status='active'", (guild_id,))
    is_premium = c.fetchone() is not None
    
    # Get commands
    c.execute("SELECT command_name, response FROM custom_commands WHERE guild_id=?", (guild_id,))
    commands = [{'command_name': row[0], 'response': row[1]} for row in c.fetchall()]
    
    conn.close()
    
    processed_guilds = []
    for g in bot.guilds:
        processed_guilds.append({
            'name': g.name,
            'id': g.id,
            'icon': g.icon.url if g.icon else None
        })
    
    return await render_template(
        'premium_commands.html',
        session=session,
        guild_id=guild_id,
        guilds=processed_guilds,
        is_premium=is_premium,
        commands=commands
    )

# API: Add command
@app.route('/api/premium/commands/add', methods=['POST'])
@login_required
async def add_premium_command():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    command_name = form.get('command_name', '').strip().lower()
    command_response = form.get('command_response', '').strip()
    
    if not command_name or not command_response:
        return "Invalid input", 400
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    try:
        c.execute("INSERT INTO custom_commands (guild_id, command_name, response) VALUES (?, ?, ?)",
                  (guild_id, command_name, command_response))
        conn.commit()
    except:
        pass
    
    conn.close()
    return redirect(url_for('premium_commands', guild_id=guild_id))

# API: Edit command
@app.route('/api/premium/commands/edit', methods=['POST'])
@login_required
async def edit_premium_command():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    old_name = form.get('old_name', '').strip().lower()
    command_name = form.get('command_name', '').strip().lower()
    command_response = form.get('command_response', '').strip()
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    c.execute("UPDATE custom_commands SET command_name=?, response=? WHERE guild_id=? AND command_name=?",
              (command_name, command_response, guild_id, old_name))
    conn.commit()
    conn.close()
    
    return redirect(url_for('premium_commands', guild_id=guild_id))

# API: Delete command
@app.route('/api/premium/commands/delete', methods=['POST'])
@login_required
async def delete_premium_command():
    import sqlite3
    form = await request.form
    guild_id = int(form.get('guild_id'))
    command_name = form.get('command_name', '').strip().lower()
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    c.execute("DELETE FROM custom_commands WHERE guild_id=? AND command_name=?",
              (guild_id, command_name))
    conn.commit()
    conn.close()
    
    return redirect(url_for('premium_commands', guild_id=guild_id))
