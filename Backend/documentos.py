# ══════════════════════════════════════════════════════════════════════════════
#  documentos.py — Diseño de las facturas en PDF (reportlab) y Word (python-docx)
#
#  Un solo diseño para el facturador médico y el personal: membrete con los datos
#  del emisor, bloque de número/fecha, recuadros de concepto y cliente, tabla con
#  filas alternas, totales y pie con número de página. Colores de la app:
#  verde carbón (#202923) y verde clínico (#0f766e).
#
#  Entrada común (dict "doc"):
#    emisor:   {nombre, cargo, lineas:[str]}          datos de quien factura
#    tipo:     "FACTURA"                              título del documento
#    numero, fecha, vence(opcional), estado(opcional: pagada|pendiente|vencida)
#    concepto: (titulo, texto) opcional               recuadro izquierdo
#    cliente:  (titulo, [lineas]) opcional            recuadro derecho
#    columnas: [(titulo, ancho_relativo, "L"|"R"|"C")]
#    filas:    [[celdas en texto]]
#    subtotal, iva_pct, iva, total (números)
#    notas:    str opcional
# ══════════════════════════════════════════════════════════════════════════════

from datetime import datetime
import unicodedata
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT, TA_LEFT, TA_CENTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, KeepTogether
from reportlab.pdfgen import canvas as rl_canvas

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor

# ── Paleta de la marca ───────────────────────────────────────────────────────
CARBON = "#202923"   # bloques destacados (cabecera de tabla, TOTAL)
CLIN   = "#0f766e"   # acento clínico (cargo, líneas finas)
INK    = "#17211e"   # texto principal
MUTED  = "#64716b"   # texto de apoyo
LINE   = "#e7e4dc"   # bordes
SOFT   = "#f7f6f1"   # fondos suaves / filas alternas
ESTADOS = {"pagada": ("#15803d", "#e8f6ed", "PAGADA"),
           "pendiente": ("#a16207", "#fbf1dc", "PENDIENTE"),
           "vencida": ("#b42318", "#fbeaea", "VENCIDA")}


def money(v) -> str:
    """Formato de pesos colombianos: $1.234.567"""
    return "$" + f"{float(v or 0):,.0f}".replace(",", ".")


# ══════════════════════════════════════════════════════════════════════════════
#  PDF
# ══════════════════════════════════════════════════════════════════════════════

def _estilos():
    """Estilos de párrafo del PDF (Helvetica, tamaños sobrios)."""
    base = dict(fontName="Helvetica", fontSize=9, leading=12, textColor=colors.HexColor(INK))
    return {
        "emisor":  ParagraphStyle("emisor", **{**base, "fontName": "Helvetica-Bold", "fontSize": 14, "leading": 17}),
        "cargo":   ParagraphStyle("cargo", **{**base, "fontName": "Helvetica-Bold", "fontSize": 8.5, "textColor": colors.HexColor(CLIN)}),
        "dato":    ParagraphStyle("dato", **{**base, "fontSize": 8.5, "leading": 11, "textColor": colors.HexColor(MUTED)}),
        "tipo":    ParagraphStyle("tipo", **{**base, "fontName": "Helvetica-Bold", "fontSize": 18, "leading": 21, "alignment": TA_RIGHT}),
        "meta":    ParagraphStyle("meta", **{**base, "fontSize": 9, "leading": 13, "alignment": TA_RIGHT, "textColor": colors.HexColor(MUTED)}),
        "rotulo":  ParagraphStyle("rotulo", **{**base, "fontName": "Helvetica-Bold", "fontSize": 7.5, "textColor": colors.HexColor(MUTED)}),
        "caja":    ParagraphStyle("caja", **{**base, "fontSize": 9.5, "leading": 13}),
        "th":      ParagraphStyle("th", **{**base, "fontName": "Helvetica-Bold", "fontSize": 8, "textColor": colors.white}),
        "td":      ParagraphStyle("td", **{**base, "fontSize": 9.5, "leading": 12}),
        "notas":   ParagraphStyle("notas", **{**base, "fontSize": 8.5, "leading": 12, "textColor": colors.HexColor(MUTED)}),
    }


