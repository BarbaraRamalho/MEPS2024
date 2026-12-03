"""Step 7 (optional): build the slide deck from the exported tables, so every number matches the analysis.

Run from the project folder, after the notebook:   .venv/bin/python scripts/02_build_deck.py
Needs python-pptx (not in requirements.txt, to keep the dashboard install small):   .venv/bin/pip install python-pptx
Writes deck/MEPS_care_pathways.pptx: a cover, seven main slides (the live dashboard goes between slides 5 and 6), a closing slide and an appendix.
The closing image is the profile scatter; put your own picture at deck/closing_image.png to replace it.
Speaker notes (timing, what to say, uncertainty, likely questions) are in each slide's notes.
"""
import json
import re
from pathlib import Path

import pandas as pd
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
DECK = ROOT / "deck"
DECK.mkdir(exist_ok=True)


def rd(name):
    return pd.read_csv(sorted(OUT.glob(f"*/{name}.csv"))[0])


# ======================================================================================================
# Data (everything on the slides comes from here)
# ======================================================================================================
R, NC, HN, SR = ("Established routine users", "No contact, mostly low need", "High need, acute-heavy", "Social risk, higher ER use")
EQ = "All profiles (equity safeguard)"
sc = rd("spend_concentration").set_index("profile")
oc = rd("outcomes_by_profile")
q4 = rd("q4_sick_disengaged")
gate = rd("readiness_gate")
wf = rd("readiness_waterfall")
val = rd("cluster_validation").set_index("metric").value
pst = rd("cluster_profile_stability").set_index("profile")
ksel = rd("cluster_k_selection").set_index("k")
pb = rd("playbook").set_index("profile")
ua = rd("fairness_unmet_observed_vs_adjusted").set_index("group")
un = rd("fairness_unmet_need")
rep = rd("readiness_representation")
circ = rd("readiness_circularity").set_index(rd("readiness_circularity").columns[0])
imp = rd("cluster_imputation_check").set_index("profile")
zw = rd("sensitivity_zero_weight")
scal = rd("sensitivity_scaling")
hcs = rd("sensitivity_high_cost_threshold")
q4s = rd("sensitivity_q4_definition")
dd = rd("meps_data_dictionary")
man = pd.read_csv(OUT / "dashboard_manifest.csv")


def mv(profile, metric):
    return float(oc[(oc.profile == profile) & (oc.metric == metric)].estimate.iloc[0])


def q4v(group, measure, col="estimate"):
    return float(q4[(q4.group == group) & (q4.measure == measure)][col].iloc[0])


_nb = json.load(open(ROOT / "notebooks" / "meps_pathways.ipynb"))
_nb_text = "\n".join("".join(o.get("text", [])) for c in _nb["cells"] for o in c.get("outputs", []) if "text" in o)
ARI_ZW = re.search(r"re-including zero-weight adults \(ARI\): ([0-9.]+)", _nb_text).group(1)      # printed by the notebook (section 8a)

N_ALL = int(wf.people.iloc[0])
N_ADULTS = int(wf.people.iloc[1])
N_COHORT = int(wf.people.iloc[2])
N_CHILD = int(wf.dropped.iloc[1])
N_ZERO = int(wf.dropped.iloc[2])
MILL = float(wf.us_adults_millions_weighted.iloc[-1])
TOP10 = gate[gate.check.str.contains("Spending concentration")].result.iloc[0]
P90 = re.search(r"\$([\d,]+)", gate[gate.check.str.contains("Spending concentration")].note.iloc[0]).group(0)
SD_PCT, SD_M = q4v("Sick but disengaged", "pct_of_adults"), q4v("Sick but disengaged", "pct_of_adults", "us_adults_millions")
PRI_PCT, PRI_M = q4v("Priority (plus access barrier)", "pct_of_adults"), q4v("Priority (plus access barrier)", "pct_of_adults", "us_adults_millions")
SICK_PCT, SICK_M = q4v("High need (any contact)", "pct_of_adults"), q4v("High need (any contact)", "pct_of_adults", "us_adults_millions")
N_FEED = int((man.fed_to_dashboard == "YES").sum())
N_TABLES = len(man)
share = {p: float(sc.loc[p, "pct_of_adults"]) for p in sc.index}
cost_share = {p: float(sc.loc[p, "share_of_high_cost_adults_pct"]) for p in sc.index}
spend_share = {p: float(sc.loc[p, "share_of_total_spend_pct"]) for p in sc.index}
SPEND_HN, ER_HN, IP_HN, ER_R = mv(HN, "mean_spend_usd"), mv(HN, "pct_any_er"), mv(HN, "pct_any_inpatient"), mv(R, "pct_any_er")
SPEND_ALL = mv("All adults", "mean_spend_usd")
n_pass, n_flag, n_fail = [int((gate.status == s).sum()) for s in ("PASS", "FLAG", "FAIL")]
age_missing = rep[rep.dimension == "Age band"].pct_any_missing_code
unins = un[(un.dimension == "Insurance") & (un.group == "Uninsured")].iloc[0]
ins = rep[(rep.dimension == "Insurance") & (rep.group == "Uninsured")].iloc[0]
imp_gap = imp.loc[NC]

# ======================================================================================================
# Look
# ======================================================================================================
TEAL, LIGHT, DARK, TEXT = "32839f", "dbeff3", "1d4a5c", "1d3b47"
BRICK, AMBER, VIOLET, GREY, PALE, SLATE, CARD = "c4573f", "e3a63b", "7b68a6", "9aa9b0", "c9d5da", "4a5d68", "f4fafb"
PCOL = {R: TEAL, NC: VIOLET, HN: BRICK, SR: AMBER, EQ: DARK}
LABEL = {R: "A", NC: "B", HN: "C", SR: "Pilot", EQ: "Always"}
NAME = {R: "Watch the routine users", NC: "Reach the sick but disengaged", HN: "Care-manage the high-need group",
        SR: "Social-needs support", EQ: "Check equity every quarter"}
FONT = "Arial"
W, H = 13.333, 7.5


def rgb(h):
    return RGBColor.from_string(h.upper())


def tint(h, amount=0.82):
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "%02x%02x%02x" % tuple(round(v + (255 - v) * amount) for v in (r, g, b))


prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
LAYOUT = prs.slide_layouts[5]      # "Title Only": the slide title is a real title placeholder (shows in outline view)
slide_no = [0]


# ======================================================================================================
# Helpers
# ======================================================================================================
def style_run(run, size=None, bold=None, color=None, italic=None):
    run.font.name = FONT
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    run.font.color.rgb = rgb(color or TEXT)


def fill_para(para, spec, size, color, bold):
    """spec: str | dict(text|runs, size, bold, color, bullet, after, align, italic). runs = [(text, {size,bold,color,italic})]."""
    if isinstance(spec, str):
        spec = {"text": spec}
    sz, co, bo = spec.get("size", size), spec.get("color", color), spec.get("bold", bold)
    runs = spec.get("runs") or [(spec.get("text", ""), {})]
    for text, o in runs:
        r = para.add_run()
        r.text = text
        style_run(r, o.get("size", sz), o.get("bold", bo), o.get("color", co), o.get("italic", spec.get("italic")))
    if "after" in spec:
        para.space_after = Pt(spec["after"])
    if "before" in spec:
        para.space_before = Pt(spec["before"])
    if spec.get("align"):
        para.alignment = spec["align"]
    if spec.get("bullet"):
        ind = spec.get("indent", 0.17)
        pPr = para._p.get_or_add_pPr()
        pPr.set("marL", str(int(Inches(ind))))
        pPr.set("indent", str(-int(Inches(ind))))
        bu = etree.SubElement(pPr, qn("a:buChar"))
        bu.set("char", "•")


