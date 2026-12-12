"""'Decoded' page (owner: Z): ballot-speak vs. plain English, in your language, personalized.

Reads B's propositions plus Z's extras (cache/<eid>/extras/, built by demo/decoder_extras.py).
Language toggle, "what do you care about?" personalization, a tweet-length headline per measure,
a jargon decoder, the fine print, and what leaders said on the record (stance counts, not a poll).
"""

import html
import json
import re
from urllib.parse import urlparse

import streamlit as st

from demo.decoder_extras import LANGUAGES, TOPICS, Extras, Localized, load_extras
from pipeline.schema import CACHE_DIR, list_elections, load_election, load_proposition

# ---------- UI strings (en / es / vi / zh) ----------

T = {
    "title": {"en": "Ballot-speak, decoded", "es": "La boleta, descifrada", "vi": "Lá phiếu, giải mã",
              "zh": "选票语言，解码"},
    "tagline": {
        "en": "The ballot is written by lawyers. Here's what it actually says, in your language. Every claim cited, nothing recommended.",
        "es": "La boleta la escriben abogados. Aquí está lo que realmente dice, en su idioma. Todo con fuentes, sin recomendaciones.",
        "vi": "Lá phiếu do luật sư viết. Đây là ý nghĩa thật sự, bằng ngôn ngữ của bạn. Mọi thông tin đều có nguồn, không khuyến nghị.",
        "zh": "选票由律师撰写。这里用您的语言说明它的真正含义。每条信息都有出处，不做任何推荐。"},
    "language": {"en": "Language", "es": "Idioma", "vi": "Ngôn ngữ", "zh": "语言"},
    "personalize": {"en": "Personalize", "es": "Personalizar", "vi": "Cá nhân hóa", "zh": "个性化"},
    "care": {"en": "What do you care about?", "es": "¿Qué le importa?", "vi": "Bạn quan tâm điều gì?",
             "zh": "您关心什么？"},
    "only_mine": {"en": "Only show what matches", "es": "Mostrar solo lo que coincide",
                  "vi": "Chỉ hiện mục phù hợp", "zh": "只显示相关内容"},
    "matches": {"en": "Touches what you care about", "es": "Toca lo que le importa",
                "vi": "Liên quan đến điều bạn quan tâm", "zh": "与您关心的内容相关"},
    "hard": {"en": "Why this is hard", "es": "Por qué es difícil", "vi": "Vì sao khó hiểu", "zh": "为什么难懂"},
    "official_grade": {"en": "Official wording reads at", "es": "La redacción oficial requiere",
                       "vi": "Văn bản chính thức cần trình độ", "zh": "官方措辞阅读难度"},
    "our_grade": {"en": "Our plain English reads at", "es": "Nuestra versión sencilla requiere",
                  "vi": "Bản dễ hiểu của chúng tôi cần", "zh": "我们的白话版阅读难度"},
    "longest": {"en": "Longest single sentence on the ballot", "es": "La oración más larga de la boleta",
                "vi": "Câu dài nhất trên lá phiếu", "zh": "选票上最长的一句话"},
    "words": {"en": "words", "es": "palabras", "vi": "từ", "zh": "个英文单词"},
    "grade": {"en": "grade {g}", "es": "grado {g}", "vi": "lớp {g}", "zh": "{g}年级"},
    "tweet_label": {"en": "If this ballot question were a post", "es": "Si esta pregunta fuera una publicación",
                    "vi": "Nếu câu hỏi này là một bài đăng", "zh": "如果这道选票题是一条帖子"},
    "ballot_speak": {"en": "Ballot-speak (official wording)", "es": "Lenguaje de boleta (texto oficial)",
                     "vi": "Ngôn ngữ lá phiếu (văn bản chính thức)", "zh": "选票原文（官方措辞）"},
    "translated_note": {"en": "", "es": "Traducción de cortesía. La versión oficial en español está en votetravis.gov.",
                        "vi": "Bản dịch tham khảo. Văn bản chính thức có tại votetravis.gov.",
                        "zh": "参考译文。正式文本请见 votetravis.gov。"},
    "jargon": {"en": "Decode the jargon", "es": "Descifrar la jerga", "vi": "Giải mã thuật ngữ", "zh": "解读术语"},
    "plain": {"en": "In plain English", "es": "En palabras sencillas", "vi": "Nói đơn giản", "zh": "白话解释"},
    "yes": {"en": "A YES vote", "es": "Votar SÍ", "vi": "Bỏ phiếu THUẬN", "zh": "投赞成票"},
    "no": {"en": "A NO vote", "es": "Votar NO", "vi": "Bỏ phiếu CHỐNG", "zh": "投反对票"},
    "cost": {"en": "Cost", "es": "Costo", "vi": "Chi phí", "zh": "费用"},
    "no_cost": {"en": "No cost estimate published", "es": "No se publicó un estimado de costo",
                "vi": "Chưa có ước tính chi phí", "zh": "未公布费用估算"},
    "fine_print": {"en": "The fine print: what the wording doesn't tell you",
                   "es": "La letra pequeña: lo que la redacción no dice",
                   "vi": "Điều khoản nhỏ: những gì văn bản không nói", "zh": "细则：措辞没告诉您的事"},
    "voices": {"en": "What leaders are saying", "es": "Lo que dicen los líderes", "vi": "Các lãnh đạo nói gì",
               "zh": "领导人怎么说"},
    "voices_note": {
        "en": "Public positions we found on the record in local news and official sources, each with its quote. A count of statements, not a poll or a scorecard.",
        "es": "Posiciones públicas encontradas en noticias locales y fuentes oficiales, cada una con su cita. Es un conteo de declaraciones, no una encuesta.",
        "vi": "Lập trường công khai tìm thấy trên báo địa phương và nguồn chính thức, kèm trích dẫn. Đây là số phát biểu, không phải thăm dò.",
        "zh": "在本地新闻和官方来源中找到的公开立场，均附引文。这是发言统计，不是民调或评分。"},
    "no_voices": {"en": "No on-record positions found in the sources we searched.",
                  "es": "No encontramos posiciones públicas en las fuentes consultadas.",
                  "vi": "Không tìm thấy lập trường công khai trong các nguồn đã tìm.",
                  "zh": "在我们检索的来源中未找到公开立场。"},
    "supports": {"en": "supports", "es": "a favor", "vi": "ủng hộ", "zh": "支持"},
    "opposes": {"en": "opposes", "es": "en contra", "vi": "phản đối", "zh": "反对"},
    "mixed": {"en": "mixed", "es": "mixta", "vi": "lẫn lộn", "zh": "立场复杂"},
    "source": {"en": "Source", "es": "Fuente", "vi": "Nguồn", "zh": "来源"},
    "how": {"en": "How we decoded this", "es": "Cómo lo desciframos", "vi": "Cách chúng tôi giải mã",
            "zh": "我们如何解码"},
    "not_found": {"en": "Not found in public sources", "es": "No se encontró en fuentes públicas",
                  "vi": "Không tìm thấy trong nguồn công khai", "zh": "公开来源中未找到"},
    "footer": {
        "en": "Neutral by design: the same questions for every measure, every claim tied to a source quote that our code checked against the page. Always confirm with the official ballot at votetravis.gov.",
        "es": "Neutral por diseño: las mismas preguntas para cada medida y cada dato ligado a una cita verificada. Confirme siempre con la boleta oficial en votetravis.gov.",
        "vi": "Trung lập: cùng câu hỏi cho mọi dự luật, mỗi thông tin gắn với trích dẫn đã được kiểm tra. Hãy luôn đối chiếu với lá phiếu chính thức tại votetravis.gov.",
        "zh": "设计上保持中立：每项提案问相同的问题，每条信息都对应经过核对的引文。请以 votetravis.gov 上的正式选票为准。"},
}
TOPIC_LABELS = {
    "housing": {"es": "Vivienda y zonificación", "vi": "Nhà ở & quy hoạch", "zh": "住房与分区"},
    "homelessness": {"es": "Personas sin hogar", "vi": "Người vô gia cư", "zh": "无家可归问题"},
    "transit": {"es": "Transporte y Project Connect", "vi": "Giao thông & Project Connect", "zh": "交通与 Project Connect"},
    "public_safety": {"es": "Seguridad pública y policía", "vi": "An ninh công cộng & cảnh sát", "zh": "公共安全与警务"},
    "affordability": {"es": "Impuestos, presupuesto y costo de vida", "vi": "Thuế, ngân sách & chi phí sống",
                      "zh": "税收、预算与生活成本"},
    "parks_libraries": {"es": "Parques, bibliotecas y espacios públicos", "vi": "Công viên, thư viện & không gian công cộng",
                        "zh": "公园、图书馆与公共空间"},
    "city_hall": {"es": "Cómo funciona el gobierno municipal", "vi": "Cách chính quyền thành phố vận hành",
                  "zh": "市政府如何运作"},
}
AR = {
    "title": "لغة الاقتراع، مبسّطة", "tagline": "يكتب المحامون ورقة الاقتراع. إليك ما تقوله فعلاً، بلغتك. كل معلومة موثّقة، دون أي توصية.",
    "language": "اللغة", "personalize": "تخصيص", "care": "ما الذي يهمك؟", "only_mine": "اعرض ما يطابق فقط",
    "matches": "يتعلق بما يهمك", "hard": "لماذا يصعب الفهم", "official_grade": "النص الرسمي يتطلب مستوى",
    "our_grade": "شرحنا المبسّط يتطلب مستوى", "longest": "أطول جملة في ورقة الاقتراع", "words": "كلمة",
    "grade": "الصف {g}", "tweet_label": "لو كان هذا السؤال منشوراً", "ballot_speak": "لغة الاقتراع (النص الرسمي)",
    "translated_note": "ترجمة للاسترشاد فقط. النص الرسمي متاح على votetravis.gov.", "jargon": "فكّ المصطلحات",
    "plain": "بكلمات بسيطة", "yes": "التصويت بنعم", "no": "التصويت بلا", "cost": "التكلفة",
    "no_cost": "لم يُنشر تقدير للتكلفة", "fine_print": "التفاصيل الدقيقة: ما لا يقوله النص",
    "voices": "ماذا يقول القادة", "voices_note": "مواقف علنية وجدناها في الأخبار المحلية والمصادر الرسمية، مع اقتباس لكل منها. هذا عدّ للتصريحات، وليس استطلاعاً.",
    "no_voices": "لم نجد مواقف علنية في المصادر التي بحثنا فيها.", "supports": "يؤيد", "opposes": "يعارض",
    "mixed": "موقف مختلط", "source": "المصدر", "how": "كيف فككنا هذا", "not_found": "غير موجود في المصادر العامة",
    "footer": "محايد بالتصميم: الأسئلة نفسها لكل مقترح، وكل معلومة مرتبطة باقتباس تحققنا منه. تأكد دائماً من ورقة الاقتراع الرسمية على votetravis.gov.",
    "news": "في الأخبار", "framing": "طريقة العرض", "favorable": "إيجابي تجاه المقترح", "critical": "ناقد للمقترح",
    "neutral": "محايد", "rated": "تصنيف الوسيلة", "not_rated": "غير مصنّفة",
    "news_note": "عناوين حقيقية من وسائل إعلام محلية. «طريقة العرض» هي قراءة Claude لصياغة العنوان، وتصنيف الوسيلة من جهة مستقلة.",
}
NEWS_T = {
    "news": {"en": "In the news", "es": "En las noticias", "vi": "Trên báo chí", "zh": "新闻报道"},
    "framing": {"en": "framing", "es": "enfoque", "vi": "cách đưa tin", "zh": "报道倾向"},
    "favorable": {"en": "favorable framing", "es": "enfoque favorable", "vi": "đưa tin tích cực", "zh": "偏正面"},
    "critical": {"en": "critical framing", "es": "enfoque crítico", "vi": "đưa tin phê phán", "zh": "偏批评"},
    "neutral": {"en": "neutral framing", "es": "enfoque neutral", "vi": "đưa tin trung lập", "zh": "中立"},
    "rated": {"en": "outlet rated", "es": "medio calificado", "vi": "xếp hạng báo", "zh": "媒体评级"},
    "not_rated": {"en": "outlet not rated", "es": "medio sin calificación", "vi": "báo chưa xếp hạng", "zh": "媒体未评级"},
    "news_note": {
        "en": "Real headlines from local outlets. Framing is Claude's read of each headline's wording; outlet leanings come from an independent rater, linked.",
        "es": "Titulares reales de medios locales. El enfoque es la lectura de Claude sobre la redacción; la inclinación del medio viene de un evaluador independiente.",
        "vi": "Tiêu đề thật từ báo địa phương. Cách đưa tin là nhận định của Claude về câu chữ; khuynh hướng của báo lấy từ tổ chức đánh giá độc lập.",
        "zh": "来自本地媒体的真实标题。报道倾向是 Claude 对标题措辞的判断；媒体立场来自独立评级机构。"},
}
NEWS_T["easier"] = {"en": "{n} grade levels easier", "es": "{n} grados más fácil", "vi": "dễ hơn {n} lớp",
                    "zh": "降低 {n} 个年级", "ar": "أسهل بـ {n} صفوف"}
