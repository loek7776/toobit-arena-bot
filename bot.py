import telebot
import requests
import json
import os
import random
import time
import threading
import schedule
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta
from telebot.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)
import os
from dotenv import load_dotenv
load_dotenv()
# ============ تنظیمات ============

API_TOKEN = os.getenv('API_TOKEN')
TOOBIT_REFERRAL_LINK = os.getenv('TOOBIT_REFERRAL_LINK')
TOOBIT_EARN_LINK = os.getenv('TOOBIT_EARN_LINK')
TOOBIT_COPY_TRADE_LINK = os.getenv('TOOBIT_COPY_TRADE_LINK')
CHANNEL_ID = os.getenv('CHANNEL_ID')
INITIAL_BALANCE = 10000
DB_FILE = 'toobit_arena_db.json'

bot = telebot.TeleBot(API_TOKEN)

# ============ کش قیمت‌ها (حل مشکل API) ============
price_cache = {}  # ذخیره قیمت‌ها
CACHE_DURATION = 60  # قیمت‌ها برای ۶۰ ثانیه معتبرند

def get_real_price(coin_id):
    now = time.time()
    if coin_id in price_cache:
        cached = price_cache[coin_id]
        if len(cached) == 3:
            cached_price, cached_time, cached_change = cached
        else:
            cached_price, cached_time = cached
            cached_change = 0
        if now - cached_time < CACHE_DURATION:
            return cached_price, cached_change if cached_change is not None else 0
    try:
        url = f'https://api.coingecko.com/api/v3/simple/price?ids={coin_id}&vs_currencies=usd&include_24hr_change=true'
        response = requests.get(url, timeout=10)
        data = response.json()
        price = data.get(coin_id, {}).get('usd', 0)
        change = data.get(coin_id, {}).get('usd_24h_change', 0)
        # ⚠️ این خط مهم‌ترین تغییر است:
        if change is None:
            change = 0
        if price > 0:
            price_cache[coin_id] = (price, now, change)
        return price, change
                if price > 0:
            price_cache[coin_id] = (price, now, change)
            return price, change
        else:
            # 🛡️ اگر قیمت 0 بود، از کش قبلی استفاده کن
            if coin_id in price_cache:
                old = price_cache[coin_id]
                return old[0], (old[2] if len(old) > 2 and old[2] is not None else 0)
            return 0, 0
    except Exception as e:
        print(f"خطا در دریافت قیمت {coin_id}: {e}")
        if coin_id in price_cache:
            old = price_cache[coin_id]
            return old[0], (old[2] if len(old) > 2 and old[2] is not None else 0)
        return 0, 0
COIN_MAP = {
    'BTC': 'bitcoin',
    'ETH': 'ethereum',
    'BNB': 'binancecoin',
    'SOL': 'solana',
    'XRP': 'ripple',
    'DOGE': 'dogecoin',
    'ADA': 'cardano',
    'AVAX': 'avalanche-2',
    'DOT': 'polkadot',
    'MATIC': 'matic-network'
}

# ============ دیتابیس ============
def load_db():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_db(db):
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

db = load_db()
# دیتابیس چالش روزانه
challenge_db = {
    'current_poll_id': None,
    'voters': [],
    'correct_option': None,
    'winners': []
}

def get_user(user_id):
    uid = str(user_id)
    if uid not in db:
        db[uid] = {
            'balance': INITIAL_BALANCE,
            'portfolio': {},
            'portfolio_cost': {},
            'trades': 0,
            'wins': 0,
            'losses': 0,
            'consecutive_losses': 0,
            'phoenix_triggered': False,
            'earn_triggered': False,
            'join_date': datetime.now().isoformat(),
            'last_challenge': None,
            'username': '',
            'reset_dates': []  # این خط جدید اضافه شد
        }
        save_db(db)
    return db[uid]
    return db[uid]

def calculate_portfolio_value(user):
    total = user['balance']
    for coin, amount in user['portfolio'].items():
        price, change = get_real_price(COIN_MAP.get(coin, ''))
        total += amount * price
    return total

