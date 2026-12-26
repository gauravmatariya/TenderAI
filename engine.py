"""Evidence-first extraction for Hindi and English tenders and ordered corrigenda.

The matching unit is a requirement, never a page number. Only a uniquely
identified earlier fact may be replaced. Ambiguous alternatives stay visible.
"""

import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256


def rx(pattern):
    return re.compile(pattern, re.I)


HINDI_MONTHS = {
    "जनवरी": 1, "फरवरी": 2, "फ़रवरी": 2, "फ़रवरी": 2, "मार्च": 3,
    "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7, "अगस्त": 8,
    "सितंबर": 9, "सितम्बर": 9, "अक्टूबर": 10, "नवंबर": 11,
    "नवम्बर": 11, "दिसंबर": 12, "दिसम्बर": 12,
}
HI_MONTH = rx("|".join(HINDI_MONTHS))
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|" + HI_MONTH.pattern + ")"
DEVANAGARI = rx(r"[\u0900-\u097f]")
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DATE = rx(
    rf"\b(?:\d{{4}}[-/.]\d{{1,2}}[-/.]\d{{1,2}}|\d{{1,2}}[-/.]\d{{1,2}}[-/.](?:\d{{4}}|\d{{2}})"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?[ ./-]+{MONTH}[ ,./-]+\d{{4}}|{MONTH} \d{{1,2}},? \d{{4}})\b"
    r"(?:[ ,|]*(?:at |by |up to |till |@\s*|को |समय[: ]+)?"
    r"(?:(?:सुबह|प्रातः?|पूर्वाह्न|दोपहर|अपराह्न|शाम|सायं|सांय) )?"
    r"\d{1,2}(?:[:.]\d{2}(?::\d{2})?|(?= बजे))(?: ?(?:a\.?m|p\.?m|hrs?|hours?|बजे))?(?: IST)?)?"
)
UNITS = r"(?:lakhs?|crores?|million|%|/-|INR|rupees|(?:लाख|करोड़|करोड़|करोड|हजार|हज़ार)(?: रुपये?)?|रुपये?|रुपए|रु\.?|प्रतिशत)"
MONEY = rx(
    r"(?:(?:₹|INR\b|Rs\.?|rupees|रुपये|रुपए|रु[०.]?)\s*[:=-]?\s*\d(?:[\d,]*\d)?(?:\.\d+)?"
    rf"|\b\d[\d,]*(?:\.\d+)?(?= ?{UNITS}))(?: ?{UNITS})?"
)
PERIOD = rx(r"\b\d+(?:\s*\([a-z \u0900-\u097f]+\))? (?:calendar |working |business |financial |कार्य |वित्तीय )?(?:(?:years?|months?|days?|weeks?|yrs?)\b|वर्षों?|वर्ष|दिनों|दिन|महीने|माह|सप्ताह|दिवस)")
OLD_NEW = rx(r"\b(?:extended (?:up )?to|revised to|changed to|replaced (?:with|by)|read as|amended to|rescheduled to)\b|→|->|के (?:स्थान|बदले) पर|की जगह|की बजाय|बढ़ाकर|बढ़ाकर|बदलकर|संशोधित कर|घटाकर")
REVIEW = rx(r"\b(?:except|unless|exempt\w*|if applicable|whichever|subject to|conditional|as applicable|waiv\w*|withdrawn|deleted|cancelled|removed|not required|to be notified|tbd)\b|छूट|यदि |माफ|रद्द|निरस्त|वापस ल|हटा(?:या|ई)|आवश्यक नहीं|लागू नहीं|के अधीन|सशर्त|शर्त पर")
REVISION = rx(r"\b(?:amend\w*|extend\w*|revis\w*|replac\w*|instead of|read as|changed|rescheduled)\b|संशोध|बढ़ा|बढ़ा|विस्तारित|परिवर्त|बदलकर|के स्थान पर|शुद्धिपत्र")
UNCHANGED = rx(r"\b(?:remain[s]? unchanged|no change|as per original|unchanged)\b|अपरिवर्तित|यथावत|बदलाव नहीं")
MANDATORY = rx(r"\b(?:shall|must|required|mandatory|compulsory|submit|upload|furnish|enclose|attach)\b|अनिवार्य|आवश्यक|संलग्न|प्रस्तुत|अपलोड")
PREFIX = rx(r"^(?:(?:clause|section|sl\.? no\.?)\s*)?(?:[\[(]?\d+(?:\.\d+)*[.)\]:-]?|[a-z][.)]|[•●▪*])\s+")
CLAUSE = rx(r"\b(?:clause|section|para(?:graph)?|खंड|धारा|अनुच्छेद)\s*(?:(?:no\.?|संख्या|सं\.)\s*)?(\d+(?:\.\d+)*[a-z]?)\b")

