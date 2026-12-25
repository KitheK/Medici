"""Read a text as a list of skills and meaningful words, so that two texts can be compared.

Every step looks at each word once, or a few times at most, so a long text takes only a little
longer than a short one, whatever is in it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

# Skills that postings commonly name, and other ways to write each. The only such list in Medici.
KNOWN: dict[str, tuple[str, ...]] = {
    "Python": ("python3",),
    "Java": (),
    "JavaScript": ("js", "java script", "es6", "ecmascript"),
    "TypeScript": ("ts", "type script"),
    "C": (),
    "C++": ("cpp",),
    "C#": ("csharp", "c sharp"),
    "Objective-C": (),
    "Go": ("golang",),
    "Rust": (),
    "Kotlin": (),
    "Swift": (),
    "Ruby": (),
    "Ruby on Rails": ("rails",),
    "PHP": (),
    "Scala": (),
    "Perl": (),
    "R": (),
    "MATLAB": (),
    "SQL": (),
    "SQL Server": ("mssql",),
    "PostgreSQL": ("postgres", "postgre sql", "psql"),
    "MySQL": ("my sql",),
    "MongoDB": ("mongo", "mongo db"),
    "Redis": (),
    "Snowflake": (),
    "HTML": ("html5",),
    "CSS": ("css3",),
    "React": ("reactjs", "react.js"),
    "React Native": (),
    "Angular": ("angularjs", "angular.js"),
    "Vue": ("vuejs", "vue.js"),
    "Next.js": ("nextjs",),
    "Node.js": ("nodejs", "node"),
    "Express": ("expressjs", "express.js"),
    "Django": (),
    "Flask": (),
    "FastAPI": ("fast api",),
    "Spring": (),
    "Spring Boot": ("springboot",),
    ".NET": ("dotnet", ".net core"),
    "GraphQL": ("graph ql",),
    "REST": ("restful", "rest api", "restful api"),
    "Git": (),
    "Linux": (),
    "Bash": (),
    "Docker": (),
    "Kubernetes": ("k8s",),
    "Terraform": (),
    "AWS": ("amazon web services",),
    "Azure": ("microsoft azure",),
    "GCP": ("google cloud", "google cloud platform"),
    "Spark": ("apache spark", "pyspark"),
    "Airflow": ("apache airflow",),
    "Kafka": ("apache kafka",),
    "Hadoop": (),
    "Pandas": (),
    "NumPy": (),
    "PyTorch": (),
    "TensorFlow": ("tensor flow",),
    "scikit-learn": ("sklearn", "scikit"),
    "Machine learning": ("ml",),
    "Tableau": (),
    "Power BI": ("powerbi",),
    "Excel": ("ms excel", "microsoft excel"),
    "PowerPoint": ("power point",),
    "Salesforce": (),
    "QuickBooks": (),
    "Photoshop": ("adobe photoshop",),
    "Figma": (),
    "ROS": ("ros2",),
    "RTOS": (),
    "Embedded C": (),
    "FPGA": (),
    "Verilog": ("systemverilog", "system verilog"),
    "VHDL": (),
    "PCB": (),
    "SolidWorks": ("solid works",),
    "AutoCAD": ("auto cad",),
    "Unity": (),
    "Unreal": ("unreal engine",),
    "Android": (),
    "iOS": (),
    "CI/CD": ("cicd", "continuous integration"),
    "Jenkins": (),
    "Jira": (),
    "Agile": (),
}

# Short and long forms of one thing that is a subject rather than a skill. They count as words.
SUBJECTS: dict[str, tuple[str, ...]] = {
    "artificial intelligence": ("ai",),
    "natural language processing": ("nlp",),
    "user interface": ("ui",),
    "user experience": ("ux",),
    "quality assurance": ("qa",),
    "operating system": ("os",),
    "database": ("db",),
    "human resources": ("hr",),
    "information technology": ("it",),
    "computer science": (),
    "front end": ("frontend",),
    "back end": ("backend",),
    "full stack": ("fullstack",),
}

# Names that are also everyday words or letters ("go", "rest", "it") count only as written here.
_AS_WRITTEN = {
    **{
        name.casefold(): name
        for name in "C R Go Swift Rust Spring Unity REST Excel Ruby Spark Express ML TS".split()
    },
    **{name.casefold(): name for name in "Node AI UI UX QA OS DB HR IT ROS".split()},
    # Not on the list above, but often among a user's own tools.
    **{
        name.casefold(): name
        for name in (
            "Access Word Outlook Teams Sketch Notion Slack Chef Puppet Ant Maven Make Sheets"
            " Blender Linear Segment Dash Processing Illustrator Premiere Julia Dart Scratch Ada"
            " Crystal Elm Nest Next Helm Vault Consul Packer Salt Postman Ray Pages Numbers"
            " Keynote Windows Canvas Bootstrap Assembly"
        ).split()
    },
}
# Even as written, a name followed or preceded by one of these is the everyday word.
_NOT_BEFORE = {
    "go": "to above beyond the getter live home far out back".split(),
    "spring": "term semester internship intern co coop session break cohort summer fall winter"
    " season start".split(),
    "swift": "response action resolution".split(),
    "excel": "in at".split(),
    "rust": ["belt"],
    "react": "to quickly swiftly fast appropriately promptly calmly".split(),
    "access": ["to"],
    "express": ["interest"],
    "ts": ["sci"],
    "rest": "assured of".split(),
}
_LETTER_LABELS = frozenset(
    "series class vitamin grade hepatitis section appendix schedule tier type category".split()
)

_ORDINARY = """
a about above across after again against all almost along already also although always am among an
and another any anyone anything are around as at away back be because been before behind being
below best better between beyond both but by came can cannot come could day days did do does doing
done down during each early either else enough etc even every everyone everything few find first
for from full further get give go going good got great had has have having he hello her here hers
high him his how however i if in including instead into is it its itself just keep kind know large
last late least less let life like little long look lot made make making many may maybe me might
mine more most much must my near need never new next no nor not nothing now of off often old on
once one only onto open or other others our out over own part per perhaps place please put quite
rather real really right same say see seem set several shall she should show side since small so
some someone something soon still such take than thank that the their them then there these they
thing things this those though through thus time times to today together too top toward towards two
three four five six seven eight nine ten hundred thousand million turn under until up upon us use
used user using usually various very via want was way ways we well were what whatever when where
whether which while who whole whom whose why will with within without word world would yes yet you
your yours yourself january february march april june july august september october november
december jan feb mar apr jun jul aug sep sept oct nov dec monday tuesday wednesday thursday friday
saturday sunday spring summer fall autumn winter
"""
_POSTINGS_SAY = """
ability able academic accept achieve additional advantage ambitious annual applicable applicant
application apply area aspect asset attitude available award background base based basic basis
become begin benefit bonus bring build building built business campus candidate career challenge
challenging chance clear close closely co-op coach colleague collaborate collaboration
collaborative college comfortable commit commitment communicate communication company compensation
competitive complete comprehensive concept confident consider contact continue contribute coop core
cover create creative culture curiosity curious currently daily date deadline dedicated degree
deliver delivery demonstrate department description desire desired detail detailed develop
developer developing development different directly discover drive driven dynamic eager education
effective effectively efficient email employee employees employment encourage energetic engaged
engineer engineering enjoy ensure entry environment equivalent essential excellent exciting expect
expectation experience experienced explore exposure familiar familiarity fast feedback field
flexible focus follow fun fundamental future general global goal graduate graduating graduation
group grow growing growth hand hands hard head health hire hiring holiday hour hybrid idea ideal
ideally immediate impact important improve improvement individual industry information initiative
innovation innovative insurance interest interested intern internal internship interview involve
involved job join junior key knowledge language leading learn learning level leverage location main
maintain major meaningful meet member mentor mentorship minimum mission month motivated multiple
nice offer office ongoing onsite opportunity oral organization organisation overall paced paid
paragraph participate partner passion passionate pay people perform perfect person personal
perspective plan player plus position positive possible posting potential practical practice prefer
preferable preferably preferred previous prior proactive problem process produce professional
proficiency proficient progress proud provide pursue pursuing qualified qualification quality
question quick quickly range ready receive recent recruit recruiter recruiting recruitment related
regardless relationship relevant remote report require required requirement resource respect
responsibility responsible result resume review role run salary scale schedule school self semester
senior serve share ship similar site skill skilled smart solid solution solve solving specific
staff start state status step strong student study success successful successfully summary task
team teammate teamwork tech technical technique technology term thinking thrive title together tool
track train training trust type typical understand understanding undergraduate unique university
update vacation valuable value variety verbal vision visit week welcome willing willingness work
worker working workplace written year
"""
# Verbs and notices found in almost every posting. They count when the role's own title has them.
_ONLY_FROM_TITLE = """
accommodation age analysis assist citizenship color colour coordinate creed customer design
disability discrimination diverse diversity document employer equal equity ethnicity event
expression gender help identity implement inclusion inclusive lead leader leadership legal manage
management manager marital national operate operation organize orientation origin policy present
presentation privacy product program project protected race regard religion religious service sex
sexual support system veteran write writing
"""

MAX_POSTING = 60_000  # characters read of a posting, as many as can be pasted
MAX_LINE = 2_000  # and of one point, title or course
_LONGEST_NAME = 5  # words in a skill's name

_TOKEN = re.compile(
    r"(?:(?<![^\W_])|(?<=asp))\.net\b|(?<![^\W_])(?:c\+\+|[cfj]#)|[^\W_]+", re.IGNORECASE
)
# Addresses are not words about a job. The lengths are bounded, so nothing is read twice over.
_ADDRESS = re.compile(r"https?://\S{1,2000}|(?<![\w.+-])[\w.+-]{1,64}@[\w.-]{1,255}")
_JOIN = re.compile(r"\s{0,2}[/&-]\s{0,2}|\s{1,3}|[.']")


@dataclass(frozen=True, slots=True)
class _Token:
    text: str
    fold: str
    joined: bool  # to the word before it, with nothing but a space, a hyphen or the like between
    glued: bool  # beside a hyphen, & or the like: the C of "C-level", the R of "R&D"


def _tokens(text: str) -> list[_Token]:
    text = _ADDRESS.sub(" , ", text)
    found, end = [], -9
    for match in _TOKEN.finditer(text):
        gap = text[end : match.start()] if 0 <= match.start() - end <= 5 and end >= 0 else None
        around = text[max(0, match.start() - 1) : match.start()] + text[match.end() :][:1]
        found.append(
            _Token(
                match.group(),
                match.group().casefold(),
                gap is not None and _JOIN.fullmatch(gap) is not None,
                any(mark in "-&+'\u2019\u2010\u2011" for mark in around),
            )
        )
        end = match.end()
    return found


_ODD = {
    "coding": "code",
    "coded": "code",
    "written": "write",
    "wrote": "write",
    "taught": "teach",
    "sold": "sell",
    "analyses": "analysis",
    "analyze": "analysis",
    "analyse": "analysis",
    "analyzed": "analysis",
    "analysed": "analysis",
    "analyzing": "analysis",
    "analysing": "analysis",
}
_VOWEL = re.compile("[aeiouy]")


def _singular(word: str) -> str:
    if word in ("apis", "kpis", "guis"):
        return word[:-1]
    if len(word) <= 3 or not word.endswith("s") or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("sses", "xes", "ches", "shes", "zzes")):
        return word[:-2]
    return word[:-1]


def stem(word: str) -> str:
    """One form for a word's plural and simple endings: test, tests, tested and testing."""
    word = _ODD.get(word, word)
    word = _singular(word)
    if word.endswith("ied") and len(word) > 4:
        word = word[:-3] + "y"
    for ending in ("ing", "ed"):
        rest = word[: -len(ending)]
        if word.endswith(ending) and len(rest) >= 4 and _VOWEL.search(rest):
            word = rest
            break
    if len(word) >= 4 and word[-1] == word[-2]:
        word = word[:-1]
    return word[:-1] if len(word) >= 5 and word.endswith("e") else word