T.update(NEWS_T)
for k, v in AR.items():
    T[k]["ar"] = v
TOPIC_LABELS_AR = {"housing": "الإسكان وتقسيم المناطق", "homelessness": "التشرد", "transit": "النقل و Project Connect",
                   "public_safety": "السلامة العامة والشرطة", "affordability": "الضرائب والميزانية وتكلفة المعيشة",
                   "parks_libraries": "الحدائق والمكتبات والأماكن العامة", "city_hall": "كيف تعمل البلدية"}
LANG_NOTE = {
    "en": "Travis County prints ballots in English and Spanish only. About 1 in 10 Austinites is likely to prefer Spanish, "
          "and thousands more who speak Chinese, Arabic or Vietnamese don't speak English very well.",
    "es": "El condado de Travis imprime boletas solo en inglés y español. Cerca de 1 de cada 10 austinitas probablemente prefiere el español, "
          "y miles más que hablan chino, árabe o vietnamita no hablan inglés muy bien.",
    "zh": "特拉维斯县只提供英语和西班牙语选票。约十分之一的奥斯汀居民可能更习惯西班牙语，还有数千名说中文、阿拉伯语或越南语的居民英语不太流利。",
    "ar": "تطبع مقاطعة ترافيس أوراق الاقتراع بالإنجليزية والإسبانية فقط. نحو واحد من كل عشرة من سكان أوستن يفضّل الإسبانية على الأرجح، "
          "وآلاف آخرون يتحدثون الصينية أو العربية أو الفيتنامية لا يجيدون الإنجليزية جيداً.",
    "vi": "Quận Travis chỉ in lá phiếu bằng tiếng Anh và tiếng Tây Ban Nha. Khoảng 1/10 cư dân Austin có thể thích dùng tiếng Tây Ban Nha hơn, "
          "và hàng nghìn người nói tiếng Trung, Ả Rập hoặc Việt không thông thạo tiếng Anh.",
}
LANG_SOURCES = [
    ("City of Austin Language Access Plan (2024)", "https://services.austintexas.gov/edims/document.cfm?id=439733"),
    ("Travis County election order: English and Spanish", "https://votetravis.gov/wp-content/uploads/Order-Regarding-Constitutional-Amendment-Election.pdf"),
]
RATINGS_PATH = CACHE_DIR.parent / "demo" / "outlet_ratings.json"
RATINGS = json.loads(RATINGS_PATH.read_text()) if RATINGS_PATH.exists() else {}
TONE_COLOR = {"favorable": "blue", "critical": "violet", "neutral": "gray"}
STANCE_COLOR = {"supports": "blue", "opposes": "violet", "mixed": "gray"}  # neutral, matches C's YES/NO colors


