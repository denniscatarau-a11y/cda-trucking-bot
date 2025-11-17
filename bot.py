# bot.py
import logging
import requests
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    filters,
    ContextTypes
)

# ===== CONFIG =====
BOT_TOKEN = "8422422124:AAFjbOzXX6zt2M0ZkBVxvsHtxoGccFCWONQ"
ADMIN_CHAT_ID = "1599756743"  # numeric chat ID
GOOGLE_API_KEY = "AIzaSyD1ssPC81ZhgRFPJqZab1uQvlY6Ua3t5JI"

# Pricing
OPEN_RATE = 0.80
ENCLOSED_RATE = 1.00
NON_RUNNING_FEE = 200.0

# States
Q_PICKUP, Q_DELIVERY, Q_TRANSPORT, Q_RUNNING, Q_MAKE_MODEL, Q_DATE, Q_FIRST, Q_LAST, Q_PHONE, Q_EMAIL, Q_MANUAL_MILES = range(11)
H_FIRST, H_LAST, H_PHONE, H_SHIPID = range(11, 15)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ===== HELPERS =====
def get_miles_from_google(pickup: str, delivery: str):
    try:
        # Replace spaces with + for Google API
        pickup_fmt = pickup.replace(" ", "+")
        delivery_fmt = delivery.replace(" ", "+")
        url = "https://maps.googleapis.com/maps/api/distancematrix/json"
        params = {
            "origins": pickup_fmt,
            "destinations": delivery_fmt,
            "units": "imperial",
            "key": GOOGLE_API_KEY
        }
        r = requests.get(url, params=params, timeout=8)
        data = r.json()
        if data.get("status") != "OK":
            return None
        element = data["rows"][0]["elements"][0]
        if element.get("status") != "OK":
            return None
        text = element["distance"]["text"]
        miles = float(text.replace(" mi", "").replace(",", "").strip())
        return miles
    except Exception as e:
        print("Google API error:", e)
        return None


def calculate_price(miles: float, transport: str, running: str):
    rate = ENCLOSED_RATE if transport == "enclosed" else OPEN_RATE
    total = miles * rate
    extras = []
    if running == "no":
        total += NON_RUNNING_FEE
        extras.append(f"Non-running: ${NON_RUNNING_FEE:.0f}")
    return round(total, 2), extras

def format_lead_quote(data, miles, price, extras):
    msg = (
        "🔥 New Quote Lead\n"
        f"Pickup: {data['pickup']}\n"
        f"Delivery: {data['delivery']}\n"
        f"Distance: {miles:.1f} miles\n"
        f"Transport: {data['transport']}\n"
        f"Running: {data['running']}\n"
        f"Make/Model: {data['make_model']}\n"
        f"Shipping Date: {data['date']}\n"
        f"Name: {data['first']} {data['last']}\n"
        f"Phone: {data['phone']}\n"
        f"Email: {data['email']}\n"
        f"Estimated Price: ${price:.2f}"
    )
    if extras:
        msg += "\nExtras: " + ", ".join(extras)
    return msg

def format_lead_help(data):
    return (
        "🆘 Help With Existing Load\n"
        f"Name: {data['first']} {data['last']}\n"
        f"Phone: {data['phone']}\n"
        f"Shipping ID: {data['ship_id']}"
    )

# ===== START =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [["Get a Quote"], ["Help With Existing Load"], ["Cancel"]]
    reply = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("Welcome to CDA Trucking! Choose an option:", reply_markup=reply)

# ===== QUOTE FLOW =====
async def quote_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Enter the pickup address:")
    return Q_PICKUP

async def q_pickup(update, context):
    context.user_data["pickup"] = update.message.text
    await update.message.reply_text("Enter the delivery address:")
    return Q_DELIVERY

async def q_delivery(update, context):
    context.user_data["delivery"] = update.message.text
    keyboard = [["Open"], ["Enclosed"], ["Cancel"]]
    reply = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("Select transport type:", reply_markup=reply)
    return Q_TRANSPORT

async def q_transport(update, context):
    choice = update.message.text.lower()
    if choice not in ["open", "enclosed"]:
        await update.message.reply_text("Choose Open or Enclosed.")
        return Q_TRANSPORT
    context.user_data["transport"] = choice
    keyboard = [["Yes (running)"], ["No (non-running)"], ["Cancel"]]
    reply = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=True)
    await update.message.reply_text("Is the vehicle running?", reply_markup=reply)
    return Q_RUNNING