# Specific fields precede broader matches (opening and submission are distinct).
RULES = [
    ("Dates", "Pre-bid meeting", r"pre[ -]?bid (?:meeting|conference|date|discussion)"),
    ("Dates", "Bid validity", r"(?:bid|tender|offer|proposal) validity|validity of (?:the )?(?:bid|tender|offer)|bids? (?:shall |must )?(?:remain |be )?valid"),
    ("Dates", "Clarification starts", r"(?:clarification|queries) (?:start|opening|commencement)"),
    ("Dates", "Clarification deadline", r"(?:clarification|quer(?:y|ies)).{0,32}(?:date|deadline|before|by\b|till|end)|(?:last date|due date|deadline).{0,32}(?:clarification|quer)"),
    ("Dates", "Financial bid opening", r"(?:financial|price|commercial) bids? opening|opening of (?:the )?(?:financial|price|commercial) bids?"),
    ("Dates", "Bid opening", r"(?:(?:technical )?bids?|tenders?) (?:shall be |will be |to be )?open(?:ing|ed)|opening of (?:the )?(?:technical )?(?:bids?|tenders?)|opening date"),
    ("Dates", "Submission starts", r"(?:submission|bid) (?:start|commencement)|submission (?:begins|starts|from)|start date.{0,30}submission"),
    ("Dates", "Download window", r"(?:sale|download).{0,24}(?:date|ends?|starts?|from|until)"),
    ("Dates", "EMD hard copy deadline", r"^(?=.*\b(?:emd|earnest money)\b)(?=.*hard[ -]?cop(?:y|ies))(?=.*(?:due date|last date|deadline|submit.{0,25} by))"),
    ("Dates", "Hard copy deadline", r"^(?=.*hard[ -]?cop(?:y|ies))(?=.*(?:due date|last date|deadline|submit.{0,25} by))"),
    ("Dates", "Submission deadline", r"(?:bid|tender|offer|proposal|submission|closing) (?:submission )?(?:last |closing |due |end )?(?:date|deadline|closes?|ends?|due|by\b|before|till)|(?:last|closing|due|end) date|submission deadline|deadline for|(?:submitted|received|uploaded|submit|submission|receipt of bids?).{0,32}(?:before|latest by|until|by\b|up ?to|no later than|till)|\bdeadline\b|(?:bid|submission) (?:closing|extended|submission (?:extended|on))|last (?:time|day) for"),
    ("Dates", "Delivery or completion", r"(?:completion|delivery|execution|implementation) (?:time|period|schedule|date|within)|(?:period|time) (?:of|for) (?:delivery|completion|execution)|(?:complete[d]?|deliver(?:ed)?) within"),
    ("Fees", "Performance security", r"performance (?:bank )?(?:guarantee|security|deposit)|\bpbg\b"),
    ("Fees", "Bid security / EMD", r"\be\.?m\.?d\b|earnest money|bid security"),
    ("Fees", "Tender fee", r"(?:tender|bid|application|document|processing|participation)(?: document)? (?:fee|cost|charge)|cost of (?:the )?(?:tender|bid) document"),
    ("Fees", "Estimated value", r"estimated (?:contract |tender |bid |project )?(?:cost|amount|value)|tender value|\becv\b"),
    ("Eligibility", "Turnover requirement", r"\bturn[ -]?over\b|annual revenue"),
    ("Eligibility", "Financial standing", r"net worth|networth|solvency|profit (?:making|after tax)"),
    ("Eligibility", "Prior experience", r"experience|similar (?:work|project|contract|order|supply|service)|(?:executed|completed) at least"),
    ("Eligibility", "Debarment declaration", r"black[ -]?list|debarred|debarment"),
    ("Eligibility", "Consortium rules", r"\bconsorti(?:um|a)\b|joint venture"),
    ("Documents", "Tax registration", r"\bgst(?:in)?\b.{0,30}(?:registration|certificat|number|copy)|\bpan (?:card|copy|number)|\bgstin\b|(?:valid|copy of) (?:gst|pan)\b"),
    ("Documents", "Financial documents", r"balance sheet|audited (?:account|financial|statement)|income tax return|\bitr\b"),
    ("Documents", "Authorisation", r"power of attorney|authori[sz]ation (?:letter|certificate|form)|(?:manufacturer|oem).{0,20}authori[zs]ation|\bmaf\b"),
    ("Documents", "BOQ / price schedule", r"bill of quantit|\bboq\b|price schedule"),
    ("Documents", "Certification", r"\biso[ :-]?\d{3,5}|registration certificate|digital signature|incorporation certificate|certificate of incorporation|completion certificate|test certificate|(?:quality|origin|inspection|compliance|audit|MSME|udyam) certificate"),
    ("Documents", "Supporting documents", r"(?:documents?|certificates?) (?:to be|required|shall|must|checklist)|(?:mandatory|required|following|supporting) documents?|affidavit|undertaking|self[ -]?declaration|integrity pact"),
    ("Eligibility", "Bidder eligibility", r"eligibility|qualification criteria|bidder (?:must|shall) (?:have|be)|pre[ -]?qualification"),
    ("Submission", "Submission instructions", r"mode of submission|submission mode|online (?:only|submission)|\b(?:submitted|upload|submit|send|enclose|furnish)|sealed (?:cover|envelope)|two[ -](?:cover|packet|bid)|hard copy"),
    ("Other", "Payment terms", r"payment (?:terms|schedule|shall|will)|terms of payment"),
    ("Other", "Warranty", r"warranty (?:period|of|shall|must|support)|defect liability"),
    ("Other", "Contract change", r"(?:clause|section|para(?:graph)?) [\d.]+.{0,48}(?:amended|revised|deleted|added|replaced)|(?:tender|bid).{0,18}cancelled"),
    ("Other", "Bid condition", r"\b(?:mandatory|compulsory|must)\b"),
]
PATTERNS = [(category, title, rx(pattern)) for category, title, pattern in RULES]
# Shared English identifiers let a Hindi amendment match an English tender.
# Match Devanagari text directly because vowel signs are not Python word characters.
HINDI_RULES = [
    ("Dates", "Pre-bid meeting", r"प्री[ -]?(?:बिड|बोली)|(?:बोली|निविदा)[ -]?पूर्व (?:बैठक|सम्मेलन)"),
    ("Dates", "Bid validity", r"(?:बोली|निविदा|प्रस्ताव|बिड).{0,12}वैधता|वैधता अवधि"),
    ("Dates", "Clarification deadline", r"स्पष्टीकरण.{0,28}(?:अंतिम|अन्तिम|तिथि|दिनांक)"),
    ("Dates", "Financial bid opening", r"(?:वित्तीय|वित्‍तीय|मूल्य|financial).{0,32}(?:खोल|खुल|opening)"),
    ("Dates", "Bid opening", r"(?:बोली|बोलियां|बोलियाँ|बोलियों|निविदा|बिड|bid|tender).{0,32}(?:खोल|खुल|उद्घाटन)"),
    ("Dates", "Submission starts", r"(?:बोली|निविदा|जमा|प्रस्तुत).{0,28}(?:आरंभ|प्रारंभ|शुरू)"),
    ("Dates", "Download window", r"डाउनलोड.{0,24}(?:तिथि|दिनांक|तारीख)"),
    ("Dates", "EMD hard copy deadline", r"^(?=.*(?:ईएमडी|emd|बयाना|धरोहर))(?=.*(?:हार्ड कॉपी|मूल प्रति))(?=.*(?:अंतिम|तिथि|तारीख))"),
    ("Dates", "Hard copy deadline", r"(?:हार्ड कॉपी|मूल प्रति).{0,32}(?:तिथि|तारीख|अंतिम)"),
    ("Dates", "Delivery or completion", r"(?:कार्य पूर्ण|कार्य पूरा|आपूर्ति|निष्पादन).{0,26}(?:समय|अवधि|दिन|माह)"),
    ("Dates", "Submission deadline", r"(?:अंतिम|अन्तिम|आखिरी|समापन|अंत|अन्त) (?:तिथि|तारीख|दिनांक|समय)|(?:जमा|प्रस्तुत|सबमिशन|प्राप्ति|submission).{0,30}(?:तिथि|तारीख|दिनांक|तक|समय सीमा)|(?:निविदा|बोली).{0,36}(?:तक जमा|तक प्रस्तुत|समय सीमा)"),
    ("Fees", "Performance security", r"निष्पादन.{0,12}(?:सुरक्षा|गारंटी|प्रतिभूति)|प्रदर्शन सुरक्षा"),
    ("Fees", "Bid security / EMD", r"ई[. ]?एम[. ]?डी|धरोहर|बयाना|बयाने|अग्रिम जमानत|अर्नेस्ट मनी|(?:बोली|निविदा) (?:सुरक्षा|प्रतिभूति)|अमानत राशि"),
    ("Fees", "Tender fee", r"(?:निविदा|टेंडर|आवेदन|दस्तावेज़?|प्रसंस्करण|बोली|प्रपत्र|tender).{0,12}(?:शुल्क|फीस|fee)"),
    ("Fees", "Estimated value", r"(?:अनुमानित|प्राक्कलित|आकलित).{0,20}(?:मूल्य|लागत|राशि)"),
    ("Eligibility", "Turnover requirement", r"टर्न[ -]?ओवर|कारोबार|वार्षिक (?:बिक्री|राजस्व)"),
    ("Eligibility", "Prior experience", r"अनुभव|समान (?:कार्य|परियोजना)"),
    ("Eligibility", "Debarment declaration", r"काली सूची|ब्लैकलिस्ट|प्रतिबंधित"),
    ("Documents", "Tax registration", r"(?:जीएसटी|जी\.एस\.टी|पैन|gst|pan).{0,15}(?:पंजीकरण|प्रमाण|कार्ड|प्रति|नंबर)"),
    ("Documents", "Authorisation", r"प्राधिकरण पत्र|प्राधिकार पत्र|प्राधिकृति|अधिकृत पत्र|प्राधिकरण प्रमाण"),
    ("Documents", "Financial documents", r"आयकर रिटर्न|बैलेंस शीट|लेखापरीक्षित"),
    ("Documents", "Certification", r"प्रमाण[ -]?पत्र|डिजिटल हस्ताक्षर"),
    ("Documents", "Supporting documents", r"शपथ[ -]?पत्र|स्वघोषणा|(?:आवश्यक|अनिवार्य|निम्नलिखित) दस्तावेज|दस्तावेज़?.{0,20}(?:संलग्न|अपलोड|अनिवार्य)"),
    ("Eligibility", "Bidder eligibility", r"पात्रता|योग्यता"),
    ("Other", "Contract change", r"(?:निविदा|बोली|खंड|धारा).{0,26}(?:निरस्त|रद्द|हटा|संशोध)"),
    ("Other", "Warranty", r"वारंटी|गारंटी अवधि"),
    ("Other", "Payment terms", r"भुगतान.{0,18}(?:शर्त|अवधि|नियम)"),
    ("Submission", "Submission instructions", r"अपलोड|जमा कर|प्रस्तुत कर|बंद लिफाफ|सीलबंद|ऑनलाइन माध्यम"),
    ("Other", "Bid condition", r"अनिवार्य|आवश्यक है"),
]
HI_PATTERNS = [(category, title, rx(pattern)) for category, title, pattern in HINDI_RULES]
TABLE_FIELD = rx(
    r"(?<=\S)\s+(?=(?:bid submission|(?:technical |financial )?bid opening|"
    r"pre[ -]?bid meeting|(?:tender|processing) fee|EMD (?:amount|fee)|"
    r"clarification (?:start|end)|(?:sale|download) end|published date|"
    r"निविदा शुल्क|धरोहर राशि|ईएमडी|बयाना राशि|(?:तकनीकी |वित्तीय )?बोली खोल|निविदा खोल))"
)


