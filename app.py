"""The dashboard. Start it with:  streamlit run app.py"""
import datetime
import os
import threading

import pandas as pd
import streamlit as st

from chainmind import config as c
from chainmind.agents import FixedRule
from chainmind.alerts import AlertReader, load_alerts
from chainmind.llm import DailyLimitReached, make_brain
from chainmind.run import make_agents, make_event, one_week
from chainmind.simulator import SupplyChain

st.set_page_config(page_title="ChainMind", page_icon="💊", layout="wide")


def read_secrets():
    """On Streamlit Cloud the key is kept in "Secrets", never in the code or on GitHub."""
    try:
        for name in ("GROQ_API_KEY", "GROQ_MODEL", "CHAINMIND_PUBLIC"):
            if name in st.secrets:
                os.environ[name] = str(st.secrets[name])
    except Exception:
        pass        # no secrets on your own computer: the .env file is used


read_secrets()
# Public version: visitors play with the practice rules and may ask the real LLM only a few times.
PUBLIC = os.getenv("CHAINMIND_PUBLIC") == "1"
READS_PER_DAY, READS_PER_VISITOR = 60, 5


@st.cache_resource
def public_reader_state():
    """One Groq connection and one counter, shared by all visitors."""
    return {"brain": make_brain("groq"), "lock": threading.Lock(), "day": None, "used": 0}


def read_for_visitor(text):
    """Asks Groq, but keeps the daily limit of the free plan safe. Returns (answer, message)."""
    if st.session_state.get("reads", 0) >= READS_PER_VISITOR:
        return None, f"You have used your {READS_PER_VISITOR} free tries. Thank you for testing!"
    state = public_reader_state()
    with state["lock"]:                 # one visitor at a time
        today = datetime.datetime.now(datetime.timezone.utc).date()
        if state["day"] != today:
            state["day"], state["used"] = today, 0
        if state["used"] >= READS_PER_DAY:
            return None, "The free AI limit for today is used up. Please come back tomorrow."
        state["used"] += 1
        st.session_state.reads = st.session_state.get("reads", 0) + 1
        state["brain"].start_run("public")
        return get_reader().read(text, state["brain"]), None


@st.cache_resource(show_spinner="Loading the alert search...")
def get_reader():
    return AlertReader()


BRAINS = {"practice": "Practice rules (free, not an LLM)", "groq": "Groq LLM (needs your key)",
          "local": "Local LLM (free, needs Ollama)"}
if PUBLIC:
    BRAINS = {"practice": "Practice rules (not an LLM)"}


def new_game(brain_name, seed, llm_start):
    """Two supply chains with the same patients: one for ChainMind, one for the fixed rule."""
    brain = make_brain(brain_name)
    brain.start_run(f"dashboard/{seed}/{llm_start}")
    sim, rule_sim = SupplyChain(seed), SupplyChain(seed)
    game = {"sim": sim, "agents": make_agents("chainmind", sim, brain, get_reader()), "brain": brain,
            "rule_sim": rule_sim, "rule": FixedRule(rule_sim), "llm_start": llm_start, "news": None,
            "warm_up": FixedRule(sim, shared=True)}
    while sim.week < llm_start - 1:     # the fixed rule plays the first weeks to save LLM calls
        one_week(sim, game["warm_up"])
        one_week(rule_sim, game["rule"])
    st.session_state.game = game


def play_week():
    game = st.session_state.game
    if game["sim"].week < c.WEEKS:
        one_week(game["sim"], game["agents"], game["news"])
        one_week(game["rule_sim"], game["rule"])
        game["news"] = None


def show_error(error):
    st.error(str(error))
    st.session_state.pop("game", None)
    st.stop()


st.title("ChainMind")
st.caption("Four AI agents run a medicine supply chain. Trigger a disruption and watch how they react. Everything is simulated.")

# ---------------------------------------------------------------- left side: settings
with st.sidebar:
    st.header("Settings")
    brain_name = st.radio("Brain", list(BRAINS), format_func=BRAINS.get)
    seed = st.number_input("Seed (which patients come)", 0, 99, 0)
    llm_start = st.slider("Agents start in week", 1, 8, 1 if brain_name == "practice" else 5,
                          help="The fixed rule plays the weeks before. This saves LLM calls.")
    if st.button("Start new simulation", type="primary", width="stretch"):
        try:
            new_game(brain_name, int(seed), llm_start)
        except Exception as error:
            show_error(error)

live, reader_tab, results_tab = st.tabs(["Live simulation", "Alert reader", "Experiment results"])

