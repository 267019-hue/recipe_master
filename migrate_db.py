import sqlite3

def migrate():
    conn = sqlite3.connect('data/recipes.db')
    cursor = conn.cursor()
    
    # Drop view first to avoid dependency errors
    cursor.execute("DROP VIEW IF EXISTS v_recipe_details;")
    cursor.execute("DROP TABLE IF EXISTS recipe_ingredients_new;")
    
    # Create new table
    cursor.execute("""
    CREATE TABLE recipe_ingredients_new (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        recipe_id INTEGER,
        ingredient_id INTEGER,
        component TEXT,
        amount TEXT,
        FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE,
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE
    );
    """)
    
    # Copy data
    cursor.execute("""
    INSERT INTO recipe_ingredients_new (recipe_id, ingredient_id, component, amount)
    SELECT recipe_id, ingredient_id, component, amount FROM recipe_ingredients;
    """)
    
    # Drop old
    cursor.execute("DROP TABLE recipe_ingredients;")
    
    # Rename
    cursor.execute("ALTER TABLE recipe_ingredients_new RENAME TO recipe_ingredients;")
    
    conn.commit()
    conn.close()
    print("Migration successful.")

if __name__ == "__main__":
    migrate()
