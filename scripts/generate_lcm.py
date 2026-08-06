from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import Paragraph
from reportlab.pdfgen import canvas


OUT = Path("output/pdf/Nurul_Nabiha_Lean_Canvas_Model.pdf")
OUT.parent.mkdir(parents=True, exist_ok=True)

FONT_REGULAR = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FONT_HAND = "/System/Library/Fonts/Noteworthy.ttc"
pdfmetrics.registerFont(TTFont("Arial", FONT_REGULAR))
pdfmetrics.registerFont(TTFont("Arial-Bold", FONT_BOLD))
pdfmetrics.registerFont(TTFont("Noteworthy", FONT_HAND, subfontIndex=0))

PAGE_W, PAGE_H = landscape(A4)
c = canvas.Canvas(str(OUT), pagesize=(PAGE_W, PAGE_H))
c.setTitle("Lean Canvas Model - Industrial Disaster Response Management System")
c.setAuthor("Nurul Nabiha Binti Shahariman")

INK = colors.HexColor("#4D4552")
PAPER = colors.HexColor("#FFFDF9")
LILAC = colors.HexColor("#EEE7F7")
LILAC_HEAD = colors.HexColor("#8C79A8")
BLUSH = colors.HexColor("#F9E5E8")
BLUSH_HEAD = colors.HexColor("#C87F8E")
SAGE = colors.HexColor("#E7F0E8")
SAGE_HEAD = colors.HexColor("#77927C")
BUTTER = colors.HexColor("#FFF1C9")
BUTTER_HEAD = colors.HexColor("#C19A45")
SKY = colors.HexColor("#E4F1F6")
SKY_HEAD = colors.HexColor("#6D98A8")
GREY = colors.HexColor("#F7F4F1")
LINE = colors.HexColor("#C9BEC9")


def draw_paragraph(text, x, y, w, h, size=8.6, leading=10.3, colour=INK,
                   align=TA_LEFT, bold=False):
    style = ParagraphStyle(
        "box",
        fontName="Arial-Bold" if bold else "Arial",
        fontSize=size,
        leading=leading,
        textColor=colour,
        alignment=align,
        spaceAfter=0,
        splitLongWords=False,
    )
    p = Paragraph(text, style)
    _, ph = p.wrap(w, h)
    p.drawOn(c, x, y + h - ph)


