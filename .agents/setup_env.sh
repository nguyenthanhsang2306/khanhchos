#!/usr/bin/env bash
set -euo pipefail

PROFILE=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --profile)
      if [ "$#" -lt 2 ]; then
        echo "Missing value for --profile (expected: all|esp32)" >&2
        exit 2
      fi
      PROFILE="$2"
      shift 2
      ;;
    --profile=*)
      PROFILE="${1#--profile=}"
      shift
      ;;
    *)
      echo "Unknown argument: $1 (expected: --profile <all|esp32>)" >&2
      exit 2
      ;;
  esac
done

case "$PROFILE" in
  all|esp32) ;;
  *)
    echo "Usage: $0 --profile <all|esp32>" >&2
    exit 2
    ;;
esac

if [ "$(uname -s)" != "Linux" ]; then
  echo "Skipping Linux-only environment setup on $(uname -s)"
  exit 0
fi

# Fetch all origin branches when initializing from the multi-branch index (`main`).
if [ "$PROFILE" = "all" ] && [ -d .git ]; then
  git remote set-branches origin '*'
  git fetch --quiet origin
fi

# Install Python dependencies scoped to the selected profile.
if [ "$PROFILE" = "esp32" ]; then
  if ! python3 -c 'import numpy, matplotlib, PIL, playwright' >/dev/null 2>&1; then
    python3 -m pip install --no-input numpy matplotlib pillow playwright
  fi
else
  if ! python3 -c 'import numpy, matplotlib, PIL, playwright, pandas, sklearn, seaborn, yaml, serial, tqdm' >/dev/null 2>&1; then
    python3 -m pip install --no-input numpy matplotlib pillow playwright pandas scikit-learn seaborn pyyaml pyserial tqdm
  fi
fi

# Determine non-interactive sudo capability without modifying shell rc files.
SUDO=""
USE_SYSTEM_BIN=0
if [ "$(id -u)" -eq 0 ]; then
  USE_SYSTEM_BIN=1
elif command -v sudo >/dev/null 2>&1 && sudo -n true >/dev/null 2>&1; then
  SUDO="sudo"
  USE_SYSTEM_BIN=1
fi

if ! command -v openscad >/dev/null 2>&1; then
  $SUDO env DEBIAN_FRONTEND=noninteractive apt-get update -qq
  $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends openscad
fi

# Install pinned arduino-cli 1.6.1 with SHA-256 verification.
ARDUINO_CLI_VERSION="1.6.1"
ARDUINO_CLI_URL="https://github.com/arduino/arduino-cli/releases/download/v${ARDUINO_CLI_VERSION}/arduino-cli_${ARDUINO_CLI_VERSION}_Linux_64bit.tar.gz"
ARDUINO_CLI_SHA256="dfc19ec8da960ac5ab8b527a8964ce1ba9252b29bf025971c496efc3294f24c4"

if [ "$USE_SYSTEM_BIN" -eq 1 ]; then
  INSTALL_DIR="/usr/local/bin"
else
  INSTALL_DIR="$HOME/.local/bin"
  mkdir -p "$INSTALL_DIR"
  export PATH="$INSTALL_DIR:$PATH"
fi

ARDUINO_CLI="$INSTALL_DIR/arduino-cli"
version_matches() {
  local bin="$1"
  [ -x "$bin" ] && "$bin" version 2>/dev/null | grep -qE "Version:[[:space:]]+1\.6\.1([[:space:]]|\$)"
}

if ! version_matches "$ARDUINO_CLI"; then
  tmp_dir=$(mktemp -d)
  trap 'rm -rf "${tmp_dir:-}"' EXIT
  tmp_tar="$tmp_dir/arduino-cli.tar.gz"
  curl -fsSL "$ARDUINO_CLI_URL" -o "$tmp_tar"
  printf '%s  %s\n' "$ARDUINO_CLI_SHA256" "$tmp_tar" | sha256sum -c -
  tar -xzf "$tmp_tar" -C "$tmp_dir" arduino-cli
  if [ "$USE_SYSTEM_BIN" -eq 1 ]; then
    $SUDO install -m 0755 "$tmp_dir/arduino-cli" "$ARDUINO_CLI"
  else
    install -m 0755 "$tmp_dir/arduino-cli" "$ARDUINO_CLI"
  fi
  rm -rf "$tmp_dir"
  tmp_dir=""
  trap - EXIT
fi

if ! version_matches "$ARDUINO_CLI"; then
  echo "ERROR: $ARDUINO_CLI did not report expected version ${ARDUINO_CLI_VERSION}" >&2
  exit 1
fi

if [ ! -f "$HOME/.arduino15/arduino-cli.yaml" ]; then
  "$ARDUINO_CLI" config init >/dev/null
fi
"$ARDUINO_CLI" config set board_manager.additional_urls 'https://espressif.github.io/arduino-esp32/package_esp32_index.json'

cores=$("$ARDUINO_CLI" core list)
need_core_idx=0
printf '%s\n' "$cores" | grep -qE '^esp32:esp32[[:space:]]+3\.3\.12([[:space:]]|$)' || need_core_idx=1
if [ "$PROFILE" = "all" ]; then
  printf '%s\n' "$cores" | grep -qE '^arduino:avr([[:space:]]|$)' || need_core_idx=1
fi
if [ "$need_core_idx" -eq 1 ]; then
  "$ARDUINO_CLI" core update-index
  printf '%s\n' "$cores" | grep -qE '^esp32:esp32[[:space:]]+3\.3\.12([[:space:]]|$)' || "$ARDUINO_CLI" core install esp32:esp32@3.3.12
  if [ "$PROFILE" = "all" ]; then
    printf '%s\n' "$cores" | grep -qE '^arduino:avr([[:space:]]|$)' || "$ARDUINO_CLI" core install arduino:avr
  fi
fi

libs=$("$ARDUINO_CLI" lib list)
need_lib_idx=0
printf '%s\n' "$libs" | grep -q 'Adafruit GFX Library' || need_lib_idx=1
printf '%s\n' "$libs" | grep -q 'Adafruit ST7735 and ST7789 Library' || need_lib_idx=1
if [ "$need_lib_idx" -eq 1 ]; then
  "$ARDUINO_CLI" lib update-index
  printf '%s\n' "$libs" | grep -q 'Adafruit GFX Library' || "$ARDUINO_CLI" lib install 'Adafruit GFX Library'
  printf '%s\n' "$libs" | grep -q 'Adafruit ST7735 and ST7789 Library' || "$ARDUINO_CLI" lib install 'Adafruit ST7735 and ST7789 Library'
fi