def t(key: str, lang: str, **kw) -> str:
    s = T[key].get(lang) or T[key]["en"]
    return s.format(**kw) if kw else s


def topic_label(tid: str, lang: str) -> str:
    if lang == "ar":
        return TOPIC_LABELS_AR.get(tid) or TOPICS[tid]
    return TOPIC_LABELS.get(tid, {}).get(lang) or TOPICS[tid]


def rating_for(dom: str) -> dict | None:
    for d, r in RATINGS.items():
        if not d.startswith("_") and (dom == d or dom.endswith("." + d)):
            return r
    return None


def domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


# ---------- readability (Flesch-Kincaid grade, English only) ----------

def _syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups) - (1 if w.endswith("e") and not w.endswith(("le", "ee")) and len(groups) > 1 else 0)
    return max(1, n)


def fk_grade(text: str) -> float:
    sentences = max(1, len(re.findall(r"[.!?](\s|$)", text)) or 1)
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]*|\$?\d[\d,.]*", text)]
    if not words:
        return 0.0
    syl = sum(_syllables(w) if w[0].isalpha() else 2 for w in words)
    return 0.39 * len(words) / sentences + 11.8 * syl / len(words) - 15.59


def longest_sentence(text: str) -> int:
    return max((len(s.split()) for s in re.split(r"[.!?]\s", text)), default=0)


