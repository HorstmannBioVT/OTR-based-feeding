from src.pump_control import AzuraPumpController

from tkinter import Tk, Label, Button, StringVar, ttk, messagebox, filedialog
import threading


class PumpParameterDialog:
    """Dialog for collecting pump parameters and log file selection."""

    def __init__(self):
        self.root = Tk()
        self.root.title("Enter Pump Parameters")
        self.com_port_var = StringVar(value="COM3")
        self.result: (
            tuple[float, float, float, float, str, str, float, float, str]
            | None
        ) = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Configure the dialog's UI using the grid geometry manager."""
        # COM Port selection
        Label(self.root, text="COM Port for pump:").grid(
            row=0, column=0, padx=5, pady=5, sticky="w"
        )
        self.com_port_box = ttk.Combobox(
            self.root, textvariable=self.com_port_var
        )
        self.com_port_box.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        self.com_port_box.bind("<Button-1>", self._update_com_ports)
        self._update_com_ports()  # Initialize COM port list

        # Start COM port check in a separate thread
        threading.Thread(target=self._check_com_port, daemon=True).start()

        # Parameter entries
        entries = [
            ("Reactor Volume (L):", "volume_entry", 1),
            ("Glucose Feed Concentration (g/L):", "glucose_entry", 500),
            ("Pump Slope (mL/h):", "m_entry", 16.98),
            ("Pump Offset (mL):", "n_entry", 0),
            (
                "Pump OTR to Glucose Factor:",
                "otr_to_glucose_factor_entry",
                0.1666,
            ),
            (
                "Feed to target glucose at start (g/L):",
                "feed_to_target_glucose_entry",
                10,
            ),
        ]
        for row, (label_text, attr_name, default_value) in enumerate(
            entries, start=1
        ):
            Label(self.root, text=label_text).grid(
                row=row, column=0, padx=5, pady=5, sticky="w"
            )
            entry = ttk.Entry(self.root)
            entry.grid(row=row, column=1, padx=5, pady=5)
            entry.insert(0, str(default_value))  # Set default value
            setattr(self, attr_name, entry)

        # Submit button
        Button(self.root, text="Select Log File", command=self._submit).grid(
            row=len(entries) + 1, column=0, columnspan=2, pady=10
        )

    def _check_com_port(self) -> None:
        """Check for pump COM port and update dropdown."""
        target_com_port = AzuraPumpController.check_for_pump_com_port()
        if target_com_port:
            self.com_port_var.set(target_com_port)
        else:
            messagebox.showerror(
                "Pump Error",
                "No pump COM port found. Please connect the pump and select the COM Port manually.",
            )

    def _update_com_ports(self, event=None) -> None:
        """Update COM port dropdown with available ports."""
        self.com_port_box["values"] = AzuraPumpController.get_com_ports()

    def _select_log_file(self) -> str:
        """Open dialog to select a CSV log file."""
        return filedialog.asksaveasfilename(
            title="Select Log File for the pump rates to be filled",
            filetypes=[("CSV files", "*.csv")],
            defaultextension=".csv",
        )

    def _select_scale_file(self) -> str:
        """Open dialog to select a CSV scale file."""
        return filedialog.askopenfilename(
            title="Select the Scale log File",
            filetypes=[("TSV files", "*.tsv"), ("CSV files", "*.csv")],
            defaultextension=".csv",
        )

    def _submit(self) -> None:
        """Validate inputs and store parameters."""
        log_file = self._select_log_file()
        scale_log_file = self._select_scale_file()
        if not log_file or not scale_log_file:
            messagebox.showerror("Error", "No log file or scale file selected.")
            return

        try:
            volume = float(self.volume_entry.get())
            glucose = float(self.glucose_entry.get())
            m = float(self.m_entry.get())
            n = float(self.n_entry.get())
            otr_to_glucose_factor = float(
                self.otr_to_glucose_factor_entry.get()
            )
            feed_to_target_glucose_entry = float(
                self.feed_to_target_glucose_entry.get()
            )
            if glucose <= 0 or m < 0 or n < 0:
                messagebox.showerror("Error", "All values must be positive.")
                return

            self.result = (
                volume,
                glucose,
                m,
                n,
                log_file,
                self.com_port_var.get(),
                otr_to_glucose_factor,
                feed_to_target_glucose_entry,
                scale_log_file,
            )
            self.root.destroy()
        except ValueError:
            messagebox.showerror("Error", "Please enter valid numbers.")

    def get_pump_parameters(
        self,
    ) -> tuple:
        """Run the dialog and return pump parameters or None if cancelled."""
        self.root.mainloop()
        return self.result
