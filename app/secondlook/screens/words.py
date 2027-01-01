"""Word suggestions for the eye keyboard. Built in and offline: nothing typed
leaves the laptop."""
from __future__ import annotations

import re

# Common English words. The first few hundred are roughly in order of use; the
# rest follow in blocks that are mostly alphabetical.
_COMMON = """
the I to you a and it is of that in for on my me we be have this not with your
are was so can do at but just will if he what from as all get or they know
good like there no up out one about yes now time am see here how go when she
would an been by think some thank thanks him her his them our had has did not
could come want well back going then only really more got let who why where
too need right love day look make say way take were much over new very also
should any work today us after tomorrow please sorry because still their which
off down great other than first two call give fine sure tell even something
into must before people last never oh mean home week again hope yet next may
send does many feel most night sounds little bit meet find later soon morning
help nice things always better thing its ask lot keep tonight message happy
long glad same talk sunday through around weekend life year may week maybe
done being doing said went made came put these those own another every around
old while man I'm I'll don't can't it's that's I've we'll you're I'd didn't
doesn't won't isn't haven't there's what's let's we're couldn't wouldn't
okay ok hello hi hey dear best regards bye cheers yeah no nothing everything
anything someone anyone everyone somewhere actually probably definitely
already almost enough quite rather together both each few such might shall
seem seemed try tried leave left use used write wrote read reading start
started stop stopped turn turned show showed hear heard play run move live
believe bring brought happen happened stand sit lose lost pay paid met include
continue set learn learned change changed lead understand understood watch
follow followed create speak spoke allow add spend spent grow open opened walk
win won offer remember remembered consider appear buy bought wait waiting
serve die died expect expected build built stay stayed fall fell cut reach
kill remain suggest raise pass sell require report decide decided pull
end number part world area house company system program question government
small large big group problem fact hand place case point week different away
child children woman friend friends family mother father mum mom dad sister
brother wife husband son daughter baby parents uncle aunt cousin grandma
grandpa doctor nurse hospital medicine health pain tired sleep sleeping rest
water food eat eating drink coffee tea lunch dinner breakfast hungry thirsty
cold hot warm cool weather rain sun snow wind room bed chair table door window
phone computer email mail letter reply answer text photo picture video link
file attached document office meeting team project job business school college
class teacher student book books paper page story news music song movie film
game party birthday holiday trip travel flight train bus car drive driving
road street city town country place shop shopping store market money price
free busy available early late ready able unable possible impossible
important urgent quick quickly slow slowly easy hard difficult simple clear
true false real whole full empty high low young early public private bad
worse worst best least less more half second third hundred thousand million
three four five six seven eight nine ten zero once twice
Monday Tuesday Wednesday Thursday Friday Saturday Sunday January February
March April June July August September October November December
month months years days weeks hour hours minute minutes moment afternoon
evening yesterday weekend daily weekly monthly date calendar clock
able above accept across act action activity address afraid against age ago
agree agreed ahead air alone along although among amount animal apart
apologise apologies apply appointment arrange arrive arrived art article
asleep attend attention avoid awake awesome awful
bag ball bank base bath beautiful became become begin beginning behind below
beside between beyond bill bird birth black blood blue board boat body bone
border born borrow boss bother bottle bottom box boy brain branch bread break
breathe bridge brief bright broke broken brown brush budget burn
cake camera camp cancel cancelled card care careful carefully carry cash cat
catch cause celebrate centre certain certainly chance character charge cheap
check cheese chicken choice choose church circle claim clean climb close
closed clothes cloud club coast coat code collect colour comfort comfortable
comment common community compare complete concern condition confirm
confirmed congratulations connect contact contain control conversation cook
copy corner correct cost cough count couple course court cousin cover crazy
cream cross crowd cry culture cup current customer
damage dance danger dangerous dark data dead deal death decision deep degree
delay deliver delivery depend describe design desk detail details develop
diet difference direct direction dirty discuss discussion dish distance doctor
dog dollar double doubt draw dream dress drop dry due during dust duty
ear earth east education effect effort egg either elder else energy engine
enjoy enjoyed enter entire entry equal error escape especially essay even
event ever evidence exact exactly exam example excellent except excited
exciting excuse exercise exist expensive experience explain express extra eye
eyes
face fail failed fair faith familiar famous fan far farm fast fat fault fear
feed feeling fees fell fellow female fever field fight figure fill final
finally finance finger finish finished fire firm fish fit fix flat floor
flower fly focus fold foot force foreign forest forget forgot form formal
former forward found frame fresh fridge front fruit fuel fun funny furniture
future
gain garden gas gate gather general gentle gift girl glass global goal god
gold gone grab grade grand grant grass grateful green grey ground guard guess
guest guide gym
habit hair hall handle hang hardly hat hate head healthy heart heat heavy
height helpful hidden hide highly hill hire history hit hold hole honest
honour horse host hotel huge human humour hurry hurt
ice idea ideal identify ignore ill illness image imagine immediately impact
improve inch income increase indeed industry information inform inside insist
instead instruction interest interested interesting internet interview
introduce invite invitation involve island issue item
jacket join joke journey joy judge juice jump junior
key kid kids kind king kiss kitchen knee knife knock knowledge
lack lady lake land language laptop lately latest laugh launch law lay lazy
leader leaf lean leg legal lend length lesson level library lie lift light
likely limit line lip list listen little load loan local lock lonely longer
loose lot loud lovely lower luck lucky luggage
machine mad magazine main mainly major male manage manager manner map mark
marriage married master match material matter meal meaning measure meat
media medical medium member memory mention menu mess method middle midnight
might mile milk mind mine minor mirror miss missed mistake mix mobile model
modern mood moon moral mostly motion mountain mouse mouth movement
nail name narrow nation national natural nature near nearby nearly neat
necessary neck negative neighbour neither nervous net network nobody nod
noise none noon normal normally north nose note notice novel nowhere
object observe obvious occasion ocean odd offence official often oil
ongoing onion online opinion opportunity opposite option orange order
ordinary organise original otherwise outside oven overall owe owner
pack package painful paint pair pale pan pants park parking particular
partner passenger past path patient pattern pause peace peak pen pencil
pepper per perfect perform perhaps period permit person personal pet pick
piece pig pile pill pilot pin pink pipe pity plain plan plane plant plastic
plate platform pleasant pleased pleasure plenty plus pocket poem poet police
policy polite pool poor popular population port position positive possess
post pot potato pound pour power practical practice praise pray prefer
prepare present pretty prevent previous pride primary print prior prison
prize process produce product profession professor profile profit progress
promise promote proof proper properly property proposal protect proud prove
provide pub pull pump punish pupil purchase pure purple purpose push
quality quantity quarter queen quiet quit
race radio rail rapid rare rarely rate raw reach react reaction realise
reality reason reasonable receive received recent recently recipe recognise
recommend record recover red reduce refer reflect refuse regard region
regret regular reject relate relation relative relax release relevant relief
rely remarkable remind remote remove rent repair repeat replace represent
request rescue research reserve resident resist resolve resort resource
respect respond response restaurant result return reveal review reward rice
rich ride ring rise risk river rob rock role roll roof root rope rose rough
round route row royal rub rubbish rude rule rush
sad safe safety sail salad salary sale salt sample sand satisfy sauce save
saved scale scared scene schedule scheme science score scratch screen sea
search season seat secret section secure security seed seek select self
senior sense sensible separate sequence series serious servant service
session settle several severe shade shadow shake shame shape share sharp
sheet shelf shell shelter shift shine ship shirt shock shoe shoot short shot
shoulder shout shower shut shy sick side sight sign signal silence silent
silly silver similar since sing single sink sir sight site situation size
skill skin skirt sky slice slight slip smart smell smile smoke smooth snack
soap social society sock soft software soil soldier solid solution solve
somehow sometimes somewhat son sore sort soul sound soup source south space
spare special specific speech speed spell spicy spirit spite split spoil
spoon sport spot spread spring square stable staff stage stair stamp
standard star stare state station status steady steal steam steel steep
step stick stiff stir stock stomach stone storm straight strange stranger
strategy stream strength stress stretch strict strike string strip strong
structure struggle study stuff stupid style subject submit succeed success
sudden suddenly suffer sugar suit suitable summer supper supply support
suppose surface surgery surprise surround survey survive suspect swallow
sweet swim swing switch symbol sympathy
tablet tail talent tall tank tap tape target task taste tax taxi teach tear
technical technology telephone television temperature temporary tend term
terrible test textbook theatre theme themselves theory therapy therefore
thick thief thin thirst thorough though thought threat throat throughout
throw thumb ticket tidy tie tight till timetable tiny tip title toast toe
toilet tomato tone tongue tonne tool tooth top topic total touch tough tour
tourist towards towel tower track trade tradition traffic trail training
transfer translate transport trap treat treatment tree trend trial trick
trouble trousers truck truly trust truth tube tune twin type typical
ugly umbrella uncle under underground unfortunately uniform union unique
unit unite universe university unknown unless unlikely until unusual upon
upper upset upstairs urge useful useless usual usually
vacation valley valuable value van variety various vast vegetable vehicle
version vertical vessel via victim view village violence virus visit visitor
vital voice volume vote
wage waist wake wall wallet wander war wardrobe warn wash waste wave weak
wealth weapon wear wedding weigh weight welcome welfare west wet wheel
whenever whereas whether whichever whilst whisper white whoever whom whose
wide widely width wild willing wine wing winner winter wipe wire wise wish
within without witness wonder wonderful wood wool word worker workshop worry
worried worse worth wound wrap wrist writer writing written wrong
yard yawn yellow yet yoghurt young yourself youth zone
"""

