from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

def toggle_device(devices):
    for dev in devices:
        brightness = dev / "brightness"

        with open(brightness, "r+") as f:
            cur = int(f.read().strip())
            f.seek(0)
            f.write("0" if cur else "1")
            f.truncate()

        print("[End] toggle")

def caplock_device():
    leds = Path("/sys/class/leds")

    devices = []
    for led in leds.glob("*capslock*"):
        _device = (led / "device").resolve()
        if "/devices/virtual/" in str(_device):
            devices.append(led)

    if not devices:
        return 1

    with ThreadPoolExecutor(max_workers=len(devices)) as executor:
        executor.submit(toggle_device, devices)

    return 0

def test01():
    arr = [1,2,3,4,5,6,7,8,9,10]
    print([v % 2 == 0 for v in arr])

    a = 1
    if a: print("cond")

test01()
caplock_device()