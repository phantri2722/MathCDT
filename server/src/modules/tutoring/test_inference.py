import os
import sys
from google import genai
from google.genai import types
from dotenv import load_dotenv
import json

load_dotenv()

# --- Configuration ---
PROMPT_FILE = "server\\src\\modules\\tutoring\\prompts\\system_prompt.txt"
TEST_CASE_FILE = "server\\src\\modules\\tutoring\\test_cases.json"

MAX_TOKENS = 1024
MODEL = "gemini-2.5-flash"

def test_inference(user_input, system_instruction, history=None):
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

    try:
        report = client.models.generate_content(
            model=MODEL,
            contents=[*(history or []), {"role": "user", "parts": [{"text": user_input}]}],
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                max_output_tokens=MAX_TOKENS
            )
        )

        print("\n--- Kết quả phản hồi ---")
        print(report.text)
        return report.text

    except Exception as e:
        print(f"\n--- Thất bại --- \nLỗi: {e}")


def main():
    with open(PROMPT_FILE, "r", encoding="utf-8") as f:
        system_prompt = f.read()

    with open(TEST_CASE_FILE, "r", encoding="utf-8") as f:
        TEST_CASES = json.load(f)

    for TEST_CASE in TEST_CASES:
        # Run the test case
        history = []  # Each case starts a new conversation.
        for turn, step in enumerate([TEST_CASE, *TEST_CASE.get("follow_ups", [])], 1):
            print(f"--- Chạy kiểm tra: {TEST_CASE['id']} | Lượt {turn} ---")
            print(f"Đầu vào: {step['input']}")
            print(f"Kỳ vọng đánh giá: {step['review_expectation']}")
            answer = test_inference(step['input'], system_prompt, history)
            if not answer:
                break  # Do not run a follow-up without the preceding reply.
            history.extend([
                {"role": "user", "parts": [{"text": step['input']}]},
                {"role": "model", "parts": [{"text": answer}]},
            ])

if __name__ == "__main__":
    main()
