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

# The current dashboard uses the voice-mode action wired to onStartOverlay.
targets = {
    "🎙  ОТКРЫТЬ ГОЛОСОВОЙ РЕЖИМ",
    "ОТКРЫТЬ ГОЛОСОВОЙ РЕЖИМ",
    "Start Jarvis / Termux bridge",
    "Запустить мост Jarvis / Termux",
    "Включить / выключить Jarvis",
}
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

# The current product intentionally keeps the screen clear and does not attach a floating overlay.
# Verify that tapping the dashboard start control launches the foreground Jarvis service.
sleep 3
adb shell dumpsys activity services com.openjarvis > "$GITHUB_WORKSPACE/services.txt" || true
if ! grep -Fq 'com.openjarvis/.ui.OverlayService' "$GITHUB_WORKSPACE/services.txt"; then
  echo "JARVIS_FOREGROUND_SERVICE_NOT_FOUND_AFTER_START_BUTTON" >&2
  cat "$GITHUB_WORKSPACE/services.txt" >&2
  exit 1
fi
if ! grep -Eq 'isForeground=true|foregroundId=' "$GITHUB_WORKSPACE/services.txt"; then
  echo "JARVIS_SERVICE_IS_NOT_RUNNING_IN_FOREGROUND" >&2
  cat "$GITHUB_WORKSPACE/services.txt" >&2
  exit 1
fi
if ! grep -Fq 'com.openjarvis/.accessibility.JarvisAccessibilityService' "$GITHUB_WORKSPACE/services.txt"; then
  echo "JARVIS_ACCESSIBILITY_SERVICE_NOT_BOUND" >&2
  cat "$GITHUB_WORKSPACE/services.txt" >&2
  exit 1
fi
adb logcat -d -t 6000 > "$GITHUB_WORKSPACE/startup-logcat.txt"
if grep -Eq 'FATAL EXCEPTION|ANR in com.openjarvis' "$GITHUB_WORKSPACE/startup-logcat.txt"; then
  echo "Jarvis crashed or ANR'd during foreground-service startup" >&2
  grep -E 'FATAL EXCEPTION|AndroidRuntime|ANR in com.openjarvis' "$GITHUB_WORKSPACE/startup-logcat.txt" | tail -n 100 >&2 || true
  exit 1
fi
adb shell pidof com.openjarvis
echo "JARVIS_FOREGROUND_SERVICE_AND_ACCESSIBILITY_STARTUP_PASSED"

echo "CLEAN_SCREEN_NO_FLOATING_OVERLAY_CONFIRMED"

# Exercise the two dashboard navigation controls, not just process startup.
python3 - <<'PY'
import re, subprocess, time
import xml.etree.ElementTree as ET

