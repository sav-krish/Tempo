#!/usr/bin/env python3
"""Builds the presenter guide (docs/deck/guide.html). Edit SLIDES below, then:  python3 docs/deck/guide.py"""
import html, os

from pptx import Presentation

HERE = os.path.dirname(os.path.abspath(__file__))
DECK = os.path.join(HERE, "..", "Team_Harmony_Tempo_Final_Deck.pptx")
PEOPLE = {"Sai": "Slides 1–6 · Diagnose", "Shira": "Slides 7–8 · Solution", "Krish": "Slides 9–11 · Video and testing", "Sharanya": "Slides 12–17 · Recommend"}
# What to do on each slide; what to say is read from the deck's speaker notes, so the two never drift apart.
DO = {1: "Stand centre; the team stands in speaking order.", 2: "Ten seconds. Don’t read the boxes.", 3: "Point to the dark Solution box, then Impact.",
      4: "Pause on 15 min: it’s Orchestra’s own number.", 5: "Point at the dark 57 bar.", 6: "Read one quote word for word. Hand to Shira.",
      7: "One sentence per column.", 8: "Trace the six steps left to right. Hand to Krish.", 9: "Click the video to play it. Exactly one minute.",
      10: "Say the limits out loud; judges reward honesty.", 11: "Point at the Competition rules box. Hand to Sharanya.",
      12: "Say “assumed” about the $70K.", 13: "Ten seconds; let the screenshots speak.", 14: "Walk the four boxes left to right.",
      15: "Name only the two High rows.", 16: "Slow down on the last line.", 17: "Look at the judges, not the slide.", 18: "Leave this slide up for Q&amp;A."}
SLIDES = []
for n, sl in enumerate(Presentation(DECK).slides, 1):
    if n > 18: break
    head, _, say = sl.notes_slide.notes_text_frame.text.partition("\n\n")
    who, _, t = head.partition(" · ")
    SLIDES.append((n, who, t, html.escape(say), DO.get(n, "")))
VIDEO = [
 ("Before", "Get the ticket", "Download one <b>new</b> ticket from Orchestra’s November 19 release. Write its number on slide 9 (“Nov 19 ticket # ___”)."),
 ("0:00", "Sign in", "nova-x-orchestra.onrender.com → <b>I work at Orchestra</b> → username <b>Tempo</b>, password <b>Test</b>. Skip the intro if it plays."),
 ("0:08", "Bring the ticket in", "Click <b>New ticket</b> → <b>Upload a ticket file</b> and choose the Nov 19 file (or paste its sender, subject and message). Press <b>Classify this ticket</b>."),
 ("0:15", "The decision", "Point the cursor at the verdict, the matched vendor and invoice, and the risk check. Say: “Under a second, from the records.”"),
 ("0:30", "The proof", "Scroll to <b>How we know</b>: each fact in the reply ticks against NetSuite. Then <b>What the AI read</b>."),
 ("0:45", "The reply", "Show the drafted reply and the <b>Approve and send</b> button: “A person approves; nothing leaves on its own.”"),
 ("0:55", "End", "Stop on the reply with its proof. Trim to 60 seconds. Insert it on slide 9: <b>Insert → Video → This Device</b>, set to play on click."),
]
QA = [("Does anything go out without a person?", "Krish", "Only verified status answers, only if Finance switches it on. They say they’re automatic and offer a person."),
      ("What if the AI is wrong?", "Krish", "The AI doesn’t decide; the records do. If its wording changes one fact, it’s thrown away."),
      ("Is it really connected to Zendesk and NetSuite?", "Shira", "Built to their real APIs and tested against stand-ins. Going live is a sign-in: OAuth for both."),
      ("Why not buy Celigo’s connector?", "Shira", "It copies records; it doesn’t read an email, check a fact or answer the vendor. Celigo can be the pipe into Tempo."),
      ("Where does $259K come from?", "Sharanya", "595 hours a month is 3.7 people, times an assumed $70K loaded cost. Swap in your own figure."),
      ("How do vendors sign in for real?", "Sai", "For the demo, a shared login. In production, one-time email links or SSO, whichever Orchestra prefers."),
      ("Incentives?", "Sharanya", "Yes, tied to time to close, which Tempo already shows each approver, not to ticket counts."),
      ("What’s next after the pilot?", "Sai", "A weekly audit with a stronger model, record updates from Slack channels, and the AR side.")]

