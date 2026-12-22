"""Ordinary English words a draft may use without a source.

Every other word in a draft must come from the posting, the person's role or the user's own facts.
That is what catches an invented employer, school or tool written in lower case ("I was on the
brightforge team"): "brightforge" is not ordinary English and no source vouches for it.

The list holds base forms; `is_ordinary` also accepts their usual endings ("teams", "worked",
"building", "quickly"). Words that are also the names of tools (rust, swift, ruby, java, elixir,
scala, julia, spring, rails, flask, django, kafka, redis, docker) are left out on purpose, so they
need a source like any other tool. "go" stays in: it is too common to leave out, and the language Go
is checked by its capital letter elsewhere.
"""

from __future__ import annotations

_LIST = """
a able about above abroad absolutely academic accept access accessible accident accomplish
according account accounting accounts accuracy accurate achieve achievement across act action
active activity actual actually adapt add addition additional address adjust admire admit adopt
advance advanced advantage advice advise affect afford afraid after afternoon afterwards again
against age agency agenda ago agree ahead aim air alert algorithm algorithms align alive all
allow almost alone along alongside already also although always am amazing among amount an
analyse analysis analyst analytics analyze and angle announce annual another answer anticipate
any anybody anyone anything anyway anywhere apart app appeal appear applicant application
applied apply appreciate approach appropriate approve approximately apps architecture are area
areas argue around arrange arrive art article artificial as aside ask aspect assess assessment
assign assignment assist assistant assume at attach attempt attend attention attitude attract
audience author automate automated automatic automation available average avoid aware away
awesome back backend background bad balance bank base based basic basically basis be beat
beautiful became because become bed been before began begin beginner beginning behalf behave
behaviour behavior behind being belief believe belong below benefit best better between beyond
big bigger biggest bill billing bit bits blog board body book boost both bottom box brand break
brief briefly bright bring broad broader brought budget bug bugs build builder building built
bunch business busy but buy by calendar call called came campus can candidate capable capacity
capture card care career careful carefully carry case cases catch category cause caused centre
center certain certainly chain challenge challenging chance change changed changes channel
chapter chat cheap check checked checks choice choose chose chosen circle city claim clarify
class classes classmate clean clear clearly click client close closely cloud club code coded
coding coffee collaborate collaboration colleague collect collection college combine come
comfort comfortable coming comment commit commitment common communicate communication community
company compare comparison compete competition complete completely complex complexity component
components computer computers computing concept concern concrete condition conference confidence
confident confirm connect connected connection consider considered consistent constant construct
consult contact contain content context continue contract contribute contribution control
convenient conversation convert convince cool coop copy core corner correct correctly cost could
count country couple course courses cover create created creative credit critical cross crowd
culture curious current currently customer customers cut daily damage data database databases
date day days dead deal dear debug debugging decade decide decision dedicated deep deeper deeply
default define definitely degree deliver delivery demand demo department depend deploy
deployment depth describe design designed designer desire desk detail detailed details detect
determine develop developed developer developers development device devices did didn difference
different difficult digital direct direction directly discover discuss discussion display
distance distributed dive do document documentation does doesn doing domain don done door double
doubt down draft dream drive driven drop due during duty each eager earlier early earn easier
easily easy edge edit education effect effective efficient effort eight either electrical
element else email emails embedded employee employer empty enable encourage end ended ending
energy engage engine engineer engineering engineers enjoy enjoyed enough ensure enter entire
entirely environment equal error errors especially essential establish estimate even evening
event events eventually ever every everyday everyone everything exact exactly exam example
examples excellent except exchange excited exciting exercise exist existing expand expect
expectation experience experienced experiment expert explain explore express extend extra
extremely eye face fact factor fail failed failure fair fairly fall familiar family far fast
faster feature features feedback feel fell felt few field figure file files fill final finally
finance financial find finding fine finish finished first fit five fix fixed fixing flexible
flow focus focused follow following food for force form formal format former forward found four
frame framework free frequent fresh friend friendly from front frontend full fully fun function
functional fundamental further future gain game games gap gather gave general generally generate
get getting give given glad global go goal goals going gone good got grade graduate graduation
grateful great greater greatest ground group grow growing growth guess guide guidance habit had
hadn half hand handle handled hands hands-on happen happy hard hardware has hasn have haven
having he head health hear heard help helped helpful helping her here high higher highly him his
history hit hold home honest honestly hope hoping host hour hours house how however huge human
hundred i idea ideal ideas identify if image impact implement implementation importance
important improve improved improvement in include included including increase indeed independent
independently individual industry influence inform information infrastructure initial initiative
input inside insight inspire instance instead integrate integration intelligence interest
interested interesting interface intern internal internship interview into introduce
introduction invest investigate invite involve involved is isn issue issues it item items its
itself job jobs join joined journey judge jump junior just keen keep kept key kind knew know
knowledge known lab lack language languages large larger largest last late later latest launch
layer lead leader leadership leading learn learned learning learnt least leave led left legal
less lesson let letter level library life light like liked likely limit limited line lines link
list listen little live load local locally logic long longer look looked looking loop lose loss
lot lots love loved low lower luck machine made main mainly maintain major make maker making
manage managed management manager manual many map market marketing match matter maximum may
maybe me mean meaning measure meet meeting member members memory mention mentor mentorship
message met method methods metric metrics middle might mind minimum minor minute minutes miss
missing mistake mobile mode model models modern moment money month months more morning most
mostly motivated move moved much multiple must my myself name names native natural nature near
nearly necessary need needed negative neither network never new news next nice night nine no
nobody none nor normal not note notes nothing notice now number numbers object objective obvious
occasion of off offer office officer often old on once one ones online only onto open operate
operation operations opinion opportunity opposite option options or order ordinary organisation
organization organise organize original other others otherwise our ours ourselves out outcome
outside over overall own owner ownership pace page paid pair paper part participate particular
particularly partner party pass passion passionate past path patience pattern pay peer people
per perfect perform performance perhaps period person personal personally perspective phase
phone pick piece pipeline place plan planning platform play pleasant please pleased plenty point
policy popular portfolio position positive possible possibly post potential power powerful
practical practice prefer prepare present pretty prevent previous previously price pride primary
principle prior priority private probably problem problems process processes produce product
production products professional professor profile program programme programming progress
project projects promise proof proper properly propose protect proud prove provide public
publish pull purpose push put quality question questions quick quickly quiet quite raise range
rate rather reach read reader reading ready real realise realize really reason reasonable recent
recently recognise recognize record records recruiter recruiting reduce refer reference reflect
regard regarding region regular related relationship release relevant reliable remain remember
remote remove repeat replace reply report request require required requirement research resource
resources respect respond response responsibility responsible rest result results resume return
review right risk role roles room root rough round routine rule rules run running safe said same
sample save saw say scale schedule scheme school science scientific scope score screen search
season second section secure security see seeing seek seem seen select self send senior sense
sent series serious serve server servers service services session set setting settle setup seven
several shape share sharp she shift short should shouldn show showed side sign signal similar
simple simply since single site six size skill skills small smaller smart smooth so social
software solid solution solutions solve solved some somebody someone something sometimes
somewhat somewhere soon sort sound source space speak special specific specifically speed spend
spent split staff stage stand standard start started state statement status stay step steps
still stop store story straight strategy stream strength strong strongly structure student
students studied studies study style subject submit succeed success successful such suggest
summer support sure surprise surprised system systems table take taken talk task tasks taught
teach teacher teaching team teammate teams technical technique technology tell ten term terms
test tested testing tests than thank thanks that the their them theme themselves then theory
there these they thing things think thinking third this those though thought thousand three
through throughout thus time times tiny tip title to today together told too took tool tools top
topic total touch toward towards track trade traditional train training transfer transition
travel tried true trust truth try trying turn tutor twice two type typical under understand
understanding unique unit university unless until up update upon us usage use used useful user
users using usual usually valuable value various version very via view visible vision visit
voice volunteer volunteering wait walk want wanted warm was wasn watch way ways we web website
week weekend weeks welcome well went were weren what whatever when where whether which while
white who whole whom whose why wide wider will willing win wish with within without won wonder
word words work worked worker working works world worry worth would wouldn write writer writing
written wrong wrote year years yes yet you young your yours yourself
""".split()


