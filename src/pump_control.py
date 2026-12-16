# Import the serial module for serial port communication with the pump
from datetime import datetime
from time import sleep
import serial

# Import custom SerialHandler class to manage serial communications
from src.serial_handler import SerialHandler


class AzuraPumpController:
    """
    Controller class for Azura pumps connected via serial interface.

    This class provides methods to:
    - Connect to the pump via a COM port
    - Send commands to control pump operation
    - Read status information from the pump
    - Manage pump flow rates as percentages
    """

    def __init__(self):
        """
        Initialize the Azura Pump Controller.

        Creates a new instance with an uninitialized SerialHandler.
        The controller starts with pump status set to not running.
        """
        self.serial_handler = (
            SerialHandler()
        )  # Create serial handler for pump communication
        self.running = False  # Track whether the pump is currently running

    def connect_to_com(self, com_port: str, silent=False):
        """
        Connect to the specified COM port for pump control.

        Args:
            com_port: The COM port string to connect to the pump (e.g., "COM3")
            silent: If True, suppresses connection messages

        Note:
            Only attempts to connect if not already connected
            Prints success/failure messages unless silent=True
        """
        if not self.serial_handler.is_connected():
            # Attempt to connect using the serial handler
            if self.serial_handler.connect(port=com_port, silent=silent):
                print(f"Successfully connected to {com_port}")
            else:
                print(f"Failed to connect to {com_port}")

    def set_pump_percentage(self, percentage: float):
        """
        Set the pump rate as a percentage of its maximum capacity.

        Args:
            percentage: A float between 0 and 100 representing the pump rate percentage

        Note:
            Before setting the flow rate, this method:
            1. Sets the pump direction to forward
            2. Sends the start command to ensure the pump is ready
            3. Then sets the desired flow rate
        """
        if not self.serial_handler.is_connected():
            print("Pump is not connected. Please connect first.")
            return
        # Start the pump
        self.serial_handler.write(SerialHandler.START_PUMP)
        # Configure pump for forward operation
        self.serial_handler.write(SerialHandler.FORWARD_PUMP)
        # Set the flow rate as a percentage
        self.serial_handler.write(SerialHandler.SET_FLOW(percentage))

    def read_pump_status(self):
        """
        Read the current status from the pump.

        Returns:
            str: The pump's response, or "-" if communication fails

        Note:
            First clears the input buffer to ensure fresh data
            Returns "-" as default value on communication errors
        """
        self.serial_handler.read_all()  # Clear any pending data in the buffer
        return_value = "-"  # Default return value if communication fails
        try:
            self.serial_handler.write(
                SerialHandler.READ_FLOW
            )  # Send read command
            return_value = self.serial_handler.read()  # Get response from pump
        except serial.SerialTimeoutException as e:
            return "-"  # Return default value if timeout occurs
        return return_value

    def start_pump(self):
        """
        Start the pump operation.

        Note:
            1. Sets pump direction to forward
            2. Sends start command (twice for reliability)
            3. Sets initial flow rate to 0%
            4. Updates running status flag
        """
        if self.serial_handler.is_connected():
            # Send forward direction command
            self.serial_handler.write(SerialHandler.FORWARD_PUMP)
            # Send start command
            self.serial_handler.write(SerialHandler.START_PUMP)
            # Repeat commands for reliability
            self.serial_handler.write(SerialHandler.FORWARD_PUMP)
            self.serial_handler.write(SerialHandler.START_PUMP)
            # Initialize flow rate to 0%
            self.serial_handler.write(SerialHandler.SET_FLOW(0))
            # Update status flag
            self.running = True
            print("Pump started.")
        else:
            print("Pump is not connected. Please connect first.")

    def stop_pump(self):
        """
        Stop the pump operation.

        Note:
            Sends the stop command and updates the running status flag
        """
        if self.serial_handler.is_connected():
            # Send stop command to the pump
            self.serial_handler.write(SerialHandler.STOP_PUMP)
            # Update status flag
            self.running = False
            print(
                f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}: Pump stopped."
            )
        else:
            print("Pump is not connected. Please connect first.")

    def disconnect(self):
        """
        Disconnect from the pump.

        Note:
            Closes the serial connection if one exists
        """
        if self.serial_handler.is_connected():
            # Close the serial connection
            self.serial_handler.disconnect()
            print("Disconnected from pump.")
        else:
            print("No active connection to disconnect from.")

    @staticmethod
    def get_com_ports() -> list:
        """
        Get a list of available COM ports.

        Returns:
            list[str]: A list of available COM port names

        Note:
            Attempts to briefly open each port to check availability
            Marks ports that can't be opened as "(in usage)"
        """
        ports: list[str] = []
        # Iterate through all available COM ports on the system
        for port in serial.tools.list_ports.comports():
            try:
                # Try to open the port with settings compatible with Azura pumps
                ser = serial.Serial(
                    port.device,
                    4800,  # Baud rate for Azura pumps
                    timeout=0.01,  # Short timeout for quick check
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE,
                    bytesize=serial.EIGHTBITS,
                )
                ser.close()  # Close immediately after testing
                ports.append(port.device)  # Add available port to the list
            except serial.SerialException as e:
                # Port is unavailable - likely in use by another application
                ports.append(f"{port.device} (in usage)")
            except Exception as e:
                # Other errors - add the port anyway for informational purposes
                ports.append(port.device)

        return sorted(ports)  # Return sorted list for consistent presentation

    @staticmethod
    def check_for_pump_com_port():
        """
        Automatically detect which COM port has an Azura pump connected.

        Returns:
            str or None: The COM port name where an Azura pump is found, or None if no pump is detected

        Note:
            This method works by:
            1. Getting all available COM ports
            2. Attempting to connect to each port
            3. Sending basic commands and checking for a response
            4. Properly disconnecting after testing

            This is an auto-detection feature to simplify setup.
        """
        ports = (
            AzuraPumpController.get_com_ports()
        )  # Get all available COM ports

        # Try each port to find the pump
        for port in ports:
            # Create a temporary controller for testing
            control = AzuraPumpController()
            # Connect silently to avoid console clutter during detection
            control.connect_to_com(com_port=port, silent=True)
            # Send start command to initialize communication
            control.start_pump()
            control.set_pump_percentage(
                10
            )  # Set a low flow rate to be able to listen to pump rate
            # Check if we get a valid response
            response = control.read_pump_status()
            # Clean up by stopping the pump
            control.stop_pump()
            # Disconnect from the port
            control.disconnect()

            # If we got a response, we found the pump
            if response:
                return port  # Return the successful port

        # If we get here, no pump was found
        return None