def _stems(words: str) -> frozenset[str]:
    return frozenset(stem(word) for word in words.split())


_NEVER = _stems(_ORDINARY) | _stems(_POSTINGS_SAY)
_TITLE_ONLY = _stems(_ONLY_FROM_TITLE)


@dataclass(frozen=True, slots=True)
class Term:
    """A skill or a subject. Two ways to write one thing give equal terms."""

    name: str
    skill: bool = True
    known: bool = True


_Names = dict[tuple[str, ...], Term]


def _key(tokens: Iterable[_Token]) -> tuple[str, ...]:
    return tuple(_singular(token.fold) for token in tokens)


def _named(names: dict[str, tuple[str, ...]], *, skill: bool) -> Iterator[tuple[tuple, Term]]:
    for name, others in names.items():
        for form in (name, *others):
            yield _key(_tokens(form)), Term(name, skill)


_COMMON: _Names = dict(_named(SUBJECTS, skill=False)) | dict(_named(KNOWN, skill=True))


@dataclass(slots=True)
class Reading:
    """What one text holds, each in the order it first appears."""

    terms: dict[Term, None] = field(default_factory=dict)
    words: dict[str, str] = field(default_factory=dict)  # stem -> as written


class Vocabulary:
    """The common skills and the user's own, by every way to write them."""

    def __init__(self, own: Iterable[str]) -> None:
        self._names: _Names = dict(_COMMON)
        self.owned: set[Term] = set()
        for skill in own:
            self.owned |= self.terms_of(skill)

    def terms_of(self, skill: str) -> set[Term]:
        """What a skill typed into a list means. In a list, "go" is Go, whatever its case."""
        tokens = _tokens(skill[:MAX_LINE])
        whole = self._names.get(_key(tokens))
        found = {whole} if whole else set()
        covered: set[int] = set()
        for start, token in enumerate(tokens):
            for size in range(1, min(_LONGEST_NAME, len(tokens) - start) + 1):
                term = self._names.get(_key(tokens[start : start + size]))
                if term is None or (len(token.fold) == size == 1 and token.glued):
                    continue  # the C of "Objective-C" is not C
                found.add(term)
                covered.update(range(start, start + size))
        while tokens and tokens[-1].fold.isdigit():  # the 3 of "Python 3"
            tokens.pop()
        if len(covered.intersection(range(len(tokens)))) < len(tokens) <= _LONGEST_NAME:
            one = tokens[0].fold
            if len(tokens) > 1 or (len(one) > 1 and stem(one) not in _NEVER):
                term = Term(" ".join(skill.split()), known=False)
                found.add(self._names.setdefault(_key(tokens), term))
        return found

    def read(self, text: str, *, limit: int = MAX_LINE) -> Reading:
        """The skills, subjects and other words of a text that someone wrote as sentences."""
        out = Reading()
        self._read(_tokens(text[:limit]), out, frozenset())
        return out

    def read_posting(self, title: str, description: str, company: str) -> Reading:
        """The same for a posting, without the company's own name and what every posting says."""
        name = [token.fold for token in _tokens(company[:MAX_LINE])]
        parts = [_without(_tokens(title[:MAX_LINE]), name)]
        parts.append(_without(_tokens(description[:MAX_POSTING]), name))
        in_title = {stem(token.fold) for token in parts[0]}
        # A word of the name still counts where the posting uses it as an ordinary word.
        used = {token.fold for token in parts[1] if token.text.islower()} | {
            token.fold for token in parts[0]
        }
        everyday = {fold for fold in name if fold in _AS_WRITTEN}
        out = Reading()
        for part in parts:
            self._read(part, out, frozenset(everyday))
        for fold in name:
            if fold not in used:
                out.words.pop(stem(fold), None)
        for word in _TITLE_ONLY - in_title:
            out.words.pop(word, None)
        return out

    def _read(self, tokens: list[_Token], out: Reading, company: frozenset[str]) -> None:
        place = 0
        while place < len(tokens):
            term, size = self._longest(tokens, place, company)
            if term is not None:
                out.terms.setdefault(term)
                if term not in self.owned:
                    # "Embedded C" is not on the user's list, but the C in it may be.
                    for inner in range(place, place + size):
                        part, _ = self._longest(tokens, inner, company, most=min(size - 1, 1))
                        if part in self.owned:
                            out.terms.setdefault(part)
            if term is None or not term.known:
                for token in tokens[place : place + size]:
                    _add_word(token, out.words)
            place += size

    def _longest(
        self, tokens: list[_Token], place: int, company: frozenset[str], most: int = _LONGEST_NAME
    ) -> tuple[Term | None, int]:
        size = 1
        while size < most and place + size < len(tokens) and tokens[place + size].joined:
            size += 1
        for length in range(min(size, most), 0, -1):
            term = self._names.get(_key(tokens[place : place + length]))
            if term and (length > 1 or _is_the_name(tokens, place, company)):
                return term, length
        return None, 1


