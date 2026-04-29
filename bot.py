import logging
import json
import os
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes, ConversationHandler
)

# ==================== إعدادات ====================
BOT_TOKEN = "8538303771:AAExf6cn5wt9J0maSsrP2bwzeMdlCkqtnjY"
ADMIN_ID = 1950740396
DATA_FILE = "debts.json"

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)

# ==================== المبالغ ====================
AMOUNTS = [250, 500, 750, 1000, 2000, 3000, 4000, 5000]

# ==================== حالات المحادثة ====================
ADDING_CLIENT = 1
PAYING_AMOUNT = 2

# ==================== قاعدة البيانات ====================
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ==================== القائمة الرئيسية ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ ما عندك صلاحية.")
        return

    data = load_data()
    total = sum(c['balance'] for c in data.values())

    keyboard = [
        [InlineKeyboardButton("👥 قائمة الزبائن", callback_data="list_clients")],
        [InlineKeyboardButton("➕ إضافة زبون جديد", callback_data="add_client")],
        [InlineKeyboardButton(f"💰 إجمالي الديون: {total:,} د", callback_data="total")],
    ]
    await update.message.reply_text(
        "📒 *سجل الديون*\nاختر من القائمة:",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# ==================== قائمة الزبائن ====================
async def list_clients(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = load_data()

    if not data:
        keyboard = [[InlineKeyboardButton("➕ أضف أول زبون", callback_data="add_client")]]
        await query.edit_message_text(
            "📭 ما في زبائن بعد.\nأضف زبون جديد!",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        return

    keyboard = []
    for cid, client in data.items():
        bal = client['balance']
        emoji = "🔴" if bal > 0 else "🟢"
        keyboard.append([
            InlineKeyboardButton(
                f"{emoji} {client['name']} — {bal:,} د",
                callback_data=f"client_{cid}"
            )
        ])
    keyboard.append([InlineKeyboardButton("➕ إضافة زبون", callback_data="add_client")])
    keyboard.append([InlineKeyboardButton("🏠 الرئيسية", callback_data="home")])

    await query.edit_message_text(
        "👥 *قائمة الزبائن:*\n🔴 عليه دين | 🟢 مسوّى",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# ==================== صفحة الزبون ====================
async def client_page(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cid = query.data.replace("client_", "")
    data = load_data()
    client = data.get(cid)

    if not client:
        await query.edit_message_text("❌ الزبون مو موجود")
        return

    context.user_data['current_client'] = cid
    name = client['name']
    bal = client['balance']
    history = client.get('history', [])

    history_text = ""
    if history:
        history_text = "\n\n📋 *آخر الحركات:*\n"
        for h in history[-5:]:
            history_text += f"• {h['date']} | {h['type']} {h['amount']:,} د\n"

    text = (
        f"👤 *{name}*\n"
        f"💳 الرصيد: *{bal:,} دينار*"
        f"{history_text}"
    )

    amount_buttons = []
    row = []
    for i, amt in enumerate(AMOUNTS):
        row.append(InlineKeyboardButton(f"+{amt:,}", callback_data=f"add_debt_{cid}_{amt}"))
        if len(row) == 4:
            amount_buttons.append(row)
            row = []
    if row:
        amount_buttons.append(row)

    keyboard = amount_buttons + [
        [
            InlineKeyboardButton("💵 سداد جزئي", callback_data=f"pay_partial_{cid}"),
            InlineKeyboardButton("✅ سداد كلي", callback_data=f"pay_full_{cid}"),
        ],
        [InlineKeyboardButton("🗑️ حذف الزبون", callback_data=f"delete_{cid}")],
        [InlineKeyboardButton("🔙 رجوع", callback_data="list_clients")],
    ]

    await query.edit_message_text(
        text,
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# ==================== إضافة دين ====================
async def add_debt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split("_")
    cid = parts[2]
    amount = int(parts[3])

    data = load_data()
    if cid not in data:
        await query.answer("❌ الزبون مو موجود", show_alert=True)
        return

    data[cid]['balance'] += amount
    data[cid].setdefault('history', []).append({
        'type': '➕ دين',
        'amount': amount,
        'date': datetime.now().strftime('%d/%m %H:%M')
    })
    save_data(data)

    query.data = f"client_{cid}"
    await client_page(update, context)

# ==================== سداد كلي ====================
async def pay_full(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cid = query.data.replace("pay_full_", "")
    data = load_data()

    if cid not in data:
        await query.answer("❌ الزبون مو موجود", show_alert=True)
        return

    old_bal = data[cid]['balance']
    data[cid]['history'].append({
        'type': '✅ سداد كلي',
        'amount': old_bal,
        'date': datetime.now().strftime('%d/%m %H:%M')
    })
    data[cid]['balance'] = 0
    save_data(data)

    await query.answer(f"✅ تم تصفية دين {data[cid]['name']} بالكامل!", show_alert=True)
    query.data = f"client_{cid}"
    await client_page(update, context)

# ==================== سداد جزئي ====================
async def pay_partial_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cid = query.data.replace("pay_partial_", "")
    context.user_data['paying_client'] = cid
    data = load_data()
    client = data.get(cid)

    keyboard = [[InlineKeyboardButton("❌ إلغاء", callback_data=f"client_{cid}")]]
    await query.edit_message_text(
        f"💵 *سداد جزئي لـ {client['name']}*\n"
        f"الرصيد الحالي: {client['balance']:,} د\n\n"
        f"اكتب المبلغ المدفوع:",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return PAYING_AMOUNT

async def pay_partial_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return ConversationHandler.END

    try:
        amount = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("❌ اكتب رقم صحيح فقط!")
        return PAYING_AMOUNT

    cid = context.user_data.get('paying_client')
    data = load_data()

    if not cid or cid not in data:
        await update.message.reply_text("❌ صار خطأ، ابدأ من جديد.")
        return ConversationHandler.END

    client = data[cid]
    if amount > client['balance']:
        await update.message.reply_text(
            f"⚠️ المبلغ أكبر من الدين!\nالدين الحالي: {client['balance']:,} د"
        )
        return PAYING_AMOUNT

    data[cid]['balance'] -= amount
    data[cid]['history'].append({
        'type': '💵 سداد جزئي',
        'amount': amount,
        'date': datetime.now().strftime('%d/%m %H:%M')
    })
    save_data(data)

    keyboard = [[InlineKeyboardButton("🔙 رجوع للزبون", callback_data=f"client_{cid}")]]
    await update.message.reply_text(
        f"✅ تم تسجيل دفع *{amount:,} د*\n"
        f"الرصيد المتبقي: *{data[cid]['balance']:,} د*",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return ConversationHandler.END

# ==================== إضافة زبون ====================
async def add_client_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [[InlineKeyboardButton("❌ إلغاء", callback_data="list_clients")]]
    await query.edit_message_text(
        "➕ *إضافة زبون جديد*\n\nاكتب اسم الزبون:",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return ADDING_CLIENT

async def add_client_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return ConversationHandler.END

    name = update.message.text.strip()
    if not name:
        await update.message.reply_text("❌ الاسم ما يصير فاضي، اكتب اسم الزبون:")
        return ADDING_CLIENT

    data = load_data()
    cid = str(len(data) + 1) + "_" + str(int(datetime.now().timestamp()))
    data[cid] = {
        'name': name,
        'balance': 0,
        'history': [],
        'created': datetime.now().strftime('%d/%m/%Y')
    }
    save_data(data)

    keyboard = [
        [InlineKeyboardButton(f"👤 فتح {name}", callback_data=f"client_{cid}")],
        [InlineKeyboardButton("👥 قائمة الزبائن", callback_data="list_clients")],
    ]
    await update.message.reply_text(
        f"✅ تم إضافة *{name}* بنجاح!",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return ConversationHandler.END

# ==================== حذف زبون ====================
async def delete_client(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cid = query.data.replace("delete_", "")
    data = load_data()
    client = data.get(cid)

    keyboard = [
        [
            InlineKeyboardButton("🗑️ نعم، احذف", callback_data=f"confirm_delete_{cid}"),
            InlineKeyboardButton("❌ إلغاء", callback_data=f"client_{cid}"),
        ]
    ]
    await query.edit_message_text(
        f"⚠️ هل تريد حذف *{client['name']}*؟\nالرصيد: {client['balance']:,} د",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def confirm_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cid = query.data.replace("confirm_delete_", "")
    data = load_data()
    name = data[cid]['name']
    del data[cid]
    save_data(data)
    await query.answer(f"🗑️ تم حذف {name}", show_alert=True)
    query.data = "list_clients"
    await list_clients(update, context)

# ==================== الرئيسية ====================
async def home(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = load_data()
    total = sum(c['balance'] for c in data.values())
    keyboard = [
        [InlineKeyboardButton("👥 قائمة الزبائن", callback_data="list_clients")],
        [InlineKeyboardButton("➕ إضافة زبون جديد", callback_data="add_client")],
        [InlineKeyboardButton(f"💰 إجمالي الديون: {total:,} د", callback_data="total")],
    ]
    await query.edit_message_text(
        "📒 *سجل الديون*\nاختر من القائمة:",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def total_debts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = load_data()
    total = sum(c['balance'] for c in data.values())
    count = len([c for c in data.values() if c['balance'] > 0])
    await query.answer(f"💰 الإجمالي: {total:,} د\n👥 عدد المدينين: {count}", show_alert=True)

# ==================== تشغيل البوت ====================
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv_add = ConversationHandler(
        entry_points=[CallbackQueryHandler(add_client_start, pattern="^add_client$")],
        states={ADDING_CLIENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_client_done)]},
        fallbacks=[CallbackQueryHandler(list_clients, pattern="^list_clients$")],
    )

    conv_pay = ConversationHandler(
        entry_points=[CallbackQueryHandler(pay_partial_start, pattern="^pay_partial_")],
        states={PAYING_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, pay_partial_done)]},
        fallbacks=[CallbackQueryHandler(client_page, pattern="^client_")],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(conv_add)
    app.add_handler(conv_pay)
    app.add_handler(CallbackQueryHandler(list_clients, pattern="^list_clients$"))
    app.add_handler(CallbackQueryHandler(client_page, pattern="^client_"))
    app.add_handler(CallbackQueryHandler(add_debt, pattern="^add_debt_"))
    app.add_handler(CallbackQueryHandler(pay_full, pattern="^pay_full_"))
    app.add_handler(CallbackQueryHandler(delete_client, pattern="^delete_"))
    app.add_handler(CallbackQueryHandler(confirm_delete, pattern="^confirm_delete_"))
    app.add_handler(CallbackQueryHandler(home, pattern="^home$"))
    app.add_handler(CallbackQueryHandler(total_debts, pattern="^total$"))

    print("✅ البوت شغال...")
    app.run_polling()

if __name__ == '__main__':
    main()
