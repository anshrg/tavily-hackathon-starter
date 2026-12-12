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
from demo.runoff_extras import load_race_extras
from demo.turnout import live_or_cached
from pipeline.schema import CACHE_DIR, ISSUES, list_elections, load_candidate, load_election, load_proposition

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

FORYOU_T = {
    "title": {"en": "Decoded, for you", "es": "Descifrado, para usted", "zh": "为您解码", "ar": "مبسّط من أجلك",
              "vi": "Giải mã cho bạn"},
    "tagline": {"en": "Tell us a little about you. We'll show your race today, what each proposition costs your home, and what touches the issues you care about. Every claim cited, nothing recommended.",
                "es": "Cuéntenos un poco sobre usted. Le mostramos su contienda de hoy, cuánto le cuesta cada propuesta a su vivienda y lo que toca los temas que le importan. Todo con fuente, nada recomendado.",
                "zh": "告诉我们一点您的情况。我们会显示您今天的选举、每项提案对您房屋的费用，以及与您关心的议题相关的内容。每条信息都有出处，不做任何推荐。",
                "ar": "أخبرنا قليلاً عنك. سنعرض سباقك اليوم، وكم يكلف كل مقترح منزلك، وما يمس القضايا التي تهمك. كل معلومة موثّقة، ولا توصيات.",
                "vi": "Cho chúng tôi biết đôi chút về bạn. Chúng tôi sẽ hiển thị cuộc bầu của bạn hôm nay, mỗi dự luật tốn bao nhiêu cho nhà bạn, và những gì liên quan vấn đề bạn quan tâm. Mọi thông tin có nguồn, không khuyến nghị."},
    "about_you": {"en": "About you", "es": "Sobre usted", "zh": "关于您", "ar": "عنك", "vi": "Về bạn"},
    "never_rec": {"en": "Stays on this page and is never saved. We use it to filter, never to recommend a vote.",
                  "es": "Se queda en esta página y no se guarda. Solo sirve para filtrar, nunca para recomendar un voto.",
                  "zh": "仅在本页面使用，不会保存。只用于筛选，绝不用于推荐投票。",
                  "ar": "تبقى في هذه الصفحة ولا تُحفظ. نستخدمها للتصفية فقط، ولا نوصي بأي تصويت.",
                  "vi": "Chỉ dùng trên trang này và không được lưu. Chỉ để lọc, không bao giờ để khuyến nghị cách bầu."},
    "your_race": {"en": "Your race today", "es": "Su contienda de hoy", "zh": "您今天的选举", "ar": "سباقك اليوم",
                  "vi": "Cuộc bầu của bạn hôm nay"},
    "pick_district": {"en": "Pick your district or type your address above to see your race. Today's runoffs are in Districts 1, 3 and 5.",
                      "es": "Elija su distrito o escriba su dirección arriba para ver su contienda. Hoy hay segunda vuelta en los distritos 1, 3 y 5.",
                      "zh": "请在上方选择选区或输入地址以查看您的选举。今天的决选在第1、3、5区。",
                      "ar": "اختر دائرتك أو اكتب عنوانك أعلاه لترى سباقك. جولات الإعادة اليوم في الدوائر 1 و3 و5.",
                      "vi": "Chọn quận hoặc nhập địa chỉ ở trên để xem cuộc bầu của bạn. Vòng hai hôm nay ở Quận 1, 3 và 5."},
    "props_for_you": {"en": "The Nov 3 propositions, for you", "es": "Las propuestas del 3 de nov., para usted",
                      "zh": "11月3日的提案与您", "ar": "مقترحات 3 نوفمبر، من أجلك", "vi": "Các dự luật ngày 3/11, dành cho bạn"},
    "props_for_you_note": {"en": "Already decided in November; here's what they mean for you. Full wording and sources are on Your ballot.",
                           "es": "Ya se decidieron en noviembre; esto es lo que significan para usted. El texto completo y las fuentes están en Su boleta.",
                           "zh": "已于11月表决；以下是它们对您的影响。完整措辞和来源见“您的选票”。",
                           "ar": "حُسمت في نوفمبر؛ إليك ما تعنيه لك. النص الكامل والمصادر في صفحة «ورقة اقتراعك».",
                           "vi": "Đã được quyết định vào tháng 11; đây là ý nghĩa với bạn. Toàn văn và nguồn ở trang Lá phiếu của bạn."},
    "no_topic_props": {"en": "None of the propositions touch the topics you picked.",
                       "es": "Ninguna propuesta toca los temas que eligió.", "zh": "没有提案涉及您选择的话题。",
                       "ar": "لا يتعلق أي مقترح بالمواضيع التي اخترتها.", "vi": "Không dự luật nào liên quan chủ đề bạn chọn."},
}
for k, v in FORYOU_T.items():
    T[k] = v