def add_text(slide, x, y, w, h, paras, size=13, color=TEXT, bold=False, anchor=MSO_ANCHOR.TOP, margin=0.04, name=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, spec in enumerate(paras if isinstance(paras, list) else [paras]):
        fill_para(tf.paragraphs[0] if i == 0 else tf.add_paragraph(), spec, size, color, bold)
    return tb


def add_box(slide, x, y, w, h, fill=CARD, line=None, shape=MSO_SHAPE.RECTANGLE, radius=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(0.75)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    for ref in s._element.iter(qn("a:effectRef")):
        ref.set("idx", "0")
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def box_text(shape, paras, size=12, color=TEXT, bold=False, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.LEFT, margin=0.1):
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    for i, spec in enumerate(paras if isinstance(paras, list) else [paras]):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        fill_para(para, spec, size, color, bold)


def badge(slide, x, y, label, colour, w=None, h=0.27):
    w = w or (0.34 if len(label) == 1 else 0.62)
    b = add_box(slide, x, y, w, h, fill=colour, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.5)
    box_text(b, [{"text": label, "bold": True, "color": "ffffff", "size": 11}], align=PP_ALIGN.CENTER, margin=0.02)
    return b


def new_slide(title, source="Source: MEPS 2024 Full-Year Consolidated file (AHRQ, file h256). Survey-weighted estimates.", notes=None, appendix=False):
    s = prs.slides.add_slide(LAYOUT)
    slide_no[0] += 1
    t = s.shapes.title
    t.left, t.top, t.width, t.height = Inches(0.5), Inches(0.3), Inches(12.3), Inches(0.95)
    tf = t.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.04)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.add_run()
    r.text = title
    style_run(r, 24 if appendix else 26, True, DARK)
    rule = add_box(s, 0.54, 1.27, 1.2, 0.045, fill=TEAL)
    rule.name = "Title rule"
    add_text(s, 0.5, 7.08, 11.0, 0.3, [{"text": source, "size": 9, "color": GREY}], name="Source")
    add_text(s, 12.0, 7.08, 0.8, 0.3, [{"text": ("A" if appendix else "") + str(slide_no[0]), "size": 9, "color": GREY, "align": PP_ALIGN.RIGHT}], name="Slide number")
    if notes:
        s.notes_slide.notes_text_frame.text = notes.strip()
    return s


def set_border(cell, bottom=PALE, width=0.75, top=None):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        for e in tcPr.findall(qn(tag)):
            tcPr.remove(e)
    els = []
    for tag, colour in (("a:lnL", None), ("a:lnR", None), ("a:lnT", top), ("a:lnB", bottom)):
        ln = etree.Element(qn(tag))
        if colour:
            ln.set("w", str(int(Pt(width))))
            sf = etree.SubElement(ln, qn("a:solidFill"))
            etree.SubElement(sf, qn("a:srgbClr")).set("val", colour.upper())
        else:
            ln.set("w", "0")
            etree.SubElement(ln, qn("a:noFill"))
        els.append(ln)
    for i, e in enumerate(els):
        tcPr.insert(i, e)          # borders must come before the fill in the cell properties


def add_table(slide, x, y, col_w, header, rows, size=11, head_size=None, first_col_fills=None, row_h=0.3, head_h=0.32, bold_first=False, valign=MSO_ANCHOR.MIDDLE):
    shape = slide.shapes.add_table(len(rows) + 1, len(header), Inches(x), Inches(y), Inches(sum(col_w)), Inches(head_h + row_h * len(rows)))
    tbl = shape.table
    tblPr = tbl._tbl.tblPr
    tblPr.set("firstRow", "0")
    tblPr.set("bandRow", "0")
    for j, w in enumerate(col_w):
        tbl.columns[j].width = Inches(w)
    tbl.rows[0].height = Inches(head_h)
    for i in range(1, len(rows) + 1):
        tbl.rows[i].height = Inches(row_h)
    for j, htxt in enumerate(header):
        c = tbl.cell(0, j)
        set_border(c, bottom=TEAL, width=1.25)
        c.fill.solid()
        c.fill.fore_color.rgb = rgb(LIGHT)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        c.margin_left = c.margin_right = Inches(0.07)
        c.margin_top = c.margin_bottom = Inches(0.03)
        tf = c.text_frame
        tf.word_wrap = True
        fill_para(tf.paragraphs[0], {"text": htxt}, head_size or size, DARK, True)
    for i, row in enumerate(rows, start=1):
        for j, content in enumerate(row):
            c = tbl.cell(i, j)
            set_border(c)
            c.fill.solid()
            c.fill.fore_color.rgb = rgb(first_col_fills[i - 1] if (j == 0 and first_col_fills) else "ffffff")
            c.vertical_anchor = valign
            c.margin_left = c.margin_right = Inches(0.07)
            c.margin_top = c.margin_bottom = Inches(0.03)
            tf = c.text_frame
            tf.word_wrap = True
            paras = content if isinstance(content, list) else [content]
            for k, spec in enumerate(paras):
                fill_para(tf.paragraphs[0] if k == 0 else tf.add_paragraph(), spec, size, TEXT, bold_first and j == 0)
    return shape


def style_chart(chart, size=11):
    chart.font.name = FONT
    chart.font.size = Pt(size)
    chart.font.color.rgb = rgb(TEXT)


def hbar_chart(slide, x, y, w, h, cats, series, colors, fmt="#,##0", vmax=None, legend=False, gap=60, overlap=None, size=11, label_size=12, horizontal=True):
    cd = CategoryChartData()
    cd.categories = cats
    for name, vals in series:
        cd.add_series(name, vals)
    kind = XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.COLUMN_CLUSTERED
    gf = slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    style_chart(ch, size)
    ch.has_title = False
    ch.has_legend = legend
    if legend:
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(size)
    plot = ch.plots[0]
    plot.gap_width = gap
    if overlap is not None:
        plot.overlap = overlap
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format = fmt
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(label_size)
    dl.font.bold = True
    dl.font.color.rgb = rgb(TEXT)
    va, ca = ch.value_axis, ch.category_axis
    va.visible = False
    va.has_major_gridlines = False
    va.minimum_scale = 0
    if vmax:
        va.maximum_scale = vmax
    ca.format.line.color.rgb = rgb(PALE)
    ca.tick_labels.font.size = Pt(size)
    ca.has_major_gridlines = False
    if horizontal:
        ca.reverse_order = True
    for si, s in enumerate(plot.series):
        s.format.fill.solid()
        base = colors[si] if isinstance(colors[si], str) else max(set(colors[si]), key=colors[si].count)
        s.format.fill.fore_color.rgb = rgb(base)
        if not isinstance(colors[si], str):
            for pi, c in enumerate(colors[si]):
                pt = s.points[pi]
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = rgb(c)
    return ch


def pill(slide, x, y, w, text, colour):
    b = add_box(slide, x, y, w, 0.3, fill=tint(colour, 0.85), line=colour, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.5)
    box_text(b, [{"text": text, "size": 11, "bold": True, "color": DARK}], align=PP_ALIGN.CENTER, margin=0.04)


def bullets(items, size=13, after=5):
    return [{"text": t, "bullet": True, "size": size, "after": after} if isinstance(t, str) else {**t, "bullet": True, "size": size, "after": after} for t in items]


# ======================================================================================================
def closing_image():
    custom = DECK / "closing_image.png"
    if custom.exists():
        return custom
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    c = rd("profiles_pca_coords").copy()
    r = np.random.RandomState(1)
    c["pc1"] += r.normal(0, 0.01, len(c))
    c["pc2"] += r.normal(0, 0.01, len(c))
    fig = plt.figure(figsize=(W / 2, H), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    for prof, col in ((R, TEAL), (NC, VIOLET), (HN, BRICK), (SR, AMBER)):
        m = c.profile == prof
        ax.scatter(c.pc1[m], c.pc2[m], s=9, c="#" + col, alpha=0.42, linewidths=0)
    ax.set_xlim(c.pc1.min() - 0.06, c.pc1.max() + 0.06)
    ax.set_ylim(c.pc2.min() - 0.08, c.pc2.max() + 0.08)
    out = DECK / "closing_scatter.png"
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out


# ======================================================================================================
# SLIDE 1: Cover
# ======================================================================================================
s = prs.slides.add_slide(LAYOUT)
slide_no[0] += 1
s.background.fill.solid()
s.background.fill.fore_color.rgb = rgb(DARK)
add_text(s, 0.8, 0.75, 11.5, 0.5, [{"text": "ASTRAZENECA  |  DATA HEALTH POPULATION SPECIALIST BUSINESS CASE", "size": 15, "bold": True, "color": LIGHT}], name="Context")
t = s.shapes.title
t.left, t.top, t.width, t.height = Inches(0.8), Inches(2.45), Inches(11.4), Inches(1.9)
t.text_frame.word_wrap = True
t.text_frame.vertical_anchor = MSO_ANCHOR.TOP
t.text_frame.margin_left = Inches(0.04)
tp = t.text_frame.paragraphs[0]
tp.alignment = PP_ALIGN.LEFT
tr = tp.add_run()
tr.text = "Translating population health data into actionable decisions"
style_run(tr, 40, True, "ffffff")
add_box(s, 0.84, 2.2, 1.4, 0.06, fill=TEAL)
add_text(s, 0.8, 4.55, 11.0, 0.5, [{"text": "Care-pathway profiles for US adults, MEPS 2024", "size": 20, "color": LIGHT}], name="Subtitle")
add_text(s, 0.8, 6.15, 8.0, 0.6, [{"text": "Bárbara Ramalho", "size": 26, "bold": True, "color": "ffffff"}], name="Presenter")
s.notes_slide.notes_text_frame.text = f"""
TIMING: 20 minutes in total: about 13 minutes of slides, 6 to 7 minutes in the live dashboard, then 10 minutes of questions.
OPEN WITH ONE SENTENCE on the question: how do we turn population health data into decisions a mixed team can act on? Say that you will show one analysis (care-pathway profiles, exercise A1) and one proposal (trajectories, exercise B1).
ORDER: summary, data readiness, how it was built, how far to trust it, then the live dashboard, then the playbook, the next step (B1) and the fairness result.""".strip()

# ======================================================================================================
# SLIDE 1: Executive summary
# ======================================================================================================
s = new_slide(
    "Four patient profiles point to three decisions",
    notes=f"""
TIMING: 2 minutes.
SAY: "I used 2024 national survey data on {N_COHORT:,} adults, who represent {MILL:.0f} million Americans. Health spending is concentrated: the top 10% of adults, above {P90} a year, hold {TOP10} of it. The usual plan is to go after the sickest group. That misses most of the costliest adults, and it ignores {SD_M:.1f} million sick adults who had no care at all. I found four patient profiles. They lead to three decisions, which I call A, B and C, plus a pilot and a quarterly equity check. I will show the evidence, then how far to trust it."
NAME THE DECISIONS with the same words and colours as the dashboard cards: A watch the routine users (teal), B reach the sick but disengaged (violet), C care-manage the high-need group (red).
UNCERTAINTY: "This is one year of data, so it shows patterns, not predictions or causes."
WATCH OUT: two different 63%s exist. The top 10% of spenders hold {TOP10} of spending. Routine users hold {cost_share[R]:.0f}% of the costliest adults. Say which one you mean.
IF ASKED "what is sick?": 2+ chronic conditions, a functional limitation, or fair/poor physical health. It covers {SICK_PCT:.0f}% of adults, so it is a broad definition. The narrow priority group (also uninsured or delayed care for cost) is {PRI_PCT:.1f}% ({PRI_M:.1f} million).""")

# context banner
ban = add_box(s, 0.5, 1.5, 12.33, 0.78, fill=LIGHT)
box_text(ban, [{"runs": [("US health spending is concentrated. ", {"bold": True}),
                         (f"The top 10% of adults (above {P90} a year) hold {TOP10} of it. Targeting the sickest group misses most of them, and leaves {SD_M:.1f} million sick adults with no care at all.", {})],
                "size": 15}], color=DARK)
# framing (left)
fr = [("Exercises", "A1 hands-on (care-pathway profiles) with B1 conceptual (trajectories)"),
      ("Data", f"MEPS 2024 (AHRQ, public): {N_COHORT:,} adults, representing {MILL:.0f} million US adults"),
      ("Tools", "Python for the analysis and validation, Streamlit for the dashboard"),
      ("Time horizon", "Calendar year 2024. One year, so patterns and not predictions"),
      ("Constraints", "Cross-sectional, survey data, no causal claims; some groups are small"),
      ("Success metrics", "Costliest adults reached, sick adults with a visit within 12 months, profile stability")]
y0 = 2.55
for lab, txt in fr:
    add_text(s, 0.5, y0, 1.55, 0.6, [{"text": lab, "bold": True, "size": 12, "color": TEAL}])
    add_text(s, 2.05, y0, 3.55, 0.64, [{"text": txt, "size": 12}])
    y0 += 0.7
# decision cards (right)
cards = [(R, f"{cost_share[R]:.0f}% of the costliest adults are routine users", f"Targeting only the high-need profile would reach {cost_share[HN]:.0f}%. Build an early-warning list."),
         (NC, f"{SD_M:.1f} million sick adults had no care in 2024", "Reach out to them, uninsured adults first. Success is a visit, not savings."),
         (HN, f"{share[HN]:.1f}% of adults hold {spend_share[HN]:.0f}% of all spending", "Assign care managers: hospital follow-up, medicine review, mental health screening.")]
cy = 2.55
for prof, big, small in cards:
    add_box(s, 6.0, cy, 6.83, 1.22, fill=CARD)
    add_box(s, 6.0, cy, 0.09, 1.22, fill=PCOL[prof])
    badge(s, 6.25, cy + 0.14, LABEL[prof], PCOL[prof])
    add_text(s, 6.68, cy + 0.1, 6.0, 0.34, [{"text": NAME[prof], "bold": True, "size": 13, "color": DARK}])
    add_text(s, 6.25, cy + 0.46, 6.5, 0.36, [{"text": big, "bold": True, "size": 16, "color": TEXT}])
    add_text(s, 6.25, cy + 0.82, 6.5, 0.36, [{"text": small, "size": 12}])
    cy += 1.36
add_text(s, 6.0, 6.62, 6.83, 0.4, [{"runs": [("Also: ", {"bold": True}), ("a social-needs pilot (the least stable profile, so a test) and a quarterly equity check.", {})], "size": 12, "color": SLATE}])

# ======================================================================================================
# SLIDE 2: Data readiness validation
# ======================================================================================================
grp_map = {"Structure": "Structure and design", "Design": "Structure and design", "Denominator": "Denominator and validity", "Validity": "Denominator and validity",
           "Missingness": "Missingness", "Outcome": "Outcomes", "Leakage": "Leakage", "Bias": "Bias"}
gate["grp"] = gate.area.map(grp_map)
examples = {"Structure and design": "No duplicate IDs; 39 of 39 columns; 19,140 rows match the AHRQ file; weights sum to a plausible 340M",
            "Denominator and validity": "Cohort of 15,126 (minimum 10,000); age 18 to 85; no negative counts or costs",
            "Missingness": f"Worst column {gate[gate.check.str.startswith('Highest share')].result.iloc[0].split()[-1]} missing; none above 5%",
            "Outcomes": f"{int(gate[gate.check.str.startswith('Rarest')].result.iloc[0].replace(',', '')):,} hospital stays (minimum 500)",
            "Leakage": "No outcome used as an input; but 3 of 6 visit counts track cost",
            "Bias": "Uninsured adults have thin data; missing answers differ by age"}
rows_chk = []
for g_ in ["Structure and design", "Denominator and validity", "Missingness", "Outcomes", "Leakage", "Bias"]:
    sub = gate[gate.grp == g_]
    npass, nflag = int((sub.status == "PASS").sum()), int((sub.status == "FLAG").sum())
    res = f"{npass} pass" + (f", {nflag} flag" if nflag else "")
    rows_chk.append([{"text": g_, "bold": True}, {"text": res, "color": BRICK if nflag else TEXT, "bold": bool(nflag)}, examples[g_]])
s = new_slide(
    "Data readiness: go, with three conditions",
    source="Lineage: AHRQ MEPS file h256 (public, de-identified), 2 scripts, fixed seed, pinned versions, manifest of dashboard tables. Thresholds are the analyst's rules of thumb.",
    notes=f"""
TIMING: 2 minutes. This is the required, distinct data readiness step, so give it clear air.
SAY: "Before modelling I tested whether the data could answer the question. I ran {len(gate)} scripted checks: {n_pass} passed and {n_flag} were flagged. The cohort went from {N_ALL:,} people to {N_COHORT:,} adults. I removed {N_CHILD:,} children, because the chronic-condition questions are asked of adults, and {N_ZERO} adults with a survey weight of zero, who cannot represent the population. Verdict: go, with three conditions."
TELL ONE FLAG AS A STORY (leakage): "Office visits correlate {circ.loc['OBTOTV24'].iloc[0]:.2f} with spending, prescriptions {circ.loc['RXTOT24'].iloc[0]:.2f}, outpatient visits {circ.loc['OPTOTV24'].iloc[0]:.2f}. If I had grouped patients by how many visits they had and then said the groups differ in cost, that would prove nothing. So I grouped by the mix of care, acute versus routine."
THE OTHER TWO: uninsured adults have {int(ins.ip_events)} hospital events in the sample, so their intervals are wide and I say so. Missing answers differ by age band ({age_missing.min():.1f}% to {age_missing.max():.1f}%, a gap of {age_missing.max() - age_missing.min():.1f} points), so I re-fit the profiles on complete cases only (agreement {val['agreement_complete_cases_ari']:.2f}) and report it as a limitation.
LINEAGE AND GOVERNANCE: public, de-identified AHRQ file; two scripts; fixed random seed 42; package versions in requirements.txt; every dashboard table listed in a manifest. The thresholds are my own rules of thumb, not industry standards: say so.
IF ASKED: "Why exclude zero-weight adults?" They look different (younger, 21% uninsured) and re-including them changes nothing (agreement {ARI_ZW}).
FULL LIST: appendix A2.""")

# left: cohort funnel
add_text(s, 0.5, 1.45, 4.0, 0.35, [{"text": "Who is in the analysis", "bold": True, "size": 14, "color": DARK}])
hbar_chart(s, 0.4, 1.75, 4.2, 1.75, ["All people in the file", "Adults (18+)", "Analysis cohort"], [("People", [N_ALL, N_ADULTS, N_COHORT])],
           [[PALE, GREY, TEAL]], vmax=N_ALL * 1.3, size=10.5, label_size=11.5, gap=40)
add_text(s, 0.5, 3.52, 4.1, 1.3, bullets([
    f"{N_CHILD:,} children removed: chronic-condition questions are asked of adults",
    f"{N_ZERO} adults with survey weight 0 removed: they cannot represent the population",
    f"The cohort represents {MILL:.1f} million US adults"], size=11, after=3))
dfn = add_box(s, 0.5, 4.85, 4.1, 1.25, fill=CARD)
box_text(dfn, [{"text": "Definitions used throughout", "bold": True, "size": 11, "color": DARK, "after": 2},
               {"runs": [("Sick: ", {"bold": True}), ("2+ chronic conditions, a limitation, or fair/poor physical health", {})], "size": 10.5, "after": 1},
               {"runs": [("No care: ", {"bold": True}), ("no office, outpatient, ER or hospital visit in 2024", {})], "size": 10.5, "after": 1},
               {"runs": [("Costliest: ", {"bold": True}), (f"top 10% of adults by spending (above {P90})", {})], "size": 10.5}],
         anchor=MSO_ANCHOR.TOP, margin=0.12)
# middle: checks table
add_text(s, 4.9, 1.45, 4.4, 0.35, [{"text": f"{len(gate)} scripted checks: {n_pass} pass, {n_flag} flagged, {n_fail} fail", "bold": True, "size": 14, "color": DARK}])
add_table(s, 4.9, 1.85, [1.45, 0.85, 2.1], ["Group", "Result", "Example"], rows_chk, size=10, row_h=0.64, head_h=0.3, valign=MSO_ANCHOR.MIDDLE)
# right: the three flags
add_text(s, 9.55, 1.45, 3.3, 0.35, [{"text": "The three flags", "bold": True, "size": 14, "color": DARK}])
flags = [("Visit counts and cost move together",
          f"People with more office visits cost more almost automatically (correlation {circ.loc['OBTOTV24'].iloc[0]:.2f}; 1 is a perfect match). Grouping patients by visit counts would make 'high-visit groups cost more' a circular finding.",
          "Grouped patients by the type of care (emergency or routine), not the number of visits."),
         ("Few hospital stays among the uninsured",
          f"Only {int(ins.ip_events)} hospital stays among {int(ins.people):,} uninsured adults: too few for precise results.",
          "Show wide ranges for them, and say so."),
         ("Missing answers differ by age group",
          f"Between {age_missing.min():.1f}% and {age_missing.max():.1f}% of answers are missing, depending on age group. Filling them in could affect some ages more than others.",
          f"Re-ran the profiles using only people with complete answers. They match moderately well ({val['agreement_complete_cases_ari']:.2f} out of 1).")]
fy = 1.85
for title, what, fix in flags:
    add_box(s, 9.55, fy, 3.28, 1.36, fill=CARD)
    add_box(s, 9.55, fy, 0.07, 1.36, fill=AMBER)
    add_text(s, 9.7, fy + 0.03, 3.1, 0.3, [{"text": title, "bold": True, "size": 11, "color": DARK}])
    add_text(s, 9.7, fy + 0.33, 3.1, 1.02, [{"runs": [("Problem: ", {"bold": True, "color": SLATE}), (what, {})], "size": 9.5, "after": 2},
                                            {"runs": [("What I did: ", {"bold": True, "color": SLATE}), (fix, {})], "size": 9.5}])
    fy += 1.44
# bottom: verdict
vd = add_box(s, 0.5, 6.25, 12.33, 0.72, fill=DARK)
box_text(vd, [{"runs": [("GO, with conditions.  ", {"bold": True, "size": 16}),
                        ("The profiles describe 2024 and do not predict. Small groups carry wide intervals. 'No contact' is a proxy for unmet need.", {"size": 12})], "color": "ffffff"}],
         anchor=MSO_ANCHOR.MIDDLE, margin=0.2)

# ======================================================================================================
# SLIDE 3: Data, features and the BI model
# ======================================================================================================
s = new_slide(
    "From 1,615 columns to nine inputs, and on to the dashboard",
    source="Source: MEPS 2024 (AHRQ h256); scripts/00_prepare_meps.py, notebooks/meps_pathways.py, outputs/dashboard_manifest.csv.",
    notes=f"""
TIMING: 2 minutes. This is the plumbing slide. Keep it brief, the audience cares about it only enough to trust it.
SAY: "The file has 1,615 columns. I kept 39 that the questions needed and wrote a plain-English dictionary for them. The notebook runs the readiness gate, builds the features, finds the profiles, links them to cost and ER use, runs the fairness checks and writes the playbook. It exports {N_TABLES} tables, and {N_FEED} of them feed the dashboard. A manifest says which. The dashboard does no analysis. It reads those tables, so every number on it can be traced to the notebook."
THE FEATURE CHOICES AND THE TRAP EACH AVOIDS: need is four separate inputs (a single score would hide patterns); the care mix replaces visit counts (cost circularity); race, sex, age, insurance and poverty stay out (so the fairness finding is not built in); each domain gets one third of the influence (otherwise the seven yes/no flags take over).
QUALITY SAFEGUARDS: negative codes become missing, then are filled with the most common answer (all columns are under 5% missing); a flag marks who was filled in; estimates use survey weights and design-based intervals; unweighted spend would be 13% too high.
UNCERTAINTY: food stamps and education relate to poverty, so the fairness audit is not perfectly independent of the inputs. Some inputs come from the first survey round and others from the last.
BI MODEL: tables and measures. Focus: the focus selector on the dashboard fades the other profiles; the decision cards and charts read the same tables, so they cannot disagree.""")
steps = [("MEPS 2024 file", f"{N_ALL:,} people, 1,615 columns (AHRQ h256, public)"),
         ("Extract and dictionary", "39 columns, with a plain-English dictionary (00_prepare_meps.py)"),
         ("Notebook", "Gate, features, profiles, outcomes, fairness, playbook (meps_pathways.py)"),
         (f"{N_TABLES} CSV tables", "9 stage folders in outputs/, listed in a manifest"),
         ("Dashboard", f"Reads {N_FEED} tables; no analysis in the code")]
bx, bw, gap_ = 0.5, 2.2, 0.3325
for i, (t1, t2) in enumerate(steps):
    b = add_box(s, bx, 1.55, bw, 1.15, fill=DARK if i == 4 else LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
    box_text(b, [{"text": t1, "bold": True, "size": 12.5, "color": "ffffff" if i == 4 else DARK, "after": 2}, {"text": t2, "size": 10.5, "color": "ffffff" if i == 4 else TEXT}], margin=0.1)
    if i < 4:
        a = add_box(s, bx + bw + 0.04, 1.97, gap_ - 0.08, 0.3, fill=TEAL, shape=MSO_SHAPE.RIGHT_ARROW)
    bx += bw + gap_
add_text(s, 0.5, 2.95, 7.4, 0.32, [{"text": "Nine clustering inputs, in three groups with one third of the influence each", "bold": True, "size": 13, "color": DARK}])
feat_rows = [[{"text": "Need (4)", "bold": True}, "Count of chronic conditions (10 asked); count of functional limitations (5); fair/poor physical health; fair/poor mental health"],
             [{"text": "Social risk (3)", "bold": True}, "Delayed care because of cost; food stamps; under 12 years of education"],
             [{"text": "Care mix (2)", "bold": True}, "Acute share of contacts (ER and hospital over all visits); no contact all year. Mix, not volume, so cost is not circular"],
             [{"text": "Kept out", "bold": True, "color": BRICK}, "Race, sex, age, insurance, poverty: audit-only, so the fairness check is not built in"]]
add_table(s, 0.5, 3.3, [1.35, 6.05], ["Group", "Inputs"], feat_rows, size=10.5, row_h=0.56, head_h=0.3, first_col_fills=[tint(TEAL), tint(VIOLET), tint(AMBER), tint(BRICK)])
add_text(s, 8.2, 2.95, 4.6, 0.32, [{"text": "Quality safeguards", "bold": True, "size": 13, "color": DARK}])
add_text(s, 8.2, 3.3, 4.65, 2.6, bullets([
    {"runs": [("Missing answers: ", {"bold": True}), ("'refused' and 'don't know' are filled in with the most common answer. No column is more than 5% affected, and we mark who was filled in", {})]},
    {"runs": [("Fair weighting: ", {"bold": True}), ("every input is put on the same 0-to-1 scale and each group counts equally, so a rare yes/no answer cannot dominate", {})]},
    {"runs": [("Survey weights: ", {"bold": True}), ("each person counts for the number of Americans they represent. Without this, average spending looks 13% too high", {})]},
    {"runs": [("Honest names: ", {"bold": True}), ("profiles are named by a rule on the data, and the run stops with an error if the data no longer fits the name", {})]},
    {"runs": [("Repeatable: ", {"bold": True}), ("random starting point and software versions are fixed, so anyone gets the same results", {})]}], size=10.5, after=3))
bi = add_box(s, 0.5, 6.0, 12.33, 0.95, fill=CARD)
add_box(s, 0.5, 6.0, 0.07, 0.95, fill=TEAL)
box_text(bi, [{"runs": [("How the dashboard connects to Python. ", {"bold": True, "color": DARK}),
                        (f"Every number is computed in the notebook and exported. The dashboard reads {N_FEED} of the {N_TABLES} tables, formats them and fades the other profiles when you pick a focus. The decision cards and charts read the same tables, so they cannot disagree, and the manifest says which table feeds which element.", {})],
               "size": 11.5}], margin=0.22)

# ======================================================================================================
# SLIDE 4: Method and validation
# ======================================================================================================
pcols = [PCOL[R], PCOL[NC], PCOL[HN], PCOL[SR]]
s = new_slide(
    "Three profiles are solid and one is tentative",
    source="Source: notebooks/meps_pathways.py (section 4); 50 resamples; overlap = share of a profile's members who stay together when the people are resampled.",
    notes=f"""
TIMING: 2 minutes. Lead with the message: three of the four profiles are reliable, one is tentative.
SAY: "I grouped adults with k-means on nine inputs: need, social risk and the mix of care. I checked it three ways. First, stability: I re-ran the clustering on 50 random resamples and asked how much of each profile stays together. The No-contact profile scores {pst.loc[NC].mean_overlap_jaccard:.2f}, routine users {pst.loc[R].mean_overlap_jaccard:.2f}, high need {pst.loc[HN].mean_overlap_jaccard:.2f}, and social risk {pst.loc[SR].mean_overlap_jaccard:.2f}. Second, a different method: Ward clustering agrees at {val['agreement_with_ward_ari']:.2f}, which is moderate, so the boundaries depend on the method. Third, weighting and missing values: the survey-weighted re-run agrees at {val['agreement_with_weighted_kmeans_ari']:.2f}, the complete-cases re-fit at {val['agreement_complete_cases_ari']:.2f}."
THE JUDGMENT, STATED OPENLY: "Choosing four profiles is a judgment. With three profiles everything is very stable ({ksel.loc[3].stability_mean:.2f}), with four it drops to {ksel.loc[4].stability_mean:.2f} and only {ksel.loc[4].share_resamples_ari_ge_0_9 * 100:.0f}% of resamples reproduce it closely. I kept the fourth because the brief asks about social risk, so I treat it as a pilot and I treat its higher ER use as an association."
MISSING VALUES AND CONFOUNDERS: people with filled-in values are over-represented in the No-contact profile ({imp_gap.pct_of_people_with_imputation:.0f}% against {imp_gap.pct_of_people_with_no_imputation:.0f}%). The fairness variables stay out of the clustering, and the no-contact gap is adjusted for age, insurance, income, sex and race in one model (slide 8).
CALIBRATION: "These are descriptive profiles, not predictions, so calibration does not apply. It becomes the main test in the B1 exercise."
IF ASKED "why not latent class analysis?": harder to explain to this audience and not in standard Python tools. See appendix A4.
SENSITIVITY TESTS: appendix A3.""")
add_text(s, 0.5, 1.45, 5.7, 0.32, [{"text": "How the profiles were built and checked", "bold": True, "size": 14, "color": DARK}])
meth = [("Method", "k-means on nine inputs, min-max scaled, each group given one third of the influence. Ward clustering as the cross-check"),
        ("Missing values", "Filled with the most common answer (under 5% missing per column); a flag marks who was filled in; re-fit on complete cases as a check"),
        ("Confounders", "Fairness variables kept out of the clustering. The no-contact gap is adjusted for age, insurance, income, sex and race (slide 8)"),
        ("Interpretability", "Profiles are named by a rule on the data, not by cluster number, and each links to one decision"),
        ("Calibration", "Not applicable: these are descriptive profiles, not predictions. It becomes the main test in B1")]
my = 1.85
for lab, txt in meth:
    add_text(s, 0.5, my, 1.35, 0.8, [{"text": lab, "bold": True, "size": 11.5, "color": TEAL}])
    add_text(s, 1.85, my, 4.4, 0.85, [{"text": txt, "size": 11.5}])
    my += 0.86
add_text(s, 6.6, 1.45, 6.2, 0.32, [{"text": "How stable is each profile? (overlap across 50 resamples)", "bold": True, "size": 14, "color": DARK}])
hbar_chart(s, 6.5, 1.78, 6.3, 2.25, ["Routine users", "No contact", "High need", "Social risk"],
           [("Overlap", [float(pst.loc[p].mean_overlap_jaccard) for p in (R, NC, HN, SR)])], [pcols], fmt="0.00", vmax=1.18, size=11.5, label_size=13, gap=40)
add_text(s, 6.6, 4.02, 6.2, 0.3, [{"text": "0.85 or more: highly stable. 0.60 to 0.75: only a loose pattern.", "size": 10.5, "color": SLATE}])
metrics = [["Separation (silhouette)", f"{val['silhouette']:.2f}", "Profiles separate fairly well"],
           ["Stability, k = 3 against k = 4", f"{ksel.loc[3].stability_mean:.2f} against {ksel.loc[4].stability_mean:.2f}", "Four profiles is a judgment call"],
           ["Agreement with Ward clustering", f"{val['agreement_with_ward_ari']:.2f}", "Moderate: boundaries depend on the method"],
           ["Agreement, survey-weighted re-run", f"{val['agreement_with_weighted_kmeans_ari']:.2f}", "Weighting barely matters"],
           ["Agreement, complete cases only", f"{val['agreement_complete_cases_ari']:.2f}", "Moderate: filled-in values matter somewhat"]]
add_table(s, 6.6, 4.4, [2.45, 1.35, 2.4], ["Check", "Result", "Reading"], metrics, size=10.5, row_h=0.37, head_h=0.3)

# ======================================================================================================
# SLIDE 5: Decision playbook
# ======================================================================================================
s = new_slide(
    "The playbook: who acts, what changes, when, and how we track it",
    source="Source: outputs/07_playbook/playbook.csv. Actions are proposals to test; targets are left to the clinical and operations owners.",
    notes=f"""
TIMING: 2 minutes. The live dashboard goes between slide 5 and this slide (6 to 7 minutes). After the demo, this slide gives the operating plan the dashboard cards only summarise.
SAY: "Each decision has an owner, a timing, a number we track and a way to test it. These are proposals, because MEPS shows who and how many, not what works. I leave the targets to the clinical and operations owners."
READ DOWN A, B, C: A is an early-warning list for routine users, tracked by the share of the costliest adults reached, starting from {cost_share[HN]:.0f}% with profile-only targeting. B is outreach to sick adults with no care, tracked by a visit within 12 months. C is care management, tracked by ER visits and hospital stays.
THE TEST DESIGNS MATTER: B is randomised outreach against usual care. C needs a waitlist control, because people chosen for being high-cost tend to cost less the next year anyway (regression to the mean). A and the pilot use a staggered rollout.
UNCERTAINTY: the pilot rests on the least stable profile, so it is a test. 'No contact' is a proxy for unmet need, not a measure of it.""")
cols_ = [1.85, 3.2, 2.25, 1.95, 1.85, 1.23]
head_ = ["Decision", "What changes", "Who acts", "When", "How we track it", "How we test it"]
shortest = {R: "Staggered rollout of the watch list", NC: "Randomise outreach against usual care", HN: "Waitlist-control pilot", SR: "Stepped rollout by clinic or region", EQ: "Monitoring, re-run quarterly"}
rows_pb, fills = [], []
for p_ in (R, NC, HN, SR, EQ):
    r_ = pb.loc[p_]
    rows_pb.append([[{"runs": [(f"{LABEL[p_]}  ", {"bold": True, "color": PCOL[p_]}), (NAME[p_], {"bold": True})]}], r_.headline, r_.who_acts, r_.when, r_.kpi, shortest[p_]])
    fills.append(tint(PCOL[p_], 0.88))
add_table(s, 0.5, 1.5, cols_, head_, rows_pb, size=10.5, row_h=0.98, head_h=0.32, first_col_fills=fills, valign=MSO_ANCHOR.MIDDLE)

# ======================================================================================================
# SLIDE 6: Conceptual exercise B1
# ======================================================================================================
s = new_slide(
    "Next step: find who becomes costly in the routine group",
    source="Conceptual exercise: a proposal. No data were sourced and no results are shown. Obermeyer et al., Science 2019, on cost as a prediction target.",
    notes=f"""
TIMING: 2 minutes. This answers the gap that the hands-on part leaves open.
SAY: "The profiles describe 2024. They cannot say who will become costly next year. That is the problem in decision A: routine users hold {cost_share[R]:.0f}% of the costliest adults, but only about 1 in {round(100 / mv(R, 'pct_high_cost'))} of them is costly, and a program aimed at the high-need profile reaches {cost_share[HN]:.0f}%. So I would model trajectories."
THE TIMELINE: "Features come only from the observation window, the outcome only from after the prediction date, and I validate on a later period. That avoids leakage."
TRADE-OFFS: interpretability against accuracy; false alerts against missed cases; and the alert threshold should match the care team's capacity, not a statistical default. Cost as the target can under-serve groups with less access, which is why I check fairness by insurance, race and income.
DECISION LINK: it feeds the early-warning list in decision A. A capacity view: if the care team can handle N people a month, who do we alert, and how many costly cases do we reach against how many false alerts?
UNCERTAINTY: regression to the mean. People chosen for being high-cost tend to cost less the next year, so a control group (a staggered rollout) is essential. Accuracy alone does not show benefit.
BE CLEAR: this is a proposal. I did not build it and I show no results.""")
pill(s, 10.5, 1.38, 2.33, "Conceptual exercise B1", TEAL)
tl = [("Observation window", "Past 12 to 24 months: visits, diagnoses, fills, spending, coverage", LIGHT),
      ("Prediction date", "The day a risk score is made. Nothing after it is used", AMBER),
      ("Outcome window", "Next 12 months: a high-cost year, or an ER or hospital event", LIGHT)]
tx = 0.5
for i, (t1, t2, col) in enumerate(tl):
    b = add_box(s, tx, 1.85, 3.6 if i != 1 else 3.0, 0.95, fill=tint(col, 0.55) if col == AMBER else col, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
    box_text(b, [{"text": t1, "bold": True, "size": 12.5, "color": DARK, "after": 2}, {"text": t2, "size": 10.5}], margin=0.12)
    tx += (3.6 if i != 1 else 3.0)
    if i < 2:
        add_box(s, tx + 0.04, 2.17, 0.64, 0.3, fill=TEAL, shape=MSO_SHAPE.RIGHT_ARROW)
        tx += 0.72
colsB = [("Data needs", ["Two or more years per person, from claims or health records (the MEPS two-year panel could prototype it)",
                         "Monthly visits, fills, spending, diagnoses and coverage dates",
                         "Social-risk flags"]),
         ("Approach", ["Trajectory features: slopes, volatility and change-points (a first ER visit, a new condition, a gap in fills)",
                       "Today's profile as a feature",
                       "Regularised logistic model first; gradient boosting to compare; explain with feature importance",
                       "Fixed time windows for irregular reporting"]),
         ("Trade-offs", ["Interpretability against accuracy",
                         "False alerts against missed cases",
                         "The alert threshold follows the care team's capacity",
                         "Cost as the target can under-serve groups with less access"]),
         ("Validation", ["Train on earlier years, test on a later one",
                         "Precision among the top 5 to 10% flagged",
                         "Calibration plot and Brier score, overall and by group",
                         "Fairness by insurance, race and income; drift checks after launch"]),
         ("Decision link", ["Feeds the early-warning list in decision A",
                            f"Track the share of the costliest adults reached, from {cost_share[HN]:.0f}% with profile-only targeting",
                            "Capacity view: who we alert, and the false-alert burden",
                            "A staggered rollout gives the control group"])]
cx, cw = 0.5, 2.35
for t_, items in colsB:
    hd = add_box(s, cx, 3.05, cw, 0.4, fill=TEAL)
    box_text(hd, [{"text": t_, "bold": True, "size": 12.5, "color": "ffffff"}], margin=0.1)
    body = add_box(s, cx, 3.45, cw, 3.1, fill=CARD)
    add_text(s, cx + 0.05, 3.55, cw - 0.1, 3.3, bullets(items, size=11.8, after=7))
    cx += cw + 0.145

# ======================================================================================================
# SLIDE 7: Risks, fairness, next steps
# ======================================================================================================
def pct_row(g_):
    r_ = ua.loc[g_]
    return float(r_.observed_pct), float(r_.adjusted_pct)


gro = ["Uninsured", "Hispanic", "Black non-Hispanic", "18-39"]
lab_ = ["Uninsured", "Hispanic", "Black non-Hispanic", "Ages 18 to 39"]
overall = float(ua.overall_pct.iloc[0])
OR_B = 2.2
fair_notes = f"""
TIMING: 1 to 2 minutes. The full equity analysis is not on the dashboard, so it goes here.
SAY: "Among sick adults, {unins.pct_no_contact:.0f}% of the uninsured had no care contact in 2024, against {unins.rest_of_high_need_pct:.0f}% of other sick adults. That is a gap of {unins.difference_pp:.0f} points, with a 99% interval of {unins.ci_low:.0f} to {unins.ci_high:.0f}. After adjusting for age, income, sex and race it falls to {pct_row('Uninsured')[1]:.0f}%, still far above the {overall:.0f}% average. For Hispanic adults it falls from {pct_row('Hispanic')[0]:.0f}% to {pct_row('Hispanic')[1]:.0f}%. For Black adults it stays at {pct_row('Black non-Hispanic')[0]:.0f}%, so it is not just insurance and income."
PILOTS: B is randomised outreach against usual care, with a visit within 90 days as the primary outcome. As an illustration, about 290 people per arm would detect a rise from 20% to 30% at 80% power; replace the 20% with the real baseline. C is a waitlist control. A and the social-needs pilot use a staggered rollout.
GOVERNANCE: re-run the fairness checks every quarter. An analytics owner for the code, a clinical owner who signs off the profile names and actions, and a compliance reviewer for the fairness flags. Each release gets a version and a changed-since-last-time note.
LIMITS TO STATE FIRST: 'no contact' is a proxy for unmet need, since some people with an old diagnosis may be stable. Asian and Other groups are too small to judge. The other comparisons are unadjusted. This describes associations, not causes.
IF ASKED "multiple comparisons?": I used 99% intervals and a 5-point minimum gap. Treat flags as 'look closer'."""
FAIR_SRC = "Source: outputs/06_fairness (99% survey-based intervals). Adjusted for age, insurance, income, sex and race; omits language, immigration status, region and severity."


def fairness_slide(title, appendix=False):
    s = new_slide(title, source=FAIR_SRC, notes=None if appendix else fair_notes, appendix=appendix)
    add_text(s, 0.5, 1.45, 6.2, 0.32, [{"text": "Sick adults with no care contact in 2024 (%)", "bold": True, "size": 14, "color": DARK}])
    cats = ["All sick adults"] + lab_
    obs = [overall] + [pct_row(g_)[0] for g_ in gro]
    adj = [None] + [pct_row(g_)[1] for g_ in gro]
    hbar_chart(s, 0.4, 1.8, 6.4, 4.3, cats, [("Observed", obs), ("Adjusted for other factors", adj)],
               [[GREY, VIOLET, VIOLET, VIOLET, VIOLET], [GREY, "b8aed0", "b8aed0", "b8aed0", "b8aed0"]], fmt='0"%"', vmax=56, legend=True, gap=50, overlap=-5, size=11.5, label_size=12)
    add_text(s, 0.5, 6.15, 6.3, 0.85, [{"runs": [("The gap persists after adjusting. ", {"bold": True, "color": DARK}),
                                                  (f"Uninsured: {unins.pct_no_contact:.0f}% against {unins.rest_of_high_need_pct:.0f}% of other sick adults, a gap of {unins.difference_pp:.0f} points (99% interval {unins.ci_low:.0f} to {unins.ci_high:.0f}); "
                                                   f"{pct_row('Uninsured')[1]:.0f}% after adjusting for age, income, sex and race, still far above the {overall:.0f}% average. Asian and Other groups are too small to judge.", {})], "size": 11, "color": SLATE}])
    blocks = [("Pilots to test first", [f"B: randomise outreach against usual care; a visit within 90 days is the outcome (illustration: about 290 per arm to detect 20% to 30%, 80% power)",
                                        "C: waitlist control, because high-cost people tend to cost less next year anyway",
                                        "A and the social-needs pilot: staggered rollout"]),
              ("Monitoring and governance", ["Re-run the fairness checks every quarter",
                                             "Owners: analytics for the code, clinical for names and actions, compliance for fairness flags",
                                             "Each release versioned, with the decision log and a changed-since-last-time note"]),
              ("Risks and assumptions", ["'No contact' is a proxy for unmet need, not a measure of it",
                                         "Associations, not causes; one year of data",
                                         "The adjusted model omits language, immigration status, region and severity",
                                         "Four profiles is a judgment, and social risk is tentative"])]
    by = 1.45
    for t_, items in blocks:
        hgt = 1.62 if t_ != "Risks and assumptions" else 1.75
        add_box(s, 7.1, by, 5.73, hgt, fill=CARD)
        add_box(s, 7.1, by, 0.07, hgt, fill=TEAL)
        add_text(s, 7.28, by + 0.04, 5.4, 0.3, [{"text": t_, "bold": True, "size": 12.5, "color": DARK}])
        add_text(s, 7.28, by + 0.36, 5.5, hgt - 0.38, bullets(items, size=11.3, after=3))
        by += hgt + 0.1
    return s


s_ = fairness_slide("Uninsured sick adults are the most likely to go without care")
# ======================================================================================================
# SLIDE 9: Closing
# ======================================================================================================
s = prs.slides.add_slide(LAYOUT)
slide_no[0] += 1
s.background.fill.solid()
s.background.fill.fore_color.rgb = rgb(DARK)
t = s.shapes.title
t.left, t.top, t.width, t.height = Inches(0.7), Inches(2.7), Inches(5.6), Inches(1.6)
t.text_frame.word_wrap = True
t.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
tp = t.text_frame.paragraphs[0]
tp.alignment = PP_ALIGN.LEFT
tr = tp.add_run()
tr.text = "Any Questions?"
style_run(tr, 48, True, "ffffff")
add_box(s, 0.74, 2.5, 1.4, 0.06, fill=TEAL)
s.shapes.add_picture(str(closing_image()), Inches(W / 2), Inches(0), width=Inches(W / 2), height=Inches(H))
s.notes_slide.notes_text_frame.text = """
Keep the dashboard open in another window. If a question needs detail, go to the appendix:
A1 the fairness result with the pilots and governance; A2 all 24 readiness checks; A3 the sensitivity tests; A4 alternative models, data quality rules and the refresh plan; A5 the 39 columns used; A6 dashboard screenshots as a backup.""".strip()

# ======================================================================================================
# APPENDIX
# ======================================================================================================
slide_no[0] = 0
s_ = fairness_slide("A1. Uninsured sick adults are the most likely to go without care", appendix=True)
s = new_slide(f"A2. All {len(gate)} data readiness checks", appendix=True,
              source="Source: outputs/01_readiness/readiness_gate.csv. Thresholds are the analyst's rules of thumb, not industry standards.")
gl = gate[["area", "check", "result", "status"]].copy()
gl["check"] = gl.check.str.replace("Utilization counts strongly tied to spend (|rho|>=0.5)", "Visit counts tied to spend (rho 0.5 or more)", regex=False)
half = (len(gl) + 1) // 2
for k, part in enumerate((gl.iloc[:half], gl.iloc[half:])):
    rows_ = [[r_.area, r_.check, str(r_.result), {"text": r_.status, "bold": True, "color": BRICK if r_.status != "PASS" else TEAL}] for r_ in part.itertuples()]
    add_table(s, 0.5 + k * 6.25, 1.5, [0.95, 2.55, 1.9, 0.6], ["Area", "Check", "Result", "Status"], rows_, size=9, head_size=9.5, row_h=0.42, head_h=0.28)

s = new_slide("A3. Sensitivity tests: does the conclusion hold?", appendix=True,
              source="Source: outputs/08_sensitivity and outputs/04_validation. Tests are on the four-profile solution.")
zw_row = zw[zw.iloc[:, 0] == NC].iloc[0]
hc = hcs.pivot(index="profile", columns="high_cost_definition", values="share_of_high_cost_adults_pct")
c5, c10, c20 = [c for c in hc.columns if "5%" in c and "10" not in c and "20" not in c][0], [c for c in hc.columns if "10%" in c][0], [c for c in hc.columns if "20%" in c][0]
sens = [["Costliest cut-off: top 5% / 10% / 20%", f"Routine users hold {hc.loc[R, c5]:.0f}% / {hc.loc[R, c10]:.0f}% / {hc.loc[R, c20]:.0f}% of the costliest adults; the high-need profile {hc.loc[HN, c5]:.0f}% / {hc.loc[HN, c10]:.0f}% / {hc.loc[HN, c20]:.0f}%", "The main message holds at every cut-off"],
        ["Definition of sick but disengaged: broad / medium / strict", f"{q4s.pct_of_adults.iloc[0]:.1f}% ({q4s.us_adults_millions.iloc[0]:.1f}M) / {q4s.pct_of_adults.iloc[1]:.1f}% ({q4s.us_adults_millions.iloc[1]:.1f}M) / {q4s.pct_of_adults.iloc[2]:.1f}% ({q4s.us_adults_millions.iloc[2]:.1f}M) of adults", "The size depends on the definition: always say which"],
        ["Re-include the 358 zero-weight adults", f"Assignments of the main adults agree at {ARI_ZW}; {zw_row.zero_weight_adults_pct:.0f}% of zero-weight adults land in No contact ({zw_row.main_cohort_pct_unweighted:.0f}% of the main cohort)", "Leaving them out does not change the profiles"],
        ["Number of profiles: 3 / 4 / 5", f"Stability {ksel.loc[3].stability_mean:.2f} / {ksel.loc[4].stability_mean:.2f} / {ksel.loc[5].stability_mean:.2f}; resamples reproducing the profiles closely {ksel.loc[3].share_resamples_ari_ge_0_9 * 100:.0f}% / {ksel.loc[4].share_resamples_ari_ge_0_9 * 100:.0f}% / {ksel.loc[5].share_resamples_ari_ge_0_9 * 100:.0f}%", "Three is very stable; the fourth is a loose pattern"],
        ["Input scaling: z-score / min-max / min-max with domain balance", f"Stability {scal.stability_mean.iloc[0]:.2f} / {scal.stability_mean.iloc[1]:.2f} / {scal.stability_mean.iloc[2]:.2f}; reproduce closely {scal.share_resamples_ari_ge_0_9.iloc[0] * 100:.0f}% / {scal.share_resamples_ari_ge_0_9.iloc[1] * 100:.0f}% / {scal.share_resamples_ari_ge_0_9.iloc[2] * 100:.0f}%", "Z-scoring is clearly worse; domain balance helps a little"],
        ["Survey-weighted clustering", f"Agreement {val['agreement_with_weighted_kmeans_ari']:.2f}", "Weighting barely matters"],
        ["A different method (Ward)", f"Agreement {val['agreement_with_ward_ari']:.2f}", "Moderate: boundaries depend on the method"],
        ["Only people with no filled-in values", f"Agreement {val['agreement_complete_cases_ari']:.2f}", "Moderate: filled-in values matter somewhat"]]
add_table(s, 0.5, 1.5, [3.4, 5.5, 3.43], ["What I changed", "Result", "What it means"], sens, size=10.5, row_h=0.56, head_h=0.3)
add_text(s, 0.5, 6.4, 12.3, 0.6, [{"runs": [("Not tested: ", {"bold": True}), ("dropping one clustering input at a time; a different age grouping for the fairness checks; adjusting the spending gaps (only unmet need is adjusted); a different missing-data rule such as multiple imputation; a separate year of MEPS.", {})], "size": 10.5, "color": SLATE}])

s = new_slide("A4. Alternatives, quality rules and refresh plan", appendix=True,
              source="Source: docs/qa_prep.md. Data quality rules and the refresh plan are proposals for a live version, not results.")
add_text(s, 0.5, 1.45, 4.0, 0.3, [{"text": "Alternative models (and why not)", "bold": True, "size": 13, "color": DARK}])
add_text(s, 0.5, 1.8, 4.0, 5.1, bullets([
    {"runs": [("Latent class analysis: ", {"bold": True}), ("natural for yes/no inputs, but not in standard Python tools and harder to explain here", {})]},
    {"runs": [("Gower distance with k-medoids: ", {"bold": True}), ("handles mixed types but needs a 15,000 by 15,000 distance matrix; use on a sample as a cross-check", {})]},
    {"runs": [("Gaussian mixture: ", {"bold": True}), ("assumes smooth bell-shaped groups; most inputs are 0/1 flags", {})]},
    {"runs": [("Supervised cost model: ", {"bold": True}), ("answers who will be costly, a different question; needs repeated measures (exercise B1)", {})]},
    {"runs": [("Causal or uplift model: ", {"bold": True}), ("needs an intervention and a comparison group; after the pilots", {})]}], size=10.8, after=6))
add_text(s, 4.75, 1.45, 4.1, 0.3, [{"text": "Data quality rules (for a live feed)", "bold": True, "size": 13, "color": DARK}])
add_table(s, 4.75, 1.8, [1.3, 2.8], ["Dimension", "Rule"], [
    ["Uniqueness", "0 duplicate person IDs; block the run"],
    ["Completeness", "At most 5% missing codes per column; flag, block above 10%"],
    ["Validity", "No negative counts or costs; out-of-pocket never above total"],
    ["Weights", "None missing or negative; sum within 10% of the expected population"],
    ["Representation", "At least 300 people and 30 inpatient events per fairness group"],
    ["Timeliness", "Annual file within 3 months of release; claims monthly or quarterly"],
    ["Lineage", "Source file, version and date logged with every run"]], size=9.5, row_h=0.6, head_h=0.28)
add_text(s, 9.1, 1.45, 3.75, 0.3, [{"text": "Refresh and retraining", "bold": True, "size": 13, "color": DARK}])
add_text(s, 9.1, 1.8, 3.75, 5.1, bullets([
    "Re-run once a year when AHRQ releases the file; quarterly with claims or health records",
    "The notebook re-runs top to bottom with a fixed seed; nothing is edited by hand",
    "Before accepting a run: profile shares move by more than 5 points, a profile's stability falls under 0.75, profile averages move by more than their interval, or a fairness flag appears or disappears",
    "Re-score new people against saved centres when the checks pass; re-fit when they fail, then re-check names and the playbook",
    "Each release is versioned and has an owner for the code, a clinical sign-off and a compliance review"], size=10.8, after=6))

s = new_slide("A5. The 39 columns used, out of 1,615", appendix=True,
              source="Source: outputs/00_source/meps_data_dictionary.csv and meps_variable_catalogue.csv.")
gcount = dd.group.value_counts()
dict_rows = [["Design", "Person ID, survey panel, variance stratum, variance unit, survey weight", "Weights and correct uncertainty"],
             ["Demographics", "Age, sex, race and ethnicity, region, years of education", "Fairness checks; education is a social-risk input"],
             ["Social risk", "Poverty category, insurance, food stamps, delayed care because of cost", "Social-risk inputs; insurance and poverty are audit-only"],
             ["Health status", "Self-rated physical and mental health", "Need inputs"],
             ["Function", "Walking, activity and cognitive limits; help with daily living (two columns)", "Need input (count of limitations)"],
             ["Chronic conditions", "Ever diagnosed: high blood pressure, cholesterol, diabetes, heart disease, heart attack, stroke, emphysema, asthma, arthritis, cancer", "Need input (count of conditions)"],
             ["Outcome: use", "ER visits, hospital stays, hospital nights, office visits, outpatient visits, prescription fills", "Care mix and outcomes; never clustered on as volume"],
             ["Outcome: cost", "Total spending and out-of-pocket spending (US dollars)", "Outcomes only, compared after the profiles"]]
dict_rows = [[{"text": f"{r_[0]} ({int(gcount.get(r_[0], 0))})", "bold": True}, r_[1], r_[2]] for r_ in dict_rows]
add_table(s, 0.5, 1.5, [2.3, 6.1, 3.93], ["Group (columns)", "What they are", "Used for"], dict_rows, size=10.5, row_h=0.55, head_h=0.3)
add_text(s, 0.5, 6.4, 12.3, 0.55, [{"text": "Coding facts: negative values are missing codes (inapplicable, don't know, refused); age is top-coded at 85; some inputs come from the first survey round and others from the last; "
                                              "spending is heavily skewed, so medians and shares are reported alongside means.", "size": 10.5, "color": SLATE}])

s = new_slide("A6. Dashboard screenshots (backup for the live demo)", appendix=True,
              source="Source: docs/screenshots. The dashboard is one page; the focus drop-down fades the other profiles.")
shots = [("dashboard.png", "All profiles"), ("dashboard_focus_no_contact.png", "Focus: No contact"), ("dashboard_focus_high_need.png", "Focus: High need")]
s.shapes.add_picture(str(ROOT / "docs" / "screenshots" / shots[0][0]), Inches(0.5), Inches(1.5), width=Inches(7.35))
add_text(s, 0.5, 6.88, 3, 0.2, [{"text": shots[0][1], "size": 9, "color": GREY}])
for k, (f_, t_) in enumerate(shots[1:]):
    y_ = 1.45 + k * 2.85
    s.shapes.add_picture(str(ROOT / "docs" / "screenshots" / f_), Inches(8.3), Inches(y_), width=Inches(3.4))
    add_text(s, 8.3, y_ + 2.5, 3, 0.2, [{"text": t_, "size": 9, "color": GREY}])

prs.core_properties.author = "Bárbara Ramalho"
prs.core_properties.title = "Translating population health data into actionable decisions"
out = DECK / "MEPS_care_pathways.pptx"
prs.save(out)
print(f"saved {out} ({len(prs.slides)} slides)")
