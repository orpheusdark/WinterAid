"""On-demand, single-campaign PDF using only receipt-derived award records."""
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from math import cos, pi, sin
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


def _director_signature(canvas, x, y, ink):
    """Original connected pen strokes for the WinterAid codexora wordmark."""
    canvas.saveState()
    canvas.translate(x - 67, y)
    canvas.scale(1.3, 1.3)
    canvas.setStrokeColor(ink)
    canvas.setLineCap(1)
    canvas.setLineJoin(1)
    strokes = (
        # An open capital C, then the joined lower-case letters.
        (1.05, (21,29), ((32,40,6,37,1,20),(-2,7,11,3,22,9),(27,11,29,14,33,18))),
        (1.2, (33,18), ((35,23,28,22,24,15),(19,7,28,5,34,12),(38,17,35,21,33,18),(34,14,39,14,43,19))),
        (1.1, (45,19), ((41,23,36,14,37,10),(40,4,47,15,50,23),(56,36,58,42,57,41),(51,38,43,13,47,9),(49,6,53,15,56,18))),
        (1.05, (56,18), ((65,24,63,16,56,14),(52,5,62,8,68,17),(70,19,72,21,73,18),(74,16,72,11,77,9),(81,8,85,14,88,18))),
        (.75, (66,10), ((70,14,74,18,81,23),)),
        (1.1, (88,18), ((88,23,81,20,80,13),(78,5,87,7,91,14),(94,20,90,22,88,18),(91,15,96,19,96,22),(98,23,97,18,100,18),(103,18,97,11,99,9),(102,8,105,15,109,19))),
        (1.12, (110,18), ((105,25,100,13,103,10),(107,6,112,14,113,19),(113,21,112,20,110,18),(111,16,112,11,115,10),(120,10,126,18,129,20))),
        (.62, (17,3), ((41,6,69,-1,103,2),(115,3,124,5,129,4))),
    )
    canvas.scale(.82, 1)
    for weight, start, curves in strokes:
        canvas.setLineWidth(weight)
        path = canvas.beginPath()
        path.moveTo(*start)
        for curve in curves:
            path.curveTo(*curve)
        canvas.drawPath(path)
    canvas.restoreState()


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
    ink, muted, gold = map(HexColor, ('#14243A', '#4F5862', '#9B6E27'))
    season,paper,season_ink,season_detail=_season(datetime.now(timezone.utc).month)
    accent=HexColor(season_ink)

    def plain(text, y, size, color=ink, font='Helvetica', x=center):
        canvas.setFont(font, size)
        canvas.setFillColor(color)
        canvas.drawCentredString(x, y, text)

    def personal_text(text, y, size, color=ink, faces=FACES):
        runs = []
        text = ' '.join(text.split())
        for character in text:
            font = next((face for face in faces if ord(character) in pdfmetrics.getFont(face).face.charToGlyph), None)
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
        if measured > width - 204:
            size *= (width - 204) / measured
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

    def filigree(x,y,sx,sy):
        canvas.saveState()
        canvas.translate(x,y)
        canvas.scale(sx,sy)
        canvas.setLineCap(1)
        canvas.setStrokeColor(gold)
        canvas.setLineWidth(1.15)
        for turn in (False,True):
            canvas.saveState()
            if turn:canvas.transform(0,1,1,0,0,0)
            curl=canvas.beginPath()
            curl.moveTo(1,99)
            curl.curveTo(2,58,3,34,22,20)
            curl.curveTo(46,2,73,9,80,28)
            curl.curveTo(87,48,62,60,53,44)
            curl.curveTo(48,36,56,27,65,33)
            canvas.drawPath(curl)
            curve=canvas.beginPath()
            curve.moveTo(5,59)
            curve.curveTo(11,43,24,46,28,55)
            curve.curveTo(34,68,18,75,15,64)
            canvas.drawPath(curve)
            canvas.setFillColor(HexColor('#BE9145'))
            for size,offset in ((1,0),(.7,10),(.48,18)):
                canvas.saveState()
                canvas.translate(12+offset,37+offset*1.5)
                canvas.rotate(-23)
                canvas.ellipse(-2*size,-7*size,2*size,7*size,stroke=0,fill=1)
                canvas.restoreState()
            canvas.restoreState()
        canvas.restoreState()

    canvas.setFillColor(ink)
    canvas.rect(0,0,width,height,stroke=0,fill=1)
    canvas.setFillColor(HexColor(paper))
    canvas.rect(16,16,width-32,height-32,stroke=0,fill=1)
    canvas.setStrokeColor(gold)
    canvas.setLineWidth(.85)
    canvas.rect(27,27,width-54,height-54,stroke=1,fill=0)
    canvas.setLineWidth(.35)
    canvas.rect(33,33,width-66,height-66,stroke=1,fill=0)
    for x,sx in ((34,1),(width-34,-1)):
        for y,sy in ((34,1),(height-34,-1)):
            filigree(x,y,sx,sy)
            corner_motif(x+27*sx,y+27*sy,13)
    for x in (52,width-52):
        corner_motif(x,height/2,11)

    plain('W I N T E R A I D', 526, 13, accent, 'Times-Bold')
    plain('CERTIFICATE', 456, 58, ink, 'Times-Roman')
    plain('O F   A P P R E C I A T I O N', 423, 19, ink, 'Times-Roman')
    for left,right in ((center-155,center-20),(center+20,center+155)):
        canvas.setStrokeColor(gold)
        canvas.line(left,399,right,399)
    corner_motif(center,399,10)

    plain('This certificate is proudly presented to', 366, 17, ink, 'Times-Roman')
    personal_text(record.name, 301, 58, ink, ('Allura',*FACES))
    canvas.setStrokeColor(gold)
    canvas.line(center-273, 284, center+273, 284)

    donor = record.role == 'DONOR'
    count_label = ('donation' if donor else 'delivery') if record.contributions == 1 else ('donations' if donor else 'deliveries')
    units_label = 'unit' if record.units==1 else 'units'
    plain(f'In appreciation of {record.contributions:,} shelter-confirmed {count_label} and {record.units:,} relief {units_label} delivered for', 255, 14, ink, 'Times-Italic')
    personal_text(record.campaign, 226, 19, accent)
    first, last = _date(record.first_receipt_ms), _date(record.last_receipt_ms)
    period = first if first == last else f'{first} to {last}'
    plain(f'Shelter confirmation dates (UTC)  |  {period}', 197, 10, muted, 'Times-Roman')

    # Scalloped seal with an engraved seasonal emblem.
    seal_y=105
    seal=canvas.beginPath()
    for point in range(121):
        angle=point*pi/60
        radius=37+1.5*cos(12*angle)
        x,y=center+radius*cos(angle),seal_y+radius*sin(angle)
        if point==0:seal.moveTo(x,y)
        else:seal.lineTo(x,y)
    seal.close()
    canvas.setStrokeColor(HexColor('#6F4B1F'))
    canvas.setFillColor(HexColor('#A37732'))
    canvas.setLineWidth(.8)
    canvas.drawPath(seal,stroke=1,fill=1)
    for radius, shade in ((32,'#E8CB79'),(29,'#916A30'),(27,'#F0D691'),(24,'#A67A38'),(22,'#8E652C')):
        canvas.setFillColor(HexColor(shade))
        canvas.circle(center,seal_y,radius,stroke=0,fill=1)
    corner_motif(center,seal_y,14)

    signature_x,reference_x=center-211,center+211
    _director_signature(canvas,signature_x,107,ink)
    canvas.setStrokeColor(gold)
    canvas.line(signature_x-83,100,signature_x+83,100)
    canvas.line(reference_x-83,100,reference_x+83,100)
    plain('Director', 80, 13, ink, 'Times-Roman', signature_x)
    plain(f'{season} edition', 115, 13, ink, 'Times-Italic', reference_x)
    plain(f'Record {record.reference}', 80, 9, muted, 'Times-Roman', reference_x)
    plain('PRACTICE CAMPAIGN' if record.practice else 'Bring warmth. Make it count.', 50, 10, muted, 'Times-Italic')
    canvas.showPage()
    canvas.save()
    return output.getvalue()