# Skip boilerplate before applying dozens of regexes. This runs once per
# distinct line per page and never caches uploaded text across requests.
KEYWORDS = (
    "bid tender submission submit upload payment prebid query quer clarification deadline "
    "date opening closing before received late delivery validity offer proposal completion "
    "execut execution deliver implementation complete security performance pbg earnest emd e.m "
    "fee charge cost estimat ecv turn revenue solvency worth profit experience similar "
    "black debar consorti joint gst pan balance audited income itr attorney authoriz authoris "
    "maf boq quantit price iso certificate signature document undertaking affidavit declaration "
    "integrity eligibility qualification registration online sealed hard copy cover packet "
    "warranty defect clause section para must compulsory mandatory send enclose furnish"
).split()


def classify(text):
    if DEVANAGARI.search(text):
        for category, title, pattern in HI_PATTERNS:
            if pattern.search(text):
                if category == "Submission" or title == "Bid condition":
                    # Give precise mixed labels like 'EMD जमा करना' precedence.
                    break
                return category, title
        else:
            category = None
        for eng_cat, eng_title, pattern in PATTERNS:
            if pattern.search(text):
                return eng_cat, eng_title
        return (category, title) if category else None
    lower = text.lower()
    if not any(token in lower for token in KEYWORDS):
        return None
    for category, title, pattern in PATTERNS:
        if pattern.search(text):
            return category, title
    return None