def create_main_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        KeyboardButton("💰 موجودی"),
        KeyboardButton("📊 قیمت‌ها"),
        KeyboardButton("🛒 خرید"),
        KeyboardButton("💸 فروش"),
        KeyboardButton("💼 دارایی ها"),
        KeyboardButton("🏆 لیدربورد"),
        KeyboardButton("🎓 آموزش")
    )
    return markup

# ============ دستورات اصلی ============
@bot.message_handler(commands=['start', 'help'])
def start(message):
    user = get_user(message.from_user.id)
    user['username'] = message.from_user.first_name or 'تریدر'
    save_db(db)
    
    text = f"""
🎮 به Toobit Arena خوش آمدید!
 شبیه ساز ترید با پول مجازی
سلام {user['username']} عزیز! 👋

💵 ۱۰,۰۰۰ دلار مجازی داری
📈 قیمت‌ها واقعی هستن
🏆 با بقیه رقابت کن

*از منوی پایین استفاده کن:*
"""
    bot.send_message(message.chat.id, text, parse_mode='Markdown', reply_markup=create_main_keyboard())

@bot.message_handler(func=lambda m: m.text == "💰 موجودی")
def show_balance(message):
    user = get_user(message.from_user.id)
    total = calculate_portfolio_value(user)
    profit = total - INITIAL_BALANCE
    profit_pct = (profit / INITIAL_BALANCE) * 100
    
    emoji = "📈" if profit >= 0 else "📉"
    
    # ساخت لیست دارایی‌ها
    portfolio_text = ""
    if user['portfolio']:
        portfolio_text = "\n📦 دارایی‌های من:\n"
        for coin, amount in user['portfolio'].items():
            if amount > 0:
                price, change = get_real_price(COIN_MAP.get(coin, ''))
                value = amount * price
                cost = user['portfolio_cost'].get(coin, 0)
                pnl = value - cost
                pnl_emoji = "🟢" if pnl >= 0 else "🔴"
                portfolio_text += f"  {pnl_emoji} {coin}: {amount:.6f} = {value:.2f}$ ({pnl:+.2f}$)\n"
    else:
        portfolio_text = "\n💼 کیف شما خالیه!"
    
    text = f"""
💼 گزارش حساب شما

💵 موجودی نقد: {user['balance']:.2f}$
{emoji} ارزش کل سبد: {total:.2f}$
{'📈' if profit >= 0 else '📉'} سود/زیان: {profit:+.2f}$ ({profit_pct:+.2f}%)

📊 تعداد تریدها: {user['trades']}
🏆 سودها: {user['wins']} | ❌ ضررها: {user['losses']}
{portfolio_text}
"""
    
    # بررسی راهکار ققنوس
    if total < (INITIAL_BALANCE * 0.2) and not user['phoenix_triggered']:
        user['phoenix_triggered'] = True
        save_db(db)
        text += f"""
🔥 سیستم نجات ققنوس فعال شد!

📉 موجودی شما به {total:.2f}$ رسیده.

💡 شما با پول مجازی ضرر کردید تا پول واقعی‌تان را نجات دهید!

🎁 هدیه بازگشت:
"""
        markup = InlineKeyboardMarkup(row_width=1)
        markup.add(
            InlineKeyboardButton("🚀 کپی‌تریدینگ در Toobit", url=TOOBIT_COPY_TRADE_LINK),
            InlineKeyboardButton("🎁 ثبت‌نام با 400 دلار بونوس", url=TOOBIT_REFERRAL_LINK),
            InlineKeyboardButton("🔄 شروع مجدد", callback_data='reset_account')
        )
        bot.send_message(message.chat.id, text, parse_mode='Markdown', reply_markup=markup)
    elif profit > 1000:
        text += "\n🎉 تبریک! آماده ترید واقعی هستی!"
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🎁 ثبت‌نام در Toobit", url=TOOBIT_REFERRAL_LINK))
        bot.send_message(message.chat.id, text, parse_mode='Markdown', reply_markup=markup)
    else:
        bot.send_message(message.chat.id, text, parse_mode='Markdown')

