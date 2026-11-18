#!/usr/bin/env python3
"""Builds Team Harmony's final deck as an editable PowerPoint file.
  python3 docs/deck/build_deck.py      ->  docs/Team_Harmony_Tempo_Final_Deck.pptx
Structured to the NOVA Teams Guide: A. Diagnose, B. Build and test, C. Recommend, with the one-minute walkthrough slot,
speaker notes on every slide, and an appendix that maps each rubric criterion to the slides that cover it."""
import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION

HERE = os.path.dirname(os.path.abspath(__file__)); IMG = os.path.join(HERE, "img")
OUT = os.path.join(os.path.dirname(HERE), "Team_Harmony_Tempo_Final_Deck.pptx")
DK, DK2, SAGE, SL, MINT, INK, INK2, LINE, WHITE = "26330F", "2F3D14", "627052", "DFE6D3", "E7F8D9", "1D2410", "4F5946", "D9DFCF", "FFFFFF"
LEAF, WARN, BAD = "BFE3A3", "8A5A00", "A33A2A"
HEAD, BODY = "Inter", "Inter"           # the website’s font (it falls back to Inter when Degular is not installed)
rgb = lambda h: RGBColor.from_string(h)

prs = Presentation(); prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
N = {"n": 0}


def shape(s, x, y, w, h, fill=None, line=None, kind=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12, rot=0, name=None, lw=1.25):
    sh = s.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if kind == MSO_SHAPE.ROUNDED_RECTANGLE: sh.adjustments[0] = radius
    if fill: sh.fill.solid(); sh.fill.fore_color.rgb = rgb(fill)
    else: sh.fill.background()
    if line: sh.line.color.rgb = rgb(line); sh.line.width = Pt(lw)
    else: sh.line.fill.background()
    sh.shadow.inherit = False; sh.rotation = rot
    if name: sh.name = name
    return sh


def text(s, x, y, w, h, runs, size=16, color=INK2, bold=False, font=BODY, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=None, name=None, line=1.1):
    """runs: a string, or a list of paragraphs; each paragraph a string or a list of (text, {opts}) runs."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0; tf.vertical_anchor = anchor
    paras = runs if isinstance(runs, list) else [runs]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); para.alignment = align; para.line_spacing = line
        if spacing: para.space_after = Pt(spacing)
        for t, o in (p if isinstance(p, list) else [(p, {})]):
            r = para.add_run(); r.text = t; f = r.font
            f.size = Pt(o.get("size", size)); f.bold = o.get("bold", bold); f.italic = o.get("italic", False)
            f.color.rgb = rgb(o.get("color", color)); f.name = o.get("font", font)
            if o.get("spc"): r.font._rPr.set("spc", str(o["spc"]))
    if name: tb.name = name
    return tb


def bullets(s, x, y, w, h, items, size=16, color=INK2, bold_lead=True, gap=6, lead_color=None):
    """Each item 'Lead: rest' gets a bold lead. Uses real paragraph bullets."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.space_after = Pt(gap); p.line_spacing = 1.08
        pPr = p._p.get_or_add_pPr(); pPr.set("marL", str(Emu(Inches(0.22)))); pPr.set("indent", str(-Emu(Inches(0.22))))
        from pptx.oxml.ns import qn
        bc = pPr.makeelement(qn("a:buClr"), {}); sc = bc.makeelement(qn("a:srgbClr"), {"val": SAGE}); bc.append(sc); pPr.append(bc)
        pPr.append(pPr.makeelement(qn("a:buFont"), {"typeface": "Arial"})); pPr.append(pPr.makeelement(qn("a:buChar"), {"char": "•"}))
        lead, rest = (it.split(": ", 1) + [""])[:2] if (bold_lead and ": " in it) else ("", it)
        for t, b in ((lead + (": " if lead else ""), True), (rest, False)):
            if not t: continue
            r = p.add_run(); r.text = t; r.font.size = Pt(size); r.font.bold = b; r.font.name = BODY; r.font.color.rgb = rgb((lead_color or DK) if b else color)
    return tb


def new(dark=False, section=""):
    s = prs.slides.add_slide(BLANK); N["n"] += 1
    s.background.fill.solid(); s.background.fill.fore_color.rgb = rgb(DK if dark else WHITE)
    s._section = section; s._dark = dark
    return s


def head(s, kicker, title, w=11.6):
    text(s, 0.6, 0.42, 10, 0.3, [[(kicker.upper(), {"spc": 200})]], size=11, bold=True, color=LEAF if s._dark else SAGE, font=HEAD, name="Kicker")
    text(s, 0.6, 0.72, w, 1.1, title, size=30, bold=True, color="EEF7E6" if s._dark else DK, font=HEAD, name="Title", line=1.0)


def foot(s, label=None):
    c = "8FA27B" if s._dark else "8B9480"
    text(s, 0.6, 7.02, 4, 0.25, [[("TEAM HARMONY", {"bold": True, "spc": 150, "color": LEAF if s._dark else SAGE}), ("  ·  Harmony Consulting", {})]], size=10, color=c, font=HEAD, name="Footer")
    text(s, 4.6, 7.02, 4.2, 0.25, label or s._section, size=10, color=c, align=PP_ALIGN.CENTER, name="Footer section")
    text(s, 11.9, 7.02, 0.83, 0.25, str(N["n"]), size=10, color=c, align=PP_ALIGN.RIGHT, name="Slide number")
    s.shapes.add_picture(os.path.join(IMG, "tempo-mark.png"), Inches(12.42), Inches(0.42), Inches(0.32), Inches(0.32)).name = "Tempo mark"


def notes(s, who, t, say):
    s.notes_slide.notes_text_frame.text = f"{who} · {t}\n\n{say}"


