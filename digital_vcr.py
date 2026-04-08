# vcr_recorder.py
# Python script to record videos using a caputure board
# The trigger to start/end the recording is the image fade-out
# Whenever a frame is fully dark, the script will save the current recording and start a new one
# The state machine logic is the following:
# start -> fade-out -> fade-in   -> fade-out      -> fade-in -> fade-out -> fade-in   -> ...
# IDLE  -> ARMED    -> RECORDING -> SAVE and IDLE -> IDLE    -> ARMED    -> RECORDING -> ...

import subprocess
import sys
import time
import threading
from datetime import datetime

# Video and audio ports
VIDEO_DEV = "/dev/video0"
AUDIO_DEV = "hw:1,0"

# Brightness thresholds to detect black frames
THRESHOLD_BLACK = 0.08
THRESHOLD_VIDEO = 0.15

# LED configurations
LED_BRIGHTNESS = "/sys/class/leds/ACT/brightness"
LED_TRIGGER    = "/sys/class/leds/ACT/trigger"
LED_MODE       = "OFF" # OFF, IDLE, ARMED, RECORDING, SAVED
LED_LOCK       = threading.Lock()

# Parses the YAVG value from FFmpeg signalstats output
def get_brightness(line):
    if "YAVG=" in line:
        try:
            return float(line.split('=')[1].strip())
        except (ValueError, IndexError):
            return None
    return None

# Starts FFmpeg in 'null' mode just to report brightness metadata
def run_monitor():
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "info",
        "-f", "v4l2", "-input_format", "mjpeg", "-video_size", "640x480", "-framerate", "24", "-i", VIDEO_DEV,
        "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YAVG",
        "-f", "null", "-"
    ]
    return subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
    )

# Starts the actual recording process
def run_recorder(filename):
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "info",
        "-f", "v4l2", "-input_format", "mjpeg", "-video_size", "640x480", "-framerate", "24", "-i", VIDEO_DEV,
        "-f", "alsa", "-i", AUDIO_DEV,
        "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YAVG",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
        "-f", "matroska", filename, "-y"
    ]
    return subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
    )

# Disable default LED activity
def led_setup():
    with open(LED_TRIGGER, "w") as f:
        f.write("none")

# Enable LED
def led_on():
    with open(LED_BRIGHTNESS, "w") as f:
        f.write("1")

# Disable LED
def led_off():
    with open(LED_BRIGHTNESS, "w") as f:
        f.write("0")

# Configure the LED according to the mode
def led_controller():
    while True:
        with LED_LOCK:
            mode = LED_MODE

        if mode == "OFF":
            led_off()
            time.sleep(0.5)

        elif mode == "IDLE":
            led_on()
            time.sleep(0.2)
            led_off()
            time.sleep(1.0)   # slow blink

        elif mode == "ARMED":
            led_on()
            time.sleep(0.5)   # solid ON (refresh loop)

        elif mode == "RECORDING":
            led_on()
            time.sleep(0.2)
            led_off()
            time.sleep(0.2)   # fast blink

        elif mode == "SAVED":
            # two quick flashes
            for _ in range(2):
                led_on()
                time.sleep(0.1)
                led_off()
                time.sleep(0.1)
            time.sleep(0.5)

def set_led_mode(mode):
    global LED_MODE
    with LED_LOCK:
        LED_MODE = mode

# Main loop
def main():
    file_idx = 1
    filename = "capture.mkv"

    led_setup()
    threading.Thread(target=led_controller, daemon=True).start()

    while True:
        # PHASE 1: IDLE (Waiting for first Black frame)
        print("[*] STATE: IDLE. Waiting for video to go BLACK...")
        set_led_mode("IDLE")
        monitor = run_monitor()
        try:
            while True:
                line = monitor.stdout.readline()
                b = get_brightness(line)
                if b is not None and b < THRESHOLD_BLACK:
                    print("[!] STATE: ARMED. System is black. Waiting for Fade-In...")
                    set_led_mode("ARMED")
                    break
            monitor.terminate()
            monitor.wait()
        except KeyboardInterrupt:
            monitor.terminate()
            sys.exit()

        # PHASE 2: ARMED (Waiting for Fade-In)
        monitor = run_monitor()
        try:
            while True:
                line = monitor.stdout.readline()
                b = get_brightness(line)
                if b is not None and b > THRESHOLD_VIDEO:
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"capture_{timestamp}.mkv"
                    print(f"===> STATE: RECORDING {filename}")
                    set_led_mode("RECORDING")
                    break
            monitor.terminate()
            monitor.wait()
        except KeyboardInterrupt:
            monitor.terminate()
            sys.exit()

        # PHASE 3: RECORDING (Waiting for Fade-Out)
        recorder = run_recorder(filename)
        try:
            while True:
                line = recorder.stdout.readline()
                b = get_brightness(line)
                if b is not None and b < THRESHOLD_BLACK:
                    print(f"===> STATE: SAVED. Returning to IDLE.")
                    set_led_mode("SAVED")
                    recorder.terminate()
                    recorder.wait()
                    file_idx += 1
                    break
        except KeyboardInterrupt:
            recorder.terminate()
            sys.exit()

        # Small sleep to let the camera device "breath" between switches
        time.sleep(1)

if __name__ == "__main__":
    main()