@bot.message_handler(func=lambda m: m.text == "📊 قیمت‌ها")
def show_prices(message):
    text = "📊 قیمت‌های لحظه‌ای (واقعی)\n\n"
    for symbol, coin_id in list(COIN_MAP.items())[:7]:
        price, change = get_real_price(coin_id)
        if price > 0:
            text += f"{symbol}: {price:,.2f}$\n"
    text += "\n💡 *برای خرید: دکمه 🛒 رو بزن*"
    bot.send_message(message.chat.id, text, parse_mode='Markdown')

@bot.message_handler(func=lambda m: m.text == "🛒 خرید")
def buy_menu(message):
    markup = InlineKeyboardMarkup(row_width=2)
    buttons = [InlineKeyboardButton(s, callback_data=f'buy_{s}') for s in list(COIN_MAP.keys())[:8]]
    markup.add(*buttons)
    bot.send_message(message.chat.id, "🛒 چه ارزی می‌خوای بخری؟", reply_markup=markup, parse_mode='Markdown')

@bot.message_handler(func=lambda m: m.text == "💸 فروش")
def sell_menu(message):
    user = get_user(message.from_user.id)
    if not user['portfolio']:
        bot.send_message(message.chat.id, "❌ کیف شما خالیه!")
        return
    markup = InlineKeyboardMarkup(row_width=2)
    buttons = [InlineKeyboardButton(f"{s} ({a:.4f})", callback_data=f'sell_{s}') 
               for s, a in user['portfolio'].items() if a > 0]
    markup.add(*buttons)
    bot.send_message(message.chat.id, "💸 چه ارزی می‌خوای بفروشی؟", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "💼 دارایی ها")
def show_portfolio(message):
    user = get_user(message.from_user.id)
    if not user['portfolio']:
        bot.send_message(message.chat.id, "💼 کیف شما خالیه!")
        return
    
    text = "💼 دارایی ها\n\n"
    total_value = 0
    for coin, amount in user['portfolio'].items():
        if amount > 0:
            price, change = get_real_price(COIN_MAP.get(coin, ''))
            value = amount * price
            total_value += value
            cost = user['portfolio_cost'].get(coin, 0)
            pnl = value - cost
            pnl_emoji = "🟢" if pnl >= 0 else "🔴"
            text += f"{pnl_emoji} {coin}: {amount:.6f} = {value:.2f}$ ({pnl:+.2f}$)\n"
    
    text += f"\n💰 ارزش کل: {total_value:.2f}$"
    bot.send_message(message.chat.id, text, parse_mode='Markdown')

@bot.message_handler(func=lambda m: m.text == "🏆 لیدربورد")
def leaderboard(message):
    rankings = []
    for uid, user in db.items():
        total = calculate_portfolio_value(user)
        profit = total - INITIAL_BALANCE
        rankings.append({'username': user.get('username', 'ناشناس'), 'profit': profit})
    
    rankings.sort(key=lambda x: x['profit'], reverse=True)
    
    text = "🏆 لیدربورد Toobit Arena\n\n"
    medals = ['🥇', '🥈', '🥉']
    for i, rank in enumerate(rankings[:10]):
        medal = medals[i] if i < 3 else f"{i+1}."
        text += f"{medal} {rank['username']}: {rank['profit']:+.2f}$\n"
    
    user = get_user(message.from_user.id)
    user_total = calculate_portfolio_value(user)
    user_profit = user_total - INITIAL_BALANCE
    user_rank = next((i+1 for i, r in enumerate(rankings) if r['username'] == user['username']), 0)
    
    text += f"\n📍 جایگاه شما: #{user_rank} با {user_profit:+.2f}$ سود"
    bot.send_message(message.chat.id, text, parse_mode='Markdown')

