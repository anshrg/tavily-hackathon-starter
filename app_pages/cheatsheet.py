"""My ballot cheat sheet: mark your choices, then print a one-page sheet to take to the polls.

Texas lets voters bring written notes into the voting station but not use a phone there, so the useful
artifact is paper. Choices live only in this browser session (never saved or sent anywhere), nothing is
preselected, and nothing is ranked or recommended.
"""

import html
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from i18n import lang, tr, ui  # owner: Z (app-wide language)
from pipeline.schema import Election, Race, list_elections, load_election, load_proposition
from ui_shared import VOTING_INFO

try:  # address -> council district (optional; the district dropdown works without it)
    from geo import council_district
except ImportError:
    council_district = None

AUSTIN = ZoneInfo("America/Chicago")
UNDECIDED = "_undecided"
PICKS = "cheat_picks"  # plain dict in session state: survives page switches (widget state does not)

# Official sources for the "bring notes, not your phone" rule (Texas Secretary of State).
RULES = [
    ("https://www.sos.texas.gov/elections/election-advisories/election-advisory-no-2026-07",
     "Texas Secretary of State, Election Advisory 2026-07",
     "Voters are allowed to bring written materials into voting stations to assist them in casting their "
     "ballot. However, it is important to remember that the prohibition on electioneering within 100 feet of "
     "the polling place [...] does apply to written materials."),
    ("https://www.votetexas.gov/voting/allowed-at-the-polling-place.html",
     "VoteTexas.gov: What's allowed at the polling place",
     "Under Texas law, persons are not allowed to use wireless communications devices within a room in which "
     "voting is taking place."),
]

