#!/bin/bash
#
# Build, install, and run the GP160 app on a development iPhone or iPad.
#
# Usage:
#   ios/device.sh                     build, install, and launch on the device
#   ios/device.sh --list              list the paired devices and exit
#   ios/device.sh --device <name|id>  pick a device when more than one is paired
#   ios/device.sh --release           build Release rather than Debug
#   ios/device.sh --no-launch         install without launching
#   ios/device.sh --console           launch attached, streaming the app's output
#   ios/device.sh --uninstall         remove the app from the device and exit
#
# Signing needs DEVELOPMENT_TEAM, read from the environment or from ios/Local.xcconfig.
# App Store Connect credentials are optional: with ASC_KEY_ID and ASC_ISSUER_ID set (and the
# key at ~/.appstoreconnect/private_keys/AuthKey_<id>.p8, or ASC_KEY_PATH), a device the team
# does not know yet is registered and its development profile issued without a visit to the
# portal. Without them, signing has to be in place already.
#
# The device must be paired with this Mac, unlocked, and have Developer Mode turned on.
# See "Running on an iPhone" in README.md.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SELF="$ROOT/$(basename "${BASH_SOURCE[0]}")"
cd "$ROOT"

PROJECT="GP160.xcodeproj"
SCHEME="GP160"
BUILD_DIR="$ROOT/build"
DERIVED_DIR="$BUILD_DIR/device"
DEVICE_JSON="$BUILD_DIR/devices.json"

ACTION="run"      # run | list | uninstall
CONFIGURATION="Debug"
DEVICE_FLAG=""
LAUNCH=1
CONSOLE=0

# ---------------------------------------------------------------- arguments --

while [[ $# -gt 0 ]]; do
  case "$1" in
    --list)       ACTION="list"; shift ;;
    --uninstall)  ACTION="uninstall"; shift ;;
    --device)     DEVICE_FLAG="${2:-}"
                  [[ -n "$DEVICE_FLAG" ]] || { echo "error: --device needs a device name or UDID" >&2; exit 2; }
                  shift 2 ;;
    --release)    CONFIGURATION="Release"; shift ;;
    --debug)      CONFIGURATION="Debug"; shift ;;
    --no-launch)  LAUNCH=0; shift ;;
    --console)    CONSOLE=1; shift ;;
    -h|--help)    awk 'NR>1{if(!/^#/)exit; sub(/^# ?/,""); print}' "$SELF"; exit 0 ;;
    *)            echo "error: unknown argument '$1' (try --help)" >&2; exit 2 ;;
  esac
done

# ------------------------------------------------------------------- config --

# Local.xcconfig is what an Xcode build reads, so someone who has only ever built in Xcode
# already has a team ID here.
if [[ -z "${DEVELOPMENT_TEAM:-}" && -f "$ROOT/Local.xcconfig" ]]; then
  DEVELOPMENT_TEAM="$(awk -F= '/^[[:space:]]*DEVELOPMENT_TEAM[[:space:]]*=/{gsub(/[[:space:]]/,"",$2); print $2; exit}' "$ROOT/Local.xcconfig")"
fi

DEVICE_WANTED="${DEVICE_FLAG:-${DEVICE:-}}"

# Registering a new device and issuing its development profile needs the API key; building
# for a device already known to the team does not. Both paths still pass
# -allowProvisioningUpdates, which is what lets Xcode repair a profile that has gone stale.
AUTH=()
if [[ -n "${ASC_KEY_ID:-}" && -n "${ASC_ISSUER_ID:-}" ]]; then
  ASC_KEY_PATH="${ASC_KEY_PATH:-$HOME/.appstoreconnect/private_keys/AuthKey_${ASC_KEY_ID}.p8}"
  if [[ -r "$ASC_KEY_PATH" ]]; then
    AUTH=(-authenticationKeyPath "$ASC_KEY_PATH"
          -authenticationKeyID "$ASC_KEY_ID"
          -authenticationKeyIssuerID "$ASC_ISSUER_ID")
  fi
fi

# ------------------------------------------------------------------ devices --

devices_refresh() {
  mkdir -p "$BUILD_DIR"
  xcrun devicectl list devices --quiet --json-output "$DEVICE_JSON" >/dev/null
}

