"""On-demand, single-campaign PDF using only receipt-derived award records."""
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Lock
from unicodedata import category, normalize
from urllib.parse import quote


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


@dataclass(frozen=True)
class CertificateDownload:
    pdf: bytes
    name: str

    def headers(self):
        safe_name=''.join(' ' if category(char).startswith('C') or char in '<>:"/\\|?*' else char
                          for char in normalize('NFC', self.name))
        safe_name=' '.join(safe_name.split()).strip(' .')[:80].rstrip(' .')
        filename=f'{safe_name} - WinterAid Certificate.pdf' if safe_name else 'WinterAid Certificate.pdf'
        return {'content-type':'application/pdf',
                'content-disposition':f'attachment; filename="WinterAid Certificate.pdf"; filename*=UTF-8\'\'{quote(filename,safe="")}',
                'cache-control':'private, no-store','x-content-type-options':'nosniff'}


def _season(month):
    if month in (12,1,2):return 'Winter','#F7FAFB','#276079','#B6D5E3'
    if month in (3,4,5):return 'Spring','#FCFAF7','#56764B','#D4DFC8'
    if month in (6,7,8):return 'Summer','#FDF9ED','#976822','#EDD49A'
    return 'Autumn','#FBF6EF','#97593C','#E4C7B4'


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
    if 'Allura' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('Allura',str(FONT_DIRECTORY/'Allura-Regular.ttf')))

    output = BytesIO()
    width, height = landscape(A4)
    canvas = Canvas(output, pagesize=(width, height))
    canvas.setTitle('WinterAid Contribution Certificate')
    canvas.setAuthor('WinterAid')
    canvas.setSubject('Campaign contributions with shelter-confirmed receipts')
    center = width / 2
    pine, ink, muted, gold = map(HexColor, ('#185C4D', '#182421', '#52645F', '#AC8037'))
    season,paper,season_ink,season_detail=_season(datetime.now(timezone.utc).month)
    accent=HexColor(season_ink)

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

    def corner_motif(x,y,size):
        canvas.saveState()
        canvas.translate(x,y)
        canvas.setStrokeColor(HexColor(season_detail))
        canvas.setLineWidth(.9)
        if season in ('Winter','Summer'):
            for _ in range(6 if season=='Winter' else 8):
                canvas.line(0,0 if season=='Winter' else size*.58,0,size)
                if season=='Winter':
                    canvas.lines(((0,size*.54,-size*.22,size*.76),(0,size*.54,size*.22,size*.76)))
                canvas.rotate(60 if season=='Winter' else 45)
            if season=='Summer':canvas.circle(0,0,size*.42,stroke=1,fill=0)
        else:
            for _ in range(5):
                canvas.ellipse(-size*.21,size*.18,size*.21,size,stroke=1,fill=0)
                canvas.rotate(72)
        canvas.restoreState()

    canvas.setFillColor(HexColor(paper))
    canvas.rect(0, 0, width, height, stroke=0, fill=1)
    canvas.setStrokeColor(accent)
    canvas.setLineWidth(2.2)
    canvas.rect(21, 21, width-42, height-42, stroke=1, fill=0)
    canvas.setStrokeColor(gold)
    canvas.setLineWidth(.65)
    canvas.rect(31, 31, width-62, height-62, stroke=1, fill=0)
    canvas.setStrokeColor(HexColor('#D5C59C'))
    canvas.line(center-218, 249, center+218, 249)
    for x in (68,width-68):
        for y in (73,height-73):corner_motif(x,y,22)
        corner_motif(x,center*.72,12)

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

    plain(f'WinterAid  /  {season} edition', 480, 13, pine, 'Helvetica-Bold')
    plain('Certificate', 421, 55, accent, 'Times-Roman')
    plain('OF CONTRIBUTION', 394, 15, pine, 'Helvetica-Bold')
    plain('Presented to', 361, 13, muted, 'Times-Italic')
    personal_text(record.name, 310, 42)
    plain('In recognition of shelter-confirmed relief contributions to', 279, 13, muted)
    personal_text(record.campaign, 255, 17, pine)

    donor = record.role == 'DONOR'
    count_label = ('DONATION' if donor else 'DELIVERY') if record.contributions == 1 else ('DONATIONS' if donor else 'DELIVERIES')
    for x, count, label in ((center-132, record.contributions, 'CONFIRMED '+count_label),
                            (center+132, record.units, 'UNITS DELIVERED' if donor else 'UNITS CARRIED')):
        plain(f'{count:,}', 208, 26, pine, 'Helvetica-Bold', x)
        plain(label, 186, 10, muted, 'Helvetica-Bold', x)

    first, last = _date(record.first_receipt_ms), _date(record.last_receipt_ms)
    period = first if first == last else f'{first} to {last}'
    plain(f'Shelter confirmation dates (UTC)   {period}', 153, 11, muted)
    plain('Thank you for helping bring warmth where it is needed.', 128, 13, ink, 'Times-Italic')
    reference_x, signature_x = center-182, center+182
    plain(f'WinterAid {"donor" if donor else "volunteer"} recognition', 81, 10, pine, 'Helvetica-Bold', reference_x)
    plain(f'Record reference {record.reference}', 62, 8, muted, x=reference_x)
    plain('codexora', 77, 32, ink, 'Allura', signature_x)
    canvas.setStrokeColor(gold)
    canvas.line(signature_x-64, 70, signature_x+64, 70)
    plain('Director', 53, 10, pine, 'Helvetica-Bold', signature_x)
    if record.practice:
        plain('PRACTICE CAMPAIGN', 45, 9, muted, 'Helvetica-Bold')
    canvas.showPage()
    canvas.save()
    return output.getvalue()