def cells(raw):
    """Split completed labelled values before a second field in the same row."""
    start = 0
    for match in TABLE_FIELD.finditer(raw):
        left = raw[start:match.start()]
        if DATE.search(left) or MONEY.search(left):
            yield left
            start = match.end()
    yield raw[start:]


def fragments(page):
    """Keep table cells on their source page, joining short broken lines."""
    kind_for = lru_cache(maxsize=512)(classify)
    lines = []
    rows = page.splitlines()
    # Index pages often continue across sheets without a repeated heading.
    # Require a column of page references before treating a page as an index.
    index_row = re.compile(r"^\s*\d+[.\d]*\s+.*[a-zA-Z].*(?:\s{4,}|\.{3,})\d{1,3}(?:[-–]\d{1,3})?\s*$")
    index_count = sum(bool(index_row.match(raw)) for raw in rows)
    heading = re.search(r"(?im)^\s*(?:table of )?contents\s*$", page[:350])
    is_index = index_count >= 4 and (heading or index_count > len(rows) * .55)
    for raw in rows:
        if is_index and index_row.match(raw):
            continue
        line = " ".join(raw.split())
        for sentence in re.split(r"(?<=।)\s+|(?<=;)\s+(?!(?:र\s*|₹\s*|रु\.?\s*|Rs\.?\s*|INR\s*)?\d)|(?<=[a-z]\.)\s+(?=[A-Z][a-z]{2,} )", line):
            for start in range(0, len(sentence), 700):
                lines.extend(cells(sentence[start:start+700]))
    i = 0
    while i < len(lines):
        text = lines[i]
        i += 1
        if len(text) < 70 and i < len(lines) and not kind_for(text):
            # Handle labels that wrap in the middle (e.g. Bid / Submission End Date).
            following = lines[i]
            if text and not kind_for(following) and kind_for(text + " " + following):
                text += " " + following
                i += 1
        kind = kind_for(text)
        if not kind:
            continue
        for _ in range(3):
            if i == len(lines) or len(text) >= 700:
                break
            line = lines[i]
            if not line or len(line) + len(text) > 900:
                break
            continuation = (
                text.endswith((":", "-", "|", ",", " of", " the", " for", " by", " to", " than", " least", " amount"))
                or bool(re.match(r"^(?:[₹\d]|INR|Rs\.?|at |from |till |until |to |within |before |by |shall |must |is |has |and |or |as |of |per )", line))
                or bool(re.search(r"(?:\b(?:last|previous|past|minimum|maximum|INR|Rs\.?|Rs)|₹)\s*$", text, re.I))
                or bool(re.match(r"^(?:extended|revised|changed|rescheduled|unless|except|subject to|if applicable)\b|^(?:रु|के स्थान पर|यदि |छूट|संशोधित कर|बढ़ाकर)", line, re.I))
            )
            if not continuation or (kind_for(line) and not OLD_NEW.match(line) and not REVIEW.match(line)):
                break
            if PREFIX.match(line) and not DATE.match(line) and not MONEY.match(line):
                # A line starting with a bare number can also be a quantity.
                if not PERIOD.match(line) and not re.match(r"^\d[\d,]*(?:\.\d+)?$", line):
                    break
            text += " " + line
            i += 1
        yield kind, text


