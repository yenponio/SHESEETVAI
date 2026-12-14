"""Bench motor/sensor check for the SHESEETVAI Uno. Run via MOTOR_TEST.cmd.

Sends MOTOR_TEST (both motors turn a short distance in the OPEN direction and
return) and SENSORS. The gate bridge must be closed: only one program can use
the COM port.
"""
import sys
import time

import serial


def read_for(port, seconds):
    data = bytearray()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        data += port.read(128)
    return data.decode("ascii", "replace").strip()


def main():
    port_name = sys.argv[1] if len(sys.argv) > 1 else "COM5"
    try:
        port = serial.Serial(port_name, 9600, timeout=0.1, write_timeout=1)
    except serial.SerialException as error:
        print(f"Cannot open {port_name}: {error}")
        print("Close the gate bridge window and Arduino Serial Monitor, then try again.")
        return 1
    with port:
        print(f"Connected to {port_name}. Waiting for the Uno to start...")
        boot = read_for(port, 3)
        print(" ", boot or "(no response - is the SHESEETVAI firmware uploaded?)")
        while True:
            answer = input("\nPress Enter to run MOTOR_TEST, S for sensors, Q to quit: ").strip().upper()
            if answer == "Q":
                return 0
            command = "SENSORS" if answer == "S" else "MOTOR_TEST"
            if command == "MOTOR_TEST":
                print("WATCH THE MOTORS NOW...")
            port.write((command + "\n").encode("ascii"))
            print(" ", read_for(port, 6 if command == "MOTOR_TEST" else 1).replace("\n", "\n  "))


if __name__ == "__main__":
    sys.exit(main())
