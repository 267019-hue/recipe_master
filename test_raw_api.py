import asyncio
import sys
import httpx
from bs4 import BeautifulSoup
import charset_normalizer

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
        # Directly call _call_api to print raw JSON API response
        prompt = "Vráť čistý JSON pre tento recept."
        contents = [{"text": prompt}, {"text": clean_text[:2000]}]  # send part of text
        url_api = f"https://generativelanguage.googleapis.com/v1beta/models/{ai.model_name}:generateContent?key={ai.api_key}"
        payload = {"contents": [{"parts": contents}]}
        
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(url_api, json=payload)
        
        print(f"API HTTP Status: {response.status_code}")
        print(f"API Raw Response: {response.json()}")
        
    except Exception as e:
        print(f"Error: {e}")

asyncio.run(test_varecha())