class _CanvasConPaginas(rl_canvas.Canvas):
    """Canvas que escribe el pie 'Página X de Y' cuando ya conoce el total de páginas."""
    def __init__(self, *args, pie="", **kwargs):
        super().__init__(*args, **kwargs)
        self._paginas = []
        self._pie = pie

    def showPage(self):
        self._paginas.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._paginas)
        for estado in self._paginas:
            self.__dict__.update(estado)
            self._dibujar_pie(total)
            super().showPage()
        super().save()

    def _dibujar_pie(self, total):
        w, _ = self._pagesize
        self.setStrokeColor(colors.HexColor(LINE)); self.setLineWidth(0.6)
        self.line(18 * mm, 14 * mm, w - 18 * mm, 14 * mm)
        self.setFont("Helvetica", 7.5); self.setFillColor(colors.HexColor(MUTED))
        self.drawString(18 * mm, 10 * mm, self._pie)
        self.drawRightString(w - 18 * mm, 10 * mm, f"Página {self._pageNumber} de {total}")


def build_pdf(path, doc, pagesize):
    """Genera el PDF de la factura en 'path' con el diseño de la marca."""
    st = _estilos()
    e = lambda s: escape(unicodedata.normalize("NFC", str(s or "")))  # texto seguro para Paragraph (tildes unidas)
    ancho_util = pagesize[0] - 36 * mm
    story = []

    # ── Membrete: emisor (izquierda) | tipo, número y fecha (derecha) ──
    em = doc["emisor"]
    izq = [Paragraph(e(em["nombre"]), st["emisor"])]
    if em.get("cargo"):
        izq.append(Paragraph(e(em["cargo"]).upper(), st["cargo"]))
    for l in em.get("lineas", []):
        if l: izq.append(Paragraph(e(l), st["dato"]))
    meta = f"<b>N°</b> <font name='Courier-Bold' color='{INK}'>{e(doc['numero'])}</font><br/>Fecha: {e(doc['fecha'])}"
    if doc.get("vence"):
        meta += f"<br/>Vence: {e(doc['vence'])}"
    der = [Paragraph(e(doc.get("tipo", "FACTURA")), st["tipo"]), Spacer(1, 3), Paragraph(meta, st["meta"])]
    estado = ESTADOS.get(doc.get("estado") or "")
    if estado:
        sello = Table([[Paragraph(f"<font color='{estado[0]}'><b>{estado[2]}</b></font>",
                                  ParagraphStyle("s", fontName="Helvetica-Bold", fontSize=8, alignment=TA_CENTER))]],
                      colWidths=[28 * mm], rowHeights=[6.5 * mm])
        sello.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(estado[1])),
                                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ROUNDEDCORNERS", [3, 3, 3, 3])]))
        # Fila de dos columnas para que el sello quede pegado a la derecha
        fila_sello = Table([["", sello]], colWidths=[ancho_util * 0.4 - 28 * mm, 28 * mm])
        fila_sello.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                        ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        der += [Spacer(1, 5), fila_sello]
    cab = Table([[izq, der]], colWidths=[ancho_util * 0.6, ancho_util * 0.4])
    cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                             ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [cab, Spacer(1, 8)]
    # Línea clínica bajo el membrete
    linea = Table([[""]], colWidths=[ancho_util], rowHeights=[1.6])
    linea.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(CLIN))]))
    story += [linea, Spacer(1, 10)]

    # ── Recuadros: concepto | cliente ──
    cajas = []
    for bloque in (doc.get("concepto"), doc.get("cliente")):
        if not bloque:
            continue
        titulo, contenido = bloque
        lineas = contenido if isinstance(contenido, list) else [contenido]
        celda = [Paragraph(e(titulo).upper(), st["rotulo"]), Spacer(1, 3)]
        celda += [Paragraph(("<b>%s</b>" % e(l)) if i == 0 else e(l), st["caja"]) for i, l in enumerate(lineas) if l]
        cajas.append(celda)
    if cajas:
        anchos = [ancho_util / len(cajas) - (3 if len(cajas) > 1 else 0)] * len(cajas)
        fila = []
        for i, c in enumerate(cajas):
            t = Table([[c]], colWidths=[anchos[i]])
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(SOFT)),
                                   ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(LINE)),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                                   ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
            fila.append(t)
        grupo = Table([fila], colWidths=[ancho_util / len(cajas)] * len(cajas))
        grupo.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        story += [grupo, Spacer(1, 12)]

    # ── Tabla de detalle ──
    cols = doc["columnas"]
    total_rel = sum(c[1] for c in cols)
    anchos = [ancho_util * c[1] / total_rel for c in cols]
    al = {"L": TA_LEFT, "R": TA_RIGHT, "C": TA_CENTER}
    head = [Paragraph(e(c[0]).upper(), ParagraphStyle("h", parent=st["th"], alignment=al[c[2]])) for c in cols]
    body = [[Paragraph(e(v), ParagraphStyle("c", parent=st["td"], alignment=al[cols[j][2]])) for j, v in enumerate(f)]
            for f in doc["filas"]]
    tabla = Table([head] + body, colWidths=anchos, repeatRows=1)
    estilo = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(CARBON)),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
              ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
              ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor(LINE))]
    for i in range(1, len(body) + 1):
        if i % 2 == 0:
            estilo.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor(SOFT)))
    tabla.setStyle(TableStyle(estilo))
    story += [tabla, Spacer(1, 10)]

    # ── Totales (a la derecha; TOTAL en bloque carbón) ──
    filas_tot = [["Subtotal", money(doc["subtotal"])]]
    if doc.get("iva_pct"):
        filas_tot.append([f"IVA ({float(doc['iva_pct']):g}%)", money(doc.get("iva", 0))])
    filas_tot.append(["TOTAL", money(doc["total"])])
    tot = Table(filas_tot, colWidths=[38 * mm, 40 * mm])
    n = len(filas_tot) - 1
    tot.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9.5), ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor(INK)),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, n - 1), 0.4, colors.HexColor(LINE)),
        ("BACKGROUND", (0, n), (-1, n), colors.HexColor(CARBON)), ("TEXTCOLOR", (0, n), (-1, n), colors.white),
        ("FONT", (0, n), (0, n), "Helvetica-Bold", 9), ("FONT", (1, n), (1, n), "Helvetica-Bold", 12.5),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, n), (-1, n), 7), ("BOTTOMPADDING", (0, n), (-1, n), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8)]))
    tot.hAlign = "RIGHT"
    bloque_final = [tot]
    if doc.get("notas"):
        bloque_final += [Spacer(1, 12), Paragraph("NOTAS Y CONDICIONES", st["rotulo"]), Spacer(1, 2),
                         Paragraph(e(doc["notas"]).replace("\n", "<br/>"), st["notas"])]
    story.append(KeepTogether(bloque_final))

    pie = f"{em['nombre']} · Generado el {datetime.now():%d/%m/%Y %H:%M} con Facturador FL"
    plantilla = SimpleDocTemplate(str(path), pagesize=pagesize, leftMargin=18 * mm, rightMargin=18 * mm,
                                  topMargin=16 * mm, bottomMargin=20 * mm,
                                  title=f"{doc.get('tipo', 'Factura')} {doc['numero']}", author=em["nombre"])
    plantilla.build(story, canvasmaker=lambda *a, **k: _CanvasConPaginas(*a, pie=pie, **k))
    return path


