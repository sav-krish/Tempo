# NOVA x Orchestra: what we do, what we built, what we present
Prepared Sun Nov 15. Snapshot date in the data: Fri Nov 13, 2026. Deadline: deck (pptx) Thu Nov 19, 11:59 PM CT. Finals Fri Dec 4.

## 1. The goal, stated correctly
Your read is mostly right, with two corrections that will make the pitch sharper.
- **The gap is payment-status visibility, not ticket tracking.** Zendesk already tracks tickets. Vendors and employees cannot see where a payment is, so they email; each email needs a slow manual lookup across Zendesk/NetSuite/payment runs; the delay causes follow-ups (median first reply >1.5 days, >25% of AP tickets get a follow-up).
- **"Missing code" means accounting coding, not software.** Some invoices stall because of missing approvals, coding, POs or vendor setup. Our tool cannot fix those (it may never edit records). It detects them, answers honestly with no promised date, and tells a person exactly who must unblock the invoice. The process fix is our recommendation.

One-line goal: **make every payment status answerable in seconds from verified records, prevent the repeat emails, and surface the stuck invoices behind them.**

## 2. What the data says (all recomputed this session)
- 100 tickets: **55 draft replies, 27 need a person, 18 need nothing** (no-reply senders, machine notices, duplicates, misroutes, thank-yous).
- 47 of the 100 are plain status questions already answerable from the records (paid, released, scheduled, approved, or multi-invoice).
- Root cause in the bills table: **295 bills ($2.65M) stuck in Pending Approval / Pending PO.** Median wait 22 days; 217 older than 14 days; **88 ($0.81M) already past due.** 10 approvers hold them; the top 5 hold 63%.
- 400 approved bills sit on no payment run (the "5 to 10 business days" bucket); 455 are scheduled on the Nov 19 and Nov 25 runs (Thanksgiving shift).
- Record hygiene: 2 bills "Paid In Full" with no payment, 3 invoice numbers shared across vendors, 3 settled card payments leaving bills Open, 3 returned payments.
- Intake gap: 2 of the 3 stuck-before-NetSuite invoices in the tickets sit on linked intake tickets "waiting on coding before entry". Vendors chase invoices Orchestra has not entered yet.

