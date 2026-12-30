set -euo pipefail
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"
sudo chown "$USER" /dev/kvm
image='system-images;android-35;google_apis;x86_64'
sdkmanager "emulator" "platform-tools" "$image" >/dev/null
export ANDROID_AVD_HOME="$HOME/.android/avd"
mkdir -p "$ANDROID_AVD_HOME"
echo no | avdmanager create avd --name veriqa --package "$image" --device pixel_6
ini=$(find "$HOME" "$RUNNER_TEMP" -name veriqa.ini -print -quit 2>/dev/null || true)
if [[ -z "$ini" ]]; then
  avdmanager list avd | head -20 | while read -r line; do echo "::error::$line"; done
  exit 1
fi
export ANDROID_AVD_HOME="${ini%/*}"
adb start-server
emulator -avd veriqa -port 5554 -no-window -no-audio -no-boot-anim -no-snapshot -no-metrics -gpu swiftshader -cores 2 -memory 2048 -partition-size 2048 >"$RUNNER_TEMP/emulator.log" 2>&1 &
pid=$!
trap 'tail -10 "$RUNNER_TEMP/emulator.log" | cut -c1-200 | while read -r line; do echo "::error::$line"; done' ERR
for i in {1..120}; do
  kill -0 "$pid"
  if adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null | grep -q 1; then break; fi
  sleep 3
done
adb shell input keyevent 82
sleep 15
adb -s emulator-5554 wait-for-device
adb -s emulator-5554 shell getprop sys.boot_completed | grep -q 1
version=$(adb shell dumpsys package com.android.chrome | awk -F= '/versionName=/{v=$2} END{print v}' | tr -d '\r')
if [[ ! "$version" =~ ^[0-9]+\. ]]; then
  echo "::error::No Chrome browser on this image"
  exit 1
fi
echo "::notice::Chrome $version"
curl -fsS https://googlechromelabs.github.io/chrome-for-testing/latest-versions-per-milestone-with-downloads.json > "$RUNNER_TEMP/versions.json"
driver=$(python -c 'import sys,json; print(next(x["url"] for x in json.load(sys.stdin)["milestones"][sys.argv[1]]["downloads"]["chromedriver"] if x["platform"]=="linux64"))' "${version%%.*}" < "$RUNNER_TEMP/versions.json")
[[ "$driver" == https://storage.googleapis.com/chrome-for-testing-public/* ]]
curl -fsS "$driver" -o "$RUNNER_TEMP/driver.zip"
unzip -q "$RUNNER_TEMP/driver.zip" -d "$RUNNER_TEMP"
echo "VERIQA_CI_DRIVER=$RUNNER_TEMP/chromedriver-linux64/chromedriver" >> "$GITHUB_ENV"
echo 'VERIQA_ANDROID_UDID=emulator-5554' >> "$GITHUB_ENV"
echo "$ANDROID_HOME/platform-tools" >> "$GITHUB_PATH"
