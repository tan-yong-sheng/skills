#!/bin/bash
# Set up a Canon PIXMA G2010 on Linux Mint.
#
# Run it as root:
#     sudo /tmp/install-canon-g2010.sh
#
# What this does, in order:
#   1. Makes sure Gutenprint is installed (it already is on this machine).
#   2. Finds the G2010 on USB.
#   3. Creates the CUPS queue that actually prints: Gutenprint with the
#      "Canon PIXMA G3010" profile. The G2010
#      and the G3010 share the same print engine and the same BJRaster3
#      (BJ Raster 3) page format, so the G3010 profile is the correct one.
#      PageSize=A4 is set because Gutenprint defaults to Letter.
#   4. Prints one test page so the result is visible.
#   5. Installs the noble6 canon-universal-driver (canon-ivec-driver)
#      v1.9.3, which adds the canonctl CLI and IVEC profiles for 166 other
#      Canon models.
#
# Honest note on step 4: the IVEC driver will NOT print on a G2010. It only
# ever emits PWG Raster page data, while the G2010 accepts Canon's older
# BJRaster3 format, so jobs would be accepted and finish without printing
# a single page. Upstream says the same and refuses the printer outright.
# It is installed here for its CLI, its other model profiles and its
# maintenance backend, not for printing on this printer.
#
# Re-running this script is safe: every step updates the existing state
# instead of duplicating it.

set -euo pipefail
export LC_ALL=C LANG=C

DEB_URL="https://github.com/noble6/canon-universal-driver/releases/download/v1.9.3/canon-ivec-driver_1.9.3_amd64.deb"
DEB_SHA256="11c848daf8b2dbf5d0ad607cb60ed76e55ff0847aebc85884b6c8217c7947b7d"

QUEUE="Canon_G2010"
PPD_MODEL="gutenprint.5.3://bjc-PIXMA-G3010/expert"
TESTPAGE="/usr/share/cups/data/testprint"

