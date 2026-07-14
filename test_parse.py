import asyncio
import sys
import httpx
from bs4 import BeautifulSoup
import charset_normalizer
import json

sys.path.insert(0, ".")
from src.ai_engine import AIEngine

async def test_varecha():
    url = "https://varecha.pravda.sk/recepty/poke-miska-s-tuniakom/94253-recept.html"
    print(f"Fetching {url}")
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as http_client:
        r = await http_client.get(url)
    
    if r.encoding is None or r.encoding == "ascii":
        try:
            detected = charset_normalizer.from_bytes(r.content).best()
            if detected:
                r.encoding = str(detected.encoding)
        except Exception:
            r.encoding = "utf-8"
            
    soup = BeautifulSoup(r.text, 'html.parser')
    clean_text = soup.get_text(separator=' ', strip=True)
    
    ai = AIEngine()
    try:
        res = await ai.parse_recipe_to_json(input_data=clean_text, is_image=False)
        print("Success:", res.title)
    except Exception as e:
        print(f"Error caught: {type(e).__name__} - {e}")
        import traceback
        traceback.print_exc()

asyncio.run(test_varecha())
