"""SHESEETVAI PDF reports (ReportLab). One shared design for all four reports.

Data definitions match the Dashboard and Reports-card previews exactly; summary
numbers come from dashboard_overview.overview() for the same date range:
- Official violation: ViolationReport with confirmed_entry=True; each one is a
  minor violation; every 3 per student = 1 major equivalent (offenses.py).
- Compliance uses the final OSA decision (REJECTED = compliant; confirmed
  decisions = non-compliant; PENDING excluded from the rate).
"""
import io
import os
from collections import Counter, defaultdict
from xml.sax.saxutils import escape

from django.db.models import Count
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .dashboard_overview import MAJOR_THRESHOLD, compliance_of, in_range, overview
from .models import AccessAttempt, AIInspection, ViolationReport

BRAND = colors.HexColor("#9F4545")
BRAND_SOFT = colors.HexColor("#FFF1F1")
ZEBRA = colors.HexColor("#FFF8F8")
BORDER = colors.HexColor("#E8C4C4")
TEXT = colors.HexColor("#3F2929")
MUTED = colors.HexColor("#806969")
RED_SOFT = colors.HexColor("#FBE4E4")
YELLOW_SOFT = colors.HexColor("#FDF3DC")
GREEN_SOFT = colors.HexColor("#E6F4EC")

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


def _fonts():
    """Embed Arial when available (full Unicode names); otherwise built-in Helvetica."""
    folder = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    try:
        if "SheseeSans" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("SheseeSans", os.path.join(folder, "arial.ttf")))
            pdfmetrics.registerFont(TTFont("SheseeSans-Bold", os.path.join(folder, "arialbd.ttf")))
        return "SheseeSans", "SheseeSans-Bold"
    except Exception:  # Font missing on this machine: Helvetica covers Latin-1 (e.g. "ñ").
        return "Helvetica", "Helvetica-Bold"


def _long_date(value):
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def _when(value):
    local = timezone.localtime(value)
    return f"{local.strftime('%Y-%m-%d')}<br/>{local.strftime('%I:%M %p')}"


def _filename(title, start, end):
    suffix = f"{start.isoformat()}_to_{end.isoformat()}" if start else "All_Time"
    return f"SHESEETVAI_{title}_{suffix}.pdf"


