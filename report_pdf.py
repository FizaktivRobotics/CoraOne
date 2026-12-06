"""
The PDF report at the end of the assessment: everything shown on the results screen,
on one A4 page (or more), easy to print or send.

It is built with Qt (QTextDocument + QPdfWriter), so it needs no extra libraries
and renders special characters correctly. It must be called from the app's main thread.
"""
import html
import os
from datetime import datetime

from PySide6.QtCore import QMarginsF, QPointF, QUrl, Qt
from PySide6.QtGui import (QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPainterPath,
                           QPdfWriter, QPen, QTextDocument)

PRODUCT_NAME = "CoraOne"      # change the product name here
REPORTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "rapoarte")

ACCENT, WARN, BAD, MUTED, LINE = "#1aa385", "#d68a00", "#d64545", "#6b778a", "#dde3ea"


def latest_path(uid):
    """An athlete's latest report (the phone app serves it too)."""
    return os.path.join(REPORTS_DIR, f"{uid}.pdf")


def _e(x):
    return html.escape(str(x)) if x is not None else "—"


def _f(v, unit="", d=0):
    return "—" if v is None else f"{v:.{d}f}{unit}"


def _color(v):
    return MUTED if v is None else ACCENT if v >= 75 else WARN if v >= 50 else BAD