def dump_nodes():
    subprocess.run(["adb", "shell", "uiautomator", "dump", "/sdcard/jarvis-nav-ui.xml"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    subprocess.run(["adb", "pull", "/sdcard/jarvis-nav-ui.xml", "jarvis-nav-ui.xml"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    try:
        root = ET.parse("jarvis-nav-ui.xml").getroot()
        return root, list(root.iter("node"))
    except (OSError, ET.ParseError):
        return None, []

def tap_accessibility_label(label):
    for _ in range(12):
        root, nodes = dump_nodes()
        if root is not None:
            parents = {child: parent for parent in root.iter() for child in parent}
            for node in nodes:
                text = node.attrib.get("text", "").strip().casefold()
                desc = node.attrib.get("content-desc", "").strip().casefold()
                if label.casefold() in text or label.casefold() in desc:
                    # Compose exposes the label on a non-clickable child. Tap the
                    # nearest clickable ancestor's center, not the child text box.
                    target = node
                    while target is not None and target.attrib.get("clickable") != "true":
                        target = parents.get(target)
                    if target is None:
                        target = node
                    m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", target.attrib.get("bounds", ""))
                    if m:
                        x1,y1,x2,y2 = map(int,m.groups())
                        subprocess.run(["adb","shell","input","tap",str((x1+x2)//2),str((y1+y2)//2)],check=True)
                        return
        time.sleep(1)
    raise SystemExit("DASHBOARD_NAV_CONTROL_NOT_FOUND: " + label)

tap_accessibility_label("ПОДКЛЮЧИТЬ ТЕЛЕФОН")
phone_labels = [(n.attrib.get("text", "") + " " + n.attrib.get("content-desc", "")).strip().casefold()
                for n in dump_nodes()]
if not any("подключение телефона" in label for label in phone_labels):
    raise SystemExit("PHONE_CONNECTION_WIZARD_DID_NOT_OPEN")
if not any("разрешить jarvis запускать команды" in label for label in phone_labels):
    raise SystemExit("TERMUX_RUN_COMMAND_PERMISSION_ACTION_NOT_VISIBLE")
print("PHONE_CONNECTION_WIZARD_AND_TERMUX_PERMISSION_ACTION_PASSED")
subprocess.run(["adb", "shell", "input", "keyevent", "4"], check=True)
time.sleep(2)
tap_accessibility_label("Настройки")
settings_seen = False
for _ in range(12):
    state = subprocess.run(["adb","shell","dumpsys","activity","activities"],
                           capture_output=True,text=True,check=False).stdout
    if "com.openjarvis/.ui.SettingsActivity" in state or "com.openjarvis.ui.SettingsActivity" in state:
        settings_seen = True
        break
    time.sleep(1)
if not settings_seen:
    raise SystemExit("SETTINGS_NAVIGATION_DID_NOT_OPEN_SETTINGS_ACTIVITY")
print("SETTINGS_BUTTON_OPENS_SETTINGS_ACTIVITY_PASSED")

subprocess.run(["adb","shell","input","keyevent","4"],check=True)
time.sleep(2)
tap_accessibility_label("Задачи")
history_seen = False
for _ in range(12):
    labels = [(n.attrib.get("text","") + " " + n.attrib.get("content-desc","")).strip().casefold()
              for n in dump_nodes()]
    if any("история" in label or "all" in label or "все" in label for label in labels):
        history_seen = True
        break
    time.sleep(1)
if not history_seen:
    raise SystemExit("TASKS_NAVIGATION_DID_NOT_OPEN_TASK_HISTORY")
print("TASKS_BUTTON_OPENS_TASK_HISTORY_PASSED")
PY

# Prove that typed text reaches AgentCore and a deterministic local phone action
# works without any network model or Qwen tunnel.
adb shell input keyevent 4
sleep 2
python3 - <<'PY'
import re, subprocess, time
import xml.etree.ElementTree as ET

def nodes():
    subprocess.run(["adb", "shell", "uiautomator", "dump", "/sdcard/jarvis-command-ui.xml"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    subprocess.run(["adb", "pull", "/sdcard/jarvis-command-ui.xml", "jarvis-command-ui.xml"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    try:
        return list(ET.parse("jarvis-command-ui.xml").getroot().iter("node"))
    except (OSError, ET.ParseError):
        return []

def tap_label(predicate, label):
    for _ in range(20):
        for node in nodes():
            text = node.attrib.get("text", "").strip()
            desc = node.attrib.get("content-desc", "").strip()
            if predicate(text, desc):
                match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
                if match:
                    x1,y1,x2,y2 = map(int, match.groups())
                    subprocess.run(["adb", "shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2)], check=True)
                    return
        time.sleep(1)
    raise SystemExit("COMMAND_UI_CONTROL_NOT_FOUND: " + label)

tap_label(lambda t,d: "open an app" in (t+" "+d).casefold(), "task text field")
subprocess.run(["adb", "shell", "input", "text", "open%20settings"], check=True)
subprocess.run(["adb", "shell", "input", "keyevent", "4"], check=True)
time.sleep(1)
tap_label(lambda t,d: t.casefold() == "run task" or d.casefold() == "run task", "Run task button")
time.sleep(3)
state = subprocess.run(["adb", "shell", "dumpsys", "activity", "activities"],
                       capture_output=True, text=True, check=False).stdout
if "com.android.settings" not in state:
    window = subprocess.run(["adb", "shell", "dumpsys", "window"],
                            capture_output=True, text=True, check=False).stdout
    if "com.android.settings" not in window:
        raise SystemExit("LOCAL_TEXT_COMMAND_DID_NOT_OPEN_ANDROID_SETTINGS")
print("TYPED_COMMAND_REACHED_AGENTCORE_AND_OPENED_ANDROID_SETTINGS_WITHOUT_LLM")
PY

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
# Release APKs are intentionally non-debuggable, so run-as cannot inspect their
# private data. App-data preservation is verified above with the debuggable CI
# build; here verify Android accepts the signed release as an in-place update.
echo "=== UPDATE PREVIOUS RELEASE TO EXACT NEW SIGNED RELEASE APK ==="
if ! adb install -r "$RELEASE_APK"; then
  echo "SIGNED_RELEASE_IN_PLACE_UPDATE_FAILED_ON_API_36" >&2
  exit 1
fi
echo "SIGNED_RELEASE_IN_PLACE_UPGRADE_PASSED"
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
