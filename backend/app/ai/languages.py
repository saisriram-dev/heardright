"""Everything about a language lives here and nowhere else.

To add a language, add one entry to LANGUAGES. Nothing else needs to change.
"""
from dataclasses import dataclass

from app.ai.common import AIError


@dataclass(frozen=True)
class ListeningWords:
    """Every word of ours on the pages of the human listening test (see listening_pages.py)."""
    title: str
    what: str
    minutes: str
    no_names: str
    stop: str
    adult: str
    agree: str
    tick_both: str
    reader_question: str
    yes: str
    no: str
    prefer_not: str
    start: str
    lesson: str
    close_eyes: str
    two_plays: str
    play: str
    pause: str
    carry_on: str
    play_again: str
    heard_once: str
    heard_twice: str
    sound_problem: str
    to_questions: str
    questions: str
    only_heard: str
    question: str
    missing: str
    send: str
    thanks: str
    finished: str
    not_ready: str
    not_found: str


@dataclass(frozen=True)
class Language:
    code: str                # the code in Report.language
    english_name: str
    own_name: str
    sarvam_code: str         # what Sarvam calls it
    picture_word: str        # what a screen reader says when it meets a picture
    lesson_doesnt_say: str   # "the lesson doesn't say", the fifth choice in the exam
    voice: str               # must be a voice of TTS_MODEL (these are bulbul:v3 voices)
    listening: ListeningWords | None = None  # None = no listening test in this language yet
    tested: bool = False     # switched to True by hand, only after real scores exist in backend/eval/results/


# These words still need a check by a person who speaks the language.
LISTENING_TELUGU = ListeningWords(
    title="వినే పరీక్ష",
    what="మీరు రెండు చిన్న పాఠాలు వింటారు. ఒక్కో పాఠం తర్వాత కొన్ని ప్రశ్నలకు జవాబు ఇస్తారు. మేము పరీక్షిస్తున్నది పాఠాలను, మిమ్మల్ని కాదు.",
    minutes="దీనికి సుమారు 10 నిమిషాలు పడుతుంది.",
    no_names="మీ పేరు, ఫోన్ నంబర్, ఈమెయిల్, ఐపీ అడ్రస్ ఏవీ సేవ్ చేయము.",
    stop="మీరు ఎప్పుడైనా ఆపవచ్చు. ఈ పేజీని మూసేస్తే చాలు. అప్పటికే పంపిన జవాబులు మా దగ్గర ఉంటాయి.",
    adult="నా వయసు 18 సంవత్సరాలు లేదా అంతకంటే ఎక్కువ",
    agree="నా జవాబులను ఉపయోగించడానికి నేను అంగీకరిస్తున్నాను",
    tick_both="మొదలుపెట్టడానికి దయచేసి రెండు బాక్సులనూ టిక్ చేయండి.",
    reader_question="మీరు రోజువారీ జీవితంలో స్క్రీన్ రీడర్ వాడతారా? (ఈ ప్రశ్నను వదిలేయవచ్చు.)",
    yes="అవును",
    no="లేదు",
    prefer_not="చెప్పడం ఇష్టం లేదు",
    start="మొదలుపెట్టండి",
    lesson="2 పాఠాల్లో {number}వ పాఠం",
    close_eyes="పాఠం వినిపిస్తున్నప్పుడు కళ్లు మూసుకోండి.",
    two_plays="దీన్ని గరిష్ఠంగా 2 సార్లు వినవచ్చు. ఆ తర్వాత ప్రశ్నలు వస్తాయి.",
    play="పాఠం వినండి",
    pause="కాసేపు ఆపండి",
    carry_on="కొనసాగించండి",
    play_again="మరోసారి వినండి",
    heard_once="పాఠం అయిపోయింది. మరోసారి వినవచ్చు, లేదా ప్రశ్నలకు వెళ్లవచ్చు.",
    heard_twice="మీరు రెండుసార్లు విన్నారు. దయచేసి ప్రశ్నలకు వెళ్లండి.",
    sound_problem="ఆడియో ప్లే కాలేదు. మీ ఇంటర్నెట్ చూసుకుని ఈ పేజీని మళ్లీ లోడ్ చేయండి.",
    to_questions="ప్రశ్నలకు వెళ్లండి",
    questions="{number}వ పాఠం గురించి ప్రశ్నలు",
    only_heard="ప్రతి ప్రశ్నకు ఒక జవాబు ఎంచుకోండి. పాఠంలో విన్నదాన్ని బట్టి మాత్రమే జవాబు ఇవ్వండి.",
    question="ప్రశ్న {number}",
    missing="ఈ ప్రశ్నలకు ఇంకా జవాబు ఇవ్వలేదు:",
    send="నా జవాబులు పంపండి",
    thanks="ధన్యవాదాలు",
    finished="మీ జవాబులు సేవ్ అయ్యాయి. ఇప్పుడు ఈ పేజీని మూసేయవచ్చు.",
    not_ready="ఈ వినే పరీక్ష ఇంకా సిద్ధంగా లేదు. దయచేసి తర్వాత మళ్లీ ప్రయత్నించండి.",
    not_found="ఈ పేజీ ఇప్పుడు అందుబాటులో లేదు. దయచేసి మీ లింక్‌తో మళ్లీ మొదలుపెట్టండి.",
)

