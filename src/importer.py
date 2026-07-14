import json
import logging
import os
import asyncio
import sys
from typing import List, Dict, Any
from pathlib import Path

# Fix Module Resolution: ensure project root is in sys.path
sys.path.append(str(Path(__file__).parent.parent))

from src.database import DatabaseManager, strip_diacritics

# Setup logging
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / "importer.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("Importer")

def format_instructions(instructions: List[str]) -> str:
    """Converts a list of instruction steps into a formatted string."""
    return "\n".join([f"{i+1}. {step}" for i, step in enumerate(instructions)])

async def import_single_recipe_file(db: DatabaseManager, json_path: Path) -> int:
    """
    Imports recipes from a single JSON file into the SQLite database.
    Returns the number of successfully imported recipes from this file.
    """
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            recipes_data = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError) as e:
        logger.error(f"Failed to load JSON file {json_path}: {e}")
        return 0

    if isinstance(recipes_data, dict):
        recipes_data = [recipes_data]

    imported_count = 0
    for recipe in recipes_data:
        try:
            title = recipe.get("title")
            if not title:
                continue
            
            # --- DEDUPLICATION CHECK (ASYNC) ---
            existing_recipe = await db.execute_query("SELECT id FROM recipes WHERE title = ?", (title,))
            if existing_recipe:
                logger.info(f"Recipe '{title}' already exists in database. Skipping.")
                continue
            
            description = recipe.get("description")
            instructions = format_instructions(recipe.get("instructions", []))
            prep_time = recipe.get("prep_time_minutes")
            yield_val = recipe.get("yield")
            category = recipe.get("category")
            metadata = json.dumps(recipe.get("metadata", {}), ensure_ascii=False)
            
            title_norm = strip_diacritics(title)
            recipe_id = await db.execute_update(
                "INSERT INTO recipes (title, title_norm, description, instructions, prep_time_minutes, yield, category, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (title, title_norm, description, instructions, prep_time, yield_val, category, metadata)
            )
            
            if not recipe_id:
                logger.warning(f"Could not retrieve ID for recipe: {title}")
                continue

            for ing in recipe.get("ingredients", []):
                ing_name = ing.get("name")
                component = ing.get("component")
                amount = ing.get("amount")
                
                name_norm = strip_diacritics(ing_name)
                existing_ing = await db.execute_query("SELECT id FROM ingredients WHERE name = ?", (ing_name,))
                if existing_ing:
                    ingredient_id = existing_ing[0][0]
                else:
                    ingredient_id = await db.execute_update("INSERT INTO ingredients (name, name_norm) VALUES (?, ?)", (ing_name, name_norm))
                
                if ingredient_id:
                    await db.execute_update(
                        "INSERT OR IGNORE INTO recipe_ingredients (recipe_id, ingredient_id, component, amount) VALUES (?, ?, ?, ?)",
                        (recipe_id, ingredient_id, component, amount)
                    )

            imported_count += 1
            logger.info(f"Successfully imported recipe: {title} from {json_path.name}")

        except Exception as e:
            logger.error(f"Failed to import recipe {recipe.get('title', 'Unknown')} from {json_path.name}: {e}")

    return imported_count

async def import_all_from_directory(directory_path: str = "data/processed_text/", clear_first: bool = False) -> int:
    """
    Scans the directory for all .json files and imports them.
    """
    db = DatabaseManager()
    
    if clear_first:
        logger.info("Clear_first is enabled. Wiping database before import...")
        await db.clear_all_data()
    
    path = Path(directory_path)
    if not path.exists():
        logger.error(f"Directory not found: {directory_path}")
        return 0
    
    json_files = list(path.glob("*.json"))
    if not json_files:
        logger.info("No JSON files found to import.")
        return 0
    
    logger.info(f"Found {len(json_files)} JSON files. Starting import...")
    
    total_imported = 0
    for json_file in json_files:
        total_imported += await import_single_recipe_file(db, json_file)
    
    return total_imported

if __name__ == "__main__":
    # Execute as async entry point
    try:
        count = asyncio.run(import_all_from_directory(clear_first=True))
        print(f"Import process complete. Total recipes imported: {count}")
    except KeyboardInterrupt:
        pass
    except Exception as e:
        logger.error(f"Importer failed: {e}")
        print(f"Importer failed with error: {e}")
