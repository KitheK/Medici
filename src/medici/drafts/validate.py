"""Check a drafted email against the user's own facts and the posting (E12-1).

The check is deliberately strict: a name, tool, date or number it cannot trace is a problem, and the
model gets one more try. A name or tool in lower case is caught when it is a well-known tool, or
when it sits where a sentence names an employer, school or tool ("at brightforge", "my employer was
brightforge", "built with elixir", "riverbend college"). Word rules cannot tell an invented
lower-case name from an ordinary word anywhere else, and the check cannot judge whether an ordinary
sentence is true, so the user must still read the draft.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence

from medici.drafts.words import _forms, is_ordinary
from medici.posting.models import Posting
from medici.resume.schema.facts import UserFacts, allowed_tools

MIN_WORDS = 75
MAX_WORDS = 160
MAX_SUBJECT_CHARS = 80
# A normal draft uses one or two facts. More than this looks like a dump of the user's history.
MAX_EXPERIENCES = 2
MAX_SCHOOLS = 1
MAX_EXTRA_TOOLS = 4

_WORD = re.compile(r"(?<!\w)[^\W\d_](?:[\w+#]|[.'&](?=\w))*")
_NUMBER = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)(%|[A-Za-z]+)?")
_PERCENT = re.compile(r"(?<=\d)\s*(?:%|per\s?cent\b)", re.IGNORECASE)


_STOCK = "stock phrase"


def only_stock_phrases(problems: Sequence[str]) -> bool:
    """Whether stock phrases are all that ``check_draft`` found."""
    return bool(problems) and all(problem.startswith(f"{_STOCK} ") for problem in problems)


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Ordinary words that may start a sentence with a capital letter.
_OPENERS = _words(
    "a about after all also although an and another any applying are as asking at because before "
    "being besides between beyond both building but by can computer could currently did do does "
    "don't during each either even every finding first for from getting given had happy has have "
    "having helping here how however i if in instead interested is it its knowing last later "
    "learning lately like looking making many maybe more most much my new next no not nothing now "
    "of on once one or other our outside over part perhaps please question questions reading "
    "recently right running same second seeing she he since small so some someone something "
    "sometimes still student studying taking testing thank thanks that the their then there these "
    "they this those though through to today together under until up using very was we were what "
    "when whenever where whether which while who why will with within without working would "
    "writing yes yet you your"
)
# Tool names worth noticing without a capital. "go" and "node" are left out as everyday words.
_LOWERCASE_TOOLS = _words(
    "airflow angular ansible aws azure cassandra clojure cobol css cuda dart django docker "
    "dynamodb elasticsearch elixir erlang fastapi figma firebase flask flutter fortran gcp github "
    "gitlab golang grafana graphql hadoop haskell html java javascript jenkins jira julia kafka "
    "keras kotlin kubernetes laravel linux lua matlab mongodb mysql nginx numpy ocaml opencv "
    "pandas perl php postgres postgresql powershell prometheus python pytorch rabbitmq react "
    "redis redux ruby rust scala selenium snowflake splunk sql sqlite svelte tableau tensorflow "
    "terraform typescript unix vue webpack zig"
)
# Everyday words that may follow "at", "with", "in" or "using" where a name or tool could go.
_EVERYDAY = _OPENERS | _words(
    "art arts big business care classes class classmates code coding college community confidence "
    "data depth detail engineering enough evenings everything first friends general grad graduate "
    "hackathons help here high home itself junior law least length less life little local lunch "
    "medical mind more myself night nights old online others parallel particular people person "
    "practice private production public random real research scale school small state stuff "
    "summer team teammates teams tech technical tests them theory things time times too total "
    "uni university weekends well work"
    " busy care close demanding far friendly fun good great hard huge large nearby new quiet "
    "remote tiny tough young"
)
_LOWER_NAME = r"([a-z][\w&'-]*)"
_PHRASE_END = r"(?=\s*(?:[.,;:!?)]|$)|\s+(?i:and|or|to|for|at|in|on|before|as|which)\b)"
# Wherever a draft says what an employer, school or tool is, the name in that place must be known.
_STATED_NAMES = (
    re.compile(
        r"\b(?i:employer|company|school|university|college|uni|startup|firm|workplace|client)"
        r"\s*(?:,|:|\s(?i:is|was)(?:\s(?i:called|named))?|\s(?i:called|named))\s+" + _LOWER_NAME
    ),
    re.compile(
        r"\b(?i:job|internship|co-op|placement|role|position|term)\s+(?i:is|was)\s+(?i:at|with)\s+"
        + _LOWER_NAME
    ),
    re.compile(
        r"\b(?i:worked|work|working|interned|volunteered|freelanced|employed)\s+"
        r"(?:(?:\w+ly|also|briefly|part-time|full-time)\s+)?(?i:for|by)\s+" + _LOWER_NAME
    ),
    re.compile(
        r"\b(?i:studied|study|studying|enrolled|graduated|graduating|transferred)\s+"
        r"(?i:at|from)\s+" + _LOWER_NAME
    ),
    re.compile(
        r"\b(?i:built|written|wrote|made|coded|developed|implemented|runs|ran|running|powered)\s+"
        r"(?i:with|in|using|on)\s+" + _LOWER_NAME + _PHRASE_END
    ),
)
# Lower-case words that end a school's or company's name, as in "riverbend college".
_LOWERCASE_ORG_WORDS = _words("academy college corp inc institute labs ltd polytechnic university")
# Where a claim names a place: "at brightforge", "joined brightforge".
_PLACE_SLOT = re.compile(r"\b(?i:at|joined|attended|attend|attending)\s+([a-z][\w&'-]*)")
# Where a claim names a tool, when the word ends the phrase: "in elixir.", "using zorblang and".
_TOOL_SLOT = re.compile(
    r"\b(?i:in|using|with|on|know|knew|use|used|learned|learnt)\s+([a-z][\w+#'-]*)"
    r"(?=\s*(?:[.,;:!?)]|$)|\s+(?i:and|or|to|for|at|in|on|together|too|before|every|as|which)\b)"
)
_SAME_TOOL = {
    "golang": "go",
    "js": "javascript",
    "k8s": "kubernetes",
    "postgres": "postgresql",
    "postgresql": "postgres",
}
_ORG_WORDS = _words(
    "academy analytics bank college corp foundation group hospital inc institute labs ltd "
    "polytechnic school software systems technologies university"
)
_MONTHS = {
    "january": "jan",
    "february": "feb",
    "march": "mar",
    "april": "apr",
    "june": "jun",
    "july": "jul",
    "august": "aug",
    "september": "sep",
    "october": "oct",
    "november": "nov",
    "december": "dec",
}
# Digits that mean the same, or "" when only the word itself will do.
_NUMBER_WORDS = {
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "dozen": "12",
    "fifteen": "15",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "seventy": "70",
    "eighty": "80",
    "ninety": "90",
    "hundred": "100",
    "thousand": "1000",
    "million": "1000000",
    "dozens": "",
    "hundreds": "",
    "thousands": "",
    "millions": "",
    "doubled": "",
    "tripled": "",
    "quadrupled": "",
    "halved": "",
}
_TWO_OF = re.compile(
    r"\btwo\s+(?:\w+\s+)?(?:years|months|terms|semesters|internships|jobs|roles|projects|"
    r"companies|degrees|courses|co-ops)\b",
    re.IGNORECASE,
)
_PAST_TIME = re.compile(
    r"\b(?:last|past|previous)\s+(?:summer|fall|autumn|winter|spring|year|month|week|term|"
    r"semester)\b",
    re.IGNORECASE,
)
# "a 15 minute call" is the ask, not a fact, so long as it is in the question.
_CALL_LENGTH = re.compile(
    r"\b(?:5|10|15|20|30|five|ten|fifteen|twenty|thirty)[- ]min(?:ute)?s?\b(?=[^.!?\n]*\?)",
    re.IGNORECASE,
)

_LINKS = (
    re.compile(r"\b[a-z][a-z0-9+.-]*://\S*|\bmailto:\S*", re.IGNORECASE),
    re.compile(r"\S*@\S*"),
    re.compile(r"\bdot\s+(?:com|ca|net|org|io|dev|app|co|test|invalid)\b", re.IGNORECASE),
    re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"),
)
_DOMAIN = re.compile(r"(?<!\w)[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,}\b(?:/\S*)?")
_PHONE = re.compile(r"\+?\(?\d[\d ().-]{7,}\d")

_GREETING = re.compile(
    r"^\s*(?:(?:hi|hello|hey|dear|greetings|good (?:morning|afternoon|evening)|to whom)\b"
    r"|(?:to|cc|bcc|from|subject|attn|attention)\s*:).*$",
    re.IGNORECASE | re.MULTILINE,
)
_SIGNOFF = re.compile(
    r"^\s*(?:(?:all the |very )?best(?: regards| wishes)?|(?:kind |warm )?regards|"
    r"(?:many )?thanks(?: so much| again)?|thank you|sincerely|cheers|yours(?: \w+)?)"
    r"\s*[,.!]?\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_SHORT_COMMA_LINE = re.compile(r"^\s*(?:\S+\s+){0,3}\S+,\s*$", re.MULTILINE)
_PASS_ON = re.compile(
    r"\b(?i:forward|pass|send|share|reply|write|copy|cc|introduce|connect|talk|speak)\b"
    r"[^.!?\n]{0,40}?\b(?i:to|with)\s+([A-Z][\w'-]*)"
)

_FALSE_CLAIMS = re.compile(
    r"\bmutual\b|\breferr(?:ed|al)\b|\b(?:we|I)(?:'ve| have)?\s+(?:met|spoke|talked|chatted)\b|"
    r"\b(?:meeting|speaking with|talking to|chatting with) you\b|\bdiscussed\b|"
    r"\bintroduced (?:me|us)\b|\b(?:our|a) (?:shared )?connection\b|\bfellow\b|\balum\w*|"
    r"\b(?:friend|colleague|classmate|professor|someone|teammate)\b[^.!?\n]{0,40}"
    r"\b(?:mentioned|suggested|recommended|told|referred)\b|\blinkedin\b|"
    r"\byour (?:recent |own )?(?:profile|background|career|post|posts|talk|blog|article|bio|"
    r"journey|experience|e-?mail|address|contact|name|page|details)\b|\byour work on\b|"
    r"\bI(?:'ve| have)? (?:also )?(?:know|knew|saw|see|seen|noticed|read|heard|understand|"
    r"learned) (?:that )?you\b|"
    r"\b(?:already|just) applied\b|\bapplied (?:for|online|to (?:the|this|your))\b|"
    r"\bsubmitted (?:my|an) application\b|\bmy application\b|\battach(?:ed|ing|ment)?\b|"
    r"\benclosed\b|\bfollowing up\b",
    re.IGNORECASE,
)
_STOCK_PHRASES = re.compile(
    r"\bhope (?:this|you|all)\b|\bfinds you\b|\breach(?:ing|ed)? out\b|\bpassionate\b|"
    r"\bpassion for\b|\bthrilled\b|\bexcited\b|\badmir\w+|\bimpress\w+|\binspir\w+|\bamazing\b|"
    r"\bincredible\b|\bfantastic\b|\boutstanding\b|\bworld-class\b|\bcutting-edge\b|"
    r"\binnovative\b|\b(?:perfect|great|ideal|strong|excellent) (?:fit|match|candidate)\b|"
    r"\bdream (?:job|role|company)\b|\bquick question\b|\bpick your brain\b|"
    r"\bhit the ground running\b|\bfast-paced\b|\bleverag\w+|\bdelv\w+|\bproven track record\b|"
    r"\bvaluable insights?\b|\baligns?\b[^.!?\n]{0,20}\bwith\b|\bunique opportunity\b",
    re.IGNORECASE,
)

_OWN_CLAIM = re.compile(
    r"\bI(?:'ve| have| had)?\s+(?:(?:\w+ly|also|first|already|once|even|just|since)\s+)*"
    r"(?:built|used|use|worked|work|wrote|made|created|developed|designed|deployed|led|ran|run|"
    r"shipped|maintained|managed|learned|learnt|taught|studied|tested|improved|set up|helped|"
    r"spent|interned|programmed|coded|joined|attended|"
    r"know(?!\s+(?:that|the|how|your|this|what)\b))\b|"
    r"\bI(?:'ve| have| had)\s+been\s+(?:using|working|building|running|writing|learning)\b|"
    r"\bI'd\s+(?:(?:already|also|once|just)\s+)*(?:built|used|worked|written|made|shipped)\b|"
    r"\bI(?:'m| am| was)\s+(?:\w+ly\s+)?(?:comfortable|familiar|experienced|proficient|skilled|"
    r"good|employed)\s+(?:with|in|at|using)\b|"
    r"\bI(?:'m| am| was)\s+(?:(?:also|still|now|\w+ly)\s+)?an?\b|"
    r"\b(?:I have|I've had|I've got|my)\s+(?:\w+\s+){0,3}?(?:experience|background|work|job|"
    r"internship|time)\s+(?:with|in|at|on|using)\b",
    re.IGNORECASE,
)
_CLAIM_END = re.compile(
    r"[.;!?](?=\s|$)|\n|\s-\s|—|–|,?\s+(?:which|so|but|while|because|like|similar|relevant|"
    r"whereas|where|since|looking|interested|applying|hoping)\b|"
    r",?\s+and\s+(?:the|your|I|I'm|I'd|that|this|it|what)\b",
    re.IGNORECASE,
)

_FANCY_CHARACTERS = str.maketrans({"\t": " ", "’": "'", "‘": "'", "“": '"', "”": '"'})


class DraftRejectedError(ValueError):
    """The model's last try at a draft broke a rule. ``problems`` lists what, for the user to read.

    The text may repeat words the model invented, so show it to the user but do not log it.
    """

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems = tuple(problems)
        super().__init__(
            "could not write a draft that passes the checks: " + "; ".join(self.problems)
        )


def clean_text(text: str) -> str:
    """Plain characters and tidy spacing, so look-alike characters cannot slip past a check."""
    plain = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").translate(_FANCY_CHARACTERS)
    lines = (re.sub(r" {2,}", " ", line).strip() for line in plain.strip().split("\n"))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def _present(values: Iterable[str | None]) -> list[str]:
    return [clean_text(value) for value in values if value and value.strip()]


def _numbers(text: str) -> list[str]:
    found = _NUMBER.finditer(_PERCENT.sub("%", text))
    return [m.group(1).rstrip(",").replace(",", "") + (m.group(2) or "").lower() for m in found]


def _stem(word: str) -> str:
    return word.split("'")[0]


class _Vocabulary:
    """The words and numbers a set of source strings can vouch for."""

    def __init__(self, names: Iterable[str | None], free_text: Iterable[str | None]) -> None:
        name_strings = _present(names)
        strings = name_strings + _present(free_text)
        self.text = "\n".join(strings).casefold()
        # Names match in any case. Words from running text must match exactly, so that "go" in a
        # sentence does not vouch for the language Go.
        self._exact = self._collect(strings)
        self._folded = {word.casefold() for word in self._collect(name_strings)}
        if "computer science" in self.text:
            self._folded.add("cs")
        self.words = {word.casefold() for word in self._exact}
        self._numbers = {number for string in strings for number in _numbers(string)}
        # Neighbouring words, to notice real words joined into a new name.
        self.runs: set[tuple[str, ...]] = set()
        for string in strings:
            words = [m.group().casefold() for m in _WORD.finditer(string)]
            self.runs.update(zip(words, words[1:], strict=False))
            self.runs.update(zip(words, words[1:], words[2:], strict=False))

    @staticmethod
    def _collect(strings: Iterable[str]) -> set[str]:
        words = {match.group() for string in strings for match in _WORD.finditer(string)}
        return words | {_stem(word) for word in words}

    def has_word(self, word: str) -> bool:
        return self._has_form(word) or self._has_form(_stem(word))

    def _has_form(self, word: str) -> bool:
        folded = word.casefold()
        if word in self._exact or folded in self._folded:
            return True
        if word.endswith("s") and word[:-1].isupper() and word[:-1] in self._exact:
            return True  # "APIs" when the source says "API"
        if _SAME_TOOL.get(folded) in self._folded:
            return True
        # "August" when the source says "Aug 2026", and the other way round.
        month = _MONTHS.get(folded, folded if folded in _MONTHS.values() else None)
        return month is not None and bool(
            re.search(rf"\b{month}[a-z]*\.?,?\s+\d", self.text) and word[0].isupper()
        )

    def has_number(self, number: str) -> bool:
        return number in self._numbers


def _fact_names(facts: UserFacts) -> list[str | None]:
    names: list[str | None] = [*facts.tools, *facts.certificates, *facts.spoken_languages]
    for employer in facts.employers:
        names += [employer.name, employer.title, employer.location, employer.start, employer.end]
        names.append(employer.kind)
    for school in facts.schools:
        names += [school.name, school.degree, school.location, school.start, school.end]
        names += [*school.awards, *school.courses]
    for project in facts.projects:
        names += [project.name, project.start, project.end, *project.tools]
    return names


def _fact_bullets(facts: UserFacts) -> list[str]:
    return [bullet for entry in (*facts.employers, *facts.projects) for bullet in entry.bullets]


def _starts_sentence(text: str, start: int) -> bool:
    before = text[:start].rstrip(" \"'(")
    return not before or before[-1] in ".!?:\n"


def _is_ordinary(text: str, match: re.Match[str]) -> bool:
    """True for "I" anywhere and for everyday words that only have a capital to open a sentence."""
    word, stem = match.group(), _stem(match.group())
    if stem == "I":
        return True
    everyday = stem.casefold() in _OPENERS or word.casefold() in _OPENERS
    one_capital = stem[1:] == stem[1:].lower()
    return everyday and one_capital and _starts_sentence(text, match.start())


def _notable_words(text: str) -> list[re.Match[str]]:
    """Words that look like a name or a tool: a capital, a digit, or a known tool name."""
    return [
        match
        for match in _WORD.finditer(text)
        if (
            any(char.isupper() or char.isdigit() for char in match.group())
            or match.group().casefold() in _LOWERCASE_TOOLS
        )
        and not _is_ordinary(text, match)
    ]


def _blank(text: str, match: re.Match[str]) -> str:
    return text[: match.start()] + " " * len(match.group()) + text[match.end() :]


def _take_out_links(text: str, own: _Vocabulary, company: str) -> tuple[str, bool]:
    """Blank every link, address and phone number, and say whether there was one."""
    found = False
    for pattern in _LINKS:
        for match in pattern.finditer(text):
            text, found = _blank(text, match), True
    for match in _DOMAIN.finditer(text):
        token = match.group()
        is_name = token.casefold() == company.casefold() or own.has_word(token)
        if not is_name and not token.casefold().endswith(".js"):
            text, found = _blank(text, match), True
    for match in _PHONE.finditer(text):
        if sum(char.isdigit() for char in match.group()) >= 10:
            text, found = _blank(text, match), True
    return text, found


def _organisation_problems(text: str, runs: set[tuple[str, ...]], known: set[str]) -> list[str]:
    """Real words joined into a new name, such as one company's name with another's "Labs"."""
    problems = []
    matches = list(_WORD.finditer(text))
    for index, match in enumerate(matches):
        word = match.group()
        if word in _LOWERCASE_ORG_WORDS and index:
            before = matches[index - 1].group()
            if before.islower() and before not in known | _EVERYDAY:
                problems.append(f"unknown name: '{before} {word}'")
            continue
        if not word[0].isupper() or word.casefold() not in _ORG_WORDS:
            continue
        following = tuple(m.group().casefold() for m in matches[index + 1 : index + 3])
        if following[:1] == ("of",):
            if (word.casefold(), *following) not in runs:
                problems.append(f"unknown name: '{word} of ...'")
            continue
        if following and (word.casefold(), following[0]) in runs:
            continue
        previous = matches[index - 1] if index else None
        if (
            previous is not None
            and text[previous.end() : match.start()] == " "
            and previous.group()[0].isupper()
            and not _is_ordinary(text, previous)
            and (previous.group().casefold(), word.casefold()) not in runs
        ):
            problems.append(f"unknown name: '{previous.group()} {word}'")
    return problems


def _number_problems(text: str, sources: tuple[_Vocabulary, ...]) -> list[str]:
    text = _CALL_LENGTH.sub(" ", text)
    problems = [
        f"unknown number: {number!r}"
        for number in _numbers(text)
        if not any(source.has_number(number) for source in sources)
    ]
    phrases = [(match.group(), "2") for match in _TWO_OF.finditer(text)]
    phrases += [
        (match.group(), _NUMBER_WORDS[match.group().casefold()])
        for match in _WORD.finditer(text)
        if match.group().casefold() in _NUMBER_WORDS
    ]
    for phrase, digits in phrases:
        in_words = re.compile(rf"\b{re.escape(phrase.casefold())}\b")
        if not any(in_words.search(s.text) or s.has_number(digits) for s in sources):
            problems.append(f"unknown number: {phrase!r}")
    problems += [
        f"unknown date: {match.group()!r}"
        for match in _PAST_TIME.finditer(text)
        if not any(match.group().casefold() in source.text for source in sources)
    ]
    return problems


def _sentence_before(text: str, end: int) -> str:
    """The start of the sentence that ``end`` is in, up to ``end``."""
    start = max(text.rfind(mark, 0, end) for mark in ".!?\n") + 1
    return text[start:end].strip()


def _stated_name_problems(text: str, own: _Vocabulary, job: _Vocabulary) -> list[str]:
    """A lower-case employer, school or tool in a sentence that says what it is."""
    known = own.words | job.words | _EVERYDAY
    found = [
        match.group(1)
        for pattern in _STATED_NAMES
        for match in pattern.finditer(text)
        if match.group(1).casefold() not in known
    ]
    return [f"unknown name or tool: {word!r}" for word in dict.fromkeys(found)]


def _claim_problems(text: str, own: _Vocabulary, job: _Vocabulary) -> list[str]:
    """The posting's tools, names and numbers told as if they were the user's own history."""
    borrowed: list[str] = []
    invented: list[str] = []
    for claim in _OWN_CLAIM.finditer(text):
        rest = text[claim.end() :]
        end = _CLAIM_END.search(rest)
        clause = rest[: end.start()] if end else rest
        words = [match.group() for match in _notable_words(clause)]
        borrowed += [w for w in words if not own.has_word(w) and job.has_word(w)]
        borrowed += [n for n in _numbers(clause) if not own.has_number(n) and job.has_number(n)]
        # A name or tool written in lower case, in the place a claim would name it.
        claimed = claim.group() + clause
        opening = re.match(r"At\s+([a-z][\w&'-]*)", _sentence_before(text, claim.start()))
        if opening:
            claimed = f"at {opening.group(1)} {claimed}"
        for slot in (_PLACE_SLOT, _TOOL_SLOT):
            invented += [
                match.group(1)
                for match in slot.finditer(claimed)
                if match.group(1).casefold() not in own.words | job.words | _EVERYDAY
            ]
    problems = [f"{item!r} is in the posting but not in the user's experience" for item in borrowed]
    return problems + [f"unknown name or tool: {word!r}" for word in dict.fromkeys(invented)]


def _mentions(name: str, text: str, job: _Vocabulary) -> bool:
    """True when ``text`` names this entry in full, or by a telling word of its name."""
    name = clean_text(name)
    if re.search(rf"(?<!\w){re.escape(name.casefold())}(?!\w)", text.casefold()):
        return True
    telling = {
        match.group()
        for match in _WORD.finditer(name)
        if match.group()[0].isupper()
        and match.group().casefold() not in _ORG_WORDS | _OPENERS
        and not job.has_word(match.group())
    }
    return any(_stem(match.group()) in telling for match in _WORD.finditer(text))


def _fact_use_problems(text: str, facts: UserFacts, job: _Vocabulary) -> list[str]:
    experiences = {entry.name for entry in (*facts.employers, *facts.projects)}
    used = sum(_mentions(name, text, job) for name in experiences)
    schools = sum(_mentions(name, text, job) for name in {school.name for school in facts.schools})
    tools = [
        tool
        for tool in allowed_tools(facts)
        if re.search(rf"(?<!\w){re.escape(clean_text(tool))}(?![\w+#])", text, re.IGNORECASE)
    ]
    extra_tools = [tool for tool in tools if tool not in job.text]
    if not used and not schools and not tools:
        return ["the draft does not use any of the user's own facts"]
    if used > MAX_EXPERIENCES or schools > MAX_SCHOOLS or len(extra_tools) > MAX_EXTRA_TOOLS:
        return ["the draft lists too many of the user's facts; use one or two"]
    return []


def _is_about_the_role(text: str, posting: Posting) -> bool:
    company = clean_text(posting.company or "").casefold()
    if company and company in text.casefold():
        return True
    title = {m.group().casefold() for m in _WORD.finditer(clean_text(posting.title or ""))}
    said = {m.group().casefold() for m in _WORD.finditer(text)}
    return bool(title) and 2 * len(title & said) >= len(title)


def _shape_problems(subject: str, message: str) -> list[str]:
    problems = []
    if not subject or "\n" in subject or len(subject) > MAX_SUBJECT_CHARS:
        problems.append(f"the subject must be one line of at most {MAX_SUBJECT_CHARS} characters")
    if re.match(r"\s*(?:re|fwd?|aw)\s*:", subject, re.IGNORECASE):
        problems.append("the subject must not look like a reply or a forward")
    words = len(message.split())
    if not MIN_WORDS <= words <= MAX_WORDS:
        problems.append(f"the message has {words} words; it needs {MIN_WORDS} to {MAX_WORDS}")
    if message.count("?") != 1:
        problems.append("the message must ask exactly one question")
    if _SIGNOFF.search(message) or _SHORT_COMMA_LINE.search(message):
        problems.append("the message must not have a sign-off or a line that addresses someone")
    text = f"{subject}\n{message}"
    if re.search(r"[\[\]<>{}]", text):
        problems.append("the draft must not have brackets, markup or blanks to fill in")
    if any(unicodedata.category(char)[0] == "C" for char in text if char != "\n"):
        problems.append("the draft must not have hidden characters")
    return problems


def _unsourced_word_problems(
    text: str, sources: tuple[_Vocabulary, ...], others: set[str]
) -> list[str]:
    """Every word must be ordinary English or come from the posting, the role or the user's facts.

    This is what catches an invented name in lower case, wherever it sits in a sentence.
    """
    known = {form for source in sources for word in source.words for form in _forms(word)}
    problems = []
    for match in _WORD.finditer(text):
        word = match.group()
        if is_ordinary(word) or _stem(word) in others:
            continue
        folded = word.casefold()
        if any(form in known for form in _forms(folded)) or any(
            source.has_word(word) for source in sources
        ):
            continue
        problems.append(f"word not in the posting, the role or your facts: {word!r}")
    return problems


def check_draft(
    subject: str,
    message: str,
    *,
    posting: Posting,
    person_role: str,
    facts: UserFacts,
) -> list[str]:
    """Return every problem with a model-written subject and message; empty means it may be shown.

    ``message`` is the text between the greeting and the sign-off, which code adds itself.
    """
    subject, message = clean_text(subject), clean_text(message)
    company = clean_text(posting.company or "")
    own = _Vocabulary(_fact_names(facts), _fact_bullets(facts))
    job = _Vocabulary((posting.company, posting.title, person_role), (posting.team_text,))
    sources = (own, job)

    problems = _shape_problems(subject, message)
    if _GREETING.search(message):
        problems.append("the message must not have a greeting or a recipient line")
        message = _GREETING.sub("", message)
    text, had_link = _take_out_links(f"{subject}\n\n{message}", own, company)
    if had_link:
        problems.append("the draft must not have a link, address or phone number")

    # Someone else the posting names is never who this email is for, or about.
    known = _Vocabulary((company, posting.title, *_fact_names(facts)), ())
    contact_words = (m.group() for m in _WORD.finditer(clean_text(posting.named_contact or "")))
    others = {word for word in contact_words if not known.has_word(word)}
    passed_on = any(
        not known.has_word(match.group(1)) and match.group(1).casefold() not in _LOWERCASE_TOOLS
        for match in _PASS_ON.finditer(text)
    )
    if passed_on or any(_stem(match.group()) in others for match in _WORD.finditer(text)):
        problems.append("the draft must not name another person or ask to pass it on to one")

    for pattern, label in ((_FALSE_CLAIMS, "claim"), (_STOCK_PHRASES, _STOCK)):
        problems += [
            f"{label} that must not be made: {match.group()!r}"
            for match in pattern.finditer(text)
            if match.group().casefold() not in own.text
        ]
    problems += [
        f"unknown name, tool or date: {match.group()!r}"
        for match in _notable_words(text)
        if _stem(match.group()) not in others
        and not any(source.has_word(match.group()) for source in sources)
    ]
    problems += _unsourced_word_problems(text, sources, others)
    problems += _organisation_problems(text, own.runs | job.runs, own.words | job.words)
    problems += _number_problems(text, sources)
    problems += _claim_problems(text, own, job)
    problems += _stated_name_problems(text, own, job)
    problems += _fact_use_problems(text, facts, job)
    if not _is_about_the_role(text, posting):
        problems.append("the draft must name the company or the role")
    return list(dict.fromkeys(problems))
