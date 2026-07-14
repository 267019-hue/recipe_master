import os
import sys
from unittest.mock import MagicMock, patch

# Add src to path
sys.path.append(".")

# Mock environment variable
os.environ["AI_API_KEY"] = "mock_key"

# Mock google.generativeai
import google.generativeai as genai
genai.GenerativeModel = MagicMock()

from src.ai_engine import AIEngine

def test_analyze_intent_attribute():
    print("--- Testing analyze_intent Attribute ---")
    try:
        engine = AIEngine()
        
        # Setup mock response for the user_model
        mock_response = MagicMock()
        mock_response.text = '{"intent": "get_recipe", "query": "koláč", "confidence": 0.9}'
        engine.user_model.generate_content.return_value = mock_response
        
        # This call previously failed with AttributeError: 'AIEngine' object has no attribute 'model'
        result = engine.analyze_intent("Chcem koláč")
        
        print(f"Intent result: {result}")
        if result.get("intent") == "get_recipe":
            print("analyze_intent test: PASSED")
        else:
            print(f"analyze_intent test: FAILED (Unexpected result: {result})")
            
    except AttributeError as e:
        print(f"analyze_intent test: FAILED (AttributeError: {e})")
    except Exception as e:
        print(f"analyze_intent test: FAILED (Unexpected error: {type(e).__name__}: {e})")

if __name__ == "__main__":
    test_analyze_intent_attribute()