def date_key(raw):
    """Canonical Indian day-first dates. Preserve the printed time for review."""
    clean = HI_MONTH.sub(lambda m: str(HINDI_MONTHS[m[0]]), raw.translate(DEVANAGARI_DIGITS))
    clean = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", clean, flags=re.I)
    parts = re.findall(r"\d+|[a-z]+", clean.casefold())
    day, month, year = parts[:3]
    if len(day) == 4:
        day, year = year, day
    elif day.isalpha():
        day, month = month, day
    if month.isalpha():
        month = "jan feb mar apr may jun jul aug sep oct nov dec".split().index(month[:3]) + 1
    if len(year) != 4 or int(year) < 1900:
        raise ValueError("Ambiguous year")
    date = datetime(int(year), int(month), int(day))
    clock = [int(p) for p in parts[3:] if p.isdigit()]
    if not clock:
        return date.date().isoformat()
    if len(clock) == 1 and "बजे" in raw:
        clock.append(0)
    hour, minute, *seconds = clock
    meridiem = re.search(r"([ap])\.?m", raw, re.I)
    daytime = re.search(r"सुबह|प्रातः?|पूर्वाह्न|दोपहर|अपराह्न|शाम|सायं|सांय", raw)
    if meridiem or daytime:
        if not 1 <= hour <= 12:
            raise ValueError("Invalid 12-hour time")
        pm = meridiem[1].lower() == "p" if meridiem else daytime[0] in ("दोपहर", "अपराह्न", "शाम", "सायं", "सांय")
        hour = hour % 12 + (12 if pm else 0)
    return date.replace(hour=hour, minute=minute, second=seconds[0] if seconds else 0).isoformat()


