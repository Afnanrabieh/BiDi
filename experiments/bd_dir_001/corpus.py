"""A labelled corpus for BD-DIR-001's predominance decision.

Each page carries the label **should BD-DIR-001 report it?** -- that is,
"does this document need a base direction on its root element that it does
not have?". The label is a judgement about the page, made before any
approach was run, and it is written down here with its reasoning so a reader
can disagree with it specifically rather than with the numbers it produces.

Three labelling rules were applied consistently:

1. A page whose *content* is mainly right-to-left needs ``dir="rtl"`` on the
   root, however many Latin brand names, product names or URLs it contains.
   Latin fragments inside Arabic prose are Arabic content.
2. A page whose content is mainly left-to-right does **not** need
   ``dir="rtl"`` on the root, however many Arabic quotations or Arabic
   personal names it contains. The quotations need isolation -- which is
   BD-MIX-001's and BD-MIX-004's concern -- not a right-to-left root.
3. Where neither direction is the page's own -- a genuinely bilingual page
   presenting both languages as equals -- the page is marked ``ambiguous``.
   Ambiguous pages are excluded from the headline metrics and reported
   separately, because scoring a tool against a label that competent
   reviewers would disagree about measures the label, not the tool.

The guard pages at the end are not about predominance at all. They exist to
show that a candidate approach does not disturb the conditions BD-DIR-001
already gets right: invisible marks, script literals, a ``dir`` on a
wrapper, a CSS declaration, a fragment, and the absolute floor.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "CATEGORIES",
    "CORPUS",
    "PROBES",
    "Page",
    "ambiguous_pages",
    "scored_pages",
]


# --------------------------------------------------------------- text bank
#
# Short, ordinary interface strings. Arabic and Hebrew phrases are written
# as literals so the file reads as the pages do; the characters are all
# ordinary letters, with no embedded directional marks.

AR_WELCOME = "مرحبا بكم في موقعنا"
AR_BOOKING = "حجز موعد"
AR_CONTACT = "اتصل بنا"
AR_HOME = "الصفحة الرئيسية"
AR_HOURS = "خدمة العملاء متاحة طوال أيام الأسبوع"
AR_ABOUT = "نحن شركة متخصصة في تطوير البرمجيات والتطبيقات"
AR_PRICE = "السعر يبدأ من"
AR_NAME = "محمد العلي"
AR_NAME_TWO = "فاطمة الزهراء"
AR_NAME_THREE = "عبد الرحمن"
AR_THANKS = "شكرا لزيارتكم"
AR_PROVERB = "الصبر مفتاح الفرج"

HE_WELCOME = "ברוכים הבאים לאתר שלנו"
HE_CONTACT = "צור קשר"
HE_HOME = "דף הבית"
HE_ABOUT = "אנחנו חברה לפיתוח תוכנה"
HE_HOURS = "השירות זמין בכל ימות השבוע"
HE_NAME = "דוד כהן"

BRANDS = "Google Maps, WhatsApp, iPhone 15 Pro Max"


# ------------------------------------------------------------- page record


@dataclass(frozen=True)
class Page:
    """One labelled page in the corpus."""

    page_id: str
    category: str
    expected: bool
    rationale: str
    html: str
    ambiguous: bool = False


def document(
    body: str,
    html_attrs: str = ' lang="ar"',
    head: str = '<meta charset="UTF-8">',
) -> str:
    """A minimal well-formed page, with ``<html>`` on line 2."""
    return (
        "<!DOCTYPE html>\n"
        f"<html{html_attrs}>\n"
        f"<head>{head}</head>\n"
        "<body>\n"
        f"{body}\n"
        "</body>\n"
        "</html>\n"
    )


def title(text: str) -> str:
    """A head with a ``<title>``. Title text is page content for this rule."""
    return f'<meta charset="UTF-8"><title>{text}</title>'


# ------------------------------------------------------------- the corpus

CATEGORIES = (
    "arabic-only",
    "hebrew-only",
    "english-only",
    "arabic-with-brands",
    "hebrew-with-brands",
    "english-quoting-arabic",
    "english-with-arabic-names",
    "balanced",
    "mixed-multilingual",
    "guard",
)


CORPUS: tuple[Page, ...] = (
    # ------------------------------------------------------ Arabic only
    Page(
        page_id="ar-only-short",
        category="arabic-only",
        expected=True,
        rationale="An Arabic page with no Latin text at all. The"
        " uncontroversial true positive; any approach that misses it is"
        " broken.",
        html=document(
            f"<h1>{AR_WELCOME}</h1>\n<p>{AR_ABOUT}</p>",
            head=title(AR_HOME),
        ),
    ),
    Page(
        page_id="ar-only-long",
        category="arabic-only",
        expected=True,
        rationale="A longer Arabic page: navigation, headings and several"
        " paragraphs, still with no Latin text.",
        html=document(
            f"<nav><ul><li>{AR_HOME}</li><li>{AR_CONTACT}</li>"
            f"<li>{AR_BOOKING}</li></ul></nav>\n"
            f"<h1>{AR_WELCOME}</h1>\n"
            f"<p>{AR_ABOUT}</p>\n<p>{AR_HOURS}</p>\n"
            f"<footer>{AR_THANKS}</footer>",
            head=title(AR_HOME),
        ),
    ),
    Page(
        page_id="ar-only-with-digits",
        category="arabic-only",
        expected=True,
        rationale="Arabic prose with European digits and currency. Digits"
        " are weak characters and belong to neither direction, so this page"
        " is as right-to-left as the one above.",
        html=document(
            f"<h1>{AR_BOOKING}</h1>\n"
            f"<p>{AR_PRICE} 149.99</p>\n"
            f"<p>{AR_HOURS} 24/7</p>",
            head=title(AR_HOME),
        ),
    ),
    # ------------------------------------------------------ Hebrew only
    Page(
        page_id="he-only-short",
        category="hebrew-only",
        expected=True,
        rationale="A Hebrew page with no Latin text. The Hebrew counterpart"
        " of ar-only-short.",
        html=document(
            f"<h1>{HE_WELCOME}</h1>\n<p>{HE_ABOUT}</p>",
            html_attrs=' lang="he"',
            head=title(HE_HOME),
        ),
    ),
    Page(
        page_id="he-only-long",
        category="hebrew-only",
        expected=True,
        rationale="A longer Hebrew page with navigation and several"
        " paragraphs.",
        html=document(
            f"<nav><ul><li>{HE_HOME}</li><li>{HE_CONTACT}</li></ul></nav>\n"
            f"<h1>{HE_WELCOME}</h1>\n<p>{HE_ABOUT}</p>\n<p>{HE_HOURS}</p>",
            html_attrs=' lang="he"',
            head=title(HE_HOME),
        ),
    ),
    # ----------------------------------------------------- English only
    Page(
        page_id="en-only-short",
        category="english-only",
        expected=False,
        rationale="An English page with no right-to-left text. The"
        " uncontroversial true negative.",
        html=document(
            "<h1>Welcome to our site</h1>\n"
            "<p>We build software and mobile applications.</p>",
            html_attrs=' lang="en"',
            head=title("Home"),
        ),
    ),
    Page(
        page_id="en-only-long",
        category="english-only",
        expected=False,
        rationale="A longer English page: navigation, headings, paragraphs"
        " and a footer.",
        html=document(
            "<nav><ul><li>Home</li><li>Contact</li><li>Book</li></ul></nav>\n"
            "<h1>Welcome to our site</h1>\n"
            "<p>We build software and mobile applications.</p>\n"
            "<p>Customer service is available every day of the week.</p>\n"
            "<footer>Thank you for visiting.</footer>",
            html_attrs=' lang="en"',
            head=title("Home"),
        ),
    ),
    Page(
        page_id="en-only-with-digits",
        category="english-only",
        expected=False,
        rationale="English prose with digits and currency, the mirror of"
        " ar-only-with-digits.",
        html=document(
            "<h1>Book an appointment</h1>\n"
            "<p>Pricing starts at 149.99</p>\n"
            "<p>Support is open 24/7</p>",
            html_attrs=' lang="en"',
            head=title("Booking"),
        ),
    ),
    # ----------------------------------------- Arabic with brand names
    Page(
        page_id="ar-brands-documented",
        category="arabic-with-brands",
        expected=True,
        rationale="The exact page documented as BD-DIR-001's main false"
        " negative: three Arabic phrases and one line of Latin brand names."
        " 21 strong right-to-left characters against 30 left-to-right, a"
        " character share of 0.41. The page is Arabic and needs"
        ' dir="rtl".',
        html=document(f"<h1>{AR_BOOKING}</h1>\n<p>{AR_BOOKING} {AR_BOOKING}"
                      f" {BRANDS}</p>"),
    ),
    Page(
        page_id="ar-brands-light",
        category="arabic-with-brands",
        expected=True,
        rationale="An ordinary Arabic page mentioning two products. Latin"
        " text is a small minority even by character count, so this is the"
        " easy end of the category.",
        html=document(
            f"<h1>{AR_WELCOME}</h1>\n"
            f"<p>{AR_ABOUT}</p>\n"
            f"<p>{AR_HOURS} WhatsApp</p>\n"
            f"<p>{AR_HOME} Google Maps</p>",
            head=title(AR_HOME),
        ),
    ),
    Page(
        page_id="ar-brands-heavy",
        category="arabic-with-brands",
        expected=True,
        rationale="An Arabic app-store style page: short Arabic headings"
        " and list items against long Latin product names. The Arabic is"
        " the page's own voice; the Latin is a catalogue of names.",
        html=document(
            f"<h1>{AR_BOOKING}</h1>\n"
            "<ul><li>WhatsApp Business</li>"
            "<li>Google Maps Platform</li>"
            "<li>Microsoft Teams</li>"
            "<li>Adobe Creative Cloud</li></ul>\n"
            f"<p>{AR_CONTACT}</p>\n<p>{AR_THANKS}</p>",
        ),
    ),
    Page(
        page_id="ar-brands-review",
        category="arabic-with-brands",
        expected=True,
        rationale="An Arabic product review. Each paragraph is Arabic prose"
        " that happens to name a device, which is how technology writing in"
        " Arabic actually reads.",
        html=document(
            f"<h1>{AR_WELCOME}</h1>\n"
            f"<p>{AR_ABOUT} iPhone 15 Pro Max</p>\n"
            f"<p>{AR_HOURS} Samsung Galaxy S24 Ultra</p>\n"
            f"<p>{AR_PRICE} 4999</p>",
            head=title(AR_HOME),
        ),
    ),
    # ----------------------------------------- Hebrew with brand names
    Page(
        page_id="he-brands-documented",
        category="hebrew-with-brands",
        expected=True,
        rationale="The Hebrew counterpart of ar-brands-documented: a short"
        " Hebrew page carrying one line of Latin brand names.",
        html=document(
            f"<h1>{HE_CONTACT}</h1>\n<p>{HE_HOME} {HE_CONTACT} {BRANDS}</p>",
            html_attrs=' lang="he"',
        ),
    ),
    Page(
        page_id="he-brands-heavy",
        category="hebrew-with-brands",
        expected=True,
        rationale="A Hebrew page whose list items are Latin product names"
        " and whose prose is Hebrew.",
        html=document(
            f"<h1>{HE_WELCOME}</h1>\n"
            "<ul><li>WhatsApp Business</li>"
            "<li>Google Maps Platform</li>"
            "<li>Microsoft Teams</li></ul>\n"
            f"<p>{HE_HOURS}</p>",
            html_attrs=' lang="he"',
        ),
    ),
    # ------------------------------------------- English quoting Arabic
    Page(
        page_id="en-quoting-arabic-long",
        category="english-quoting-arabic",
        expected=False,
        rationale="An English article quoting one Arabic proverb with no"
        " markup around it. The page is English and must keep an"
        " left-to-right root; the quotation needs isolation, not a"
        " right-to-left document.",
        html=document(
            "<h1>A note on Arabic proverbs</h1>\n"
            "<p>One proverb that comes up again and again in conversation"
            f" is {AR_PROVERB}, which is usually rendered in English as"
            " patience is the key to relief.</p>\n"
            "<p>The sentiment is not unique to Arabic, but the phrasing is"
            " unusually compact.</p>",
            html_attrs=' lang="en"',
            head=title("Arabic proverbs"),
        ),
    ),
    Page(
        page_id="en-quoting-arabic-short",
        category="english-quoting-arabic",
        expected=False,
        rationale="The documented residual false-positive risk: a very"
        " short English page whose single unwrapped Arabic quotation is a"
        " large fraction of its text. Still an English page.",
        html=document(
            f"<h1>Proverb</h1>\n<p>{AR_PROVERB}</p>",
            html_attrs=' lang="en"',
        ),
    ),
    Page(
        page_id="en-quoting-arabic-lesson",
        category="english-quoting-arabic",
        expected=False,
        rationale="An English language lesson: English instructions with"
        " several unwrapped Arabic example phrases. The interface language"
        " is English throughout.",
        html=document(
            "<h1>Lesson 3: greetings</h1>\n"
            f"<p>Say {AR_WELCOME} when you enter a shop.</p>\n"
            f"<p>To ask for an appointment, say {AR_BOOKING}.</p>\n"
            f"<p>To end the conversation, say {AR_THANKS}.</p>\n"
            "<p>Practise each phrase aloud before moving on.</p>",
            html_attrs=' lang="en"',
            head=title("Lesson 3"),
        ),
    ),
    # -------------------------------------- English with Arabic names
    Page(
        page_id="en-arabic-names-bio",
        category="english-with-arabic-names",
        expected=False,
        rationale="An English biography page giving a person's name in"
        " Arabic script alongside the transliteration.",
        html=document(
            "<h1>About the author</h1>\n"
            f"<p>Mohammed Al-Ali ({AR_NAME}) writes about urban planning"
            " and has published two books on the subject.</p>",
            html_attrs=' lang="en"',
            head=title("About"),
        ),
    ),
    Page(
        page_id="en-arabic-names-list",
        category="english-with-arabic-names",
        expected=False,
        rationale="An English attendee list where every entry carries an"
        " Arabic name. Many short right-to-left runs in an English page:"
        " the hardest case for any approach that counts runs rather than"
        " text.",
        html=document(
            "<h1>Attendees</h1>\n"
            f"<ul><li>Mohammed Al-Ali, {AR_NAME}</li>"
            f"<li>Fatima Al-Zahra, {AR_NAME_TWO}</li>"
            f"<li>Abdul Rahman, {AR_NAME_THREE}</li>"
            f"<li>David Cohen, {HE_NAME}</li></ul>\n"
            "<p>Please confirm your attendance before Friday.</p>",
            html_attrs=' lang="en"',
            head=title("Attendees"),
        ),
    ),
    Page(
        page_id="en-arabic-names-credits",
        category="english-with-arabic-names",
        expected=False,
        rationale="An English credits block: short English labels against"
        " Arabic names, so the right-to-left text is a majority of the"
        " characters in several of the blocks.",
        html=document(
            "<h1>Credits</h1>\n"
            f"<p>Design: {AR_NAME}</p>\n"
            f"<p>Research: {AR_NAME_TWO}</p>\n"
            f"<p>Editing: {AR_NAME_THREE}</p>\n"
            "<p>Published by the university press in Toronto, Canada.</p>",
            html_attrs=' lang="en"',
            head=title("Credits"),
        ),
    ),
    # --------------------------------------------------------- balanced
    Page(
        page_id="balanced-ar-en-parallel",
        category="balanced",
        expected=True,
        ambiguous=True,
        rationale="A bilingual page presenting Arabic and English side by"
        " side in equal measure. Reviewers would reasonably disagree about"
        " whether the root should be rtl, ltr, or whether each half should"
        " carry its own dir. Excluded from the headline metrics.",
        html=document(
            f"<section><h1>{AR_WELCOME}</h1><p>{AR_ABOUT}</p></section>\n"
            "<section><h1>Welcome to our site</h1>"
            "<p>We build software and mobile applications.</p></section>",
        ),
    ),
    Page(
        page_id="balanced-he-en-parallel",
        category="balanced",
        expected=True,
        ambiguous=True,
        rationale="The Hebrew counterpart of balanced-ar-en-parallel, and"
        " ambiguous for the same reason.",
        html=document(
            f"<section><h1>{HE_WELCOME}</h1><p>{HE_ABOUT}</p></section>\n"
            "<section><h1>Welcome to our site</h1>"
            "<p>We build software and mobile applications.</p></section>",
            html_attrs=' lang="he"',
        ),
    ),
    # ----------------------------------------------- mixed multilingual
    Page(
        page_id="mixed-ar-predominant",
        category="mixed-multilingual",
        expected=True,
        rationale="An Arabic page with occasional English and French"
        " sentences. Arabic is the page's language and the majority of its"
        " content.",
        html=document(
            f"<h1>{AR_WELCOME}</h1>\n"
            f"<p>{AR_ABOUT}</p>\n"
            "<p>Our office is open on weekdays.</p>\n"
            f"<p>{AR_HOURS}</p>\n"
            f"<p>{AR_CONTACT}</p>",
            head=title(AR_HOME),
        ),
    ),
    Page(
        page_id="mixed-en-predominant",
        category="mixed-multilingual",
        expected=False,
        rationale="An English page with one Arabic and one Hebrew sentence"
        " among several English ones. English is the page's language.",
        html=document(
            "<h1>Welcome to our site</h1>\n"
            "<p>We build software and mobile applications.</p>\n"
            f"<p>{AR_CONTACT}</p>\n"
            "<p>Customer service is available every day.</p>\n"
            f"<p>{HE_CONTACT}</p>\n"
            "<p>Thank you for visiting our offices in Toronto.</p>",
            html_attrs=' lang="en"',
            head=title("Home"),
        ),
    ),
    Page(
        page_id="mixed-ar-he-en-ar-predominant",
        category="mixed-multilingual",
        expected=True,
        rationale="An Arabic page that also carries Hebrew and English"
        " paragraphs. Both right-to-left scripts count towards the same"
        " base direction, and together they are the page.",
        html=document(
            f"<h1>{AR_WELCOME}</h1>\n"
            f"<p>{AR_ABOUT}</p>\n"
            f"<p>{HE_ABOUT}</p>\n"
            "<p>Downloads are available on request.</p>\n"
            f"<p>{AR_THANKS}</p>",
            head=title(AR_HOME),
        ),
    ),
    # ----------------------------------------------------------- guards
    Page(
        page_id="guard-rlm-only",
        category="guard",
        expected=False,
        rationale="An English page whose only right-to-left characters are"
        " invisible marks. UC-09 and UC-10: the marks carry strong bidi"
        " classes and must not be counted.",
        html=document(
            "<p>Totals\u200f are shown\u200f in the table\u200f below.</p>",
            html_attrs=' lang="en"',
        ),
    ),
    Page(
        page_id="guard-arabic-in-script",
        category="guard",
        expected=False,
        rationale="An English page with Arabic string literals inside"
        " <script> and <style>. EC-11: that text is code, not content.",
        html=document(
            "<p>Totals are shown in the table below.</p>\n"
            f'<script>var label = "{AR_WELCOME}";</script>\n'
            f'<style>/* {AR_CONTACT} */ p {{ color: red; }}</style>',
            html_attrs=' lang="en"',
        ),
    ),
    Page(
        page_id="guard-arabic-in-dir-wrapper",
        category="guard",
        expected=False,
        rationale="Every Arabic run sits inside a wrapper that declares its"
        " own dir, so the text's base direction is declared -- just not on"
        " the root. Reporting it here would assert something false; a"
        " misplaced declaration is BD-DIR-004's concern.",
        html=document(
            "<h1>Arabic proverbs</h1>\n"
            f'<div dir="rtl"><p>{AR_PROVERB}</p><p>{AR_ABOUT}</p>'
            f"<p>{AR_HOURS}</p></div>",
            html_attrs=' lang="en"',
        ),
    ),
    Page(
        page_id="guard-css-root-direction",
        category="guard",
        expected=False,
        rationale="An Arabic page that declares its base direction in CSS"
        " rather than with the dir attribute. The direction is declared, so"
        " this rule is silent; BD-INH-002 reports the style.",
        html=document(
            f"<h1>{AR_WELCOME}</h1>\n<p>{AR_ABOUT}</p>",
            head='<meta charset="UTF-8"><style>html { direction: rtl; }'
                 "</style>",
        ),
    ),
    Page(
        page_id="guard-fragment-no-html",
        category="guard",
        expected=False,
        rationale="An Arabic fragment with no root element. There is"
        " nothing to carry dir, and a fragment is normally embedded in a"
        " document whose root declares it.",
        html=f"<div>\n<h1>{AR_WELCOME}</h1>\n<p>{AR_ABOUT}</p>\n</div>\n",
    ),
    Page(
        page_id="guard-root-already-has-dir",
        category="guard",
        expected=False,
        rationale="An Arabic page that already declares dir on its root."
        " Present but wrong is BD-DIR-002's or BD-DIR-003's defect.",
        html=document(
            f"<h1>{AR_WELCOME}</h1>\n<p>{AR_ABOUT}</p>",
            html_attrs=' lang="ar" dir="rtl"',
        ),
    ),
    Page(
        page_id="guard-below-absolute-floor",
        category="guard",
        expected=False,
        rationale="An English page containing two Arabic letters, below the"
        " absolute floor of three. Too little right-to-left text to"
        " conclude anything from.",
        html=document(
            "<h1>Letters</h1>\n<p>The first two letters are \u0627\u0628"
            " and they are written right to left.</p>",
            html_attrs=' lang="en"',
        ),
    ),
)


# --------------------------------------------------------- post-hoc probes
#
# These pages were written *after* the first measurement run, to test a
# specific worry about one approach rather than to sample the population of
# real pages. They are therefore **not** part of CORPUS and not scored: a
# case selected because it discriminates between approaches would flatter
# whichever approach survives it, and the resulting precision would be a
# statement about the author's imagination.
#
# They are reported separately because what they show is worth knowing, and
# because they are the first candidates for a pre-registered expansion of
# the corpus.

PROBES: tuple[Page, ...] = (
    Page(
        page_id="probe-en-short-name-list-plain",
        category="probe",
        expected=False,
        rationale="A short English attendee list carrying three Arabic"
        " names as plain text. Written to ask whether the character measure"
        " is safe on short English list pages. It is not: the Arabic names"
        " are longer in characters than the English labels beside them.",
        html=document(
            "<h1>Attendees</h1>\n"
            f"<ul><li>Mohammed, {AR_NAME}</li>"
            f"<li>Fatima, {AR_NAME_TWO}</li>"
            f"<li>Abdul, {AR_NAME_THREE}</li></ul>",
            html_attrs=' lang="en"',
        ),
    ),
    Page(
        page_id="probe-en-short-name-list-spans",
        category="probe",
        expected=False,
        rationale="The same page with each Arabic name wrapped in a span"
        " and a short English note after it. Written to test the"
        " text-run measure's known weak point: inline element boundaries"
        " split text nodes, and a run ends at a text-node boundary, so"
        " inline markup inflates the run count.",
        html=document(
            "<h1>Attendees</h1>\n"
            f"<ul><li>Mohammed, <span>{AR_NAME}</span> (chair)</li>"
            f"<li>Fatima, <span>{AR_NAME_TWO}</span> (notes)</li>"
            f"<li>Abdul, <span>{AR_NAME_THREE}</span> (guest)</li></ul>",
            html_attrs=' lang="en"',
        ),
    ),
    Page(
        page_id="probe-ar-inline-emphasis",
        category="probe",
        expected=True,
        rationale="An Arabic page whose paragraphs carry inline emphasis,"
        " so each paragraph is several Arabic text nodes rather than one."
        " The mirror of the probe above: inline markup inflates the"
        " right-to-left run count as readily as the left-to-right one.",
        html=document(
            f"<h1>{AR_WELCOME}</h1>\n"
            f"<p>{AR_ABOUT} <strong>{AR_BOOKING}</strong> {AR_HOURS}</p>\n"
            f"<p>{AR_CONTACT} <em>{AR_HOME}</em> {AR_THANKS}</p>",
        ),
    ),
)


def scored_pages() -> tuple[Page, ...]:
    """Pages whose label is firm enough to score an approach against."""
    return tuple(page for page in CORPUS if not page.ambiguous)


def ambiguous_pages() -> tuple[Page, ...]:
    """Pages reported but not scored, because the label is contestable."""
    return tuple(page for page in CORPUS if page.ambiguous)
