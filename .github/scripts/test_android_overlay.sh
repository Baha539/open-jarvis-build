#!/usr/bin/env bash
set -euo pipefail
cd "$GITHUB_WORKSPACE"
trap 'adb logcat -d -t 10000 > "$GITHUB_WORKSPACE/startup-logcat.txt" 2>/dev/null || true; adb shell uiautomator dump /sdcard/jarvis-failure-ui.xml >/dev/null 2>&1 || true; adb pull /sdcard/jarvis-failure-ui.xml "$GITHUB_WORKSPACE/jarvis-failure-ui.xml" >/dev/null 2>&1 || true; adb shell settings get secure enabled_accessibility_services > "$GITHUB_WORKSPACE/accessibility-setting.txt" 2>&1 || true; adb shell appops get com.openjarvis SYSTEM_ALERT_WINDOW > "$GITHUB_WORKSPACE/overlay-appop.txt" 2>&1 || true' EXIT

APK="$GITHUB_WORKSPACE/source/app/build/outputs/apk/debug/app-debug.apk"
PREVIOUS_APK="$GITHUB_WORKSPACE/previous-debug.apk"
test -s "$APK"
test -s "$PREVIOUS_APK"
# Install vN, seed app-private data, then update to vN+1 with the same CI debug key.
adb install -r "$PREVIOUS_APK"
printf '%s' 'jarvis-update-data-preserved' > "$GITHUB_WORKSPACE/update-preservation-check.txt"
adb push "$GITHUB_WORKSPACE/update-preservation-check.txt" /data/local/tmp/jarvis-update-preservation-check.txt
adb shell run-as com.openjarvis mkdir -p files
adb shell run-as com.openjarvis cp /data/local/tmp/jarvis-update-preservation-check.txt files/update-preservation-check.txt
adb install -r "$APK"
adb shell pm grant com.openjarvis android.permission.POST_NOTIFICATIONS
PRESERVED="$(adb shell run-as com.openjarvis cat files/update-preservation-check.txt | tr -d '\r')"
if [ "$PRESERVED" != "jarvis-update-data-preserved" ]; then
  echo "APP_DATA_LOST_DURING_IN_PLACE_UPGRADE" >&2
  exit 1
fi
echo "IN_PLACE_UPGRADE_AND_APP_PRIVATE_DATA_PRESERVATION_PASSED"
# Do not force-stop the package: Android treats force-stopped accessibility services as disabled.

adb shell appops set com.openjarvis SYSTEM_ALERT_WINDOW allow
adb shell pm grant com.openjarvis android.permission.RECORD_AUDIO
# Verify the built APK manifest directly. "dumpsys package" is not a reliable
# manifest inspection interface across Android API levels and can omit services.
SERVICE_COMPONENT='com.openjarvis/com.openjarvis.accessibility.JarvisAccessibilityService'
APK="$GITHUB_WORKSPACE/source/app/build/outputs/apk/debug/app-debug.apk"
AAPT="$ANDROID_HOME/build-tools/34.0.0/aapt"
test -s "$APK" || { echo "Debug APK missing: $APK" >&2; exit 1; }
test -x "$AAPT" || { echo "aapt missing: $AAPT" >&2; exit 1; }
MANIFEST_DUMP="$("$AAPT" dump xmltree "$APK" AndroidManifest.xml)"
if ! grep -Fq 'com.openjarvis.accessibility.JarvisAccessibilityService' <<< "$MANIFEST_DUMP"; then
  echo "JarvisAccessibilityService is missing from the packaged APK manifest" >&2
  "$AAPT" dump xmltree "$APK" AndroidManifest.xml >&2
  exit 1
fi
adb shell settings put secure enabled_accessibility_services "$SERVICE_COMPONENT"
adb shell settings put secure accessibility_enabled 1
ACCESSIBILITY_SETTING="$(adb shell settings get secure enabled_accessibility_services | tr -d '\r')"
ACCESSIBILITY_ENABLED=0
for attempt in $(seq 1 10); do
  ACCESSIBILITY_ENABLED="$(adb shell settings get secure accessibility_enabled | tr -d '\r')"
  [ "$ACCESSIBILITY_ENABLED" = "1" ] && break
  sleep 1
done
if [[ "$ACCESSIBILITY_SETTING" != *"com.openjarvis.accessibility.JarvisAccessibilityService"* ]]; then
  echo "Android did not persist the fully-qualified Jarvis accessibility component: $ACCESSIBILITY_SETTING" >&2
  exit 1
