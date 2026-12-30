"""The memory of the agents, saved in a small SQLite database.

Every week the agent compares its last forecast with what really happened and saves a lesson.
Later it looks up the most useful lessons for its present situation.
"""
import sqlite3


class Memory:
    def __init__(self, file=":memory:"):
        self.db = sqlite3.connect(file, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS lessons "
                        "(company TEXT, week INTEGER, situation TEXT, error REAL, lesson TEXT)")

    def save(self, company, week, situation, forecast, real):
        error = (real - forecast) / max(1, forecast)
        direction = "too low" if error > 0 else "too high"
        lesson = (f"Week {week} ({situation}): forecast {forecast:.0f}, real demand {real:.0f}, "
                  f"so the forecast was {abs(error):.0%} {direction}.")
        self.db.execute("INSERT INTO lessons VALUES (?, ?, ?, ?, ?)", (company, week, situation, error, lesson))
        return lesson

    def recall(self, company, situation, how_many=2):
        """Same situation first, then the biggest mistakes, then the newest."""
        rows = self.db.execute(
            "SELECT lesson FROM lessons WHERE company = ? AND ABS(error) >= 0.15 "
            "ORDER BY situation = ? DESC, ABS(error) DESC, week DESC LIMIT ?", (company, situation, how_many))
        return [row[0] for row in rows]