LISTENING_HINDI = ListeningWords(
    title="सुनने का टेस्ट",
    what="आप दो छोटे पाठ सुनेंगे। हर पाठ के बाद कुछ सवालों के जवाब देंगे। हम पाठों की जाँच कर रहे हैं, आपकी नहीं।",
    minutes="इसमें लगभग 10 मिनट लगते हैं।",
    no_names="हम आपका नाम, फ़ोन नंबर, ईमेल या आईपी पता सेव नहीं करते।",
    stop="आप कभी भी रुक सकते हैं। बस यह पेज बंद कर दें। जो जवाब आप भेज चुके हैं, वे हमारे पास रहेंगे।",
    adult="मेरी उम्र 18 साल या उससे ज़्यादा है",
    agree="मेरे जवाबों के इस्तेमाल के लिए मेरी सहमति है",
    tick_both="शुरू करने के लिए कृपया दोनों बॉक्स पर टिक करें।",
    reader_question="क्या आप रोज़मर्रा की ज़िंदगी में स्क्रीन रीडर इस्तेमाल करते हैं? (आप इसे छोड़ सकते हैं।)",
    yes="हाँ",
    no="नहीं",
    prefer_not="नहीं बताना चाहते",
    start="शुरू करें",
    lesson="2 में से पाठ {number}",
    close_eyes="जब पाठ चल रहा हो, तब आँखें बंद रखें।",
    two_plays="आप इसे ज़्यादा से ज़्यादा 2 बार सुन सकते हैं। उसके बाद सवाल आएँगे।",
    play="पाठ सुनें",
    pause="रोकें",
    carry_on="आगे सुनें",
    play_again="एक बार फिर सुनें",
    heard_once="पाठ खत्म हुआ। आप इसे एक बार फिर सुन सकते हैं, या सवालों पर जा सकते हैं।",
    heard_twice="आप दोनों बार सुन चुके हैं। कृपया सवालों पर जाएँ।",
    sound_problem="आवाज़ नहीं चल पाई। अपना इंटरनेट जाँचें और यह पेज फिर से लोड करें।",
    to_questions="सवालों पर जाएँ",
    questions="पाठ {number} के बारे में सवाल",
    only_heard="हर सवाल के लिए एक जवाब चुनें। सिर्फ़ पाठ में सुनी बातों के आधार पर जवाब दें।",
    question="सवाल {number}",
    missing="इन सवालों के जवाब अभी बाकी हैं:",
    send="मेरे जवाब भेजें",
    thanks="धन्यवाद",
    finished="आपके जवाब सेव हो गए हैं। अब आप यह पेज बंद कर सकते हैं।",
    not_ready="यह सुनने का टेस्ट अभी तैयार नहीं है। कृपया बाद में फिर कोशिश करें।",
    not_found="यह पेज अब उपलब्ध नहीं है। कृपया अपने लिंक से फिर शुरू करें।",
)

LISTENING_ENGLISH = ListeningWords(
    title="Listening test",
    what="You will hear two short lessons. After each one, you answer a few questions. We are testing the lessons, not you.",
    minutes="It takes about 10 minutes.",
    no_names="We do not save your name, phone number, email or IP address.",
    stop="You can stop any time. Just close this page. Answers you have already sent are kept.",
    adult="I am 18 or older",
    agree="I agree to my answers being used",
    tick_both="Please tick both boxes to start.",
    reader_question="Do you use a screen reader in daily life? (You can skip this.)",
    yes="Yes",
    no="No",
    prefer_not="Prefer not to say",
    start="Start",
    lesson="Lesson {number} of 2",
    close_eyes="Close your eyes while it plays.",
    two_plays="You can play it up to 2 times. After that come the questions.",
    play="Play the lesson",
    pause="Pause",
    carry_on="Carry on",
    play_again="Play once more",
    heard_once="The lesson is over. You can play it once more, or go to the questions.",
    heard_twice="You have used both plays. Please go to the questions.",
    sound_problem="The sound could not be played. Check your internet and load this page again.",
    to_questions="Go to the questions",
    questions="Questions about lesson {number}",
    only_heard="Choose one answer for each question. Use only what you heard in the lesson.",
    question="Question {number}",
    missing="These questions have no answer yet:",
    send="Send my answers",
    thanks="Thank you",
    finished="Your answers are saved. You can close this page now.",
    not_ready="This listening test is not ready yet. Please try again later.",
    not_found="This page is no longer open. Please use your link to start again.",
)

LANGUAGES = {
    "te": Language(
        code="te", english_name="Telugu", own_name="తెలుగు", sarvam_code="te-IN",
        picture_word="చిత్రం", lesson_doesnt_say="పాఠంలో చెప్పలేదు", voice="priya",
        listening=LISTENING_TELUGU,
    ),
    "hi": Language(
        code="hi", english_name="Hindi", own_name="हिन्दी", sarvam_code="hi-IN",
        picture_word="चित्र", lesson_doesnt_say="पाठ में नहीं बताया गया है", voice="priya",
        listening=LISTENING_HINDI,
    ),
    "ta": Language(
        code="ta", english_name="Tamil", own_name="தமிழ்", sarvam_code="ta-IN",
        picture_word="படம்", lesson_doesnt_say="பாடத்தில் சொல்லப்படவில்லை", voice="priya",
    ),
}

# The picture word in the English twin, which judges and teachers read.
PICTURE_WORD_IN_ENGLISH = "Image"

# The smoke script makes one short sound file in each of these.
SMOKE_TEST = ("te", "hi")

# Marks that end a sentence, in any script.
SENTENCE_ENDS = ".?!।॥"


def get_language(code: str) -> Language:
    if code not in LANGUAGES:
        raise AIError(f"There is no language called {code!r}. Known languages: {', '.join(LANGUAGES)}.")
    return LANGUAGES[code]
