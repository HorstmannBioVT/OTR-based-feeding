import sys
from datetime import datetime
from time import sleep
from tkinter import (
    Tk,
    Label,
    Frame,
    Button,
    Entry,
    DISABLED,
    BOTTOM,
    LEFT,
    TOP,
    BOTH,
)
from tkinter import BooleanVar, Checkbutton
from tkinter.ttk import Treeview
from tkinter import filedialog
import os

from src.PumpingController import PumpingController
from src.constants import UPDATE_INTERVAL_SECONDS
from src.utils import PumpParameterDialog


class BioreactorPlotter:
    """A class to continuously read and display bioreactor data from a CSV file in a Tkinter GUI."""

    def __init__(self, params: tuple) -> None:
        self.file_path: str = None
        self.temp_path: str = "temp_copy.csv"
        self.root: Tk = None
        self.track_tree: Treeview = None
        self.pump_tree: Treeview = None
        self.pump_rate_label: Label = None
        self.fed_volume_label: Label = None

        (
            reactor_volume,
            glucose_concentration,
            pump_m,
            pump_n,
            log_file,
            com_port,
            otr_to_glucose_factor,
            feed_to_target_glucose_entry,
            scale_log_file_path,
        ) = params

        self.feed_controller = PumpingController(
            master=self,
            reactor_volume=reactor_volume,
            glucose_concentration=glucose_concentration,
            pump_m=pump_m,
            pump_n=pump_n,
            log_file=log_file,
            com_port=com_port,
            scale_log_file_path=scale_log_file_path,
            otr_to_glucose_factor=otr_to_glucose_factor,
            feed_to_target_glucose_entry=feed_to_target_glucose_entry,
        )

        self.pump_data: dict = {
            "Timestamp": [],
            "Pump Rate": [],
            "Target Fed Mass": [],
            "Fed Mass": [],
        }

    def select_file(self) -> str:
        """Open a file dialog to select a CSV file."""
        root: Tk = Tk()
        root.withdraw()
        file_path: str = filedialog.askopenfilename(
            title="Select Excel OTR File", filetypes=[("CSV files", "*.csv")]
        )
        root.destroy()
        return file_path

    def copy_file(self) -> None:
        """Create a temporary copy of the original file."""
        if self.file_path is None:
            raise ValueError("File path not set.")
        with open(self.file_path, "r") as src, open(self.temp_path, "w") as dst:
            dst.write(src.read())

    def read_track_data(self) -> dict:
        """Read and parse the [SerializedTrackData] section from the CSV file."""
        self.copy_file()
        with open(self.temp_path, "r") as file:
            lines: list[str] = file.readlines()

        columns: list[str] = [
            "Timestamp",
            "Duration",
            "Fout.PV [sL/h]",
            "XO2out [%]",
            "XCO2out [%]",
            "RQ.PV",
            "OTR.PV [mMol/h]",
            "CTR.PV [mMol/h]",
        ]
        data: dict = {col: [] for col in columns}

        for line in lines:
            if line.startswith("TrackData1;"):
                values = line.strip().split(";")[1:]
                if len(values) == len(columns):
                    for i, col in enumerate(columns):
                        data[col].append(values[i])

        # Convert Timestamp to datetime objects
        data["Timestamp"] = [
            datetime.strptime(ts, "%m/%d/%Y %H:%M:%S")
            for ts in data["Timestamp"]
        ]

        # Convert other columns to float
        for col in columns[1:]:
            data[col] = [round(float(val), 3) for val in data[col]]

        return data

    def setup_gui(self) -> None:
        """Initialize the Tkinter window with Treeview widgets, Start Feed button, and pump rate controls."""
        self.root = Tk()
        self.root.title("Bioreactor Data Plotter")
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Frame for data display
        data_frame = Frame(self.root)
        data_frame.pack(side=TOP, fill=BOTH, expand=1)

        # Treeview for track data
        track_columns = [
            "Timestamp",
            "Duration",
            "Fout.PV [sL/h]",
            "XO2out [%]",
            "XCO2out [%]",
            "RQ.PV",
            "OTR.PV [mMol/h]",
            "CTR.PV [mMol/h]",
        ]
        self.track_tree = Treeview(
            data_frame, columns=track_columns, show="headings"
        )
        for col in track_columns:
            self.track_tree.heading(col, text=col)
        self.track_tree.pack(side=TOP, fill=BOTH, expand=1)

        # Treeview for pump data
        pump_columns = [
            "Timestamp",
            "Pump Rate [ml/h]",
            "Target Fed Mass [g]",
            "Fed Mass [g]",
        ]
        self.pump_tree = Treeview(
            data_frame, columns=pump_columns, show="headings"
        )
        for col in pump_columns:
            self.pump_tree.heading(col, text=col)
        self.pump_tree.pack(side=TOP, fill=BOTH, expand=1)

        # Control frame for button and labels
        control_frame = Frame(self.root)
        control_frame.pack(side=BOTTOM, pady=5)

        self.feed_button = Button(
            control_frame, text="Start Feed", command=self.on_start_feed
        )
        self.feed_button.pack(side=LEFT, padx=5)

        self.pump_rate_label = Label(control_frame, text="Pump Rate: 0.00 mL/h")
        self.pump_rate_label.pack(side=LEFT, padx=5)
        self.fed_volume_label = Label(
            control_frame, text="Total Fed Volume: 0.00 mL"
        )
        self.fed_volume_label.pack(side=LEFT, padx=5)

        # New frame for pump rate controls (next line)
        pump_control_frame = Frame(self.root)
        pump_control_frame.pack(side=BOTTOM, pady=5)

        self.pump_percent_entry = Entry(pump_control_frame, width=10)
        self.pump_percent_entry.pack(side=LEFT, padx=5)
        self.pump_percent_entry.insert(0, "0.00")  # Default value
        Label(pump_control_frame, text="%").pack(side=LEFT, padx=2)
        set_pump_percent_button = Button(
            pump_control_frame,
            text="Set Pump Percent",
            command=self.set_pump_percent,
        )
        set_pump_percent_button.pack(side=LEFT, padx=5)

        self.pump_rate_entry = Entry(pump_control_frame, width=10)
        self.pump_rate_entry.pack(side=LEFT, padx=5)
        self.pump_rate_entry.insert(0, "0.00")  # Default value
        Label(pump_control_frame, text="ml/h").pack(side=LEFT, padx=2)
        set_pump_rate_button = Button(
            pump_control_frame, text="Set Pump Rate", command=self.set_pump_rate
        )
        set_pump_percent_button.pack(side=LEFT, padx=5)

        stop_button = Button(
            pump_control_frame,
            text="Stop Pump",
            command=self.feed_controller.pump_control.stop_pump,
        )
        stop_button.pack(side=LEFT, padx=5)

        # Checkbox to disable glucose factor adjustment
        self.disable_glucose_adjust_var = BooleanVar(value=False)
        self.glucose_adjust_checkbox = Checkbutton(
            pump_control_frame,
            text="Disable glucose factor adjustment",
            variable=self.disable_glucose_adjust_var,
        )
        self.glucose_adjust_checkbox.pack(side=LEFT, padx=5)
        # Pass the variable to the controller
        self.feed_controller.disable_glucose_adjust_var = (
            self.disable_glucose_adjust_var
        )
        # Glucose factor control: display and allow user edits
        Label(pump_control_frame, text="Glucose factor:").pack(
            side=LEFT, padx=5
        )
        self.glucose_factor_entry = Entry(pump_control_frame, width=10)
        self.glucose_factor_entry.pack(side=LEFT, padx=2)
        self.glucose_factor_entry.insert(
            0, f"{self.feed_controller.otr_to_glucose_factor:.4f}"
        )

        # When user presses Enter or leaves the field, update controller value
        self.glucose_factor_entry.bind(
            "<Return>", lambda e: self.set_otr_to_glucose_factor()
        )
        self.glucose_factor_entry.bind(
            "<FocusOut>", lambda e: self.set_otr_to_glucose_factor()
        )

    def on_closing(self) -> None:
        """Handle the window close event."""
        print("Window closing, cleaning up...")
        self.cleanup()
        sys.exit(0)

    def on_start_feed(self) -> None:
        """Handle Start Feed button click."""
        feed_time = self.feed_controller.init_feed()
        self.feed_button.config(
            state=DISABLED,
            text=f"Initial 10 g/L feed started for {feed_time:.2f} seconds",
        )
        self.root.after(int(feed_time * 1000), self.update_data)
        sleep(0.2)
        if self.pump_rate_label and self.fed_volume_label:
            self.pump_rate_label.config(
                text=f"Pump Rate: {self.feed_controller.current_pump_rate_percent:.2f} % ({self.feed_controller.flow_rate:.2f} mL/h)"
            )
            self.fed_volume_label.config(
                text=f"Total Fed Volume: {self.feed_controller.fed_volume:.2f} mL"
            )
            # Keep glucose factor entry synchronized with controller value
            val = self.feed_controller.otr_to_glucose_factor
            self.glucose_factor_entry.delete(0, "end")
            self.glucose_factor_entry.insert(0, f"{val:.4f}")

    def set_pump_percent(self) -> None:
        """Set the pump rate based on the value entered in the pump rate entry."""
        try:
            new_percent = float(self.pump_percent_entry.get())
            percent = max(0, min(100, new_percent))  # Clamp between 0 and 100%

            rate = (
                new_percent * self.feed_controller.pump_m
                + self.feed_controller.pump_n
            )

            self.feed_controller.set_pump_percentage_staggered(percent)
            self.feed_controller.current_pump_rate_percent = percent
            self.feed_controller.flow_rate = rate
            self.pump_rate_label.config(
                text=f"Pump Rate: {percent:.2f} % ({rate:.2f} mL/h)"
            )
        except ValueError as e:
            print(f"Invalid pump rate: {e}")
            self.pump_percent_entry.delete(0, "end")
            self.pump_percent_entry.insert(0, "0.00")

    def set_pump_rate(self) -> None:
        """Set the pump rate based on the value entered in the pump rate entry."""
        try:
            new_rate = float(self.pump_rate_entry.get())
            rate = max(0, new_rate)  # Clamp between 0 and max flow rate

            self.feed_controller.set_pump_rate(rate)
            self.feed_controller.current_pump_rate_percent = 0

            self.feed_controller.flow_rate = rate
            self.pump_rate_label.config(
                text=f"Pump Rate: - % ({rate:.2f} mL/h)"
            )
        except ValueError as e:
            print(f"Invalid pump rate: {e}")
            self.pump_percent_entry.delete(0, "end")
            self.pump_percent_entry.insert(0, "0.00")

    def set_otr_to_glucose_factor(self, event=None) -> None:
        """Read user input from the glucose factor entry and update the feed controller."""
        try:
            new_val = float(self.glucose_factor_entry.get())
            # enforce sensible bounds (0..1)
            new_val = max(0.0, min(1.0, new_val))
            self.feed_controller.otr_to_glucose_factor = new_val
            # reflect possibly-clamped value back to the entry (format)
            self.glucose_factor_entry.delete(0, "end")
            self.glucose_factor_entry.insert(0, f"{new_val:.4f}")
            print(f"Updated otr_to_glucose_factor to {new_val:.4f}")
        except ValueError:
            # restore previous valid value
            val = getattr(self.feed_controller, "otr_to_glucose_factor", 0.1666)
            self.glucose_factor_entry.delete(0, "end")
            self.glucose_factor_entry.insert(0, f"{val:.4f}")

    def update_data(self) -> None:
        """Update the Treeview widgets with the latest data and check pump status."""
        data: dict = self.read_track_data()
        self.feed_controller.update_otr_integral_increment(data)
        if self.pump_rate_label and self.fed_volume_label:
            self.pump_rate_label.config(
                text=f"Pump Rate: {self.feed_controller.current_pump_rate_percent:.2f} % ({self.feed_controller.flow_rate:.2f} mL/h)"
            )
            self.fed_volume_label.config(
                text=f"Total Fed Volume: {self.feed_controller.fed_volume:.2f} mL"
            )
            # Keep glucose factor entry synchronized with controller value
            val = self.feed_controller.otr_to_glucose_factor
            self.glucose_factor_entry.delete(0, "end")
            self.glucose_factor_entry.insert(0, f"{val:.4f}")

        # Update track_tree with last 100 rows
        self.track_tree.delete(*self.track_tree.get_children())
        track_columns = [
            "Timestamp",
            "Duration",
            "Fout.PV [sL/h]",
            "XO2out [%]",
            "XCO2out [%]",
            "RQ.PV",
            "OTR.PV [mMol/h]",
            "CTR.PV [mMol/h]",
        ]
        num_rows = len(data["Timestamp"])
        start = max(0, num_rows - 100)
        for i in range(start, num_rows):
            row = [str(data[col][i]) for col in track_columns]
            self.track_tree.insert("", "end", values=row)
        self.track_tree.yview_moveto(1)  # Scroll to bottom

        # Update pump_tree with last 100 rows
        self.pump_tree.delete(*self.pump_tree.get_children())
        pump_columns = ["Timestamp", "Pump Rate", "Target Fed Mass", "Fed Mass"]
        num_pump_rows = len(self.pump_data["Timestamp"])
        pump_start = max(0, num_pump_rows - 100)
        for i in range(pump_start, num_pump_rows):
            row = [str(self.pump_data[col][i]) for col in pump_columns]
            self.pump_tree.insert("", "end", values=row)
        self.pump_tree.yview_moveto(1)  # Scroll to bottom

    def run(self) -> None:
        """Run the plotter: select file, setup GUI, and start periodic updates."""
        self.file_path = self.select_file()
        if not self.file_path:
            print("No file selected. Exiting.")
            return
        self.setup_gui()
        self.copy_file()

        if (
            self.root is None
            or self.track_tree is None
            or self.pump_tree is None
        ):
            raise ValueError("GUI setup failed.")

        # Start periodic updates
        def periodic_update():
            try:
                self.update_data()
            except Exception as e:
                print(f"Error in update: {e}")
            self.root.after(UPDATE_INTERVAL_SECONDS * 1000, periodic_update)

        print("Started Gui")
        periodic_update()
        self.root.mainloop()

    def cleanup(self) -> None:
        """Clean up temporary file and close Tkinter window."""
        try:
            if os.path.exists(self.temp_path):
                os.remove(self.temp_path)
        except Exception as e:
            print(f"Error cleaning up temporary file: {e}")
        if self.feed_controller is not None:
            self.feed_controller.pump_control.stop_pump()
        if self.root is not None:
            self.root.quit()
            self.root.destroy()


if __name__ == "__main__":

    dialog = PumpParameterDialog()
    parameters = dialog.get_pump_parameters()
    if parameters is None:
        print("No pump parameters provided. Exiting.")
        sys.exit(1)

    plotter: BioreactorPlotter = BioreactorPlotter(parameters)
    try:
        plotter.run()
    except Exception as e:
        plotter.cleanup()
