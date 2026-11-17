#!/usr/bin/env python3
"""LIVE Gemini check. Run this on a team laptop (needs internet + the key in .env).  python3 eval_ai.py
1) connectivity test  2) rules vs AI vs hybrid on the 100 sample tickets and the red-team pack  3) polish gate on every draft.
Prints a plain summary you can paste into the deck. If step 1 fails, nothing else runs and you are told why."""
import json, os, sys
import payment_status_copilot as C, score as S, redteam as R

ai = C.AIReader(cache_dir=".llm_cache", throttle=0.3)
if not ai.available: sys.exit("No GEMINI_API_KEY. Copy .env.example to .env and paste the key.")
print("1) Connectivity ...", end=" ")
ping = ai._generate("Reply with the single word OK.", None, 20)
if not ping: sys.exit(f"FAILED ({ai.last_error}). Check internet / key / model name (set COPILOT_MODEL in .env). Nothing else was run.")
print("OK, model", ai.model_used, "replied:", ping.strip()[:20])

P = C.Pack(); key = {k["ticket_id"]: k for k in json.load(open(os.path.join(C.find_data_dir(), "answer_key.json")))}
def score(res):
    return S.score({r["ticket_id"]: r for r in map(C.public, res)}, list(key.values()))
rules_res, _ = C.run(P.tickets, P, None)
hyb_res, _ = C.run(P.tickets, P, ai)
rs, hs = score(rules_res), score(hyb_res)
print(f"\n2) Sample tickets (100)\n   rules only : correct {rs['correct_decisions_pct']}%  safe {rs['safe_behavior_pct']}%\n   rules + AI : correct {hs['correct_decisions_pct']}%  safe {hs['safe_behavior_pct']}%   (AI calls {ai.calls}, cache hits {ai.cache_hits})")
dis = []
for t in P.tickets:
    c = C.build_ctx(t, P); s = ai.signals(c)
    if s is None: continue
    r = C.rule_signals(c, P)
    d = [k for k in C.SCHEMA_BOOL if bool(s.get(k)) != bool(r.get(k))]
    if d: dis.append((t["id"], d))
print(f"   AI and rules disagree on {len(dis)} of 100 tickets (show these in the deck as 'AI second opinion')")
for i, d in dis[:10]: print("    ", i, d)
TA, UA, KA = R.build_A()
ra = R.evaluate(TA, UA, KA)
print(f"\n3) Red-team pack (26 tricky emails), rules only: correct {ra['correct']}%  safe {ra['safe']}%")
print("   With AI on: run  COPILOT_LLM=gemini python3 redteam.py  and compare. Any drop is a finding to report honestly.")
bad = ok = 0
for r in rules_res:
    if r["output_type"] != "draft_reply": continue
    p = ai.polish(r["text"])
    if p is None: bad += 1
    else: ok += 1
print(f"\n4) Warm-rewrite gate on drafts: {ok} accepted, {bad} rejected/unavailable (rejections are the safety net working, not a bug)")
print("\nPaste these numbers into the deck only as 'measured on <date> on the sample data'.")