# ══════════════════════════════════════════════════════════════════════════════
#  WORD
# ══════════════════════════════════════════════════════════════════════════════

def _rgb(hexa):
    """'#202923' → RGBColor"""
    h = hexa.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

def _sombrear(celda, hexa):
    """Color de fondo de una celda de tabla."""
    tcPr = celda._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hexa.lstrip("#"))
    tcPr.append(shd)

def _bordes(tabla, color=LINE, interior=True, exterior=True):
    """Bordes finos de la tabla (o ninguno)."""
    tblPr = tabla._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{lado}")
        visible = (exterior and lado in ("top", "bottom")) or (interior and lado == "insideH")
        el.set(qn("w:val"), "single" if visible else "nil")
        if visible:
            el.set(qn("w:sz"), "4"); el.set(qn("w:color"), color.lstrip("#"))
        b.append(el)
    tblPr.append(b)

def _margenes(tabla, arriba=70, lados=110):
    """Espacio interno de las celdas (en twips: 20 = 1 punto)."""
    tblPr = tabla._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for lado, v in (("top", arriba), ("bottom", arriba), ("left", lados), ("right", lados)):
        el = OxmlElement(f"w:{lado}"); el.set(qn("w:w"), str(v)); el.set(qn("w:type"), "dxa"); mar.append(el)
    tblPr.append(mar)