## 3. What is built (files in the kit)
| File | What it does | Tested how |
|---|---|---|
| `payment_status_copilot.py` | Reads each ticket, looks up bill/payment/run/approver, applies the README's order of checks, writes a draft or internal note, validates it. Never sends. | 100/100 tickets: 100% correct decisions, 100% safe (score.py) |
| `redteam.py` | 26 adversarial tickets + ~390 synthetic tickets (expected answer taken from each bill's own record) + LLM-safeguard tests | 100% on all; also mutation-tested: deliberately broken engines fail it |
| `stuck_invoice_radar.py` | Stuck bills by approver, age, amount; nudge digest; 2 charts | Reproduces the numbers above |
| `NOVA_Orchestra_Lab.ipynb` | Shared Colab: run, score, red-team, radar, Thursday run, demo cell for the video | Cells executed locally; not run in Colab itself |
| `triage_api.py`, `handoff/` | Local read-only API, docker-compose, n8n workflow | API tested. **docker-compose and n8n workflow are untested** (no Docker/n8n here) |

**Read this before presenting any number.**
- The 100% is **in-sample**: the engine was built while looking at these 100 tickets. Say so on the evidence slide. Thursday's ~30 new tickets are the real test; there is no answer key for them, so check them by eye.
- The red-team expectations are ours (from the README rules), not Orchestra's answer key. The synthetic test checks lookups and wording variety, not new kinds of requests.
- The engine currently **reads language with rules, not an AI model.** The optional LLM layer is written (strict JSON schema, redaction, cache, rules fallback) but **has not been run against a live API.** Run it on the 100 + red-team before claiming "AI reads the ticket". The rubric gives 25 points for "uses AI meaningfully", so this is the top build priority.
- The earlier `payment_status_copilot.py` from your previous chat is not in this workspace; this is a rebuilt version.

## 4. Cybersecurity controls (build in, then show on the safety slide)
| Risk | Control | Status |
|---|---|---|
| Prompt injection in emails | Email text is untrusted data. LLM has no tools, returns only schema-checked booleans; bad JSON is discarded; the LLM can raise a fraud flag but cannot suppress a request or hide one. Facts never come from the LLM. | Safeguards unit-tested; injection tickets pass (rules path). Live LLM untested |
| Bank-change fraud, lookalike domains, phishing links | Flag + internal note, no reply, verify by callback to the number on file; lookalike-domain and sign-in-link checks | Tested (3/3 practice + 4 adversarial) |
| Bank data leakage | Redact long digit strings before any LLM call; validator rejects bank wording and long digit strings in outputs | Tested |
| Invented facts | Validator: every date/reference in a draft must exist in the records; amounts never appear; failure downgrades the draft to a human note | Tested (also catches a deliberately broken engine) |
| Wrong recipient / disclosure | Authorized contact or active employee only; vendor A cannot see vendor B's invoice; inactive employees get a note | Tested |
| Automation overreach | Read-only data access; outputs are drafts/notes; no send step; a person approves everything | By design |
| Secrets | API keys in Colab Secrets or a `.env` that is never committed; no keys in video; no public share links to data | Process: check the video before upload |
| Audit | `results_audit.jsonl`: ticket id, rule fired, record ids used, validator result. Add reviewer decision in production; override rate = KPI | Audit log built; reviewer column is a spreadsheet step |

## 5. Colab vs automation tool (decision)
- **Colab = the lab.** Shared Drive folder, everyone runs their own copy, own API key in Secrets. NotebookLM cannot run code; use it only for reading the case packet and Q&A prep.
- **n8n (self-hosted) or Activepieces = the "Orchestra can run it" layer.** n8n is source-available, not OSI open source (say "self-hostable"); Activepieces Community is MIT. Have a teammate read each repo's LICENSE before the deck makes any license claim. Both run 100 tickets at no per-run cost when self-hosted.
- Keep the demo on localhost. If n8n is not working by Wed's workshop, record the video from the Colab demo cell and label n8n "proposed, not built".
- Ask on Tuesday whether the "Stretch level" in Orchestra's original technical case brief is scored, and which automation tools Orchestra allows. We have not seen that brief.

## 6. Roadmap
| When | Do | Owner |
|---|---|---|
| Sun 11/15 | Share the kit in one Drive folder; everyone runs notebook cells 1-3; assign roles; list Tuesday questions | All |
| Mon 11/16 | Run the LLM layer on the 100 + red-team (cell 6); compare to rules; add 10 more adversarial tickets; start diagnosis slides from the radar charts; build a reviewer-board sheet (lane, draft, evidence, approve/edit/reject) | Builder, Analyst |
| Tue 11/17 | One of you attends the 4:00-5:00 PM CT Q&A (required); update business case with answers | Rep + Strategist |
| Wed 11/18 | Bring working tool + draft deck to the 7 PM workshop. Freeze the engine after; bug fixes only | All |
| Thu 11/19 | Morning: run the ~30 new tickets (cell 4), log every failure and fix only real bugs. Pick ONE ticket for the video (a scheduled run or a multi-invoice ticket with one pending is clearest). Record 60 s max from the real tool. Submit pptx before 11:59 PM CT; test that the video link opens without permission | All |
| Nov 20 - Dec 3 | Rehearse 10 minutes + 5 Q&A; everyone presents | All |

## 7. Deck (10 minutes, rubric points in brackets)
1. Executive summary (0:20)
2. Diagnosis: the loop, the 295 stuck bills, why status lookups come first [20] (1:30)
3. Architecture: AI reads language, rules do facts, validator checks, person approves [25] (1:30)
4. Video, one new Nov 19 ticket (1:00)
5. Evidence: first pass vs tuned, in-sample caveat, Thursday results, red-team, failures, built vs proposed [20] (1:30)
6. Safety and security controls [20] (1:00)
7. Value and rollout: shadow mode, then Zendesk assist, then NetSuite; KPIs: fabricated dates (target 0), fraud recall, override rate, time to first reply [25] (1:45)
8. Fewer tickets: proactive paid/scheduled notices, vendor status view, approver dashboard, required invoice field at intake, record cleanup [25] (1:00)
9. Close (0:25)

Time saved = status tickets per month x (current minutes per lookup - review minutes per draft). The packet gives only "roughly one in five AP tickets" and 2,000-2,300 tickets a month (AP and AR combined); everything else is an assumption, so label each one.

## 8. Questions for Tuesday
1. AP vs AR split of the 2,000-2,300 tickets, and minutes per status lookup?
2. Do vendors get any remittance or payment notice today?
3. Is "5 to 10 business days" policy or habit?
4. Who chases approvers, and is there an SLA?
5. How are bank changes verified today?
6. What does the NetSuite upgrade change; what can Zendesk do (apps, triggers, private notes)?
7. Which automation tools may we assume? Is the Stretch level scored?

## 9. Ways to stand out
Stuck-invoice radar (fixes the cause, not the email); proactive notice mode (run the same engine on bills so vendors hear first; mark sending as proposed); red-team pack Orchestra can rerun after any change; an honest failure slide.