def _without(tokens: list[_Token], name: list[str]) -> list[_Token]:
    """The text without the company's full name. One pass, whatever the name repeats."""
    if not name or len(name) > 12:
        return tokens
    kept, place = [], 0
    while place < len(tokens):
        if [token.fold for token in tokens[place : place + len(name)]] == name:
            place += len(name)
        else:
            kept.append(tokens[place])
            place += 1
    return kept


def _is_the_name(tokens: list[_Token], place: int, company: frozenset[str]) -> bool:
    """Whether a one-word name is meant as the skill, not as the everyday word."""
    token = tokens[place]
    after = _singular(tokens[place + 1].fold) if place + 1 < len(tokens) else ""
    if after in _NOT_BEFORE.get(token.fold, ()):
        return False
    written = _AS_WRITTEN.get(token.fold)
    if written is None:
        return True
    if token.text != written or token.fold in company:
        return False
    if len(token.fold) == 1:
        before = tokens[place - 1].fold if place else ""
        return not token.glued and before not in _LETTER_LABELS
    return not (token.fold == "spring" and after.isdigit())


def _add_word(token: _Token, words: dict[str, str]) -> None:
    if len(token.fold) < 3 or token.fold.isdigit():
        return
    key = stem(token.fold)
    if key in _NEVER:
        return
    if key not in words or token.text.islower():
        words.setdefault(key, token.text)
        if not words[key].islower():
            words[key] = token.text
