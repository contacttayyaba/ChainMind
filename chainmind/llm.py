"""The "brain" of the agents.

There are three brains with the same function, ask():
    GroqBrain      asks a real LLM on Groq (internet, daily limit on the free plan).
    LocalBrain     asks a real LLM on your own computer with Ollama (free, no limit, slower).
    PracticeBrain  simple if/else rules. It is NOT an LLM. It is free and works without
                   internet, so you can learn the project and find mistakes.

Every question has a form (a Pydantic class) that the answer must fill in.
"""
import hashlib
import os
import sqlite3
import time
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel

from . import config as c


# ---------------------------------------------------------------- forms for the answers
class AlertDetails(BaseModel):
    event: Literal["demand_surge", "factory_shutdown", "transport_block"]
    place: Literal["Noorabad", "Gulpur", "Rahimkot", "Chandnagar", "Zarbagh", "Sitara Town"]
    severity: Literal["low", "medium", "high"]
    duration_weeks: int
    reliability: Literal["reliable", "unreliable"]
    reason: str


class Plan(BaseModel):
    quantity: int
    idea: str


class ThreePlans(BaseModel):
    plans: list[Plan]
    favourite: int      # 1, 2 or 3


class SimpleOrder(BaseModel):
    quantity: int
    reason: str


class Offer(BaseModel):
    decision: Literal["offer", "accept", "reject"]
    quantity: int
    price: float
    delivery_week: int
    message: str


class DailyLimitReached(Exception):
    """Groq's limit for today is used up. The program stops and can continue tomorrow."""


# ---------------------------------------------------------------- the real LLMs
class LLMBrain:
    """What both real LLMs share: saved answers, 3 tries and counting."""
    format_options = {}

    def __init__(self):
        load_dotenv(c.PROJECT_FOLDER / ".env")
        self.pause = 0
        self.connect()
        self.last_call = 0.0
        # Every answer is saved. If a run stops halfway, the next start reads the saved
        # answers and continues from the same place.
        c.RESULTS_FOLDER.mkdir(exist_ok=True)
        self.db = sqlite3.connect(c.DATABASE_FILE, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS answers "
                        "(id TEXT PRIMARY KEY, answer TEXT, tokens_in INTEGER, tokens_out INTEGER)")
        self.start_run("test")

    def start_run(self, run_name):
        self.run_name = run_name
        self.question_number = 0
        self.stats = {"calls": 0, "failed_calls": 0, "tokens_in": 0, "tokens_out": 0}

    def ask(self, task, form, instructions, question, facts=None):
        """Returns a filled form, or None when the call failed 3 times."""
        self.question_number += 1
        self.stats["calls"] += 1
        text = "|".join([self.model, self.run_name, str(self.question_number), instructions, question])
        answer_id = hashlib.sha256(text.encode()).hexdigest()
        saved = self.db.execute("SELECT answer, tokens_in, tokens_out FROM answers WHERE id = ?",
                                (answer_id,)).fetchone()
        if saved:
            self.stats["tokens_in"] += saved[1]
            self.stats["tokens_out"] += saved[2]
            return form.model_validate_json(saved[0])

        chat = self.chat.with_structured_output(form, method="json_schema", include_raw=True,
                                                **self.format_options)
        for attempt in range(1, c.LLM_TRIES + 1):
            time.sleep(max(0, self.last_call + self.pause - time.time()))    # respect the speed limit
            self.last_call = time.time()
            try:
                result = chat.invoke([("system", instructions), ("human", question)])
                if result["parsed"] is None:
                    raise ValueError(f"The answer did not fit the form: {result['parsing_error']}")
            except Exception as error:
                self.stop_if_no_retry_can_help(error)
                print(f"  LLM call failed ({attempt}/{c.LLM_TRIES}): {str(error)[:150]}")
                time.sleep(min(60, waiting_time(error) or 2 * attempt))
                continue
            usage = result["raw"].usage_metadata or {}
            tokens = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
            self.stats["tokens_in"] += tokens[0]
            self.stats["tokens_out"] += tokens[1]
            self.db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?, ?)",
                            (answer_id, result["parsed"].model_dump_json(), *tokens))
            self.db.commit()
            return result["parsed"]
        self.stats["failed_calls"] += 1
        return None

    def connect(self):
        raise NotImplementedError

    def stop_if_no_retry_can_help(self, error):
        pass


class GroqBrain(LLMBrain):
    name = "groq"
    format_options = {"strict": True}

    def connect(self):
        if not os.getenv("GROQ_API_KEY"):
            raise RuntimeError("No Groq key found. Put GROQ_API_KEY=... in the .env file (see README).")
        from langchain_groq import ChatGroq
        self.model = os.getenv("GROQ_MODEL") or c.DEFAULT_MODEL
        self.pause = 60 / float(os.getenv("GROQ_REQUESTS_PER_MINUTE") or c.REQUESTS_PER_MINUTE)
        extra = {"reasoning_effort": "low"} if "gpt-oss" in self.model else {}
        self.chat = ChatGroq(model=self.model, temperature=0, max_retries=0, timeout=60, **extra)

    def stop_if_no_retry_can_help(self, error):
        status = getattr(error, "status_code", None)
        if status in (401, 403):
            raise RuntimeError("Groq did not accept your key. Check GROQ_API_KEY in the .env file.") from error
        if status == 404:
            raise RuntimeError("Groq does not know this model. Check GROQ_MODEL in the .env file.") from error
        if status == 429 and ("per day" in str(error).lower() or waiting_time(error) > 120):
            raise DailyLimitReached("Groq's limit for today is used up. Start the same command again "
                                    "tomorrow. It continues where it stopped.") from error


