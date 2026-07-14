import os
import logging
import json
import random
import html
import asyncio
import sys
import mimetypes
import requests
from bs4 import BeautifulSoup
from typing import Optional, List, Any
from pathlib import Path
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ForceReply
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters, CallbackQueryHandler

# Fix Module Resolution: ensure project root is in sys.path
sys.path.append(str(Path(__file__).parent.parent))

from src.database import DatabaseManager
from src.ai_engine import AIEngine, RecipeSchema

load_dotenv()

# Constants
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
DB_PATH = os.getenv("DATABASE_PATH", "data/recipes.db")
ADMIN_ID = os.getenv("ADMIN_TELEGRAM_ID")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
SCHEMA_PATH = "config/architecture.md"

NOT_FOUND_RESPONSES = [
    "Prehľadal som celú kuchyňu, ale toto som nenašiel. 🧐",
    "Prepáč, v našej knihe receptov toto zatiaľ nemáme. 📖",
    "Môj digitálny špajz je prázdny, tento recept tu nie je. 🤷‍♂️",
    "Sme blízko, ale presne toto som v databáze nenašiel. Skús iné slovo? 🍲",
    "Hľadal som v každom kúte databázy, ale žiadny recept nesedí. 🥗"
]

log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper()),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / "bot.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("RecipeBot")

# Global managers
db = DatabaseManager(db_path=DB_PATH)
ai = AIEngine()

async def is_authorized(user_id: int) -> bool:
    if str(user_id) == str(ADMIN_ID):
        return True
    res = await db.execute_query("SELECT id FROM authorized_users WHERE telegram_id = ?", (user_id,))
    return len(res) > 0 if res else False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not await is_authorized(user.id):
        await update.message.reply_text("👋 Ahoj! Tento bot je len pre autorizovaných používateľov.")
        return
    await update.message.reply_text(f"👋 Vitaj, {user.first_name}! Som tvoj AI asistent s receptmi. 🍲")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await is_authorized(update.effective_user.id):
        return
    await update.message.reply_text("Stačí napísať, čo hľadáš, alebo čo chceš uvariť! 🍳")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not await is_authorized(user_id):
        await update.message.reply_text("❌ Nemáš prístup.")
        return
    
    user_text = update.message.text
    
    # --- Edit Mode Logic ---
    if context.user_data.get('editing_recipe_id'):
        if user_text.lower() in ["zrusit", "zrušiť", "cancel"]:
            del context.user_data['editing_recipe_id']
            await update.message.reply_text("Úprava zrušená. 🛑")
            return
            
        recipe_id = context.user_data['editing_recipe_id']
        success = await db.append_note_to_recipe(recipe_id, user_text)
        del context.user_data['editing_recipe_id']
        
        if success:
            await update.message.reply_text("Poznámka bola úspešne pridaná! ✅")
        else:
            await update.message.reply_text("Chyba: Recept sa nenašiel v databáze. ❌")
        return
    # --- End Edit Mode Logic ---
    
    try:
        with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
            schema = f.read()
    except Exception as e:
        logger.error(f"Critical error reading schema: {e}")
        await update.message.reply_text("Nastala chyba pri načítaní konfigurácie.")
        return

    dispatch_data = await ai.dispatch_request(user_text, schema)
    intent = dispatch_data.get("intent")
    sql_query = dispatch_data.get("sql")
    fallback_msg = dispatch_data.get("fallback_chat", "Nenašiel som nič podobné.")

    if intent == "get_recipe" and sql_query:
        attempts = 0
        max_attempts = 3
        last_error = ""
        
        while attempts < max_attempts:
            try:
                db_results = await db.execute_ai_query(sql_query)
                if db_results:
                    raw = await ai.format_sql_results(db_results, user_text)
                    msg = raw.split("FINAL_REPLY:")[-1].strip() if "FINAL_REPLY:" in raw else raw.strip()
                    
                    # Zobraz tlačidlo Upraviť iba ak našlo presne 1 recept
                    if len(db_results) == 1:
                        recipe_id = db_results[0].get('id')
                        if recipe_id:
                            keyboard = [[InlineKeyboardButton("✏️ Upraviť recept", callback_data=f"edit_recipe_{recipe_id}")]]
                            reply_markup = InlineKeyboardMarkup(keyboard)
                            await update.message.reply_text(html.escape(msg), parse_mode="HTML", reply_markup=reply_markup)
                            return
                            
                    await update.message.reply_text(html.escape(msg), parse_mode="HTML")
                    return
                else:
                    await update.message.reply_text(html.escape(random.choice(NOT_FOUND_RESPONSES)), parse_mode="HTML")
                    return
            except Exception as e:
                attempts += 1
                last_error = str(e)
                logger.warning(f"SQL Attempt {attempts} failed for '{user_text}': {last_error}")
                if attempts < max_attempts:
                    sql_query = await ai.fix_sql(sql_query, last_error, schema)
                else:
                    logger.error(f"CRITICAL SQL FAILURE after {max_attempts} attempts\nUser Text: {user_text}\nLast SQL: {sql_query}\nLast Error: {last_error}")
                    await update.message.reply_text(html.escape(fallback_msg), parse_mode="HTML")

    elif intent == "random_recipe":
        res = await db.execute_query("SELECT title FROM recipes")
        if res:
            title = random.choice(res)[0]
            escaped_title = title.replace("'", "''")
            sql = f"SELECT * FROM v_recipe_details WHERE title = '{escaped_title}'"
            data = await db.execute_ai_query(sql)
            raw = await ai.format_sql_results(data, f"random recipe: {title}")
            msg = raw.split("FINAL_REPLY:")[-1].strip() if "FINAL_REPLY:" in raw else raw.strip()
            await update.message.reply_text(html.escape(msg), parse_mode="HTML")
        else:
            await update.message.reply_text("Databáza je prázdna. 😢")
    else:
        raw = await ai.generate_response(user_text)
        msg = raw.split("FINAL_REPLY:")[-1].strip() if "FINAL_REPLY:" in raw else raw.strip()
        await update.message.reply_text(html.escape(msg), parse_mode="HTML")

