"""BorsaMeclisi final project report -> PDF (reportlab)."""
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
                                Table, TableStyle, Image, PageBreak, KeepTogether,
                                CondPageBreak, NextPageTemplate)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image as PILImage
import sys

OUT = sys.argv[1]
IMG = sys.argv[2]

F = "/System/Library/Fonts/Supplemental/"
pdfmetrics.registerFont(TTFont("Body", F + "Arial.ttf"))
pdfmetrics.registerFont(TTFont("Body-B", F + "Arial Bold.ttf"))
pdfmetrics.registerFont(TTFont("Body-I", F + "Arial Italic.ttf"))
pdfmetrics.registerFont(TTFont("Body-BI", F + "Arial Bold Italic.ttf"))
pdfmetrics.registerFont(TTFont("Head", F + "Georgia.ttf"))
pdfmetrics.registerFont(TTFont("Head-B", F + "Georgia Bold.ttf"))
pdfmetrics.registerFont(TTFont("Mono", F + "Courier New.ttf"))
pdfmetrics.registerFont(TTFont("Mono-B", F + "Courier New Bold.ttf"))
from reportlab.pdfbase.pdfmetrics import registerFontFamily
registerFontFamily("Body", normal="Body", bold="Body-B", italic="Body-I", boldItalic="Body-BI")
registerFontFamily("Head", normal="Head", bold="Head-B", italic="Head", boldItalic="Head-B")
registerFontFamily("Mono", normal="Mono", bold="Mono-B", italic="Mono", boldItalic="Mono-B")

ACCENT = colors.HexColor("#2F6B5E")
ACCENT_SOFT = colors.HexColor("#E6F0EC")
INK = colors.HexColor("#1B2430")
MUTED = colors.HexColor("#5B6573")
RULE = colors.HexColor("#D5DBE1")
GAIN = colors.HexColor("#2E7D4F")
LOSS = colors.HexColor("#B4443A")
WARN = colors.HexColor("#B7791F")
BLUE = colors.HexColor("#3B6EA8")

ss = {}
ss["body"] = ParagraphStyle("body", fontName="Body", fontSize=10.3, leading=15, textColor=INK,
                            alignment=TA_JUSTIFY, spaceAfter=7)
ss["bullet"] = ParagraphStyle("bullet", parent=ss["body"], leftIndent=14, bulletIndent=3,
                              spaceAfter=3, alignment=TA_LEFT)
ss["h1"] = ParagraphStyle("h1", fontName="Head-B", fontSize=17, leading=22, textColor=ACCENT,
                          spaceBefore=6, spaceAfter=10)
ss["h2"] = ParagraphStyle("h2", fontName="Head-B", fontSize=12.5, leading=17, textColor=INK,
                          spaceBefore=9, spaceAfter=5)
ss["cap"] = ParagraphStyle("cap", fontName="Body-I", fontSize=8.8, leading=12, textColor=MUTED,
                           alignment=TA_CENTER, spaceBefore=3, spaceAfter=10)
ss["cell"] = ParagraphStyle("cell", fontName="Body", fontSize=8.8, leading=11.5, textColor=INK)
ss["cellb"] = ParagraphStyle("cellb", parent=ss["cell"], fontName="Body-B")
ss["cellh"] = ParagraphStyle("cellh", parent=ss["cell"], fontName="Body-B", textColor=colors.white)
ss["code"] = ParagraphStyle("code", fontName="Mono", fontSize=8.2, leading=10.6, textColor=INK)
ss["toc1"] = ParagraphStyle("toc1", fontName="Body", fontSize=10.5, leading=17, textColor=INK)

W = A4[0] - 4.4 * cm  # text width


class Doc(BaseDocTemplate):
    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name == "h1":
            self.notify("TOCEntry", (0, f.getPlainText(), self.page))


def on_page(c, d):
    c.saveState()
    c.setFont("Body", 8.5)
    c.setFillColor(MUTED)
    c.drawString(2.2 * cm, 1.3 * cm, "BorsaMeclisi — SENG 481 Final Project Report")
    c.drawRightString(A4[0] - 2.2 * cm, 1.3 * cm, str(d.page))
    c.setStrokeColor(RULE)
    c.setLineWidth(0.5)
    c.line(2.2 * cm, 1.75 * cm, A4[0] - 2.2 * cm, 1.75 * cm)
    c.restoreState()