def card(s, x, y, w, h, title=None, body=None, fill=WHITE, line=LINE, tag=None, tcolor=DK, bcolor=INK2, tsize=18, bsize=15, name=None):
    shape(s, x, y, w, h, fill=fill, line=line, radius=0.08, name=name)
    yy = y + 0.22
    if tag: text(s, x + 0.25, yy, w - 0.5, 0.25, [[(tag.upper(), {"spc": 150})]], size=10, bold=True, color=LEAF if fill == DK else SAGE, font=HEAD); yy += 0.32
    if title: text(s, x + 0.25, yy, w - 0.5, 0.45, title, size=tsize, bold=True, color=tcolor, font=HEAD); yy += 0.5
    if body:
        if isinstance(body, list): bullets(s, x + 0.25, yy, w - 0.5, h - (yy - y) - 0.15, body, size=bsize, color=bcolor, lead_color=WHITE if fill == DK else None)
        else: text(s, x + 0.25, yy, w - 0.5, h - (yy - y) - 0.15, body, size=bsize, color=bcolor, line=1.12)


def stat(s, x, y, w, h, big, label, dark=False, bigsize=40):
    shape(s, x, y, w, h, fill=DK if dark else MINT, line=None if dark else "CFE8BD", radius=0.08)
    if len(big) > 7: bigsize = min(bigsize, 30)
    text(s, x + 0.3, y + 0.28, w - 0.5, 0.8, big, size=bigsize, bold=True, color=WHITE if dark else DK, font=HEAD)
    text(s, x + 0.3, y + 0.28 + bigsize / 52, w - 0.5, h - 1.1, label, size=15, color="CFDCC4" if dark else INK2)


def deco(s, spots):
    for x, y, w, fill, rot in spots: shape(s, x, y, w, w, fill=fill, radius=0.18, rot=rot, name="Decoration")


def pic(s, f, x, y, w=None, h=None, border=True):
    p = s.shapes.add_picture(os.path.join(IMG, f), Inches(x), Inches(y), Inches(w) if w else None, Inches(h) if h else None)
    if border: p.line.color.rgb = rgb(LINE); p.line.width = Pt(1)
    return p


def numdot(s, x, y, n, fill=SAGE, color=WHITE, d=0.42, size=15):
    shape(s, x, y, d, d, fill=fill, radius=0.28)
    text(s, x, y, d, d, str(n), size=size, bold=True, color=color, font=HEAD, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)


# ============================================================================ 1 · Cover
s = new(section="Cover")
deco(s, [(10.4, 3.9, 3.6, DK, 45), (9.0, -1.0, 3.0, SAGE, 45), (11.6, -1.4, 2.4, SL, 45), (-1.0, 6.2, 2.0, SL, 45), (-0.8, -0.8, 1.5, DK, 45)])
text(s, 0.9, 1.25, 8, 0.3, [[("NOVA × ORCHESTRA  ·  AI STRATEGY CASE COMPETITION  ·  FALL 2026", {"spc": 200})]], size=12, bold=True, color=SAGE, font=HEAD)
s.shapes.add_picture(os.path.join(IMG, "tempo-logo.png"), Inches(0.9), Inches(1.75), Inches(4.6)).name = "Tempo logo"
text(s, 0.9, 3.25, 8.2, 1.2, "Answering “where’s my payment?” with proof, before vendors have to ask", size=28, bold=True, color=DK, font=HEAD, line=1.05)
shape(s, 0.9, 4.75, 6.6, 0.02, fill=DK, kind=MSO_SHAPE.RECTANGLE)
text(s, 0.9, 4.95, 7, 0.4, [[("TEAM HARMONY", {"bold": True, "spc": 150, "color": DK}), ("   Harmony Consulting", {"color": SAGE})]], size=18, font=HEAD)
text(s, 0.9, 5.42, 7, 0.4, "Krish  ·  Sai  ·  Shira  ·  Sharanya", size=16, color=INK2)
notes(s, "Sai", "0:00", "Good afternoon. We’re Team Harmony: Krish, Shira, Sharanya, and I’m Sai. Orchestra asked how to stop “where’s my payment?” emails eating the AP team’s day. Our answer is Tempo, and everything you’ll see is working software.")

# ============================================================================ 2 · Agenda
s = new(section="Agenda")
head(s, "Agenda", "Diagnose, build and test, recommend")
for i, (letter, t, d, mins, who) in enumerate([
        ("A", "Diagnose", "The bottleneck, what causes it, and why we chose it", "2 min", "Sai"),
        ("B", "Build and test", "Tempo, our one-minute walkthrough, and the test results", "4 min", "Shira · Krish"),
        ("C", "Recommend", "Value, rollout, risks, and fewer inquiries in future", "3 min", "Sharanya")]):
    x = 0.6 + i * 4.1; dk = i == 1
    shape(s, x, 2.05, 3.85, 4.3, fill=DK if dk else MINT, radius=0.07)
    text(s, x + 0.4, 2.35, 1, 1.0, letter, size=60, bold=True, color=LEAF if dk else SAGE, font=HEAD)
    text(s, x + 0.4, 3.55, 3.1, 0.5, t, size=24, bold=True, color=WHITE if dk else DK, font=HEAD)
    text(s, x + 0.4, 4.15, 3.1, 1.2, d, size=16, color="D7E5CC" if dk else INK2, line=1.15)
    text(s, x + 0.4, 5.75, 3.1, 0.3, f"{mins}  ·  {who}", size=13, bold=True, color=LEAF if dk else SAGE)
foot(s)
notes(s, "Sai", "0:15", "Our ten minutes follow the assignment: we diagnose the bottleneck, show what we built and how we tested it, including the one-minute walkthrough, and recommend how Orchestra rolls it out.")

