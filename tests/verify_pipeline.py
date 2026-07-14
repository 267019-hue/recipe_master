import os
import sys
from unittest.mock import MagicMock, patch

# Add src to path
sys.path.append(".")

# Mock EVERYTHING needed for AIEngine and bot imports without needing the actual libraries
# Mock telegram
sys.modules["telegram"] = MagicMock()
sys.modules["telegram.ext"] = MagicMock()
sys.modules["dotenv"] = MagicMock()

# Mock google.generativeai
import google.generativeai as genai
genai.GenerativeModel = MagicMock()

from src.ai_engine import AIEngine
from src.database import DatabaseManager

def test_ai_engine_methods():
    print("--- Testing AIEngine Logic ---")
    # Mock API Key
    os.environ["AI_API_KEY"] = "test_key"
    
    engine = AIEngine()
    
    # Mock the internal models' generate_content method
    engine.sql_model.generate_content.return_value.text = "SELECT * FROM recipes LIMIT 5"
    engine.user_model.generate_content.return_value.text = "FINAL_REPLY: Tu je tvoj recept!"

    # Test SQL Generation
    sql = engine.generate_sql("Hľadám koláč", "CREATE TABLE recipes (id INT, title TEXT)")
    print(f"SQL Gen test: {'PASSED' if sql == 'SELECT * FROM recipes LIMIT 5' else 'FAILED'}")

    # Test Result Formatting
    results = [{"title": "Koloáč", "description": "Sladký"}]
    formatted = engine.format_sql_results(results, "Koloáč")
    print(f"Format test: {'PASSED' if 'FINAL_REPLY: Tu je tvoj recept!' in formatted else 'FAILED'}")

def test_bot_constants():
    print("\n--- Testing Bot Constants ---")
    import src.bot as bot
    if hasattr(bot, "NOT_FOUND_RESPONSES") and len(bot.NOT_FOUND_RESPONSES) > 0:
        print("Constants test: PASSED")
    else:
        print("Constants test: FAILED")

if __name__ == "__main__":
    try:
        test_ai_engine_methods()
        test_bot_constants()
    except Exception as e:
        print(f"Verification failed with error: {e}")
        import traceback
        traceback.print_exc()
