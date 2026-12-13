#!/usr/bin/env python3
"""Timed control of 360-degree servos over sysfs PWM.
servo.py prepare | status | turn NAME sol|sag [SECONDS] [SPEED_US] | go NAME DEG | zero NAME | where | off [NAME]"""
import glob, json, os, signal, sys, threading, time

# name: (PWM controller address, channel)
SERVOS = {
    "taban":   ("23000000.pwm", 0),  # S1 GPIO5  pin 29
    "omuz":    ("23000000.pwm", 1),  # S2 GPIO14 pin 8
    "dirsek":  ("23010000.pwm", 0),  # S3 GPIO6  pin 31
    "bilek":   ("23010000.pwm", 1),  # S4 GPIO13 pin 33
    "tutucu":  ("23100000.pwm", 0),  # S5 GPIO12 pin 32
}
PERIOD = 20_000_000          # ns, 50 Hz

def chip(addr):
    for c in glob.glob("/sys/class/pwm/pwmchip*"):
        if os.path.basename(os.path.realpath(c + "/device")) == addr:
            return c
    sys.exit(f"PWM controller {addr} not found")

def write(path, value):
    with open(path, "w") as f:
        f.write(str(value))

def read(path):
    with open(path) as f:
        return int(f.read())

def channel(name):
    addr, ch = SERVOS[name]
    base = chip(addr)
    path = f"{base}/pwm{ch}"
    if not os.path.isdir(path):
        write(base + "/export", ch)
    for _ in range(50):      # wait for udev to grant group access
        if os.access(path + "/enable", os.W_OK):
            return path
        time.sleep(0.1)
    sys.exit(f"no write access to {path}")

def prepare():
    paths = [channel(n) for n in SERVOS]
    for p in paths:          # both channels of a chip share the period
        if read(p + "/period") != PERIOD:
            write(p + "/period", PERIOD)

NEUTRAL = 1500               # us, "stop" for a continuous servo
MAX_SPEED, MAX_SECONDS = 150, 2.0
# measured seconds per degree at the default speed (rough estimate by eye)
SEC_PER_DEG = {"taban": 1.7 / 90}   # measured turning "sol"; "sag" assumed equal

STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "positions.json")
LIMIT = 30                   # degrees each side of the zero (y axis); "sag" is +, "sol" is -

def load():
    try:
        with open(STATE) as f:
            return json.load(f)  # name: net seconds at default speed since zero
    except FileNotFoundError:
        return {}

def save(state):
    with open(STATE + ".tmp", "w") as f:
        json.dump(state, f)
    os.replace(STATE + ".tmp", STATE)

def angle(name):
    """Estimated angle, or None if never zeroed or not calibrated."""
    state = load()
    if name not in SEC_PER_DEG or state.get(name) is None:
        return None
    return state[name] / SEC_PER_DEG[name]

def zero(name):
    state = load()
    state[name] = 0.0
    save(state)

def go(name, target):
    """Move to an absolute angle estimated from run time."""
    now = angle(name)
    if now is None:
        sys.exit(f"{name}: needs calibration and 'zero {name}' first")
    if not -LIMIT <= target <= LIMIT:
        sys.exit(f"target must be within -{LIMIT}..+{LIMIT} degrees")
    delta = target - now
    seconds = abs(delta) * SEC_PER_DEG[name]
    if seconds >= 0.02:
        if seconds > MAX_SECONDS:
            sys.exit(f"{name} is {now:.0f} degrees away, bring it closer with turn")
        turn(name, "sag" if delta > 0 else "sol", seconds)

def turn(name, direction, seconds=0.2, speed=80):
    """Short speed pulse, then signal off. The servos are 360-degree: no angle control."""
    if direction not in ("sol", "sag") or not 0 < seconds <= MAX_SECONDS or not 0 < speed <= MAX_SPEED:
        sys.exit(f"direction sol|sag, seconds <= {MAX_SECONDS}, speed <= {MAX_SPEED}")
    if threading.current_thread() is threading.main_thread():  # the tracker calls from a thread
        signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
        signal.signal(signal.SIGHUP, lambda *a: sys.exit(1))
    prepare()
    p = channel(name)
    us = NEUTRAL + (speed if direction == "sol" else -speed)
    start = None
    try:
        write(p + "/duty_cycle", us * 1000)
        write(p + "/enable", 1)
        start = time.monotonic()
        time.sleep(seconds)
    finally:
        write(p + "/enable", 0)
        state = load()
        if start is not None and state.get(name) is not None:
            if speed == 80:      # the only calibrated speed
                state[name] += (1 if direction == "sag" else -1) * (time.monotonic() - start)
            else:                # unknown rate: the estimate is lost until zeroed again
                state[name] = None
            save(state)

def off(names):
    for n in names:
        p = channel(n)
        if read(p + "/period"):
            write(p + "/enable", 0)

def status():
    for n in SERVOS:
        p = channel(n)
        print(f"{n:7} period={read(p+'/period')} duty={read(p+'/duty_cycle')} enable={read(p+'/enable')}")

def where():
    state = load()
    for n in SERVOS:
        d = angle(n)
        if d is not None:
            print(f"{n:7} {d:+.1f} deg")
        elif state.get(n) is not None:
            print(f"{n:7} {state[n]:+.2f} s from zero (not calibrated)")
        else:
            print(f"{n:7} unknown")

if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["prepare"]:
        prepare(); status()
    elif a == ["status"]:
        status()
    elif 3 <= len(a) <= 5 and a[0] == "turn" and a[1] in SERVOS:
        turn(a[1], a[2], *[f(v) for f, v in zip((float, int), a[3:])]); status()
    elif len(a) == 3 and a[0] == "go" and a[1] in SERVOS:
        go(a[1], float(a[2])); where()
    elif len(a) == 2 and a[0] == "zero" and a[1] in SERVOS:
        zero(a[1]); where()
    elif a == ["where"]:
        where()
    elif a and a[0] == "off" and all(n in SERVOS for n in a[1:]):
        off(a[1:] or list(SERVOS)); status()
    else:
        sys.exit(__doc__)
