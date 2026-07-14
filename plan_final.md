# Finálny inžiniersky plán: Fáza Data Ingestion

Tento plán vychádza z pôvodného návrhu, no je vylepšený a prispôsobený na najnovšiu verziu `google-genai` SDK, ako aj na aktuálnu schému databázy (vrátane normalizačných stĺpcov pre lepšie vyhľadávanie).

---

### Krok 1: AI Parser (Spracovanie obrazu a textu do JSONu)

Náš AI model (Gemini) prevezme rolu inteligentného extraktora dát. Využijeme parameter `response_mime_type="application/json"`, aby sme zaručili štruktúrovaný a strojovo čitateľný výstup.

**Úlohy na implementáciu v `src/ai_engine.py`:**

1. Vytvoriť novú metódu `parse_recipe_to_json(self, input_data: str, is_image: bool = False) -> dict`.
2. **Aktualizácia na nové SDK (Dynamický MIME type):** Dáta z obrázkov obalíme do `types.Part.from_bytes(data, mime_type=mime_type)`. Namiesto hardcodovaného `"image/jpeg"` prečítame príponu priamo z Telegram súboru (napr. `.png`, `.webp`) a dynamicky nastavíme správny MIME type, aby sme podporili aj fotky poslané ako originálne dokumenty.
3. **Pydantic (Structured Outputs):**
   * Namiesto spoliehania sa len na textový prompt vytvoríme `pydantic` modely (`RecipeSchema`, `Ingredient`) a podsunieme ich API cez parameter `response_schema=RecipeSchema`. Zaručíme tým na 100 %, že AI vráti dáta v presných typoch a štruktúre.
   * **Jazykové pravidlo v prompte:** Zostáva požiadavka, že všetok text musí byť preložený do gramaticky čistej slovenčiny.

---

### Krok 2: Databázová Transakcia (Jadro systému)

Pôvodný plán navrhoval skvelú myšlienku – **atomickú transakciu**. Musíme ju však doplniť o normalizačné stĺpce (`title_norm`, `name_norm`), bez ktorých by nový recept nebol vyhľadateľný cez AI Dispatchera.

**Úlohy na implementáciu v `src/database.py`:**

1. Vytvoriť metódu `async def add_recipe_from_pydantic(self, recipe: RecipeSchema) -> int`.
2. **Dátové transformácie:**
   * Konverzia `instructions` na string s novými riadkami.
   * Serializácia `metadata` cez `json.dumps()`.
   * Vytvorenie `title_norm = strip_diacritics(recipe.title)`.
3. **SQL Transakčný blok:**
   ```python
   # Použijeme moderný asynchrónny kontextový manažér
   async with await self._get_connection() as conn:
       try:
           await conn.execute("BEGIN TRANSACTION")

           # 1. Kontrola duplicity (aby sme predišli padaniu na UNIQUE constraint)
           cursor = await conn.execute("SELECT id FROM recipes WHERE title_norm = ?", (title_norm,))
           if await cursor.fetchone():
               raise ValueError(f"Recept '{recipe.title}' už existuje!")

           # 2. Validácia surovín (poistka)
           if not recipe.ingredients:
               raise ValueError("AI nedokázala z obrázka prečítať žiadne ingrediencie.")

           # 3. Vloženie do tabuľky recipes
           cursor = await conn.execute(
               "INSERT INTO recipes (title, title_norm, description, instructions, prep_time_minutes, yield, category, metadata) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (recipe.title, title_norm, recipe.description, ...)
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
   ```

---

### Krok 3: Telegram Rozhranie (Orchestrácia)

Aby bot vedel spracovať fotky a odkazy, doplníme handlery v knižnici `python-telegram-bot`. 

*Vylepšenie:* API modelu Gemini nevie priamo sťahovať text z bežných webových adries. Ak by sme posielali celý HTML kód, zbytočne minieme tokeny na CSS a JavaScript, čo bude pomalé a drahé. Použijeme preto rýchlu knižnicu ako `trafilatura` alebo `BeautifulSoup`, aby sme HTML najprv vyčistili a do AI poslali už len čistý text článku.

**Úlohy na implementáciu v `src/bot.py`:**

1. **Handler pre fotky:** `MessageHandler(filters.PHOTO, handle_photo)`.
   * Stiahne obrázok cez `await photo_file.download_as_bytearray()`.
2. **Handler pre odkazy:** `MessageHandler(filters.Entity("url"), handle_url)`.
   * Stiahne stránku a očistí ju pomocou `trafilatura` alebo `bs4` na čistý text.
3. **Logika spracovania (Spoločná pre oba):**
   * Odošle používateľovi: *"Spracúvam recept, sekundu... 🍳"*
   * Dáta prejdú cez `ai.parse_recipe_to_json(...)` a AI vráti objekt typu `RecipeSchema`.
   * Pydantic objekt sa odošle do `db.add_recipe_from_pydantic(...)`.
   * **Odchytenie chýb:** Ošetrenie chýbajúcich dát, nečitateľných fotiek alebo duplikátov (`ValueError` zachytený a slušne vrátený užívateľovi).
   * Odošle používateľovi: *"Hotovo! Recept [Názov] je uložený. ✅"*

---

### Krok 4: Testovacie scenáre a Nasadenie

1. **Skúška s nekvalitnou fotkou:** Otestovať, čo vráti AI, ak je fotka rozmazaná (musíme zabezpečiť, aby vrátil validný, aj keď prázdnejší JSON, alebo vyhodil čitateľnú chybu).
2. **Duplikáty:** Otestovať pokus o vloženie rovnakého receptu (ošetrené na úrovni databázy a odkomunikované užívateľovi).
3. **Chýbajúce polia:** Otestovať, či databáza bez problémov spracuje `None` (NULL) hodnoty pri čase prípravy a porciách.

---
**Záver:** Tento plán je technicky pripravený na integráciu. Odporúčam začať implementáciou databázovej transakcie (Krok 2), keďže na nej bude závisieť validita celého procesu. Následne môžeme zapojiť AI parser a napokon to celé spojiť v Telegrame.