class ReportDocument:
    """Shared SHESEETVAI report layout: header, summary boxes, tables, page footer."""

    def __init__(self, title, start, end):
        self.title = title
        self.regular, self.bold = _fonts()
        self.period_text = f"{_long_date(start)} to {_long_date(end)}" if start else "All recorded dates"
        generated = timezone.localtime()
        self.generated_text = f"Generated {_long_date(generated)} {generated.strftime('%I:%M %p')} (Manila)"
        base = dict(fontName=self.regular, textColor=TEXT, leading=11, fontSize=8.5)
        self.s = {
            "brand": ParagraphStyle("brand", **{**base, "fontName": self.bold, "fontSize": 9, "textColor": BRAND}),
            "title": ParagraphStyle("title", **{**base, "fontName": self.bold, "fontSize": 18, "leading": 22}),
            "meta": ParagraphStyle("meta", **{**base, "fontSize": 9, "textColor": MUTED, "leading": 12}),
            "h2": ParagraphStyle("h2", **{**base, "fontName": self.bold, "fontSize": 11, "leading": 14}),
            "cell": ParagraphStyle("cell", **base),
            "bold": ParagraphStyle("bold", **{**base, "fontName": self.bold}),
            "head": ParagraphStyle("head", **{**base, "fontName": self.bold, "textColor": colors.white}),
            "num": ParagraphStyle("num", **{**base, "alignment": TA_RIGHT}),
            "stat_value": ParagraphStyle("stat_value", **{**base, "fontName": self.bold, "fontSize": 16, "leading": 19}),
            "stat_label": ParagraphStyle("stat_label", **{**base, "fontSize": 7.5, "textColor": MUTED, "leading": 9}),
            "note": ParagraphStyle("note", **{**base, "fontSize": 7.5, "textColor": MUTED, "leading": 10}),
            "empty": ParagraphStyle("empty", **{**base, "fontSize": 10, "textColor": MUTED, "leading": 14}),
        }
        self.story = [
            Paragraph("SHESEETVAI &nbsp;|&nbsp; Office of Student Affairs - Dress-Code Monitoring", self.s["brand"]),
            Spacer(1, 2 * mm),
            Paragraph(escape(title), self.s["title"]),
            Paragraph(f"<b>Report period:</b> {escape(self.period_text)} &nbsp;&nbsp;&nbsp; <b>{escape(self.generated_text)}</b>",
                      self.s["meta"]),
            Spacer(1, 5 * mm),
        ]

    def p(self, text, style="cell"):
        return Paragraph(escape(str(text)), self.s[style])

    def stats(self, items, note=None):
        table = Table([[[Paragraph(escape(str(value)), self.s["stat_value"]), Paragraph(escape(label), self.s["stat_label"])]
                        for value, label in items]], colWidths=[None] * len(items), hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER), ("INNERGRID", (0, 0), (-1, -1), 0.6, BORDER),
            ("BACKGROUND", (0, 0), (-1, -1), BRAND_SOFT), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ]))
        self.story += [table, Spacer(1, 1.5 * mm)]
        if note:
            self.story.append(Paragraph(escape(note), self.s["note"]))
        self.story.append(Spacer(1, 5 * mm))

    def heading(self, text):
        self.story += [Paragraph(escape(text), self.s["h2"]), Spacer(1, 2 * mm)]

    def table(self, headers, rows, widths, row_colors=None, empty=None, color_column=None):
        """rows are lists of Paragraphs. row_colors[i] tints the color_column cell (or the row)."""
        if not rows:
            self.story += [Paragraph(escape(empty or "No records were found within the selected date range."),
                                     self.s["empty"]), Spacer(1, 6 * mm)]
            return
        data = [[Paragraph(escape(text), self.s["head"]) for text in headers]] + rows
        style = TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BRAND), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, BORDER), ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ])
        for row in range(2, len(data), 2):
            style.add("BACKGROUND", (0, row), (-1, row), ZEBRA)
        for index, tint in enumerate(row_colors or [], 1):
            if tint is not None:
                first, last = (color_column, color_column) if color_column is not None else (0, -1)
                style.add("BACKGROUND", (first, index), (last, index), tint)
        table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(style)
        self.story += [table, Spacer(1, 6 * mm)]

    def build(self):
        buffer = io.BytesIO()
        document = SimpleDocTemplate(
            buffer, pagesize=landscape(A4), leftMargin=15 * mm, rightMargin=15 * mm,
            topMargin=14 * mm, bottomMargin=18 * mm,
            title=f"SHESEETVAI {self.title}", author="SHESEETVAI", subject=f"{self.title}: {self.period_text}",
        )
        document.build(self.story, canvasmaker=_numbered_canvas(self.regular, f"SHESEETVAI {self.title} - {self.generated_text}"))
        return buffer.getvalue()


def _numbered_canvas(footer_font, footer_text):
    """Canvas that writes 'Page X of Y' once the total page count is known."""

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
                width, _ = self._pagesize
                self.setStrokeColor(BORDER)
                self.setLineWidth(0.6)
                self.line(15 * mm, 12 * mm, width - 15 * mm, 12 * mm)
                self.setFont(footer_font, 7.5)
                self.setFillColor(MUTED)
                self.drawString(15 * mm, 8 * mm, footer_text)
                self.drawRightString(width - 15 * mm, 8 * mm, f"Page {self._pageNumber} of {total}")
                super().showPage()
            super().save()

    return NumberedCanvas


def _official_reports(start, end):
    return list(in_range(ViolationReport.objects.filter(confirmed_entry=True), "report_time", start, end)
                .select_related("student", "inspection").order_by("report_time", "pk"))


def _all_time_totals():
    return dict(ViolationReport.objects.filter(confirmed_entry=True)
                .values("student_id").annotate(total=Count("pk")).values_list("student_id", "total"))


def _types(reports):
    return Counter(item.strip() for report in reports
                   for item in str(report.violation_type or "").split(",") if item.strip())


# =========================================================
# 1. VIOLATION SUMMARY
# =========================================================

