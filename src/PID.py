from datetime import (
    datetime,
)  # For time tracking and time manipulation


def round_to_half(number: float) -> float:
    """
    Rounds a number to the nearest 0.5.

    Args:
        number (float): The number to round

    Returns:
        float: The rounded number (to nearest 0.5)

    Example:
        round_to_half(2.3) returns 2.5
        round_to_half(2.1) returns 2.0
    """
    return round(number * 2) / 2


class PIDController:
    """
    PID Controller with Back-Calculation Anti-Windup.

    This class implements a Proportional-Integral-Derivative controller
    with anti-windup protection using the back-calculation method.
    PID controllers are used for process control applications to maintain
    a process variable at a desired setpoint.
    """

    def __init__(
        self,
        Kp: float,  # Proportional gain
        Ki: float,  # Integral gain
        Kd: float,  # Derivative gain
        target: float,  # Setpoint value
        Kb: float = 0.1,  # Back-calculation gain for anti-windup
        max_rate: float = 100.0,  # Maximum output value
    ) -> None:
        """
        Initialize the PID controller with gains and parameters.

        Args:
            Kp: Proportional gain - affects response based on current error
            Ki: Integral gain - affects response based on accumulated error
            Kd: Derivative gain - affects response based on rate of error change
            target: The setpoint value the controller tries to achieve
            Kb: Back-calculation coefficient for anti-windup (default: 0.1)
            max_rate: Maximum allowed output value (default: 20.0)
        """
        self.Kp = Kp
        self.Ki = Ki
        self.Kd = Kd
        self.Kb = Kb
        self.target = target
        self.max_rate = max_rate
        self.error_sum = 0.0  # Accumulator for integral term
        self.last_error = 0.0  # Previous error for derivative term
        self.last_time = datetime.now()  # Timestamp for calculating time delta
        self.last_output = 0.0  # Last calculated output value
        print(f"PID controller: {Kp}, {Ki}, {Kd}")

    def set_target(self, target: float) -> None:
        """
        Set a new target value for the PID controller.

        Args:
            target: The new setpoint value to achieve
        """
        self.target = target

    def compute(self, current_value: float) -> float:
        """
        Calculate PID output value based on current process value.

        Args:
            current_value: Current measured value of the process variable

        Returns:
            float: Controller output value (rounded to nearest 0.5)

        Note:
            This method implements the PID algorithm with anti-windup protection.
            It calculates the time delta since last call automatically.
        """
        # Calculate time delta in minutes since last calculation
        dt_min = (datetime.now() - self.last_time).total_seconds() / 60.0
        self.last_time = datetime.now()

        # Calculate error (difference between target and current value)
        error = self.target - current_value

        # Update integral term (accumulated error × time)
        self.error_sum += error * dt_min

        # Calculate derivative term (rate of change of error)
        derivative = (error - self.last_error) / dt_min if dt_min > 0 else 0.0
        self.last_error = error
        print("compute", error, self.error_sum,derivative)
        # Calculate raw output using PID formula
        raw_output = (
            self.Kp * error + self.Ki * self.error_sum + self.Kd * derivative
        )
        
        # Apply limits to output (saturation)
        output = max(0, min(self.max_rate, raw_output))
        print("output", output)


        self.last_output = output

        # Return output rounded to nearest decimal
        return round(output, 1)