from i18n import lang as _current_lang

lang = _current_lang()
st.title(t("title", lang))
st.markdown(t("tagline", lang))
if lang != "en":
    st.caption(f":material/translate: {LANG_NOTE.get(lang, LANG_NOTE['en'])} "
               + " · ".join(f"[{label}]({url})" for label, url in LANG_SOURCES))

prop_eids = [e for e in elections if any((CACHE_DIR / e / "extras").glob("prop-*.json"))]
runoff_eids = [e for e in elections if any((CACHE_DIR / e / "extras").glob("race-*.json"))]
eid = prop_eids[-1] if prop_eids else None
election = load_election(eid) if eid else None

# Personalization: off by default; one toggle turns it on. Nothing here recommends a vote.
PERS_T = {
    "district": {"en": "Your council district", "es": "Su distrito", "zh": "您的选区", "ar": "دائرتك", "vi": "Quận của bạn"},
    "not_sure": {"en": "Not sure", "es": "No sé", "zh": "不确定", "ar": "لست متأكداً", "vi": "Không chắc"},
    "address": {"en": "…or your street address", "es": "…o su dirección", "zh": "…或您的街道地址", "ar": "…أو عنوانك",
                "vi": "…hoặc địa chỉ của bạn"},
    "own_rent": {"en": "Your home", "es": "Su vivienda", "zh": "您的住房", "ar": "منزلك", "vi": "Nhà của bạn"},
    "own": {"en": "I own", "es": "Soy dueño", "zh": "自有", "ar": "أملك", "vi": "Nhà riêng"},
    "rent": {"en": "I rent", "es": "Alquilo", "zh": "租房", "ar": "أستأجر", "vi": "Thuê nhà"},
    "value": {"en": "Home value ($)", "es": "Valor de la vivienda ($)", "zh": "房屋估值（美元）", "ar": "قيمة المنزل ($)",
              "vi": "Giá trị nhà ($)"},
    "for_you": {"en": "Your ballot, personalized", "es": "Su boleta, personalizada", "zh": "您的个性化选票",
                "ar": "ورقة اقتراعك المخصصة", "vi": "Lá phiếu dành cho bạn"},
    "race_today": {"en": "On your ballot today", "es": "En su boleta hoy", "zh": "您今天的选票", "ar": "على ورقة اقتراعك اليوم",
                   "vi": "Trên lá phiếu của bạn hôm nay"},
    "no_race": {"en": "District {d} has no council runoff today.", "es": "El distrito {d} no tiene segunda vuelta hoy.",
                "zh": "第{d}区今天没有市议会决选。", "ar": "لا توجد جولة إعادة لمجلس المدينة في الدائرة {d} اليوم.",
                "vi": "Quận {d} không có bầu cử vòng hai hôm nay."},
    "your_cost": {"en": "Est. max cost for your home", "es": "Costo máx. estimado para su vivienda", "zh": "您房屋的估计最高费用",
                  "ar": "أقصى تكلفة تقديرية لمنزلك", "vi": "Chi phí tối đa ước tính cho nhà bạn"},
    "per_year": {"en": "a year", "es": "al año", "zh": "每年", "ar": "سنوياً", "vi": "mỗi năm"},
    "cost_note": {"en": "The City's official figure is per $100,000 of home value; we scale it to yours. Your bill also depends on your exemptions.",
                  "es": "La cifra oficial de la ciudad es por cada $100,000 de valor; la ajustamos al suyo. Su factura también depende de sus exenciones.",
                  "zh": "市政府官方数字以每10万美元房屋价值计算，我们按您的房屋价值换算。实际税单还取决于您的豁免。",
                  "ar": "الرقم الرسمي للمدينة لكل 100,000 دولار من قيمة المنزل، ونحسبه حسب قيمة منزلك. فاتورتك تعتمد أيضاً على الإعفاءات.",
                  "vi": "Con số chính thức của thành phố tính trên mỗi $100.000 giá trị nhà; chúng tôi quy đổi theo nhà bạn. Hóa đơn còn tùy vào các khoản miễn giảm."},
    "renter_note": {"en": "Renters don't get a property tax bill, but landlords' costs can affect rent.",
                    "es": "Los inquilinos no reciben factura de impuestos, pero los costos del propietario pueden afectar la renta.",
                    "zh": "租房者不直接缴纳房产税，但房东的成本可能影响房租。",
                    "ar": "لا يدفع المستأجرون فاتورة ضريبة العقار مباشرة، لكن تكاليف المالك قد تؤثر على الإيجار.",
                    "vi": "Người thuê nhà không nhận hóa đơn thuế nhà đất, nhưng chi phí của chủ nhà có thể ảnh hưởng tiền thuê."},
    "topic_props": {"en": "Propositions on your topics", "es": "Propuestas sobre sus temas", "zh": "与您关心的话题相关的提案",
                    "ar": "مقترحات تتعلق باهتماماتك", "vi": "Dự luật liên quan chủ đề của bạn"},
}
for k, v in PERS_T.items():
    T[k] = v


