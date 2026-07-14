import sqlite3
import os
from src.database import DatabaseManager

# Setup a temporary DB for testing
temp_db = "data/test_unaccent.db"
os.makedirs("data", exist_ok=True)
db_manager = DatabaseManager(db_path=temp_db)

def test_unaccent_logic():
    print("--- Testing UNACCENT Custom Function ---")
    
    # Setup: Add a recipe with diacritics and Mixed Case
    recipe_title = "Čokoládová torta"
    with db_manager._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO recipes (title, description) VALUES (?, ?)", (recipe_title, "Delicious cake"))
        conn.commit()

    # Test cases: (Query string, Expected Result)
    test_cases = [
        ("%čokolád%", True),   # Exact root with diacritics
        ("%Cokolad%", True),   # Root without diacritics, mixed case
        ("%COKOLAD%", True),   # All caps, no diacritics
        ("%cokolad%", True),   # All lowercase, no diacritics
        ("%čokoládov%", True), # Long root
        ("%banana%", False),   # Non-existent
    ]

    all_passed = True
    for pattern, expected in test_cases:
        # This is exactly what the AI will generate: UNACCENT(column) LIKE UNACCENT(pattern)
        query = f"SELECT title FROM recipes WHERE UNACCENT(title) LIKE UNACCENT('{pattern}')"
        try:
            # We use execute_ai_query because it uses the connection logic that registers UNACCENT
            res = db_manager.execute_ai_query(query)
            found = len(res) > 0
            status = "PASSED" if found == expected else "FAILED"
            print(f"Pattern '{pattern}': {status} (Found: {found}, Expected: {expected})")
            if found != expected:
                all_passed = False
        except Exception as e:
            print(f"Pattern '{pattern}': ERROR - {e}")
            all_passed = False

    if all_passed:
        print("\nRESULT: UNACCENT verification SUCCESSFUL! ✅")
    else:
        print("\nRESULT: UNACCENT verification FAILED! ❌")

if __name__ == "__main__":
    try:
        test_unaccent_logic()
    finally:
        if os.path.exists(temp_db):
            os.remove(temp_db)
        for ext in ['-wal', '-shm']:
            f = temp_db + ext
            if os.path.exists(f):
                os.remove(f)
