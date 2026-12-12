"""App-wide language (owner: Z). One switcher in app.py; every page reads the same choice.

  lang()      current language code ('en', 'es', 'zh', 'ar', 'vi'), kept across pages
  switcher()  the top-bar language control (called once, from app.py)
  ui(key)     interface label in the current language (falls back to English)
  tr(text)    swaps an English record text (plain-English explanation, YES/NO, cost, official
              wording, candidate background/positions/endorsements, office name) for its verified
              translation from cache/<eid>/extras/. Anything we have no translation for stays English.
"""

from __future__ import annotations

import json

import streamlit as st

from pipeline.schema import CACHE_DIR

LANGUAGES = {"en": "English", "es": "Español", "zh": "中文", "ar": "العربية", "vi": "Tiếng Việt"}
LANG_NAMES_EN = {"en": "English", "es": "Spanish", "zh": "Simplified Chinese", "ar": "Arabic", "vi": "Vietnamese"}


def lang() -> str:
    return st.session_state.get("lang") or "en"


def switcher() -> None:
    """Language control shown above every page. Arabic flips the layout right-to-left."""
    _, right = st.columns([1, 2])
    with right:
        st.segmented_control("Language", list(LANGUAGES), format_func=LANGUAGES.get, default="en",
                             key="lang", label_visibility="collapsed")
    if lang() == "ar":
        st.html("<style>[data-testid='stMainBlockContainer'] [data-testid='stMarkdownContainer'],"
                "[data-testid='stMainBlockContainer'] h1,[data-testid='stMainBlockContainer'] h2,"
                "[data-testid='stMainBlockContainer'] h3,[data-testid='stMainBlockContainer'] h4"
                "{direction:rtl;text-align:right;}</style>")


# ---------- interface labels ----------