def _anchos(tabla, anchos):
    """Fija el ancho de cada columna (Word y LibreOffice lo respetan con diseño fijo)."""
    tabla.autofit = False
    tblPr = tabla._tbl.tblPr
    lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
    tw = OxmlElement("w:tblW"); tw.set(qn("w:w"), str(int(sum(anchos) / 635))); tw.set(qn("w:type"), "dxa"); tblPr.append(tw)
    for i, a in enumerate(anchos):
        tabla.columns[i].width = a
        for fila in tabla.rows:
            fila.cells[i].width = a

def _texto(par, txt, size=9.5, bold=False, color=INK, font=None):
    """Agrega un fragmento de texto con formato a un párrafo."""
    r = par.add_run(unicodedata.normalize("NFC", str(txt or "")))
    r.font.size = Pt(size); r.bold = bold; r.font.color.rgb = _rgb(color)
    if font: r.font.name = font
    return r

def _parrafo(celda, primero=False, align=None):
    """Primer párrafo de la celda o uno nuevo, sin espacio extra."""
    p = celda.paragraphs[0] if primero else celda.add_paragraph()
    p.paragraph_format.space_after = Pt(0); p.paragraph_format.space_before = Pt(0)
    if align: p.alignment = align
    return p

def _campo_pagina(par):
    """Inserta el número de página (campo PAGE) en un párrafo."""
    for tipo, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        r = par.add_run(); r.font.size = Pt(7.5); r.font.color.rgb = _rgb(MUTED)
        if tipo:
            f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), tipo); r._r.append(f)
        else:
            t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve"); t.text = txt; r._r.append(t)

