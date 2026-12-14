"""SHESEETVAI PDF reports (ReportLab): formal A4 portrait administrative documents.

One shared layout for all four reports:
- first page: centered letterhead (optional institution name from the
  REPORT_INSTITUTION setting), report title and a details block with the
  academic period, coverage dates, date generated and a reference number;
- body: numbered sections (I., II., ...); statistical summaries come before
  detailed records; every table has "Table N." and every chart "Figure N."
  with a descriptive title; notes follow where needed;
- every page: footer with report title, academic period and "Page X of Y";
  later pages also carry a small running header with the reference number.

Data definitions are unchanged and match the Dashboard and Reports-card previews;
summary numbers come from dashboard_overview.overview() for the same date range
and academic period:
- Official violation: ViolationReport with confirmed_entry=True; each one is a
  minor violation; every 3 per student = 1 major equivalent (offenses.py).
- Compliance uses the final OSA decision (REJECTED = compliant; confirmed
  decisions = non-compliant; PENDING excluded from the rate).
Nothing in a report is invented: every figure and table is counted from rows.
"""
import io
import math
import os
from collections import Counter, defaultdict
from xml.sax.saxutils import escape

from django.conf import settings
from django.db.models import Count
from django.utils import timezone
from reportlab.graphics.charts.barcharts import HorizontalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import (HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from .academic_periods import Scope
from .dashboard_overview import MAJOR_THRESHOLD, compliance_of, in_range, overview
from .models import AccessAttempt, AIInspection, ViolationReport

# Formal monochrome palette: black text and rules, grey shading only.
TEXT = colors.black
MUTED = colors.HexColor("#404040")
RULE = colors.black
GRID = colors.HexColor("#9A9A9A")
HEAD_FILL = colors.HexColor("#E8E8E8")
TOTAL_FILL = colors.HexColor("#F4F4F4")
BAR_FILL = colors.HexColor("#5A5A5A")

# A4 portrait (210 x 297 mm) with 18 mm side margins: 174 mm of usable width.
PAGE = A4
MARGIN = 18 * mm
CONTENT_WIDTH = PAGE[0] - 2 * MARGIN

OSA_DECISIONS = {
    "CONFIRMED_ALLOW": "Violation confirmed - entry allowed",
    "CONFIRMED_DENY": "Violation confirmed - entry denied",
    "CONFIRMED": "Violation confirmed (historical)",
    "REJECTED": "No violation",
    "PENDING": "Pending review",
}
OUTCOMES = {
    "ENTERED": "Entered (sensor-confirmed)",
    "DENIED": "Denied by OSA",
    "WALKED_AWAY": "Walked away",
    "CANCELLED": "Cancelled",
    "UNCERTAIN": "Passage uncertain",
}
PHASES = {"WAITING_OSA": "awaiting OSA review", "QUEUED": "opening queued", "SENT": "opening sent",
          "OPENING": "gate opening", "OPEN": "gate open", "CLOSING": "gate closing", "CLOSED": "closed"}
NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]


def _fonts():
    """Embed Times New Roman when available (full Unicode names); otherwise built-in Times."""
    folder = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    try:
        if "SheseeSerif" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("SheseeSerif", os.path.join(folder, "times.ttf")))
            pdfmetrics.registerFont(TTFont("SheseeSerif-Bold", os.path.join(folder, "timesbd.ttf")))
        return "SheseeSerif", "SheseeSerif-Bold"
    except Exception:  # Font missing on this machine: Times-Roman covers Latin-1 (e.g. "ñ").
        return "Times-Roman", "Times-Bold"


def _long_date(value):
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def _day(value):
    return timezone.localtime(value).strftime("%Y-%m-%d")


def _clock(value):
    return timezone.localtime(value).strftime("%I:%M %p")


def _share(count, total):
    return f"{count / total * 100:.1f}%" if total else "0.0%"


def _filename(title, start, end):
    suffix = f"{start.isoformat()}_to_{end.isoformat()}" if start else "All_Time"
    return f"SHESEETVAI_{title}_{suffix}.pdf"


def _plural(count, one, many=None):
    return f"{count} {one if count == 1 else (many or one + 's')}"