UI: dict[str, dict[str, str]] = {
    # ballot page
    "ballot_title": {"en": "Your ballot, decoded", "es": "Su boleta, descifrada", "zh": "您的选票，解码",
                     "ar": "ورقة اقتراعك، مبسّطة", "vi": "Lá phiếu của bạn, giải mã"},
    "ballot_tagline": {"en": "Plain English. Every claim is cited, and nothing is ranked or recommended.",
                       "es": "En palabras sencillas. Todo tiene fuente y nada se clasifica ni se recomienda.",
                       "zh": "白话解释。每条信息都有出处，不排名、不推荐。",
                       "ar": "بلغة بسيطة. كل معلومة موثّقة، ولا ترتيب ولا توصية.",
                       "vi": "Ngôn ngữ dễ hiểu. Mọi thông tin đều có nguồn, không xếp hạng hay khuyến nghị."},
    "sources": {"en": "Sources", "es": "Fuentes", "zh": "来源", "ar": "المصادر", "vi": "Nguồn"},
    "quotes": {"en": "Quotes", "es": "Citas", "zh": "引文", "ar": "اقتباسات", "vi": "Trích dẫn"},
    "not_found": {"en": "Not found in public sources", "es": "No se encontró en fuentes públicas",
                  "zh": "公开来源中未找到", "ar": "غير موجود في المصادر العامة", "vi": "Không tìm thấy trong nguồn công khai"},
    "election": {"en": "Election", "es": "Elección", "zh": "选举", "ar": "الانتخابات", "vi": "Cuộc bầu cử"},
    "official_info": {"en": "Official election information", "es": "Información oficial de la elección",
                      "zh": "官方选举信息", "ar": "معلومات الانتخابات الرسمية", "vi": "Thông tin bầu cử chính thức"},
    "voting_today": {"en": "Voting today?", "es": "¿Vota hoy?", "zh": "今天投票？", "ar": "هل تصوّت اليوم؟",
                     "vi": "Bỏ phiếu hôm nay?"},
    "voting_on": {"en": "Voting on {d}?", "es": "¿Vota el {d}?", "zh": "{d} 投票？", "ar": "هل تصوّت في {d}؟",
                  "vi": "Bỏ phiếu ngày {d}?"},
    "polls_open": {"en": "Polls are open **{h}**, and you can vote at **{w}**. Bring an accepted photo ID.",
                   "es": "Las urnas abren **{h}** y puede votar en **{w}**. Traiga una identificación con foto aceptada.",
                   "zh": "投票时间 **{h}**，可在 **{w}** 投票。请携带认可的带照片证件。",
                   "ar": "مراكز الاقتراع مفتوحة **{h}**، ويمكنك التصويت في **{w}**. أحضر هوية معتمدة بصورة.",
                   "vi": "Điểm bỏ phiếu mở **{h}**, bạn có thể bỏ phiếu tại **{w}**. Mang giấy tờ có ảnh hợp lệ."},
    "questions": {"en": "Questions", "es": "Preguntas", "zh": "咨询", "ar": "أسئلة", "vi": "Thắc mắc"},
    "whats_on": {"en": "What's on my ballot?", "es": "¿Qué hay en mi boleta?", "zh": "我的选票上有什么？",
                 "ar": "ماذا يوجد في ورقة اقتراعي؟", "vi": "Lá phiếu của tôi có gì?"},
    "your_address": {"en": "Your Austin street address", "es": "Su dirección en Austin", "zh": "您在奥斯汀的街道地址",
                     "ar": "عنوانك في أوستن", "vi": "Địa chỉ của bạn ở Austin"},
    "or_district": {"en": "…or pick your council district", "es": "…o elija su distrito", "zh": "…或选择您的选区",
                    "ar": "…أو اختر دائرتك", "vi": "…hoặc chọn quận của bạn"},
    "all_races": {"en": "All races", "es": "Todas las contiendas", "zh": "所有竞选", "ar": "كل السباقات",
                  "vi": "Tất cả cuộc đua"},
    "district": {"en": "District {d}", "es": "Distrito {d}", "zh": "第{d}区", "ar": "الدائرة {d}", "vi": "Quận {d}"},
    "looking_up": {"en": "Looking up your council district…", "es": "Buscando su distrito…", "zh": "正在查找您的选区…",
                   "ar": "جارٍ البحث عن دائرتك…", "vi": "Đang tìm quận của bạn…"},
    "no_race_title": {"en": "District {d} has no council race on this ballot",
                      "es": "El distrito {d} no tiene contienda del concejo en esta boleta",
                      "zh": "第{d}区本次选票上没有市议会竞选", "ar": "لا يوجد سباق لمجلس المدينة في الدائرة {d} على هذه الورقة",
                      "vi": "Quận {d} không có cuộc đua hội đồng trên lá phiếu này"},
    "races_in": {"en": "This election's council races are in District(s) {ds}.",
                 "es": "Las contiendas del concejo de esta elección están en los distritos {ds}.",
                 "zh": "本次选举的市议会竞选在第 {ds} 区。", "ar": "سباقات المجلس في هذه الانتخابات في الدوائر {ds}.",
                 "vi": "Các cuộc đua hội đồng lần này ở Quận {ds}."},
    "ballot_source": {"en": "Ballot source", "es": "Fuente de la boleta", "zh": "选票来源", "ar": "مصدر ورقة الاقتراع",
                      "vi": "Nguồn lá phiếu"},
    "campaign_site": {"en": "Campaign site", "es": "Sitio de campaña", "zh": "竞选网站", "ar": "موقع الحملة",
                      "vi": "Trang vận động"},
    "endorsements": {"en": "Endorsements", "es": "Respaldos", "zh": "背书", "ar": "التأييدات", "vi": "Ủng hộ chính thức"},
    "how_researched": {"en": "How we researched these candidates", "es": "Cómo investigamos a estos candidatos",
                       "zh": "我们如何研究这些候选人", "ar": "كيف بحثنا عن هؤلاء المرشحين", "vi": "Cách chúng tôi tìm hiểu ứng viên"},
    "official_wording": {"en": "Official ballot wording", "es": "Texto oficial de la boleta", "zh": "选票官方措辞",
                         "ar": "النص الرسمي لورقة الاقتراع", "vi": "Văn bản chính thức trên lá phiếu"},
    "translated_note": {"en": "", "es": "Traducción de cortesía; el texto oficial en español está en votetravis.gov.",
                        "zh": "参考译文；正式文本请见 votetravis.gov。", "ar": "ترجمة للاسترشاد؛ النص الرسمي على votetravis.gov.",
                        "vi": "Bản dịch tham khảo; văn bản chính thức tại votetravis.gov."},
    "plain": {"en": "In plain English", "es": "En palabras sencillas", "zh": "白话解释", "ar": "بكلمات بسيطة",
              "vi": "Nói đơn giản"},
    "yes": {"en": "A YES vote", "es": "Votar SÍ", "zh": "投赞成票", "ar": "التصويت بنعم", "vi": "Bỏ phiếu THUẬN"},
    "no": {"en": "A NO vote", "es": "Votar NO", "zh": "投反对票", "ar": "التصويت بلا", "vi": "Bỏ phiếu CHỐNG"},
    "cost": {"en": "Cost", "es": "Costo", "zh": "费用", "ar": "التكلفة", "vi": "Chi phí"},
    "supporters": {"en": "Supporters", "es": "A favor", "zh": "支持者", "ar": "المؤيدون", "vi": "Ủng hộ"},
    "opponents": {"en": "Opponents", "es": "En contra", "zh": "反对者", "ar": "المعارضون", "vi": "Phản đối"},
    "how_decoded": {"en": "How we decoded this: every Tavily search, page and quote check",
                    "es": "Cómo lo desciframos: cada búsqueda, página y verificación de citas",
                    "zh": "我们如何解码：每次 Tavily 搜索、页面与引文核对", "ar": "كيف فككنا هذا: كل بحث وصفحة وتحقق من الاقتباسات",
                    "vi": "Cách chúng tôi giải mã: mọi lần tìm kiếm, trang và kiểm tra trích dẫn"},
    "races_tab": {"en": "Races ({n})", "es": "Contiendas ({n})", "zh": "竞选（{n}）", "ar": "السباقات ({n})",
                  "vi": "Cuộc đua ({n})"},
    "props_tab": {"en": "Propositions ({n})", "es": "Propuestas ({n})", "zh": "提案（{n}）", "ar": "المقترحات ({n})",
                  "vi": "Dự luật ({n})"},
    "on_ballot": {"en": "On this ballot", "es": "En esta boleta", "zh": "本次选票内容", "ar": "على ورقة الاقتراع هذه",
                  "vi": "Trên lá phiếu này"},
    "nothing": {"en": "Nothing on this ballot yet.", "es": "Aún no hay nada en esta boleta.", "zh": "本选票暂无内容。",
                "ar": "لا شيء على ورقة الاقتراع بعد.", "vi": "Lá phiếu này chưa có nội dung."},
    "footer": {"en": "Every statement above links to the source it came from; each quote was checked against the fetched page. \"Not found\" means no public source we found said it. This tool does not rank or recommend candidates or votes. Always confirm with the official ballot at votetravis.gov.",
               "es": "Cada dato enlaza a su fuente y cada cita se verificó con la página. \"No se encontró\" significa que ninguna fuente pública lo dijo. No clasificamos ni recomendamos candidatos ni votos. Confirme siempre con la boleta oficial en votetravis.gov.",
               "zh": "以上每条信息都链接到出处，每条引文都与原网页核对过。“未找到”表示我们找到的公开来源中没有相关说法。本工具不对候选人或投票进行排名或推荐。请以 votetravis.gov 上的正式选票为准。",
               "ar": "كل معلومة أعلاه مرتبطة بمصدرها، وتم التحقق من كل اقتباس. «غير موجود» يعني أن أي مصدر عام وجدناه لم يذكر ذلك. لا ترتّب هذه الأداة المرشحين أو الأصوات ولا توصي بها. تأكد دائماً من ورقة الاقتراع الرسمية على votetravis.gov.",
               "vi": "Mọi thông tin trên đều dẫn tới nguồn; mỗi trích dẫn đã được đối chiếu với trang gốc. \"Không tìm thấy\" nghĩa là không nguồn công khai nào chúng tôi tìm được nói điều đó. Công cụ này không xếp hạng hay khuyến nghị ứng viên hoặc lá phiếu. Luôn đối chiếu với lá phiếu chính thức tại votetravis.gov."},
    # home page
    "home_title": {"en": "Know what's on your Austin ballot.", "es": "Conozca lo que hay en su boleta de Austin.",
                   "zh": "了解您奥斯汀选票上的内容。", "ar": "اعرف ما في ورقة اقتراعك في أوستن.",
                   "vi": "Biết lá phiếu Austin của bạn có gì."},
    "home_tagline": {"en": "Every race and proposition in plain English. Every claim cited to its source. Nothing ranked, nothing recommended.",
                     "es": "Cada contienda y propuesta en palabras sencillas. Cada dato con su fuente.",
                     "zh": "每场竞选和每项提案都用白话解释，每条信息都注明出处。",
                     "ar": "كل سباق ومقترح بلغة بسيطة، وكل معلومة موثّقة بمصدرها.",
                     "vi": "Mọi cuộc đua và dự luật bằng ngôn ngữ dễ hiểu. Mọi thông tin đều có nguồn."},
    "props_elsewhere": {"en": "Looking for the propositions? Today's runoff has none; the {n} city propositions were on the {name} ballot.",
                        "es": "¿Busca las propuestas? La segunda vuelta de hoy no tiene; las {n} propuestas de la ciudad estaban en la boleta de: {name}.",
                        "zh": "在找提案吗？今天的决选没有提案；{n}项市政提案在“{name}”的选票上。",
                        "ar": "تبحث عن المقترحات؟ جولة الإعادة اليوم بلا مقترحات؛ كانت مقترحات المدينة الـ{n} على ورقة: {name}.",
                        "vi": "Bạn tìm các dự luật? Vòng hai hôm nay không có; {n} dự luật của thành phố nằm trên lá phiếu: {name}."},
    "show_props": {"en": "Show the propositions", "es": "Ver las propuestas", "zh": "查看提案", "ar": "اعرض المقترحات",
                   "vi": "Xem các dự luật"},
    "polls_open_in": {"en": "Polls open in {d}", "es": "Las urnas abren en {d}", "zh": "距开始投票还有 {d}",
                      "ar": "تفتح مراكز الاقتراع بعد {d}", "vi": "Mở cửa bỏ phiếu sau {d}"},
    "polls_close_in": {"en": "Polls close in {d}", "es": "Las urnas cierran en {d}", "zh": "距投票结束还有 {d}",
                       "ar": "تغلق مراكز الاقتراع بعد {d}", "vi": "Đóng cửa bỏ phiếu sau {d}"},
    "in_line": {"en": "In line by {t}? Stay in line: you can still vote.",
                "es": "¿En la fila antes de las {t}? Quédese: todavía puede votar.",
                "zh": "{t}前已排队？请继续排队，您仍可投票。",
                "ar": "في الطابور قبل {t}؟ ابقَ فيه: لا يزال بإمكانك التصويت.",
                "vi": "Đã xếp hàng trước {t}? Hãy ở lại: bạn vẫn được bỏ phiếu."},
    "polls_closed": {"en": "Polls are closed", "es": "Las urnas están cerradas", "zh": "投票已结束",
                     "ar": "أُغلقت مراكز الاقتراع", "vi": "Đã đóng cửa bỏ phiếu"},
    "in_line_closed": {"en": "If you were in line by {t}, stay in line: you can still vote.",
                       "es": "Si estaba en la fila antes de las {t}, quédese: todavía puede votar.",
                       "zh": "如果您在{t}前已排队，请继续排队，您仍可投票。",
                       "ar": "إذا كنت في الطابور قبل {t}، فابقَ فيه: لا يزال بإمكانك التصويت.",
                       "vi": "Nếu bạn đã xếp hàng trước {t}, hãy ở lại: bạn vẫn được bỏ phiếu."},
    "personalize_cta": {"en": "Make it about you: your race, your costs, your topics",
                        "es": "Hágalo personal: su contienda, sus costos, sus temas",
                        "zh": "个性化：您的选举、您的费用、您关心的话题",
                        "ar": "اجعلها تخصك: سباقك وتكاليفك ومواضيعك",
                        "vi": "Dành riêng cho bạn: cuộc bầu, chi phí và chủ đề của bạn"},
    "show_ballot": {"en": "Show my ballot", "es": "Ver mi boleta", "zh": "查看我的选票", "ar": "اعرض ورقة اقتراعي",
                    "vi": "Xem lá phiếu"},
    "browse_all": {"en": "Or browse every race and proposition", "es": "O vea todas las contiendas y propuestas",
                   "zh": "或浏览所有竞选和提案", "ar": "أو تصفّح كل السباقات والمقترحات", "vi": "Hoặc xem tất cả cuộc đua và dự luật"},
    # issue labels (same ids as pipeline.schema.ISSUES)
    "housing": {"en": "Housing & zoning", "es": "Vivienda y zonificación", "zh": "住房与分区", "ar": "الإسكان وتقسيم المناطق",
                "vi": "Nhà ở & quy hoạch"},
    "homelessness": {"en": "Homelessness", "es": "Personas sin hogar", "zh": "无家可归问题", "ar": "التشرد",
                     "vi": "Người vô gia cư"},
    "transit": {"en": "Transit & Project Connect", "es": "Transporte y Project Connect", "zh": "交通与 Project Connect",
                "ar": "النقل و Project Connect", "vi": "Giao thông & Project Connect"},
    "public_safety": {"en": "Public safety & policing", "es": "Seguridad pública y policía", "zh": "公共安全与警务",
                      "ar": "السلامة العامة والشرطة", "vi": "An ninh công cộng & cảnh sát"},
    "affordability": {"en": "Taxes, budget & affordability", "es": "Impuestos, presupuesto y costo de vida",
                      "zh": "税收、预算与生活成本", "ar": "الضرائب والميزانية وتكلفة المعيشة", "vi": "Thuế, ngân sách & chi phí sống"},
}


