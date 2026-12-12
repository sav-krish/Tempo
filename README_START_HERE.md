# NOVA x Orchestra kit
1. Put this whole folder in a shared Google Drive folder named NOVA-Orchestra.
2. Open NOVA_Orchestra_Lab.ipynb in Colab and run cells 1-3.
3. Local run: `python3 payment_status_copilot.py results.json && python3 score.py results.json data/answer_key.json`
4. Read NOVA_Action_Plan.md first (what is tested, what is not).
Standard library only for the engine. Charts need matplotlib. Everything is fictional data. Nothing sends email.

## Site and Video Demo
Link to site: https://lnkd.in/gDab29Rr
Site demo: https://youtu.be/fdtCtX1EjsM 

## Web app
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


## NEW (Nov 16): roles, automations, help
- **Three pages:** `/` (choose who you are), `/vendor` (a vendor sees only their own invoices), `/team` (Orchestra employees: everything).
- **Passwords when hosted:** `APP_PASSWORD` = team (everything). Optional `VENDOR_PASSWORD` = vendor page only; the server refuses team pages and data to it.
- **Automations:** `python3 automations.py run` builds daily approver reminders, new-invoice alerts and vendor stage updates into `outbox/<date>/` as drafts. It never sends.
  `.github/workflows/daily-reminders.yml` runs it every weekday 8 AM Central; download the drafts from the run page in the Actions tab.
- **Help assistant:** answers only from `webapp/faq.json` and the records. Edit that file to change the answers.
- **Tests:** `python3 test_ai_layer.py` and `python3 test_automations.py` should both end with ALL PASS.
- Vendor notification sign-ups are stored in `.state/` and reset when a free Render instance restarts.


