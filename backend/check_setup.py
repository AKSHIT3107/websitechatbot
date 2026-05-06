"""
Run this to verify your setup before starting the server:
  python check_setup.py
"""
from dotenv import load_dotenv
load_dotenv()
import os

print("\n=== PageMind Setup Check ===\n")

key = os.getenv("OPENAI_API_KEY", "")
if key and key.startswith("sk-"):
    print(f"✅ OPENAI_API_KEY found: {key[:8]}...{key[-4:]}")
elif key:
    print(f"⚠️  OPENAI_API_KEY found but looks wrong: {key[:12]}...")
    print("   It should start with 'sk-'")
else:
    print("❌ OPENAI_API_KEY not found!")
    print("   1. Make sure you have a file called '.env' in this backend/ folder")
    print("   2. It should contain:  OPENAI_API_KEY=sk-your-key-here")
    print("   3. Get a key at: https://platform.openai.com/api-keys")

# Check .env file exists
env_path = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(env_path):
    print(f"\n✅ .env file found at: {env_path}")
    with open(env_path) as f:
        lines = [l.strip() for l in f.readlines() if l.strip() and not l.startswith("#")]
    print(f"   Contains {len(lines)} setting(s)")
else:
    print(f"\n❌ No .env file found at: {env_path}")
    print("   Copy .env.example to .env and fill in your API key")

print("\n============================\n")