def _md(text):
    """Minimal Markdown (**bold**, *italic*, lists) -> HTML for Qt."""
    import re
    out, in_list = [], False
    for line in (text or "").split("\n"):
        l = html.escape(line)
        l = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", l)
        l = re.sub(r"\*(.+?)\*", r"<i>\1</i>", l)
        if l.strip().startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{l.strip()[2:]}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if l.strip():
            out.append(f"<p>{l}</p>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def _line_chart(values, w=900, h=180, color=ACCENT, labels=None):
    """A simple chart (for R-R and history), drawn as an image."""
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(QColor("white"))
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return img
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1.0
    top, bottom, left, right = 30, 34 if labels else 14, 40, 40
    pts = [QPointF(left + i / (len(vals) - 1) * (w - left - right),
                   top + (1 - (v - lo) / rng) * (h - top - bottom)) for i, v in enumerate(vals)]
    p.setPen(QPen(QColor(LINE), 2))
    p.drawLine(left, h - bottom, w - right, h - bottom)
    path = QPainterPath(pts[0])
    for pt in pts[1:]:
        path.lineTo(pt)
    p.setPen(QPen(QColor(color), 4))
    p.drawPath(path)
    p.setBrush(QColor(color))
    f = QFont("Arial", 13)
    p.setFont(f)
    for i, pt in enumerate(pts):
        p.drawEllipse(pt, 5, 5)
        if labels:
            p.setPen(QColor(MUTED))
            p.drawText(int(pt.x()) - 40, h - 24, 80, 20, Qt.AlignHCenter, labels[i])
            p.setPen(QColor("#1d2533"))
            p.drawText(int(pt.x()) - 40, int(pt.y()) - 26, 80, 20, Qt.AlignHCenter, f"{vals[i]:.0f}")
            p.setPen(QPen(QColor(color), 4))
    p.end()
    return img


def _bar(v, width=170):
    """A 0-100 score bar, as an HTML table (Qt does not support advanced CSS)."""
    if v is None:
        return "—"
    fill = max(1, int(v))
    return (f'<table cellspacing="0" cellpadding="0" width="{width}"><tr>'
            f'<td width="{fill}%" bgcolor="{_color(v)}" height="9"></td>'
            f'<td width="{100 - fill}%" bgcolor="{LINE}"></td></tr></table>')


def build_pdf(summary, profile, path):
    """summary = ResultsPage.export_summary(...); profile = the athlete's profile.
    Summary keys: inainte = before, in_timpul = during, dupa = after."""
    s = summary
    a, t, d = s.get("inainte") or {}, s.get("in_timpul") or {}, s.get("dupa") or {}
    bf, sc, tp = s.get("body_fat") or {}, s.get("scanare") or {}, s.get("tempo") or {}
    n = s.get("nutritie") or {}
    when = (s.get("data") or datetime.now().isoformat())[:16].replace("T", " ")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    writer = QPdfWriter(path)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(14, 14, 14, 14),
                                     QPageLayout.Millimeter))
    writer.setResolution(150)
    writer.setTitle(f"{PRODUCT_NAME} - {profile.get('nume')}")
    page = writer.pageLayout().paintRectPoints().size()       # the writing area, in points
    tw = int(page.width()) - 4

    doc = QTextDocument()
    doc.setPageSize(page.toSizeF())
    doc.setDefaultFont(QFont("Arial", 9))

    # the charts, as images included in the document
    doc.addResource(QTextDocument.ImageResource, QUrl("rr.png"), _line_chart(a.get("rr") or [], color="#d6456b"))
    ses = (profile.get("sesiuni") or [])[-8:]
    hist_vals = [x.get("potrivire") for x in ses]
    doc.addResource(QTextDocument.ImageResource, QUrl("hist.png"),
                    _line_chart(hist_vals, h=200, labels=[f"{(x.get('data') or '')[8:10]}.{(x.get('data') or '')[5:7]}" for x in ses]))

    css = f"""
      h1 {{ font-size: 20pt; color: #0e131d; margin: 0; }}
      h2 {{ font-size: 12pt; color: {ACCENT}; margin-top: 14px; margin-bottom: 4px; }}
      .muted {{ color: {MUTED}; }}
      td {{ padding: 3px 6px; }}
      th {{ padding: 3px 6px; color: {MUTED}; text-align: left; font-weight: normal; }}
      .big {{ font-size: 15pt; font-weight: bold; }}
    """
    score_rows = "".join(
        f"<tr><td width='190'>{_e(k)}</td><td width='190'>{_bar(v)}</td><td align='right'><b>{_f(v)}</b></td></tr>"
        for k, v in (s.get("scoruri") or {}).items())
    improve = "".join(f"<li><b>{_e(x['zona'])}</b> ({_f(x['scor'])}/100): {_e(x['sfat'])}</li>"
                      for x in s.get("de_imbunatatit") or [])
    rep_rows = "".join(
        f"<tr><td>{i}</td><td>{_f(r['coborare'], ' s', 1)}</td><td>{_f(r['jos'], ' s', 1)}</td>"
        f"<td>{_f(r['urcare'], ' s', 1)}</td><td>{_f(r['sus'], ' s', 1)}</td><td><b>{_f(r['durata'], ' s', 1)}</b></td></tr>"
        for i, r in enumerate(tp.get("repetari") or [], 1))
    V = {"progres": (ACCENT, "▲ improved"), "regres": (BAD, "▼ declined"),
         "stabil": (MUTED, "● stable"), "schimbare": (MUTED, "◆ changed")}
    evo_rows = "".join(
        f"<tr><td>{_e(x['eticheta'])}</td><td align='right'>{_f(x['anterior'], '', 1)}</td>"
        f"<td align='right'><b>{_f(x['acum'], '', 1)}</b></td>"
        f"<td><font color='{V.get(x['verdict'], (MUTED,))[0]}'><b>{V.get(x['verdict'], (MUTED, x['verdict']))[1]}</b></font></td></tr>"
        for x in s.get("evolutie") or [])
    hist_rows = "".join(
        f"<tr><td>{_e((x.get('data') or '')[:10])}</td><td>{_f(x.get('puls_repaus'))}</td><td>{_f(x.get('hrv'))}</td>"
        f"<td>{_f(x.get('scadere_puls'))}</td><td>{_f(x.get('flotari'))}</td><td>{_f(x.get('tempo_scor'))}</td>"
        f"<td>{_f(x.get('body_fat'), '%', 1)}</td><td><b>{_f(x.get('potrivire'))}</b></td></tr>"
        for x in reversed(ses))
    goal = {"deficit": "calorie deficit", "surplus": "calorie surplus", "mentinere": "maintenance"}.get(n.get("obiectiv"), "—")

    body = f"""
    <html><head><style>{css}</style></head><body>
    <table width="100%"><tr>
      <td><h1>{_e(PRODUCT_NAME)}</h1><span class="muted">Sports assessment report</span></td>
      <td align="right"><span class="big">{_e(profile.get('nume'))}</span><br>
        <span class="muted">{_e(s.get('sport'))} · {_e(when)} · card {_e(profile.get('uid'))}</span></td>
    </tr></table>
    <hr>
    <table width="100%"><tr>
      <td width="25%"><span class="muted">Fit with the sport</span><br>
        <font size="6" color="{_color(s.get('potrivire'))}"><b>{_f(s.get('potrivire'))}</b></font> <span class="muted">/100</span></td>
      <td width="25%"><span class="muted">Resting heart rate</span><br><span class="big">{_f(a.get('puls'), ' BPM')}</span></td>
      <td width="25%"><span class="muted">Push-ups</span><br><span class="big">{t.get('flotari', 0)} / 5</span></td>
      <td width="25%"><span class="muted">Recovery in 30 s</span><br><span class="big">{('−' + _f(d.get('scadere_puls'), ' BPM')) if d.get('scadere_puls') else '—'}</span></td>
    </tr></table>
    <p class="muted">Profile: {_e('male' if profile.get('sex') == 'M' else 'female')}, {_e(profile.get('varsta'))} years,
      {_e(profile.get('inaltime'))} cm, {_f(profile.get('greutate'), ' kg', 1)}, {_e(profile.get('antrenamente'))} training sessions/week.</p>

    <h2>1. Before training</h2>
    <table width="100%"><tr>
      <td>Resting heart rate: <b>{_f(a.get('puls'), ' BPM')}</b></td>
      <td>HRV (RMSSD): <b>{_f(a.get('hrv'), ' ms')}</b></td>
      <td>Mean R-R interval: <b>{_f(a.get('rr_mediu'), ' ms')}</b></td></tr></table>
    <p class="muted">The R-R intervals (the time between beats):</p>
    <img src="rr.png" width="{tw}">

    <h2>2. During training (5 push-ups)</h2>
    <table width="100%"><tr>
      <td>Full push-ups: <b>{t.get('flotari', 0)} / 5</b> (incomplete: {t.get('incomplete', 0)})</td>
      <td>Elbow at the bottom: <b>{_f(t.get('cot'), '°')}</b> (ideal ≤ 90°)</td>
      <td>Straight body: <b>{_f(t.get('corp'), '°')}</b> (ideal ≥ 165°)</td></tr>
      <tr><td>Muscle activation: <b>{_f(t.get('muschi_activare'), '× compared with rest', 1)}</b></td>
      <td>Muscle fatigue: <b>{_f(t.get('muschi_oboseala'), '', 2)}</b> (1 = none)</td>
      <td>Tempo: <b>{_e(tp.get('notatie'))}</b> s · score {_f(tp.get('scor'))}/100</td></tr></table>
    <p class="muted">Tempo = down – bottom – up – top, in seconds. Target for control: 2 – 0 – 1 – 0.</p>
    <table border="0" cellspacing="0" width="70%">
      <tr><th>Push-up</th><th>Down</th><th>Bottom</th><th>Up</th><th>Top</th><th>Total</th></tr>{rep_rows}</table>
    <p><b>How to improve your tempo:</b></p>{_md(chr(10).join('- ' + x for x in tp.get('sugestii') or []))}

    <h2>3. After training</h2>
    <p>Your heart rate dropped by <b>{_f(d.get('scadere_puls'), ' BPM')}</b>: from {_f(d.get('puls_imediat'), ' BPM')} right after exercise
      to {_f(d.get('puls_final'), ' BPM')} at the end. HRV after exercise: <b>{_f(d.get('hrv'), ' ms')}</b>
      (before: {_f(a.get('hrv'), ' ms')}).</p>

    <h2>4. Body (360° scan)</h2>
    <table width="100%"><tr>
      <td>Estimated body fat: <b>{_f(bf.get('procent'), '%', 1)}</b>
        {('(likely range ' + _f(bf['interval'][0]) + '–' + _f(bf['interval'][1]) + '%, ' + _e(bf.get('categorie')) + ')') if bf.get('interval') else ''}</td>
      <td>Waist: <b>{_f(sc.get('talie_circ_cm'), ' cm')}</b> · Hips: <b>{_f(sc.get('solduri_circ_cm'), ' cm')}</b></td></tr>
      <tr><td>Chest: <b>{_f(sc.get('piept_circ_cm'), ' cm')}</b> · Neck: <b>{_f(sc.get('gat_circ_cm'), ' cm')}</b></td>
      <td>Shoulders: <b>{_f(sc.get('umeri_latime_cm'), ' cm')}</b> · Shoulder/pelvis tilt:
        <b>{_f(sc.get('inclinare_umeri_grade'), '°', 1)} / {_f(sc.get('inclinare_bazin_grade'), '°', 1)}</b></td></tr></table>
    <p class="muted">Body fat and circumferences are estimates from the scan, not medical measurements.</p>

    <h2>5. Recommendations for {_e(s.get('sport'))}</h2>
    <table cellspacing="0">{score_rows}</table>
    <p><b>Where to improve:</b></p><ul>{improve}</ul>
    {('<p><b>The AI coach:</b></p>' + _md(s.get('explicatie_ai'))) if s.get('explicatie_ai') else ''}

    <h2>6. Nutrition</h2>
    {(f"<p>Recommendation: <b>{goal}</b> · <b>{n.get('kcal')} kcal/day</b>"
      f" (maintenance {n.get('tdee')} kcal, basal metabolic rate {n.get('bmr')} kcal) ·"
      f" protein, indicative {n['proteine_g'][0]}–{n['proteine_g'][1]} g/day.</p>"
      + "".join(f"<p>{_e(m)}</p>" for m in n.get('motive') or [])) if n.get('ok') else f"<p>{_e(n.get('motiv'))}</p>"}

    <h2>7. Progress</h2>
    {(f"<p>Compared with the previous assessment: <b>{s['evolutie_rezumat']['progres']} improved, "
      f"{s['evolutie_rezumat']['regres']} declined, {s['evolutie_rezumat']['stabil']} stable</b>.</p>"
      f"<table cellspacing='0'><tr><th>Value</th><th>Before</th><th>Now</th><th></th></tr>{evo_rows}</table>")
      if s.get('evolutie_rezumat') else '<p>First assessment on this card.</p>'}
    {(f'<p class="muted">Fit with the sport, over the latest assessments:</p><img src="hist.png" width="{tw}">') if len([v for v in hist_vals if v is not None]) >= 2 else ''}
    <table cellspacing="0" width="100%"><tr><th>Date</th><th>Heart rate</th><th>HRV</th><th>Recovery</th><th>Push-ups</th>
      <th>Tempo</th><th>Body fat</th><th>Fit</th></tr>{hist_rows}</table>

    <hr><p class="muted">Report generated by {_e(PRODUCT_NAME)}, a hackathon prototype. The values are indicative and do not
      constitute medical advice. For clearance to practise sport, consult a sports medicine doctor.</p>
    </body></html>"""
    doc.setHtml(body)

    doc.print_(writer)
    return path