PER_100K = re.compile(r"\$100,000.*?…\s*\$([\d.,]+)")


def per_100k(p) -> tuple[float, object] | None:
    """The City's 'max annual increase on a $100,000 homestead' figure, from a verified quote."""
    for c in p.fiscal_impact.citations:
        if (m := PER_100K.search(c.quote)):
            return float(m.group(1).replace(",", "")), c
    return None


personal = True
only_mine = False
turnout_slot = st.container()  # filled with the live turnout panel further down (owner: Z)
with st.container(border=True):
    st.markdown(f"**:material/person: {t('about_you', lang)}**")
    d1, d2, d3 = st.columns([1, 2, 2])
    dchoice = d1.selectbox(t("district", lang), [None] + list(range(1, 11)),
                           format_func=lambda d: t("not_sure", lang) if d is None else f"District {d}", key="my_d")
    if "my_addr" not in st.session_state and st.session_state.get("prefill_address"):
        st.session_state["my_addr"] = st.session_state["prefill_address"]
    addr = d2.text_input(t("address", lang), key="my_addr", placeholder="301 W 2nd St, Austin, TX")
    my_district: int | None = dchoice
    if addr.strip():
        try:
            from geo import council_district
            found, msg = council_district(addr)
            d2.caption(msg)
            my_district = found or my_district
        except ImportError:
            pass
    tenure = d3.segmented_control(t("own_rent", lang), ["own", "rent"], format_func=lambda k: t(k, lang),
                                  key="tenure")
    home_value: int | None = None
    if tenure == "own":
        home_value = d3.number_input(t("value", lang), min_value=50_000, max_value=5_000_000, value=450_000,
                                     step=25_000, key="home_value")
    mine: list[str] = st.pills(t("care", lang), list(TOPICS), selection_mode="multi",
                               format_func=lambda k: topic_label(k, lang), key="topics") or []
    st.caption(t("never_rec", lang))


# ---------- instant summary: shows the effect of "About you" right under it ----------

SUM_T = {
    "showing": {"en": "Showing", "es": "Mostrando", "zh": "当前显示", "ar": "المعروض", "vi": "Đang hiển thị"},
    "nothing_yet": {"en": "Pick your district, your home or a topic above, and this page narrows to you.",
                    "es": "Elija su distrito, su vivienda o un tema arriba y esta página se ajusta a usted.",
                    "zh": "在上方选择您的选区、住房或话题，本页会只显示与您相关的内容。",
                    "ar": "اختر دائرتك أو منزلك أو موضوعاً أعلاه، وستعرض الصفحة ما يخصك.",
                    "vi": "Chọn quận, nhà hoặc chủ đề ở trên, trang sẽ thu gọn theo bạn."},
    "your_home": {"en": "your ${v:,} home", "es": "su vivienda de ${v:,}", "zh": "您价值${v:,}的房屋",
                  "ar": "منزلك بقيمة ${v:,}", "vi": "nhà ${v:,} của bạn"},
    "renter": {"en": "renter", "es": "inquilino", "zh": "租房者", "ar": "مستأجر", "vi": "người thuê nhà"},
    "n_props": {"en": "{n} of {total} propositions touch your topics", "es": "{n} de {total} propuestas tocan sus temas",
                "zh": "{total}项提案中有{n}项与您的话题相关", "ar": "{n} من {total} مقترحات تتعلق بمواضيعك",
                "vi": "{n} trên {total} dự luật liên quan chủ đề của bạn"},
    "props_tab_n": {"en": "Propositions on your topics ({n} of {total})", "es": "Propuestas sobre sus temas ({n} de {total})",
                    "zh": "与您话题相关的提案（{total}项中{n}项）", "ar": "مقترحات تخص مواضيعك ({n} من {total})",
                    "vi": "Dự luật theo chủ đề của bạn ({n}/{total})"},
    "props_tab_all": {"en": "Nov 3 propositions ({n})", "es": "Propuestas del 3 de nov. ({n})", "zh": "11月3日提案（{n}）",
                      "ar": "مقترحات 3 نوفمبر ({n})", "vi": "Dự luật ngày 3/11 ({n})"},
    "jump": {"en": "Jump to", "es": "Ir a", "zh": "跳转到", "ar": "انتقل إلى", "vi": "Đi tới"},
    "live_turnout_link": {"en": "Live turnout", "es": "Participación en vivo", "zh": "实时投票率", "ar": "المشاركة مباشرة",
                          "vi": "Tỷ lệ đi bầu trực tiếp"},
    "cost_line": {"en": "Est. max yearly cost of each bond for your home", "es": "Costo anual máx. estimado de cada bono para su vivienda",
                  "zh": "每项债券对您房屋的估计最高年费用", "ar": "أقصى تكلفة سنوية تقديرية لكل سند على منزلك",
                  "vi": "Chi phí tối đa mỗi năm của từng trái phiếu cho nhà bạn"},
}
for k, v in SUM_T.items():
    T[k] = v


