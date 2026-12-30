"""Step 1: checks that everything is installed. Add  --groq  or  --local  to test a real LLM.

    python check_setup.py
    python check_setup.py --groq
    python check_setup.py --local
"""
import sys
import time

from chainmind.alerts import AlertReader, load_alerts
from chainmind.llm import make_brain
from chainmind.run import run_simulation

CALLS_PER_SHORT_SEED = 1150  # measured in practice mode

print("Python", sys.version.split()[0])
print("Alerts:", len(load_alerts()))
reader = AlertReader()
print("Alert search uses:", reader.embedder.name)
result, _, _ = run_simulation("fixed_rule", "normal", seed=0)
print("The simulator works. Cost of the fixed rule:", result["total_cost"])

if "--groq" in sys.argv or "--local" in sys.argv:
    brain = make_brain("local" if "--local" in sys.argv else "groq")
    text = "Drug inspector ne Gulpur factory seal kar di hai. Teen haftay production band rahegi."
    answer = reader.read(text, brain)
    print("\nAlert:", text)
    print("The LLM answered:", answer if answer else "nothing. Read the messages above.")
    if brain.name == "local" and answer:
        # a second, new question shows the normal speed (the first one also loads the model)
        start = time.time()
        reader.read(f"Traffic police: the Zarbagh road is closed for two weeks. (speed test {start:.0f})", brain)
        seconds = time.time() - start
        print(f"\nSpeed: about {seconds:.0f} seconds per call.")
        for seeds in (1, 3, 5):
            print(f"Short experiment with {seeds} seeds: roughly {seeds * CALLS_PER_SHORT_SEED * seconds / 3600:.0f} hours.")
else:
    print("\nAll good. Now test your key:  python check_setup.py --groq")