# ============================================================================ 3 · Executive summary
s = new(section="Executive summary")
head(s, "Executive summary", "Tempo gives the AP team back about 600 hours a month")
for i, (tag, body, fill) in enumerate([
        ("Situation", "100–200 payment emails a day, about 15 minutes each.", WHITE),
        ("Problem", "Questions arrive in Zendesk; the answers live in NetSuite. Vendors can’t see their status, so they chase.", WHITE),
        ("Solution", "Tempo answers with proof in the vendor’s own thread, and sends judgement calls to a person.", DK),
        ("Impact", "About 595 hours a month back, and first replies in minutes, not days.", MINT)]):
    card(s, 0.6 + i * 3.08, 2.15, 2.88, 3.4, tag=tag, body=body, fill=fill, line=LINE if fill == WHITE else None, bcolor="D7E5CC" if fill == DK else INK2, bsize=18)
text(s, 0.6, 6.5, 12, 0.3, "Sources: case data pack (snapshot Nov 13, 2026); Orchestra Q&A call, Nov 17.", size=11, color="8B9480")
foot(s)
notes(s, "Sai", "0:30", "The short version first. Tempo sits between Zendesk and NetSuite, answers payment-status emails with proof in the vendor’s own thread, keeps people on every judgement call, and gives the AP team back about 600 hours a month.")

# ============================================================================ 4 · Problem
s = new(section="A · Diagnose")
deco(s, [(11.3, -1.3, 2.4, SAGE, 45), (9.9, -1.6, 2.0, SL, 45)])
head(s, "A · Diagnose", "One payment question. Several manual checks")
for i, (big, lbl, dk) in enumerate([("1 in 5", "AP tickets ask about payment status", False), ("1.5+ days", "median wait for a first reply", False),
                                    ("25%+", "get a follow-up email", False), ("15 min", "per email, 100–200 times a day", True)]):
    stat(s, 0.6 + i * 3.08, 2.2, 2.88, 2.2, big, lbl, dark=dk, bigsize=40)
text(s, 0.6, 4.95, 12.1, 1.2, [[("The work isn’t writing the answer. It’s finding the record.", {"bold": True, "color": DK, "size": 22})],
                               [("Staff match the sender to a vendor, search NetSuite, then type the reply by hand.", {})]], size=17, line=1.2, spacing=6)
text(s, 0.6, 6.5, 12, 0.3, "Sources: case packet; Orchestra Q&A call, Nov 17.", size=11, color="8B9480")
foot(s)
notes(s, "Sai", "0:50", "One in five AP tickets is a status question, the first reply takes more than a day and a half, and a quarter get chased again. Ray told us each takes about 15 minutes, 100 to 200 times a day. The time goes on finding the record, not writing the answer.")

# ============================================================================ 5 · Evidence
s = new(section="A · Diagnose")
head(s, "A · Diagnose · Evidence", "Most tickets are questions the records already answer")
cd = CategoryChartData(); cd.categories = ["Payment status", "No reply needed", "Needs investigation", "Invoice not on file", "Fraud or risk", "Escalation"]
cd.add_series("Tickets", (57, 18, 10, 7, 5, 3))
ch = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.6), Inches(2.0), Inches(6.6), Inches(4.3), cd).chart
ch.has_legend = False; ch.has_title = True; ch.chart_title.text_frame.text = "100 practice tickets, by what they need"
tp = ch.chart_title.text_frame.paragraphs[0].runs[0].font; tp.size = Pt(14); tp.bold = True; tp.color.rgb = rgb(DK); tp.name = BODY
pl = ch.plots[0]; pl.gap_width = 55; pl.has_data_labels = True; dl = pl.data_labels; dl.font.size = Pt(13); dl.font.bold = True; dl.font.color.rgb = rgb(DK); dl.font.name = BODY; dl.position = XL_LABEL_POSITION.OUTSIDE_END
for idx in range(6):
    pt = pl.series[0].points[idx]; pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(DK if idx == 0 else "B8C5A6")
ca = ch.category_axis; ca.reverse_order = True; ca.tick_labels.font.size = Pt(13); ca.tick_labels.font.name = BODY; ca.tick_labels.font.color.rgb = rgb(INK2); ca.format.line.color.rgb = rgb(LINE)
va = ch.value_axis; va.visible = False; va.has_major_gridlines = False; va.maximum_scale = 68
for i, (big, lbl) in enumerate([("57 of 100", "are status questions NetSuite can answer"), ("16 of 100", "have no invoice number at all"), ("10 of 57", "are stuck behind an approver")]):
    y = 2.0 + i * 1.47
    shape(s, 7.55, y, 5.18, 1.32, fill=MINT if i < 2 else WHITE, line=None if i < 2 else LINE, radius=0.08)
    text(s, 7.85, y, 2.0, 1.32, big, size=26, bold=True, color=DK, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 9.9, y, 2.65, 1.32, lbl, size=16, color=INK2, anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.6, 6.5, 12, 0.3, "Source: Tempo’s classification of the 100 practice tickets, which matches the answer key on all 100.", size=11, color="8B9480")
foot(s)
notes(s, "Sai", "1:10", "We looked at what the 100 practice tickets actually need. 57 are payment-status questions, and every one can be answered from the NetSuite records. 16 don’t even include an invoice number. And 10 of the status questions are really stuck approvals, with no date to give.")

# ============================================================================ 6 · Root causes
s = new(section="A · Diagnose")
head(s, "A · Diagnose · Root causes", "Three root causes, all confirmed by Orchestra")
for i, (t, q) in enumerate([("Data lives in two systems", "“Zendesk has no records of its own.”"),
                            ("Vendors can’t see their status", "“In general, they have no visibility.”"),
                            ("Every reply is typed by hand", "“The same 10 questions and the same 10 answers.”")]):
    y = 2.15 + i * 1.35
    numdot(s, 0.6, y + 0.04, i + 1, fill=DK, d=0.46, size=16)
    text(s, 1.25, y, 6.0, 0.4, t, size=20, bold=True, color=DK, font=HEAD)
    text(s, 1.25, y + 0.46, 6.0, 0.5, q, size=16, color=INK2, font=BODY)