def short(title: str) -> str:
    return title.split(":")[0]


with st.container(border=True):
    bits = []
    if my_district:
        bits.append(f"District {my_district}")
    bits += [topic_label(k, lang) for k in mine]
    if home_value:
        bits.append(t("your_home", lang, v=home_value))
    elif tenure == "rent":
        bits.append(t("renter", lang))
    if not bits:
        st.markdown(f":material/arrow_upward: {t('nothing_yet', lang)}")
    else:
        st.markdown(f"**:material/filter_alt: {t('showing', lang)}:** " + " · ".join(f":blue-badge[{b}]" for b in bits))
    if my_district and runoff_eids:
        rel_ = load_election(runoff_eids[-1])
        race_ = next((r for r in rel_.races if r.id == f"council-d{my_district}"), None)
        if race_:
            st.markdown(f":material/how_to_vote: **{t('race_today', lang)}:** "
                        f"{race_.office}: **{' vs. '.join(race_.candidate_names)}**")
        else:
            st.markdown(f":material/info: {t('no_race', lang, d=my_district)}")
    if eid and (mine or home_value):
        plist = [(pid, pr) for pid in election.proposition_ids if (pr := load_proposition(eid, pid))]
        if mine:
            hits = [(pid, pr) for pid, pr in plist
                    if (x_ := load_extras(eid, pid)) and any(tn.topic in mine for tn in x_.topics)]
            st.markdown(f":material/favorite: **{t('n_props', lang, n=len(hits), total=len(plist))}**"
                        + (": " + " · ".join(short(pr.title) for pid, pr in hits) if hits else ""))
        if home_value:
            costs = [(pid, pr, f[0] * home_value / 100_000) for pid, pr in plist if (f := per_100k(pr))]
            if costs:
                st.markdown(f":material/payments: **{t('cost_line', lang)}:** "
                            + " · ".join(f"{short(pr.title)} **${c:,.2f}**" for pid, pr, c in costs))

# ---------- today's runoff ----------

RUNOFF_T = {
    "runoff_tab": {"en": "Today's runoff", "es": "Segunda vuelta de hoy", "zh": "今天的决选", "ar": "جولة الإعادة اليوم",
                   "vi": "Bầu cử vòng hai hôm nay"},
    "props_tab": {"en": "Nov 3 propositions", "es": "Propuestas del 3 de nov.", "zh": "11月3日提案", "ar": "مقترحات 3 نوفمبر",
                  "vi": "Dự luật ngày 3/11"},
    "polls_today": {"en": "Polls are open today, 7 AM – 7 PM, at any Travis County polling site. Bring an accepted photo ID.",
                    "es": "Las urnas están abiertas hoy de 7 AM a 7 PM en cualquier centro de votación del condado de Travis. Traiga una identificación con foto aceptada.",
                    "zh": "今天投票时间为上午7点至晚上7点，可在特拉维斯县任一投票点投票。请携带认可的带照片证件。",
                    "ar": "مراكز الاقتراع مفتوحة اليوم من 7 صباحاً حتى 7 مساءً في أي مركز اقتراع في مقاطعة ترافيس. أحضر هوية معتمدة بصورة.",
                    "vi": "Hôm nay các điểm bỏ phiếu mở cửa từ 7 giờ sáng đến 7 giờ tối, tại bất kỳ điểm nào trong Quận Travis. Hãy mang giấy tờ tùy thân có ảnh hợp lệ."},
    "turnout": {"en": "Runoffs are decided by very few people: in Austin's last council runoff, just 8,598 people voted, 73% fewer than in November.",
                "es": "Las segundas vueltas las deciden muy pocas personas: en la última de Austin votaron solo 8,598 personas, 73% menos que en noviembre.",
                "zh": "决选往往由极少数人决定：奥斯汀上一次市议会决选只有8,598人投票，比11月少了73%。",
                "ar": "يحسم عدد قليل جداً من الناخبين جولات الإعادة: في آخر جولة إعادة لمجلس مدينة أوستن صوّت 8,598 شخصاً فقط، أي أقل بنسبة 73% من نوفمبر.",
                "vi": "Vòng hai do rất ít người quyết định: lần bầu vòng hai hội đồng thành phố gần nhất ở Austin chỉ có 8.598 người đi bầu, ít hơn 73% so với tháng 11."},
    "which": {"en": "Only Districts 1, 3 and 5 vote today. Not sure of your district? Look it up on Your ballot.",
              "es": "Hoy solo votan los distritos 1, 3 y 5. ¿No sabe su distrito? Búsquelo en Su boleta.",
              "zh": "今天只有第1、3、5区投票。不确定自己的选区？请在“您的选票”页面查询。",
              "ar": "تصوّت اليوم الدوائر 1 و3 و5 فقط. لست متأكداً من دائرتك؟ ابحث عنها في صفحة «ورقة اقتراعك».",
              "vi": "Hôm nay chỉ Quận 1, 3 và 5 bỏ phiếu. Không chắc quận của bạn? Tra cứu ở trang Lá phiếu của bạn."},
    "background": {"en": "Background", "es": "Trayectoria", "zh": "背景", "ar": "الخلفية", "vi": "Lý lịch"},
    "endorsements": {"en": "Endorsements", "es": "Respaldos", "zh": "背书", "ar": "التأييدات", "vi": "Ủng hộ chính thức"},
    "you_care": {"en": "you care about this", "es": "le importa", "zh": "您关心", "ar": "يهمك", "vi": "bạn quan tâm"},
    "on_record": {"en": "on the record about", "es": "declaraciones públicas sobre", "zh": "公开表态：", "ar": "تصريحات علنية بشأن",
                  "vi": "phát biểu công khai về"},
    "about": {"en": "about", "es": "sobre", "zh": "关于", "ar": "بشأن", "vi": "về"},
    "race_how": {"en": "Positions come from the candidates' own sites, questionnaires and local reporting, each quote checked against its page. Both candidates get the same questions. Listed alphabetically.",
                 "es": "Las posiciones vienen de los sitios de los candidatos, cuestionarios y prensa local; cada cita se verificó. Ambos reciben las mismas preguntas. En orden alfabético.",
                 "zh": "立场来自候选人网站、问卷和本地报道，每条引文均已核对。两位候选人回答相同的问题，按字母顺序排列。",
                 "ar": "المواقف مأخوذة من مواقع المرشحين واستبياناتهم والتغطية المحلية، وتم التحقق من كل اقتباس. يُسأل المرشحان الأسئلة نفسها، ومرتبان أبجدياً.",
                 "vi": "Lập trường lấy từ trang web, bảng hỏi của ứng viên và báo địa phương; mọi trích dẫn đều được kiểm tra. Cả hai ứng viên được hỏi cùng câu hỏi, xếp theo bảng chữ cái."},
}
for k, v in RUNOFF_T.items():
    T[k] = v