def ui(key: str, **kw) -> str:
    entry = UI.get(key, {})
    s = entry.get(lang()) or entry.get("en") or key
    return s.format(**kw) if kw else s


# ---------- record text translations ----------

@st.cache_data(ttl=300, show_spinner=False)
def _table(code: str) -> dict[str, str]:
    """English text -> translation, from every extras file (propositions and runoff races)."""
    out: dict[str, str] = {}
    if code == "en":
        return out
    for f in CACHE_DIR.glob("*/extras/*.json"):
        try:
            tr_ = json.loads(f.read_text()).get("translations", {})
        except (OSError, ValueError):
            continue
        en, other = tr_.get("en"), tr_.get(code)
        if not en or not other:
            continue
        for k in ("plain_english", "yes_means", "no_means", "fiscal_impact", "official_text", "office"):
            if en.get(k) and other.get(k):
                out[en[k]] = other[k]
        by_id = {c["id"]: c for c in other.get("candidates", [])}
        for c in en.get("candidates", []):
            oc = by_id.get(c["id"], {})
            for k, v in c.items():
                if k != "id" and v and oc.get(k):
                    out[v] = oc[k]
    return out


FIXED = {  # short fixed phrases from ui_shared.VOTING_INFO
    "any polling site in Travis County": {"es": "cualquier centro de votación del condado de Travis",
                                          "zh": "特拉维斯县任一投票点", "ar": "أي مركز اقتراع في مقاطعة ترافيس",
                                          "vi": "bất kỳ điểm bỏ phiếu nào trong Quận Travis"},
}


def tr(text: str | None) -> str | None:
    if not text or lang() == "en":
        return text
    if text in FIXED:
        return FIXED[text].get(lang(), text)
    return _table(lang()).get(text, text)