class ReportDocument:
    """Shared formal report layout. Builders add sections, tables, figures and findings."""

    def __init__(self, title, code, start, end, scope):
        self.title = title
        self.scope = scope
        self.regular, self.bold = _fonts()
        # Totals cover the whole academic period, or every record when none is configured.
        self.span = "all time" if scope.mode == "all" else "this academic period"
        self.period_label = scope.label or "All records (no academic period configured)"
        self.coverage = f"{_long_date(start)} to {_long_date(end)}" if start else "All recorded dates"
        generated = timezone.localtime()
        self.generated_text = f"{_long_date(generated)}, {generated.strftime('%I:%M %p')} (Manila)"
        self.reference = f"SHV-{code}-{generated.strftime('%Y%m%d-%H%M%S')}"
        self.tables = 0
        self.figures = 0
        self.sections = 0

        base = dict(fontName=self.regular, textColor=TEXT, fontSize=8.5, leading=10.5)
        center = {"alignment": TA_CENTER}
        self.s = {
            "institution": ParagraphStyle("institution", **{**base, **center, "fontName": self.bold, "fontSize": 13, "leading": 16}),
            "office": ParagraphStyle("office", **{**base, **center, "fontName": self.bold, "fontSize": 11.5, "leading": 14}),
            "system": ParagraphStyle("system", **{**base, **center, "fontSize": 10, "leading": 13}),
            "title": ParagraphStyle("title", **{**base, **center, "fontName": self.bold, "fontSize": 15, "leading": 19}),
            "label": ParagraphStyle("label", **{**base, "fontName": self.bold, "fontSize": 9.5, "leading": 12}),
            "value": ParagraphStyle("value", **{**base, "fontSize": 9.5, "leading": 12}),
            "h2": ParagraphStyle("h2", **{**base, "fontName": self.bold, "fontSize": 11.5, "leading": 14,
                                          "spaceBefore": 2 * mm, "spaceAfter": 1.5 * mm, "keepWithNext": 1}),
            "caption": ParagraphStyle("caption", **{**base, "fontSize": 10, "leading": 13, "spaceAfter": 1.5 * mm,
                                                    "keepWithNext": 1}),
            "cell": ParagraphStyle("cell", **base),
            "bold": ParagraphStyle("bold", **{**base, "fontName": self.bold}),
            "head": ParagraphStyle("head", **{**base, "fontName": self.bold}),
            "head_num": ParagraphStyle("head_num", **{**base, "fontName": self.bold, "alignment": TA_RIGHT}),
            "num": ParagraphStyle("num", **{**base, "alignment": TA_RIGHT}),
            "num_bold": ParagraphStyle("num_bold", **{**base, "fontName": self.bold, "alignment": TA_RIGHT}),
            "stat_label": ParagraphStyle("stat_label", **{**base, "fontSize": 10, "leading": 13}),
            "stat_value": ParagraphStyle("stat_value", **{**base, "fontName": self.bold, "fontSize": 10, "leading": 13,
                                                          "alignment": TA_RIGHT}),
            "note": ParagraphStyle("note", **{**base, "fontSize": 8.5, "textColor": MUTED, "leading": 11}),
            "empty": ParagraphStyle("empty", **{**base, "fontSize": 10, "textColor": MUTED, "leading": 14}),
            "finding": ParagraphStyle("finding", **{**base, "fontSize": 10, "leading": 13.5, "leftIndent": 5 * mm,
                                                    "bulletIndent": 1 * mm, "spaceAfter": 1.2 * mm}),
            "sign": ParagraphStyle("sign", **{**base, "fontSize": 10, "leading": 13}),
            "sign_name": ParagraphStyle("sign_name", **{**base, **center, "fontSize": 9, "leading": 11.5}),
        }
        self.story = self._letterhead()

    # ---------- page furniture ----------
    def _letterhead(self):
        institution = str(getattr(settings, "REPORT_INSTITUTION", "") or "").strip()
        story = [Paragraph(escape(institution.upper()), self.s["institution"])] if institution else []
        story += [
            Paragraph("OFFICE OF STUDENT AFFAIRS", self.s["office"]),
            Paragraph("SHESEETVAI - Student Dress-Code Monitoring System", self.s["system"]),
            Spacer(1, 2 * mm),
            HRFlowable(width="100%", thickness=1.2, color=RULE, spaceBefore=0, spaceAfter=0.7 * mm),
            HRFlowable(width="100%", thickness=0.4, color=RULE, spaceBefore=0, spaceAfter=3.5 * mm),
            Paragraph(escape(self.title), self.s["title"]),
            Spacer(1, 3 * mm),
        ]
        details = Table([
            [Paragraph("Academic period:", self.s["label"]), Paragraph(escape(self.period_label), self.s["value"]),
             Paragraph("Date generated:", self.s["label"]), Paragraph(escape(self.generated_text), self.s["value"])],
            [Paragraph("Coverage:", self.s["label"]), Paragraph(escape(self.coverage), self.s["value"]),
             Paragraph("Reference No.:", self.s["label"]), Paragraph(escape(self.reference), self.s["value"])],
        ], colWidths=[33 * mm, CONTENT_WIDTH / 2 - 33 * mm, 31 * mm, CONTENT_WIDTH / 2 - 31 * mm], hAlign="LEFT")
        details.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        return story + [details, Spacer(1, 3 * mm)]

    # ---------- building blocks ----------
    def p(self, text, style="cell"):
        return Paragraph(escape(str(text)), self.s[style])

    def when(self, value):
        """Date and time stacked in one cell, which keeps detailed tables within the portrait page."""
        return Paragraph(f"{escape(_day(value))}<br/>{escape(_clock(value))}", self.s["cell"])

    def section(self, title):
        numeral = NUMERALS[self.sections]
        self.sections += 1
        self.story.append(Paragraph(f"{numeral}. {escape(title)}", self.s["h2"]))

    def caption(self, kind, title):
        if kind == "Table":
            self.tables += 1
            number = self.tables
        else:
            self.figures += 1
            number = self.figures
        return Paragraph(f"<b>{kind} {number}.</b> {escape(title)}", self.s["caption"])

    def note(self, text):
        self.story += [Spacer(1, 1.2 * mm), Paragraph(f"<b>Note.</b> {escape(text)}", self.s["note"])]

    def gap(self, height=3):
        self.story.append(Spacer(1, height * mm))

    def message(self, text):
        self.story += [Paragraph(escape(text), self.s["empty"]), Spacer(1, 2 * mm)]

    def stats(self, title, items, note=None):
        """Summary statistics as a captioned table, two indicator/value pairs per row."""
        cells = [[Paragraph(escape(label), self.s["stat_label"]), Paragraph(escape(str(value)), self.s["stat_value"])]
                 for value, label in items]
        if len(cells) % 2:
            cells.append([Paragraph("", self.s["cell"]), Paragraph("", self.s["cell"])])
        half = len(cells) // 2
        rows = [cells[index] + cells[index + half] for index in range(half)]
        value_width = 34 * mm
        label_width = CONTENT_WIDTH / 2 - value_width
        table = Table(rows, colWidths=[label_width, value_width, label_width, value_width], hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, RULE), ("INNERGRID", (0, 0), (-1, -1), 0.4, GRID),
            ("LINEAFTER", (1, 0), (1, -1), 0.6, RULE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        self.story += [self.caption("Table", title), table]
        if note:
            self.note(note)
        self.gap()

    def table(self, title, headers, rows, weights, empty=None, numeric=(), total=None, note=None, width=None):
        """Captioned data table. Column weights are scaled to the page width, so every
        table fits the page; the header row repeats on every page and rows
        are never split. numeric = column indexes to right-align (header too)."""
        if not rows:
            # No table, so no table number: numbering stays continuous for real tables only.
            self.message(empty or "No records were found within the selected date range.")
            return
        width = min(width or CONTENT_WIDTH, CONTENT_WIDTH)
        scale = width / sum(weights)
        head = [Paragraph(escape(text), self.s["head_num" if index in numeric else "head"]) for index, text in enumerate(headers)]
        data = [head] + rows + ([total] if total else [])
        style = TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HEAD_FILL), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOX", (0, 0), (-1, -1), 0.6, RULE), ("INNERGRID", (0, 0), (-1, -1), 0.35, GRID),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, RULE),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ])
        if total:
            style.add("BACKGROUND", (0, -1), (-1, -1), TOTAL_FILL)
            style.add("LINEABOVE", (0, -1), (-1, -1), 0.8, RULE)
        table = Table(data, colWidths=[weight * scale for weight in weights], repeatRows=1, hAlign="LEFT")
        table.setStyle(style)
        self.story += [self.caption("Table", title), table]
        if note:
            self.note(note)
        self.gap()

    def bar_figure(self, title, items, note=None, value_label="Count"):
        """Horizontal bar chart of (label, count) pairs, largest first, in greyscale.
        Zero categories stay visible; a chart with no data at all is left out."""
        items = list(items)
        if not any(value for _, value in items):
            return
        rows = len(items)
        width, label_space = CONTENT_WIDTH, 60 * mm
        height = rows * 8 * mm + 16 * mm
        drawing = Drawing(width, height)
        chart = HorizontalBarChart()
        chart.x, chart.y = label_space, 10 * mm
        chart.width, chart.height = width - label_space - 18 * mm, height - 14 * mm
        chart.data = [[value for _, value in reversed(items)]]
        chart.categoryAxis.categoryNames = [self._short(label) for label, _ in reversed(items)]
        chart.categoryAxis.labels.fontName = self.regular
        chart.categoryAxis.labels.fontSize = 9
        chart.categoryAxis.labels.boxAnchor = "e"
        chart.categoryAxis.labels.dx = -3
        chart.categoryAxis.strokeColor = RULE
        highest = max(value for _, value in items)
        step = max(1, math.ceil(highest / 5))
        chart.valueAxis.valueMin = 0
        chart.valueAxis.valueStep = step
        chart.valueAxis.valueMax = step * (math.ceil(highest / step) + 1)
        chart.valueAxis.labels.fontName = self.regular
        chart.valueAxis.labels.fontSize = 8.5
        chart.valueAxis.labelTextFormat = "%d"
        chart.valueAxis.strokeColor = RULE
        chart.valueAxis.visibleGrid = True
        chart.valueAxis.gridStrokeColor = colors.HexColor("#D0D0D0")
        chart.valueAxis.gridStrokeWidth = 0.3
        chart.bars[0].fillColor = BAR_FILL
        chart.bars[0].strokeColor = None
        chart.barWidth = 5 * mm
        chart.barLabelFormat = "%d"
        chart.barLabels.fontName = self.bold
        chart.barLabels.fontSize = 9
        chart.barLabels.boxAnchor = "w"
        chart.barLabels.dx = 3
        drawing.add(chart)
        block = [self.caption("Figure", title), drawing]
        if note:
            block += [Spacer(1, 1.2 * mm), Paragraph(f"<b>Note.</b> {escape(note)}", self.s["note"])]
        self.story += [KeepTogether(block)]
        self.gap()

    @staticmethod
    def _short(label, limit=42):
        label = str(label)
        return label if len(label) <= limit else label[:limit - 1].rstrip() + "..."

    def findings(self, lines):
        self.story += [Paragraph(escape(line), self.s["finding"], bulletText="\u2022") for line in lines]
        self.gap(2)

    def signatures(self):
        """Prepared by / Noted by lines, kept together on one page."""
        def block(caption):
            return [Paragraph(caption, self.s["sign"]), Spacer(1, 8 * mm),
                    HRFlowable(width="80%", thickness=0.6, color=RULE, hAlign="CENTER", spaceAfter=1 * mm),
                    Paragraph("Signature over printed name", self.s["sign_name"]),
                    Paragraph("Office of Student Affairs", self.s["sign_name"])]
        table = Table([[block("Prepared by:"), block("Noted by:")]], colWidths=[CONTENT_WIDTH / 2] * 2, hAlign="LEFT")
        table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 12)]))
        self.story.append(KeepTogether([Spacer(1, 2 * mm), table]))

    def build(self):
        self.signatures()
        buffer = io.BytesIO()
        document = SimpleDocTemplate(
            buffer, pagesize=PAGE, leftMargin=MARGIN, rightMargin=MARGIN,
            topMargin=16 * mm, bottomMargin=20 * mm,
            title=f"SHESEETVAI {self.title}", author="SHESEETVAI - Office of Student Affairs",
            subject=f"{self.title}: {self.period_label}; {self.coverage}",
        )
        document.build(self.story, canvasmaker=_numbered_canvas(
            self.regular, f"SHESEETVAI {self.title}  |  {self.period_label}",
            f"SHESEETVAI - Office of Student Affairs  |  {self.title}", f"Reference No. {self.reference}"))
        return buffer.getvalue()