_MORE = """
fancy messy nearby percent startup startups tricky halfway mismatch worldwide die dying absence
abstract absorb abundant abuse academy accent acceptable acceptance accessibility accompany
accumulate acknowledge acquire activate actively addressed adequate adjacent adjustment
admission adult adventure advocate aesthetic affair affordable afterward aggressive agile
agreement aid alarm album alike allocate alright alter alternative amateur ambitious ambition
amid amused analogy ancient angry animal annoying anxious apparent apparently appealing applause
appointment approval arc archive argument arm arrangement arrival ash asleep assemble associate
assurance atmosphere attach attachment attentive attractive audit authentic authority automobile
autumn avenue awake award awkward axis backup bag baker balanced ball band bar bare barely
barrier basket batch battery battle bear beauty bedroom beer beginners belt bench bend beneath
beside besides bet bias bike bind bird birth birthday bitter blame blank blend bless blind block
blood blue boat bold bond bonus border bored boring borrow boss bother bottle bounce bound
boundary bowl brain branch brave bread breadth breath breakdown breakfast breed bridge brilliant
broadly broke broken brother brown brush buffer bulk bump burden burn bus button cabin cable
cafe cake calculate calm camera camp cap capital captain car carbon cart cash cast casual cat
cell central ceremony chair chairman champion characteristic charge charity chart cheaper cheer
chef chemistry chest chicken chief child children chip chocolate church cinema circuit citizen
civil clarity classic classroom clever climb clock closer closest clothes cluster coach coast
coat coherent cold collapse colour color column combination comedy comfortably command
commercial commonly compact companion compile complain complaint complement completion
compliance complicated comply compose comprehensive compromise compute concentrate conclude
conclusion confident confusing confusion congratulate conscious consensus consequence
conservative considerable consistently constraint consumer consumption contest continuous
contrast convenience conventional convey cook cookie cooperate coordinate cope corporate
correction correspond corridor cottage cotton council counter counterpart courage cousin crack
craft crash crazy cream creation creativity creator crew crime crisis criteria criticism crucial
cry cultural cup cure curiosity curve custom cycle dad dance danger dangerous dark deadline
debate debt decent decline decorate decrease deeply defeat defend definition delay delete
deliberate delicate delight delighted demonstrate dense deny depart depending deposit deserve
designate desktop despite destination destroy determined devote diagram dialogue diary diet
differ dig dimension dinner dirty disability disappointed disaster discipline discount disease
dish dismiss disorder distinct distinguish distribute district diverse diversity divide division
doctor dog dollar dominant downtown drag drama dramatic draw drawing dress drink driver dry
dynamic eagerly ear earth ease east eastern eat economic economy edition editor educational
efficiency efficiently elderly elect electric electricity elegant elsewhere embrace emerge
emergency emotion emotional emphasis emphasize empire employ employment encounter endless enemy
enormous enterprise entertainment enthusiasm enthusiastic entry episode equally equipment
equivalent era escape essay essentially ethical ethics evaluate evaluation evidence evolve
exceed exception exceptional excess excitement exclude exclusive excuse executive exhibit
existence exit expansion expense expensive explanation explicit explicitly exploration expose
exposure extension extensive extent external extraordinary extreme fabric facility faculty fade
faith fake familiarity famous fan fantastic farm fashion fat fault favour favor favourite
favorite fear federal fee feeling fellow female fence festival fiction fight filter finding
fingers fire firm firmly fish fixture flag flat flight floor fly fold folk fond foot football
foreign forest forget forgot forgive fortunate fortune foundation fraction fragile freedom
freely frequently friendship frustrating fuel fulfil fulfill fund funding funny furniture
gallery garden gas gate generous genuine genuinely gentle geography gift girl glass goes gold
golf government grab gradually grand grant graph grass gray grey green greet grid grocery
guarantee guard guest guilty gym hair hall handful handy hang hardly harm hat hate healthy heart
heat heavy height hello hero hesitate hidden hide hike hill hire hobby holiday hollow honour
honor horse hospital hot hotel humble humour humor hungry hunt hurry hurt ice icon ideally
identity ignore ill illustrate imagination imagine immediate immediately immense imply impress
impression impressive incident incredible incredibly indicate indication inevitable infinite
informal ingredient inherit injury inner innovation innovative inquiry insist inspection
inspiration install installation instant instantly institution instruction instrument insurance
intend intense intensive intent intention interact interaction internally international internet
interpret interrupt interval intuitive invention inventory investment invitation iron isolated
jacket joint joke journal joy judgment justify kid kids kill king kitchen knee knock label
labour labor ladder lady lake land landscape lane lap laptop largely laugh law lawyer lay lazy
lean leap lecture leg legacy legitimate leisure lend length lens liberal lie lift likewise
limitation lip liquid literally literature lively loan location lock logical lonely loose lord
loud lovely loyal lucky lunch magazine magic magnificent mail maintenance male mall manner
manufacture margin mark marriage mass massive master mate material math maths mature meal
meaningful meanwhile mechanism media medical medium meeting mental mentally menu mere merely
merge mess metal mild military mill mine mineral mirror mission mix mixed mixture modest modify
mom monitor mood moral mother motion motivation motor mountain mouse mouth movie multi museum
music mutual mystery narrow nation national navigate neat neck negotiate neighbour neighbor
neighbourhood neighborhood nervous net neutral newly nicely noise noisy nonetheless north
northern nose notable notably notion novel numerous nurse obligation observation observe
obstacle obtain occupy occur ocean odd offline okay ok older ongoing opening openly operator
oppose optimistic optional orange organic organised organized orientation outline output
outstanding oven overcome overlap overnight oversee overview owe pack package pain paint pair
palace panel parent park participant partly partnership passage passenger patient peace peak pen
penalty pencil pension permanent permission persist persistent persuade pet phrase physical
physics piano picture pile pilot pin pink pipe pity plain plane planet plant plastic plate
player pleasure plot plus pocket poem poet poetry pole police polish polite political poll pool
poor pop population port portion portrait pose possess possession possibility pot pound pour
poverty praise pray precise precisely predict prediction preference pregnant preparation
presence presentation preserve president press pressure prevention pride priest prime prince
print printer priority prison privacy prize procedure proceed productive productivity profession
profit programmer prominent promote promotion prompt pronounce proportion proposal prospect
prosperity protection protest proven province pub pupil purchase pure purple pursue puzzle
qualification qualify quantity quarter queen query quest queue quietly quote race radical radio
rail rain rally random rank rapid rapidly rare rarely rating ratio raw react reaction readily
realistic reality rear reasonably recall receipt receive receiver recipe recommend
recommendation recover recovery recruit red reduction refine reform refresh refuse regardless
register regret regularly reinforce reject relate relation relative relatively relax relevance
relief religion religious reluctant rely remark remarkable remind reminder rent repair
reputation rescue reserve reside resident resist resolution resolve resort respectively
restaurant restore restrict restriction retain retire reveal revenue reverse reward rhythm rich
ride rise river road rock rocket rod roll roof rope rose rotate route row royal rubbish rude
ruin rural rush sad safety sail salad salary sale salt sand satisfaction satisfied satisfy sauce
scan scared scene scholarship scientist scratch script sea seat secondary secret secretary
sector seed segment seldom sell seminar senate sensible sensitive sentence separate sequence
settle severe sex shade shadow shake shall shallow shame sharply sheet shelf shell shine ship
shirt shock shoe shoot shop shopping shore shot shoulder shout shower shut shy sick sight
silence silent silly silver simplicity sing singer sink sir sister sit situation sketch ski skin
sky sleep slice slide slight slightly slip slow slowly smell smile smoke snow soft softly soil
soldier solely somehow son song sorry soul south southern span spare spark spatial species
speech spell spin spirit spiritual spite splendid sponsor sport spot spread square stable stack
stadium stake stamp star stare stark station statistics steady steal steel steep stick stiff
stock stomach stone storage storm stove strange stranger stress stretch strict strike string
strip stroke struggle stuck studio stuff stupid subsequent substance substantial subtle suburb
suck sudden suddenly suffer sufficient sugar suit suitable sum summary sun super superior supply
suppose supreme surely surface surgery surround surrounding survey survive suspect sustain
sustainable swap sweet swim switch symbol sympathy tackle tag tail tale talent talented tall
tank tap tape target taste tax tea tear technically teen teenager telephone television
temperature temporary tend tendency tennis tension tent terrible terribly territory text texture
theatre theater therapy therefore thesis thick thin thorough thoroughly threat threshold
thrilled throat throw ticket tide tidy tie tight till tired tissue toe toilet tolerate tomorrow
tone tonight tooth tough tour tourist town toy trace trail transform translate translation
transparent transport trap trash treasure treat treatment tree trend trial triangle trick trip
trouble truck truly tune tunnel twin twist typically ugly ultimate ultimately unable uncle
uncomfortable undergraduate underlying undertake unexpected unfortunately uniform union universe
unknown unlike unlikely unusual upcoming upper upset upstairs urban urge urgent usage vacation
valid validate valley van variable variation variety vast vehicle venture verify vertical
vibrant victim victory video village violence virtual virtually virtue visual vital vivid
vocabulary vote wage wake wall wander war warn warning wash waste water wave weak wealth weapon
wear weather wedding weekly weigh weight weird west western wet whereas wherever whilst whisper
wife wild wildly window wine wing winner winter wire wise wit witness woman women wonderful wood
wooden wool workflow workload workplace workshop worse worst wound wrap yard yellow yesterday
yield zone
""".split()