# ---------- page ----------

elections = [e for e in list_elections() if (CACHE_DIR / e / "extras").is_dir()]
if not elections:
    st.info("No decoded propositions yet. Run `uv run python -m demo.decoder_extras`.")
    st.stop()

top_l, top_r = st.columns([1, 1], vertical_alignment="bottom")
with top_r:
    lang = st.segmented_control("Language", list(LANGUAGES), format_func=LANGUAGES.get, default="en",
                                key="lang", label_visibility="collapsed") or "en"
with top_l:
    st.title(t("title", lang))
st.markdown(t("tagline", lang))
st.caption(f":material/translate: {LANG_NOTE.get(lang, LANG_NOTE['en'])} "
           + " · ".join(f"[{label}]({url})" for label, url in LANG_SOURCES))
if lang == "ar":  # right-to-left for Arabic
    st.html("<style>[data-testid='stMainBlockContainer'] [data-testid='stMarkdownContainer'],"
            "[data-testid='stMainBlockContainer'] h1,[data-testid='stMainBlockContainer'] h3{direction:rtl;text-align:right;}</style>")

eid = elections[-1] if len(elections) == 1 else st.selectbox(
    "Election", elections, format_func=lambda e: load_election(e).name)
election = load_election(eid)

# Personalization: off by default; one toggle turns it on.
pc1, pc2 = st.columns([1, 4], vertical_alignment="center")
personal = pc1.toggle(t("personalize", lang), key="personal", help="Pick topics; matching measures move to the top.")
mine: list[str] = []
only_mine = False
if personal:
    with pc2:
        mine = st.pills(t("care", lang), list(TOPICS), selection_mode="multi",
                        format_func=lambda k: topic_label(k, lang), key="topics") or []
        only_mine = st.checkbox(t("only_mine", lang), key="only_mine", disabled=not mine)