async def add_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if str(update.effective_user.id) != str(ADMIN_ID): return
    if not context.args: return
    try:
        await db.execute_update("INSERT OR IGNORE INTO authorized_users (telegram_id, username) VALUES (?, ?)", (int(context.args[0]), update.effective_user.username))
        await update.message.reply_text("✅ User added.")
    except Exception as e:
        logger.error(f"Error adding user: {e}")
        await update.message.reply_text(f"❌ Error adding user: {e}")

async def check_and_save_recipe(context: ContextTypes.DEFAULT_TYPE, status_msg, recipe_schema: RecipeSchema) -> None:
    try:
        similar_recipes = await db.check_similar_recipes(recipe_schema.title)
        if similar_recipes:
            context.user_data['pending_recipe'] = recipe_schema.model_dump_json()
            
            similar_text = "\n".join([f"• {r['title']}" for r in similar_recipes[:3]])
            text = f"Našiel som podobné recepty v databáze:\n{similar_text}\n\nNaozaj chceš pridať nový recept **{recipe_schema.title}**?"
            
            keyboard = [
                [
                    InlineKeyboardButton("Áno, pridať", callback_data="add_recipe_yes"),
                    InlineKeyboardButton("Nie, zrušiť", callback_data="add_recipe_no"),
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await status_msg.edit_text(text, reply_markup=reply_markup, parse_mode="Markdown")
        else:
            recipe_id = await db.add_recipe_from_pydantic(recipe_schema)
            await status_msg.edit_text(f"Hotovo! Recept **{recipe_schema.title}** je uložený v databáze. ✅")
    except ValueError as ve:
        await status_msg.edit_text(f"Nepodarilo sa uložiť recept:\n{ve}")
    except Exception as e:
        logger.error(f"Error saving recipe: {e}")
        await status_msg.edit_text("Nastala neočakávaná chyba pri ukladaní receptu. 🤖")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    if query.data == "add_recipe_yes":
        recipe_json = context.user_data.get('pending_recipe')
        if not recipe_json:
            await query.edit_message_text(text="Recept vypršal z pamäte. Skús to znova.")
            return
            
        recipe_schema = RecipeSchema.model_validate_json(recipe_json)
        try:
            recipe_id = await db.add_recipe_from_pydantic(recipe_schema, force=True)
            await query.edit_message_text(text=f"Hotovo! Recept **{recipe_schema.title}** bol pridaný. ✅", parse_mode="Markdown")
        except Exception as e:
            await query.edit_message_text(text=f"Chyba pri ukladaní: {e}")
            
        if 'pending_recipe' in context.user_data:
            del context.user_data['pending_recipe']
            
    elif query.data == "add_recipe_no":
        await query.edit_message_text(text="Pridávanie receptu bolo zrušené. 🛑")
        if 'pending_recipe' in context.user_data:
            del context.user_data['pending_recipe']
            
    elif query.data.startswith("edit_recipe_"):
        recipe_id = query.data.replace("edit_recipe_", "")
        context.user_data['editing_recipe_id'] = int(recipe_id)
        await query.message.reply_text(
            "✏️ Napíš svoju poznámku alebo úpravu k tomuto receptu.\n(Zobrazí sa na konci inštrukcií).\n\nAk si to rozmyslíš, napíš `zrusit`.",
            parse_mode="Markdown",
            reply_markup=ForceReply(selective=True)
        )

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not await is_authorized(user_id):
        await update.message.reply_text("❌ Nemáš prístup.")
        return

    status_msg = await update.message.reply_text("Spracúvam fotku receptu, sekundu... 🍳")

    try:
        photo = update.message.photo[-1]
        file = await context.bot.get_file(photo.file_id)
        image_bytes = await file.download_as_bytearray()
        
        file_path = file.file_path
        mime_type, _ = mimetypes.guess_type(file_path)
        if not mime_type:
            mime_type = "image/jpeg"

        # AI parsing is now natively async and non-blocking
        recipe_schema = await ai.parse_recipe_to_json(
            input_data=bytes(image_bytes), 
            is_image=True, 
            mime_type=mime_type
        )
        
        await check_and_save_recipe(context, status_msg, recipe_schema)
        
    except ValueError as ve:
        await status_msg.edit_text(f"Nepodarilo sa uložiť recept:\n{ve}")
    except Exception as e:
        logger.error(f"Error handling photo: {e}")
        await status_msg.edit_text("Nastala neočakávaná chyba pri spracovaní fotky. 🤖")

async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    if not await is_authorized(user_id):
        await update.message.reply_text("❌ Nemáš prístup.")
        return

    status_msg = await update.message.reply_text("Sťahujem recept z webu, sekundu... 🍳")

    try:
        url = None
        for entity in update.message.entities:
            if entity.type == 'url':
                url = update.message.text[entity.offset:entity.offset+entity.length]
                break
        
        if not url:
            await status_msg.edit_text("Nenašiel som platný odkaz v správe.")
            return

        # Fetch URL with async httpx (no threads needed)
        import httpx
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as http_client:
            r = await http_client.get(url)
        
        # httpx doesn't have apparent_encoding — detect encoding for non-UTF pages (e.g. Varecha's windows-1250)
        if r.encoding is None or r.encoding == "ascii":
            try:
                import charset_normalizer
                detected = charset_normalizer.from_bytes(r.content).best()
                if detected:
                    r.encoding = str(detected.encoding)
            except Exception:
                r.encoding = "utf-8"
        
        soup = BeautifulSoup(r.text, 'html.parser')
        
        # Extract meaningful text, strip menus and footers if possible, but get_text is usually enough
        # for our AI since the AI is smart enough to find the recipe.
        clean_text = soup.get_text(separator=' ', strip=True)
        if not clean_text or len(clean_text) < 100:
            await status_msg.edit_text("Nepodarilo sa extrahovať dostatok textu zo stránky.")
            return

        # AI parsing is now natively async
        recipe_schema = await ai.parse_recipe_to_json(
            input_data=clean_text, 
            is_image=False
        )
        
        await check_and_save_recipe(context, status_msg, recipe_schema)
        
    except ValueError as ve:
        await status_msg.edit_text(f"Nepodarilo sa uložiť recept:\n{ve}")
    except Exception as e:
        logger.exception(f"Error handling URL: {e}")
        await status_msg.edit_text("Nastala neočakávaná chyba pri spracovaní odkazu. 🤖")

if __name__ == "__main__":
    if not TOKEN:
        print("Missing TELEGRAM_BOT_TOKEN")
        exit(1)
    
    try:
        asyncio.run(db.init_db())
        logger.info("Database initialized before bot start.")
    except Exception as e:
        logger.error(f"DB Initialization failed: {e}")
        exit(1)

    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("add_user", add_user))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.Entity("url"), handle_url))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    app.add_handler(CallbackQueryHandler(button_handler))
    
    print("Bot is starting... Press Ctrl+C to stop.")
    app.run_polling()