# Page labels (i18n.UI is owned by Z, so this page keeps its own table, like decoded.py does).
S = {
    "title": {"en": "My ballot cheat sheet", "es": "Mi guía para votar", "zh": "我的投票备忘单",
              "ar": "ورقة تذكير لاقتراعي", "vi": "Phiếu ghi nhớ lá phiếu của tôi"},
    "tagline": {
        "en": "Mark your choices here, then print the sheet and take it with you. Texas lets you bring written "
              "notes into the voting booth, but you can't use your phone there.",
        "es": "Marque sus opciones aquí, imprima la hoja y llévela consigo. En Texas puede llevar notas escritas "
              "a la casilla de votación, pero no puede usar su teléfono allí.",
        "zh": "在这里标记您的选择，然后打印这张表带去投票。德州允许您携带书面笔记进入投票间，但不能在那里使用手机。",
        "ar": "حدّد اختياراتك هنا، ثم اطبع الورقة وخذها معك. تسمح تكساس بإحضار ملاحظات مكتوبة إلى مقصورة الاقتراع، "
              "لكن لا يُسمح باستخدام الهاتف هناك.",
        "vi": "Đánh dấu lựa chọn của bạn tại đây, rồi in tờ này và mang theo. Texas cho phép mang ghi chú viết "
              "vào phòng bỏ phiếu, nhưng không được dùng điện thoại ở đó."},
    "privacy": {"en": "Your choices stay in this browser tab. We never save or send them anywhere.",
                "es": "Sus opciones se quedan en esta pestaña del navegador. Nunca las guardamos ni las enviamos.",
                "zh": "您的选择只保留在此浏览器标签页中。我们不会保存或发送它们。",
                "ar": "تبقى اختياراتك في علامة التبويب هذه فقط. لا نحفظها ولا نرسلها إلى أي مكان.",
                "vi": "Lựa chọn của bạn chỉ nằm trong thẻ trình duyệt này. Chúng tôi không lưu hay gửi chúng đi."},
    "rules": {"en": "Is this allowed? Official sources", "es": "¿Está permitido? Fuentes oficiales",
              "zh": "这样做允许吗？官方来源", "ar": "هل هذا مسموح؟ مصادر رسمية",
              "vi": "Điều này có được phép không? Nguồn chính thức"},
    "mark": {"en": "Mark your choices", "es": "Marque sus opciones", "zh": "标记您的选择", "ar": "حدّد اختياراتك",
             "vi": "Đánh dấu lựa chọn"},
    "undecided": {"en": "Undecided", "es": "Indeciso", "zh": "未决定", "ar": "لم أقرر", "vi": "Chưa quyết định"},
    "for": {"en": "FOR", "es": "FOR (A FAVOR)", "zh": "FOR（赞成）", "ar": "FOR (تأييد)", "vi": "FOR (THUẬN)"},
    "against": {"en": "AGAINST", "es": "AGAINST (EN CONTRA)", "zh": "AGAINST（反对）", "ar": "AGAINST (رفض)",
                "vi": "AGAINST (CHỐNG)"},
    "progress": {"en": "{n} of {t} marked", "es": "{n} de {t} marcadas", "zh": "已标记 {n}/{t}",
                 "ar": "تم تحديد {n} من {t}", "vi": "Đã đánh dấu {n}/{t}"},
    "clear": {"en": "Clear all", "es": "Borrar todo", "zh": "全部清除", "ar": "مسح الكل", "vi": "Xóa tất cả"},
    "compare": {"en": "Compare the candidates", "es": "Comparar a los candidatos", "zh": "比较候选人",
                "ar": "قارن بين المرشحين", "vi": "So sánh các ứng cử viên"},
    "read_more": {"en": "Read the full explanation", "es": "Leer la explicación completa", "zh": "阅读完整解释",
                  "ar": "اقرأ الشرح الكامل", "vi": "Đọc giải thích đầy đủ"},
    "choice": {"en": "Your choice", "es": "Su opción", "zh": "您的选择", "ar": "اختيارك", "vi": "Lựa chọn của bạn"},
    "sheet": {"en": "Your cheat sheet", "es": "Su guía", "zh": "您的备忘单", "ar": "ورقة التذكير الخاصة بك",
              "vi": "Phiếu ghi nhớ của bạn"},
    "print": {"en": "Print", "es": "Imprimir", "zh": "打印", "ar": "طباعة", "vi": "In"},
    "download": {"en": "Download cheat sheet", "es": "Descargar guía", "zh": "下载备忘单",
                 "ar": "تنزيل ورقة التذكير", "vi": "Tải phiếu ghi nhớ"},
    "skipped": {"en": "Not marked: decide at the polls", "es": "Sin marcar: decida en la casilla",
                "zh": "未标记：到投票站再决定", "ar": "غير محدد: قرّر عند الاقتراع",
                "vi": "Chưa đánh dấu: quyết định tại phòng phiếu"},
    "order_note": {"en": "Candidate order on your ballot may differ.",
                   "es": "El orden de los candidatos en su boleta puede ser diferente.",
                   "zh": "选票上候选人的顺序可能不同。", "ar": "قد يختلف ترتيب المرشحين في ورقة اقتراعك.",
                   "vi": "Thứ tự ứng cử viên trên lá phiếu của bạn có thể khác."},
    "keep_private": {
        "en": "Keep it to yourself at the polls: the ban on electioneering within 100 feet also covers written "
              "materials.",
        "es": "Guárdela para usted en el lugar de votación: la prohibición de hacer campaña a menos de 100 pies "
              "también aplica a materiales escritos.",
        "zh": "在投票站请自己保管：100 英尺内禁止拉票的规定同样适用于书面材料。",
        "ar": "احتفظ بها لنفسك في مركز الاقتراع: حظر الدعاية الانتخابية ضمن 100 قدم يشمل المواد المكتوبة أيضًا.",
        "vi": "Hãy giữ riêng cho mình tại phòng phiếu: lệnh cấm vận động tranh cử trong phạm vi 100 feet cũng áp "
              "dụng cho tài liệu viết."},
    "footer": {"en": "Made with Austin Ballot Decoder. Your choices were not saved or sent anywhere.",
               "es": "Hecho con Austin Ballot Decoder. Sus opciones no se guardaron ni se enviaron.",
               "zh": "由 Austin Ballot Decoder 制作。您的选择未被保存或发送。",
               "ar": "أُعدّت باستخدام Austin Ballot Decoder. لم تُحفظ اختياراتك ولم تُرسل إلى أي مكان.",
               "vi": "Tạo bằng Austin Ballot Decoder. Lựa chọn của bạn không được lưu hay gửi đi."},
    "nothing": {"en": "Nothing to mark for you on this ballot.",
                "es": "No hay nada que marcar para usted en esta boleta.",
                "zh": "这张选票上没有需要您标记的内容。", "ar": "لا يوجد ما تحدده في ورقة الاقتراع هذه.",
                "vi": "Không có mục nào để bạn đánh dấu trên lá phiếu này."},
    "polls": {"en": "Polls open {h}. Bring an accepted photo ID.",
              "es": "Horario de votación: {h}. Lleve una identificación con foto aceptada.",
              "zh": "投票时间：{h}。请携带认可的带照片身份证件。",
              "ar": "ساعات الاقتراع: {h}. أحضر بطاقة هوية بصورة مقبولة.",
              "vi": "Giờ bỏ phiếu: {h}. Mang theo giấy tờ tùy thân có ảnh được chấp nhận."},
}