def build_docx(path, doc, carta=True):
    """Genera el Word de la factura en 'path' con el mismo diseño del PDF."""
    d = Document()
    sec = d.sections[0]
    if carta:
        sec.page_width, sec.page_height = Cm(21.59), Cm(27.94)
    else:
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    sec.left_margin = sec.right_margin = Cm(1.8)
    normal = d.styles["Normal"]; normal.font.name = "Arial"; normal.font.size = Pt(9.5)
    normal.paragraph_format.space_after = Pt(0)
    ancho = sec.page_width - sec.left_margin - sec.right_margin

    # ── Membrete ──
    em = doc["emisor"]
    cab = d.add_table(rows=1, cols=2); _bordes(cab, interior=False, exterior=False)
    izq, der = cab.rows[0].cells
    _anchos(cab, [int(ancho * 0.6), int(ancho * 0.4)]); _margenes(cab, 0, 0)
    _texto(_parrafo(izq, True), em["nombre"], 14, True)
    if em.get("cargo"):
        _texto(_parrafo(izq), em["cargo"].upper(), 8.5, True, CLIN)
    for l in em.get("lineas", []):
        if l: _texto(_parrafo(izq), l, 8.5, False, MUTED)
    _texto(_parrafo(der, True, WD_ALIGN_PARAGRAPH.RIGHT), doc.get("tipo", "FACTURA"), 18, True)
    p = _parrafo(der, align=WD_ALIGN_PARAGRAPH.RIGHT)
    _texto(p, "N° ", 9, True, MUTED); _texto(p, doc["numero"], 9.5, True, INK, "Courier New")
    _texto(_parrafo(der, align=WD_ALIGN_PARAGRAPH.RIGHT), f"Fecha: {doc['fecha']}", 9, False, MUTED)
    if doc.get("vence"):
        _texto(_parrafo(der, align=WD_ALIGN_PARAGRAPH.RIGHT), f"Vence: {doc['vence']}", 9, False, MUTED)
    estado = ESTADOS.get(doc.get("estado") or "")
    if estado:
        _texto(_parrafo(der, align=WD_ALIGN_PARAGRAPH.RIGHT), f"● {estado[2]}", 8.5, True, estado[0])

    # Línea clínica
    ln = d.add_paragraph(); ln.paragraph_format.space_before = Pt(6); ln.paragraph_format.space_after = Pt(8)
    pPr = ln._p.get_or_add_pPr(); bdr = OxmlElement("w:pBdr"); bot = OxmlElement("w:bottom")
    bot.set(qn("w:val"), "single"); bot.set(qn("w:sz"), "12"); bot.set(qn("w:color"), CLIN.lstrip("#"))
    bdr.append(bot); pPr.append(bdr)

    # ── Recuadros concepto | cliente ──
    bloques = [b for b in (doc.get("concepto"), doc.get("cliente")) if b]
    if bloques:
        cajas = d.add_table(rows=1, cols=len(bloques)); _bordes(cajas, interior=False, exterior=False)
        _anchos(cajas, [int(ancho / len(bloques))] * len(bloques)); _margenes(cajas, 120, 160)
        for i, (titulo, contenido) in enumerate(bloques):
            c = cajas.rows[0].cells[i]; _sombrear(c, SOFT)
            _texto(_parrafo(c, True), titulo.upper(), 7.5, True, MUTED)
            lineas = contenido if isinstance(contenido, list) else [contenido]
            for j, l in enumerate(x for x in lineas if x):
                _texto(_parrafo(c), l, 9.5, j == 0)
        d.add_paragraph().paragraph_format.space_after = Pt(4)

    # ── Tabla de detalle ──
    cols = doc["columnas"]
    t = d.add_table(rows=1, cols=len(cols)); t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _bordes(t, interior=True, exterior=False)
    total_rel = sum(c[1] for c in cols)
    al = {"L": WD_ALIGN_PARAGRAPH.LEFT, "R": WD_ALIGN_PARAGRAPH.RIGHT, "C": WD_ALIGN_PARAGRAPH.CENTER}
    for j, c in enumerate(cols):
        cel = t.rows[0].cells[j]; cel.width = int(ancho * c[1] / total_rel); _sombrear(cel, CARBON)
        _texto(_parrafo(cel, True, al[c[2]]), c[0].upper(), 8, True, "#ffffff")
    for i, fila in enumerate(doc["filas"], 1):
        celdas = t.add_row().cells
        for j, v in enumerate(fila):
            celdas[j].width = int(ancho * cols[j][1] / total_rel)
            if i % 2 == 0: _sombrear(celdas[j], SOFT)
            _texto(_parrafo(celdas[j], True, al[cols[j][2]]), v, 9.5)
    _anchos(t, [int(ancho * c[1] / total_rel) for c in cols]); _margenes(t, 80, 110)
    # La fila de títulos se repite en cada página
    trPr = t.rows[0]._tr.get_or_add_trPr(); rep = OxmlElement("w:tblHeader"); rep.set(qn("w:val"), "true"); trPr.append(rep)
    d.add_paragraph().paragraph_format.space_after = Pt(4)

    # ── Totales ──
    filas_tot = [("Subtotal", money(doc["subtotal"]))]
    if doc.get("iva_pct"):
        filas_tot.append((f"IVA ({float(doc['iva_pct']):g}%)", money(doc.get("iva", 0))))
    filas_tot.append(("TOTAL", money(doc["total"])))
    tt = d.add_table(rows=len(filas_tot), cols=2); tt.alignment = WD_TABLE_ALIGNMENT.RIGHT
    _bordes(tt, interior=True, exterior=False)
    _anchos(tt, [Cm(3.8), Cm(4.4)]); _margenes(tt, 80, 120)
    for k, (a, b) in enumerate(filas_tot):
        c1, c2 = tt.rows[k].cells
        es_total = k == len(filas_tot) - 1
        if es_total:
            _sombrear(c1, CARBON); _sombrear(c2, CARBON)
        _texto(_parrafo(c1, True), a, 9 if es_total else 9.5, es_total, "#ffffff" if es_total else INK)
        _texto(_parrafo(c2, True, WD_ALIGN_PARAGRAPH.RIGHT), b, 12.5 if es_total else 9.5, es_total, "#ffffff" if es_total else INK)

    if doc.get("notas"):
        n = d.add_paragraph(); n.paragraph_format.space_before = Pt(12)
        _texto(n, "NOTAS Y CONDICIONES", 7.5, True, MUTED)
        _texto(d.add_paragraph(), doc["notas"], 8.5, False, MUTED)

    # ── Pie con emisor, fecha y página ──
    pie = sec.footer.paragraphs[0]
    _texto(pie, f"{em['nombre']} · Generado el {datetime.now():%d/%m/%Y %H:%M} con Facturador FL · Página ", 7.5, False, MUTED)
    _campo_pagina(pie)
    d.save(path)
    return path