def build_violation_summary_pdf(start, end):
    doc = ReportDocument("Violation Summary Report", start, end)
    reports, totals = _official_reports(start, end), _all_time_totals()
    involved = {report.student_id for report in reports}
    types = _types(reports)
    top = sorted(types.items(), key=lambda item: (-item[1], item[0]))
    doc.stats([
        (len(reports), "Total official violations"),
        (len(reports), "Minor violations"),
        (sum(totals.get(sid, 0) // MAJOR_THRESHOLD for sid in involved), "Major offense equivalents*"),
        (len(involved), "Students involved"),
        (top[0][0] if top else "None", "Most common violation type"),
    ], "Every official violation is a minor violation. *Major offense equivalents use each involved student's "
       "accumulated all-time total: 3 minor violations = 1 major offense equivalent.")

    if top:
        doc.heading("Most common violation types")
        type_total = sum(types.values())
        doc.table(["Violation type", "Occurrences", "Share"],
                  [[doc.p(name), doc.p(count, "num"), doc.p(f"{count / type_total * 100:.1f}%", "num")] for name, count in top[:5]],
                  [90 * mm, 30 * mm, 25 * mm])

    doc.heading("Official violation records")
    rows, tints = [], []
    for index, report in enumerate(reports, 1):
        student, total = report.student, totals.get(report.student_id, 0)
        rows.append([doc.p(index, "num"), Paragraph(_when(report.report_time), doc.s["cell"]),
                     doc.p(student.student_number), doc.p(student.full_name), doc.p(student.college),
                     doc.p(report.violation_type or "Unspecified"),
                     doc.p("Minor" + (" (student at major threshold)" if total >= MAJOR_THRESHOLD else "")),
                     doc.p(f"{total} minor / {total // MAJOR_THRESHOLD} major eq.")])
        tints.append(RED_SOFT if total >= MAJOR_THRESHOLD else None)
    doc.table(["#", "Date & time (Manila)", "Student ID", "Student name", "College / School", "Violation",
               "Classification", "Student total"], rows,
              [9 * mm, 27 * mm, 23 * mm, 45 * mm, 48 * mm, 50 * mm, 34 * mm, 31 * mm], tints, color_column=6,
              empty="No official violation records were found within the selected date range.")
    return doc.build()


# =========================================================
# 2. STUDENT VIOLATIONS
# =========================================================

def build_student_violations_pdf(start, end):
    doc = ReportDocument("Student Violations Report", start, end)
    reports, totals = _official_reports(start, end), _all_time_totals()
    summary = overview(start, end)["students"]
    by_student = defaultdict(list)
    for report in reports:
        by_student[report.student_id].append(report)
    students = sorted(by_student.values(), key=lambda items: (-totals.get(items[0].student_id, 0), items[0].student.full_name))
    at_threshold = sum(1 for items in students if totals.get(items[0].student_id, 0) >= MAJOR_THRESHOLD)
    doc.stats([
        (len(students), "Students with violations in this period"),
        (at_threshold, "Of these, at major threshold (3+)"),
        (len(reports), "Official violations in this period"),
        (summary["with_violations"], "Students with violations (all time)"),
        (summary["at_major_threshold"], "At major threshold (all time)"),
    ], "Status uses each student's accumulated all-time minor violations: 0 = good standing, 1-2 = minor, "
       "3 or more = major threshold (3 minor violations = 1 major offense equivalent). Highlighted rows have reached the threshold.")

    doc.heading("Students with official violations in this period")
    rows, tints = [], []
    for index, items in enumerate(students, 1):
        student = items[0].student
        total = totals.get(student.pk, 0)
        status = "Major threshold reached" if total >= MAJOR_THRESHOLD else "Minor violations" if total else "Good standing"
        types = _types(items)
        details = "; ".join(f"{name} ({count})" for name, count in sorted(types.items(), key=lambda item: (-item[1], item[0])))
        dates = sorted(timezone.localtime(item.report_time).strftime("%Y-%m-%d") for item in items)
        when = dates[0] if dates[0] == dates[-1] else f"{dates[0]} to {dates[-1]}"
        rows.append([doc.p(index, "num"), doc.p(student.student_number), doc.p(student.full_name), doc.p(student.college),
                     doc.p(len(items), "num"), doc.p(total, "num"), doc.p(total // MAJOR_THRESHOLD, "num"),
                     doc.p(status, "bold" if total >= MAJOR_THRESHOLD else "cell"),
                     Paragraph(f"{escape(details or 'Unspecified')}<br/><font color='#806969'>{escape(when)}</font>", doc.s["cell"])])
        tints.append(RED_SOFT if total >= MAJOR_THRESHOLD else YELLOW_SOFT)
    doc.table(["#", "Student ID", "Student name", "College / School", "In period", "All-time minor", "Major eq.",
               "Status", "Violation details and dates"], rows,
              [8 * mm, 22 * mm, 42 * mm, 44 * mm, 16 * mm, 19 * mm, 16 * mm, 30 * mm, 70 * mm], tints, color_column=7,
              empty="No students had official violation records within the selected date range.")
    return doc.build()


# =========================================================
# 3. ENTRY & GATE ACTIVITY
# =========================================================

def build_gate_activity_pdf(start, end):
    doc = ReportDocument("Entry & Gate Activity Report", start, end)
    gate = overview(start, end)["gate"]
    doc.stats([
        (gate["scans"], "Total ID scans"),
        (gate["entered"], "Successful entries (sensor-confirmed)"),
        (gate["denied"], "Denied by OSA"),
        (gate["not_entered"], "Did not enter / cancelled"),
        (gate["in_progress"], "Still in progress"),
    ], "One row per recorded ID scan. An entry counts only after the passage sensors confirmed the student walked through.")

    attempts = (in_range(AccessAttempt.objects.all(), "scan_time", start, end)
                .select_related("student", "gate_cycle").prefetch_related("ai_inspections").order_by("scan_time", "pk"))
    doc.heading("Scan and gate records")
    rows, tints = [], []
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
        rows.append([doc.p(index, "num"), Paragraph(_when(attempt.scan_time), doc.s["cell"]),
                     doc.p(attempt.student.student_number), doc.p(attempt.student.full_name), doc.p(attempt.student.college),
                     doc.p(inspection.ai_result if inspection else "None"),
                     doc.p(OSA_DECISIONS.get(inspection.confirmation_status, inspection.confirmation_status) if inspection else "Not reviewed"),
                     doc.p(outcome), doc.p("Yes" if attempt.entered else "No")])
        tints.append(GREEN_SOFT if attempt.entered else RED_SOFT if cycle and cycle.outcome == "DENIED" else None)
    doc.table(["#", "Scan date & time (Manila)", "Student ID", "Student name", "College / School", "AI result",
               "OSA decision", "Gate outcome", "Entered"], rows,
              [9 * mm, 28 * mm, 23 * mm, 45 * mm, 42 * mm, 22 * mm, 42 * mm, 40 * mm, 16 * mm], tints, color_column=7,
              empty="No ID scans were found within the selected date range.")
    return doc.build()


# =========================================================
# 4. DRESS-CODE COMPLIANCE
# =========================================================

def build_compliance_pdf(start, end):
    doc = ReportDocument("Dress-Code Compliance Report", start, end)
    c = overview(start, end)["compliance"]
    doc.stats([
        (c["inspections"], "Total AI inspections"),
        (c["compliant"], "Compliant"),
        (c["non_compliant"], "Non-compliant"),
        (c["pending"], "Pending OSA review"),
        ("No reviews" if c["rate"] is None else f"{c['rate']}%", "Compliance rate"),
    ], "Compliance uses the final OSA decision: 'No violation' = compliant; a confirmed violation = non-compliant. "
       f"Pending reviews are excluded from the rate. AI first result: {c['ai_pass']} pass, {c['ai_violation']} violation.")

    inspections = (in_range(AIInspection.objects.all(), "detected_at", start, end)
                   .select_related("student").order_by("detected_at", "pk"))
    doc.heading("Inspection records")
    rows, tints = [], []
    for index, inspection in enumerate(inspections, 1):
        items = inspection.violations if isinstance(inspection.violations, list) else []
        classification = compliance_of(inspection.confirmation_status)
        rows.append([doc.p(index, "num"), Paragraph(_when(inspection.detected_at), doc.s["cell"]),
                     doc.p(inspection.student.student_number), doc.p(inspection.student.full_name),
                     doc.p(inspection.ai_result), doc.p("; ".join(map(str, items)) or "None"),
                     doc.p(OSA_DECISIONS.get(inspection.confirmation_status, inspection.confirmation_status)),
                     doc.p(classification, "bold")])
        tints.append({"Compliant": GREEN_SOFT, "Non-compliant": RED_SOFT}.get(classification, YELLOW_SOFT))
    doc.table(["#", "Date & time (Manila)", "Student ID", "Student name", "AI result", "AI-detected items",
               "OSA decision", "Compliance"], rows,
              [9 * mm, 28 * mm, 23 * mm, 48 * mm, 22 * mm, 55 * mm, 50 * mm, 32 * mm], tints, color_column=7,
              empty="No AI inspections were found within the selected date range.")
    return doc.build()


REPORT_BUILDERS = {
    "violations": ("Violation_Summary", build_violation_summary_pdf),
    "students": ("Student_Violations", build_student_violations_pdf),
    "gate": ("Entry_Gate_Activity", build_gate_activity_pdf),
    "compliance": ("Dress_Code_Compliance", build_compliance_pdf),
}


def build_report(kind, start, end):
    """Return (filename, pdf_bytes) for one of REPORT_BUILDERS."""
    title, builder = REPORT_BUILDERS[kind]
    return _filename(title, start, end), builder(start, end)