class LocalBrain(LLMBrain):
    name = "local"

    def connect(self):
        from langchain_ollama import ChatOllama
        self.model = os.getenv("LOCAL_MODEL") or c.LOCAL_MODEL
        self.chat = ChatOllama(model=self.model, temperature=0, num_ctx=4096, num_predict=500, keep_alive="30m")

    def stop_if_no_retry_can_help(self, error):
        if getattr(error, "status_code", None) == 404:
            raise RuntimeError(f"The model is not on this computer yet. Type:  ollama pull {self.model}") from error
        if "connect" in type(error).__name__.lower() or "connect" in str(error).lower():
            raise RuntimeError("Ollama is not running. Open the Ollama app from the Start menu and try again.") from error


def waiting_time(error):
    """Groq tells us how many seconds to wait after too many calls."""
    response = getattr(error, "response", None)
    try:
        return float(response.headers.get("retry-after", 0))
    except (AttributeError, ValueError):
        return 0.0


# ---------------------------------------------------------------- the practice brain
class PracticeBrain:
    """Simple rules instead of an LLM. Never report its numbers as LLM results."""
    name = "practice"

    def start_run(self, run_name):
        self.stats = {"calls": 0, "failed_calls": 0, "tokens_in": 0, "tokens_out": 0}

    def __init__(self):
        self.start_run("test")

    def ask(self, task, form, instructions, question, facts=None):
        self.stats["calls"] += 1
        return getattr(self, "_" + task)(facts)

    def _read_alert(self, f):
        """Looks for a few words. A real LLM understands the sentence instead."""
        text = f["text"].lower()

        def has(*words):
            return any(word in text for word in words)

        event = "demand_surge"
        if has("road", "bridge", "truck", "rasta", "raste", "highway", "ٹرک", "راست", "روڈ", "ہائی وے"):
            event = "transport_block"
        elif has("factory", "plant", "production", "فیکٹری", "پلانٹ", "پیداوار"):
            event = "factory_shutdown"
        severity = "high"
        if has("half", "50", "aadh", "deirh", "one and a half", "آدھ", "پچاس", "ڈیڑھ"):
            severity = "medium"
        if has("25", "quarter", "slight", "small", "minor", "mamooli", "thor", "chauthai", "معمولی", "چوتھائی", "تھوڑ"):
            severity = "low"
        places = dict(zip(["نورآباد", "گل پور", "رحیم کوٹ", "چاند نگر", "زرباغ", "ستارہ ٹاؤن"], c.PLACES))
        places.update({p.lower(): p for p in c.PLACES})
        place = next((p for word, p in places.items() if word in text), c.PLACES[0])
        numbers = {1: ("one week", "aik haft", "ایک ہفت"), 2: ("two week", "do haft", "دو ہفت"),
                   3: ("three week", "teen haft", "تین ہفت"), 4: ("four week", "char haft", "چار ہفت"),
                   5: ("five week", "paanch haft", "پانچ ہفت"), 6: ("six week", "chhay haft", "چھ ہفت")}
        weeks = next((n for n, words in numbers.items() if has(*words)), 3)
        rumour = has("!!", "heard", "facebook", "suna hai", "kisi ne", "forward", "claims", "nobody", "voice message",
                     "dost", "tea shop", "saboot", "keh raha", "سنا ہے", "فیس بک", "نامعلوم", "پڑوسی", "ثبوت", "وائس")
        return AlertDetails(event=event, place=place, severity=severity, duration_weeks=weeks,
                            reliability="unreliable" if rumour else "reliable", reason="Practice rule: key words")

    def _propose_plans(self, f):
        best = f["recommended"]
        extra = 60 if f["events"] else 20
        plans = [Plan(quantity=max(0, best - 20), idea="Careful: keep less stock"),
                 Plan(quantity=best, idea="Balanced: follow the optimiser"),
                 Plan(quantity=min(best + extra, f["limit"]), idea="Bold: build extra stock")]
        for plan in plans:
            plan.quantity = min(plan.quantity, f["limit"])
        return ThreePlans(plans=plans, favourite=3 if f["events"] or f["raw_alert"] else 2)

    def _simple_order(self, f):
        gap = 2 * c.AVERAGE_DEMAND - f["stock"] - f["incoming"]
        panic = 80 if f["raw_alert"] else 0
        return SimpleOrder(quantity=max(0, round(f["to_fill"] + gap * 0.6 + panic)), reason="Practice rule")

    def _buyer(self, f):
        if f["last"] and f["last"].decision == "offer" and f["last"].price <= 14:
            return f["last"].model_copy(update={"decision": "accept", "message": "We agree."})
        return Offer(decision="offer", quantity=min(f["need"], f["free"], c.CONTRACT_LIMIT),
                     price=10 + f["round"], delivery_week=f["week"] + 1, message="We need fast delivery.")

    def _seller(self, f):
        last = f["last"]
        if last.price >= 12:
            return last.model_copy(update={"decision": "accept", "message": "Agreed."})
        return last.model_copy(update={"price": 12.0, "message": "Express delivery costs a little more."})


def make_brain(name):
    return {"groq": GroqBrain, "local": LocalBrain, "practice": PracticeBrain}[name]()