def on_cover(c, d):
    c.saveState()
    c.setFillColor(ACCENT)
    c.rect(0, A4[1] - 9.5 * cm, A4[0], 9.5 * cm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Body-B", 10)
    c.drawString(2.2 * cm, A4[1] - 2.6 * cm, "SENG 481 – INTRODUCTION TO GENERATIVE AI")
    c.setFont("Body", 10)
    c.drawString(2.2 * cm, A4[1] - 3.2 * cm, "Final Project Report · December 2026")
    c.setFont("Head-B", 34)
    c.drawString(2.2 * cm, A4[1] - 5.6 * cm, "BorsaMeclisi")
    c.setFont("Head", 15)
    c.drawString(2.2 * cm, A4[1] - 6.6 * cm, "A Multi-Agent Generative AI Platform")
    c.drawString(2.2 * cm, A4[1] - 7.35 * cm, "for Evidence-Based Stock Research")
    c.restoreState()


def P(t, s="body"):
    return Paragraph(t, ss[s])


def bullets(items):
    return [Paragraph(i, ss["bullet"], bulletText="•") for i in items]


def table(rows, widths, header=True, zebra=True):
    data = []
    for r_i, r in enumerate(rows):
        st = "cellh" if (header and r_i == 0) else "cell"
        data.append([c if not isinstance(c, str) else Paragraph(c, ss[st]) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    cmds = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
    ]
    if header:
        cmds += [("BACKGROUND", (0, 0), (-1, 0), ACCENT)]
    if zebra:
        for i in range(1 if header else 0, len(rows)):
            if i % 2 == 0:
                cmds.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F5F7F8")))
    t.setStyle(TableStyle(cmds))
    return t


def codebox(text, width=W):
    lines = text.strip("\n").split("\n")
    esc = "<br/>".join(l.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                       .replace(" ", "&nbsp;") for l in lines)
    t = Table([[Paragraph(esc, ss["code"])]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F3F5F7")),
        ("BOX", (0, 0), (-1, -1), 0.5, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def img(name, width, caption):
    path = f"{IMG}/{name}"
    w, h = PILImage.open(path).size
    im = Image(path, width=width, height=width * h / w)
    box = Table([[im]], colWidths=[width + 2])
    box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, RULE),
                             ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                             ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return KeepTogether([box, P(caption, "cap")])


# ---------- diagrams ----------
def box(d, x, y, w, h, title, sub=None, fill=colors.white, stroke=ACCENT, tcol=INK, fs=9):
    d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=fill, strokeColor=stroke, strokeWidth=1))
    if sub:
        d.add(String(x + w / 2, y + h / 2 + 2, title, fontName="Body-B", fontSize=fs,
                     fillColor=tcol, textAnchor="middle"))
        subs = sub if isinstance(sub, list) else [sub]
        for i, s in enumerate(subs):
            d.add(String(x + w / 2, y + h / 2 - 9 - i * 9, s, fontName="Body", fontSize=7.2,
                         fillColor=MUTED, textAnchor="middle"))
    else:
        d.add(String(x + w / 2, y + h / 2 - 3, title, fontName="Body-B", fontSize=fs,
                     fillColor=tcol, textAnchor="middle"))


def arrow(d, x1, y1, x2, y2, col=MUTED, label=None, lx=None, ly=None):
    d.add(Line(x1, y1, x2, y2, strokeColor=col, strokeWidth=1))
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    s = 5
    p1 = (x2 - s * math.cos(a - 0.45), y2 - s * math.sin(a - 0.45))
    p2 = (x2 - s * math.cos(a + 0.45), y2 - s * math.sin(a + 0.45))
    d.add(Polygon([x2, y2, p1[0], p1[1], p2[0], p2[1]], fillColor=col, strokeColor=col))
    if label:
        d.add(String(lx, ly, label, fontName="Body-I", fontSize=7, fillColor=MUTED, textAnchor="middle"))


def architecture():
    Wd, Hd = W, 300
    d = Drawing(Wd, Hd)
    # client layer
    d.add(String(0, Hd - 10, "CLIENTS", fontName="Body-B", fontSize=7.5, fillColor=MUTED))
    box(d, 0, Hd - 62, 220, 44, "React web app", ["Vite + TypeScript + Zustand + Tailwind"], fill=ACCENT_SOFT)
    box(d, W - 200, Hd - 62, 200, 44, "Telegram bot", ["ticker in chat, report out"], fill=ACCENT_SOFT)
    # backend
    d.add(Rect(0, 52, Wd, 170, rx=6, ry=6, fillColor=colors.HexColor("#FAFBFC"), strokeColor=RULE))
    d.add(String(8, 208, "FASTAPI BACKEND", fontName="Body-B", fontSize=7.5, fillColor=MUTED))
    box(d, 12, 150, 130, 44, "API + WebSocket", ["sessions, event replay"])
    box(d, 160, 150, 160, 44, "LangGraph debate graph", ["agents, moderator, synthesis"], stroke=ACCENT, fill=ACCENT_SOFT)
    box(d, W - 142, 150, 130, 44, "Telegram integration", ["linking, rate limits"])
    box(d, 12, 70, 130, 44, "Persistence", ["SQLite (peewee)"])
    box(d, 160, 70, 160, 44, "Data layer", ["shared market snapshot"])
    box(d, W - 142, 70, 130, 44, "LLM manager", ["key pool, model fallback"])
    # external
    d.add(String(0, 40, "EXTERNAL SERVICES", fontName="Body-B", fontSize=7.5, fillColor=MUTED))
    ext = ["Finnhub", "Yahoo Finance", "SEC EDGAR", "FRED", "NewsAPI", "Google Gemini"]
    ew = (Wd - 5 * 8) / 6
    for i, e in enumerate(ext):
        box(d, i * (ew + 8), 2, ew, 28, e, fill=colors.white, stroke=RULE, fs=8)
    # arrows
    arrow(d, 77, Hd - 62, 77, 194)
    d.add(String(83, 227, "HTTP / WebSocket", fontName="Body-I", fontSize=7, fillColor=MUTED))
    arrow(d, W - 77, Hd - 62, W - 77, 194)
    d.add(String(W - 83, 227, "Bot API", fontName="Body-I", fontSize=7, fillColor=MUTED, textAnchor="end"))
    arrow(d, 142, 172, 160, 172)
    arrow(d, W - 142, 172, 320, 172)
    arrow(d, 77, 150, 77, 114)
    arrow(d, 240, 150, 240, 114)
    arrow(d, 320, 160, W - 142, 108)
    arrow(d, 240, 70, 240, 30)
    arrow(d, W - 77, 70, W - ew / 2, 30)
    return d


def graph_flow():
    Wd, Hd = W, 250
    d = Drawing(Wd, Hd)
    bw, bh = 100, 34
    # start
    box(d, 0, 100, 84, 50, "Dispatch", ["validate symbol,", "build snapshot"], fill=ACCENT_SOFT, fs=8.5)
    names = [("Bull", "growth, catalysts"), ("Bear", "debt, valuation"),
             ("Technical", "trend, RSI, MACD"), ("Macro", "rates, inflation")]
    xs = 118
    ys = [200, 150, 66, 16]
    for (n, s), y in zip(names, ys):
        box(d, xs, y, bw, bh, n, [s], fs=8.5)
        arrow(d, 84, 125, xs, y + bh / 2)
    d.add(String(xs + bw / 2, 118, "Round 1: parallel, independent", fontName="Body-I", fontSize=7,
                 fillColor=MUTED, textAnchor="middle"))
    mx = 258
    box(d, mx, 100, 96, 50, "Moderator", ["detect real", "contradictions"], fill=ACCENT_SOFT, fs=8.5)
    for y in ys:
        arrow(d, xs + bw, y + bh / 2, mx, 125)
    # decision
    dx = 386
    d.add(Polygon([dx, 125, dx + 26, 150, dx + 52, 125, dx + 26, 100], fillColor=colors.white,
                  strokeColor=ACCENT))
    d.add(String(dx + 26, 122, "debate?", fontName="Body-B", fontSize=7, fillColor=INK, textAnchor="middle"))
    arrow(d, mx + 96, 125, dx, 125)
    sx = W - 70
    box(d, sx - 30, 182, 100, bh, "Round 2", ["only involved agents"], fs=8.5)
    box(d, sx - 30, 40, 100, bh, "Synthesis", ["verdict + report"], fill=ACCENT_SOFT, fs=8.5)
    arrow(d, dx + 26, 150, sx - 10, 190, label="yes", lx=dx + 30, ly=176)
    arrow(d, dx + 26, 100, sx - 10, 66, label="no", lx=dx + 46, ly=94)
    arrow(d, sx + 40, 182, sx + 40, 74)
    d.add(String(sx + 44, 126, "then", fontName="Body-I", fontSize=7, fillColor=MUTED))
    # user objections
    box(d, mx - 6, 218, 108, 28, "User objection", fill=colors.HexColor("#FFF6E5"), stroke=WARN, fs=8.5)
    arrow(d, mx + 48, 218, mx + 48, 150, col=WARN)
    d.add(String(mx + 42, 186, "live, via WebSocket", fontName="Body-I", fontSize=7, fillColor=WARN, textAnchor="end"))
    return d


def prompt_anatomy():
    Wd, Hd = W, 236
    d = Drawing(Wd, Hd)
    # system box
    d.add(Rect(0, 0, 190, Hd, rx=6, ry=6, fillColor=ACCENT_SOFT, strokeColor=ACCENT))
    d.add(String(10, Hd - 18, "SYSTEM MESSAGE", fontName="Body-B", fontSize=8, fillColor=ACCENT))
    d.add(String(10, Hd - 30, "fixed per agent (prompts.py)", fontName="Body-I", fontSize=7, fillColor=MUTED))
    items = ["1  Persona (character, tone)", "2  Task list (what to argue)", "3  Output contract",
             "     text  +  ---METADATA---  +  JSON", "4  Constraints (data only,", "     no fallback as fresh)"]
    for i, t in enumerate(items):
        d.add(String(12, Hd - 54 - i * 16, t, fontName="Body", fontSize=8.2, fillColor=INK))
    # user box
    ux = 210
    d.add(Rect(ux, 0, Wd - ux, Hd, rx=6, ry=6, fillColor=colors.white, strokeColor=RULE))
    d.add(String(ux + 10, Hd - 18, "USER MESSAGE", fontName="Body-B", fontSize=8, fillColor=INK))
    d.add(String(ux + 10, Hd - 30, "assembled at run time (agents.py: create_agent_prompt)",
                 fontName="Body-I", fontSize=7, fillColor=MUTED))
    parts = [("Ticker, question, round number", colors.white),
             ("Real-time tool data (JSON) from the agent's own tools", colors.HexColor("#EEF4FB")),
             ("Data-quality block: source, as_of, fallback, missing fields", colors.HexColor("#EEF4FB")),
             ("Warnings: price is last close / fallback data / missing fields", colors.HexColor("#FFF6E5")),
             ("Round 2 only: opposing agents' main theses", colors.white),
             ("User objections aimed at this agent (or all agents)", colors.HexColor("#FFF6E5")),
             ("Anti-hallucination rule + output reminder", colors.HexColor("#FBEDEC"))]
    for i, (t, f) in enumerate(parts):
        y = Hd - 62 - i * 25
        d.add(Rect(ux + 10, y, Wd - ux - 20, 20, rx=3, ry=3, fillColor=f, strokeColor=RULE, strokeWidth=0.6))
        d.add(String(ux + 18, y + 6.5, t, fontName="Body", fontSize=8, fillColor=INK))
    return d


def confidence_bars():
    Wd, Hd = W, 120
    d = Drawing(Wd, Hd)
    comps = [("Evidence strength", 45, ACCENT), ("Data quality", 30, BLUE),
             ("Agreement (max 0.75)", 15, WARN), ("Contradiction resolution", 10, LOSS)]
    x = 0
    total_w = Wd
    for n, wgt, c in comps:
        w = total_w * wgt / 100
        d.add(Rect(x, 70, w - 2, 30, fillColor=c, strokeColor=None))
        d.add(String(x + (w - 2) / 2, 81, f"{wgt}%", fontName="Body-B", fontSize=9, fillColor=colors.white,
                     textAnchor="middle"))
        if wgt == 10:
            d.add(String(x + w - 2, 56, n, fontName="Body", fontSize=7.8, fillColor=INK, textAnchor="end"))
        elif wgt == 15:
            d.add(String(x + 2, 46, n, fontName="Body", fontSize=7.8, fillColor=INK))
        else:
            d.add(String(x + 2, 56, n, fontName="Body", fontSize=7.8, fillColor=INK))
        x += w
    d.add(String(0, 26, "score = 100 × (0.45·evidence + 0.30·quality + 0.15·agreement + 0.10·resolution)",
                 fontName="Mono", fontSize=8.5, fillColor=INK))
    d.add(String(0, 10, "Each component is 0–1. The score is an evidence index, not a calibrated probability.",
                 fontName="Body-I", fontSize=8, fillColor=MUTED))
    return d


# ---------- content ----------
story = []
story.append(NextPageTemplate("normal"))
story.append(Spacer(1, 9.2 * cm))
team = [["Team member"], ["Berkay Çevirici"], ["Orhan Çardak"], ["Berkay Avcıoğlu"],
        ["Batuhan Hasanoğlu"]]
story.append(P("<b>Project team</b>", "h2"))
for n in team[1:]:
    story.append(Paragraph(n[0], ParagraphStyle("tm", parent=ss["body"], fontSize=12, leading=19, spaceAfter=0)))
story.append(Spacer(1, 0.9 * cm))
story.append(P("<b>Course:</b> SENG 481 – Introduction to Generative AI<br/>"
               "<b>Deliverable:</b> Final Project Report<br/>"
               "<b>Submission deadline:</b> 18 December 2026", "body"))
story.append(Spacer(1, 0.6 * cm))
story.append(P("<i>BorsaMeclisi (“Stock Market Assembly”) is an educational research tool. "
               "Its outputs are not investment advice.</i>", "body"))
story.append(PageBreak())

toc = TableOfContents()
toc.levelStyles = [ss["toc1"]]
story.append(P("Contents", "h2"))
story.append(toc)
story.append(PageBreak())

# 1 Abstract
story.append(P("1. Abstract", "h1"))
story.append(P(
    "BorsaMeclisi is a web application that answers the question “should I look at this stock?” "
    "with a structured debate between four large-language-model (LLM) agents instead of a single chatbot "
    "reply. A Bull, a Bear, a Technical and a Macro agent each receive the same real-time market "
    "snapshot, argue from their own perspective, and must back every claim with data. A Moderator "
    "agent compares the four opinions, separates genuine contradictions from mere differences of "
    "perspective, and starts a targeted second round only when it is needed. A Synthesis agent then "
    "writes a final research report with a verdict (BUY, HOLD, SELL or WAIT), the points of agreement "
    "and disagreement, risks, and a rule-based 0–100 confidence score."))
story.append(P(
    "The system is built with FastAPI and LangGraph on the backend, Google Gemini models for generation, "
    "and React on the frontend. Agent output streams to the browser token by token, and the user can "
    "object to an agent while the debate is running; the moderator and the synthesis report must "
    "respond to that objection. The platform supports NASDAQ stocks, a personal "
    "portfolio, and a Telegram bot. In our tests, a full analysis completes in roughly 15–70 seconds, "
    "and a suite of 17 automated test files (101 test functions) passes."))

# 2 Intro
story.append(P("2. Introduction and Problem Statement", "h1"))
story.append(P(
    "Retail investors increasingly ask general-purpose chatbots about individual stocks. A single LLM "
    "answer has three weaknesses for this task. First, it is <b>one-sided</b>: the model tends to settle "
    "on one narrative and rarely presents the strongest counter-argument. Second, it is often "
    "<b>ungrounded</b>: without fresh data the model relies on what it memorised during training, which "
    "may be months old, and it can invent figures. Third, it is <b>opaque</b>: the user cannot see "
    "which evidence supports which conclusion, or how confident the answer should be."))
story.append(P(
    "BorsaMeclisi addresses these problems by turning the answer into a moderated debate. Different "
    "personas are forced to disagree, every agent works from the same verified data snapshot, and the "
    "final report keeps unresolved disagreements visible instead of hiding them. The project explores "
    "a central question of generative AI engineering: how prompt design, orchestration and grounding "
    "can make LLM output more balanced, more factual and easier to audit."))

# 3 Objectives
story.append(P("3. Objectives and Scope", "h1"))
story.extend(bullets([
    "<b>Multi-perspective analysis:</b> four specialised agents (growth, risk, technical, macro) analyse the same stock independently.",
    "<b>Grounded generation:</b> every agent receives real data from financial APIs and must cite metrics, sources and dates.",
    "<b>Efficient debate:</b> a moderator triggers a second round only for genuine, evidence-level contradictions.",
    "<b>Transparent output:</b> a final report with verdict, agreements, disagreements, risks, data limitations and a explainable confidence score.",
    "<b>Human in the loop:</b> the user can challenge any agent during the debate.",
    "<b>Real-time experience:</b> agent text streams live to the browser; Telegram delivers reports on mobile.",
    "<b>Resilience:</b> the system keeps working when an API key is invalid, a quota is exhausted or a data provider fails.",
]))
story.append(P(
    "<b>Scope.</b> The platform covers NASDAQ-listed stocks (plus NYSE symbols that Yahoo "
    "reports). Cryptocurrencies are explicitly rejected. The system is an "
    "educational research assistant; it does not trade and every report carries a disclaimer."))

# 4 Background
story.append(P("4. Background", "h1"))
story.append(P("4.1 Large language models and prompting", "h2"))
story.append(P(
    "LLMs generate text by predicting the next token, conditioned on a prompt. Chat-style models split "
    "the prompt into a <b>system message</b>, which sets the role and rules, and a <b>user message</b>, "
    "which carries the task. Sampling temperature controls how varied the output is. BorsaMeclisi uses "
    "both levers deliberately: each agent has its own system persona and its own temperature."))
story.append(P("4.2 Multi-agent debate", "h2"))
story.append(P(
    "Research on multi-agent debate (Du et al., 2023; Liang et al., 2023) shows that letting several "
    "LLM instances argue and then reconcile their answers can improve factuality and reasoning compared "
    "with a single pass. A known failure mode is that agents converge too quickly or argue past each "
    "other. Our design adds two safeguards: distinct, opposing personas, and a moderator that only "
    "forwards contradictions that concern the same topic and evidence."))
story.append(P("4.3 Orchestration with LangGraph", "h2"))
story.append(P(
    "LangGraph models an LLM workflow as a state graph: nodes are functions (here, agents), edges define "
    "the order, and conditional edges choose the next node at run time. A shared typed state carries the "
    "snapshot, arguments, contradictions and report between nodes. Parallel fan-out and fan-in are "
    "built in, which lets the four first-round agents run at the same time."))
story.append(P("4.4 Grounding and hallucination control", "h2"))
story.append(P(
    "Retrieval-style grounding places verified data inside the prompt so that the model reasons over "
    "it instead of its memory. BorsaMeclisi builds a single market snapshot per analysis and passes it, "
    "together with data-quality metadata, to every agent. Prompts tell agents to use only that data, to "
    "flag stale or fallback values, and not to invent companies, people or events."))

# 5 Architecture
story.append(P("5. System Architecture", "h1"))
story.append(P(
    "The system has three layers: clients, a FastAPI backend, and external data and model services. "
    "Figure 1 shows the components and how they call each other."))
story.append(KeepTogether([architecture(), P("Figure 1. System architecture.", "cap")]))
story.append(table([
    ["Component", "Responsibility"],
    ["API + WebSocket (main.py)", "REST endpoints for quotes, portfolio, reports and Telegram linking; a WebSocket per debate session that streams events and receives user objections."],
    ["Debate sessions", "Decouples the debate from the browser connection: events are stored and replayed, so a page refresh or reconnect resumes the same debate."],
    ["LangGraph graph (graph.py)", "Dispatch → four parallel agents → moderator → optional round 2 → synthesis."],
    ["Data layer", "Builds one shared snapshot per analysis from several providers and records source, timestamp and fallback status for each field."],
    ["LLM manager", "Calls Gemini with a pool of API keys and an ordered model list; classifies errors and fails over automatically."],
    ["Persistence", "SQLite via peewee: portfolio items, Telegram links and final reports (two-hour expiry)."],
    ["Telegram integration", "Bot that runs analyses from chat and receives reports from the web app."],
], [4.2 * cm, W - 4.2 * cm]))

# 6 Agents and prompts
story.append(CondPageBreak(6 * cm))
story.append(P("6. Agent Design and Prompt Engineering", "h1"))
story.append(P(
    "Prompt design is the core of BorsaMeclisi. Each agent is the same Gemini model, but it behaves "
    "differently because it receives a different system prompt, a different set of data tools and a "
    "different temperature. The prompts are written in Turkish because the product targets Turkish "
    "users; the excerpts below are translated into English."))
story.append(P("6.1 The four debating agents", "h2"))
story.append(table([
    ["Agent", "Persona in the system prompt", "Data tools", "Temp.", "Extra output field"],
    ["<b>Bull</b>", "Aggressive growth investor, “Peter Lynch + Cathie Wood”; optimistic but data-driven; talks about disruption, TAM and network effects.",
     "growth metrics, analyst consensus, positive catalysts", "0.7", "—"],
    ["<b>Bear</b>", "Risk-focused sceptic, “Michael Burry + Jim Chanos”; asks whether profits are real; must expose logical errors in the bull case.",
     "balance-sheet risks, valuation vs. sector, recent red flags", "0.5", "—"],
    ["<b>Technical</b>", "Chart and momentum specialist; “the trend is your friend”; speaks in RSI, MACD and moving averages; must give concrete levels.",
     "90-day price history and indicators", "0.3", "key_levels (support, resistance, stop-loss)"],
    ["<b>Macro</b>", "Big-picture investor in the style of Ray Dalio; places the stock in the economic regime (rates, inflation, sector rotation).",
     "macro indicators (FRED), sector context and news", "0.4", "macro_regime"],
], [2.0 * cm, 5.5 * cm, 3.9 * cm, 1.4 * cm, W - 12.8 * cm]))
story.append(Spacer(1, 6))
story.append(P(
    "The temperatures are chosen to match the role: the Bull needs persuasive, varied language (0.7), "
    "while the Technical agent must reproduce exact price levels (0.3). Giving each agent only its own "
    "tools keeps the perspectives separate: the Bull never sees the red-flag list, and the Bear never "
    "sees the positive catalysts."))

story.append(P("6.2 Anatomy of an agent prompt", "h2"))
story.append(P(
    "Every agent call consists of two messages. The system message is fixed per agent. The user message "
    "is assembled at run time from the current state of the debate (Figure 2)."))
story.append(KeepTogether([prompt_anatomy(), P("Figure 2. How an agent prompt is built.", "cap")]))
story.append(P("Bull agent system prompt (translated excerpt):", "body"))
story.append(codebox("""
You are the "Bull" agent, an aggressive growth-investor AI.
CHARACTER: a mix of Peter Lynch and Cathie Wood. Optimistic but data-driven.
YOUR TASK:
 1. Produce the BUY theses for the given stock.
 2. Speak ONLY with data that comes from your tools.
 3. Support your arguments with concrete numbers.
 4. Risks exist, but focus on the opportunity.
 5. If the data is really bad, say "This stock does not fit my portfolio".
OUTPUT FORMAT: first your natural speech (max 200 words), then write exactly
"---METADATA---" and below it this JSON:
 { "stance": "bullish", "time_horizon": "short|medium|long",
   "main_thesis": "...", "claims": [{ "claim", "topic", "metric", "value",
   "source", "as_of", "time_horizon", "uncertainty" }],
   "evidence": [...], "risks": [...], "confidence_self": 0.8,
   "data_limitations": [...], "spoken_text": "..." }
CONSTRAINTS: use ONLY snapshot data; do not present fallback/stale data as
current evidence; if as_of is unknown, say so.
"""))
story.append(Spacer(1, 6))
story.append(P("The run-time user message ends with an explicit grounding rule (translated):", "body"))
story.append(codebox("""
Stock: NVDA   Round: 1
REAL-TIME DATA FROM TOOLS: { ...JSON from the agent's tools... }
DATA QUALITY (source / as_of / is_fallback / missing fields): { ... }
WARNING: the price is not live, it is the last close. Do not present it as live.
User objections (TAKE THIS INTO ACCOUNT): - <objection text>
Support your argument with data. First write your speech (max 200 words),
then exactly ---METADATA--- and the JSON.
RULE: do NOT invent companies, people, events or historical comparisons that
do not appear in the data or headlines above. For null fields, say only
"no data for this metric".
"""))

story.append(P("6.3 Structured output contract", "h2"))
story.append(P(
    "Each agent must answer in two parts separated by the literal marker <font name='Mono'>---METADATA---</font>. "
    "The first part is natural speech that streams to the user in real time; the second is JSON that "
    "the program reads. This hybrid design gives a readable debate and machine-checkable claims at the "
    "same time. Every claim carries its metric, value, source, date, time horizon and uncertainty, which "
    "the moderator later uses to decide whether two claims really conflict."))
story.append(P(
    "LLM output is not always valid JSON, so the parser is defensive: it strips code fences, extracts "
    "the outermost object, repairs trailing commas, and if the JSON is still broken it recovers the "
    "stance, main thesis and time horizon with regular expressions. A response that cannot be parsed "
    "is marked as failed for that agent only; the other agents continue."))

story.append(P("6.4 The Moderator", "h2"))
story.append(P(
    "The Moderator (“Speaker of the Assembly”) receives all first-round outputs and must return "
    "only raw JSON listing contradictions. Its prompt defines precisely what is <i>not</i> a contradiction:"))
story.extend(bullets([
    "different time horizons (short vs. long term) on their own;",
    "different areas of expertise (technical vs. macro) on their own;",
    "Bull and Bear pointing in opposite directions on their own.",
]))
story.append(P(
    "A real contradiction is two claims about the same topic that invalidate each other, conflicting "
    "evidence, or the same data interpreted in opposite ways. Each contradiction has an id, the two "
    "agents and claims, evidence on both sides, a severity, and a <font name='Mono'>requires_debate</font> flag. "
    "Only contradictions with <font name='Mono'>requires_debate = true</font> trigger round 2. The moderator "
    "runs at temperature 0.2 for consistency, and any user objections are added to its prompt."))

story.append(P("6.5 Targeted second round", "h2"))
story.append(P(
    "In round 2, only the agents named in a contradiction speak, and each receives only the "
    "contradictions that concern it plus the opposing claim and evidence. The instruction tells the agent "
    "to re-evaluate its own claim and <b>change its position if needed</b>. The JSON reply records the "
    "original position, the counter-argument, supporting evidence, the revised position and a "
    "<font name='Mono'>position_changed</font> flag. This keeps the debate focused and saves model calls: in "
    "many runs the moderator finds no real contradiction and round 2 is skipped."))

story.append(P("6.6 Synthesis", "h2"))
story.append(P(
    "The Synthesis agent reads round 1, the contradictions, round 2 and user objections, and returns "
    "raw JSON with a verdict (BUY / HOLD / SELL / WAIT), a one-line summary, convergence and divergence "
    "points, key arguments and risks by agent, items to watch, resolved and unresolved points, data "
    "limitations, a note on round 2, a reply to user objections and a disclaimer. Its prompt forbids "
    "forcing a consensus and forbids describing a round 2 that did not take place. If the synthesis "
    "call fails, a rule-based fallback builds the verdict from the agents' stances, so the user still "
    "receives a report, clearly labelled as automatic."))

# 7 Orchestration
story.append(P("7. Debate Orchestration", "h1"))
story.append(P(
    "Figure 3 shows the LangGraph state graph. The dispatch node validates the symbol and builds the "
    "snapshot; if the symbol is invalid the graph ends without any LLM call. The four agents then run "
    "in parallel and independently, so no agent is anchored by another's opinion. The moderator joins "
    "their outputs, and a conditional edge chooses round 2 or goes straight to synthesis."))
story.append(KeepTogether([graph_flow(), P("Figure 3. LangGraph debate flow with live user objections.", "cap")]))
story.append(P(
    "While the graph runs, the backend converts LangGraph's event stream into WebSocket messages: phase "
    "changes, agent tokens, agent results, contradictions and the final report. The user can send an "
    "objection to one agent or to all agents at any time. The server validates the target, limits each "
    "session to ten objections of at most 500 characters, acknowledges it, and adds it to the state so "
    "that the moderator and synthesis prompts include it. The final report has a dedicated “User "
    "objections” section answering each one."))

# 8 Confidence
story.append(P("8. Confidence Score", "h1"))
story.append(P(
    "LLMs are poorly calibrated when asked for their own confidence, so BorsaMeclisi computes the "
    "confidence score with a transparent formula rather than asking the model. Four components, each "
    "between 0 and 1, are combined with fixed weights (Figure 4)."))
story.append(KeepTogether([confidence_bars(), P("Figure 4. Weights of the confidence score.", "cap")]))
story.append(table([
    ["Component", "How it is measured"],
    ["Evidence strength", "Number of evidence items and claims (plus round-2 supporting evidence) relative to six per successful agent, capped at 1."],
    ["Data quality", "Starts at 1 and is reduced for missing fields (8% each, up to 40%), fallback data (15%), a stale price (10%), provider errors, a failed round 2 or failed agents."],
    ["Agreement", "Share of agents holding the majority stance, compressed so that agreement alone contributes at most 0.75."],
    ["Contradiction resolution", "Share of debated contradictions where at least one agent changed position; 1 when no debate was needed."],
], [4.2 * cm, W - 4.2 * cm]))
story.append(Spacer(1, 4))
story.append(P(
    "The design ensures that unanimous agents with poor data cannot produce a high score, and the "
    "interface states explicitly that the number is not a calibrated probability."))

# 9 Data
story.append(P("9. Data Layer", "h1"))
story.append(P(
    "Before any agent runs, the data layer builds one shared market snapshot. All agents read the same "
    "snapshot, which makes their arguments comparable and avoids duplicate API calls. Each field records "
    "its source, its timestamp and whether it came from a fallback."))
story.append(table([
    ["Provider", "Data used", "Used by"],
    ["Finnhub", "Live quote, company profile, fundamentals (growth, margins, ROE, debt/equity), analyst recommendations", "Bull, Bear"],
    ["Yahoo Finance", "Symbol detection, 90-day price history, fallback prices and fundamentals", "Technical, all"],
    ["SEC EDGAR", "Free cash flow from company filings (US companies)", "Bear"],
    ["FRED (St. Louis Fed)", "Fed funds rate, inflation (CPI), unemployment, 10-year Treasury yield", "Macro"],
    ["NewsAPI", "Recent company and sector headlines", "Bull, Bear, Macro"],
], [3.4 * cm, W - 6.2 * cm, 2.8 * cm]))
story.append(Spacer(1, 6))
story.append(P(
    "Technical indicators (moving averages, RSI-14, MACD, support and resistance) are computed locally "
    "from the price history with pandas. Responses are cached to respect provider rate limits. During "
    "development we found that Finnhub reports percentages as whole numbers (e.g. ROE 106.67) and "
    "debt-to-equity as a ratio; the data layer now normalises these units and passes missing values as "
    "null instead of zero, so agents do not argue from fabricated zeros."))

# 10 Reliability
story.append(P("10. LLM Reliability Engineering", "h1"))
story.append(P(
    "A live demo depends on an external model API with free-tier quotas. The LLM manager therefore "
    "treats failures as normal events rather than exceptions:"))
story.extend(bullets([
    "<b>Key pool:</b> several Gemini API keys are rotated; an invalid key is removed from the pool at its first failure.",
    "<b>Model fallback:</b> an ordered list of free models (configured with GEMINI_MODELS) is tried in sequence; paid models are filtered out.",
    "<b>Error classification:</b> 429 (quota), 5xx (server), 401/403 (auth) and 400 errors are handled differently, with cooldowns for exhausted keys.",
    "<b>Fast failure:</b> LangChain's internal retries are limited to one, so a bad key no longer blocks an agent for a minute.",
    "<b>Content normalisation:</b> Gemini sometimes returns a list of content parts instead of a string; responses and streamed chunks are converted to plain text.",
    "<b>Isolation:</b> a failed agent produces a clearly marked failed result; the debate continues with the others.",
]))

# 11 Implementation
story.append(P("11. Implementation", "h1"))
story.append(table([
    ["Layer", "Technologies"],
    ["Backend", "Python 3.12, FastAPI 0.115, Uvicorn, LangGraph 0.2.50, LangChain Google GenAI 2.1.12, pandas, yfinance, peewee (SQLite)"],
    ["Models", "Google Gemini (free tier); gemini-2.5-flash in our deployment, with automatic fallback to other free models"],
    ["Frontend", "React 18, TypeScript 5.6, Vite 5, Zustand, Tailwind CSS, Framer Motion, Recharts"],
    ["Real time", "WebSocket per debate session with event replay; token-level streaming"],
    ["Messaging", "Telegram Bot API (long polling; optional webhook protected by a secret token)"],
], [3 * cm, W - 3 * cm]))
story.append(Spacer(1, 6))
story.append(P("11.1 User-facing features", "h2"))
story.extend(bullets([
    "<b>Live debate stage:</b> four agent cards show text as it is generated, with a five-step progress bar (data, round 1, moderator, round 2, report).",
    "<b>Objections:</b> an “Object” button on each agent card sends a challenge during the debate.",
    "<b>Research report:</b> verdict, confidence breakdown, 90-day price chart, agent confidence radar chart, scenarios, agreements and disagreements, risks, data limitations.",
    "<b>Portfolio:</b> users track positions with live prices and profit/loss, and launch a quick analysis or a full debate from a holding.",
    "<b>Telegram:</b> users send a ticker to the bot and receive the analysis in chat, or link their account with a one-time code to forward web reports.",
    "<b>Themes:</b> light, dark and system themes.",
]))
story.append(P("11.2 Security and abuse prevention", "h2"))
story.extend(bullets([
    "Anonymous per-browser user ids isolate portfolios and reports between users; CORS is restricted to configured origins.",
    "API keys stay in a server-side .env file, are never sent to the client and are redacted from logs and errors.",
    "The Telegram webhook requires a secret header; the bot allows one analysis per chat every two minutes and at most two concurrent analyses, protecting the shared quota.",
    "Telegram linking uses short-lived one-time codes, so reports are delivered only to the person who proved access to both accounts.",
]))

# 12 Testing
story.append(P("12. Testing and Quality Assurance", "h1"))
story.append(P(
    "The backend has 17 test files with 101 test functions. They run without network or LLM access by "
    "mocking providers, and each uses its own temporary SQLite database. They cover symbol detection, "
    "caching, the debate session store and replay, user isolation and CORS, Telegram integration, "
    "report storage, prompt parsing, the synthesis fallback and the confidence score. The frontend is "
    "checked with TypeScript, ESLint and a production build."))
story.append(P(
    "A structured review before the final demo found and fixed the following issues:", "body"))
story.append(table([
    ["Issue found", "Effect", "Fix"],
    ["Gemini returned content as a list of parts", "Agent crashed (AttributeError)", "Normalise every response and stream chunk to plain text"],
    ["Truncated or malformed JSON after ---METADATA---", "Agent stance shown as “unknown”", "Higher token limits; tolerant JSON parser with regex recovery"],
    ["Finnhub units (percent vs. fraction)", "Agents cited values 100× too large", "Unit normalisation; missing values passed as null"],
    ["Invalid key retried six times", "One agent delayed by about 60 s", "Retries limited to one; invalid keys removed from the pool"],
    ["Synthesis failure lost the report", "Empty result after a full debate", "Rule-based fallback report"],
    ["Objection button not wired to the backend", "User input ignored", "WebSocket objection channel into moderator and synthesis"],
    ["Yahoo search sometimes returns an empty list", "Valid symbols rejected for five minutes", "Second check through the Yahoo chart endpoint"],
    ["Tests cleared the real database", "Saved reports disappeared", "Isolated temporary database per test file"],
    ["Agents invented unrelated companies and events", "Hallucinated comparisons", "Explicit anti-hallucination rule in every prompt"],
], [4.7 * cm, 4.0 * cm, W - 8.7 * cm]))

# 13 Results
story.append(CondPageBreak(6 * cm))
story.append(P("13. Results and Demonstration", "h1"))
story.append(P(
    "The screenshots below come from a live NVDA analysis on 13 December 2026 with real data and real "
    "Gemini calls. The interface is in Turkish, the product's target language."))
story.append(img("landing.png", W * 0.8, "Figure 5. Landing page: the user enters a NASDAQ symbol and sees the four agent desks."))
story.append(img("live_debate.png", W * 0.8, "Figure 6. Round 1 in progress: the Bear agent’s argument streams live; the progress bar shows the current phase."))
story.append(img("report.png", W * 0.8, "Figure 7. Final report: verdict WAIT, confidence 92.5 with its four components, 90-day price chart and agent confidence radar."))
story.append(P("13.1 Observed behaviour", "h2"))
story.append(table([
    ["Ticker", "Agent stances (Bull / Bear / Technical / Macro)", "Round 2", "Verdict", "Confidence"],
    ["NVDA", "bullish / bearish / bearish / mixed", "not needed", "WAIT", "92.5"],
    ["MSFT", "bullish / bearish / bearish / mixed", "not needed", "HOLD", "92.5"],
    ["AAPL", "bullish / bearish / bearish / neutral", "not needed", "HOLD", "90.6"],
], [1.6 * cm, 6.4 * cm, 2.2 * cm, 1.8 * cm, W - 12.0 * cm]))
story.append(Spacer(1, 6))
story.append(P(
    "In the NVDA run the four first-round agents finished in parallel within about 12 seconds, the "
    "moderator took about 6 seconds and the synthesis about 11 seconds. The personas produced visibly "
    "different reasoning from the same snapshot: the Bull emphasised 93% revenue growth and 75% gross "
    "margin, the Bear the price-to-book and price-to-sales ratios against a sector median, the Technical "
    "agent the price below its 20-day average with RSI near 33, and the Macro agent a 3.88% Fed funds "
    "rate and 3.73% inflation. In the AAPL and MSFT runs, user objections sent during the debate were "
    "answered with data in the report (for example, the valuation objection on MSFT was answered by "
    "citing the P/S ratio of 9.43 and capital-expenditure pressure on free cash flow)."))
story.append(P(
    "The moderator did not open round 2 in these runs. Bull and Bear disagreed in direction, but they "
    "argued about different evidence (growth versus valuation), which the moderator prompt explicitly "
    "does not count as a contradiction. This is the intended behaviour: it avoids spending model calls "
    "on debates that would not change the conclusion."))

# 14 Limitations
story.append(P("14. Limitations and Ethical Considerations", "h1"))
story.extend(bullets([
    "<b>Not investment advice.</b> The output is educational; every report says so, and the system cannot place trades.",
    "<b>Residual hallucination.</b> Grounding and explicit rules reduce, but cannot eliminate, invented details. Claims carry sources so users can verify them.",
    "<b>Free-tier dependency.</b> Quotas on Gemini, Finnhub and NewsAPI limit throughput; some Finnhub endpoints (e.g. analyst price targets) require a paid plan and are skipped.",
    "<b>Data freshness.</b> Outside market hours prices are last closes; the system labels these instead of presenting them as live.",
    "<b>Persona bias.</b> Investor-style personas are a prompting device; they make the arguments sharper but are not a model of those real investors.",
    "<b>Confidence score.</b> It is a heuristic evidence index, not a probability of being right.",
    "<b>Privacy.</b> No accounts or personal data are required; identities are anonymous browser ids.",
]))

# 15 Future
story.append(P("15. Future Work", "h1"))
story.extend(bullets([
    "Back-testing past verdicts against later price moves to evaluate and calibrate the confidence score.",
    "Retrieval over earnings-call transcripts and annual reports for deeper fundamental analysis.",
    "Additional agents, such as an ESG or sector-specialist agent, selected dynamically by the moderator.",
    "Multi-round debate with a convergence criterion when a contradiction is severe.",
    "English-language interface and prompts for a wider audience.",
]))

# 16 Conclusion
story.append(P("16. Conclusion", "h1"))
story.append(P(
    "BorsaMeclisi shows that the quality of generative-AI output depends as much on the system around "
    "the model as on the model itself. Distinct personas, a shared grounded snapshot, a strict output "
    "contract, a moderator that filters for real contradictions and a transparent confidence formula "
    "turn one general-purpose model into a balanced, auditable research process. The live, interruptible "
    "debate makes the reasoning visible and lets the user take part in it. The engineering work on "
    "parsing, error handling and data units was essential to make the system reliable enough for a live "
    "demonstration."))

# References
story.append(P("References", "h1"))
refs = [
    "Du, Y., Li, S., Torralba, A., Tenenbaum, J. B., &amp; Mordatch, I. (2023). <i>Improving Factuality and Reasoning in Language Models through Multiagent Debate.</i> arXiv:2305.14325.",
    "Liang, T., He, Z., Jiao, W., et al. (2023). <i>Encouraging Divergent Thinking in Large Language Models through Multi-Agent Debate.</i> arXiv:2305.19118.",
    "Lewis, P., et al. (2020). <i>Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.</i> NeurIPS 2020.",
    "LangChain. <i>LangGraph documentation.</i> https://langchain-ai.github.io/langgraph/",
    "Google. <i>Gemini API documentation.</i> https://ai.google.dev/gemini-api/docs",
    "Finnhub. <i>Stock API documentation.</i> https://finnhub.io/docs/api",
    "Federal Reserve Bank of St. Louis. <i>FRED API.</i> https://fred.stlouisfed.org/docs/api/fred/",
    "U.S. Securities and Exchange Commission. <i>EDGAR APIs.</i> https://www.sec.gov/edgar/sec-api-documentation",
    "NewsAPI. <i>Documentation.</i> https://newsapi.org/docs",
    "FastAPI. <i>Documentation.</i> https://fastapi.tiangolo.com/",
]
for i, r in enumerate(refs, 1):
    story.append(Paragraph(f"[{i}] {r}", ParagraphStyle("ref", parent=ss["body"], alignment=TA_LEFT,
                                                         leftIndent=18, firstLineIndent=-18, fontSize=9.4, leading=13)))

doc = Doc(OUT, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2.2 * cm,
          bottomMargin=2.3 * cm, title="BorsaMeclisi – SENG 481 Final Project Report",
          author="Berkay Çevirici, Orhan Çardak, Berkay Avcıoğlu, Batuhan Hasanoğlu")
frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
doc.addPageTemplates([PageTemplate(id="cover", frames=[frame], onPage=on_cover),
                      PageTemplate(id="normal", frames=[frame], onPage=on_page)])
doc.multiBuild(story)
print("ok", OUT)
