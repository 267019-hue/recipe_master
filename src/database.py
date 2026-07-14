import aiosqlite
import logging
import os
import json
import unicodedata
import difflib
from typing import List, Tuple, Optional, Any, Dict
from pathlib import Path
from src.ai_engine import RecipeSchema

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / "database.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("DatabaseManager")

def strip_diacritics(text: str) -> str:
    """Removes diacritics from text and converts to lowercase for case-insensitive search."""
    if text is None:
        return ""
    nfkd = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in nfkd if not unicodedata.combining(c)).lower()

class DatabaseManager:
    def __init__(self, db_path: str = "data/recipes.db"):
        self.db_path = db_path

    async def _get_connection(self, read_only: bool = False) -> aiosqlite.Connection:
        """
        Creates an asynchronous connection to the SQLite database.
        """
        try:
            if read_only:
                uri = f"file:{self.db_path}?mode=ro"
                conn = await aiosqlite.connect(uri, uri=True)
            else:
                conn = await aiosqlite.connect(self.db_path)
                await conn.execute("PRAGMA journal_mode=WAL;")
                await conn.execute("PRAGMA foreign_keys = ON;")
            
            await conn.create_function("UNACCENT", 1, strip_diacritics)
            return conn
        except Exception as e:
            logger.error(f"Error connecting to database at {self.db_path} (RO={read_only}): {e}")
            raise

    async def init_db(self) -> None:
        """Initializes the database schema and ensures normalization columns exist."""
        logger.info("Initializing database schema...")
        
        tables = [
            """
            CREATE TABLE IF NOT EXISTS recipes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT UNIQUE NOT NULL,
                title_norm TEXT,
                description TEXT,
                instructions TEXT,
                prep_time_minutes INTEGER,
                yield TEXT,
                category TEXT,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS ingredients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                name_norm TEXT
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS recipe_ingredients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipe_id INTEGER,
                ingredient_id INTEGER,
                component TEXT,
                amount TEXT,
                FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE,
                FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS authorized_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                username TEXT,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """,
            """
            DROP VIEW IF EXISTS v_recipe_details;
            """,
            """
            CREATE VIEW v_recipe_details AS
            SELECT 
                r.id, 
                r.title, 
                r.title_norm, 
                r.description, 
                r.instructions, 
                r.prep_time_minutes, 
                r.yield, 
                r.category, 
                r.metadata, 
                r.created_at,
                GROUP_CONCAT(COALESCE(ri.amount, '') || ' ' || COALESCE(ri.component, '') || ' ' || i.name, ', ') AS ingredients_list,
                GROUP_CONCAT(COALESCE(i.name_norm, ''), ' ') AS ingredients_norm_list
            FROM recipes r
            LEFT JOIN recipe_ingredients ri ON r.id = ri.recipe_id
            LEFT JOIN ingredients i ON ri.ingredient_id = i.id
            GROUP BY r.id;
            """
        ]
        
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_recipes_title_norm ON recipes(title_norm);",
            "CREATE INDEX IF NOT EXISTS idx_ingredients_name_norm ON ingredients(name_norm);"
        ]

        conn = await self._get_connection()
        try:
            for statement in tables:
                await conn.execute(statement)
            await conn.commit()
            
            await self._ensure_normalization_columns(conn)
            
            for statement in indexes:
                await conn.execute(statement)
            await conn.commit()
            
            await self._migrate_existing_data(conn)
            
            logger.info("Database schema initialized and normalized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize database schema: {e}")
            raise
        finally:
            await conn.close()

    async def _ensure_normalization_columns(self, conn: aiosqlite.Connection) -> None:
        """Ensures that _norm columns exist in the database (for existing DBs)."""
        tables_to_check = {
            "recipes": "title_norm",
            "ingredients": "name_norm"
        }
        
        for table, col in tables_to_check.items():
            async with conn.execute(f"PRAGMA table_info({table})") as cursor:
                columns = [row[1] for row in await cursor.fetchall()]
                if col not in columns:
                    logger.info(f"Adding missing column {col} to {table}...")
                    await conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")
        await conn.commit()

    async def _migrate_existing_data(self, conn: aiosqlite.Connection) -> None:
        """Fills _norm columns for any existing data."""
        async with conn.execute("SELECT id, title FROM recipes WHERE title_norm IS NULL") as cursor:
            rows = await cursor.fetchall()
            for rid, title in rows:
                await conn.execute("UPDATE recipes SET title_norm = ? WHERE id = ?", (strip_diacritics(title), rid))
            
        async with conn.execute("SELECT id, name FROM ingredients WHERE name_norm IS NULL") as cursor:
            rows = await cursor.fetchall()
            for iid, name in rows:
                await conn.execute("UPDATE ingredients SET name_norm = ? WHERE id = ?", (strip_diacritics(name), iid))
            
        await conn.commit()
        logger.info("Existing data migration to normalized columns completed.")

    async def clear_all_data(self) -> bool:
        """Wipes all data from the tables while keeping the schema."""
        logger.info("Clearing all data from the database...")
        conn = await self._get_connection()
        try:
            await conn.execute("DELETE FROM recipe_ingredients;")
            await conn.execute("DELETE FROM recipes;")
            await conn.execute("DELETE FROM ingredients;")
            await conn.execute("DELETE FROM authorized_users;")
            await conn.commit()
            logger.info("Database cleared successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to clear database: {e}")
            return False
        finally:
            await conn.close()

    async def execute_query(self, query: str, params: Tuple[Any, ...] = ()) -> Optional[List[Tuple[Any, ...]]]:
        """Executes a read query and returns results."""
        conn = await self._get_connection(read_only=True)
        try:
            async with conn.execute(query, params) as cursor:
                return await cursor.fetchall()
        except Exception as e:
            logger.error(f"Query execution failed: {query} | Error: {e}")
            return None
        finally:
            await conn.close()

    async def execute_ai_query(self, query: str) -> List[Dict[str, Any]]:
        """
        Executes a query generated by AI. 
        Uses a Read-Only connection to prevent any modifications.
        """
        clean_query = query.strip().upper()
        if not clean_query.startswith("SELECT"):
            logger.warning(f"Zablokovaný nebezpečný dopyt: {query}")
            raise ValueError("Z bezpečnostných dôvodov sú povolené iba SELECT dopyty.")

        if "LIMIT" not in clean_query:
            query = query.rstrip(';') + " LIMIT 5"

        conn = await self._get_connection(read_only=True)
        try:
            conn.row_factory = aiosqlite.Row
            async with conn.execute(query) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"AI SQL Error: {query} | Error: {e}")
            raise
        finally:
            await conn.close()

    async def execute_update(self, query: str, params: Tuple[Any, ...] = ()) -> Optional[int]:
        """Executes a write query and returns the lastrowid."""
        conn = await self._get_connection()
        try:
            cursor = await conn.execute(query, params)
            await conn.commit()
            return cursor.lastrowid
        except Exception as e:
            logger.error(f"Update execution failed: {query} | Error: {e}")
            return None
        finally:
            await conn.close()

    async def add_recipe_from_pydantic(self, recipe: RecipeSchema, force: bool = False) -> int:
        """Adds a new recipe from a Pydantic schema using an atomic transaction."""
        instructions_text = "\n".join(recipe.instructions)
        metadata_dict = recipe.metadata.model_dump(exclude_none=True) if recipe.metadata else {}
        metadata_text = json.dumps(metadata_dict, ensure_ascii=False)
        title_norm = strip_diacritics(recipe.title)

        conn = await self._get_connection()
        try:
            await conn.execute("BEGIN TRANSACTION")

            # 1. Kontrola duplicity (aby sme predišli padaniu na UNIQUE constraint)
            if not force:
                cursor = await conn.execute("SELECT id FROM recipes WHERE title_norm = ?", (title_norm,))
                if await cursor.fetchone():
                    raise ValueError(f"Recept '{recipe.title}' už existuje!")

            # 2. Validácia surovín (poistka)
            if not recipe.ingredients:
                raise ValueError("AI nedokázala z obrázka prečítať žiadne ingrediencie.")

            # 3. Vloženie do tabuľky recipes
            cursor = await conn.execute(
                "INSERT INTO recipes (title, title_norm, description, instructions, prep_time_minutes, yield, category, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (recipe.title, title_norm, recipe.description, instructions_text, recipe.prep_time_minutes, recipe.yield_amount, recipe.category, metadata_text)
            )
            recipe_id = cursor.lastrowid

            # 4. Slučka pre ingredients
            for ing in recipe.ingredients:
                ing_name = ing.name.strip()
                name_norm = strip_diacritics(ing_name)

                cursor = await conn.execute("SELECT id FROM ingredients WHERE name_norm = ?", (name_norm,))
                row = await cursor.fetchone()

                if row:
                    ingredient_id = row[0]
                else:
                    cursor = await conn.execute("INSERT INTO ingredients (name, name_norm) VALUES (?, ?)", (ing_name, name_norm))
                    ingredient_id = cursor.lastrowid

                # 5. Spojenie v recipe_ingredients
                await conn.execute(
                    "INSERT INTO recipe_ingredients (recipe_id, ingredient_id, amount, component) VALUES (?, ?, ?, ?)",
                    (recipe_id, ingredient_id, ing.amount, ing.component)
                )

            await conn.commit()
            return recipe_id

        except Exception as e:
            await conn.rollback()
            raise e
        finally:
            await conn.close()

    async def check_similar_recipes(self, title: str, threshold: float = 0.6) -> List[dict]:
        """Skontroluje, či v databáze už neexistuje rovnaký alebo veľmi podobný recept."""
        title_norm = strip_diacritics(title).lower()
        conn = await self._get_connection()
        try:
            cursor = await conn.execute("SELECT id, title, title_norm, description FROM recipes")
            all_recipes = await cursor.fetchall()
            
            similar = []
            for r in all_recipes:
                r_id, r_title, r_title_norm, r_desc = r
                if not r_title_norm:
                    continue
                r_title_norm = r_title_norm.lower()
                
                # 1. Presná zhoda alebo podreťazec
                if title_norm in r_title_norm or r_title_norm in title_norm:
                    similar.append({"id": r_id, "title": r_title, "description": r_desc})
                    continue
                    
                # 2. SequenceMatcher pre preklepy a podobné názvy
                ratio = difflib.SequenceMatcher(None, title_norm, r_title_norm).ratio()
                if ratio >= threshold:
                    similar.append({"id": r_id, "title": r_title, "description": r_desc})
                    
            return similar
        finally:
            await conn.close()

    async def append_note_to_recipe(self, recipe_id: int, note: str) -> bool:
        """Pridá používateľskú poznámku na koniec inštrukcií receptu."""
        conn = await self._get_connection()
        try:
            cursor = await conn.execute("SELECT instructions FROM recipes WHERE id = ?", (recipe_id,))
            row = await cursor.fetchone()
            if not row:
                return False
            
            current_instructions = row[0]
            new_instructions = f"{current_instructions}\n\n💡 **Poznámka od používateľa:**\n- {note}"
            
            await conn.execute("UPDATE recipes SET instructions = ? WHERE id = ?", (new_instructions, recipe_id))
            await conn.commit()
            return True
        except Exception as e:
            logger.error(f"Error appending note to recipe {recipe_id}: {e}")
            return False
        finally:
            await conn.close()