## NEW (Nov 16, evening): Tempo, sign-in with Supabase
- The product is now called **Tempo**. Help is the robot button at the bottom right.
- **Sign-in:** set `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` (in `.env` locally, in Render's Environment when hosted) and every page asks people to sign in at `/login`.
  Without those two settings the site runs as before (open on your laptop, or the shared `APP_PASSWORD` when hosted).
- **Accounts:** `python3 setup_supabase.py` (laptop only, needs `SUPABASE_SECRET_KEY` in `.env`) creates one login per active employee and one per vendor. Everyone uses the `DEMO_PASSWORD` it saves in `.env`. `logins.csv` lists the emails and roles.
- **Who sees what** (enforced by the server, from the records): Finance staff see everything; any other employee sees only the invoices waiting on them; a vendor sees only their own invoices.
- Also set `SECRET` to any long random text on Render so people stay signed in when the server restarts.
- **Font:** Orchestra uses Degular, which is a licensed font. Put `Degular-Regular.woff2`, `Degular-Semibold.woff2` and `Degular-Bold.woff2` in `webapp/fonts/` and the site uses them; until then it falls back to Inter.
- **Tests:** `python3 test_auth.py` should end with ALL PASS.

- **Approving:** an approver approves their own invoices on "My approvals". The invoice becomes Approved everywhere in Tempo straight away (approver, Finance, the vendor's page, and the email about it gets a new drafted reply). Approvals are logged with who and when in `.state/approvals.jsonl`; the data pack CSV files are never rewritten. The log resets when a free Render instance restarts.
- **Employees outside Finance** also get "My emails" (emails they sent, are copied on, or that are about their invoices) with the verdict, drafted reply and proof, read-only.
- The helper is called **Mozart** (robot button, bottom right).
- The landing page (`/`) now holds the sign-in itself; `/login` shows the same page.

- **AI (Gemini) in every email:** opening an email makes one Gemini call that summarises it, flags risks (each flag must quote the email) and writes the reply. The reply is used only if every date, number and reference matches the record-built draft; otherwise the standard wording stays. Models are tried in order (`gemini-flash-lite-latest` first) and a model that is out of quota or overloaded is skipped. Results → "Test Gemini now" shows whether it is answering.
- **Approve and queue to send:** Finance approves (or edits, then approves) a reply; a human edit is fact-checked too. Approved replies appear under Automations, ready to send. Tempo never sends email itself.

- **Sending:** Finance presses **Approve and send** (or Send in the outbox). The message is always delivered inside Tempo: the vendor sees it under Messages on their page. It also goes out by email when these are set on the server: `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASS`, `MAIL_FROM`. The sample addresses end in `.example` and cannot receive mail, so for a demo also set `MAIL_TEST_TO=you@yourmail.com` and every email goes to that inbox. Tempo never sends anything by itself.
- **Mozart for everyone:** staff and vendors both have Mozart (bottom right). Vendors get vendor answers and can only look up their own invoices. Asking Mozart for "the tour" replays the welcome tour.
- **Welcome tour:** shown the first time each account signs in, with a different tour for vendors, employees and Finance.
- **Speed:** the stylesheet and script are cached by the browser, and `.github/workflows/keep-awake.yml` opens the site every 10 minutes so the free Render instance does not go to sleep.

## NEW (Nov 17): New ticket, Lookup, sign-in pluck
- **New ticket** (Finance): paste an email, or upload a ticket file in the data-pack format (Thursday's batch works as-is). Each ticket is classified on the spot (sender, invoice, risk check, decision, time taken) and joins the inbox, where Gemini writes the reply and it can be approved and sent. Uploading the same file twice does not duplicate tickets.
- **Lookup** (Finance): search any invoice (messy numbers work), vendor name or contact email and see the full record: approver, payments, runs, why it has its status, what the vendor is told, and the emails about it. Every ticket has "Check it yourself in Lookup".
- **Sign-in:** after a correct password, a short animation plucks the strings (a chord for staff, a single string for vendors) with a quiet plucked sound made in the browser. Click to skip; turned off for people who turn off motion.

## NEW (Nov 18): live data, threads, documents
- **Connections** (Finance): Tempo reads Zendesk (emails) and NetSuite (invoices, approvals, payments, runs) every `SYNC_MINUTES` (default 5). Set on Render:
  - Zendesk: `ZENDESK_SUBDOMAIN`, `ZENDESK_EMAIL`, `ZENDESK_API_TOKEN` (optional `ZENDESK_GROUP_ID` for the AP group only)
  - NetSuite: `NETSUITE_ACCOUNT` plus `NETSUITE_TOKEN` (OAuth 2.0) or `NETSUITE_CONSUMER_KEY`, `NETSUITE_CONSUMER_SECRET`, `NETSUITE_TOKEN_ID`, `NETSUITE_TOKEN_SECRET`. The SuiteQL is in `connectors.py`; if Orchestra's custom fields differ, put corrected queries in a JSON file named by `NETSUITE_QUERIES_FILE`.
  - Middleware (Celigo or any other): set `SYNC_KEY`, then POST records in the data-pack format to `/api/sync/push` with the header `X-Tempo-Key`.
  Without these, Tempo runs on the sample data pack, as before.
- **Replies land in the sender's inbox:** a reply to an email that came from Zendesk is posted on that same Zendesk ticket, so the sender gets it in their thread. Otherwise it goes by email (SMTP settings above). Approvals made in Tempo are written back to the NetSuite bill.
- **Automatic answers** (off by default, Automations): status questions about paid, sent, scheduled or approved invoices, from a contact on file, with every fact matching the records and nothing flagged. Everything else waits for a person.
- **Who has what:** seniors (titles like Chief, Director, Manager, Lead) get fraud, threats, executive-copied and missing-money emails; routine emails are split evenly between AP specialists. Reassign from any email.
- **Threads:** one conversation per invoice, email or vendor, with the facts from the records and the approver added. `@First Last` brings someone in. Slack: set `SLACK_WEBHOOK_URL` to mirror messages, and `SLACK_SIGNING_SECRET` for the `/tempo` slash command (Request URL: `<site>/api/slack/command`).
- **Documents:** each vendor's required documents (W-9, W-8BEN-E, bank letter, VAT, California 590) from where they are based and how they are paid; rules in `webapp/documents.json`. Vendors upload on their page (up to 50 MB, streamed to disk); Finance accepts or sends back, and asks for everything missing in one message. Files are kept in `STATE_DIR/docs`, so on the free Render plan they reset on restart: attach a Render disk and point `STATE_DIR` at it to keep them.
- **Tests:** `test_connectors.py`, `test_threads.py`, `test_documents.py` (plus the earlier three) should each end with ALL PASS.

## NEW (Nov 18, later): one password, thread alerts, connect from Tempo
- **Password:** everyone signs in to their own account, with their own email on file (staff or vendor contact), and the password `Tempo` (any capitals). Tempo checks it itself, so Supabase's 6-character minimum does not apply, and Supabase passwords still work too. Change it with `SIGNIN_PASSWORD`, or set `SIGNIN_PASSWORD=off` to require each person's own Supabase password. Separately, for testing, there are three demo accounts with the password `demo`: `finance` (the Finance workspace), `employee` (an employee who approves invoices) and `vendor` (a vendor's page), listed on the sign-in page. The older demo login, username `Tempo`, password `Test`, still works (the "Testing Tempo?" button on the sign-in page); `DEMO_LOGIN=off` removes it.
- **Thread alerts:** when someone replies in a thread you are in, a pop-up appears with a soft pluck, the tab title shows the unread count, and (if you allow it on the Threads page) a desktop alert appears when Tempo is in the background.
- **Connections:** every card has How to connect (the clicks in Zendesk, NetSuite, Slack, your mail provider, Google AI Studio, or the middleware) and a form. Finance enters the values, presses Save and connect, then Test. Secrets are never shown again. Saved values live in `STATE_DIR/connections.json`; on the free Render plan that resets on restart, so for anything permanent add the same names under Environment in Render.

## NEW (Nov 18, final): texts, files, cut-offs, Mozart
- **Mozart** (was Harmony) is the helper: "Talk to Mozart" at the bottom right. To use Orchestra's own artwork, add it as `webapp/brand/mozart.png`; until then a drawn version is used. Sign-in now plays a short scene of Mozart bowing the violin.
- **Text messages** (Twilio, under Connections): vendors add and confirm a mobile number, choose their updates, text an invoice number for its status, or text PERSON. STOP works. Incoming texts: point the Twilio number's webhook at `<site>/api/sms/inbound`. Without Twilio the texts show on the vendor's page.
- **Vendor page:** balance still to be paid, amount and record-updated date per invoice, Ask about this invoice (or ask for a person), remittance advice PDF and open-invoices CSV downloads.
- **Replies** end with a yes/no "Was this helpful?" link and the way to reach a person; automatic replies say so. A "no" note becomes a ticket for a person. Requested files (remittance advice, open invoices) are attached, through Zendesk's upload API or by email.
- **Payment calendar:** next run, approve-by time in Central, bank holidays; time to approve for each approver next to the team. Rules live in `webapp/rules.json`.
- **Threads** show who they are waiting on, and offer facts said in them (a PO number) as an update to the record, written to NetSuite when connected.
- **Other systems:** contract records pushed through the middleware (`contracts`) show in the ready-to-pay checklist.
- **AI model:** Gemini by default; set `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY` for any OpenAI-compatible model. Same fact checks either way.
- **Activity log** (Connections): sign-ins, approvals, replies, and every change.
- **Tests:** also `test_sms.py` and `test_replies.py`.

## NEW (Nov 18): OAuth for Zendesk and NetSuite, vendor page redesign
- **Zendesk** retires API tokens (all stop working April 30, 2027). Connect with OAuth: create a confidential OAuth client named Tempo, add the redirect URL shown on the Connections tab, enter the subdomain, client ID and secret, then press **Sign in with Zendesk**. Settings: `ZENDESK_CLIENT_ID`, `ZENDESK_CLIENT_SECRET` (or paste `ZENDESK_OAUTH_TOKEN` / `ZENDESK_REFRESH_TOKEN`).
- **NetSuite** blocks new token-based integrations from 2027.1. Connect with OAuth 2.0 machine to machine: `NETSUITE_ACCOUNT`, `NETSUITE_CLIENT_ID`, `NETSUITE_CERT_ID`, `NETSUITE_PRIVATE_KEY` (the PEM; `\n` escapes are fine). Tempo signs a PS256 JWT and renews the 60-minute token itself; nothing extra to install.
- **Vendor page:** one summary strip (balance and stage counts that filter), tabs for Invoices, Messages, Documents and Updates, and invoices as a table that opens per row.
