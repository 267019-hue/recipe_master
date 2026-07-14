import sys
from unittest.mock import MagicMock

# Add src to path
sys.path.append(".")

# Mock dependencies to avoid import errors
import google.generativeai as genai
genai.GenerativeModel = MagicMock()

from src.ai_engine import AIEngine

def test_clean_sql_response():
    print("--- Testing clean_sql_response ---")
    engine = AIEngine() # This will trigger __init__ and mock models
    
    test_cases = [
        {
            "input": "SELECT * FROM recipes LIMIT 5",
            "expected": "SELECT * FROM recipes LIMIT 5",
            "desc": "Clean SQL"
        },
        {
            "input": "```sql\nSELECT * FROM recipes LIMIT 5\n```",
            "expected": "SELECT * FROM recipes LIMIT 5",
            "desc": "Markdown SQL"
        },
        {
            "input": "I will now generate the query. SELECT * FROM recipes LIMIT 5",
            "expected": "SELECT * FROM recipes LIMIT 5",
            "desc": "Leading text (CoT)"
        },
        {
            "input": "Here is the result:\n\nSELECT * FROM recipes LIMIT 5\n\nHope this helps!",
            "expected": "SELECT * FROM recipes LIMIT 5\n\nHope this helps!",
            "desc": "Surrounded text"
        },
        {
            "input": "No sql here, just chat",
            "expected": "No sql here, just chat",
            "desc": "No SELECT present"
        }
    ]

    all_passed = True
    for case in test_cases:
        result = engine.clean_sql_response(case["input"])
        passed = result == case["expected"]
        print(f"{case['desc']}: {'PASSED' if passed else 'FAILED'}")
        if not passed:
            print(f"  Expected: {repr(case['expected'])}")
            print(f"  Got:      {repr(result)}")
            all_passed = False

    if all_passed:
        print("\nRESULT: clean_sql_response verification SUCCESSFUL! ✅")
    else:
        print("\nRESULT: clean_sql_response verification FAILED! ❌")

if __name__ == "__main__":
    # Mock API key to avoid ValueError in __init__
    import os
    os.environ["AI_API_KEY"] = "mock_key"
    try:
        test_clean_sql_response()
    except Exception as e:
        print(f"Verification failed with error: {e}")
        import traceback
        traceback.print_exc()