def _unique(words: list[str]) -> tuple[str, ...]:
    """Each word once, at its first (most used) place."""
    found: dict[str, str] = {}
    for word in words:
        found.setdefault(word.lower(), word)
    return tuple(found.values())


WORDS = _unique(_COMMON.split())

# Words likely to follow another in a short reply. "" is the start of a sentence.
_NEXT = {
    "": "I Yes Thank", "i": "will am can", "yes": "I that please",
    "no": "I problem thank", "thank": "you", "thanks": "for so I",
    "you": "for are can", "i'm": "not sorry happy", "i'll": "be see let",
    "i've": "been got just", "i'd": "love like be", "am": "not going sorry",
    "will": "be see not", "can": "you we I", "can't": "make come wait",
    "we": "can will are", "we'll": "see be talk", "be": "there able back",
    "see": "you the", "sounds": "good great like", "let": "me us",
    "me": "know and", "let's": "meet talk do", "sorry": "I for",
    "for": "the your me", "to": "see be the", "the": "meeting same weekend",
    "on": "Sunday Monday the", "at": "the home work", "in": "the a time",
    "is": "fine that the", "that": "sounds works is", "that's": "fine great good",
    "it": "is was will", "it's": "fine good not", "not": "sure be able",
    "see you": "soon there tomorrow", "good": "to morning luck",
    "happy": "to birthday for", "looking": "forward", "forward": "to",
    "how": "are about is", "what": "time do about", "are": "you we the",
    "do": "you not it", "don't": "worry know think", "please": "let send call",
    "know": "if when what", "time": "is do works", "have": "a to been",
    "a": "good great nice", "my": "best family phone", "your": "message email help",
    "with": "you the me", "of": "the course", "going": "to",
    "love": "you to", "would": "love like be", "could": "you we be",
    "hope": "you to all", "talk": "soon to later", "all": "the good is",
}
NEXT: dict[str, tuple[str, ...]] = {key: tuple(v.split()) for key, v in _NEXT.items()}

_WORD = re.compile(r"[A-Za-z][A-Za-z']*$")
_SENTENCE_END = re.compile(r"[.?!]")


def typed_word(text: str) -> str:
    """The half-typed word at the end of text, or ""."""
    found = _WORD.search(text)
    return found.group() if found else ""


def new_sentence(text: str) -> bool:
    """True if the next letter would start a sentence."""
    stripped = text.rstrip()
    if not stripped:
        return True
    return len(stripped) < len(text) and stripped[-1] in ".?!"


def _following(before: str) -> tuple[str, ...]:
    """Next words after the text before the half-typed word."""
    sentence = _SENTENCE_END.split(before)[-1]
    words = re.findall(r"[A-Za-z][A-Za-z']*", sentence.lower())
    if not words:
        return NEXT[""]
    return NEXT.get(" ".join(words[-2:])) or NEXT.get(words[-1], ())


def suggest(text: str, shift: bool = False, count: int = 3) -> list[str]:
    """count words for the end of text, written as they would be inserted:
    those that begin with the letters typed, then common words."""
    word = typed_word(text)
    prefix = word.lower()
    capital = word[:1].isupper() if word else shift
    ranked = (*_following(text[:len(text) - len(word)]), *WORDS)
    matching = [w for w in ranked if w.lower().startswith(prefix)] if prefix else []

    found: dict[str, str] = {}          # lower case -> as inserted
    for candidate in (*matching, *ranked):
        shown = candidate[0].upper() + candidate[1:] if capital else candidate
        if shown != word:
            found.setdefault(candidate.lower(), shown)
        if len(found) == count:
            break
    return list(found.values())