_CONTRACTION_TAILS = frozenset(["m", "ve", "d", "ll", "re", "s", "t"])

COMMON: frozenset[str] = frozenset(_LIST + _MORE)


def _forms(word: str) -> list[str]:
    """The base forms a word with a usual ending could come from."""
    forms = [word]
    for ending, base in (
        ("ies", "y"),
        ("ied", "y"),
        ("ily", "y"),
        ("ier", "y"),
        ("iest", "y"),
        ("ingly", ""),
        ("edly", ""),
        ("ness", ""),
        ("ment", ""),
        ("ful", ""),
        ("ing", ""),
        ("ing", "e"),
        ("ed", ""),
        ("ed", "e"),
        ("es", ""),
        ("s", ""),
        ("ly", ""),
        ("ers", ""),
        ("er", ""),
        ("er", "e"),
        ("est", ""),
        ("est", "e"),
    ):
        if word.endswith(ending) and len(word) > len(ending) + 1:
            stem = word[: -len(ending)]
            forms.append(stem + base)
            if base == "" and len(stem) > 2 and stem[-1] == stem[-2]:
                forms.append(stem[:-1])  # "planned" -> "plan", "running" -> "run"
    return forms


def is_ordinary(word: str) -> bool:
    """True when the word, in any case and with a usual ending, is ordinary English."""
    folded = word.casefold()
    head, _, tail = folded.partition("'")
    if tail and tail in _CONTRACTION_TAILS:
        folded = head
    parts = folded.split("-")
    return all(_known(part) for part in parts if part)


# Prefixes that make another ordinary word ("rewrite", "unclear", "mismatched"). Two ordinary words
# joined together are not accepted: "riverbend" would pass as "river" + "bend".
_PREFIXES = ("mis", "un", "re", "over", "under", "pre", "non", "co", "sub", "self")


def _known(part: str) -> bool:
    if any(form in COMMON for form in _forms(part)):
        return True
    return any(
        part.startswith(prefix)
        and len(part) - len(prefix) >= 3
        and any(form in COMMON for form in _forms(part[len(prefix) :]))
        for prefix in _PREFIXES
    )
