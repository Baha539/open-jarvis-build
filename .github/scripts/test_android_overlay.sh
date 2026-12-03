#!/usr/bin/env bash
set -euo pipefail
cd "$GITHUB_WORKSPACE"
trap 'adb logcat -d -t 10000 > "$GITHUB_WORKSPACE/startup-logcat.txt" 2>/dev/null || true; adb shell uiautomator dump /sdcard/jarvis-failure-ui.xml >/dev/null 2>&1 || true; adb pull /sdcard/jarvis-failure-ui.xml "$GITHUB_WORKSPACE/jarvis-failure-ui.xml" >/dev/null 2>&1 || true; adb shell settings get secure enabled_accessibility_services > "$GITHUB_WORKSPACE/accessibility-setting.txt" 2>&1 || true; adb shell appops get com.openjarvis SYSTEM_ALERT_WINDOW > "$GITHUB_WORKSPACE/overlay-appop.txt" 2>&1 || true' EXIT

APK="$GITHUB_WORKSPACE/source/app/build/outputs/apk/debug/app-debug.apk"
test -s "$APK"
adb install -r "$APK"

adb shell appops set com.openjarvis SYSTEM_ALERT_WINDOW allow
adb shell settings put secure enabled_accessibility_services com.openjarvis/.accessibility.JarvisAccessibilityService
adb shell settings put secure accessibility_enabled 1
ACCESSIBILITY_SETTING="$(adb shell settings get secure enabled_accessibility_services | tr -d '\r')"
ACCESSIBILITY_ENABLED="$(adb shell settings get secure accessibility_enabled | tr -d '\r')"
OVERLAY_APPOP="$(adb shell appops get com.openjarvis SYSTEM_ALERT_WINDOW | tr -d '\r')"
printf '%s\n' "$ACCESSIBILITY_SETTING" > "$GITHUB_WORKSPACE/accessibility-setting.txt"
printf '%s\n' "$OVERLAY_APPOP" > "$GITHUB_WORKSPACE/overlay-appop.txt"
echo "ACCESSIBILITY_ENABLED=$ACCESSIBILITY_ENABLED"
echo "ACCESSIBILITY_SETTING=$ACCESSIBILITY_SETTING"
echo "OVERLAY_APPOP=$OVERLAY_APPOP"
if [ "$ACCESSIBILITY_ENABLED" != "1" ] || [[ "$ACCESSIBILITY_SETTING" != *"JarvisAccessibilityService"* ]] || [[ "$OVERLAY_APPOP" != *"allow"* ]]; then
  echo "Android special permissions were not actually granted in the emulator" >&2
  exit 1
fi
adb logcat -c
adb shell am force-stop com.openjarvis
adb shell am start -n com.openjarvis/.ui.MainActivity
sleep 3
sleep 8

# Wait for the actual overlay attach event; dumpsys service-name matching is not reliable across Android versions.
for attempt in $(seq 1 20); do
  adb logcat -d -t 5000 > "$GITHUB_WORKSPACE/startup-before-input.txt"
  if grep -q 'OVERLAY_ATTACHED_INPUT_READY' "$GITHUB_WORKSPACE/startup-before-input.txt"; then break; fi
  sleep 1
done
adb shell dumpsys activity services com.openjarvis > "$GITHUB_WORKSPACE/services.txt" || true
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
adb shell uiautomator dump /sdcard/jarvis-input-ui.xml >/dev/null 2>&1
adb pull /sdcard/jarvis-input-ui.xml "$GITHUB_WORKSPACE/jarvis-input-ui.xml" >/dev/null
python3 - <<'PY'
import xml.etree.ElementTree as ET
root = ET.parse("jarvis-input-ui.xml").getroot()
node = next((n for n in root.iter("node") if n.attrib.get("class") == "android.widget.EditText"), None)
if node is None:
    raise SystemExit("Overlay command input is not visible")
bounds = node.attrib.get("bounds", "")
import re
m = re.fullmatch(r"\\[(\\d+),(\\d+)\\]\\[(\\d+),(\\d+)\\]", bounds)
if not m:
    raise SystemExit("Cannot read command input bounds: " + bounds)
x1,y1,x2,y2 = map(int,m.groups())
open("jarvis-input-coordinate.txt","w").write(f"{(x1+x2)//2} {(y1+y2)//2}")
PY
read INPUT_X INPUT_Y < "$GITHUB_WORKSPACE/jarvis-input-coordinate.txt"
adb shell input tap "$INPUT_X" "$INPUT_Y"
adb shell input text 'approval_test'
sleep 1
adb shell input keyevent 4
sleep 1
# Keep the panel open. Locate the actual Run command button from Android's UI hierarchy.
adb shell uiautomator dump /sdcard/jarvis-command-ui.xml >/dev/null 2>&1
adb pull /sdcard/jarvis-command-ui.xml "$GITHUB_WORKSPACE/jarvis-command-ui.xml" >/dev/null
python3 - <<'PY'
import re
xml = open("jarvis-command-ui.xml", encoding="utf-8").read()
m = re.search(r'<node[^>]*text="Run command"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
if not m:
    raise SystemExit("Run command button is not visible in the overlay UI hierarchy")
x1,y1,x2,y2 = map(int, m.groups())
with open("jarvis-send-coordinate.txt", "w") as f:
    f.write(f"{(x1+x2)//2} {(y1+y2)//2}")
PY
read SEND_X SEND_Y < "$GITHUB_WORKSPACE/jarvis-send-coordinate.txt"
adb shell input tap "$SEND_X" "$SEND_Y"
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
