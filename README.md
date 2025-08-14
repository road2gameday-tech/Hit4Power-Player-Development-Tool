# Hit4Power Player Development Tool (Render Blueprint)

This repo includes a FastAPI app with:
- Multiple instructors (login via email/password)
- Create player with **login code** (auto-generated) and **photo upload**
- Age groups: **7–9, 10–12, 13–15, 16–18, 18+**
- **Clients** view + **My Clients** (starred) tab
- CSV **bulk import**
- Drill Library (upload files or link URLs) and assign drills to a player
- Player dashboard with compact Exit Velocity chart (last 20), Coach Notes (only if shared)
- Coach Notes with "Share with player" and optional "Text player"
- Red theme accents, theme toggle, footer Instagram/Website links
- Render **blueprint** via `render.yaml`

## Local Dev
```bash
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.sample .env
uvicorn app.main:app --reload
```

Visit http://127.0.0.1:8000

## Deploy on Render
- Create a new Blueprint and point it at this repo.
- Render will use `render.yaml` automatically.
- Ensure **PYTHON_VERSION=3.11.9** is set (provided in the blueprint).
- Optional Twilio vars for texting:
  - TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER
