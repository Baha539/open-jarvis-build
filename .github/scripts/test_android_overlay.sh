#!/usr/bin/env bash
set -euo pipefail
cd "$GITHUB_WORKSPACE"

APK="$GITHUB_WORKSPACE/source/app/build/outputs/apk/debug/app-debug.apk"
test -s "$APK"
adb install -r "$APK"

adb shell appops set com.openjarvis SYSTEM_ALERT_WINDOW allow
adb shell settings put secure enabled_accessibility_services com.openjarvis/com.openjarvis.accessibility.JarvisAccessibilityService
adb shell settings put secure accessibility_enabled 1
adb shell am force-stop com.openjarvis
adb shell am start -n com.openjarvis/.ui.MainActivity
sleep 3
adb shell am start-foreground-service -n com.openjarvis/.ui.OverlayService
sleep 8

adb shell dumpsys activity services com.openjarvis > "$GITHUB_WORKSPACE/services.txt"
grep -q 'OverlayService' "$GITHUB_WORKSPACE/services.txt"

adb shell uiautomator dump /sdcard/jarvis-ui.xml >/dev/null
adb pull /sdcard/jarvis-ui.xml "$GITHUB_WORKSPACE/jarvis-ui.xml" >/dev/null
python3 - <<'PY'
import re
import xml.etree.ElementTree as ET

root = ET.parse("jarvis-ui.xml").getroot()
node = next((n for n in root.iter("node") if n.attrib.get("text") == "JARVIS"), None)
if node is None:
    raise SystemExit("Floating Jarvis pill is not present in the Android UI hierarchy")
bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
if not bounds:
    raise SystemExit("Jarvis pill has no clickable screen bounds")
x1, y1, x2, y2 = map(int, bounds.groups())
with open("jarvis-pill-center.txt", "w") as f:
    f.write(f"{(x1+x2)//2} {(y1+y2)//2}")
PY

read X Y < "$GITHUB_WORKSPACE/jarvis-pill-center.txt"
adb shell input tap "$X" "$Y"
sleep 2
adb shell uiautomator dump /sdcard/jarvis-expanded.xml >/dev/null
adb pull /sdcard/jarvis-expanded.xml "$GITHUB_WORKSPACE/jarvis-expanded.xml" >/dev/null
grep -Eq 'command|EditText' "$GITHUB_WORKSPACE/jarvis-expanded.xml"
grep -q 'Run command' "$GITHUB_WORKSPACE/jarvis-expanded.xml"

adb shell input text 'approval_test'
sleep 1
adb shell uiautomator dump /sdcard/jarvis-input.xml >/dev/null
adb pull /sdcard/jarvis-input.xml "$GITHUB_WORKSPACE/jarvis-input.xml" >/dev/null
grep -q 'approval_test' "$GITHUB_WORKSPACE/jarvis-input.xml"

python3 - <<'PY'
import re
import xml.etree.ElementTree as ET
root = ET.parse("jarvis-expanded.xml").getroot()
node = next((n for n in root.iter("node") if n.attrib.get("text") == "Run command"), None)
if node is None:
    raise SystemExit("Run command button is missing")
bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
if not bounds:
    raise SystemExit("Run command button has no clickable bounds")
x1, y1, x2, y2 = map(int, bounds.groups())
with open("jarvis-send-center.txt", "w") as f:
    f.write(f"{(x1+x2)//2} {(y1+y2)//2}")
PY
read SX SY < "$GITHUB_WORKSPACE/jarvis-send-center.txt"
adb shell input tap "$SX" "$SY"
sleep 2

adb logcat -d -t 6000 > "$GITHUB_WORKSPACE/startup-logcat.txt"
grep -q 'OVERLAY_ATTACHED_INPUT_READY' "$GITHUB_WORKSPACE/startup-logcat.txt"
grep -q 'COMMAND_SUBMITTED' "$GITHUB_WORKSPACE/startup-logcat.txt"
grep -q 'AGENT_EXECUTE_COMMAND' "$GITHUB_WORKSPACE/startup-logcat.txt"
if grep -Eq 'FATAL EXCEPTION|ANR in com.openjarvis' "$GITHUB_WORKSPACE/startup-logcat.txt"; then
  echo "Jarvis crashed or ANR'd during overlay/input test" >&2
  exit 1
fi
adb shell pidof com.openjarvis
echo ANDROID_OVERLAY_AND_INPUT_TEST_PASSED
