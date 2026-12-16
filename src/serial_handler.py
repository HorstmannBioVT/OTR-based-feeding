import threading  # For thread synchronization with stop_event
import serial  # For serial port communication
import serial.tools.list_ports  # For enumerating available serial ports
import re  # For regular expression parsing of COM port names
from tkinter import messagebox  # For displaying error messages to the user


class SerialHandler:
    """
    A class that handles serial communication with devices like pumps.

    This class provides functionality for:
    - Connecting and disconnecting from serial ports
    - Writing commands to and reading responses from connected devices
    - Listing available COM ports
    - Converting pump flow percentage to appropriate command bytes

    The class contains predefined command constants for controlling pumps
    via serial interface using the Azura pump protocol.
    """

    # Constants for pump commands - these are the byte sequences sent to control the pump
    EMPTY = b"\n"  # Empty command - sometimes used to clear buffers
    START_PUMP = b"r\n"  # Command to start pump operation
    FORWARD_PUMP = b"b\n"  # Command to set pump direction to forward
    BACKWARD_DIRECTION_PUMP = (
        b"f\n"  # Command to set pump direction to backward (reverse)
    )
    STOP_PUMP = b"s\n"  # Command to stop pump operation
    READ_FLOW = b"v\n"  # Command to read current flow rate from the pump

    @staticmethod
    def SET_FLOW(flow_percent: float):
        """
        Converts a flow percentage to the corresponding pump command.

        Args:
            flow_percent: Percentage of maximum flow rate (0-100%)

        Returns:
            bytes: Command string encoded as bytes to set the specified flow rate

        Note:
            - Clamps input between 0 and 100%
            - Converts percentage to mA value (0-255mA range)
            - Returns stop command if flow is effectivsely zero
            - Adds newline character to complete the command
        """
        # Ensure flow percentage is within valid range (0-100%)
        flow_percent = max(0, min(100, flow_percent))

        # Convert percentage to mA (device expects 40-200mA range)
        flow_mA = int(160 * flow_percent / 100) + 40

        print(f"Setting flow to {flow_mA} mA ({flow_percent}%)")
        # If flow is effectively zero, send stop command instead
        if flow_mA < 40:
            return b"s\n"

        # Encode the flow value as a string, convert to bytes, and add newline
        return str.encode(f"{flow_mA}\n")

    def __init__(self, stop_event: threading.Event = threading.Event()):
        """
        Initialize a new SerialHandler.

        Args:
            stop_event: Threading event used to provide small delays between operations
                       (defaults to a new Event if not provided)

        Note:
            The stop_event is used to create small pauses between serial operations
            to ensure the device has time to process commands.
        """
        self.serial = None  # Serial port object (None when not connected)
        self.stop_event = stop_event  # Event for thread synchronization

    def connect(self, port: str, baudrate=9600, timeout=0.05, silent=False):
        """
        Connect to a serial port with the specified parameters.

        Args:
            port: COM port name to connect to (e.g., "COM3")
            baudrate: Communication speed in baud (default: 9600)
            timeout: Read timeout in seconds (default: 0.05)
            silent: If True, suppresses error message boxes (default: False)

        Returns:
            bool: True if connection successful, False otherwise

        Note:
            - Attempts to create a serial connection with specified parameters
            - Sends an empty command after connecting to initialize communication
            - Shows an error dialog if connection fails (unless silent=True)
        """
        try:
            # Initialize serial port with specified parameters
            self.serial = serial.Serial(
                port=port,
                baudrate=baudrate,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                bytesize=serial.EIGHTBITS,
                timeout=timeout,
            )

            # Check if serial port was successfully opened
            if not self.serial or not self.serial.is_open:
                raise serial.SerialException("Failed to open serial port")

            # Send empty command and wait briefly to initialize communication
            self.serial.write(self.EMPTY)
            self.stop_event.wait(0.05)  # Small delay to allow device to process
            return True  # Connection successful

        except serial.SerialException as e:
            # Handle connection errors
            if not silent:
                # Show error message box (unless in silent mode)
                messagebox.showerror(
                    "Error", f"Could not connect to device: {str(e)}"
                )
            return False  # Connection failed

    def disconnect(self):
        """
        Disconnect from the serial port if connected.

        Note:
            Safely closes the serial connection if one exists and is open.
            Does nothing if already disconnected.
        """
        if self.serial and self.serial.is_open:
            self.serial.close()  # Close the serial port

    def write(self, command):
        """
        Write a command to the serial port and return the immediate response.

        Args:
            command: Bytes to write to the serial port

        Returns:
            str: The response from the device (decoded from bytes)

        Note:
            - Checks if connection is open before writing
            - Adds a small delay after writing to allow device to process
            - Decodes response with UTF-8 and strips whitespace
            - Handles decode errors by ignoring problematic characters
        """
        if self.serial and self.serial.is_open and self.stop_event:
            # Send command to the device
            self.serial.write(command)
            # Wait briefly to allow device to process and respond
            self.stop_event.wait(0.05)
            # Read response, decode from bytes to string, and strip whitespace
            return (
                self.serial.readline().decode("utf-8", errors="ignore").strip()
            )

    def read(self):
        """
        Read a line from the serial port.

        Returns:
            str: A line read from the serial port, decoded as UTF-8 with whitespace stripped
                 Returns None if not connected

        Note:
            This method reads until a newline character or timeout.
        """
        if self.serial and self.serial.is_open:
            return self.serial.readline().decode("utf-8").strip()

    def read_all(self):
        """
        Read all available data from the serial port.

        Returns:
            str: All available data from the serial port buffer, decoded as UTF-8
                 Returns None if not connected

        Note:
            Useful for clearing the buffer or reading multiple responses at once.
        """
        if self.serial and self.serial.is_open:
            return self.serial.read_all().decode("utf-8").strip()

    @staticmethod
    def get_com_ports():
        """
        Get a list of available COM ports on the system.

        Returns:
            list[str]: List of available COM port names, with "No Comport" as first option
                       Ports that are in use are marked with "(In use)"

        Note:
            Attempts to open each port briefly to check if it's available.
            Sorts ports numerically (COM1, COM2, COM10 instead of COM1, COM10, COM2).
        """
        ports = serial.tools.list_ports.comports()  # Get all system COM ports
        open_comports = []  # List to store available ports

        # Check each port to see if it's available or in use
        for port in ports:
            port_name = port.name
            try:
                # Try to open the port briefly
                s = serial.Serial(port_name, 9600, timeout=0.2)
                s.close()  # Close immediately after test
                open_comports.append(port_name)  # Port is available
            except (OSError, serial.SerialException):
                # Port is in use by another application
                open_comports.append(port_name + " (In use)")

        # Return the list with "No Comport" as first option and ports sorted numerically
        return ["No Comport"] + SerialHandler.sort_com_ports(open_comports)

    @staticmethod
    def sort_com_ports(ports):
        """
        Sort COM ports numerically instead of lexicographically.

        Args:
            ports: List of port names to sort

        Returns:
            list[str]: Sorted list of port names

        Note:
            This ensures COM10 appears after COM2 instead of before it,
            by extracting and sorting based on the numeric part of the name.
        """
        # Extract the numeric part and sort by it
        return sorted(ports, key=lambda x: int(re.search(r"\d+", x).group()))

    def is_connected(self):
        """
        Check if the serial port is currently connected.

        Returns:
            bool: True if connected and port is open, False otherwise
        """
        return self.serial is not None and self.serial.is_open
