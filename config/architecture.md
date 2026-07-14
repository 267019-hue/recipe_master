# Architecture Document: Recipe Master

## 1. Project Overview
Recipe Master is a personal recipe database that allows authorized users to request recipes via a Telegram Bot. The system is designed to be AI-Ready, ensuring predictability for autonomous agents.

### Core Workflow
`Physical Paper` -> `Photo` -> `OCR` -> `Structured SQL Data` -> `Telegram Bot` -> `Authorized User`

## 2. Technical Constraints (AI-Ready Protocol)
- **Source of Truth:** This file (`architecture.md`) is the primary reference for project logic.
- **Database Mode:** SQLite must be initialized with `PRAGMA journal_mode=WAL;` to allow concurrent reads/writes.
- **Type Hinting:** All Python functions must have strict type hints for inputs and return values.
- **Logging:** Use the `logging` library. All logs must go to the `logs/` directory with clear timestamps and traceback levels.
- **Secrets:** No secrets in code. Use `.env` files.

## 3. SQL Database Schema (DDL)
Hermes MUST use ONLY the columns defined in these statements. Do not assume any other columns exist.

```sql
CREATE TABLE recipes (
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

CREATE TABLE ingredients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    name_norm TEXT
);

CREATE TABLE recipe_ingredients (
    recipe_id INTEGER,
    ingredient_id INTEGER,
    component TEXT,
    amount TEXT,
    PRIMARY KEY (recipe_id, ingredient_id),
    FOREIGN KEY (recipe_id) REFERENCES recipes(id) ON DELETE CASCADE,
    FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE
);

CREATE TABLE authorized_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER UNIQUE NOT NULL,
    username TEXT,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE VIEW v_recipe_details AS
SELECT 
    r.id, r.title, r.title_norm, r.description, r.instructions, 
    r.prep_time_minutes, r.yield, r.category, r.metadata, r.created_at,
    GROUP_CONCAT(COALESCE(ri.amount, '') || ' ' || COALESCE(ri.component, '') || ' ' || i.name, ', ') AS ingredients_list,
    GROUP_CONCAT(COALESCE(i.name_norm, ''), ' ') AS ingredients_norm_list
FROM recipes r
LEFT JOIN recipe_ingredients ri ON r.id = ri.recipe_id
LEFT JOIN ingredients i ON ri.ingredient_id = i.id
GROUP BY r.id;
```

## 4. Query Instructions
When formulating search queries, ALWAYS query the `v_recipe_details` view instead of the `recipes` table to ensure that `ingredients_list` is returned. Use `title_norm` for case-insensitive searches.



## 4. File Structure
- `/data`: Database and raw images.
- `/src`: Source code.
    - `database.py`: SQL wrappers, WAL initialization, schema management.
    - `ocr_processor.py`: Logic for converting images to text.
    - `bot.py`: Telegram bot handler and authorization logic.
- `/config`: Architecture and environment templates.
- `/logs`: Runtime logs for debugging.