@bot.message_handler(func=lambda m: m.text == "🎯 چالش روزانه")
def daily_challenge(message):
    user = get_user(message.from_user.id)
    today = datetime.now().date().isoformat()
    
    if user['last_challenge'] == today:
        bot.send_message(message.chat.id, "⏰ امروز شرکت کردی! فردا برگرد.")
        return
    
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📈 بالا میره", callback_data='challenge_up'),
        InlineKeyboardButton("📉 پایین میاد", callback_data='challenge_down')
    )
    
    text = """
🎯 چالش روزانه

حدس بزن قیمت بیت‌کوین تا فردا چه تغییری می‌کنه؟
✅ درست: ۵۰۰$ جایزه
"""
    bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode='Markdown')

@bot.message_handler(func=lambda m: m.text == "🎓 آموزش")
def tutorial(message):
    text = """
🎓 آموزش ترید در Toobit Arena

۱. خرید ارز: دکمه 🛒 → انتخاب ارز → وارد کردن مبلغ
۲. فروش ارز: دکمه 💸 → انتخاب ارز از سبد → وارد کردن مقدار
۳. قیمت‌ها: همه قیمت‌ها واقعی هستن
۴. سود: وقتی قیمت ارز بالا بره، سبدت ارزشمندتر میشه

💡 نکته مهم: این شبیه‌ساز با پول مجازی هست.
وقتی آماده شدی، می‌تونی در صرافی واقعی Toobit ترید کنی!

🚀 آماده‌ای برای ترید واقعی؟
"""
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("🎁 ثبت‌نام در Toobit", url=TOOBIT_REFERRAL_LINK))
    bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode='Markdown')

# ============ Callback Handlers ============
@bot.callback_query_handler(func=lambda call: call.data.startswith('buy_'))
def handle_buy_selection(call):
    symbol = call.data.split('_')[1]
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    msg = bot.send_message(call.message.chat.id, f"💵 چقدر {symbol} می‌خوای بخری؟ (به دلار)\n*مثال: 100*", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_buy, symbol)
    bot.answer_callback_query(call.id)

def process_buy(message, symbol): 
    try:
        amount = float(message.text)
        if amount <= 0:
            bot.send_message(message.chat.id, "❌ مبلغ باید مثبت باشه!")
            return
        
        user = get_user(message.from_user.id)
        if user['balance'] < amount:
            bot.send_message(message.chat.id, f"❌ موجودی کافی نداری! {user['balance']:.2f}$")
            return

        price, change = get_real_price(COIN_MAP.get(symbol, ''))
        if price == 0:
            bot.send_message(message.chat.id, "❌ خطا در دریافت قیمت! دوباره تلاش کن.")
            return
        
        coins_bought = amount / price
        user['balance'] -= amount
        user['portfolio'][symbol] = user['portfolio'].get(symbol, 0) + coins_bought
        user['portfolio_cost'][symbol] = user['portfolio_cost'].get(symbol, 0) + amount
        user['trades'] += 1
        save_db(db)
        
        text = f"""
✅ خرید موفق!

🛒 {coins_bought:.6f} {symbol}
💵 مبلغ: {amount:.2f}$
💰 قیمت: {price:,.2f}$
💳 باقی‌مانده: {user['balance']:.2f}$
"""
        bot.send_message(message.chat.id, text, parse_mode='Markdown')
    except ValueError:
        bot.send_message(message.chat.id, "❌ عدد معتبر وارد کن!")

@bot.callback_query_handler(func=lambda call: call.data.startswith('sell_'))
def handle_sell_selection(call):
    symbol = call.data.split('_')[1]
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    msg = bot.send_message(call.message.chat.id, f"💸 چقدر {symbol} می‌خوای بفروشی؟ (به دلار)", parse_mode='Markdown')
    bot.register_next_step_handler(msg, process_sell, symbol)
    bot.answer_callback_query(call.id)