def _numbered_canvas(font, footer_text, header_left, header_right):
    """Canvas that writes the footer ('Page X of Y') once the page count is known,
    plus a small running header on every page after the first."""

    class NumberedCanvas(pdf_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                width, height = self._pagesize
                self.setStrokeColor(RULE)
                self.setFillColor(MUTED)
                self.setFont(font, 8)
                if self._pageNumber > 1:
                    self.setLineWidth(0.4)
                    self.drawString(MARGIN, height - 10 * mm, header_left)
                    self.drawRightString(width - MARGIN, height - 10 * mm, header_right)
                    self.line(MARGIN, height - 11.5 * mm, width - MARGIN, height - 11.5 * mm)
                self.setLineWidth(0.5)
                self.line(MARGIN, 14 * mm, width - MARGIN, 14 * mm)
                self.drawString(MARGIN, 10 * mm, footer_text)
                self.drawRightString(width - MARGIN, 10 * mm, f"Page {self._pageNumber} of {total}")
                super().showPage()
            super().save()

    return NumberedCanvas


# =========================================================
# DATA HELPERS (unchanged definitions)
# =========================================================

def _official_reports(start, end, scope):
    return list(in_range(scope.apply(ViolationReport.objects.filter(confirmed_entry=True)), "report_time", start, end)
                .select_related("student", "inspection").order_by("report_time", "pk"))


def _all_time_totals(scope):
    """Per-student totals for the whole academic period (or all records if none is configured)."""
    return dict(scope.apply(ViolationReport.objects.filter(confirmed_entry=True))
                .values("student_id").annotate(total=Count("pk")).values_list("student_id", "total"))


def _types(reports):
    return Counter(item.strip() for report in reports
                   for item in str(report.violation_type or "").split(",") if item.strip())


def _ranked(counter):
    return sorted(counter.items(), key=lambda item: (-item[1], item[0]))


def _offense_band(total):
    if total < MAJOR_THRESHOLD:
        return "Below the major threshold (1-2 minor violations)"
    equivalents = total // MAJOR_THRESHOLD
    if equivalents >= 3:
        return "3 or more major equivalents (9 or more minor violations)"
    low, high = equivalents * MAJOR_THRESHOLD, equivalents * MAJOR_THRESHOLD + MAJOR_THRESHOLD - 1
    return f"{_plural(equivalents, 'major equivalent')} ({low}-{high} minor violations)"


BANDS = ["Below the major threshold (1-2 minor violations)", "1 major equivalent (3-5 minor violations)",
         "2 major equivalents (6-8 minor violations)", "3 or more major equivalents (9 or more minor violations)"]


# =========================================================
# 1. VIOLATION SUMMARY
# =========================================================

def build_violation_summary_pdf(start, end, scope):
    doc = ReportDocument("Violation Summary Report", "VS", start, end, scope)
    reports, totals = _official_reports(start, end, scope), _all_time_totals(scope)
    involved = {report.student_id for report in reports}
    at_threshold = sum(1 for sid in involved if totals.get(sid, 0) >= MAJOR_THRESHOLD)
    types = _types(reports)
    top = _ranked(types)
    majors = sum(totals.get(sid, 0) // MAJOR_THRESHOLD for sid in involved)

    doc.section("Summary of Statistics")
    doc.stats("Summary of official violations", [
        (len(reports), "Total official violations"),
        (len(reports), "Minor violations"),
        (majors, "Major offense equivalents*"),
        (len(involved), "Students involved"),
        (at_threshold, "Students at the major threshold (3+)"),
        (top[0][0] if top else "None", "Most common violation type"),
    ], "Every official violation is a minor violation. *Major offense equivalents use each involved student's "
       "accumulated total for " + doc.span + ": 3 minor violations = 1 major offense equivalent.")

    doc.section("Violation Categories")
    type_total = sum(types.values())
    doc.table("Breakdown of violation categories",
              ["No.", "Violation type", "Occurrences", "Share"],
              [[doc.p(index, "num"), doc.p(name), doc.p(count, "num"), doc.p(_share(count, type_total), "num")]
               for index, (name, count) in enumerate(top, 1)],
              [8, 120, 30, 30], numeric=(0, 2, 3), width=190 * mm,
              total=[doc.p(""), doc.p("Total", "bold"), doc.p(type_total, "num_bold"), doc.p("100.0%" if type_total else "0.0%", "num_bold")],
              empty="No violation categories were recorded within the selected date range.",
              note="One official violation can list several clothing types, so occurrences can exceed the number of violations.")
    doc.bar_figure("Most common violation types", top[:10],
                   note="Shows up to the ten most frequent types in the selected date range." if len(top) > 10 else None)

    doc.section("Minor and Major Offense Statistics")
    bands = Counter(_offense_band(totals.get(sid, 0)) for sid in involved)
    if involved:
        doc.table("Students by accumulated offense level",
                  ["Offense level", "Students", "Share"],
                  [[doc.p(band), doc.p(bands[band], "num"), doc.p(_share(bands[band], len(involved)), "num")] for band in BANDS],
                  [140, 30, 30], numeric=(1, 2), width=190 * mm,
                  total=[doc.p("Total students involved", "bold"), doc.p(len(involved), "num_bold"), doc.p("100.0%", "num_bold")],
                  note=f"Levels use each involved student's accumulated minor violations for {doc.span}.")
    else:
        doc.message("No students had official violations within the selected date range.")

    doc.section("Official Violation Records")
    rows = []
    for index, report in enumerate(reports, 1):
        student, total = report.student, totals.get(report.student_id, 0)
        at_major = total >= MAJOR_THRESHOLD
        rows.append([doc.p(index, "num"), doc.when(report.report_time),
                     doc.p(student.student_number), doc.p(student.full_name), doc.p(student.college),
                     doc.p(report.violation_type or "Unspecified"),
                     doc.p("Minor" + (" (student at major threshold)" if at_major else ""), "bold" if at_major else "cell"),
                     doc.p(total, "num"), doc.p(total // MAJOR_THRESHOLD, "num")])
    doc.table("Official violation records in the selected date range",
              ["No.", "Date and time", "Student ID", "Student name", "College / School", "Violation",
               "Classification", "Minor total", "Major eq."], rows,
              [8, 19, 19, 30, 27, 30, 25, 13, 12], numeric=(0, 7, 8),
              empty="No official violation records were found within the selected date range.",
              note=f"Minor total and major equivalents are each student's accumulated totals for {doc.span}." if rows else None)

    doc.section("Summary of Findings")
    if reports:
        when = f"from {_long_date(start)} to {_long_date(end)}" if start else "across all recorded dates"
        lines = [f"{_plural(len(reports), 'official violation')} {'was' if len(reports) == 1 else 'were'} recorded "
                 f"{when}, involving {_plural(len(involved), 'student')}."]
        if top:
            name, count = top[0]
            lines.append(f"The most common violation type was {name}, with {_plural(count, 'occurrence')} "
                         f"({_share(count, type_total)} of all recorded violation types).")
        lines.append(f"{_plural(at_threshold, 'student')} {'has' if at_threshold == 1 else 'have'} reached the major "
                     f"threshold (3 or more minor violations for {doc.span}), "
                     f"for a total of {_plural(majors, 'major offense equivalent')}.")
    else:
        lines = ["No official violations were recorded within the selected date range."]
    doc.findings(lines)
    return doc.build()


# =========================================================
# 2. STUDENT VIOLATIONS
# =========================================================

def build_student_violations_pdf(start, end, scope):
    doc = ReportDocument("Student Violations Report", "SV", start, end, scope)
    reports, totals = _official_reports(start, end, scope), _all_time_totals(scope)
    summary = overview(start, end, scope)["students"]
    by_student = defaultdict(list)
    for report in reports:
        by_student[report.student_id].append(report)
    students = sorted(by_student.values(), key=lambda items: (-totals.get(items[0].student_id, 0), items[0].student.full_name))
    at_threshold = sum(1 for items in students if totals.get(items[0].student_id, 0) >= MAJOR_THRESHOLD)

    doc.section("Summary of Statistics")
    doc.stats("Summary of student violations", [
        (len(students), "Students with violations in the date range"),
        (at_threshold, "Of these, at the major threshold (3+)"),
        (len(reports), "Official violations in the date range"),
        (summary["with_violations"], f"Students with violations ({doc.span})"),
        (summary["at_major_threshold"], f"At the major threshold ({doc.span})"),
    ], f"Status uses each student's accumulated minor violations for {doc.span}: 0 = good standing, 1-2 = minor, "
       "3 or more = major threshold (3 minor violations = 1 major offense equivalent). Statuses in bold have reached the threshold.")

    doc.section("Violations by College or School")
    colleges = defaultdict(lambda: [set(), 0])
    for report in reports:
        entry = colleges[report.student.college or "Unspecified"]
        entry[0].add(report.student_id)
        entry[1] += 1
    ranked = sorted(colleges.items(), key=lambda item: (-item[1][1], item[0]))
    doc.table("Students and official violations by college or school",
              ["College / School", "Students", "Violations", "Share of violations"],
              [[doc.p(name), doc.p(len(ids), "num"), doc.p(count, "num"), doc.p(_share(count, len(reports)), "num")]
               for name, (ids, count) in ranked],
              [120, 25, 25, 30], numeric=(1, 2, 3), width=200 * mm,
              total=[doc.p("Total", "bold"), doc.p(len(students), "num_bold"), doc.p(len(reports), "num_bold"),
                     doc.p("100.0%" if reports else "0.0%", "num_bold")],
              empty="No official violations were recorded by any college or school within the selected date range.")
    doc.bar_figure("Official violations by college or school", [(name, count) for name, (_, count) in ranked])

    doc.section("Student Violation Records")
    rows = []
    for index, items in enumerate(students, 1):
        student = items[0].student
        total = totals.get(student.pk, 0)
        status = "Major threshold reached" if total >= MAJOR_THRESHOLD else "Minor violations" if total else "Good standing"
        details = "; ".join(f"{name} ({count})" for name, count in _ranked(_types(items)))
        dates = sorted(_day(item.report_time) for item in items)
        when = dates[0] if dates[0] == dates[-1] else f"{dates[0]} to {dates[-1]}"
        rows.append([doc.p(index, "num"), doc.p(student.student_number), doc.p(student.full_name), doc.p(student.college),
                     doc.p(len(items), "num"), doc.p(total, "num"), doc.p(total // MAJOR_THRESHOLD, "num"),
                     doc.p(status, "bold" if total >= MAJOR_THRESHOLD else "cell"),
                     Paragraph(f"{escape(details or 'Unspecified')}<br/>{escape(when)}", doc.s["cell"])])
    doc.table("Students with official violations in the selected date range",
              ["No.", "Student ID", "Student name", "College / School", "In range",
               "Minor offense count" if scope.mode != "all" else "All-time minor", "Major eq.", "Status",
               "Violation details and dates"], rows,
              [8, 17, 26, 24, 11, 16, 11, 26, 35], numeric=(0, 4, 5, 6),
              empty="No students had official violation records within the selected date range.",
              note=f"In range counts violations within the selected dates; the minor offense count and major equivalents "
                   f"are accumulated for {doc.span}." if rows else None)
    return doc.build()


# =========================================================
# 3. ENTRY & GATE ACTIVITY
# =========================================================

def build_gate_activity_pdf(start, end, scope):
    doc = ReportDocument("Entry & Gate Activity Report", "GA", start, end, scope)
    gate = overview(start, end, scope)["gate"]
    scans = gate["scans"]

    doc.section("Summary of Statistics")
    doc.stats("Summary of entry and gate activity", [
        (scans, "Total ID (barcode) scans"),
        (gate["entered"], "Successful entries (sensor-confirmed)"),
        (gate["denied"], "Denied by OSA"),
        (gate["not_entered"], "Did not enter / cancelled"),
        (gate["in_progress"], "Still in progress"),
        (_share(gate["entered"], scans), "Entry rate (entries per scan)"),
    ], "One row per recorded ID scan. An entry counts only after the passage sensors confirmed the student walked through.")

    doc.section("Gate Activity Statistics")
    outcomes = [("Entered (sensor-confirmed)", gate["entered"]), ("Denied by OSA", gate["denied"]),
                ("Did not enter / cancelled", gate["not_entered"]), ("Still in progress", gate["in_progress"])]
    counted = sum(value for _, value in outcomes)
    doc.table("Gate outcomes of recorded ID scans",
              ["Gate outcome", "Scans", "Share"],
              [[doc.p(label), doc.p(value, "num"), doc.p(_share(value, scans), "num")] for label, value in outcomes] if scans else [],
              [120, 30, 30], numeric=(1, 2), width=180 * mm,
              total=[doc.p("Total ID scans", "bold"), doc.p(scans, "num_bold"), doc.p("100.0%" if scans else "0.0%", "num_bold")],
              empty="No ID scans were recorded within the selected date range.",
              note=(f"{scans - counted} scan(s) have no gate record." if scans != counted else None) if scans else None)
    doc.bar_figure("Gate outcomes of recorded ID scans", sorted(outcomes, key=lambda item: -item[1]))

    attempts = (in_range(scope.apply(AccessAttempt.objects.all()), "scan_time", start, end)
                .select_related("student", "gate_cycle").prefetch_related("ai_inspections").order_by("scan_time", "pk"))
    doc.section("Scan and Gate Transactions")
    rows = []
    for index, attempt in enumerate(attempts, 1):
        inspections = list(attempt.ai_inspections.all())
        inspection = inspections[-1] if inspections else None
        cycle = getattr(attempt, "gate_cycle", None)
        if cycle and cycle.outcome in OUTCOMES:
            outcome = OUTCOMES[cycle.outcome]
        elif cycle:
            outcome = f"In progress ({PHASES.get(cycle.phase, cycle.phase.lower())})"
        else:
            outcome = "No gate record"
        rows.append([doc.p(index, "num"), doc.when(attempt.scan_time),
                     doc.p(attempt.student.student_number), doc.p(attempt.student.full_name), doc.p(attempt.student.college),
                     doc.p(inspection.ai_result if inspection else "None"),
                     doc.p(OSA_DECISIONS.get(inspection.confirmation_status, inspection.confirmation_status) if inspection else "Not reviewed"),
                     doc.p(outcome), doc.p("Yes" if attempt.entered else "No", "bold" if attempt.entered else "cell")])
    doc.table("Recorded ID scans and gate outcomes",
              ["No.", "Date and time", "Student ID", "Student name", "College / School", "AI result",
               "OSA decision", "Gate outcome", "Entered"], rows,
              [8, 19, 19, 27, 24, 15, 26, 26, 16], numeric=(0,),
              empty="No ID scans were found within the selected date range.")
    return doc.build()


# =========================================================
# 4. DRESS-CODE COMPLIANCE
# =========================================================

def build_compliance_pdf(start, end, scope):
    doc = ReportDocument("Dress-Code Compliance Report", "DC", start, end, scope)
    c = overview(start, end, scope)["compliance"]

    doc.section("Summary of Statistics")
    doc.stats("Summary of dress-code compliance", [
        (c["inspections"], "Total AI inspections"),
        (c["compliant"], "Compliant"),
        (c["non_compliant"], "Non-compliant"),
        (c["pending"], "Pending OSA review"),
        ("No reviews" if c["rate"] is None else f"{c['rate']}%", "Compliance rate"),
        (f"{c['ai_pass']} pass / {c['ai_violation']} violation", "AI first result"),
    ], "Compliance uses the final OSA decision: 'No violation' = compliant; a confirmed violation = non-compliant. "
       "Pending reviews are excluded from the rate.")

    inspections = list(in_range(scope.apply(AIInspection.objects.all()), "detected_at", start, end)
                       .select_related("student").order_by("detected_at", "pk"))
    doc.section("OSA Decisions")
    decisions = Counter(inspection.confirmation_status for inspection in inspections)
    doc.table("OSA decisions on AI inspections",
              ["OSA decision", "Compliance classification", "Inspections", "Share"],
              [[doc.p(OSA_DECISIONS.get(status, status)), doc.p(compliance_of(status)), doc.p(count, "num"),
                doc.p(_share(count, len(inspections)), "num")] for status, count in _ranked(decisions)],
              [90, 60, 25, 25], numeric=(2, 3), width=210 * mm,
              total=[doc.p("Total AI inspections", "bold"), doc.p(""), doc.p(len(inspections), "num_bold"),
                     doc.p("100.0%" if inspections else "0.0%", "num_bold")],
              empty="No AI inspections were recorded within the selected date range.")
    doc.bar_figure("Compliance classification of AI inspections",
                   sorted([("Compliant", c["compliant"]), ("Non-compliant", c["non_compliant"]),
                           ("Pending review", c["pending"])], key=lambda item: -item[1]))

    doc.section("Inspection Records")
    rows = []
    for index, inspection in enumerate(inspections, 1):
        items = inspection.violations if isinstance(inspection.violations, list) else []
        rows.append([doc.p(index, "num"), doc.when(inspection.detected_at),
                     doc.p(inspection.student.student_number), doc.p(inspection.student.full_name),
                     doc.p(inspection.ai_result), doc.p("; ".join(map(str, items)) or "None"),
                     doc.p(OSA_DECISIONS.get(inspection.confirmation_status, inspection.confirmation_status)),
                     doc.p(compliance_of(inspection.confirmation_status), "bold")])
    doc.table("AI inspections, AI classification and OSA decisions",
              ["No.", "Date and time", "Student ID", "Student name", "AI classification", "AI-detected items",
               "OSA decision", "Compliance"], rows,
              [8, 19, 19, 30, 19, 32, 30, 20], numeric=(0,),
              empty="No AI inspections were found within the selected date range.")
    return doc.build()


REPORT_BUILDERS = {
    "violations": ("Violation_Summary", build_violation_summary_pdf),
    "students": ("Student_Violations", build_student_violations_pdf),
    "gate": ("Entry_Gate_Activity", build_gate_activity_pdf),
    "compliance": ("Dress_Code_Compliance", build_compliance_pdf),
}


def build_report(kind, start, end, scope=None):
    """Return (filename, pdf_bytes) for one of REPORT_BUILDERS."""
    title, builder = REPORT_BUILDERS[kind]
    return _filename(title, start, end), builder(start, end, scope or Scope.current())
