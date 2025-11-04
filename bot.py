import os
import time
import re
from datetime import datetime, timedelta
from threading import Thread

import telebot
from telebot import types
from flask import Flask

# --- Charge le token depuis les variables d'environnement (Render)
TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN non défini dans les variables d'environnement")

bot = telebot.TeleBot(TOKEN, parse_mode="Markdown")

# --- Flask pour health check (Render attend un service HTTP)
app = Flask(__name__)

@app.route("/")
def index():
    return "Bot actif ✅"

def run_flask():
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)

# --- Récupère et sauvegarde la photo du groupe
def get_group_photo(chat_id):
    try:
        chat = bot.get_chat(chat_id)
        if hasattr(chat, "photo") and chat.photo:
            file_id = chat.photo.big_file_id
            file_info = bot.get_file(file_id)
            downloaded = bot.download_file(file_info.file_path)
            os.makedirs("group_photos", exist_ok=True)
            path = f"group_photos/{chat_id}.jpg"
            with open(path, "wb") as f:
                f.write(downloaded)
            return path
    except Exception as e:
        print("Erreur get_group_photo:", e)
    return None

# --- Handler nouvel arrivant
@bot.message_handler(content_types=['new_chat_members'])
def welcome_new_member(message):
    chat_id = message.chat.id
    photo_path = get_group_photo(chat_id)
    for new_member in message.new_chat_members:
        user_id = new_member.id
        first_name = new_member.first_name or ""
        last_name = new_member.last_name or ""
        username = f"@{new_member.username}" if new_member.username else "Aucun"
        date_join = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

        info = (
            f"👤 *Nouveau membre détecté !*\n"
            f"━━━━━━━━━━━━━━━\n"
            f"🪪 ID : `{user_id}`\n"
            f"📛 Nom : {first_name} {last_name}\n"
            f"🔗 Pseudo : {username}\n"
            f"📅 Date d'arrivée : {date_join}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"Bienvenue {first_name} 🎉 !"
        )

        try:
            if photo_path and os.path.exists(photo_path):
                with open(photo_path, "rb") as photo:
                    bot.send_photo(chat_id, photo, caption=info)
            else:
                bot.send_message(chat_id, info)
        except Exception as e:
            print("Erreur envoi bienvenue:", e)

# --- Détection de liens et sanction temporaire
link_regex = re.compile(r"(https?://|t\.me/|www\.)", re.IGNORECASE)

@bot.message_handler(func=lambda m: True, content_types=['text', 'caption'])
def detect_links(message):
    text = (message.text or "") + " " + (message.caption or "")
    if link_regex.search(text):
        chat_id = message.chat.id
        user = message.from_user
        user_id = user.id
        username = user.username or user.first_name or str(user_id)
        try:
            bot.delete_message(chat_id, message.message_id)
        except Exception as e:
            print("Impossible de supprimer message:", e)

        try:
            until_date = int((datetime.utcnow() + timedelta(days=1)).timestamp())
            bot.restrict_chat_member(
                chat_id,
                user_id,
                until_date=until_date,
                can_send_messages=False,
                can_send_media_messages=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False
            )
            bot.send_message(chat_id, f"🚫 @{username} suspendu 24h pour envoi de lien.")
            try:
                bot.send_message(user_id, "Tu as été suspendu 24h pour avoir envoyé un lien dans le groupe.")
            except Exception:
                pass
        except Exception as e:
            print("Erreur sanction:", e)

# --- Fonction de polling dans un thread
def start_bot_polling():
    while True:
        try:
            print("Bot polling démarré...")
            bot.polling(non_stop=True, timeout=60)
        except Exception as e:
            print("Polling erreur, retry dans 5s:", e)
            time.sleep(5)

# --- Lancer Flask + Bot
if __name__ == "__main__":
    Thread(target=run_flask, daemon=True).start()
    start_bot_polling()