def s(key: str, **kw) -> str:
    entry = S[key]
    text = entry.get(lang()) or entry["en"]
    return text.format(**kw) if kw else text


# ---------- helpers ----------

def district_of(race: Race) -> int | None:  # same rule as app_pages/ballot.py
    return int(race.id.removeprefix("council-d")) if race.id.startswith("council-d") else None


def first_sentence(text: str | None) -> str:
    if not text:
        return ""
    return re.split(r"(?<=[.!?。！？])\s*", text.strip(), maxsplit=1)[0]


def clip(text: str, n: int = 220) -> str:
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " …"


def picks() -> dict[str, str]:
    return st.session_state.setdefault(PICKS, {})


def sticky(widget_key: str) -> dict:
    """Keep a non-choice widget (election, district, address) across page switches, the same way as picks:
    restore its value from a plain dict before it renders, and save it back on change."""
    store = st.session_state.setdefault("cheat_ui", {})
    if widget_key not in st.session_state and widget_key in store:
        st.session_state[widget_key] = store[widget_key]
    return {"key": widget_key, "on_change": lambda: store.__setitem__(widget_key, st.session_state[widget_key])}


def remember(key: str, widget_key: str) -> None:
    picks()[key] = st.session_state[widget_key]


def clear_all(eid: str) -> None:
    for k in [k for k in picks() if k.startswith(f"{eid}:")]:
        del picks()[k]
    for k in [k for k in st.session_state if str(k).startswith(f"cheat_w:{eid}:")]:
        del st.session_state[k]


def choose(key: str, label: str, options: list[str], fmt, horizontal: bool = False) -> str | None:
    """A radio with nothing preselected whose value lives in picks(), so it survives page switches."""
    wkey = f"cheat_w:{key}"
    saved = picks().get(key)
    index = options.index(saved) if saved in options else None
    return st.radio(label, options, index=index, format_func=fmt, key=wkey, horizontal=horizontal,
                    on_change=remember, args=(key, wkey))


def pick_district(election: Election) -> int | None:
    """Same flow as the ballot page: address lookup, or a district dropdown."""
    st.subheader(ui("whats_on"), icon=":material/home_pin:")
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    district = None
    if council_district:
        if "cheat_addr" not in st.session_state and "cheat_addr" not in st.session_state.get("cheat_ui", {}):
            st.session_state["cheat_addr"] = st.session_state.get("prefill_address", "")  # from the home page
        addr = c1.text_input(ui("your_address"), placeholder="e.g. 5800 Manchaca Rd, Austin, TX 78745",
                             **sticky("cheat_addr"))
        if addr.strip():
            with st.spinner(ui("looking_up")):
                district, msg = council_district(addr)
            (st.caption if district else st.warning)(msg)
    choice = c2.selectbox(ui("or_district"), [None] + list(range(1, 11)), **sticky("cheat_district"),
                          format_func=lambda d: ui("all_races") if d is None else ui("district", d=d))
    return district if district is not None else choice