def amount_key(raw):
    # One lakh = 100,000 and one crore = 10,000,000. Keep percentages separate.
    number = re.search(r"\d+(?:\.\d+)?", raw.replace(",", ""))[0]
    if len(number) > 22:
        raise ValueError("Implausible amount")
    factor = next((n for unit, n in (("lakh", 100_000), ("crore", 10_000_000), ("million", 1_000_000),
                                     ("लाख", 100_000), ("करो", 10_000_000), ("हजार", 1_000), ("हज़ार", 1_000))
                   if unit in raw.lower()), 1)
    return ("%" if "%" in raw or "प्रतिशत" in raw else "amount", Decimal(number) * factor)


def fact(category, title, text):
    """Return displayed value, comparison key and need for manual verification."""
    review = bool(REVIEW.search(text))
    calendar = category == "Dates" and title not in ("Bid validity", "Delivery or completion")
    matcher = DATE if calendar else MONEY if category == "Fees" or title == "Turnover requirement" else PERIOD
    values = matcher.findall(text)
    if matcher == MONEY and not values and not DATE.search(text):
        if re.search(r"(?:^|\s)र\s*\d", text):
            review = True  # OCR may misread the rupee sign as a letter.
        values = re.findall(r"\b\d[\d,]{3,}(?:\.\d+)?\b", text)
    if calendar or category == "Fees":
        if not values:
            return "", None, True
        if len(values) > 1:
            # An old/new row without explicit direction is ambiguous.
            if len(values) != 2:
                return "", None, True
            middle = text.split(values[0], 1)[1].split(values[1], 1)[0]
            if not OLD_NEW.search(middle) and not (REVISION.search(text) and middle.strip().lower() == "to"):
                return "", None, True
        try:
            key = date_key(values[-1]) if calendar else amount_key(values[-1])
            return values[-1], key, review
        except ValueError:
            return values[-1], None, True
    if len(text.split()) < 3 and not MANDATORY.search(text):
        review = True
    if title in ("Bid validity", "Delivery or completion") and len(values) == 1:
        duration = values[0].lower().translate(DEVANAGARI_DIGITS)
        for unit, english in (("दिन", "days"), ("दिवस", "days"), ("सप्ताह", "weeks"),
                              ("वर्ष", "years"), ("माह", "months"), ("महीने", "months")):
            if unit in duration:
                duration = duration.split(unit, 1)[0] + english
                break
        return values[0], duration, review
    return values[0] if len(values) == 1 else "", None, review