def quote_popover(ct, key: str) -> None:
    if ct.citations:
        with st.popover(t("source", lang), icon=":material/format_quote:"):
            for c in ct.citations:
                st.markdown(f"> {c.quote}")
                st.caption(f"[{c.title or domain(c.url)}]({c.url})")



# ---------- live turnout ----------

TURNOUT_T = {
    "live_title": {"en": "Live turnout", "es": "Participación en vivo", "zh": "实时投票率", "ar": "نسبة المشاركة مباشرة",
                   "vi": "Tỷ lệ đi bầu trực tiếp"},
    "live": {"en": "LIVE", "es": "EN VIVO", "zh": "直播", "ar": "مباشر", "vi": "TRỰC TIẾP"},
    "snapshot": {"en": "saved snapshot", "es": "copia guardada", "zh": "已保存的快照", "ar": "نسخة محفوظة", "vi": "bản lưu"},
    "updated": {"en": "county update", "es": "actualización del condado", "zh": "县政府更新", "ar": "تحديث المقاطعة",
                "vi": "quận cập nhật"},
    "have_voted": {"en": "have voted", "es": "han votado", "zh": "人已投票", "ar": "صوّتوا", "vi": "người đã bỏ phiếu"},
    "of_reg": {"en": "of {r:,} registered voters", "es": "de {r:,} votantes registrados", "zh": "占{r:,}名登记选民",
               "ar": "من {r:,} ناخباً مسجلاً", "vi": "trên {r:,} cử tri đã đăng ký"},
    "one_in": {"en": "About 1 in {n} registered voters is deciding today's runoffs.",
               "es": "Cerca de 1 de cada {n} votantes registrados está decidiendo las segundas vueltas de hoy.",
               "zh": "大约每{n}名登记选民中只有1人在决定今天的决选结果。",
               "ar": "نحو واحد من كل {n} ناخبين مسجلين يحسم جولات الإعادة اليوم.",
               "vi": "Khoảng 1 trên {n} cử tri đã đăng ký đang quyết định các cuộc bầu vòng hai hôm nay."},
    "per100": {"en": "Out of every 100 registered voters", "es": "De cada 100 votantes registrados", "zh": "每100名登记选民中",
               "ar": "من كل 100 ناخب مسجل", "vi": "Trong mỗi 100 cử tri đã đăng ký"},
    "voted": {"en": "voted", "es": "votaron", "zh": "已投票", "ar": "صوّتوا", "vi": "đã bỏ phiếu"},
    "by_day": {"en": "Votes by day", "es": "Votos por día", "zh": "每日投票数", "ar": "الأصوات يومياً", "vi": "Số phiếu theo ngày"},
    "by_hour": {"en": "Today, hour by hour", "es": "Hoy, hora por hora", "zh": "今天每小时", "ar": "اليوم ساعة بساعة",
                "vi": "Hôm nay, theo từng giờ"},
    "votes": {"en": "Votes", "es": "Votos", "zh": "票数", "ar": "الأصوات", "vi": "Số phiếu"},
    "turnout_note": {"en": "Unofficial turnout from Travis County Elections, for the whole county runoff (Austin Districts 1, 3 and 5, plus Pflugerville and Manor). Refreshes every 2 minutes; numbers can change.",
                     "es": "Participación no oficial de Elecciones del Condado de Travis, para toda la segunda vuelta del condado (distritos 1, 3 y 5 de Austin, Pflugerville y Manor). Se actualiza cada 2 minutos.",
                     "zh": "特拉维斯县选举办公室的非官方投票数据，涵盖全县决选（奥斯汀第1、3、5区及Pflugerville和Manor）。每2分钟刷新，数字可能变动。",
                     "ar": "بيانات مشاركة غير رسمية من إدارة انتخابات مقاطعة ترافيس لكامل جولة الإعادة (دوائر أوستن 1 و3 و5 وبفلوغرفيل ومانور). تُحدّث كل دقيقتين.",
                     "vi": "Số liệu không chính thức từ Văn phòng Bầu cử Quận Travis cho toàn bộ cuộc bầu vòng hai (Quận 1, 3, 5 của Austin, Pflugerville và Manor). Cập nhật mỗi 2 phút."},
    "by_day_hour": {"en": "Turnout by day and by hour", "es": "Participación por día y por hora", "zh": "按日和按小时的投票情况",
                    "ar": "المشاركة يومياً وكل ساعة", "vi": "Tỷ lệ đi bầu theo ngày và giờ"},
    "table": {"en": "Show the numbers", "es": "Ver los números", "zh": "查看数据", "ar": "اعرض الأرقام", "vi": "Xem số liệu"},
}
for k, v in TURNOUT_T.items():
    T[k] = v