props = [(p, load_extras(eid, pid)) for pid in election.proposition_ids if (p := load_proposition(eid, pid))]
props = [(p, x) for p, x in props if x]


def matches(x: Extras) -> list:
    return [tn for tn in x.topics if tn.topic in mine]


if mine:
    props.sort(key=lambda px: -len(matches(px[1])))
    if only_mine:
        props = [px for px in props if matches(px[1])]

# Why this is hard: the readability gap, measured on the English text.
real = [p for p, _ in props if p.official_text and not p.official_text.startswith("Official ballot wording not found")]
if real:
    off = sum(fk_grade(p.official_text) for p in real) / len(real)
    plain = [p.plain_english.text for p in real if p.plain_english.text]
    ours = sum(fk_grade(s) for s in plain) / max(1, len(plain))
    longest = max(longest_sentence(p.official_text) for p in real)
    with st.container(border=True):
        st.markdown(f"**{t('hard', lang)}**")
        m1, m2, m3 = st.columns(3)
        m1.metric(t("official_grade", lang), t("grade", lang, g=round(off)))
        m2.metric(t("our_grade", lang), t("grade", lang, g=round(ours)),
                  delta=t("easier", lang, n=round(off - ours)), delta_color="normal")
        m3.metric(t("longest", lang), f"{longest} {t('words', lang)}")