def box(x, y, w, h, title, body, fill, head, title_size=8.2, body_size=6.2):
    # Small offset shadow and rounded pastel card, like a student-made canvas.
    c.setFillColor(colors.Color(0.25, 0.20, 0.28, alpha=0.08))
    c.roundRect(x + 1.2 * mm, y - 1.2 * mm, w, h, 3 * mm, fill=1, stroke=0)
    c.setFillColor(fill)
    c.setStrokeColor(LINE)
    c.setLineWidth(0.65)
    c.roundRect(x, y, w, h, 3 * mm, fill=1, stroke=1)
    head_h = 9 * mm
    c.setFillColor(head)
    c.roundRect(x + 2.5 * mm, y + h - 6 * mm, w - 5 * mm, 8 * mm, 2 * mm,
                fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Noteworthy", title_size)
    c.drawString(x + 4.5 * mm, y + h - 3.8 * mm, title)
    draw_paragraph(body, x + 3 * mm, y + 2.5 * mm, w - 6 * mm,
                   h - head_h - 3 * mm, body_size, body_size + 1.25, INK)


# Warm paper background with faint notebook dots.
c.setFillColor(PAPER)
c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
c.setFillColor(colors.HexColor("#E9E3E9"))
for gx in range(8, int(PAGE_W / mm), 8):
    for gy in range(8, int(PAGE_H / mm), 8):
        c.circle(gx * mm, gy * mm, 0.22 * mm, fill=1, stroke=0)

# Personal title area.
c.setFillColor(LILAC)
c.roundRect(8 * mm, PAGE_H - 22 * mm, PAGE_W - 16 * mm, 16 * mm,
            5 * mm, fill=1, stroke=0)
title_style = ParagraphStyle(
    "main-title", fontName="Noteworthy", fontSize=15, leading=17,
    textColor=INK, alignment=TA_CENTER,
)
p = Paragraph("My Lean Canvas", title_style)
_, ph = p.wrap(60 * mm, 9 * mm)
p.drawOn(c, 12 * mm, PAGE_H - 17 * mm)
draw_paragraph(
    "Industrial Disaster Response Management System",
    70 * mm, PAGE_H - 17 * mm, 155 * mm, 8 * mm,
    10.5, 12, INK, TA_CENTER, bold=True,
)
draw_paragraph(
    "Nurul Nabiha Binti Shahariman  |  2023298712",
    PAGE_W - 73 * mm, PAGE_H - 17 * mm, 63 * mm, 8 * mm,
    6.8, 8, INK, TA_LEFT,
)

margin = 7 * mm
gap = 2.5 * mm
bottom_h = 34 * mm
top_y = 44 * mm
top_h = PAGE_H - 24 * mm - top_y - 5 * mm

col_w = (PAGE_W - 2 * margin - 4 * gap) / 5
x1 = margin
x2 = x1 + col_w + gap
x3 = x2 + col_w + gap
x4 = x3 + col_w + gap
x5 = x4 + col_w + gap
half_h = (top_h - gap) / 2

problem = """
<b>1.</b> During an industrial accident, incident, shelter and responder details may be scattered across different records. This makes it harder to get a clear picture quickly.<br/><br/>
<b>2.</b> It is difficult to estimate how many people may be affected and which nearby areas face the highest risk using manual assessment alone.<br/><br/>
<b>3.</b> Alerts and resource decisions can take longer when teams still depend on calls, messages and spreadsheets.
"""

alternatives = """
Spreadsheets, phone calls, WhatsApp or Telegram groups, separate GIS maps and manual calculations.
"""

solution = """
<b>•</b> One web system for incident reports, GIS risk maps and victim estimates.<br/><br/>
<b>•</b> Automatic alerts on the dashboard and through Telegram when a new incident is reported.<br/><br/>
<b>•</b> Shelter suggestions, occupancy details and responder information to support the next action.
"""

metrics = """
<b>•</b> How quickly an alert is sent<br/>
<b>•</b> Difference between predicted and actual victims<br/>
<b>•</b> Telegram messages delivered successfully<br/>
<b>•</b> Time needed to find a suitable shelter<br/>
<b>•</b> Number of system tests passed
"""

uvp = """
<b>A simpler way for response teams to understand an industrial incident and decide what to do next.</b><br/><br/>
Instead of checking several tools, users can view the location, estimate the possible impact, send an alert and check nearby response support in one system.
"""

concept = """
Like a shared emergency noticeboard, but with maps and predictions.
"""

advantage = """
The system is designed around Malaysian industrial-disaster scenarios rather than general disaster mapping.<br/><br/>
It combines local industrial-zone, population, shelter and responder information with a complete reporting-to-response workflow. The dataset can become more useful as verified local incident records are added.
"""

channels = """
<b>•</b> Small pilot with a local authority or response team<br/>
<b>•</b> Demonstration to relevant agencies<br/>
<b>•</b> User training and workshops<br/>
<b>•</b> University and industry showcases
"""

customers = """
<b>Main users</b><br/>
• Disaster operation centres<br/>
• Fire and rescue authorities<br/>
• Local councils and emergency coordinators<br/><br/>
<b>Other users</b><br/>
• Industrial safety officers<br/>
• Shelter and resource coordinators
"""

early = """
A district or state response team that manages industrial areas and is willing to try a shared digital system.
"""

costs = """
<b>•</b> Development and maintenance&nbsp;&nbsp;&nbsp;
<b>•</b> Hosting and database services&nbsp;&nbsp;&nbsp;
<b>•</b> GIS data updates&nbsp;&nbsp;&nbsp;
<b>•</b> Model testing and retraining&nbsp;&nbsp;&nbsp;
<b>•</b> Security and backups&nbsp;&nbsp;&nbsp;
<b>•</b> Training and technical support
"""

revenue = """
<b>•</b> Annual licence or hosted subscription for an agency&nbsp;&nbsp;&nbsp;
<b>•</b> Setup and customisation fee&nbsp;&nbsp;&nbsp;
<b>•</b> Maintenance and training package&nbsp;&nbsp;&nbsp;
<b>•</b> Pilot funding, research grants or agency collaboration
"""

# Compact, slightly uneven sticky-note arrangement.
box(x1, 99 * mm, col_w, 79 * mm, "Problem", problem,
    SKY, SKY_HEAD, body_size=5.8)
box(x1, 58 * mm, col_w, 37 * mm, "What is used now?", alternatives,
    BUTTER, BUTTER_HEAD, title_size=7.4, body_size=5.8)

box(x2, 126 * mm, col_w, 52 * mm, "Solution", solution,
    LILAC, LILAC_HEAD, body_size=5.8)
box(x2, 82 * mm, col_w, 40 * mm, "Key Metrics", metrics,
    SAGE, SAGE_HEAD, body_size=5.7)

box(x3, 116 * mm, col_w, 62 * mm, "Unique Value Proposition", uvp,
    BLUSH, BLUSH_HEAD, title_size=7.2, body_size=6.0)
box(x3, 78 * mm, col_w, 34 * mm, "Simple Concept", concept,
    SKY, SKY_HEAD, title_size=7.7, body_size=6.0)

box(x4, 123 * mm, col_w, 55 * mm, "Unfair Advantage", advantage,
    BUTTER, BUTTER_HEAD, title_size=7.8, body_size=5.7)
box(x4, 82 * mm, col_w, 37 * mm, "Channels", channels,
    SKY, SKY_HEAD, body_size=5.7)

box(x5, 119 * mm, col_w, 59 * mm, "Customer Segments", customers,
    LILAC, LILAC_HEAD, title_size=7.8, body_size=5.8)
box(x5, 78 * mm, col_w, 37 * mm, "Early Adopters", early,
    BLUSH, BLUSH_HEAD, title_size=7.7, body_size=5.8)

bottom_y = 21 * mm
bottom_gap = 2.5 * mm
bottom_w = (PAGE_W - 2 * margin - bottom_gap) / 2
box(margin, bottom_y, bottom_w, 33 * mm, "Cost Structure", costs,
    GREY, SAGE_HEAD, body_size=5.9)
box(margin + bottom_w + bottom_gap, bottom_y, bottom_w, 33 * mm,
    "Revenue Streams", revenue, GREY, BLUSH_HEAD, body_size=5.9)

# Approval area
c.setStrokeColor(INK)
c.setLineWidth(0.7)
sig_x = PAGE_W - 65 * mm
sig_y = 8 * mm
c.line(sig_x, sig_y, sig_x + 24 * mm, sig_y)
c.line(sig_x + 29 * mm, sig_y, sig_x + 53 * mm, sig_y)
draw_paragraph("Supervisor's signature", sig_x, sig_y - 4.5 * mm, 24 * mm, 4 * mm,
               4.7, 5.5, INK, TA_CENTER)
draw_paragraph("Date", sig_x + 29 * mm, sig_y - 4.5 * mm, 24 * mm, 4 * mm,
               4.7, 5.5, INK, TA_CENTER)

c.save()
print(OUT.resolve())
