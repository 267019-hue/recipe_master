import os
import asyncio
import logging
import json
import base64
import httpx
from typing import Optional, List, Dict, Any
from dotenv import load_dotenv
from pydantic import BaseModel

class Ingredient(BaseModel):
    name: str
    amount: Optional[str] = None
    component: Optional[str] = None

class RecipeMetadata(BaseModel):
    source_url: Optional[str] = None
    author: Optional[str] = None
    original_language: Optional[str] = None

class RecipeSchema(BaseModel):
    title: str
    description: Optional[str] = None
    instructions: List[str]
    prep_time_minutes: Optional[int] = None
    yield_amount: Optional[str] = None
    category: Optional[str] = None
    metadata: Optional[RecipeMetadata] = None
    ingredients: List[Ingredient]

load_dotenv()

API_KEY = os.getenv("AI_API_KEY")
MODEL_NAME = "gemma-4-26b-a4b-it"
API_BASE = "https://generativelanguage.googleapis.com/v1beta"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("AIEngine")

class AIEngine:
    def __init__(self):
        if not API_KEY:
            raise ValueError("Missing AI_API_KEY")
        self.model_name = MODEL_NAME
        self.api_key = API_KEY
        
        # Persona for user-facing communication
        self.user_instruction = (
            "You are a helpful, friendly, and expert culinary assistant for a private recipe database. "
            "Your goal is to help users find recipes, suggest meals based on ingredients, and provide cooking tips. "
            "Respond in Slovak, maintain a warm, helpful tone, and use emojis. 🍲\n\n"
            "CRITICAL DATA RULES:\n"
            "1. You are a formatter of information, not a creator of recipes.\n"
            "2. You will be provided with database results in the prompt. You MUST base your entire response ONLY on these provided results.\n"
            "3. If the database results are empty or the requested recipe is not provided in the context, you MUST politely inform the user that the recipe is not in the database.\n"
            "4. NEVER invent, hallucinate, or pull recipes from your general training data. Do not suggest alternative ingredients unless explicitly provided in the context.\n\n"
            "FORMATTING RULES:\n"
            "- DO NOT use Markdown formatting (NO asterisks **, NO hashtags #). Use plain text formatting with emojis.\n"
            "- Include the recipe Title, Description, Prep Time, and Yield.\n"
            "- ALWAYS include an explicitly labeled section 'Suroviny' (Ingredients) formatted as a bulleted list (using dashes or emojis).\n"
            "- ALWAYS include a section 'Postup' (Instructions) formatted as a numbered list.\n\n"
            "CRITICAL RULE FOR OUTPUT:\n"
            "Never output your internal thinking, goals, persona, or parameters. "
            "Output ONLY the final response directed to the user. "
            "Always put your final message to the user after the tag: FINAL_REPLY:"
        )
        
        # Persona for Technical Dispatcher (Intent + SQL)
        self.dispatcher_instruction = (
            "You are a Technical Dispatcher for a recipe database. Your task is to analyze user requests and provide a structured JSON response. "
            "You must be precise, concise, and return ONLY valid JSON. "
            "RULES:\n"
            "1. Return ONLY raw JSON. No markdown blocks, no explanations.\n"
            "2. ALWAYS query the `v_recipe_details` view instead of the `recipes` table to ensure `ingredients_list` is returned.\n"
            "3. Use ONLY columns defined in the schema. For case-insensitive searches:\n"
            "   - ALWAYS search in BOTH columns simultaneously using OR:\n"
            "     `WHERE (title_norm LIKE '%<term>%' OR ingredients_norm_list LIKE '%<term>%')`\n"
            "   - CRITICAL: Remove all diacritics from the search term.\n"
            "   - CRITICAL: Replace spaces with '%' to match potential punctuation. Example: 'vinove slane' -> '%vinove%slane%'.\n"
            "   - Do NOT over-lemmatize adjectives. Convert inflected nouns to base form (e.g., 'roladu' -> 'rolada'), but keep phrases like 'vinove slane' exactly as they are without diacritics.\n"
            "4. Always append 'LIMIT 5' to the end of the query.\n"
            "5. Use ONLY SELECT statements. Any other command is forbidden.\n"
            "6. JSON Format: "
            "{'intent': 'get_recipe | random_recipe | general_chat | unknown', "
            "'sql': 'The raw SQL query or null', "
            "'fallback_chat': 'A friendly Slovak message if the SQL returns no results'}"
        )

    async def _call_api(self, contents: List[Dict], system_instruction: Optional[str] = None, response_mime_type: Optional[str] = None) -> str:
        """
        Call the Gemini REST API directly via httpx.AsyncClient.
        Bypasses the google-genai SDK entirely to avoid internal thread conflicts.
        """
        url = f"{API_BASE}/models/{self.model_name}:generateContent?key={self.api_key}"
        
        payload: Dict[str, Any] = {"contents": [{"parts": contents}]}
        
        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }
        
        if response_mime_type:
            payload["generationConfig"] = {
                "responseMimeType": response_mime_type
            }
        
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            
        data = response.json()
        
        # Extract text from response
        candidates = data.get("candidates", [])
        if not candidates:
            raise ValueError(f"No candidates in API response: {data}")
        
        parts = candidates[0].get("content", {}).get("parts", [])
        if not parts:
            raise ValueError(f"No parts in API response candidate: {candidates[0]}")
        
        # Some models (like Gemma Thinking) return multiple parts (e.g. one for thoughts, one for final answer)
        # We join only the non-thought parts so our JSON parser doesn't get confused by raw thoughts.
        full_text = ""
        for p in parts:
            if not p.get("thought", False):
                full_text += p.get("text", "") + "\n"
            
        return full_text.strip()

    async def generate_response(self, prompt: str, context: Optional[str] = None) -> str:
        try:
            full_prompt = f"Context:\n{context}\n\nRequest: {prompt}" if context else prompt
            contents = [{"text": full_prompt}]
            return await self._call_api(contents, system_instruction=self.user_instruction)
        except Exception as e:
            logger.error(f"AI Error: {e}")
            return "Prepáč, technický problém. 🤖"

    async def dispatch_request(self, user_text: str, schema: str) -> Dict[str, Any]:
        """
        Unified dispatcher that returns intent, SQL, and fallback message in one call.
        """
        prompt = f"Schema:\n{schema}\n\nUser Request: {user_text}"
        try:
            contents = [{"text": prompt}]
            text = await self._call_api(contents, system_instruction=self.dispatcher_instruction)
            text = text.strip()
            
            # Extract JSON block
            start_idx = text.find('{')
            end_idx = text.rfind('}')
            
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                try:
                    return json.loads(text[start_idx:end_idx+1])
                except json.JSONDecodeError:
                    pass
            
            return {"intent": "general_chat", "sql": None, "fallback_chat": "Nenašiel som nič podobné."}
        except Exception as e:
            logger.error(f"Dispatch Error: {e}")
            return {"intent": "general_chat", "sql": None, "fallback_chat": "Nenašiel som nič podobné."}

    async def fix_sql(self, bad_sql: str, error_msg: str, schema: str) -> str:
        """
        Lean correction prompt to fix a SQL error without reloading the full persona.
        """
        prompt = (
            f"The following SQL query failed:\n{bad_sql}\n\n"
            f"Database Error: {error_msg}\n\n"
            f"Schema:\n{schema}\n\n"
            "Task: Fix the SQL query. Return ONLY the raw corrected SQL. "
            "No markdown, no explanation, just the SQL string."
        )
        try:
            contents = [{"text": prompt}]
            text = await self._call_api(contents, system_instruction=self.dispatcher_instruction)
            return self.clean_sql_response(text)
        except Exception as e:
            logger.error(f"SQL Fix Error: {e}")
            return bad_sql

    def clean_sql_response(self, raw_sql: str) -> str:
        cleaned = raw_sql.replace("```sql", "").replace("```", "").strip()
        select_index = cleaned.upper().find("SELECT")
        if select_index != -1:
            return cleaned[select_index:].strip()
        return cleaned

    async def format_sql_results(self, results: List[Dict[str, Any]], user_intent: str) -> str:
        context = json.dumps(results, ensure_ascii=False, indent=2)
        prompt = f"User was looking for: {user_intent}. Please format the provided database results into a friendly response."
        return await self.generate_response(prompt, context=context)

    async def parse_recipe_to_json(self, input_data: Any, is_image: bool = False, mime_type: str = "image/jpeg") -> RecipeSchema:
        schema_json = json.dumps(RecipeSchema.model_json_schema(), ensure_ascii=False)
        prompt = (
            "Si expertný kulinársky dátový inžinier. Tvojou úlohou je analyzovať poskytnutý obrázok alebo text a extrahovať z neho recept.\n"
            "PRAVIDLÁ:\n"
            "1. Vráť VÝHRADNE jeden JSON objekt (NIE pole, NIE viacero objektov) presne podľa schémy nižšie.\n"
            "2. JSON musí obsahovať kľúče: title, description, instructions, prep_time_minutes, yield_amount, category, ingredients.\n"
            "3. Všetok text musí byť preložený do gramaticky čistej slovenčiny. Nahraď bohemizmy správnymi slovenskými výrazmi.\n\n"
            "PRÍKLAD VÝSTUPU:\n"
            '{"title": "Palacinky", "description": "Klasické slovenské palacinky", "instructions": ["Zmiešajte..."], '
            '"prep_time_minutes": 30, "yield_amount": "4 porcie", "category": "Dezerty", '
            '"ingredients": [{"name": "múka", "amount": "250g", "component": null}]}\n\n'
            f"POŽADOVANÁ JSON SCHÉMA:\n{schema_json}"
        )
        
        contents = [{"text": prompt}]
        if is_image:
            # For images, encode as base64 inline_data
            b64_data = base64.b64encode(input_data).decode("utf-8")
            contents.append({
                "inline_data": {
                    "mime_type": mime_type,
                    "data": b64_data
                }
            })
        else:
            # For text (e.g. scraped webpage), append as another text part
            contents.append({"text": input_data})
            
        try:
            text = await self._call_api(contents)
            text = text.strip()
            logger.info(f"Raw AI recipe response (first 500 chars): {text[:500]}")
            
            # Strategy 1: Try parsing the full text directly
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict) and "title" in parsed:
                    return RecipeSchema(**parsed)
                # If it's a list, look for the recipe object inside
                if isinstance(parsed, list):
                    for item in parsed:
                        if isinstance(item, dict) and "title" in item:
                            return RecipeSchema(**item)
            except json.JSONDecodeError:
                pass
            
            # Strategy 2: Find JSON substring containing "title" key
            # Look for pattern: {"title": which indicates the recipe object start
            title_marker = text.find('"title"')
            if title_marker != -1:
                # Walk backwards to find the opening brace
                obj_start = text.rfind('{', 0, title_marker)
                if obj_start != -1:
                    # Track brace depth to find end
                    depth = 0
                    end_idx = obj_start
                    in_string = False
                    escape_next = False
                    for i in range(obj_start, len(text)):
                        c = text[i]
                        if escape_next:
                            escape_next = False
                            continue
                        if c == '\\' and in_string:
                            escape_next = True
                            continue
                        if c == '"' and not escape_next:
                            in_string = not in_string
                            continue
                        if in_string:
                            continue
                        if c == '{':
                            depth += 1
                        elif c == '}':
                            depth -= 1
                            if depth == 0:
                                end_idx = i
                                break
                    json_text = text[obj_start:end_idx + 1]
                    recipe_dict = json.loads(json_text)
                    return RecipeSchema(**recipe_dict)
            
            raise ValueError(f"Could not extract recipe JSON from response: {text[:300]}")
        except Exception as e:
            logger.error(f"Error parsing recipe: {e}")
            raise ValueError(f"Failed to parse recipe: {e}")
