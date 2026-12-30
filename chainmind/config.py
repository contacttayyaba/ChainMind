"""All the settings of the project in one place.

If you want to change a number (a cost, a delay, a limit), change it here.
"""
from pathlib import Path

# ---------- Folders ----------
PROJECT_FOLDER = Path(__file__).resolve().parent.parent
ALERTS_FILE = PROJECT_FOLDER / "data" / "alerts.csv"
RESULTS_FOLDER = PROJECT_FOLDER / "results"
DATABASE_FILE = RESULTS_FOLDER / "chainmind.db"
PLACES = ["Noorabad", "Gulpur", "Rahimkot", "Chandnagar", "Zarbagh", "Sitara Town"]

# ---------- The supply chain ----------
# Orders go left to right. Medicine flows right to left.
COMPANIES = ["pharmacy", "wholesaler", "distributor", "factory"]
SUPPLIER_OF = {"pharmacy": "wholesaler", "wholesaler": "distributor", "distributor": "factory"}
CUSTOMER_OF = {"wholesaler": "pharmacy", "distributor": "wholesaler", "factory": "distributor"}

WEEKS = 24                  # length of one simulation
AVERAGE_DEMAND = 100        # patients' normal demand per week (units)
DEMAND_SPREAD = 15          # normal up and down of demand (standard deviation)
DELIVERY_WEEKS = 2          # a normal delivery (or a factory batch) takes 2 weeks
EXPRESS_WEEKS = 1           # a contract delivery takes 1 week
START_STOCK = 50            # stock of every company in week 1
SHELF_LIFE_WEEKS = 20       # medicine expires 20 weeks after it was made

# ---------- Costs (per unit) ----------
STORAGE_COST = 0.25         # keeping one unit for one week
SHORTAGE_COST = 10.0        # one unit a patient needed but did not get
LATE_COST = 1.0             # one unit a company owes to its customer, per week
EXPIRY_COST = 3.0           # one expired unit
TRANSPORT_COST = 0.10       # normal delivery
EXPRESS_COST = 1.50         # contract (express) delivery
UNIT_PRICE = 10.0           # normal price of one unit between companies

# ---------- Limits used by the rule check ----------
TRUCK_LIMIT = 250           # largest normal order in one week
FACTORY_CAPACITY = 180      # most the factory can make in one week
BUDGET_WEEKS = 4            # the budget looks at the last 4 weeks together
BUDGET_LIMIT = 8000         # most a company can spend in those 4 weeks
CONTRACT_LIMIT = 100        # largest contract
PRICE_RANGE = (8.0, 20.0)   # allowed price in a contract

# ---------- Disruptions ----------
ALERT_WEEK = 6              # the news alert arrives in week 6 ...
WARNING_WEEKS = 2           # ... and the event starts 2 weeks later
SURGE_EXTRA = {"low": 0.25, "medium": 0.50, "high": 0.90}     # extra patient demand
SHUTDOWN_LOSS = {"low": 0.25, "medium": 0.50, "high": 1.00}   # lost factory output
BLOCK_DELAY = {"low": 1, "medium": 2, "high": 3}              # extra delivery weeks
BLOCKED_ROUTE_BUYER = "wholesaler"  # the road distributor -> wholesaler gets blocked

# ---------- Tools ----------
SMOOTHING = 0.3             # exponential smoothing: weight of the newest week
FORECAST_WEEKS = 4
SAFETY_FACTOR = 1.65        # safety stock for about 95% protection
WHAT_IF_RUNS = 200
WHAT_IF_WEEKS = 12
NEGOTIATION_ROUNDS = 3
MAX_ATTEMPTS = 2            # after 2 rejected plans the fixed rule takes over

# ---------- The language model (Groq) ----------
DEFAULT_MODEL = "openai/gpt-oss-20b"
LOCAL_MODEL = "gemma3:4b"   # runs on your own computer with Ollama
LLM_TRIES = 3               # a failed call is tried 3 times
REQUESTS_PER_MINUTE = 9     # Groq's free plan allows 10. Change it in the .env file.
# Groq prices in US dollars per million tokens (December 2026). Check groq.com/pricing.
PRICE_IN, PRICE_OUT = 0.17, 0.36
# This small model runs on your own computer. It turns a sentence into numbers.
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
SIMILAR_ALERTS = 3          # solved examples shown to the alert reader

# ---------- The experiment ----------
SCENARIOS = ["normal", "demand_surge", "factory_shutdown", "transport_block", "false_rumour"]
DISRUPTIONS = ["demand_surge", "factory_shutdown", "transport_block"]
MAIN_SYSTEMS = ["fixed_rule", "fixed_rule_shared", "llm_only", "chainmind"]
ABLATIONS = ["no_alert_reader", "no_what_if", "no_negotiation"]
ABLATION_SCENARIOS = ["factory_shutdown", "false_rumour"]
SEEDS = 10
# The short experiment: the shared fixed rule plays weeks 1 to 4 for every system,
# the simulation ends after week 18, and only weeks 5 to 18 are measured.
SHORT_FIRST_WEEK, SHORT_LAST_WEEK = 5, 18
