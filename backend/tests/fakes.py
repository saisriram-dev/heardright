"""Pretend Gemini, Sarvam and voice. They sit behind our real saving, checking and retry code. Nothing here is a real result."""
import base64
import io
import json
import re
import wave
from types import SimpleNamespace

from app.settings import REPO_DIR

PAGE_PICTURE = (REPO_DIR / "contract" / "sample-page.png").read_bytes()

# Made-up lesson words. "weak" leaves the values out, so the "number" questions fail and the Describer must try again.
PAGES = {
    "te": {
        "heading": "పరుగు పందెం", "text": "ఈ గ్రాఫ్ కుందేలు, తాబేలు పరుగును చూపిస్తుంది. పందెం దూరం 100 మీటర్లు.",
        "figure": "దూరం-సమయం గ్రాఫ్",
        "weak": "ఇది గ్రాఫ్. రెండు గీతలు ఉన్నాయి. తాబేలు గీత నేరుగా పైకి వెళ్తుంది.",
        "good": "ఇది దూరం-సమయం గ్రాఫ్. అడ్డంగా సమయం నిమిషాల్లో, నిలువుగా దూరం మీటర్లలో ఉన్నాయి. తాబేలు గీత ఆగకుండా నేరుగా పైకి "
                "వెళ్లి 100 మీటర్లు చేరుతుంది. కుందేలు గీత 60 మీటర్ల వరకు పైకి వెళ్లి, తర్వాత సమతలంగా ఉంది.",
    },
    "hi": {
        "heading": "दौड़ की कहानी", "text": "यह ग्राफ खरगोश और कछुए की दौड़ दिखाता है। दौड़ की दूरी 100 मीटर है।",
        "figure": "दूरी-समय ग्राफ",
        "weak": "यह एक ग्राफ है। इसमें दो रेखाएँ हैं। कछुए की रेखा सीधी ऊपर जाती है।",
        "good": "यह दूरी-समय ग्राफ है। नीचे समय मिनट में और बाईं ओर दूरी मीटर में है। कछुए की रेखा बिना रुके ऊपर जाकर 100 मीटर तक "
                "पहुँचती है। खरगोश की रेखा 60 मीटर तक ऊपर जाती है, फिर सपाट रहती है।",
    },
}
NUMBER_QUESTIONS = ("q3", "q4")


class FakeAI:
    """One pretend client for Gemini, Sarvam text and Sarvam voice."""

    def __init__(self, language):
        self.words = PAGES[language]
        self.eyes, self.text, self.voice = [], [], []   # what was sent: (job, prompt, pictures), (job, prompt), words
        self.first, self.second = "good", "good"        # how good the Describer is, at the first and the second try
        self.figures = 1
        self.same_fact = False                          # True = every question repeats q1, so the exam is weak
        self.eyes_stop_at = self.text_stops_at = None   # the daily limit / the credits end at this call
        self.voice_broken = False
        self.interactions = self

    # Gemini

    def create(self, model, input, response_format, **_):
        assert model == "eyes-model", "only the eyes model may be used"
        if self.eyes_stop_at == len(self.eyes):
            error = Exception("limit: requests per day")
            error.status_code = 429
            raise error
        job, prompt = response_format["schema"]["title"], input[0]["text"]
        self.eyes.append((job, prompt, [base64.b64decode(part["data"]) for part in input[1:]]))
        return SimpleNamespace(output_text=json.dumps(getattr(self, "_" + job)(prompt)))

    def _ReaderAnswer(self, _):
        words = self.words
        return {"blocks": [
            {"type": "text", "text": words["heading"], "en": "The race", "box_2d": [60, 80, 90, 600]},
            {"type": "text", "text": words["text"], "en": "This graph shows a race of 100 metres.", "box_2d": [95, 80, 180, 920]},
            *[{"type": "figure", "text": words["figure"], "en": "distance-time graph", "box_2d": [220, 150, 660, 850]}] * self.figures]}

    def _ExaminerAnswer(self, prompt):
        first, count = (11, 6) if "already asked" in prompt else (1, 10)
        return {"questions": [
            {"ask": {"text": f"SECRETASK{n}", "en": f"SECRETASK-en{n}"}, "answer": "A", "about": "b2" if n == 1 else "b3",
             "options": [{"text": f"{word}{n}", "en": f"{word}-en{n}"} for word in ("SECRETRIGHT", "WRONGX", "WRONGY", "WRONGZ")],
             "kind": "text" if n == 1 else "number" if f"q{n}" in NUMBER_QUESTIONS else "shape", "written_by": "ai"}
            for n in range(first, first + count)]}

    def _SightedCheckerAnswer(self, prompt):
        return {id: {"answer": letter, "needs": "b2" if id == "q1" else "figure",
                     "repeats": "q1" if self.same_fact and id != "q1" else "none"}
                for id, letter in fill(prompt, "SECRETRIGHT").items()}

    def _DescriberAnswer(self, prompt):
        which = self.second if "You described this figure before" in prompt else self.first
        return {"text": self.words[which], "en": f"A {which} pretend description."}

    # Sarvam

    def post(self, path, json):
        if path == "/text-to-speech":
            if self.voice_broken:
                return SimpleNamespace(status_code=500, text="voice is down")
            self.voice.append(json["text"])
            return SimpleNamespace(status_code=200, json=lambda: {"audios": [beep()]})
        if self.text_stops_at == len(self.text):
            return SimpleNamespace(status_code=402)
        prompt = json["messages"][0]["content"]
        job = "ListenerAnswer" if "<lesson>" in prompt else "GuesserAnswer"
        self.text.append((job, prompt))
        answer = fill(prompt, "WRONGX") if job == "GuesserAnswer" else self._listener(prompt)
        return SimpleNamespace(status_code=200, json=lambda: {
            "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "choices": [{"message": {"content": dumps(answer)}}]})

    def _listener(self, prompt):
        """Knows q1 from the printed text, and the rest only if the description was read out."""
        right, heard = fill(prompt, "SECRETRIGHT"), prompt[prompt.index("<lesson>"):prompt.index("</lesson>")]
        known = set(right) if self.words["good"] in heard else set(right) - set(NUMBER_QUESTIONS) \
            if self.words["weak"] in heard else {"q1"}
        return {id: letter if id in known else "E" for id, letter in right.items()}


dumps = json.dumps


def fill(prompt, word):
    """Question id -> the letter of the option that starts with this word."""
    return {id: re.search(rf"^{id}\. .*?([A-D])\. {word}\d+$", prompt, re.M | re.S)[1]
            for id in re.findall(r"^(q\d+)\. SECRETASK", prompt, re.M)}


def beep() -> str:
    """One second of silence."""
    file = io.BytesIO()
    with wave.open(file, "wb") as sound:
        sound.setnchannels(1), sound.setsampwidth(2), sound.setframerate(8000)
        sound.writeframes(b"\0\0" * 8000)
    return base64.b64encode(file.getvalue()).decode()
