Tu je kompletný inžiniersky plán pre **Fázu Data Ingestion** (automatizované pridávanie receptov). Tento plán počíta s tým, že databáza už beží asynchrónne (`aiosqlite`) a projekt je pripravený na produkčné nasadenie.

Celý proces rozdelíme do troch logických vrstiev: **AI Parser**, **Databázová Transakcia** a **Telegram Rozhranie**.

---

### Krok 1: AI Parser (Spracovanie obrazu a textu do JSONu)

Tvoj jazykový model prevezme rolu inteligentného OCR skenera. Využijeme funkciu `response_mime_type="application/json"`, ktorú Gemini podporuje, aby sme mali 100 % istotu, že výstup bude strojovo čitateľný.

**Úlohy na implementáciu v `src/ai_engine.py`:**

1. Vytvoriť novú metódu `parse_recipe_to_json(image_bytes_or_url)`.
2. **Definovať prísny System Prompt:**

> "Si expertný kulinársky dátový inžinier. Tvojou úlohou je analyzovať poskytnutý obrázok alebo text a extrahovať z neho recept.
>
> 1. Vráť VÝHRADNE validný JSON formát.
> 2. Použi túto presnú štruktúru: `title`, `description`, `instructions` (pole stringov), `prep_time_minutes` (číslo), `yield`, `category`, `metadata` (objekt), `ingredients` (pole objektov s `name`, `amount`, `component`).
> 3. **Jazykové pravidlo:** Všetok text musí byť preložený do gramaticky čistej slovenčiny. Nahraď bohemizmy a doslovné preklady správnymi slovenskými výrazmi (napr. nepíš 'borovinky', ale 'čučoriedky', nepíš 'krusta', ale 'kôrka' alebo 'korpus')."
>
>

---

### Krok 2: Databázová Transakcia (Jadro systému)

Toto je najkomplexnejšia časť. Keďže vkladáme dáta do troch prepojených tabuliek, musíme to urobiť ako **jednu atomickú transakciu**. Ak padne čo i len jedna ingrediencia, databáza nesmie uložiť ani polovicu receptu.

**Úlohy na implementáciu v `src/database.py`:**

1. Vytvoriť metódu `async def add_recipe_from_json(self, recipe_data: dict) -> int:`
2. **Dátové transformácie (v Pythone):**

* Zmeniť `instructions` z listu na string: `instructions_text = "\n".join(recipe_data["instructions"])`
* Zmeniť `metadata` zo slovníka na string: `metadata_text = json.dumps(recipe_data["metadata"])`

1. **SQL Transakčný blok:**

```python
async with self._get_write_connection() as conn:
    try:
        await conn.execute("BEGIN TRANSACTION")

        # 1. Vloženie do tabuľky recipes
        cursor = await conn.execute(
            "INSERT INTO recipes (title, description, instructions, prep_time_minutes, yield, category, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (recipe_data['title'], recipe_data['description'], instructions_text, ...)
        )
        recipe_id = cursor.lastrowid

        # 2. Slučka pre ingredients
        for ing in recipe_data["ingredients"]:
            # Normalizácia názvu ingrediencie (napr. lower(), odstránenie diakritiky pre vyhľadávanie)
            ing_name = ing["name"].lower().strip()

            # Skús nájsť ingredienciu
            cursor = await conn.execute("SELECT id FROM ingredients WHERE name = ?", (ing_name,))
            row = await cursor.fetchone()

            if row:
                ingredient_id = row[0]
            else:
                # Ak neexistuje, vytvor ju
                cursor = await conn.execute("INSERT INTO ingredients (name) VALUES (?)", (ing_name,))
                ingredient_id = cursor.lastrowid

            # 3. Spojenie v recipe_ingredients
            await conn.execute(
                "INSERT INTO recipe_ingredients (recipe_id, ingredient_id, amount, component) VALUES (?, ?, ?, ?)",
                (recipe_id, ingredient_id, ing["amount"], ing["component"])
            )

        await conn.commit()
        return recipe_id

    except Exception as e:
        await conn.rollback()
        raise ValueError(f"Transakcia zlyhala: {e}")

```

---

### Krok 3: Telegram Rozhranie (Orchestrácia)

Aby bot dokázal reagovať na fotky a odkazy, musíme pridať nové handlery do Telegram knižnice.

**Úlohy na implementáciu v `src/bot.py`:**

1. **Handler pre fotky:**

* Zachytí správu s obrázkom: `MessageHandler(filters.PHOTO, handle_photo)`.
* Stiahne obrázok do dočasnej pamäte (byte stream).

1. **Handler pre odkazy:**

* Zachytí správu začínajúcu na http/https: `MessageHandler(filters.Entity("url"), handle_url)`.
* Použije jednoduchý GET request na stiahnutie textu stránky.

1. **Spojenie logiky v `handle_photo` / `handle_url`:**

* Bot odošle užívateľovi správu: *"Spracúvam recept, sekundu... 🍳"*
* Odošle dáta do `ai.parse_recipe_to_json()`.
* JSON pošle do `db.add_recipe_from_json()`.
* Pri úspechu vráti: *"Hotovo! Recept **[Názov]** je uložený v databáze. ✅"*
* Pri chybe (napr. recept už existuje) využije blok `try/except` a odpovie: *"Tento recept už v databáze máme!"*

---

### Krok 4: Testovacie scenáre (Validation)

Pred nasadením bude nutné skontrolovať edge-cases (okrajové prípady):

* **Chýbajúce dáta:** Čo ak AI nenájde čas prípravy a do `prep_time_minutes` pošle `null` (v Pythone `None`)? Databáza to musí zvládnuť prijať bez pádu.
* **Duplikáty:** Ak používateľ pošle dvakrát ten istý koláč, databáza vyhodí `IntegrityError` kvôli `UNIQUE` parametru na stĺpci `title`. Kód v `bot.py` túto špecifickú chybu musí zachytiť a pekne odkomunikovať.

Aký je tvoj preferovaný postup – chceš, aby sme najprv spoločne napísali exaktný SQL kód pre tú **asynchrónnu databázovú transakciu** (Krok 2), alebo radšej najskôr prepojíme a otestujeme **AI Parser** s fotkou (Krok 1)?
