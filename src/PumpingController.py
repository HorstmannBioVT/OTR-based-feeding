from datetime import datetime, timedelta
import csv
from tkinter import Tk

from src.constants import (
    UPDATE_INTERVAL_SECONDS,
    DENSITY_LIQUID,
)
from src.pump_control import AzuraPumpController
from src.scale_parser import OutputScaleFeeder

init_otr_to_glucose_factor: float = 0.1666  # Default conversion factor [g/mmol]


class PumpingController:
    """Manages a mock glucose feed pump based on OTR integral."""

    pump_control = AzuraPumpController()
    disable_glucose_adjust_var = False

    def __init__(
        self,
        master: Tk,
        reactor_volume: float,
        glucose_concentration: float,
        pump_m: float,
        pump_n: float,
        log_file: str,
        com_port: str,
        scale_log_file_path: str,
        otr_to_glucose_factor: float = init_otr_to_glucose_factor,  # Default conversion factor
        feed_to_target_glucose_entry: float = 10,
    ) -> None:
        """Initialize the pump controller with user-specified parameters.

        Args:
            reactor_volume: Volume of the bioreactor (L).
            glucose_concentration: Glucose feed concentration (g/L).
            pump_m: Slope for pump flow rate (mL/h).
            pump_n: Offset for pump flow rate (mL).
            log_file: Path to the log file for recording pump data.
            com_port: COM port for pump communication.
            otr_to_glucose_factor: Conversion factor from OTR to glucose (default 0.1666).
            feed_to_target_glucose_entry: Initial target glucose concentration to feed (g/L).
        """
        self.master: Tk = master
        self.glucose_concentration: float = glucose_concentration
        self.feed_to_target_glucose_entry: float = feed_to_target_glucose_entry
        self.reactor_volume: float = reactor_volume
        self.pump_m: float = pump_m
        self.pump_n: float = pump_n
        self.scale_log_file_path = scale_log_file_path
        self.otr_to_glucose_factor: float = (
            otr_to_glucose_factor  # mmol/h to g/h
        )
        self.otr_integral_increment: float = 0.0  # mMol
        self.prev_integral_increment: float = 0.0  # mMol
        self.fed_volume: float = 0.0  # mL
        self.target_glucose_g = 0.0
        self.current_pump_rate_percent: float = (
            0.0  # Track current pump rate % (mL/h)
        )
        self.flow_rate: float = 0.0  # Track current pump flow rate (mL/h)
        self.last_timestamp: datetime | None = None
        self.last_otr: float | None = None
        self.is_feeding: bool = False
        self.com_port: str = com_port
        self.start_time = None
        self.log_file: str = log_file

        # Write initial parameters to the log file
        self._initialize_log()

        self.pump_control.connect_to_com(self.com_port)

    def _initialize_log(self) -> None:
        """Initialize the log file with headers and initial parameters."""
        initial_data = [
            {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Pump Rate (%)": 0.0,
                "Flow Rate (mL/h)": 0.0,
                "Fed Mass (g)": 0.0,
                "Target Fed Mass (g)": 0.0,
                "Integral (mmol/L)": 0.0,
                "Reactor Volume (L)": self.reactor_volume,
                "Glucose Concentration (g/L)": self.glucose_concentration,
                "Pump Slope (mL/h)": self.pump_m,
                "Pump Offset (mL)": self.pump_n,
                "Glucose_factor   (-)": self.otr_to_glucose_factor,
                "PID": "",
            }
        ]
        with open(self.log_file, "w", newline="") as f:
            writer = csv.DictWriter(
                f, fieldnames=initial_data[0].keys(), delimiter="\t"
            )
            writer.writeheader()
            writer.writerows(initial_data)

    def _log_pump_data(self) -> None:
        """Append current pump data to the log file."""
        data = {
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Pump Rate (%)": self.current_pump_rate_percent,
            "Flow Rate (mL/h)": self.flow_rate,
            "Fed Mass (g)": self.scale_feed_tracker.total_grams_fed,
            "Target Fed Mass (g)": f"{self.target_glucose_g:.3f}",
            "Integral (mmol/L)": f"{self.otr_integral_increment:.3f}",
            "Reactor Volume (L)": (
                self.reactor_volume + (self.fed_volume / 1000)
            ),
            "Glucose Concentration (g/L)": self.glucose_concentration,
            "Pump Slope (mL/h)": self.pump_m,
            "Pump Offset (mL)": self.pump_n,
            "Glucose_factor   (-)": self.otr_to_glucose_factor,
            "PID": self.scale_feed_tracker.getPIDstr(),
        }
        with open(self.log_file, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=data.keys(), delimiter="\t")
            writer.writerow(data)

    def init_feed(self):
        print(
            f"Feed started. Pumping {self.feed_to_target_glucose_entry} g/L glucose."
        )
        self.pump_control.start_pump()
        feed_time = self.pump_constant_concentration(
            self.feed_to_target_glucose_entry
        )
        return feed_time

    def start_feeding(self) -> None:
        """Start tracking OTR integral for pump control."""
        print("Started glucose feeding control.")
        self.is_feeding = True
        self.start_time = datetime.now()
        self.scale_feed_tracker = OutputScaleFeeder(self.scale_log_file_path)

    def update_otr_integral_increment(self, data: dict) -> None:
        """Update the OTR integral using the latest data point for the most recent time interval.

        Args:
            data: A dictionary containing track data with keys as column names and lists as values.
        """
        if not self.is_feeding:
            return

        if not data["Timestamp"]:
            print("Warning: Data is empty, skipping OTR update.")
            return

        # Assuming data is sorted by Timestamp; if not, sorting would be needed
        if self.last_timestamp is None:
            self.last_timestamp = datetime.now()
            self.last_otr = data["OTR.PV [mMol/h]"][-1]
            print(
                "Initialized OTR tracking with timestamp:", self.last_timestamp
            )
            return

        current_otr = data["OTR.PV [mMol/h]"][-1]
        current_timestamp = datetime.now()

        if current_timestamp <= self.last_timestamp:
            print("No new data points for OTR update.")
            return
        seconds_to_pause_update = 3600
        # Check and adjust glucose factor if needed
        # Only update after 1 h of runtime
        if (
            self.start_time
            and not self.disable_glucose_adjust_var
            and (current_timestamp - self.start_time).total_seconds()
            >= seconds_to_pause_update
        ):
            self._check_and_adjust_glucose_factor(
                current_otr, current_timestamp
            )
        else:
            print("Skipping factor check")
        time_diff = (
            current_timestamp - self.last_timestamp
        ).total_seconds() / 3600.0  # Hours

        integral_increment = round(
            0.5 * (self.last_otr + current_otr) * time_diff, 3
        )
        integral_increment = max(
            self.prev_integral_increment, integral_increment
        )  # Prevent negative increments and prevent decrease of feedrate due to cell performance

        self.prev_integral_increment = integral_increment
        self.otr_integral_increment = round(
            integral_increment, 3
        )  # Accumulate total mMol
        print(
            f"OTR integral updated: {self.otr_integral_increment:.2f} mMol (total)"
        )

        self.last_timestamp = current_timestamp
        self.last_otr = current_otr
        self.update_pump()

    def update_pump(self) -> None:
        # Calculate total glucose to be fed (g) from total OTR integral
        self.target_glucose_g += (
            self.otr_integral_increment * self.otr_to_glucose_factor
        )  # mmol * g/mmol => g

        # Use OutputScaleFeeder to get pump rate from PID
        if hasattr(self, "scale_feed_tracker") and self.scale_feed_tracker:
            pump_percent = self.scale_feed_tracker.step(self.target_glucose_g)
            self.set_pump_percentage_staggered(pump_percent)

        # Optionally, log the pump data as before
        self._log_pump_data()
        self.master.pump_data["Timestamp"].append(datetime.now())
        self.master.pump_data["Pump Rate"].append(self.flow_rate)
        self.master.pump_data["Target Fed Mass"].append(
            round(self.target_glucose_g, 3)
        )
        self.master.pump_data["Fed Mass"].append(
            round(self.scale_feed_tracker.total_grams_fed, 3)
        )

    def set_pump_rate(self, target_flow_rate: float) -> None:
        time = UPDATE_INTERVAL_SECONDS
        divide_factor = 1
        # Cancel any existing root.after call
        if hasattr(self, "after_id") and self.after_id is not None:
            self.master.root.after_cancel(self.after_id)
            self.after_id = None

        if target_flow_rate < self.pump_n:
            pump_percentage = 0
            divide_factor = target_flow_rate / self.pump_n

            # Calculate the adjusted time based on the ratio of desired to actual rate
            time = min(
                divide_factor * UPDATE_INTERVAL_SECONDS,
                UPDATE_INTERVAL_SECONDS,
            )

            time = int(time)  # Convert to integer seconds

            print(
                f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}: Setting pump rate to {self.pump_n} ml/h for {time} seconds to achieve {target_flow_rate} ml/h."
            )

            # Schedule the pump to stop after the calculated time
            self.after_id = self.master.root.after(
                time * 1000, lambda: self.pump_control.stop_pump()
            )
        else:
            pump_percentage = round(
                max(
                    0.1,
                    ((target_flow_rate / divide_factor) - self.pump_n)
                    / self.pump_m,
                ),
                1,
            )

        print(
            f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}: Setting pump percentage to {pump_percentage}%"
        )
        self.current_pump_rate_percent = pump_percentage
        self.current_pump_rate_ml = target_flow_rate

        if self.pump_control:
            self.pump_control.set_pump_percentage(pump_percentage)

    def set_pump_percentage(self, percentage: float):
        time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if self.pump_control:
            print(f"{time_str}: Setting pump rate to {percentage}% manually")
            self.pump_control.set_pump_percentage(percentage)

    def set_pump_percentage_staggered(self, percentage: float):
        time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        percentage_setpoint = 100
        self.current_pump_rate_percent = percentage
        if self.pump_control:
            if hasattr(self, "after_id") and self.after_id is not None:
                self.master.root.after_cancel(self.after_id)
                self.after_id = None

            if percentage <= 0:
                self.pump_control.stop_pump()
                return
            elif percentage <= percentage_setpoint:
                # Staggered operation: pulse for percentage * cycle_time seconds
                on_time = (
                    percentage / percentage_setpoint
                ) * UPDATE_INTERVAL_SECONDS  # e.g., 1% = 3s
                off_time = UPDATE_INTERVAL_SECONDS - on_time
                actual_pump_percent = 0.1
                print(
                    f"{time_str}: Pulsing pump at {actual_pump_percent}% ({on_time:.2f}s on, {off_time:.2f}s off per {UPDATE_INTERVAL_SECONDS}s)"
                )
                self.pump_control.set_pump_percentage(
                    actual_pump_percent
                )  # Run at base rate
                self.after_id = self.master.root.after(
                    round(on_time * 1000), lambda: self.pump_control.stop_pump()
                )
            else:
                print(f"{time_str}: Setting pump rate to {percentage}%")
                self.pump_control.set_pump_percentage(min(20, percentage))

    def calculate_target_pump_rate(self) -> float:
        """Calculate the target pump rate based on OTR integral.

        Returns:
            Tuple of (pump rate percentage, flow rate in mL/h).
        """
        # otr_to_glucose_factor = (
        #   0.1666  # 1 mMol O2 equivalent to 1/6 mMol glucose consumption
        # )
        target_glucose_grams_h = (
            self.last_otr * self.otr_to_glucose_factor
        )  # mmol * g/mmol => g

        feed_volume_L_h = (
            target_glucose_grams_h / self.glucose_concentration
        ) / DENSITY_LIQUID  # L/h

        flow_rate = feed_volume_L_h * 1000.0  # mL/h

        print(f"Calculated flow rate: {flow_rate:.2f} mL/h")

        return round(flow_rate, 2)

    def increase_fed_volume(self, volume: float):
        self.fed_volume += round(volume, 3)

    def pump_constant_concentration(self, concentration: float) -> float:
        """Set the pump to pump to a set concentration once.

        Args:
            concentration: The target glucose concentration (g/L).
        """
        gram_to_feed = self.reactor_volume * concentration  # g
        volume_to_feed = gram_to_feed / self.glucose_concentration * 1000  # mL
        max_pump_rate = self.pump_m * 10 - self.pump_n  # mL/h at 10 %
        duration = (volume_to_feed / max_pump_rate) * 3600  # seconds
        if concentration > 0:
            self.pump_control.set_pump_percentage(10)
            print(
                f"Feeding {self.reactor_volume} L reactor with {self.glucose_concentration} g/L glucose for {duration:.2f} seconds ({duration / 60:.2f} minutes) at 10 % to reach {concentration} g/L."
            )
            self.master.root.after(
                int(duration * 1000),
                lambda: (
                    self.pump_control.stop_pump(),
                    self.start_feeding(),
                    self.increase_fed_volume(volume_to_feed),
                ),
            )
        else:
            duration = 0
            self.pump_control.stop_pump()
            self.start_feeding()

        return duration  # Return the duration for testing purposes

    def _check_and_adjust_glucose_factor(
        self, current_otr: float, current_timestamp: datetime
    ) -> None:
        """Check OTR growth rate over the last "time' minutes and adjust glucose factor if needed.

        Args:
            current_otr: Current OTR value in mMol/h
            current_timestamp: Current timestamp
        """

        time = 10  # min
        # Store current OTR reading with timestamp
        if not hasattr(self, "otr_history"):
            self.otr_history = []
            self.min_otr_increase = 2  # minimum required OTR increase
            self.factor_increase_step = (
                1.5  # how much to increase the factor by
            )
            print(
                f"setup for glucose factor increase when less than {self.min_otr_increase} is not increased over {time} min with {self.factor_increase_step}"
            )

        self.otr_history.append((current_timestamp, current_otr))
        # Check if we have data from time+ minutes ago to compare
        if len(self.otr_history) >= 2:
            # Get the oldest reading (from time minutes ago)
            oldest_timestamp, oldest_otr = self.otr_history[0]
            time_span_minutes = (
                current_timestamp - oldest_timestamp
            ).total_seconds() / 60.0

            print(
                "_check_and_adjust_glucose_factor",
                len(self.otr_history),
                time_span_minutes,
                time_span_minutes,
                time,
                time_span_minutes >= time,
            )
            # Only check if we have at least time minutes of data
            if time_span_minutes >= time:
                otr_increase = (
                    (current_otr - oldest_otr) / time_span_minutes
                ) * time
                print(
                    f"OTR increase in last {time_span_minutes}min: {otr_increase}"
                )
                if otr_increase < self.min_otr_increase:
                    old_factor = self.otr_to_glucose_factor
                    self.otr_to_glucose_factor += (
                        init_otr_to_glucose_factor * 0.5
                    )

                    self.otr_to_glucose_factor = min(
                        self.otr_to_glucose_factor, 1
                    )  # cap at 1
                    print(
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S") + ": "
                        f"OTR increase ({otr_increase:.2f} mMol/h over {time_span_minutes:.1f} min) "
                        f"below threshold ({self.min_otr_increase}). "
                        f"Increased glucose factor from {old_factor:.4f} to {self.otr_to_glucose_factor:.4f}."
                        f"Waiting for {time} minutes before next adjustment."
                    )

                    # Remove OTR history entries to prevent wind-up
                    self.otr_history = []

        # Remove entries older than time *2 minutes
        cutoff_time = current_timestamp - timedelta(minutes=time * 2)
        self.otr_history = [
            (t, otr) for t, otr in self.otr_history if t >= cutoff_time
        ]
