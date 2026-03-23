#!/usr/bin/env python3
"""Manual OAuth PKCE auth for Claude CLI - bypasses the Ink TUI.

Usage:
  1. Run: python3 manual_auth.py
  2. Visit the URL it prints
  3. Authorize in browser
  4. Copy the code from the redirect page
  5. Run: python3 manual_auth.py --code YOUR_CODE_HERE
"""
import hashlib, base64, secrets, json, sys, os, urllib.request, urllib.parse

STATE_FILE = "/tmp/claude-pkce-state.json"
CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
REDIRECT_URI = "https://platform.claude.com/oauth/code/callback"
TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
SCOPES = "org:create_api_key user:profile user:inference user:sessions:claude_code user:mcp_servers"

def generate_pkce():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).rstrip(b"=").decode()
    state = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    return verifier, challenge, state

def step1():
    verifier, challenge, state = generate_pkce()
    # Save verifier for step 2
    with open(STATE_FILE, "w") as f:
        json.dump({"verifier": verifier, "state": state}, f)

    params = urllib.parse.urlencode({
        "code": "true",
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    })
    url = f"https://claude.ai/oauth/authorize?{params}"
    print(f"\n=== STEP 1: Visit this URL and authorize ===\n")
    print(url)
    print(f"\n=== Then run: python3 manual_auth.py --code PASTE_CODE_HERE ===\n")

def step2(code):
    if not os.path.exists(STATE_FILE):
        print("ERROR: Run step 1 first (python3 manual_auth.py)")
        sys.exit(1)

    with open(STATE_FILE) as f:
        saved = json.load(f)

    body = json.dumps({
        "grant_type": "authorization_code",
        "client_id": CLIENT_ID,
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "code_verifier": saved["verifier"],
        "state": saved["state"],
    }).encode()

    req = urllib.request.Request(TOKEN_URL, data=body, headers={
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
    })

    try:
        with urllib.request.urlopen(req) as resp:
            token_data = json.loads(resp.read())

        print(f"\n=== AUTH SUCCESS ===")
        print(f"Access token: {token_data.get('access_token', 'N/A')[:20]}...")

        # Write to Claude CLI credentials location
        claude_dir = os.path.expanduser("~/.claude")
        os.makedirs(claude_dir, exist_ok=True)

        cred_path = os.path.join(claude_dir, ".credentials.json")
        with open(cred_path, "w") as f:
            json.dump(token_data, f, indent=2)
        os.chmod(cred_path, 0o600)

        print(f"Credentials written to {cred_path}")
        print("Try: claude auth status")

        os.remove(STATE_FILE)
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"ERROR {e.code}: {body}")
    except Exception as e:
        print(f"ERROR: {e}")

if __name__ == "__main__":
    if "--code" in sys.argv:
        idx = sys.argv.index("--code")
        if idx + 1 < len(sys.argv):
            step2(sys.argv[idx + 1])
        else:
            print("Usage: python3 manual_auth.py --code YOUR_CODE")
    else:
        step1()