def process_sell(message, symbol):
    try:
        amount = float(message.text)
        if amount <= 0:
            bot.send_message(message.chat.id, "❌ مبلغ باید مثبت باشه!")
            return
        
        user = get_user(message.from_user.id)
        price, change = get_real_price(COIN_MAP.get(symbol, ''))
        if price == 0:
            bot.send_message(message.chat.id, "❌ خطا در دریافت قیمت!")
            return
        
        coins_to_sell = amount / price
        if user['portfolio'].get(symbol, 0) < coins_to_sell:
            bot.send_message(message.chat.id, f"❌ {symbol} کافی نداری!")
            return
        
        cost_per_coin = user['portfolio_cost'].get(symbol, 0) / user['portfolio'][symbol]
        cost_of_sold = cost_per_coin * coins_to_sell
        profit_loss = amount - cost_of_sold
        
        user['balance'] += amount
        user['portfolio'][symbol] -= coins_to_sell
        user['portfolio_cost'][symbol] -= cost_of_sold
        user['trades'] += 1
        
        if profit_loss >= 0:
            user['wins'] += 1
            user['consecutive_losses'] = 0
        else:
            user['losses'] += 1
            user['consecutive_losses'] += 1
        
        save_db(db)
        
        pnl_emoji = "📈" if profit_loss >= 0 else "📉"
        text = f"""
✅ فروش موفق!

💸 {coins_to_sell:.6f} {symbol}
💵 دریافتی: {amount:.2f}$
{pnl_emoji} سود/زیان: {profit_loss:+.2f}$
💳 موجودی: {user['balance']:.2f}$
"""
        bot.send_message(message.chat.id, text, parse_mode='Markdown')
        
        # بررسی راهکار Earn
        if user['consecutive_losses'] >= 3 and not user['earn_triggered']:
            user['earn_triggered'] = True
            save_db(db)
            text2 = f"""
⚠️ هشدار هوشمند

{user['consecutive_losses']} ترید زیان‌ده متوالی!

💡 راز حرفه‌ای‌ها:
به جای ترید، از Toobit Earn سود ثابت بگیر!
"""
            markup = InlineKeyboardMarkup(row_width=1)
            markup.add(
                InlineKeyboardButton("💎 Toobit Earn", url=TOOBIT_EARN_LINK),
                InlineKeyboardButton("🔄 ادامه ترید", callback_data='continue_trading')
            )
            bot.send_message(message.chat.id, text2, reply_markup=markup, parse_mode='Markdown')
    except ValueError:
        bot.send_message(message.chat.id, "❌ عدد معتبر وارد کن!")

@bot.callback_query_handler(func=lambda call: call.data.startswith('challenge_'))
def handle_challenge(call):
    user = get_user(call.from_user.id)
    today = datetime.now().date().isoformat()
    
    if user['last_challenge'] == today:
        bot.answer_callback_query(call.id, "⏰ امروز شرکت کردی!")
        return
    
    current_price, _ = get_real_price('bitcoin')
    change = random.uniform(-0.05, 0.05)
    actual_direction = 'up' if change > 0 else 'down'
    user_choice = call.data.split('_')[1]
    
    if user_choice == actual_direction:
        user['balance'] += 500
        user['wins'] += 1
        result = "✅ آفرین! درست حدس زدی!\n💰 ۵۰۰$ جایزه!"
    else:
        result = "❌ اشتباه بود! فردا دوباره تلاش کن."
    
    user['last_challenge'] = today
    save_db(db)
    
    text = f"{result}\n\n💳 موجودی: {user['balance']:.2f}$"
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode='Markdown')
 