shape(s, 7.75, 2.05, 4.98, 4.1, fill=DK, radius=0.06)
text(s, 8.1, 2.35, 4.3, 0.3, [[("WHY WE CHOSE THIS", {"spc": 150})]], size=11, bold=True, color=LEAF, font=HEAD)
bullets(s, 8.1, 2.85, 4.35, 3.2, ["Biggest: 57% of tickets", "Verifiable: every answer is in NetSuite", "Fixable: the causes sit upstream, in approvals", "Asked for: Orchestra’s top priority"], size=17, color="D7E5CC", gap=12, lead_color=WHITE)
text(s, 0.6, 6.5, 7, 0.3, "Quotes: Orchestra (Ray), Q&A call, Nov 17.", size=11, color="8B9480")
foot(s)
notes(s, "Sai", "1:35", "Three root causes, all confirmed by Orchestra: the data is split across systems, vendors can’t see their status, and people type the same ten answers. We chose status questions because they’re the biggest share, every answer is verifiable, and the causes upstream can be fixed. Over to Shira.")

# ============================================================================ 7 · What we built
s = new(section="B · Build and test")
head(s, "B · Build and test · Solution", "One workspace for Finance, approvers and vendors")
for i, (role, items) in enumerate([("Finance", ["Replies already checked", "Proof beside every answer", "Hard cases go to a senior"]),
                                   ("Approvers", ["One list, most urgent first", "The payment cut-off", "Time to approve vs. the team"]),
                                   ("Vendors", ["Their own status, any time", "Updates by email or text", "Documents in one round"])]):
    x = 0.6 + i * 4.1
    shape(s, x, 2.05, 3.85, 0.65, fill=DK, radius=0.18)
    text(s, x + 0.35, 2.05, 3.2, 0.65, role, size=19, bold=True, color=WHITE, font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    shape(s, x, 2.82, 3.85, 2.75, fill=WHITE, line=LINE, radius=0.06)
    bullets(s, x + 0.35, 3.12, 3.2, 2.3, items, size=17, gap=14)
shape(s, 0.6, 5.85, 12.13, 0.72, fill=MINT, radius=0.2)
s.shapes.add_picture(os.path.join(IMG, "mozart-face.png"), Inches(0.78), Inches(5.93), Inches(0.56), Inches(0.56))
text(s, 1.5, 5.85, 11, 0.72, [[("Mozart", {"bold": True, "color": DK}), (", our built-in helper, answers questions for staff and vendors.", {})]], size=16, anchor=MSO_ANCHOR.MIDDLE)
foot(s)
notes(s, "Shira", "2:00", "Tempo serves three people. Finance gets replies that are already checked against the records, with the proof beside them; hard cases go to a senior. Approvers see what’s waiting on them and the payment cut-off. Vendors see their own status, by web or text, and send documents once. Mozart answers how-to questions for everyone.")

# ============================================================================ 8 · How it works
s = new(section="B · Build and test")
head(s, "B · Build and test · How it works", "Code decides from the records. AI reads and writes")
steps = [("Read", "AI"), ("Match", "Code"), ("Look up", "Code"), ("Decide", "Code"), ("Write", "AI"), ("Check", "Code")]
desc = ["Summarizes the email and flags risk", "Finds the vendor and invoice", "Pulls the NetSuite record", "Answers, or routes to a person", "Drafts the reply", "Every fact must match the record"]
for i, ((t, who), d) in enumerate(zip(steps, desc)):
    x = 0.6 + i * 2.04; ai = who == "AI"
    shape(s, x, 2.1, 1.9, 2.4, fill=MINT if ai else WHITE, line=None if ai else LINE, radius=0.08)
    text(s, x + 0.22, 2.3, 1.5, 0.26, [[(who.upper(), {"spc": 150})]], size=10, bold=True, color=SAGE, font=HEAD)
    text(s, x + 0.22, 2.6, 1.6, 0.45, f"{i + 1}  {t}", size=19, bold=True, color=DK, font=HEAD)
    text(s, x + 0.22, 3.15, 1.5, 1.2, d, size=14, color=INK2, line=1.1)
shape(s, 0.6, 4.75, 12.13, 0.62, fill=DK, radius=0.25)
text(s, 0.95, 4.75, 11.6, 0.62, "Then a person approves. Fraud and anything unverifiable never go out on their own.", size=16, bold=True, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.6, 5.65, 12.1, 0.8, [[("Data: ", {"bold": True, "color": DK}), ("Zendesk tickets and NetSuite bills, payments and runs from the data pack.   ", {}), ("AI: ", {"bold": True, "color": DK}), ("Google Gemini, swappable.   ", {}), ("Built in: ", {"bold": True, "color": DK}), ("Python, hosted on Render.", {})]], size=15, line=1.2)
foot(s)
notes(s, "Shira", "2:30", "AI does what it’s good at: reading a messy email and writing a clear reply. Code does what must be exact: matching the vendor, looking up the records, deciding, and checking every fact. If the AI changes a single date, its wording is thrown away and the standard reply is used. A person approves. Krish will show you.")

# ============================================================================ 9 · Walkthrough
s = new(section="B · Build and test")
head(s, "B · Build and test · Evidence it works", "One-minute walkthrough: a new November 19 ticket")
shape(s, 0.6, 2.0, 7.4, 4.16, fill=DK, radius=0.04, name="Video placeholder")
shape(s, 3.95, 3.15, 0.7, 0.7, fill=LEAF, kind=MSO_SHAPE.ISOSCELES_TRIANGLE, rot=90, name="Play")
text(s, 0.9, 4.1, 6.8, 0.9, [[("Embed the recording here", {"bold": True, "color": WHITE, "size": 18})], [("Insert → Video → This Device, or add a link judges can open.", {"color": "C9D8BB"})]], size=13, align=PP_ALIGN.CENTER)
text(s, 0.6, 6.25, 7.4, 0.3, "Nov 19 ticket # ______   ·   The real tool, trimmed for time", size=12, color=SAGE, bold=True)
for i, (t, d) in enumerate([("The ticket", "From Orchestra’s Nov 19 batch"), ("What Tempo does", "Classifies it in under a second"), ("The output", "A checked reply, with its proof")]):
    y = 2.1 + i * 1.35
    numdot(s, 8.35, y + 0.04, i + 1)
    text(s, 8.95, y, 3.8, 0.4, t, size=19, bold=True, color=DK, font=HEAD)
    text(s, 8.95, y + 0.45, 3.8, 0.6, d, size=16, color=INK2)
foot(s)
notes(s, "Krish", "3:00", "Play the one-minute recording now. Before it: “This is a ticket Orchestra released on November 19. We bring it in, Tempo classifies it in under a second (sender, invoice, risk, decision), and produces a checked reply with the proof beside it.” After it: “Every fact in that reply came from the records.”")

# ============================================================================ 10 · Testing
s = new(section="B · Build and test")
head(s, "B · Build and test · Testing", "It matched the answer key and held up against attacks")
for i, (big, lbl, dk) in enumerate([("100 / 100", "practice tickets match the answer key", True), ("26 / 26", "emails written to trick it", False),
                                    ("392 / 392", "generated tickets, all correct and safe", False), ("9 / 9", "safeguard tests passed", False)]):
    stat(s, 0.6 + i * 3.08, 2.1, 2.88, 2.3, big, lbl, dark=dk, bigsize=34)
card(s, 0.6, 4.7, 5.95, 1.8, title="Also tested", body=["Eight automated test suites", "Large files: a 20 MB upload, streamed"], bsize=15, tsize=17)
card(s, 6.78, 4.7, 5.95, 1.8, title="Limits", fill=MINT, line=None, body=["Fictional data, so not a promise on real mail", "Connectors tested on stand-ins, not live accounts"], bsize=15, tsize=17)
foot(s)
notes(s, "Krish", "4:05", "It matches the answer key on all 100 practice tickets, survives 26 emails we wrote to break it (prompt injection, look-alike domains, fake bank changes), and 392 generated ones. And the limits: fictional data, and the Zendesk and NetSuite connectors are tested against stand-ins, not live accounts.")

# ============================================================================ 11 · Safety and oversight
s = new(section="B · Build and test")
head(s, "B · Build and test · Safety", "People stay in charge, within the competition rules")
card(s, 0.6, 2.05, 3.95, 3.0, title="Tempo does", body=["Reads and classifies", "Drafts and proves replies", "Reminds approvers"], bsize=16, tsize=19)
card(s, 4.69, 2.05, 3.95, 3.0, title="A person does", fill=DK, line=None, tcolor=WHITE, bcolor="D7E5CC", body=["Approves and sends", "Handles fraud and disputes", "Decides what may be automated"], bsize=16, tsize=19)
shape(s, 8.78, 2.05, 3.95, 4.45, fill=MINT, radius=0.06)
text(s, 9.08, 2.3, 3.4, 0.3, [[("COMPETITION RULES", {"spc": 150})]], size=11, bold=True, color=SAGE, font=HEAD)
bullets(s, 9.08, 2.75, 3.45, 3.6, ["No external emails sent", "No accounting records edited", "No invented payment dates", "No bank details exposed", "Suspicious requests go to a person"], size=16, gap=11)
text(s, 0.6, 5.35, 8.04, 1.1, [[("Vendors see only their own active invoices. ", {"bold": True, "color": DK}), ("Never staff names, bank details or totals. Every action is logged.", {})]], size=16, line=1.2)
foot(s)
notes(s, "Krish", "4:35", "Tempo does the searching, drafting and proving; people approve, handle anything sensitive, and decide what may ever be automated. Within this competition we kept to the rules: email and texting aren’t connected, so nothing is sent externally; the data pack is read-only; no dates are invented; and bank changes go to a person. Over to Sharanya.")

# ============================================================================ 12 · Business value
s = new(section="C · Recommend")
head(s, "C · Recommend · Business value", "About 595 hours a month back, roughly $259K a year")
cd = CategoryChartData(); cd.categories = ["Today", "With Tempo"]; cd.add_series("Hours a month", (788, 193))
ch = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(2.0), Inches(4.6), Inches(4.4), cd).chart
ch.has_legend = False; ch.has_title = True; ch.chart_title.text_frame.text = "AP hours a month on payment emails"
tp = ch.chart_title.text_frame.paragraphs[0].runs[0].font; tp.size = Pt(14); tp.bold = True; tp.color.rgb = rgb(DK); tp.name = BODY
pl = ch.plots[0]; pl.gap_width = 70; pl.has_data_labels = True; dl = pl.data_labels; dl.font.size = Pt(16); dl.font.bold = True; dl.font.name = BODY; dl.font.color.rgb = rgb(DK); dl.position = XL_LABEL_POSITION.OUTSIDE_END; dl.number_format = '0" h"'; dl.number_format_is_linked = False
for idx, c in enumerate(("B8C5A6", DK)):
    pt = pl.series[0].points[idx]; pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(c)
