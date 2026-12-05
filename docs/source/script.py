"""5-minute smart-board walkthrough script, text-only PDF."""
import sys
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

OUT = sys.argv[1]
pdfmetrics.registerFont(TTFont("DV", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"))
pdfmetrics.registerFont(TTFont("DVB", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("DVI", "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf"))
from reportlab.pdfbase.pdfmetrics import registerFontFamily
registerFontFamily("DV", normal="DV", bold="DVB", italic="DVI", boldItalic="DVB")

base = ParagraphStyle("b", fontName="DV", fontSize=10, leading=14.5, spaceAfter=4)
title = ParagraphStyle("t", parent=base, fontName="DVB", fontSize=18, leading=22, spaceAfter=4)
sub = ParagraphStyle("s", parent=base, fontSize=10, leading=14, spaceAfter=10)
h = ParagraphStyle("h", parent=base, fontName="DVB", fontSize=12.5, leading=16, spaceBefore=12, spaceAfter=4)
h3 = ParagraphStyle("h3", parent=base, fontName="DVB", fontSize=10.5, leading=14, spaceBefore=6, spaceAfter=2)
do = ParagraphStyle("do", parent=base, leftIndent=14, firstLineIndent=-14)
say = ParagraphStyle("say", parent=base, leftIndent=14, firstLineIndent=-14)
small = ParagraphStyle("sm", parent=base, fontSize=8.5, leading=12)

story = []
A = story.append


def beat(time, name, screen, doing, saying, backup=None):
    block = [Paragraph(f"{time}   {name}", h), Paragraph(f"<b>Screen:</b> {screen}", base)]
    for d in doing:
        block.append(Paragraph(f"DO  &nbsp;{d}", do))
    for s in saying:
        block.append(Paragraph(f"SAY &nbsp;<i>“{s}”</i>", say))
    if backup:
        block.append(Paragraph(f"<b>If it does not go to plan:</b> {backup}", small))
    A(KeepTogether(block))


A(Paragraph("CarbonKhata: 5-minute walkthrough script", title))
A(Paragraph("For a recorded demo on a smart board. Text only. Every company, person and figure in the product is fictional demo data.", sub))

A(Paragraph("Roles", h))
A(Paragraph("<b>Presenter</b> stands at the board, touches the screen and speaks. <b>Second person</b> (optional) stays at the laptop keyboard and is ready to switch tabs or press a backup button. If you present alone, the presenter does both.", base))

A(Paragraph("Before you record (10 minutes)", h))
for t in [
    "Start everything with scripts/dev.ps1. Check five addresses open: product http://localhost:5173, API http://localhost:8000/docs, dummy API hub http://localhost:9000/_admin, WhatsApp simulator http://localhost:9000/_whatsapp, demo controls http://localhost:5174.",
    "Let the plant run at 60× for at least 30 real minutes before recording, so the Energy screen has a full 24 hours to compare. Then set the speed to 5× for the recording.",
    "Browser: one window, full screen (F11), zoom 125% so text reads on the board. Open the tabs in this order, left to right: 1 Product (signed in as Priya, Accounts & ESG custodian), 2 Demo controls, 3 WhatsApp simulator, 4 Hub control room, 5 a spare product tab signed in as OEM A.",
    "On the hub control room press Reset on every provider, so nothing starts in a failed state.",
    "Turn off notifications and screen savers on the laptop. Set the smart board to touch mode; use a single tap, never a long press.",
    "Do one dry run with a stopwatch. The timings below add up to exactly 5:00, with a few seconds of slack in the last beat.",
]:
    A(Paragraph(f"•  {t}", do))

A(Paragraph("The script", h))
A(Paragraph("Each beat lists what is on the board, what to touch (DO) and what to say (SAY). Say the lines in your own words; the content matters, not the exact wording.", base))

beat("0:00 – 0:25", "Open: the problem", "Tab 1, Live plant (Vardhan Body Works).",
     ["Stand beside the board, not in front of it. Point at the plant name and the LIVE tag."],
     ["Indian MSMEs are being asked by their buyers, lenders and regulators to prove their carbon numbers. Most keep stock on paper and pay power bills they cannot control.",
      "CarbonKhata turns the registers they already keep into a verified carbon ledger, and runs their energy so the same plant costs less and emits less. This is a tipper-body plant, live."])

beat("0:25 – 1:10", "Measure, and catch a mistake", "Tab 1 Live plant, then Tab 2 Demo controls, then back.",
     ["Point at the meter tiles moving, then at the Held for review tile.",
      "Tab 2: tap Typo: extra zero. Return to Tab 1.",
      "Tap the Held for review tile, open the held steel entry, and tap Post 3,200."],
     ["Every tile here is a real meter frame or a shop-floor entry arriving now.",
      "Watch what happens when someone types one zero too many: thirty-two thousand kilos of steel instead of three thousand two hundred. It never reaches a report. It is held, with the reason, and a person fixes it in one tap. Twelve checks like this run on every entry."],
     "If the held entry has not arrived after 5 seconds, open Capture & checks, Data checks, and show any open issue instead.")

beat("1:10 – 1:50", "Capture without typing: WhatsApp and Hindi voice", "Tab 3 WhatsApp simulator.",
     ["Type DIESEL 40 CH-7781 and tap Send. Wait for the Posted reply.",
      "Tick the microphone box, type the Hindi words as you would say them, LPG unnees kilo (“LPG nineteen kilo”), and tap Send. Wait for “Heard … → LPG 19” and “Posted”. A Hindi keyboard works too."],
     ["The store keeper does not need to learn an app. A WhatsApp message becomes a ledger entry, with the slip number checked so it can never be used twice.",
      "And he can just speak, in Hindi. The voice note goes through Bhashini, the government's language platform, and posts nineteen kilos of LPG."],
     "If the slip number was already used, the reply says it is held as V10. Say: “That is the duplicate check doing its job”, change the slip number and resend.")

beat("1:50 – 2:40", "Optimise: the energy saving, and a DISCOM call", "Tab 1, Energy & grid. Then Tab 2 for one tap.",
     ["Point at the saving against the no-EMS twin and at the 24-hour stacked bars.",
      "Tab 2: tap DISCOM DR call. Return to Tab 1 and point at the battery and genset tiles turning on."],
     ["Every fifteen minutes the EMS chooses between rooftop solar, the battery, the gas genset, green power, the exchange and the DISCOM. A twin of the same plant runs without it, so the saving is measured, not claimed: on this plant, over the last 24 hours, about fifteen per cent off the power bill, nearly half the CO₂, and the evening peak import down by about sixty per cent.",
      "Now the utility asks for demand response over OpenADR, the open standard. The EMS answers within seconds: battery out, genset on, non-critical load shed."],
     "If the saving shown differs from these numbers, read the numbers on the screen instead. They are live.")

beat("2:40 – 3:20", "Connected services: e-way bills and a green loan", "Tab 1, Connected services.",
     ["Under E-way bills, tap Import now and point at “Posted …”.",
      "Scroll to Green loan on verified savings and tap Request consent & offers. Point at the three loan offers when they appear (about 5 seconds)."],
     ["Steel arrives with a GST e-way bill. We read the bills raised against the plant's GSTIN and post the steel receipts automatically, each one exactly once.",
      "Because the savings are verified by the ledger, the owner can share bank data through the Account Aggregator, with consent, and get loan offers over OCEN priced on those savings. 31 external systems are connected like this."],
     "If Import now says “already in ledger”, say: “These were imported earlier, and importing again changes nothing: that is the point.”")

beat("3:20 – 4:05", "Built for the real world: break an API on purpose", "Tab 4 Hub control room, then Tab 1 Data sources.",
     ["Tab 4: on the Electricity Maps card tap Outage.",
      "Tab 1: open Data sources (top bar), find Electricity Maps and tap Test now. Point at the failure and its time.",
      "Open Energy & grid and point at the grid-carbon card still showing a value and its source label.",
      "Tab 4: tap Reset on Electricity Maps."],
     ["Real APIs are slow, jittery, rate-limited and sometimes down. So every one of our 31 dummy APIs behaves like its real provider: the real format, the real login, realistic latency with a long tail, rate limits, and random failures.",
      "Here I take one down completely. The product notices immediately, stops calling it after three failures, and fails in under a millisecond instead of hanging. The screen keeps the last good value, labelled. Nothing breaks. Going live is one setting per provider."])

beat("4:05 – 4:40", "Report: the passport an OEM sees", "Tab 1 Part passports, then Tab 5 (OEM A).",
     ["Tab 1: open Part passports and tap the QR of one body to show its public page.",
      "Tab 5: show the OEM A view, with the count of hidden bodies."],
     ["Every tipper body gets its own carbon passport: steel, plant emissions and the renewable share of the power it used, traced back to ledger entries and their evidence.",
      "The OEM sees only its own parts, and only from suppliers who gave consent. Another OEM's file returns access denied."])

beat("4:40 – 5:00", "Close", "Tab 1 Live plant.",
     ["Step back from the board and face the camera."],
     ["Registers in, verified carbon out, and a lower power bill that pays for it. That is CarbonKhata. Thank you."])

A(Paragraph("Timing summary", h))
for t in ["0:00 Open · 0:25 Measure and catch a mistake · 1:10 WhatsApp and Hindi voice · 1:50 Energy and DR call",
          "2:40 E-way bills and green loan · 3:20 Break an API · 4:05 Passports and OEM view · 4:40 Close · 5:00 End"]:
    A(Paragraph(t, base))

A(Paragraph("Smart-board tips", h))
for t in [
    "Touch with one finger and wait for the screen to respond before touching again; double touches can open two things.",
    "Stand to the side of what you are pointing at so the camera can see it. Point with an open hand, not a finger, when you are talking about a whole area.",
    "Read numbers from the screen, not from memory: the plant is live and values change.",
    "If anything freezes, switch to the spare tab and carry on with the next beat. Never refresh during the recording unless you have to.",
    "After the recording, press Reset on every provider in the hub control room.",
]:
    A(Paragraph(f"•  {t}", do))

A(Spacer(1, 8))
A(Paragraph("CarbonKhata · walkthrough script v1.0 · December 2026. All companies, people and figures shown are fictional demo data.", small))


def footer(c, d):
    c.saveState(); c.setFont("DV", 8); c.drawString(20 * mm, 12 * mm, "CarbonKhata · 5-minute walkthrough script"); c.drawRightString(190 * mm, 12 * mm, f"Page {d.page}"); c.restoreState()


SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                  title="CarbonKhata: 5-minute walkthrough script", author="CarbonKhata").build(story, onFirstPage=footer, onLaterPages=footer)
print("ok")
