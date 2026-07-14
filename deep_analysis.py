import asyncio
import sys
import sqlite3
import json

sys.path.insert(0, '.')
from src.ai_engine import AIEngine
from src.database import DatabaseManager

async def analyze():
    print("=== DEEP ANALYSIS OF 'VINOVE SLANE' ===")
    
    # 1. Check exact bytes in DB
    conn = sqlite3.connect('data/recipes.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, title, title_norm, hex(title_norm) FROM recipes WHERE title LIKE '%vinove%' OR title LIKE '%slane%'")
    rows = cursor.fetchall()
    print("\n--- DB CONTENTS FOR VINOVE SLANE ---")
    for r in rows:
        print(f"ID: {r[0]}, Title: '{r[1]}', Norm: '{r[2]}', HEX: {r[3]}")
        
    # 2. Check the view explicitly
    cursor.execute("SELECT title, title_norm, ingredients_norm_list FROM v_recipe_details WHERE title LIKE '%vinove%'")
    v_rows = cursor.fetchall()
    print("\n--- VIEW CONTENTS FOR VINOVE SLANE ---")
    for vr in v_rows:
        print(f"Title: {vr[0]}, Title_norm: {vr[1]}, Ing_norm: {vr[2]}")
        
    conn.close()

    # 3. Check AI dispatch
    print("\n--- AI DISPATCH TEST ---")
    ai = AIEngine()
    
    with open('config/architecture.md', 'r', encoding='utf-8') as f:
        schema = f.read()
        
    tests = ["vinove slane", "najdi mi vinove slane", "mas recept na vinove slane?"]
    
    for t in tests:
        print(f"\nPrompt: '{t}'")
        res = await ai.dispatch_request(t, schema)
        print(f"Generated JSON: {json.dumps(res, indent=2)}")
        
        # Test the SQL directly
        sql = res.get('sql')
        if sql:
            conn = sqlite3.connect('data/recipes.db')
            try:
                c = conn.cursor()
                c.execute(sql)
                results = c.fetchall()
                print(f"SQL Results: {len(results)} rows found -> {results}")
            except Exception as e:
                print(f"SQL Execution Error: {e}")
            finally:
                conn.close()
                
if __name__ == "__main__":
    asyncio.run(analyze())