ch.value_axis.visible = False; ch.value_axis.has_major_gridlines = False; ch.value_axis.maximum_scale = 920
ch.category_axis.tick_labels.font.size = Pt(14); ch.category_axis.tick_labels.font.name = BODY; ch.category_axis.tick_labels.font.color.rgb = rgb(INK2); ch.category_axis.format.line.color.rgb = rgb(LINE)
for i, (big, lbl, dk) in enumerate([("595 h", "back every month", True), ("3.7", "full-time people freed up", False), ("$259K", "a year of capacity*", False), ("< $100", "a month to run", False)]):
    stat(s, 5.55 + (i % 2) * 3.64, 2.0 + (i // 2) * 2.25, 3.5, 2.1, big, lbl, dark=dk, bigsize=38)
text(s, 0.6, 6.5, 12.1, 0.3, "Orchestra’s 150 emails a day at 15 minutes each; 21 working days. *Assumes $70K loaded cost per AP specialist.", size=11, color="8B9480")
foot(s)
notes(s, "Sharanya", "5:05", "At Orchestra’s own numbers that’s 3,150 emails and 788 hours a month today. With Tempo, three quarters no longer need a person’s full 15 minutes: 595 hours back, or 3.7 people. At an assumed $70K loaded cost, about $259K a year of capacity, for under $100 a month to run. The range is 400 hours at 100 emails a day to 790 at 200.")

# ============================================================================ 13 · Benefits
s = new(section="C · Recommend")
head(s, "C · Recommend · Benefits", "Vendors stop having to ask, and approvers see the clock")
pic(s, "vendor.png", 0.6, 2.0, w=5.95)
pic(s, "approver.png", 6.78, 2.0, w=5.95)
text(s, 0.6, 5.85, 5.95, 0.6, [[("Vendors: ", {"bold": True, "color": DK}), ("status, balance and updates, without emailing.", {})]], size=16)
text(s, 6.78, 5.85, 5.95, 0.6, [[("Approvers: ", {"bold": True, "color": DK}), ("the payment cut-off and what’s waiting on them.", {})]], size=16)
foot(s)
notes(s, "Sharanya", "5:40", "Vendors get exactly what Orchestra said they may see, without emailing. Approvers see the next payment cut-off, so fewer invoices miss the run, and they see their time to approve next to the team’s.")

# ============================================================================ 14 · Implementation
s = new(section="C · Recommend")
head(s, "C · Recommend · Implementation", "Live in about eight weeks, one gate at a time")
for i, (wk, t, d, gate, hl) in enumerate([("Weeks 1–2", "Connect", "Zendesk and NetSuite sandboxes, via OAuth", "Syncs match the records", False),
                                         ("Weeks 3–4", "Shadow", "Tempo drafts; staff send as today", "95%+ sent unedited", False),
                                         ("Weeks 5–8", "Assisted", "One-click send, vendor page, texts", "First reply under 1 hour", False),
                                         ("Week 9 on", "Automatic", "Verified status answers only", "Helpful rate above 90%", True)]):
    x = 0.6 + i * 3.08
    shape(s, x, 2.05, 2.88, 3.7, fill=MINT if hl else WHITE, line=None if hl else LINE, radius=0.07)
    numdot(s, x + 0.28, 2.3, i + 1, fill=DK if hl else SAGE)
    text(s, x + 0.85, 2.36, 1.9, 0.32, [[(wk.upper(), {"spc": 120})]], size=11, bold=True, color=SAGE, font=HEAD)
    text(s, x + 0.28, 3.0, 2.4, 0.5, t, size=22, bold=True, color=DK, font=HEAD)
    text(s, x + 0.28, 3.55, 2.35, 1.2, d, size=16, color=INK2, line=1.12)
    text(s, x + 0.28, 4.95, 2.4, 0.6, [[("Gate: ", {"bold": True, "color": SAGE}), (gate, {"bold": True, "color": DK})]], size=14)
text(s, 0.6, 6.0, 12.1, 0.5, [[("Why now: ", {"bold": True, "color": DK}), ("Zendesk retires API tokens on April 30, 2027. Tempo already uses OAuth.", {})]], size=16)
foot(s)
notes(s, "Sharanya", "6:05", "Live in about eight weeks: connect on sandboxes, shadow live mail, assisted sending, then automatic only for verified status. Each step has a gate. And the timing works: Zendesk retires API tokens next April and NetSuite stops new token-based integrations in 2027.1. Tempo is already on OAuth for both.")

# ============================================================================ 15 · Risks
s = new(section="C · Recommend")
head(s, "C · Recommend · Risks", "Every major risk has a mitigation built in")
rows = [("AI states a wrong fact", "High", "A fact checker discards any change to a date, amount or reference"),
        ("Fraudulent bank-change email", "High", "Always goes to a senior; never answered automatically"),
        ("Low adoption", "Medium", "No new forms: works in email, Slack and text"),
        ("Vendors see internal data", "Medium", "Only their own active invoices are shown"),
        ("Automating too fast", "Low", "Off by default; widened one category at a time")]
tb = s.shapes.add_table(len(rows) + 1, 3, Inches(0.6), Inches(2.05), Inches(12.13), Inches(4.1)).table
for j, (wdt, h) in enumerate([(3.6, "Risk"), (1.3, "Level"), (7.23, "Mitigation")]):
    tb.columns[j].width = Inches(wdt); tb.cell(0, j).text = h.upper()
for i, row in enumerate(rows, 1):
    for j, v in enumerate(row): tb.cell(i, j).text = v
for i in range(len(rows) + 1):
    for j in range(3):
        c = tb.cell(i, j); c.fill.solid(); c.fill.fore_color.rgb = rgb(DK if i == 0 else (WHITE if i % 2 else "F4F7EF"))
        c.margin_left = c.margin_right = Inches(0.16); c.vertical_anchor = MSO_ANCHOR.MIDDLE
        lvl = rows[i - 1][1] if i else ""
        for p in c.text_frame.paragraphs:
            for r in p.runs:
                r.font.name = BODY; r.font.size = Pt(12 if i == 0 else 16); r.font.bold = i == 0 or j < 2
                r.font.color.rgb = rgb(WHITE if i == 0 else ({"High": BAD, "Medium": WARN, "Low": SAGE}[lvl] if j == 1 else (DK if j == 0 else INK2)))
foot(s)
notes(s, "Sharanya", "6:40", "The two big risks, a wrong fact and a fraudulent bank change, are where Tempo is strictest: facts are checked against the records, and fraud is never automatic. Adoption is handled by meeting people where they already work.")

# ============================================================================ 16 · Fewer inquiries
s = new(section="C · Recommend")
head(s, "C · Recommend · Process", "The best email is the one a vendor never sends")
for i, (t, d) in enumerate([("Self-service", "Vendors check status themselves"), ("Proactive updates", "Email or text at every stage"), ("Approver nudges", "Cut-off reminders; time-to-close incentive"),
                            ("One-round documents", "Every W-9 and form, asked once"), ("Feedback loop", "“Was this helpful?” on every reply")]):
    x = 0.6 + i * 2.46; dk = i == 0
    shape(s, x, 2.1, 2.3, 3.0, fill=DK if dk else WHITE, line=None if dk else LINE, radius=0.08)
    numdot(s, x + 0.28, 2.35, i + 1, fill=LEAF if dk else SAGE, color=DK if dk else WHITE)
    text(s, x + 0.28, 3.0, 1.85, 0.8, t, size=18, bold=True, color=WHITE if dk else DK, font=HEAD, line=1.0)
    text(s, x + 0.28, 3.85, 1.8, 1.1, d, size=15, color="D7E5CC" if dk else INK2, line=1.1)
text(s, 0.6, 5.5, 12.1, 0.9, [[("10 of the 57 status questions ", {"bold": True, "color": DK}), ("exist only because an approval was late. Fix the approval, and the question disappears.", {})]], size=17, line=1.2)
foot(s)
notes(s, "Sharanya", "7:05", "Faster replies are half the answer; the other half is fewer questions. Self-service, proactive updates, approver nudges with incentives tied to time to close, documents in one round, and a feedback loop. Ten of the 57 status questions exist only because an approval was late.")

# ============================================================================ 17 · Next steps
s = new(section="C · Recommend")
head(s, "C · Recommend · Next steps", "Four asks to start, 600 hours a month in 90 days")
card(s, 0.6, 2.05, 5.95, 3.55, title="What we need", body=["Zendesk sandbox access", "NetSuite sandbox and a limited role", "Payment-run field names and the tag list", "A pilot: ten vendors, two approvers"], bsize=17, tsize=20)
card(s, 6.78, 2.05, 5.95, 3.55, title="What it delivers", fill=DK, line=None, tcolor=WHITE, bcolor="D7E5CC", body=["30 days: shadowing live mail", "60 days: assisted sending live", "90 days: automatic status answers"], bsize=17, tsize=20)
text(s, 0.6, 5.95, 12.13, 0.6, "Tempo turns 15 minutes of searching into one click", size=22, bold=True, color=DK, font=HEAD, align=PP_ALIGN.CENTER)
foot(s)
notes(s, "Sharanya", "7:35", "To start, we need four things: two sandboxes, the field names, and a pilot group. In thirty days it’s shadowing, in sixty it’s assisting, and in ninety it answers verified status questions by itself. Tempo turns 15 minutes of searching into one click: fast, accurate, helpful, and always a person on the other end.")

# ============================================================================ 18 · Thank you
s = new(dark=True, section="Thank you")
deco(s, [(11.6, 5.6, 3.0, SAGE, 30), (-1.2, -1.0, 2.6, DK2, 30)])
s.shapes.add_picture(os.path.join(IMG, "tempo-logo-light.png"), Inches(0.9), Inches(1.0), Inches(3.4)).name = "Tempo logo"
text(s, 0.9, 2.4, 7, 1.0, "Thank you", size=54, bold=True, color=WHITE, font=HEAD)
text(s, 0.9, 3.45, 7, 0.5, "We’d love your questions.", size=22, color="C9D8BB")
text(s, 0.9, 4.45, 6.5, 0.3, [[("TRY IT YOURSELF", {"spc": 150})]], size=11, bold=True, color=LEAF, font=HEAD)
text(s, 0.9, 4.8, 6.5, 1.0, [[("nova-x-orchestra.onrender.com", {"bold": True, "color": WHITE, "size": 20})], [("Username ", {}), ("Tempo", {"bold": True, "color": WHITE}), ("   ·   Password ", {}), ("Test", {"bold": True, "color": WHITE})]], size=17, color="C9D8BB", spacing=6)
shape(s, 8.55, 1.55, 3.7, 3.7, fill=WHITE, radius=0.08)
s.shapes.add_picture(os.path.join(IMG, "qr.png"), Inches(8.75), Inches(1.75), Inches(3.3), Inches(3.3)).name = "QR code to the demo"
text(s, 8.55, 5.4, 3.7, 0.3, "Scan to open Tempo", size=14, bold=True, color=LEAF, align=PP_ALIGN.CENTER)
text(s, 0.9, 6.55, 8, 0.3, [[("TEAM HARMONY", {"bold": True, "spc": 150, "color": LEAF}), ("   Krish · Sai · Shira · Sharanya", {})]], size=12, color="8FA27B", font=HEAD)
notes(s, "All", "7:55", "Thank you. Scan the code and try it yourself: username Tempo, password Test, as Orchestra staff (“I work at Orchestra”) or as a vendor (“I’m a vendor”). We’d love your questions. Leave this slide up during Q&A.")

# ============================================================================ Appendix
APX = [
 ("Appendix A · Rubric map", "Where each judging criterion is covered", "table", [("Business Problem & Analysis (20)", "Slides 4–6: stats, the 100-ticket breakdown, root causes, and why we prioritized status questions"),
     ("Innovation & AI Solution (25)", "Slides 7–9: three users, code + AI pipeline, the one-minute walkthrough; Appendix C"),
     ("Business Value & Feasibility (25)", "Slides 12–17: hours and dollars, benefits, eight-week plan, process changes, next steps"),
     ("Accuracy, Safety & Reliability (20)", "Slides 10–11: test results, limitations, human oversight, competition safety rules; Appendix B and D"),
     ("Presentation & Q&A (10)", "One story from diagnosis to recommendation; walkthrough on slide 9; Q&A owners in Appendix E")]),
 ("Appendix B · Limitations", "What we have not proven yet, and what it would take", "bullets", ["Fictional data: all tests use the data pack; real mail will contain cases we haven’t seen. Shadow mode measures this before anything is automated",
     "Connectors: Zendesk, NetSuite, Slack and Twilio are built to their real APIs but tested against stand-ins. Going live needs sandbox access",
     "NetSuite fields: payment-release and payment-run custom field names must be confirmed at setup", "Hosting: the free plan resets uploads, threads and saved settings on restart; production needs a database",
     "Manual steps in the demo: we bring the Nov 19 ticket in with New ticket → Upload, because Zendesk is not connected; sending is shown inside Tempo only",
     "Cost figures: the $70K loaded cost and review times are our assumptions; swap in Orchestra’s numbers"]),
 ("Appendix C · What makes Tempo different", "Not a connector, not a chatbot", "table", [("It catches delays before vendors ask", "Approvers see who holds what, with the cut-off; vendors get updates by email or text"),
     ("Every reply comes with proof", "Dates, amounts and references are checked against the records; changed AI wording is discarded"),
     ("It fits the existing workflow", "Vendors keep emailing; the answer lands in the same thread. Slack and text work too, with no forms"),
     ("Documents in one round", "Each vendor’s full checklist (W-9, bank letter, state forms), with large files streamed"), ("Built to move", "OAuth for both systems, any AI model, and rules kept in plain files")]),
 ("Appendix D · Automation policy", "Automate by category, and let the data move the line", "table", [("Status: paid, sent, scheduled, approved", "Tempo, automatically when switched on: every fact is verifiable; 30 of 100 sample tickets qualify"),
     ("Status: waiting for approval", "The approver, nudged: there is no date to give until they approve"), ("Documents: W-9, bank letter", "AP, one click: the request is drafted; a person checks the files"),
     ("Fraud, threats, executives, missing money", "A senior, always: judgement and diplomacy; never automatic, at any hour")]),
 ("Appendix E · Judge questions", "Who answers what", "table", [("Does anything go out without a person?", "Krish: only verified status answers, only once switched on, labelled automatic, with a way to a person"),
     ("What if the AI is wrong?", "Krish: the records decide; changed AI wording is discarded and the standard reply is used"), ("Is it really connected?", "Shira: built to the real APIs and tested on stand-ins; going live is a sign-in"),
     ("Why not Celigo’s connector?", "Shira: it copies records; it doesn’t read, check or answer. Celigo can be Tempo’s pipe"), ("Where does $259K come from?", "Sharanya: 595 h a month = 3.7 people × assumed $70K loaded cost"),
     ("How do vendors sign in for real?", "Sai: one-time email links or SSO; the shared demo login is switched off")]),
 ("Appendix F · Sources and assumptions", "Where every number comes from", "table", [("1 in 5, 1.5+ days, 25%+", "Case packet"), ("15 minutes, 100–200 a day", "Orchestra Q&A call, Nov 17"),
     ("57 / 18 / 16 / 10 of 100", "Tempo’s classification of the practice tickets (matches the answer key)"), ("295 invoices, $2.65M, 88 past due, 63% with five approvers", "Data pack, approval records"),
     ("21 working days; 1.5 and 3 minutes per review", "Our assumptions"), ("$70K loaded cost; running costs", "Our assumptions and public list prices; estimates")]),
]
for kicker, title, kind, content in APX:
    s = new(section="Appendix")
    head(s, kicker, title)
    if kind == "bullets":
        bullets(s, 0.6, 2.05, 12.1, 4.5, content, size=16, gap=10)
    else:
        tb = s.shapes.add_table(len(content), 2, Inches(0.6), Inches(2.05), Inches(12.13), Inches(0.62 * len(content))).table
        tb.columns[0].width = Inches(4.4); tb.columns[1].width = Inches(7.73)
        for i, (a, b) in enumerate(content):
            for j, v in enumerate((a, b)):
                c = tb.cell(i, j); c.text = v; c.fill.solid(); c.fill.fore_color.rgb = rgb(MINT if j == 0 else (WHITE if i % 2 == 0 else "F4F7EF"))
                c.margin_left = c.margin_right = Inches(0.16); c.vertical_anchor = MSO_ANCHOR.MIDDLE
                for p in c.text_frame.paragraphs:
                    for r in p.runs: r.font.name = BODY; r.font.size = Pt(15); r.font.bold = j == 0; r.font.color.rgb = rgb(DK if j == 0 else INK2)
    foot(s)
    notes(s, "Reference", "Q&A", "Appendix: for judges’ questions and the written submission. Not presented in the ten minutes.")

prs.core_properties.title = "Tempo · Team Harmony · NOVA × Orchestra"; prs.core_properties.author = "Team Harmony (Harmony Consulting)"
prs.save(OUT); print("saved", OUT, N["n"], "slides")