fi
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
# Let Android finish applying accessibility and overlay app-ops before opening the app.
sleep 8
adb shell am start -n com.openjarvis/.ui.MainActivity

# Poll the real UI hierarchy. If Android presents its transient System UI ANR
# dialog, press "Wait" and retry; do not mistake it for a missing Jarvis control.
python3 - <<'PY'
import re, subprocess, time
import xml.etree.ElementTree as ET

targets = {"Start Jarvis / Termux bridge", "Запустить мост Jarvis / Termux", "Включить / выключить Jarvis"}
bounds = None
last_labels = []
for attempt in range(1, 21):
    subprocess.run(["adb", "shell", "uiautomator", "dump", "/sdcard/jarvis-home-ui.xml"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    subprocess.run(["adb", "pull", "/sdcard/jarvis-home-ui.xml", "jarvis-home-ui.xml"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    try:
        root = ET.parse("jarvis-home-ui.xml").getroot()
    except (OSError, ET.ParseError):
        time.sleep(2)
        continue

    nodes = list(root.iter("node"))
    last_labels = [n.attrib.get("text", "").strip() for n in nodes if n.attrib.get("text", "").strip()]
    if any("System UI isn't responding" in label for label in last_labels):
        wait_bounds = None
        for node in nodes:
            if node.attrib.get("text", "").strip().casefold() == "wait":
                m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
                if m:
                    wait_bounds = tuple(map(int, m.groups()))
                    break
        if wait_bounds:
            x1,y1,x2,y2 = wait_bounds
            subprocess.run(["adb", "shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            print(f"SYSTEM_UI_ANR_DIALOG_DETECTED_WAIT_TAPPED attempt={attempt}")
        time.sleep(3)
        continue

    for node in nodes:
        if node.attrib.get("text", "").strip() in targets:
            m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
            if m:
                bounds = tuple(map(int, m.groups()))
                break
    if bounds:
        break
    time.sleep(2)

if not bounds:
    with open("startup-home-failure.png", "wb") as shot:
        subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=shot,
                       stderr=subprocess.DEVNULL, check=False)
    raise SystemExit("Jarvis start control not visible after 20 UI checks; visible labels: " + repr(last_labels))

x1,y1,x2,y2 = bounds
print("START_BRIDGE_BUTTON_BOUNDS=", bounds)
open("jarvis-start-coordinate.txt", "w").write(f"{(x1+x2)//2} {(y1+y2)//2}\n")
PY
read START_X START_Y < "$GITHUB_WORKSPACE/jarvis-start-coordinate.txt"
# ADB can briefly report the freshly booted emulator as offline. Retry the
# first UI tap after the device is online instead of aborting the whole test.
ADB_SERIAL="${ANDROID_SERIAL:-}"
if [ -z "$ADB_SERIAL" ]; then
  ADB_SERIAL="$(adb devices | awk '$2 == "device" {print $1; exit}')"
fi
if [ -z "$ADB_SERIAL" ]; then
  echo "No online Android emulator found:"
  adb devices -l
  exit 1
fi
echo "ANDROID_TEST_SERIAL=$ADB_SERIAL"
adb -s "$ADB_SERIAL" start-server >/dev/null
device_adb() { adb -s "$ADB_SERIAL" "$@"; }
safe_tap() {
  local x="$1" y="$2" attempt state
  for attempt in $(seq 1 10); do
    state="$(device_adb get-state 2>/dev/null || true)"
    if [ "$state" = "device" ]; then
      echo "UI_TAP_ATTEMPT=$attempt X=$x Y=$y SERIAL=$ADB_SERIAL"
      if device_adb shell input tap "$x" "$y"; then
        echo "UI_TAP_COMMAND_ACCEPTED"
        return 0
      fi
    else
      echo "ADB_NOT_READY_ATTEMPT=$attempt STATE=${state:-unknown}" >&2
      device_adb start-server >/dev/null 2>&1 || true
    fi
    sleep 1
  done
  echo "UI tap failed after 10 bounded attempts; emulator state:" >&2
  adb devices -l >&2
  device_adb get-state >&2 || true
  return 1
}
safe_tap "$START_X" "$START_Y"
sleep 3
sleep 8

# Wait for the actual overlay attach event; dumpsys service-name matching is not reliable across Android versions.
for attempt in $(seq 1 20); do
  adb logcat -d -t 5000 > "$GITHUB_WORKSPACE/startup-before-input.txt"
  if grep -q 'OVERLAY_ATTACHED_INPUT_READY' "$GITHUB_WORKSPACE/startup-before-input.txt"; then break; fi
  sleep 1
done
adb shell dumpsys activity services com.openjarvis > "$GITHUB_WORKSPACE/services.txt" || true
adb shell dumpsys accessibility > "$GITHUB_WORKSPACE/accessibility-dump.txt" || true
if ! grep -q 'OVERLAY_ATTACHED_INPUT_READY' "$GITHUB_WORKSPACE/startup-before-input.txt"; then
  adb shell dumpsys window windows > "$GITHUB_WORKSPACE/window-dump.txt"
  adb shell appops get com.openjarvis SYSTEM_ALERT_WINDOW > "$GITHUB_WORKSPACE/overlay-appops.txt"
  cat "$GITHUB_WORKSPACE/overlay-appops.txt"
  grep -E 'JarvisOverlay|OverlayService|BadToken|Permission Denial' "$GITHUB_WORKSPACE/startup-before-input.txt" || true
  exit 1
fi

# The overlay attach log can precede accessibility-window publication by a few
# frames. Retry the hierarchy dump instead of failing on the first stale snapshot.
python3 - <<'PY'
import re, subprocess, time
match = None
last_xml = ""
for attempt in range(15):
    subprocess.run(
        ["adb", "shell", "uiautomator", "dump", "/sdcard/jarvis-pill-ui.xml"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False
    )
    subprocess.run(
        ["adb", "pull", "/sdcard/jarvis-pill-ui.xml", "jarvis-pill-ui.xml"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False
    )
    try:
        last_xml = open("jarvis-pill-ui.xml", encoding="utf-8").read()
    except OSError:
        last_xml = ""
    for node in re.findall(r'<node\b[^>]*>', last_xml):
        text = re.search(r'\btext="([^"]*)"', node)
        bounds = re.search(r'\bbounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
        clickable = re.search(r'\bclickable="true"', node)
        if text and text.group(1).strip().upper() == "JARVIS" and bounds and clickable:
            match = tuple(map(int, bounds.groups()))
            break
    if match:
        break
    time.sleep(1)
if not match:
    open("jarvis-pill-ui.xml", "w", encoding="utf-8").write(last_xml)
    raise SystemExit("Visible JARVIS overlay button not found after 15 hierarchy retries")
x1,y1,x2,y2 = match
with open("jarvis-pill-coordinate.txt", "w") as f:
    f.write(f"{(x1+x2)//2} {(y1+y2)//2}\n")
PY
read PILL_X PILL_Y < "$GITHUB_WORKSPACE/jarvis-pill-coordinate.txt"
safe_tap "$PILL_X" "$PILL_Y"
sleep 2
adb shell uiautomator dump /sdcard/jarvis-input-ui.xml >/dev/null 2>&1
adb pull /sdcard/jarvis-input-ui.xml "$GITHUB_WORKSPACE/jarvis-input-ui.xml" >/dev/null
python3 - <<'PY'
import re
xml = open("jarvis-input-ui.xml", encoding="utf-8").read()
nodes = re.findall(r'<node\b[^>]*>', xml)
edit = None
for node in nodes:
    cls = re.search(r'\bclass="([^"]*)"', node)
    bounds = re.search(r'\bbounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
    if cls and "EditText" in cls.group(1) and bounds:
        edit = tuple(map(int, bounds.groups()))
        break
if not edit:
    raise SystemExit("Expanded Jarvis task input is not visible in UI hierarchy")
x1,y1,x2,y2 = edit
with open("jarvis-input-coordinate.txt", "w") as f:
    f.write(f"{(x1+x2)//2} {(y1+y2)//2}\n")
PY
read INPUT_X INPUT_Y < "$GITHUB_WORKSPACE/jarvis-input-coordinate.txt"
safe_tap "$INPUT_X" "$INPUT_Y"
device_adb shell input text 'approval_test'
sleep 1
adb shell input keyevent 4
sleep 1
# Keep the panel open. Locate the actual Run command button from Android's UI hierarchy.
adb shell uiautomator dump /sdcard/jarvis-command-ui.xml >/dev/null 2>&1
adb pull /sdcard/jarvis-command-ui.xml "$GITHUB_WORKSPACE/jarvis-command-ui.xml" >/dev/null
python3 - <<'PY'
import re
import xml.etree.ElementTree as ET
root = ET.parse("jarvis-command-ui.xml").getroot()
accepted = {"run command", "выполнить команду"}
match = None
for node in root.iter("node"):
    label = (node.attrib.get("text", "") or node.attrib.get("content-desc", "")).strip().casefold()
    bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
    if label in accepted and bounds:
        match = tuple(map(int, bounds.groups()))
        break
if not match:
    labels = sorted({(n.attrib.get("text", "") or n.attrib.get("content-desc", "")).strip() for n in root.iter("node") if (n.attrib.get("text", "") or n.attrib.get("content-desc", "")).strip()})
    raise SystemExit("Run command control not visible; visible labels: " + repr(labels))
x1,y1,x2,y2 = match
with open("jarvis-send-coordinate.txt", "w") as f:
    f.write(f"{(x1+x2)//2} {(y1+y2)//2}\n")
PY
read SEND_X SEND_Y < "$GITHUB_WORKSPACE/jarvis-send-coordinate.txt"
safe_tap "$SEND_X" "$SEND_Y"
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


# The previous smoke test exercised only the debug APK. Verify the exact signed
# release artifact that is distributed to owners on the same API 36 emulator.
RELEASE_APK="$GITHUB_WORKSPACE/source/app/build/outputs/apk/release/open-jarvis.apk"
test -s "$RELEASE_APK" || { echo "SIGNED_RELEASE_APK_MISSING" >&2; exit 1; }
echo "=== SIGNED RELEASE APK METADATA ==="
"$ANDROID_HOME/build-tools/36.0.0/aapt" dump badging "$RELEASE_APK" | head -n 8
"$ANDROID_HOME/build-tools/36.0.0/apksigner" verify --verbose --print-certs "$RELEASE_APK"
PREVIOUS_RELEASE_APK="$GITHUB_WORKSPACE/previous-release.apk"
test -s "$PREVIOUS_RELEASE_APK" || { echo "PREVIOUS_SIGNED_RELEASE_APK_MISSING" >&2; exit 1; }
adb uninstall com.openjarvis || true
echo "=== INSTALL PREVIOUS SIGNED RELEASE APK ON API 36 ==="
if ! adb install "$PREVIOUS_RELEASE_APK"; then
  echo "PREVIOUS_SIGNED_RELEASE_INSTALL_FAILED_ON_API_36" >&2
  exit 1
fi
printf '%s' 'jarvis-release-upgrade-data-preserved' > "$GITHUB_WORKSPACE/release-upgrade-check.txt"
adb push "$GITHUB_WORKSPACE/release-upgrade-check.txt" /data/local/tmp/jarvis-release-upgrade-check.txt
adb shell run-as com.openjarvis cp /data/local/tmp/jarvis-release-upgrade-check.txt files/release-upgrade-check.txt
echo "=== UPDATE PREVIOUS RELEASE TO EXACT NEW SIGNED RELEASE APK ==="
if ! adb install -r "$RELEASE_APK"; then
  echo "SIGNED_RELEASE_IN_PLACE_UPDATE_FAILED_ON_API_36" >&2
  exit 1
fi
RELEASE_DATA="$(adb shell run-as com.openjarvis cat files/release-upgrade-check.txt | tr -d '\r')"
if [ "$RELEASE_DATA" != "jarvis-release-upgrade-data-preserved" ]; then
  echo "SIGNED_RELEASE_UPDATE_DID_NOT_PRESERVE_APP_DATA" >&2
  exit 1
fi
echo "SIGNED_RELEASE_IN_PLACE_UPGRADE_AND_DATA_PRESERVATION_PASSED"
adb shell am start -n com.openjarvis/.ui.MainActivity
sleep 5
RELEASE_PID="$(adb shell pidof com.openjarvis | tr -d '\\r')"
if [ -z "$RELEASE_PID" ]; then
  adb logcat -d -t 5000 > "$GITHUB_WORKSPACE/release-startup-logcat.txt"
  echo "SIGNED_RELEASE_INSTALLED_BUT_DID_NOT_START" >&2
  grep -E "FATAL EXCEPTION|AndroidRuntime|com.openjarvis" "$GITHUB_WORKSPACE/release-startup-logcat.txt" | tail -n 100 || true
  exit 1
fi
echo "SIGNED_RELEASE_INSTALL_AND_LAUNCH_PASSED PID=$RELEASE_PID"