def evidence(item):
    return {k: item[k] for k in ("doc", "page", "text")}


def analyze(documents: list[dict]) -> dict:
    """Process the tender first, then amendments in the caller's order."""
    items, warnings = [], []
    active = defaultdict(list)
    seen = set()
    for doc, document in enumerate(documents):
        batch = defaultdict(list)
        count = 0
        for page, content in enumerate(document["pages"], 1):
            for (category, title), text in fragments(content):
                if UNCHANGED.search(text) and not REVISION.search(text):
                    continue
                normalized = PREFIX.sub("", text).casefold().strip(" .;")
                if (doc, normalized) in seen:
                    continue
                seen.add((doc, normalized))
                value, key, review = fact(category, title, text)
                row = {
                    "id": sha256(f"{doc}/{page}/{text}".encode()).hexdigest()[:16],
                    "category": category, "title": title, "text": text,
                    "page": page, "doc": doc, "previous": None, "value": value,
                    "status": "Review" if review else "Added" if doc else "Original",
                }
                batch[title].append((row, normalized, key))
                count += 1
                if count == 350:
                    break
            if count == 350:
                warnings.append(f"Document {doc+1} reached the 350-clause limit. Review the rest manually.")
                break
        if not count:
            warnings.append(f"Document {doc+1} has no recognised requirements. Check its text and layout.")
        for title, candidates in batch.items():
            # Only earlier documents can be superseded, never another row on this page.
            prior = active[title].copy()
            for record in candidates:
                item, normalized, key = record
                if any(normalized == old[1] for old in prior):
                    continue
                matches = prior
                clause = CLAUSE.search(item["text"])
                if clause:
                    matches = [old for old in prior if (m := CLAUSE.search(old[0]["text"]))
                               and m[1].translate(DEVANAGARI_DIGITS) == clause[1].translate(DEVANAGARI_DIGITS)]
                if len(candidates) > 1 and key is not None:
                    if any(other[2] != key for other in candidates):
                        item["status"] = "Review"
                if len(matches) == 1 and len(candidates) == 1:
                    previous, _, old_key = matches[0]
                    item["previous"] = evidence(previous)
                    if item["category"] in ("Fees", "Dates"):
                        matcher = MONEY if item["category"] == "Fees" else DATE
                        printed = matcher.findall(item["text"])
                        if len(printed) == 2 and key is not None:
                            try:
                                compare = amount_key if matcher == MONEY else date_key
                                if compare(printed[0]) != old_key:
                                    item["status"] = "Review"
                            except ValueError:
                                item["status"] = "Review"
                    if (key is not None and old_key is not None and key != old_key
                            and "Review" not in (item["status"], previous["status"])
                            and title != "Download window"):
                        item["status"] = "Changed"
                        items.remove(previous)
                        active[title].remove(matches[0])
                    elif key is not None and key == old_key and item["status"] != "Review":
                        # The unchanged value can carry new conditions. Keep them for review.
                        if not REVISION.search(item["text"]) and DATE.sub("", normalized).strip(" :") == DATE.sub("", matches[0][1]).strip(" :"):
                            continue
                        item["status"] = "Review"
                    else:
                        item["status"] = "Review"
                elif doc and (matches or REVISION.search(item["text"])):
                    item["status"] = "Review"
                active[title].append(record)
                items.append(item)
    if any("as per cpp portal" in " ".join(p.lower().split()) for d in documents for p in d["pages"]):
        warnings.append("Some terms refer to the CPP portal. Check the live portal for the current schedule.")
    if any(row["status"] == "Review" for row in items):
        warnings.append("Verify flagged clauses in the source. Conditions, unclear values or competing versions may apply.")
    return {"items": sorted(items, key=lambda row: (row["doc"], row["page"])), "warnings": warnings}