@bot.message_handler(commands=['reset'])
def cmd_reset(message):
    user = get_user(message.from_user.id)
    
    # گرفتن تاریخ امروز
    today = datetime.now().date()
    
    # بررسی تاریخ‌های ریست قبلی در ۳۰ روز گذشته
    recent_resets = []
    for date_str in user.get('reset_dates', []):
        reset_date = datetime.fromisoformat(date_str).date()
        if (today - reset_date).days <= 30:
            recent_resets.append(date_str)
            
    # اگر ۲ بار یا بیشتر ریست کرده بود
    if len(recent_resets) >= 2:
        oldest_date = datetime.fromisoformat(min(recent_resets)).date()
        days_left = 30 - (today - oldest_date).days
        
        text = f"⚠️ **محدودیت ریست ماهانه!**\n\n"
        text += f"📊 شما در ۳۰ روز گذشته ۲ بار حساب خود را ریست کرده‌اید.\n\n"
        text += f"📅 برای ریست بعدی باید **{days_left} روز** دیگر صبر کنید.\n\n"
        text += "💡 با سرمایه فعلی خود هوشمندانه ترید کنید!"
        
        bot.send_message(message.chat.id, text, parse_mode='Markdown')
        return

    # اگر محدودیت رد نشده بود، ریست انجام میشه
    user['balance'] = INITIAL_BALANCE
    user['portfolio'] = {}
    user['portfolio_cost'] = {}
    user['trades'] = 0
    user['wins'] = 0
    user['losses'] = 0
    user['consecutive_losses'] = 0
    user['phoenix_triggered'] = False
    user['earn_triggered'] = False
    
    # ذخیره تاریخ امروز
    if 'reset_dates' not in user:
        user['reset_dates'] = []
    user['reset_dates'].append(datetime.now().isoformat())
    
    save_db(db)
    
    remaining = 2 - len(recent_resets) - 1
    
    text = f"🔄 **حساب شما با موفقیت ریست شد!**\n\n"
    text += f"💵 ۱۰,۰۰۰$ جدید به حساب شما واریز شد.\n"
    text += f"📊 تعداد ریست‌های باقی‌مانده این ماه: **{remaining} بار**\n\n"
    text += "💪 این بار عاقلانه‌تر ترید کن!"
    
    bot.send_message(message.chat.id, text, parse_mode='Markdown', reply_markup=create_main_keyboard())

@bot.callback_query_handler(func=lambda call: call.data == 'continue_trading')
def continue_trading(call):
    user = get_user(call.from_user.id)
    user['earn_triggered'] = False
    save_db(db)
    bot.answer_callback_query(call.id, "✅ ادامه می‌دیم!")
    bot.send_message(call.message.chat.id, "👍 باشه! به ترید ادامه بده.")

# ============ اجرا ============
# ============================================================
# 🎯 قابلیت‌های کانال (۷ قابلیت جدید)
# ============================================================

# ---------- قابلیت ۱: ارسال خودکار قیمت‌های لحظه‌ای ----------

def send_hourly_prices():
    """هر ۱ ساعت قیمت‌ها را در کانال ارسال می‌کند"""
    try:
        text = "📊 **گزارش ساعتی Toobit Arena**\n\n"
        for symbol, coin_id in COIN_MAP.items():
            price, change = get_real_price(coin_id)
            if price > 0:
                emoji = "🟢" if change >= 0 else "🔴"
                text += f"{emoji} `{symbol}`: `{price:,.2f}$` ({change:+.2f}%)\n"
        
        # تبدیل به ساعت ایران (UTC+3:30)
        tehran_time = datetime.utcnow() + timedelta(hours=3, minutes=30)
        text += f"\n🕐 ساعت: {tehran_time.strftime('%H:%M')} | 📅 تاریخ: {tehran_time.strftime('%Y/%m/%d')} (به وقت ایران)"
        text += "\n\n🎮 برای ترید مجازی: @ToobitArenaBot"
        
        bot.send_message(CHANNEL_ID, text, parse_mode='Markdown')
        print(f"[{tehran_time.strftime('%H:%M')}] قیمت‌های ساعتی ارسال شد")
    except Exception as e:
        print(f"خطا در ارسال قیمت ساعتی: {e}")

# ---------- قابلیت ۲: خوش‌آمدگویی به اعضای جدید ----------
@bot.message_handler(content_types=['new_chat_members'])
def welcome_new_member(message):
    """خوش‌آمدگویی به اعضای جدید کانال"""
    for member in message.new_chat_members:
        if member.username:
            text = f"""
🎉 به خانواده Toobit Arena خوش آمدی {member.first_name}!

🎁 هدیه ویژه برای تو:
💵 ۱۰,۰۰۰ دلار مجازی برای شروع ترید بدون ریسک
📈 قیمت‌های واقعی بازار
🏆 رقابت با سایر تریدرها

🤖 همین حالا شروع کن: @ToobitArenaBot

⚠️ این ربات آموزشی است و توصیه مالی نیست.
"""
            try:
                bot.send_message(message.chat.id, text, parse_mode='Markdown')
            except:
                pass

