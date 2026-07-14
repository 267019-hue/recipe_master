import sqlite3
import os
from pathlib import Path
from src.database import DatabaseManager

# Setup a temporary DB for testing
temp_db = "data/test_recipes_verify.db"
os.makedirs("data", exist_ok=True)
db_manager = DatabaseManager(db_path=temp_db)

def test_ai_query():
    print("--- Testing execute_ai_query ---")
    
    # Setup: Add some dummy data
    with db_manager._get_connection() as conn:
        cursor = conn.cursor()
        # Clean start
        cursor.execute("DELETE FROM recipes")
        # Add 6 rows to test LIMIT
        for i in range(6):
            cursor.execute("INSERT INTO recipes (title, description) VALUES (?, ?)", (f"Test {i}", f"Desc {i}"))
        conn.commit()

    # 1. Test valid SELECT + LIMIT
    try:
        res = db_manager.execute_ai_query("SELECT title FROM recipes")
        print(f"Valid SELECT test: PASSED (Returned {len(res)} rows)")
        if len(res) != 5:
            print(f"LIMIT test: FAILED (Expected 5 rows, got {len(res)})")
        else:
            print("LIMIT test: PASSED (Hard-limit applied)")
    except Exception as e:
        print(f"Valid SELECT test: FAILED - {e}")

    # 2. Test ReadOnly Guard (DROP TABLE)
    try:
        db_manager.execute_ai_query("DROP TABLE recipes")
        print("ReadOnly Guard test: FAILED (Allowed DROP TABLE)")
    except ValueError as e:
        print(f"ReadOnly Guard test: PASSED (Blocked DROP TABLE: {e})")
    except Exception as e:
        print(f"ReadOnly Guard test: FAILED (Wrong exception: {type(e).__name__}: {e})")

    # 3. Test ReadOnly Guard (DELETE)
    try:
        db_manager.execute_ai_query("DELETE FROM recipes")
        print("ReadOnly Guard test (DELETE): FAILED (Allowed DELETE)")
    except ValueError as e:
        print(f"ReadOnly Guard test (DELETE): PASSED (Blocked DELETE: {e})")

if __name__ == "__main__":
    try:
        test_ai_query()
    finally:
        if os.path.exists(temp_db):
            os.remove(temp_db)
        for ext in ['-wal', '-shm']:
            f = temp_db + ext
            if os.path.exists(f):
                os.remove(f)
