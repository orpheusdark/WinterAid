"""On-demand, single-campaign PDF using only receipt-derived award records."""
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Lock


PDF_HEADERS = {
    'content-type': 'application/pdf',
    'content-disposition': 'attachment; filename="winteraid-contribution-certificate.pdf"',
    'cache-control': 'private, no-store',
    'x-content-type-options': 'nosniff',
}
FONT_DIRECTORY = Path(__file__).with_name('certificate_fonts')
FACES = ('NotoSans', 'NotoSansDevanagari', 'NotoSansGujarati')
RENDER_LOCK = Lock()


class UnsupportedCertificateText(Exception):
    pass


@dataclass(frozen=True)
class ContributionCertificate:
    name: str
    campaign: str
    role: str
    contributions: int
    units: int
    first_receipt_ms: int
    last_receipt_ms: int
    reference: str
    practice: bool


def _date(millis):
    return datetime.fromtimestamp(millis / 1000, tz=timezone.utc).strftime('%d %b %Y')


def render_certificate(record):
    # ReportLab's font registry and shaping subsets are shared within a process.
    with RENDER_LOCK:
        return _render_certificate(record)


def _render_certificate(record):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont, shapeStr
    from reportlab.pdfgen.canvas import Canvas

    for face in FACES:
        if face not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(face, str(FONT_DIRECTORY / f'{face}-Regular.ttf')))

    output = BytesIO()
    width, height = landscape(A4)
    canvas = Canvas(output, pagesize=(width, height))
    canvas.setTitle('WinterAid Contribution Certificate')
    canvas.setAuthor('WinterAid')
    canvas.setSubject('Campaign contributions with shelter-confirmed receipts')
    center = width / 2
    pine, ink, muted, gold = map(HexColor, ('#185C4D', '#182421', '#52645F', '#AC8037'))

    def plain(text, y, size, color=ink, font='Helvetica', x=center):
        canvas.setFont(font, size)
        canvas.setFillColor(color)
        canvas.drawCentredString(x, y, text)

    def personal_text(text, y, size, color=ink):
        runs = []
        text = ' '.join(text.split())
        for character in text:
            font = next((face for face in FACES if ord(character) in pdfmetrics.getFont(face).face.charToGlyph), None)
            if character in '\u200c\u200d' and runs:
                font = runs[-1][0]
            if font is None:
                raise UnsupportedCertificateText
            if runs and runs[-1][0] == font:
                previous_font, previous_text = runs[-1]
                runs[-1] = previous_font, previous_text + character
            else:
                runs.append((font, character))

        def shape(font_size):
            shaped = []
            for font, segment in runs:
                glyphs = shapeStr(segment, font, font_size, force=True)
                advances = getattr(glyphs, '__shapeData__', None)
                length = sum(glyph.x_advance for glyph in advances)*font_size/1000 if advances else pdfmetrics.stringWidth(glyphs, font, font_size)
                shaped.append((font, glyphs, length))
            return shaped

        segments = shape(size)
        measured = sum(length for _, _, length in segments)
        if measured > width - 140:
            size *= (width - 140) / measured
            segments = shape(size)
        x = center - sum(length for _, _, length in segments) / 2
        canvas.setFillColor(color)
        canvas.addLiteral(f'/Span << /ActualText <FEFF{text.encode("utf-16-be").hex().upper()}> >> BDC')
        for font, glyphs, length in segments:
            canvas.setFont(font, size)
            text_object = canvas.beginText(x, y)
            text_object.textLine(glyphs)
            canvas.drawText(text_object)
            x += length
        canvas.addLiteral('EMC')

    canvas.setFillColor(HexColor('#FAF8F3'))
    canvas.rect(0, 0, width, height, stroke=0, fill=1)
    canvas.setStrokeColor(pine)
    canvas.setLineWidth(2)
    canvas.rect(24, 24, width-48, height-48, stroke=1, fill=0)
    canvas.setStrokeColor(gold)
    canvas.setLineWidth(.65)
    canvas.rect(31, 31, width-62, height-62, stroke=1, fill=0)
    canvas.setStrokeColor(HexColor('#D5C59C'))
    canvas.line(center-214, 263, center+214, 263)

    # WinterAid mark, drawn from the existing brand geometry at print resolution.
    canvas.saveState()
    canvas.translate(center-20, 542)
    canvas.scale(.625, -.625)
    canvas.setFillColor(pine)
    canvas.roundRect(0, 0, 64, 64, 18, stroke=0, fill=1)
    canvas.setFillColor(HexColor('#C4E5BA'))
    heart = canvas.beginPath()
    heart.moveTo(15, 27)
    heart.curveTo(14, 18, 25, 13, 32, 22)
    heart.curveTo(39, 13, 50, 18, 49, 27)
    heart.curveTo(48, 35, 39, 42, 32, 47)
    heart.curveTo(25, 42, 16, 35, 15, 27)
    heart.close()
    canvas.drawPath(heart, stroke=0, fill=1)
    canvas.setStrokeColor(pine)
    canvas.setLineWidth(4)
    canvas.setLineCap(1)
    canvas.line(32, 26, 32, 40)
    canvas.line(25, 33, 39, 33)
    canvas.restoreState()

    plain('WinterAid', 481, 20, pine, 'Helvetica-Bold')
    plain('CERTIFICATE OF CONTRIBUTION', 429, 23, pine, 'Helvetica-Bold')
    plain('Presented to', 390, 13, muted)
    personal_text(record.name, 338, 40)
    plain('In recognition of shelter-confirmed relief contributions to', 303, 13, muted)
    personal_text(record.campaign, 277, 18, pine)

    donor = record.role == 'DONOR'
    count_label = ('DONATION' if donor else 'DELIVERY') if record.contributions == 1 else ('DONATIONS' if donor else 'DELIVERIES')
    for x, count, label in ((center-132, record.contributions, 'CONFIRMED '+count_label),
                            (center+132, record.units, 'UNITS DELIVERED' if donor else 'UNITS CARRIED')):
        plain(f'{count:,}', 218, 26, pine, 'Helvetica-Bold', x)
        plain(label, 195, 10, muted, 'Helvetica-Bold', x)

    first, last = _date(record.first_receipt_ms), _date(record.last_receipt_ms)
    period = first if first == last else f'{first} to {last}'
    plain(f'Shelter confirmation dates (UTC)   {period}', 147, 11, muted)
    plain('Thank you for helping bring warmth where it is needed.', 113, 13, ink, 'Helvetica-Oblique')
    plain(f'WinterAid {"donor" if donor else "volunteer"} recognition   |   Record reference {record.reference}', 71, 9, muted)
    if record.practice:
        plain('PRACTICE CAMPAIGN', 48, 9, gold, 'Helvetica-Bold')
    canvas.showPage()
    canvas.save()
    return output.getvalue()