ACCENT = "#C8553D"  # the app's brand accent (also the tweet-card avatar)


@st.cache_data(ttl=60, show_spinner=False)
def _turnout(reid: str, date: str):
    return live_or_cached(reid, date)


@st.fragment(run_every=120)
def turnout_panel(reid: str, date: str) -> None:
    import altair as alt
    import pandas as pd

    data, is_live = _turnout(reid, date)
    if not data or not data.get("registered"):
        return
    st.html('<div id="live-turnout"></div>')
    total, reg = data["total"], data["registered"]
    pct = 100 * total / reg
    with st.container(border=True):
        badge = (f'<span style="background:{ACCENT};color:#fff;border-radius:999px;padding:2px 10px;font-size:.8rem;'
                 f'font-weight:700;letter-spacing:.04em;">● {t("live", lang)}</span>' if is_live else
                 f'<span style="opacity:.7;font-size:.85rem;">{t("snapshot", lang)}</span>')
        st.html(f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">'
                f'<span style="font-size:1.25rem;font-weight:600;">{t("live_title", lang)}</span>{badge}'
                f'<span style="opacity:.6;font-size:.85rem;">{t("updated", lang)}: {data["refreshed"]}</span></div>')
        left, right = st.columns([2, 3], gap="large")
        with left:
            st.html(f'<div style="font-size:3.2rem;font-weight:700;line-height:1;">{total:,}</div>'
                    f'<div style="font-size:1.05rem;margin-top:4px;">{t("have_voted", lang)} · '
                    f'<b>{pct:.1f}%</b> {t("of_reg", lang, r=reg)}</div>')
            st.markdown(f"**{t('one_in', lang, n=round(reg / total))}**")
        with right:
            filled = max(1, round(pct))
            dots = "".join(
                f'<span style="width:14px;height:14px;border-radius:50%;display:inline-block;'
                f'{"background:" + ACCENT if i < filled else "border:1.5px solid rgba(128,128,128,.45)"};"></span>'
                for i in range(100))
            st.html(f'<div style="font-size:.9rem;opacity:.8;margin-bottom:6px;">{t("per100", lang)}: '
                    f'<b style="color:inherit">{filled} {t("voted", lang)}</b></div>'
                    f'<div role="img" aria-label="{filled} of 100 registered voters have voted" '
                    f'style="display:grid;grid-template-columns:repeat(20,14px);gap:5px;">{dots}</div>')
        chart_box = st.expander(t("by_day_hour", lang), icon=":material/bar_chart:")
        c1, c2 = chart_box.columns(2, gap="large")
        votes = t("votes", lang)
        day_df = pd.DataFrame(data["by_day"]).rename(columns={"total": votes})
        bar = dict(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=ACCENT)
        with c1:
            st.caption(t("by_day", lang))
            st.altair_chart(alt.Chart(day_df).mark_bar(**bar).encode(
                x=alt.X("day:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y(f"{votes}:Q", title=None),
                tooltip=[alt.Tooltip("day:N", title=""), alt.Tooltip(f"{votes}:Q", format=",")],
            ).properties(height=220), use_container_width=True)
        if data.get("today_hourly"):
            hour_df = pd.DataFrame(data["today_hourly"]).rename(columns={"checkins": votes})
            with c2:
                st.caption(t("by_hour", lang))
                st.altair_chart(alt.Chart(hour_df).mark_bar(**bar).encode(
                    x=alt.X("hour:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y(f"{votes}:Q", title=None),
                    tooltip=[alt.Tooltip("hour:N", title=""), alt.Tooltip(f"{votes}:Q", format=",")],
                ).properties(height=220), use_container_width=True)
        st.caption(f"{t('turnout_note', lang)} [Travis County Elections]({data['source']})")
        with chart_box:
            st.caption(t("table", lang))
            st.dataframe(day_df, hide_index=True)
            if data.get("today_hourly"):
                st.dataframe(hour_df, hide_index=True)


def render_runoff(reid: str) -> None:
    rel = load_election(reid)
    if not my_district:
        st.info(t("pick_district", lang), icon=":material/home_pin:")
        return
    races = [r for r in rel.races if r.id == f"council-d{my_district}"]
    if not races:
        st.info(t("no_race", lang, d=my_district), icon=":material/info:")
        return
    st.success(t("polls_today", lang), icon=":material/how_to_vote:")
    for race in races:
        rx = load_race_extras(reid, race.id)
        cands = [c for cid in race.candidate_ids if (c := load_candidate(reid, cid))]
        if not rx or not cands:
            continue
        RL = rx.translations.get(lang) or rx.translations["en"]
        loc_c = {c.id: c for c in RL.candidates}
        with st.container(border=True):
            st.subheader(RL.office or race.office, icon=":material/account_balance:", anchor=f"decoded-{race.id}")
            st.caption(t("race_how", lang))
            cols = st.columns(len(cands), gap="large")
            for col, c in zip(cols, cands):
                lc = loc_c.get(c.id)
                with col:
                    st.markdown(f"### {c.name}")
                    st.caption(t("background", lang))
                    st.markdown((lc.background if lc else None) or c.background.text
                                or f":gray-badge[{t('not_found', lang)}]")
                    quote_popover(c.background, f"{c.id}-bg")
            issues = list(ISSUES)
            if any(i in mine for i in issues):
                issues = [i for i in issues if i in mine]
            for issue in issues:
                star = f" :green-badge[:material/favorite: {t('you_care', lang)}]" if issue in mine else ""
                st.markdown(f":orange-badge[{topic_label(issue, lang)}]{star}")
                cols = st.columns(len(cands), gap="large")
                for col, c in zip(cols, cands):
                    pos = next(s.position for s in c.stances if s.issue == issue)
                    lc = loc_c.get(c.id)
                    text = (getattr(lc, issue) if lc else None) or pos.text
                    with col:
                        st.markdown(text or f":gray-badge[{t('not_found', lang)}]")
                        quote_popover(pos, f"{c.id}-{issue}")
            if not only_mine:
                st.markdown(f":orange-badge[{t('endorsements', lang)}]")
                cols = st.columns(len(cands), gap="large")
                for col, c in zip(cols, cands):
                    lc = loc_c.get(c.id)
                    with col:
                        st.markdown((lc.endorsements if lc else None) or c.endorsements.text
                                    or f":gray-badge[{t('not_found', lang)}]")
                        quote_popover(c.endorsements, f"{c.id}-end")

            # What leaders are saying, per candidate (same rules for both).
            st.markdown(f"**:material/campaign: {t('voices', lang)}**")
            if rx.voices:
                st.caption(t("voices_note", lang))
                cols = st.columns(len(cands), gap="large")
                for col, c in zip(cols, cands):
                    vs = [(i, v) for i, v in enumerate(rx.voices) if v.candidate == c.name]
                    with col:
                        counts = {s: sum(v.stance == s for _, v in vs) for s in ("supports", "mixed", "opposes")}
                        summary = " · ".join(f"{n} {t(s, lang)}" for s, n in counts.items() if n)
                        st.markdown(f"{len(vs)} {t('on_record', lang)} **{c.name}**" + (f" ({summary})" if summary else ""))
                        for i, v in vs:
                            s_text = RL.voice_summaries[i] if i < len(RL.voice_summaries) else v.summary
                            with st.container(border=True):
                                st.markdown(f"**{v.speaker}** :{STANCE_COLOR[v.stance]}-badge[{t(v.stance, lang)}]")
                                if v.role:
                                    st.caption(v.role)
                                st.markdown(s_text)
                                with st.popover(t("source", lang), icon=":material/format_quote:"):
                                    st.markdown(f"> {v.quote}")
                                    st.caption(f"[{v.title or domain(v.url)}]({v.url})")
            else:
                st.caption(t("no_voices", lang))

            if rx.headlines:
                st.markdown(f"**:material/newspaper: {t('news', lang)}**")
                st.caption(t("news_note", lang))
                for h in rx.headlines:
                    r = rating_for(h.domain)
                    if r and r.get("rating") and r["rating"] != "not rated":
                        lean = (f":orange-badge[{r['outlet']}: {r['rating']}]"
                                + (f" [({r['rater']})]({r['url']})" if r.get("url") else ""))
                    else:
                        lean = f":gray-badge[{(r or {}).get('outlet') or h.domain}: {t('not_rated', lang)}]"
                    about = f" {t('about', lang)} {h.subject}" if h.subject else ""
                    date = f" · {h.published[:16]}" if h.published else ""
                    st.markdown(f"[{h.headline}]({h.url})  \n:{TONE_COLOR[h.tone]}-badge[{t(h.tone, lang)}{about}] {lean}"
                                f"<span style='opacity:.6'>{date}</span>", unsafe_allow_html=True,
                                help=h.tone_reason or None)
            with st.expander(t("how", lang), icon=":material/travel_explore:"):
                st.caption(f"Tavily search (same queries for both candidates) → {len(rx.sources_searched)} pages read → "
                           f"Claude (claude-opus-5-5) lists on-record statements with exact quotes → code checks every "
                           f"quote against the page → Claude translates the verified English. Generated {rx.generated_at}.")
                for u in rx.sources_searched:
                    st.caption(f"[{u}]({u})")


def _n_props() -> tuple[int, int]:
    pids = election.proposition_ids if election else []
    if not mine:
        return len(pids), len(pids)
    hit = sum(1 for pid in pids if (x_ := load_extras(eid, pid)) and any(tn.topic in mine for tn in x_.topics))
    return hit, len(pids)


with turnout_slot:
    for reid in runoff_eids[-1:]:
        turnout_panel(reid, load_election(reid).date)

_hit, _total = _n_props()
race_label = t("your_race", lang) + (f" · District {my_district}" if my_district else "")
props_label = t("props_tab_n", lang, n=_hit, total=_total) if mine else t("props_tab_all", lang, n=_total)
tab_props, tab_race = st.tabs([f":material/gavel: {props_label}", f":material/how_to_vote: {race_label}"])
with tab_race:
    for reid in runoff_eids[-1:]:
        render_runoff(reid)
with tab_props:
    st.caption(t("props_for_you_note", lang))
    props = [(p, load_extras(eid, pid)) for pid in (election.proposition_ids if election else [])
             if (p := load_proposition(eid, pid))]
    props = [(p, x) for p, x in props if x]


    def matches(x: Extras) -> list:
        return [tn for tn in x.topics if tn.topic in mine]


    if mine:
        props = [px for px in props if matches(px[1])]
        if not props:
            st.info(t("no_topic_props", lang), icon=":material/info:")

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

            nf = f":gray-badge[{t('not_found', lang)}]"
            st.markdown(L.plain_english or nf)
            yes_col, no_col = st.columns(2, gap="large")
            yes_col.markdown(f":blue-badge[{t('yes', lang)}] {L.yes_means or nf}")
            no_col.markdown(f":violet-badge[{t('no', lang)}] {L.no_means or nf}")
            st.caption(f":material/chat: {t('tweet_label', lang)}")
            tweet_card(L.tweet)

            if home_value and (f := per_100k(p)):
                st.markdown(f":green-badge[:material/home: {t('your_cost', lang)}] "
                            f"**${f[0] * home_value / 100_000:,.2f}** {t('per_year', lang)} "
                            f"(${f[0]:.2f} × ${home_value:,} / $100,000)")
                st.caption(f"{t('cost_note', lang)} [{domain(f[1].url)}]({f[1].url})")
            elif tenure == "rent" and per_100k(p):
                st.caption(f":material/home: {t('renter_note', lang)}")
            if x.jargon:
                with st.expander(t("jargon", lang), icon=":material/translate:"):
                    for i, j in enumerate(x.jargon):
                        meaning = L.jargon_meanings[i] if i < len(L.jargon_meanings) else j.meaning
                        st.markdown(f"**“{j.term}”** → {meaning}")
            if x.fine_print:
                with st.expander(t("fine_print", lang), icon=":material/search:"):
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
