import os
from datetime import datetime
from typing import List, Tuple, Optional
from .PID import PIDController


class OutputWaageFeeder:
    """
    Reads a Sartorius outputwaage file, tracks fed grams over time, and uses a PID controller
    to adjust a (mock) pump to achieve the desired total grams fed. The pump setting is in %.
    """

    def __init__(self, tsv_path: str, pid_controller: PIDController):
        self.tsv_path = tsv_path
        self.pid = pid_controller
        self.data = self._read_waage_file()
        self.current_index = 0  # Tracks the current time step in the data
        self.total_grams_fed = 0.0
        self.last_time = None

    def _read_waage_file(self) -> List[Tuple[datetime, float]]:
        """
        Reads the TSV file and returns a list of (timestamp, grams) tuples.
        """
        data = []
        with open(self.tsv_path, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split("\t")
                if len(parts) == 2:
                    try:
                        timestamp = datetime.strptime(
                            parts[0], "%Y-%m-%d %H:%M:%S.%f"
                        )
                        # Extract grams from the string, e.g., 'N     +  1813.3'
                        grams_str = parts[1].split("+")[-1].strip()
                        grams = float(grams_str)
                        data.append((timestamp, grams))
                    except Exception:
                        continue
        return data

    def get_target_grams(self, target_func) -> float:
        """
        Returns the target grams to be fed at the current time using a user-supplied function.
        """
        if self.current_index < len(self.data):
            current_time, _ = self.data[self.current_index]
            return target_func(current_time)
        return 0.0

    def step(self, target_func) -> None:
        """
        Advances one step (call this every X seconds). Reads the current grams, computes the error,
        and uses the PID controller to adjust the pump (mocked as a print statement).
        """
        if self.current_index >= len(self.data):
            print("End of data.")
            return
        timestamp, grams = self.data[self.current_index]
        self.total_grams_fed = grams
        target_grams = target_func(timestamp)
        pump_percent = self.pid.compute(self.total_grams_fed)
        print(
            f"[{timestamp}] Target: {target_grams:.2f}g, Actual: {grams:.2f}g, Pump: {pump_percent:.1f}%"
        )
        self.current_index += 1

    def reset(self):
        self.current_index = 0
        self.total_grams_fed = 0.0
        self.pid.error_sum = 0.0
        self.pid.last_error = 0.0
        self.pid.last_time = datetime.now()
        self.pid.last_output = 0.0