# ---------- قابلیت ۳: ارسال هشدارهای مهم ----------
def check_price_alerts():
    """بررسی تغییرات شدید قیمت و ارسال هشدار"""
    try:
        btc_price, btc_change = get_real_price('bitcoin')
        if btc_change < -5:
            alert_text = f"""
🚨 هشدار فوری!

بیت‌کوین در ۲۴ ساعت گذشته {btc_change:.1f}% ریخت!
💰 قیمت فعلی: {btc_price:,.2f}$

💡 توصیه Toobit Arena:
در شرایط ریزش شدید، هیجانی عمل نکن!

🎮 ورود به آرنا: @ToobitArenaBot
"""
            bot.send_message(CHANNEL_ID, alert_text, parse_mode='Markdown')
            print("هشدار ریزش ارسال شد")
        
        elif btc_change > 10:
            alert_text = f"""
🚀 پامپ قوی!

بیت‌کوین در ۲۴ ساعت گذشته +{btc_change:.1f}% رشد کرد!
💰 قیمت فعلی: {btc_price:,.2f}$

⚠️ هشدار: در اوج پامپ، مراقب اصلاح قیمت باش!

🎮 تمرین در آرنا: @ToobitArenaBot
"""
            bot.send_message(CHANNEL_ID, alert_text, parse_mode='Markdown')
            print("هشدار پامپ ارسال شد")
    except Exception as e:
        print(f"خطا در بررسی هشدار: {e}")

# ---------- قابلیت ۴: چالش روزانه کانال ----------

def send_daily_channel_challenge():
    """ارسال چالش روزانه در کانال با Poll"""
    try:
        btc_price, _ = get_real_price('bitcoin')
        
        # ریست کردن دیتابیس چالش
        challenge_db['current_poll_id'] = None
        challenge_db['voters'] = []
        challenge_db['correct_option'] = None
        challenge_db['winners'] = []
        
        caption = f"""
🎯 **چالش روزانه کانال**

💰 قیمت فعلی BTC: `{btc_price:,.2f}$`

❓ **سوال امروز:**
به نظرت بیت‌کوین تا ۲۴ ساعت آینده چه تغییری می‌کنه؟

🎁 **جایزه:** ۱۰۰۰$ مجازی برای ۳ نفر اول که درست حدس بزنند!

👇 **همین حالا در نظرسنجی زیر شرکت کن:**
"""
        
        bot.send_message(CHANNEL_ID, caption, parse_mode='Markdown')
        
        # ارسال Poll
        poll = bot.send_poll(
            chat_id=CHANNEL_ID,
            question="📈 یا 📉؟ بیت‌کوین تا فردا:",
            options=["📈 بالا می‌رود", "📉 پایین می‌آید"],
            is_anonymous=False,
            allows_multiple_answers=False,
            open_period=86400,
        )
        
        # ذخیره ID نظرسنجی
        challenge_db['current_poll_id'] = poll.id
        print(f"چالش روزانه ارسال شد (Poll ID: {poll.id})")
        
    except Exception as e:
        print(f"خطا در ارسال چالش: {e}")
# ---------- قابلیت ۵: گزارش هفتگی ----------
def send_weekly_report():
    """ارسال گزارش هفتگی کانال"""
    try:
        total_users = len(db)
        total_trades = sum(u.get('trades', 0) for u in db.values())
        
        # پیدا کردن برترین تریدر
        top_trader = max(db.items(), key=lambda x: calculate_portfolio_value(x[1]) - INITIAL_BALANCE)
        top_username = top_trader[1].get('username', 'ناشناس')
        top_profit = calculate_portfolio_value(top_trader[1]) - INITIAL_BALANCE
        
        text = f"""
📊 گزارش هفتگی Toobit Arena

👥 کل کاربران ربات: {total_users} نفر
💼 کل تریدهای انجام شده: {total_trades} ترید

🏆 برترین تریدر هفته:
👤 {top_username}
💰 سود: {top_profit:+,.2f}$

🎉 تبریک به همه کاربران فعال!

🎮 هنوز عضو نشدی؟ بیا: @ToobitArenaBot
"""
        bot.send_message(CHANNEL_ID, text, parse_mode='Markdown')
        print("گزارش هفتگی ارسال شد")
    except Exception as e:
        print(f"خطا در گزارش هفتگی: {e}")