async def q_running(update, context):
    txt = update.message.text.lower()
    context.user_data["running"] = "no" if "no" in txt else "yes"
    await update.message.reply_text("Enter the vehicle Make/Model:")
    return Q_MAKE_MODEL

async def q_make_model(update, context):
    context.user_data["make_model"] = update.message.text
    await update.message.reply_text("Enter the shipping date:")
    return Q_DATE

async def q_date(update, context):
    context.user_data["date"] = update.message.text
    await update.message.reply_text("First name:")
    return Q_FIRST

async def q_first(update, context):
    context.user_data["first"] = update.message.text
    await update.message.reply_text("Last name:")
    return Q_LAST

async def q_last(update, context):
    context.user_data["last"] = update.message.text
    await update.message.reply_text("Phone number:")
    return Q_PHONE

async def q_phone(update, context):
    context.user_data["phone"] = update.message.text
    await update.message.reply_text("Email address:")
    return Q_EMAIL

async def q_email(update, context):
    context.user_data["email"] = update.message.text
    pickup = context.user_data["pickup"]
    delivery = context.user_data["delivery"]
    miles = get_miles_from_google(pickup, delivery)
    if miles is None:
        await update.message.reply_text("Could not calculate distance. Enter miles manually:")
        return Q_MANUAL_MILES
    price, extras = calculate_price(miles, context.user_data["transport"], context.user_data["running"])
    summary = format_lead_quote(context.user_data, miles, price, extras)
    await update.message.reply_text(summary)
    await context.bot.send_message(int(ADMIN_CHAT_ID), summary)
    return ConversationHandler.END

async def q_manual_miles(update, context):
    miles = float(update.message.text)
    price, extras = calculate_price(miles, context.user_data["transport"], context.user_data["running"])
    summary = format_lead_quote(context.user_data, miles, price, extras)
    await update.message.reply_text(summary)
    await context.bot.send_message(int(ADMIN_CHAT_ID), summary)
    return ConversationHandler.END

# ===== HELP WITH LOAD =====
async def help_start(update, context):
    context.user_data.clear()
    await update.message.reply_text("Enter your First Name:")
    return H_FIRST

async def h_first(update, context):
    context.user_data["first"] = update.message.text
    await update.message.reply_text("Last name:")
    return H_LAST

async def h_last(update, context):
    context.user_data["last"] = update.message.text
    await update.message.reply_text("Phone number:")
    return H_PHONE

async def h_phone(update, context):
    context.user_data["phone"] = update.message.text
    await update.message.reply_text("Shipping ID:")
    return H_SHIPID

async def h_shipid(update, context):
    context.user_data["ship_id"] = update.message.text
    msg = format_lead_help(context.user_data)
    await update.message.reply_text("Your request has been submitted.")
    await context.bot.send_message(int(ADMIN_CHAT_ID), msg)
    return ConversationHandler.END

# ===== CANCEL =====
async def cancel(update, context):
    await update.message.reply_text("Canceled. Type /start to begin again.")
    return ConversationHandler.END

# ===== MAIN =====
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    # Quote flow
    quote_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^Get a Quote$"), quote_start)],
        states={
            Q_PICKUP: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_pickup)],
            Q_DELIVERY: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_delivery)],
            Q_TRANSPORT: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_transport)],
            Q_RUNNING: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_running)],
            Q_MAKE_MODEL: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_make_model)],
            Q_DATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_date)],
            Q_FIRST: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_first)],
            Q_LAST: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_last)],
            Q_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_phone)],
            Q_EMAIL: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_email)],
            Q_MANUAL_MILES: [MessageHandler(filters.TEXT & ~filters.COMMAND, q_manual_miles)]
        },
        fallbacks=[MessageHandler(filters.Regex("^Cancel$"), cancel)]
    )
    # Help flow
    help_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^Help With Existing Load$"), help_start)],
        states={
            H_FIRST: [MessageHandler(filters.TEXT & ~filters.COMMAND, h_first)],
            H_LAST: [MessageHandler(filters.TEXT & ~filters.COMMAND, h_last)],
            H_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, h_phone)],
            H_SHIPID: [MessageHandler(filters.TEXT & ~filters.COMMAND, h_shipid)]
        },
        fallbacks=[MessageHandler(filters.Regex("^Cancel$"), cancel)]
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(quote_conv)
    app.add_handler(help_conv)
    app.run_polling()

if __name__ == "__main__":
    main()