def loc(x: Extras) -> Localized:
    return x.translations.get(lang) or x.translations.get("en") or Localized(tweet=x.tweet)


def tweet_card(text: str) -> None:
    st.html(f"""
<div style="border:1px solid rgba(128,128,128,.35);border-radius:16px;padding:14px 18px;margin:2px 0 6px 0;
            font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
  <div style="display:flex;align-items:center;gap:10px;margin-bottom:6px;">
    <div style="width:36px;height:36px;border-radius:50%;background:#C8553D;color:#fff;display:flex;
                align-items:center;justify-content:center;font-weight:700;">🗳</div>
    <div><b>Ballot Decoder</b> <span style="opacity:.6">@AustinDecoded · Austin, TX</span></div>
  </div>
  <div dir="{'rtl' if lang == 'ar' else 'auto'}" style="font-size:1.12rem;line-height:1.45;">{html.escape(text)}</div>
</div>""")


for p, x in props:
    L = loc(x)
    hits = matches(x)
    with st.container(border=True):
        st.subheader(p.title, icon=":material/gavel:", anchor=f"decoded-{p.id}")
        if hits:
            idx = {tn.topic: i for i, tn in enumerate(x.topics)}
            badges = " ".join(f":green-badge[{topic_label(tn.topic, lang)}]" for tn in hits)
            st.markdown(f":material/favorite: **{t('matches', lang)}:** {badges}")
            for tn in hits:
                i = idx[tn.topic]
                why = L.topic_whys[i] if i < len(L.topic_whys) else tn.why
                st.caption(f"{topic_label(tn.topic, lang)}: {why}")

        st.caption(f":material/chat: {t('tweet_label', lang)}")
        tweet_card(L.tweet)

        left, right = st.columns(2, gap="large")
        with left:
            g = fk_grade(p.official_text)
            st.caption(f":material/description: {t('ballot_speak', lang)} · "
                       f":red-badge[{t('grade', lang, g=(str(round(g)) if g < 20 else '20+'))}]")
            st.markdown(f"_{L.official_text or p.official_text}_")
            if lang != "en" and t("translated_note", lang):
                st.caption(t("translated_note", lang))
            if x.jargon:
                with st.expander(t("jargon", lang), icon=":material/translate:"):
                    for i, j in enumerate(x.jargon):
                        meaning = L.jargon_meanings[i] if i < len(L.jargon_meanings) else j.meaning
                        st.markdown(f"**“{j.term}”** → {meaning}")
        with right:
            st.caption(f":material/translate: {t('plain', lang)}")
            nf = f":gray-badge[{t('not_found', lang)}]"
            st.markdown(L.plain_english or nf)
            st.markdown(f":blue-badge[{t('yes', lang)}] {L.yes_means or nf}")
            st.markdown(f":violet-badge[{t('no', lang)}] {L.no_means or nf}")
            st.markdown(f":gray-badge[:material/payments: {t('cost', lang)}] "
                        f"{L.fiscal_impact or t('no_cost', lang)}")

        if x.fine_print:
            st.markdown(f"**:material/search: {t('fine_print', lang)}**")
            for i, f in enumerate(x.fine_print):
                text = L.fine_print[i] if i < len(L.fine_print) else f.text
                c1, c2 = st.columns([5, 1])
                c1.markdown(f"- {text}  \n  [{domain(f.url)}]({f.url})")
                with c2.popover("Quote", icon=":material/format_quote:", width="stretch"):
                    st.markdown(f"> {f.quote}")
                    st.caption(f"[{f.title or domain(f.url)}]({f.url})")

        st.markdown(f"**:material/campaign: {t('voices', lang)}**")
        if x.voices:
            counts = {s: sum(v.stance == s for v in x.voices) for s in ("supports", "opposes", "mixed")}
            total = len(x.voices)
            bar = "".join(
                f'<div style="flex:{n};background:{c};color:#fff;padding:4px 8px;font-size:.85rem;'
                f'white-space:nowrap;overflow:hidden;">{n} {html.escape(t(s, lang))}</div>'
                for s, n, c in [("supports", counts["supports"], "#3B6EA5"), ("mixed", counts["mixed"], "#8A8A8A"),
                                ("opposes", counts["opposes"], "#7A5BA6")] if n)
            st.html(f'<div style="display:flex;border-radius:999px;overflow:hidden;margin:4px 0 2px 0;">{bar}</div>')
            st.caption(t("voices_note", lang))
            cols = st.columns(min(3, total))
            for i, v in enumerate(x.voices):
                summary = L.voice_summaries[i] if i < len(L.voice_summaries) else v.summary
                with cols[i % len(cols)]:
                    with st.container(border=True):
                        st.markdown(f"**{v.speaker}** :{STANCE_COLOR[v.stance]}-badge[{t(v.stance, lang)}]")
                        if v.role:
                            st.caption(v.role)
                        st.markdown(summary)
                        with st.popover(t("source", lang), icon=":material/format_quote:"):
                            st.markdown(f"> {v.quote}")
                            st.caption(f"[{v.title or domain(v.url)}]({v.url})")
        else:
            st.caption(t("no_voices", lang))

        if x.headlines:
            st.markdown(f"**:material/newspaper: {t('news', lang)}**")
            st.caption(t("news_note", lang))
            for h in x.headlines:
                r = rating_for(h.domain)
                if r and r.get("rating") and r["rating"] != "not rated":
                    lean = (f":orange-badge[{r['outlet']}: {r['rating']}]"
                            + (f" [({r['rater']})]({r['url']})" if r.get("url") else ""))
                else:
                    lean = f":gray-badge[{(r or {}).get('outlet') or h.domain}: {t('not_rated', lang)}]"
                date = f" · {h.published[:16]}" if h.published else ""
                st.markdown(f"[{h.headline}]({h.url})  \n"
                            f":{TONE_COLOR[h.tone]}-badge[{t(h.tone, lang)}] {lean}"
                            f"<span style='opacity:.6'>{date}</span>", unsafe_allow_html=True,
                            help=h.tone_reason or None)

        with st.expander(t("how", lang), icon=":material/travel_explore:"):
            st.caption(f"Tavily search → {len(x.sources_searched)} pages read in full → Claude (claude-opus-5-5) "
                       f"drafts with exact quotes → code checks every quote against the page → Claude translates. "
                       f"Generated {x.generated_at}.")
            for s in x.sources_searched:
                st.caption(f"[{s}]({s})")

st.space("medium")
st.caption(f":material/verified: {t('footer', lang)}")
