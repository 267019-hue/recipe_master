# Recipe Master
An AI-powered recipe database and Telegram bot.

## 🚀 Features
- **AI-Ready Architecture:** Uses an LLM as a Text-to-SQL translator for natural language recipe search.
- **Fast Search:** Implements normalization columns (`_norm`) and indices for instant, case-insensitive lookup.
- **Robust & Secure:** Read-only database connections for AI queries and asynchronous I/O for stability.
- **Multimodal Import:** Supports importing recipes via JSON files, photos (OCR), and web URLs.

## 🛠 Installation
1. Clone the repository:
   ```bash
   git clone https://github.com/YOUR_USERNAME/recipe_master.git
   cd recipe_master
   ```
2. Create a virtual environment:
   ```bash
   python -m venv venv
   .\venv\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install python-telegram-bot aiosqlite google-generativeai python-dotenv trafilatura
   ```
4. Set up your `.env` file (see `.env.example`).

## 📖 Usage
- **Import recipes:** `python -m src.importer`
- **Start the bot:** `python -m src.bot`

## 🏗 Architecture
The project follows a strict "Source of Truth" protocol defined in `config/architecture.md`.
