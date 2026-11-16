# NOVA x Orchestra kit
1. Put this whole folder in a shared Google Drive folder named NOVA-Orchestra.
2. Open NOVA_Orchestra_Lab.ipynb in Colab and run cells 1-3.
3. Local run: `python3 payment_status_copilot.py results.json && python3 score.py results.json data/answer_key.json`
4. Read NOVA_Action_Plan.md first (what is tested, what is not).
Standard library only for the engine. Charts need matplotlib. Everything is fictional data. Nothing sends email.

## Web app (the prototype for the demo video)
`python3 webapp/server.py` then open http://127.0.0.1:8790  (localhost only, standard library only)
Tabs: Reviewer board (approve/edit/reject, logged to reviewer_decisions.jsonl), Try a ticket, Stuck-invoice radar, Proactive notices, Red-team tests, How it stays safe.
For Thursday's new tickets: `TICKETS_FILE=data/new_tickets.json python3 webapp/server.py`


## NEW: AI (Gemini) + redesigned site
1. `cp .env.example .env` and paste the Gemini key (never commit `.env`, never show it in the video).
2. `python3 test_ai_layer.py` -> expect ALL PASS (offline tests of the AI layer).
3. `python3 eval_ai.py` -> the first LIVE Gemini check. This was NOT run by whoever built the kit (their network blocked Google). Report what it prints.
4. `python3 webapp/server.py` -> http://127.0.0.1:8790 . Header should say "AI on".
5. Branding: put a logo at `webapp/brand/logo.svg` and edit colors in `webapp/theme.css`.
Full team guide: see the "NOVA x Orchestra: Team Guide" doc.
