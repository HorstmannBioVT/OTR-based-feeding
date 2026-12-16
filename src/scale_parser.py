from datetime import datetime
from .PID import PIDController
from tkinter import filedialog


class OutputScaleFeeder:
    """
    Reads a Sartorius outputwaage file, tracks fed grams over time, and uses a PID controller
    to adjust a pump to achieve the desired total grams fed. The pump setting is in %.
    Only the last valid row is read on init, and the initial scale value is used as a tare.
    """

    def __init__(self, tsv_path: str):
        self.tsv_path = tsv_path
        self.pid = PIDController(
            Kp=2.5,
            Ki=0.5,
            Kd=1.5,
            target=0,
            max_rate=100.0,
        )
        self.last_timestamp = None
        self.last_grams = 0.0
        self._read_last_scale_value()
        self.tare_value = self.last_grams
        self.total_grams_fed = 0.0
        self.pump_percent = 0

    def getPIDstr(self):
        return f"{self.pid.target}/{self.pid.error_sum}"

    def _read_last_scale_value(self) -> None:
        """
        Reads only the last valid row from the TSV file and sets tare value.
        """
        last_valid = None
        with open(self.tsv_path, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split("\t")
                if len(parts) == 2:
                    try:
                        timestamp = datetime.strptime(
                            parts[0], "%Y-%m-%d %H:%M:%S.%f"
                        )
                        extracted_weight = parts[1].split()
                        if len(extracted_weight) == 3:
                            token, sign, value = extracted_weight
                            grams = float(value)
                            if sign == "-":
                                grams *= -1
                            last_valid = (timestamp, grams)
                        elif len(extracted_weight) == 2:
                            token, value = extracted_weight
                            grams = float(value)
                            last_valid = (timestamp, grams)
                    except Exception as e:
                        print(e)
                        continue
        print(self.last_timestamp, "Current scale weight", last_valid)
        if last_valid:
            self.last_timestamp, self.last_grams = last_valid
        else:
            self.last_timestamp, self.last_grams = None, 0.0

    def step(self, grams_to_be_fed: float) -> float:
        """
        Reads the last value, computes the error, and uses the PID controller to adjust the pump.
        All values are relative to the initial tare value.
        """
        self._read_last_scale_value()
        print("grams_to_be_fed", grams_to_be_fed)
        if self.last_timestamp is None:
            print("No valid scale data.")
            return self.pump_percent
        self.total_grams_fed = self.tare_value - self.last_grams
        self.pid.set_target(grams_to_be_fed)
        print("self.pid.target", self.pid.target)
        self.pump_percent = self.pid.compute(self.total_grams_fed)
        print(
            f"[{self.last_timestamp}] Target: {grams_to_be_fed:.3f}g, Actual: {self.total_grams_fed:.3f}g, Pump: {self.pump_percent:.1f}%"
        )
        return self.pump_percent

    def reset(self):
        self._read_last_scale_value()
        self.total_grams_fed = 0.0
        self.pid.error_sum = 0.0
        self.pid.last_error = 0.0
        self.pid.last_time = datetime.now()
        self.pid.last_output = 0.0
        # Reset tare to current value
        self.tare_value = self.last_grams