# ---------- قابلیت ۶: پاسخ به سوالات در کانال ----------
@bot.channel_post_handler(func=lambda message: message.text and '?' in message.text)
def answer_channel_questions(message):
    """پاسخ خودکار به سوالات در کانال"""
    text = message.text.lower()
    
    if 'قیمت' in text or 'btc' in text or 'بیت' in text:
        btc_price, btc_change = get_real_price('bitcoin')
        reply = f"🤖 قیمت فعلی BTC: {btc_price:,.2f}$ ({btc_change:+.2f}%)"
        bot.reply_to(message, reply, parse_mode='Markdown')
    
    elif 'eth' in text or 'اتر' in text:
        eth_price, eth_change = get_real_price('ethereum')
        reply = f"🤖 قیمت فعلی ETH: {eth_price:,.2f}$ ({eth_change:+.2f}%)"
        bot.reply_to(message, reply, parse_mode='Markdown')

# ---------- قابلیت ۷: حذف اسپم ----------
SPAM_KEYWORDS = ['buy cheap', 'click here', 'free money', 'کلیک کنید', 'خرید ارزان']

@bot.channel_post_handler(func=lambda message: message.text)
def anti_spam(message):
    """حذف پیام‌های اسپم"""
    text = message.text.lower()
    for keyword in SPAM_KEYWORDS:
        if keyword in text:
            try:
                bot.delete_message(message.chat.id, message.message_id)
                bot.send_message(
                    message.chat.id,
                    f"🚫 پیام تبلیغاتی حذف شد.\nلطفاً فقط درباره کریپتو صحبت کنید.",
                    parse_mode='Markdown'
                )
            except:
                pass
            break

# ============================================================
# ⏰ زمان‌بندی کارهای خودکار
# ============================================================

def run_scheduled_tasks():
    """اجرای کارهای زمان‌بندی شده در پس‌زمینه"""
    # ارسال قیمت هر ۱ ساعت
    schedule.every(1).hours.do(send_hourly_prices)
    
    # بررسی هشدار هر ۳۰ دقیقه
    schedule.every(30).minutes.do(check_price_alerts)
    
    # چالش روزانه ساعت ۹ صبح
    schedule.every().day.at("09:00").do(send_daily_channel_challenge)
    
    # گزارش هفتگی - یکشنبه ساعت ۱۸
    schedule.every().sunday.at("18:00").do(send_weekly_report)
    
    print("⏰ زمان‌بندی کارهای کانال فعال شد")
    
    while True:
        schedule.run_pending()
        time.sleep(60)
if __name__ == '__main__':
    print("🚀 Toobit Arena is running with Channel Features...")
    
    # ارسال پیام اولیه به کانال
    try:
        welcome_msg = """
🤖 ربات Toobit Arena فعال شد!

از این به بعد:
✅ قیمت‌های لحظه‌ای هر ۱ ساعت
✅ هشدارهای مهم بازار
✅ چالش روزانه ساعت ۹ صبح
✅ گزارش هفتگی یکشنبه‌ها

🎮 برای ترید مجازی: @ToobitArenaBot
"""
        bot.send_message(CHANNEL_ID, welcome_msg, parse_mode='Markdown')
        print("✅ پیام خوش‌آمدگویی به کانال ارسال شد")
    except Exception as e:
        print(f"⚠️ خطا در ارسال پیام به کانال: {e}")
        print("💡 مطمئن شو ربات ادمین کانال است و CHANNEL_ID درست است")
    
    # شروع thread برای کارهای زمان‌بندی شده
    scheduler_thread = threading.Thread(target=run_scheduled_tasks, daemon=True)
    scheduler_thread.start()
    
    # اجرای اصلی ربات
    bot.infinity_polling()