# JSON is the only output devicectl supports reading back from a script, so the table it
# prints is no use to us.
devices_query() {
  python3 - "$DEVICE_JSON" "$@" <<'PY'
import json
import sys

path, mode = sys.argv[1], sys.argv[2]
wanted = sys.argv[3] if len(sys.argv) > 3 else ""

with open(path) as handle:
    listed = json.load(handle).get("result", {}).get("devices", [])

devices = []
for device in listed:
    hardware = device.get("hardwareProperties", {})
    # devicectl lists simulators as well, and a booted one reads "connected".
    if hardware.get("platform") != "iOS" or hardware.get("reality") == "simulated":
        continue
    properties = device.get("deviceProperties", {})
    devices.append({
        # xcodebuild's destination wants the hardware UDID, not the CoreDevice identifier;
        # devicectl accepts either.
        "udid": hardware.get("udid") or device.get("identifier", ""),
        "name": properties.get("name") or "unnamed device",
        "os": properties.get("osVersionNumber") or "?",
        "state": device.get("connectionProperties", {}).get("tunnelState", "unknown"),
        "developer_mode": properties.get("developerModeStatus", "unknown"),
    })


def table(stream=sys.stdout):
    if not devices:
        print("  (no iOS device is paired with this Mac)", file=stream)
    for device in devices:
        note = ", developer mode off" if device["developer_mode"] == "disabled" else ""
        print("  {name}  iOS {os}  {state}{note}\n      {udid}".format(note=note, **device),
              file=stream)


if mode == "list":
    table()
    sys.exit(0)

if wanted:
    needle = wanted.lower()
    matches = [d for d in devices if needle in (d["udid"].lower(), d["name"].lower())]
    if not matches:
        matches = [d for d in devices if needle in d["name"].lower()]
    if not matches:
        print("error: no paired iOS device matches '%s'. Paired:" % wanted, file=sys.stderr)
        table(sys.stderr)
        sys.exit(1)
    if len(matches) > 1:
        print("error: '%s' matches more than one device:" % wanted, file=sys.stderr)
        table(sys.stderr)
        sys.exit(1)
else:
    # A paired but absent device is still listed, so reachability is what decides the
    # default rather than the list itself.
    matches = [d for d in devices if d["state"] != "unavailable"]
    if not matches:
        print("error: no iOS device is connected. Paired:", file=sys.stderr)
        table(sys.stderr)
        print("       connect one by cable, unlock it, and trust this Mac.", file=sys.stderr)
        sys.exit(1)
    if len(matches) > 1:
        print("error: more than one device is connected; pass --device:", file=sys.stderr)
        table(sys.stderr)
        sys.exit(1)

chosen = matches[0]

# Both of these fail the build or the install several minutes in, with an error that
# describes neither cause, so they are worth catching before xcodebuild starts. A device
# that is merely "disconnected" is fine: devicectl opens the tunnel on demand.
if chosen["state"] == "unavailable":
    print("error: %s is paired but not reachable. Reconnect it, unlock it, and"
          % chosen["name"], file=sys.stderr)
    print("       answer the Trust prompt; over Wi-Fi, check it is on this network.",
          file=sys.stderr)
    sys.exit(1)

if chosen["developer_mode"] == "disabled":
    print("error: Developer Mode is off on %s, so iOS will refuse the build."
          % chosen["name"], file=sys.stderr)
    print("       Turn it on in Settings > Privacy & Security > Developer Mode and",
          file=sys.stderr)
    print("       restart the device. The row only appears once it has been",
          file=sys.stderr)
    print("       connected to a Mac running Xcode.", file=sys.stderr)
    sys.exit(1)

print("%s\t%s" % (chosen["udid"], chosen["name"]))
PY
}

devices_refresh

if [[ "$ACTION" == "list" ]]; then
  echo "==> Paired iOS devices"
  devices_query list
  exit 0
fi

SELECTED="$(devices_query select "$DEVICE_WANTED")" || exit 1
UDID="${SELECTED%%$'\t'*}"
DEVICE_NAME="${SELECTED#*$'\t'}"

# --------------------------------------------------------------- uninstall --

if [[ "$ACTION" == "uninstall" ]]; then
  BUNDLE_ID="$(
    xcodebuild -project "$PROJECT" -target "$SCHEME" -showBuildSettings 2>/dev/null \
      | awk '/^[[:space:]]*PRODUCT_BUNDLE_IDENTIFIER = /{print $3; exit}'
  )"
  [[ -n "$BUNDLE_ID" ]] || { echo "error: could not resolve PRODUCT_BUNDLE_IDENTIFIER" >&2; exit 1; }
  echo "==> Removing $BUNDLE_ID from $DEVICE_NAME (its firmware image, user files and save go with it)"
  xcrun devicectl device uninstall app --device "$UDID" "$BUNDLE_ID"
  exit 0
fi

# ------------------------------------------------------------------- signing --

if [[ -z "${DEVELOPMENT_TEAM:-}" ]]; then
  echo "error: DEVELOPMENT_TEAM is not set, and a device build has to be signed" >&2
  echo "       copy ios/Local.xcconfig.example to ios/Local.xcconfig and fill it in" >&2
  exit 1
fi

echo "==> GP160 ($CONFIGURATION) on $DEVICE_NAME"
echo "    device  $UDID"
echo "    team    $DEVELOPMENT_TEAM"
if [[ ${#AUTH[@]} -gt 0 ]]; then
  echo "    key     $ASC_KEY_ID (registers this device if the team does not know it)"
fi

# --------------------------------------------------------------------- build --

echo "==> Building"
xcodebuild build \
  -project "$PROJECT" \
  -scheme "$SCHEME" \
  -configuration "$CONFIGURATION" \
  -destination "platform=iOS,id=$UDID" \
  -derivedDataPath "$DERIVED_DIR" \
  -allowProvisioningUpdates \
  ${AUTH[@]+"${AUTH[@]}"} \
  DEVELOPMENT_TEAM="$DEVELOPMENT_TEAM"

APP="$(find "$DERIVED_DIR/Build/Products/$CONFIGURATION-iphoneos" -maxdepth 1 -name '*.app' -print -quit 2>/dev/null || true)"
[[ -n "$APP" ]] || { echo "error: no .app produced in $DERIVED_DIR" >&2; exit 1; }

BUNDLE_ID="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP/Info.plist")"

# ------------------------------------------------------------------ install --

echo "==> Installing $(basename "$APP")"
xcrun devicectl device install app --device "$UDID" "$APP"

if [[ $LAUNCH -eq 0 ]]; then
  echo "==> Installed $BUNDLE_ID on $DEVICE_NAME; not launching"
  exit 0
fi

# ------------------------------------------------------------------- launch --

echo "==> Launching $BUNDLE_ID"
LAUNCH_ARGS=(--device "$UDID" --terminate-existing)
if [[ $CONSOLE -eq 1 ]]; then
  LAUNCH_ARGS+=(--console)
fi
xcrun devicectl device process launch "${LAUNCH_ARGS[@]}" "$BUNDLE_ID"
