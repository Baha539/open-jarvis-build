#!/usr/bin/env bash
set -euo pipefail
cd "$GITHUB_WORKSPACE"

APK="$GITHUB_WORKSPACE/source/app/build/outputs/apk/debug/app-debug.apk"
test -s "$APK"
adb install -r "$APK"

adb shell appops set com.openjarvis SYSTEM_ALERT_WINDOW allow
adb shell settings put secure enabled_accessibility_services com.openjarvis/com.openjarvis.accessibility.JarvisAccessibilityService
adb shell settings put secure accessibility_enabled 1
adb logcat -c
adb shell am force-stop com.openjarvis
adb shell am start -n com.openjarvis/.ui.MainActivity
sleep 3
python3 - <<'PY'
import re
import subprocess
import time
import xml.etree.ElementTree as ET

for attempt in range(4):
    subprocess.run(["adb", "shell", "uiautomator", "dump", "/sdcard/jarvis-dashboard.xml"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["adb", "pull", "/sdcard/jarvis-dashboard.xml", "jarvis-dashboard.xml"], check=True, stdout=subprocess.DEVNULL)
    root = ET.parse("jarvis-dashboard.xml").getroot()
    node = next((n for n in root.iter("node") if n.attrib.get("text") == "Start Jarvis / Termux bridge"), None)
    if node is not None:
        bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
        if not bounds:
            raise SystemExit("Start bridge button has no clickable bounds")
        x1, y1, x2, y2 = map(int, bounds.groups())
        subprocess.run(["adb", "shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2)], check=True)
        break
    subprocess.run(["adb", "shell", "input", "swipe", "540", "1600", "540", "500", "500"], check=True)
    time.sleep(0.5)
else:
    raise SystemExit("Dashboard Start Jarvis / Termux bridge button was not found")
PY
sleep 5

adb shell dumpsys activity services com.openjarvis > "$GITHUB_WORKSPACE/services.txt"
grep -q 'OverlayService' "$GITHUB_WORKSPACE/services.txt"
adb logcat -d -t 3000 > "$GITHUB_WORKSPACE/startup-before-input.txt"
if ! grep -q 'OVERLAY_ATTACHED_INPUT_READY' "$GITHUB_WORKSPACE/startup-before-input.txt"; then
  adb shell dumpsys window windows > "$GITHUB_WORKSPACE/window-dump.txt"
  adb shell appops get com.openjarvis SYSTEM_ALERT_WINDOW > "$GITHUB_WORKSPACE/overlay-appops.txt"
  cat "$GITHUB_WORKSPACE/overlay-appops.txt"
  grep -E 'JarvisOverlay|OverlayService|BadToken|Permission Denial' "$GITHUB_WORKSPACE/startup-before-input.txt" || true
  exit 1
fi

adb shell wm size > "$GITHUB_WORKSPACE/display-size.txt"
adb shell wm density > "$GITHUB_WORKSPACE/display-density.txt"
python3 - <<'PY'
import re
size = open("display-size.txt").read()
density = open("display-density.txt").read()
m = re.search(r"(\d+)x(\d+)", size)
d = re.search(r"(\d+)", density)
if not m or not d:
    raise SystemExit("Cannot determine emulator screen geometry")
width, height = map(int, m.groups())
scale = int(d.group(1)) / 160.0
with open("jarvis-tap-coordinates.txt", "w") as f:
    f.write(f"{width//2} {height-round(56*scale)} {width//2} {height-round(110*scale)}")
PY

read CX PILL_Y CX2 INPUT_Y < "$GITHUB_WORKSPACE/jarvis-tap-coordinates.txt"
# Open the pill, type a harmless test command, hide the keyboard, then submit it.
adb shell input tap "$CX" "$PILL_Y"
sleep 1
adb shell input tap "$CX2" "$INPUT_Y"
adb shell input text 'approval_test'
sleep 1
adb shell input keyevent 4
sleep 1
adb shell input tap "$CX" "$PILL_Y"
sleep 3

adb logcat -d -t 6000 > "$GITHUB_WORKSPACE/startup-logcat.txt"
if ! grep -q 'AGENT_EXECUTE_COMMAND' "$GITHUB_WORKSPACE/startup-logcat.txt"; then
  echo "Overlay command did not reach AgentCore" >&2
  exit 1
fi
if ! grep -q 'COMMAND_SUBMITTED' "$GITHUB_WORKSPACE/startup-logcat.txt"; then
  grep -E 'JarvisOverlay|OverlayService|BadToken|Permission Denial' "$GITHUB_WORKSPACE/startup-logcat.txt" || true
  exit 1
fi
if grep -Eq 'FATAL EXCEPTION|ANR in com.openjarvis' "$GITHUB_WORKSPACE/startup-logcat.txt"; then
  echo "Jarvis crashed or ANR'd during overlay/input test" >&2
  exit 1
fi
adb shell pidof com.openjarvis
echo ANDROID_OVERLAY_AND_COMMAND_SUBMISSION_TEST_PASSED