# ---------- printable sheet ----------

SHEET_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&family=Instrument+Sans:wght@400;600&display=swap');
* { box-sizing: border-box; }
body { margin: 0; padding: 18px; background: #FBF9F4; color: #1F1A14;
       font: 15px/1.45 'Instrument Sans', system-ui, sans-serif; }
.sheet { background: #fff; border: 1px solid #E5DDCF; border-radius: 14px; padding: 22px 26px; max-width: 760px; }
h1 { font: 600 24px/1.2 'Fraunces', Georgia, serif; margin: 0 0 2px; }
.meta { color: #5E554A; margin: 0 0 14px; }
table { width: 100%; border-collapse: collapse; }
td { border-top: 1px solid #E5DDCF; padding: 9px 6px; vertical-align: top; }
td.item { width: 42%; font-weight: 600; }
.mark { font-weight: 700; font-size: 16px; }
.box { display: inline-block; width: 14px; height: 14px; border: 2px solid #1F1A14; border-radius: 3px;
       margin-inline-end: 6px; vertical-align: -2px; }
.box.on { background: #1F1A14; }
.means, .skip { color: #5E554A; font-size: 13px; margin-top: 2px; }
.skip { font-style: italic; }
.notes { margin-top: 14px; padding-top: 10px; border-top: 2px solid #C2410C; font-size: 13px; color: #3A332B; }
.notes p { margin: 3px 0; }
.foot { margin-top: 10px; font-size: 11px; color: #7A7268; }
button { margin: 0 0 12px; padding: 8px 18px; border-radius: 999px; border: 0; background: #C2410C; color: #fff;
         font: 600 14px 'Instrument Sans', system-ui, sans-serif; cursor: pointer; }
@media print {
  @page { margin: 12mm; }
  body { background: #fff; padding: 0; font-size: 13px; }
  .sheet { border: 0; padding: 0; max-width: none; }
  .noprint { display: none; }
}
"""


def sheet_html(election: Election, district: int | None, rows: list[tuple[str, str | None, str]],
               with_button: bool) -> str:
    """rows: (item label, chosen mark or None, small 'means' line). Every value is escaped here."""
    e = html.escape
    body = []
    for item, mark, means in rows:
        if mark:
            cell = f'<div class="mark"><span class="box on"></span>{e(mark)}</div>'
            cell += f'<div class="means">{e(means)}</div>' if means else ""
        else:
            cell = f'<div class="skip"><span class="box"></span>{e(s("skipped"))}</div>'
        body.append(f'<tr><td class="item">{e(item)}</td><td>{cell}</td></tr>')
    meta = f"{election.name} · {election.date}"
    if district:
        meta += f" · {ui('district', d=district)}"
    info = VOTING_INFO.get(election.id)
    notes = [s("polls", h=info["hours"])] if info else []
    if any(r for r in election.races):
        notes.append(s("order_note"))
    notes.append(s("keep_private"))
    rtl = ' dir="rtl"' if lang() == "ar" else ""
    button = f'<button class="noprint" onclick="window.print()">{e(s("print"))}</button>' if with_button else ""
    return (
        f'<!doctype html><html lang="{lang()}"{rtl}><head><meta charset="utf-8">'
        f'<title>{e(s("title"))}</title><style>{SHEET_CSS}</style></head><body>{button}'
        f'<div class="sheet"><h1>{e(s("title"))}</h1><p class="meta">{e(meta)}</p>'
        f'<table>{"".join(body) or "<tr><td>" + e(s("nothing")) + "</td></tr>"}</table>'
        f'<div class="notes">{"".join(f"<p>{e(n)}</p>" for n in notes)}</div>'
        f'<div class="foot">{e(s("footer"))}</div></div></body></html>'
    )


# ---------- page ----------

st.title(s("title"))
st.markdown(s("tagline"))
st.caption(f":material/lock: {s('privacy')}")
with st.expander(s("rules"), icon=":material/gavel:"):
    for url, title, quote in RULES:
        st.markdown(f"> {quote}")
        st.caption(f"[{title}]({url})")

today = datetime.now(AUSTIN).date().isoformat()
elections = [e for e in list_elections() if e != "sample"] or list_elections()
names = {e: load_election(e).name for e in elections}
default = next((i for i, e in enumerate(elections) if e >= today), 0)
election_widget = sticky("cheat_election")
if st.session_state.get("cheat_election") not in elections:  # first visit (or a stale id): today's/next election
    st.session_state["cheat_election"] = elections[default]
eid = st.selectbox(ui("election"), elections, format_func=names.get, **election_widget)
election = load_election(eid)

district = pick_district(election) if any(district_of(r) for r in election.races) else None
races = [r for r in election.races if district is None or district_of(r) == district]
if district is not None and not races and election.races:
    others = ", ".join(str(d) for d in sorted(filter(None, map(district_of, election.races))))
    st.info(ui("races_in", ds=others), title=ui("no_race_title", d=district), icon=":material/info:")
props = [p for pid in election.proposition_ids if (p := load_proposition(eid, pid))]

st.subheader(s("mark"), icon=":material/checklist:")
rows: list[tuple[str, str | None, str]] = []

for race in races:
    key = f"{eid}:{race.id}"
    names_by_id = dict(zip(race.candidate_ids, race.candidate_names or race.candidate_ids))
    with st.container(border=True):
        st.markdown(f"#### :material/account_balance: {tr(race.office) or race.office}")
        pick = choose(key, s("choice"), race.candidate_ids + [UNDECIDED],
                      lambda c: s("undecided") if c == UNDECIDED else names_by_id.get(c, c))
        st.caption(s("order_note"))
        st.page_link("app_pages/ballot.py", label=s("compare"), icon=":material/compare_arrows:")
    rows.append((tr(race.office) or race.office, names_by_id.get(pick) if pick and pick != UNDECIDED else None, ""))

for p in props:
    key = f"{eid}:{p.id}"
    with st.container(border=True):
        st.markdown(f"#### :material/gavel: {p.title}")
        st.caption(f":material/description: {ui('official_wording')}")
        st.markdown(f"_{clip(tr(p.official_text) or p.official_text)}_")
        if summary := first_sentence(tr(p.plain_english.text)):
            st.markdown(summary)
        pick = choose(key, s("choice"), ["for", "against", UNDECIDED],
                      lambda v: s("undecided") if v == UNDECIDED else s(v), horizontal=True)
        means = ""
        if pick in ("for", "against"):
            ct = p.yes_means if pick == "for" else p.no_means
            means = tr(ct.text) or ""
            if means:
                badge = ":blue-badge" if pick == "for" else ":violet-badge"
                st.markdown(f"{badge}[{s(pick)}] {means}")
        st.page_link("app_pages/ballot.py", label=s("read_more"), icon=":material/menu_book:")
    rows.append((p.title, s(pick) if pick in ("for", "against") else None, means))

if not rows:
    st.info(s("nothing"), icon=":material/info:")

marked = sum(1 for _, m, _ in rows if m)
c1, c2 = st.columns([3, 1], vertical_alignment="center")
c1.markdown(f"**{s('progress', n=marked, t=len(rows))}**")
c2.button(s("clear"), icon=":material/restart_alt:", on_click=clear_all, args=(eid,), width="stretch",
          disabled=not any(k.startswith(f"{eid}:") for k in picks()))

st.subheader(s("sheet"), icon=":material/print:")
st.iframe(sheet_html(election, district, rows, with_button=True), height="content")
st.download_button(s("download"), sheet_html(election, district, rows, with_button=False),
                   file_name=f"austin-ballot-cheat-sheet-{eid}.html", mime="text/html",
                   icon=":material/download:")