e = html.escape
rows = "".join(f'''<div class="sl"><img src="thumbs/s-{n:02d}.png"><div><div class="meta"><b>Slide {n}</b> · {who} · {t}</div><p class="say">{say}</p><p class="do">{do}</p></div></div>''' for n, who, t, say, do in SLIDES)
demo = "".join(f'<tr><td class="t">{t}</td><td><b>{h}</b><br>{d}</td></tr>' for t, h, d in VIDEO)
qa = "".join(f"<tr><td><b>{e(q)}</b></td><td>{w}</td><td>{e(a)}</td></tr>" for q, w, a in QA)
team = "".join(f"<div class='p'><b>{k}</b><span>{v}</span></div>" for k, v in PEOPLE.items())
doc = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Team Harmony · Presenter guide</title><style>
@page{{size:Letter;margin:.55in .6in}}*{{box-sizing:border-box}}body{{font:10.4pt/1.45 Inter,sans-serif;color:#1d2410;margin:0}}
.cover{{background:#26330f;color:#eaf6df;border-radius:16px;padding:30px 32px;margin-bottom:18px}}.cover h1{{font:800 28pt/1.05 "Inter Display";margin:6px 0 8px}}.cover p{{color:#c9d8bb;margin:0}}.k{{font-size:8.5pt;letter-spacing:.16em;text-transform:uppercase;color:#a9c494;font-weight:700}}
h2{{font:800 15pt "Inter Display";color:#26330f;margin:22px 0 10px;padding-top:6px;border-top:2px solid #26330f;break-after:avoid}}
.team{{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:14px 0 0}}.p{{background:#2f3d14;border-radius:10px;padding:10px 12px}}.p b{{display:block;color:#fff;font-size:11.5pt}}.p span{{font-size:8.8pt;color:#c9d8bb}}
.sl{{display:grid;grid-template-columns:2.3in 1fr;gap:14px;padding:10px 0;border-bottom:1px solid #dfe3d6;break-inside:avoid}}.sl img{{width:2.3in;border:1px solid #dfe3d6;border-radius:6px}}
.meta{{font-size:9pt;color:#627052;letter-spacing:.03em}}.meta b{{color:#26330f}}.say{{margin:4px 0 4px;font-size:10.3pt}}.do{{margin:0;font-size:9pt;color:#627052}}.do:before{{content:"Do: ";font-weight:700;color:#26330f}}
table{{width:100%;border-collapse:collapse;font-size:9.6pt}}td,th{{padding:7px 8px;border-bottom:1px solid #dfe3d6;vertical-align:top;text-align:left}}th{{font-size:8.5pt;letter-spacing:.1em;text-transform:uppercase;color:#627052}}td.t{{width:.75in;font-weight:700;color:#26330f}}tr{{break-inside:avoid}}
ul{{margin:4px 0 8px;padding-left:18px}}li{{margin:3px 0}}.box{{background:#e7f8d9;border-radius:10px;padding:12px 14px;margin:8px 0}}
</style></head><body>
<div class="cover"><div class="k">Team Harmony · Harmony Consulting · NOVA × Orchestra</div><h1>Presenter guide: Tempo</h1><p>Ten minutes including the one-minute video, then five minutes of Q&amp;A. Everyone presents. Due Thursday, Nov 19, 11:59 PM CT, as one PPTX.</p><div class="team">{team}</div></div>
<div class="box"><b>Demo login, for you and the judges:</b> nova-x-orchestra.onrender.com · username <b>Tempo</b> · password <b>Test</b>. Choose <i>I work at Orchestra</i> for Finance (signs in as Ulla Abernathy), or <i>I’m a vendor</i> for a vendor’s page (Amberline Transcription).</div>
<h2>Slide by slide</h2>{rows}
<h2 style="break-before:page">Recording the one-minute walkthrough (slide 9)</h2><table>{demo}</table>
<h2>Before you submit and present</h2><ul>
<li>Record the walkthrough above and embed it on slide 9 (or paste a link the judges can open). Fill in the Nov 19 ticket number.</li>
<li>Install the free <b>Inter</b> font on the presenting laptop (Google Fonts), or PowerPoint will substitute it.</li>
<li>Open the site five minutes early so the free server is awake.</li>
<li>Scan the QR code on slide 18 with a phone once.</li>
<li>Rehearse the hand-offs: Sai → Shira at 2:00, Shira → Krish at 3:00, Krish → Sharanya at 5:05. Finish by 8:30 to leave slack.</li>
<li>If Orchestra gives you a loaded-cost figure, replace the $70K on slide 12. Appendix slides A–F are for Q&amp;A only.</li></ul>
<h2>Judge questions: who answers</h2><table><tr><th>Question</th><th>Who</th><th>Answer in one breath</th></tr>{qa}</table>
</body></html>'''
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "guide.html"), "w").write(doc)
print("guide.html written")