say() { printf '\n=== %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

# The IVEC driver is optional: it cannot print on the G2010, it is here for
# its CLI and its other model profiles. So a failure to install it is a
# warning, not a reason to fail the whole run - by the time this runs the
# queue that prints is already set up.
install_ivec() {
    if ! curl -fsSL -o "$tmp/canon-ivec-driver.deb" "$DEB_URL"; then
        echo "warning: could not download the IVEC driver, skipping it"
        echo "         url: $DEB_URL"
        return 0
    fi
    if ! echo "$DEB_SHA256  $tmp/canon-ivec-driver.deb" | sha256sum -c - >/dev/null 2>&1; then
        echo "warning: IVEC driver checksum mismatch, refusing to install it"
        return 0
    fi
    if ! apt-get install -y "$tmp/canon-ivec-driver.deb"; then
        echo "warning: the IVEC driver failed to install"
        echo "         the Gutenprint queue does not need it"
        return 0
    fi
    echo "ok: IVEC driver installed"
    if command -v canonctl >/dev/null 2>&1; then
        canonctl detect || true
        canonctl doctor || true
    fi
}

[ "$(id -u)" -eq 0 ] || die "run this with sudo: sudo $0"

for tool in curl sha256sum lpadmin lpinfo lpstat; do
    command -v "$tool" >/dev/null 2>&1 || die "missing required command: $tool"
done

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

say "Step 1: Gutenprint driver (this is the one that prints)"
if lpinfo -m 2>/dev/null | grep -q 'bjc-PIXMA-G3010'; then
    echo "ok: the bjc-PIXMA-G3010 profile is available"
else
    echo "installing printer-driver-gutenprint"
    apt-get install -y printer-driver-gutenprint
    lpinfo -m 2>/dev/null | grep -q 'bjc-PIXMA-G3010' \
        || die "bjc-PIXMA-G3010 is still not offered by CUPS"
fi

say "Step 2: Looking for the G2010 on USB"
# The stock CUPS "usb" backend lists the G2010 on only about every other
# lpinfo -v scan (observed on this machine: scans 2 and 4 showed it, 1 and 3
# did not), most likely because it competes with the canonivec and cnijbe2
# backends for the USB interface. So a single scan often shows only the
# other two URIs. Retry instead of treating one empty scan as
# "printer not connected".
#
# Only the stock "usb://" URI is accepted. The "canonivec://" URI must never
# be used for a Gutenprint queue: the canonivec backend injects IVEC XML
# into the printer's data stream.
uri=""
attempt=1
while [ "$attempt" -le 8 ]; do
    uri=$(lpinfo -v 2>/dev/null | grep -i 'usb://Canon/.*G2010' | grep -o 'usb://[^ ]*' | head -n 1 || true)
    if [ -n "$uri" ]; then
        echo "ok: found $uri (scan $attempt)"
        break
    fi
    echo "attempt $attempt: usb:// URI not listed yet, retrying in 2s"
    attempt=$((attempt + 1))
    sleep 2
done

if [ -z "$uri" ]; then
    # Fallback: run the usb backend directly. As root it can see the device
    # even when cupsd's own backend instance lost the claim race.
    echo "retrying with the usb backend directly"
    uri=$(timeout 15 /usr/lib/cups/backend/usb < /dev/null 2>/dev/null \
        | grep -i 'usb://.*G2010' | grep -o 'usb://[^ ]*' | head -n 1 || true)
fi

if [ -z "$uri" ]; then
    echo "No Canon G2010 found on USB right now, so no queue was created."
    echo
    if command -v lsusb >/dev/null 2>&1; then
        if lsusb -d 04a9:183a > /dev/null 2>&1; then
            echo "The printer IS plugged in (USB 04a9:183a found), but CUPS did not"
            echo "list a usb:// URI for it. See the diagnostics above."
        else
            echo "The printer is NOT visible on the USB bus at all."
        fi
    else
        echo "lsusb is not installed, so the USB bus cannot be checked."
    fi
    echo
    echo "Next: switch the printer on, wait about ten seconds, then"
    echo "run this same script again:"
    echo "    sudo $0"
    echo
    echo "The IVEC driver (step 5) still gets installed without the printer, so"
    echo "the rest of this script runs either way."
    say "IVEC driver install (this part does not need the printer)"
    install_ivec
    die "the printer was not found on USB, so the queue was not created"
fi

say "Step 3: Creating the CUPS queue $QUEUE"
lpadmin -p "$QUEUE" -E \
    -v "$uri" \
    -m "$PPD_MODEL" \
    -o PageSize=A4 \
    -D "Canon PIXMA G2010" \
    -L "USB"
echo "ok: queue created (driver Gutenprint bjc-PIXMA-G3010, PageSize=A4)"
lpstat -p "$QUEUE" -l 2>/dev/null | head -n 3 || true
queue_uri=$(lpstat -v "$QUEUE" 2>/dev/null | sed -n 's/^device for [^:]*: //p' | head -n 1 || true)
echo "queue device URI: ${queue_uri:-unknown}"
case "$queue_uri" in
    canonivec://*)
        die "the queue is pointing at the canonivec backend, which would inject IVEC XML into the print stream"
        ;;
    usb://*)
        echo "ok: the queue uses the stock usb backend"
        ;;
    *)
        echo "warning: unexpected device URI, check it manually"
        ;;
esac

say "Step 4: Printing a test page"
if [ -f "$TESTPAGE" ]; then
    if lp -d "$QUEUE" "$TESTPAGE"; then
        echo "ok: test page sent to the printer"
    else
        echo "warning: the test page was not accepted, check: lpstat -p $QUEUE"
    fi
else
    echo "no CUPS test page found, sending a short text file instead"
    lp -d "$QUEUE" /etc/hostname || true
fi

say "Step 5: Installing the Canon IVEC driver v1.9.3 (noble6)"
echo "note: this driver will not print on the G2010 (PWG Raster vs BJRaster3)."
echo "      it adds the canonctl CLI and IVEC profiles for other Canon models."
install_ivec

say "Done"
cat <<EOF
What to do next:
  print a test page      lp -d $QUEUE $TESTPAGE
  make it the default    lpadmin -d $QUEUE
  check the queue        lpstat -p $QUEUE -l
  scanning (SANE)        scanimage -L
                         then: scanimage -d 'pixma:04A9183A_<SERIAL>' --format=png > scan.png
  nozzle check / clean   use the buttons on the printer itself.
                         canonctl maintenance only works on IVEC queues, and this
                         queue runs Gutenprint, so canonctl nozzle/clean will not
                         work here.
  remove everything      lpadmin -x $QUEUE
                         apt-get remove canon-ivec-driver

Printing is not verified until a page actually comes out of the G2010.
EOF