# ---------------------------------------------------------------- tab 1
with live:
    if "game" not in st.session_state:
        st.info("Press **Start new simulation** on the left.")
    else:
        game = st.session_state.game
        sim, rule_sim, agents = game["sim"], game["rule_sim"], game["agents"]
        if game["brain"].name == "practice":
            st.warning("Practice mode: the agents follow simple rules. This is not an LLM.")

        alerts = load_alerts("test")
        alerts = alerts[alerts["severity"] != "low"]
        left, right = st.columns([3, 1], vertical_alignment="bottom")
        kind = left.selectbox("Disruption", ["demand_surge", "factory_shutdown", "transport_block", "false_rumour"],
                              format_func=lambda k: k.replace("_", " ").capitalize())
        if kind == "false_rumour":
            choices = alerts[alerts["reliability"] == "unreliable"]
        else:
            choices = alerts[(alerts["event"] == kind) & (alerts["reliability"] == "reliable")]
        row = left.selectbox("News text", choices.index, format_func=lambda i: choices.loc[i, "text"])
        can_trigger = not agents.alerts and not game["news"] and sim.week < c.WEEKS - 4
        if right.button("Trigger disruption", disabled=not can_trigger, width="stretch",
                        help="One disruption per simulation. It starts 2 weeks after the news."):
            game["news"] = choices.loc[row, "text"]
            if kind != "false_rumour":
                sim.event = rule_sim.event = make_event(choices.loc[row], sim.week + 1)
            st.rerun()
        if game["news"]:
            st.info(f"The news arrives next week: {game['news']}")

        one, many, _ = st.columns([1, 1, 3])
        try:
            if one.button("Next week", disabled=sim.week >= c.WEEKS, width="stretch"):
                with st.spinner("The agents are working..."):
                    play_week()
                st.rerun()
            if many.button("Play to the end", disabled=sim.week >= c.WEEKS, width="stretch"):
                bar = st.progress(0.0)
                while sim.week < c.WEEKS:
                    play_week()
                    bar.progress(sim.week / c.WEEKS, f"Week {sim.week}")
                st.rerun()
        except (DailyLimitReached, RuntimeError) as error:
            show_error(error)

        if sim.history:
            mind, rule = pd.DataFrame(sim.history), pd.DataFrame(rule_sim.history)
            a, b, d, e = st.columns(4)
            a.metric("Week", f"{sim.week} of {c.WEEKS}")
            cost, rule_cost = mind["total_cost"].sum(), rule["total_cost"].sum()
            b.metric("Total cost", f"{cost:,.0f}", f"{cost - rule_cost:,.0f} against the fixed rule", delta_color="inverse")
            service, rule_service = mind["served"].sum() / mind["demand"].sum(), rule["served"].sum() / rule["demand"].sum()
            d.metric("Patients served on time", f"{service:.1%}", f"{100 * (service - rule_service):+.1f} points against the fixed rule")
            e.metric("Practice calls" if game["brain"].name == "practice" else "LLM calls", game["brain"].stats["calls"])
            if sim.event:
                last = sim.event["start_week"] + sim.event["duration_weeks"] - 1
                st.write(f"**Real event:** {sim.event['event'].replace('_', ' ')}, weeks {sim.event['start_week']} to {last}")

            left, right = st.columns(2)
            left.subheader("Patients without medicine")
            left.line_chart(pd.DataFrame({"ChainMind": mind["demand"] - mind["served"],
                                          "Fixed rule": rule["demand"] - rule["served"]}).set_index(mind["week"]),
                            color=["#2563b8", "#e0913a"], x_label="Week", y_label="Units missing")
            right.subheader("Stock in each company (ChainMind)")
            right.line_chart(mind.set_index("week")[[f"stock_{n}" for n in c.COMPANIES]].rename(columns=lambda x: x[6:]),
                             x_label="Week", y_label="Units")

            st.subheader("What the agents did")
            if agents.log:
                weeks = sorted({entry["week"] for entry in agents.log}, reverse=True)
                chosen = st.selectbox("Week", weeks)
                for column, name in zip(st.columns(4), c.COMPANIES):
                    column.markdown(f"**{name.capitalize()}**")
                    for entry in agents.log:
                        if entry["week"] == chosen and entry["company"] == name:
                            column.markdown(f"*{entry['step']}*")
                            column.text(entry["text"])
            if sim.contracts:
                st.subheader("Contract ledger")
                st.dataframe(pd.DataFrame(sim.contracts), hide_index=True)

# ---------------------------------------------------------------- tab 2
with reader_tab:
    st.write("Write any news in English, Urdu or Roman Urdu. The reader turns it into facts.")
    if PUBLIC:
        st.caption(f"This tab uses a real LLM. Each visitor has {READS_PER_VISITOR} tries. "
                   "Your text is sent to Groq, so do not write private information.")
    text = st.text_area("News", "Suna hai Gulpur factory char haftay band rahegi, jaldi stock kar lo!!!", max_chars=400)
    if st.button("Read this news") and text.strip():
        try:
            message = None
            if PUBLIC:
                answer, message = read_for_visitor(text)
            else:
                answer = get_reader().read(text, make_brain(brain_name))
            if message:
                st.info(message)
            elif answer is None:
                st.error("The AI did not answer. Please try again.")
            else:
                st.table(pd.Series(answer.model_dump()).astype(str).rename("Answer"))
                st.write("Similar solved alerts that were used as examples (RAG):")
                st.dataframe(get_reader().find_similar(text).drop(columns=["split"]), hide_index=True)
        except (DailyLimitReached, RuntimeError) as error:
            st.error(str(error))

# ---------------------------------------------------------------- tab 3
with results_tab:
    st.caption("local_short holds the real LLM results. practice holds the results of simple rules.")
    source = st.radio("Results from", ["local_short", "local", "groq", "practice"], horizontal=True)
    folder = c.RESULTS_FOLDER / source
    if (folder / "SUMMARY.md").exists():
        for image in ("chart_cost.png", "chart_service.png"):
            st.image(str(folder / image), width=800)
        st.markdown((folder / "SUMMARY.md").read_text(encoding="utf-8"))
    else:
        st.info("No results yet. Run the experiment first (see README, step 4).")
