#!/bin/bash
# Set up a Canon PIXMA G2010 on Linux Mint.
#
# Run it as root:
#     sudo scripts/install-canon-g2010.sh --name <queue> --serial <serial>
#
# To take a printer back out instead of setting it up:
#     sudo scripts/install-canon-g2010.sh --uninstall --name <queue>
#
# --name and --serial are optional when there is only one G2010 on the bus.
# With two or more identical units on the bus, --serial is required: the
# serial is the only thing that tells them apart. --name defaults to
# Canon_G2010_<serial>. See --help for the full list.
#
# What this does, in order:
#   1. Makes sure Gutenprint is installed (it already is on this machine).
#   2. Finds the G2010 units on USB and picks one by serial.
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
# instead of duplicating it. The one thing it refuses to do silently is
# re-point a queue at a different unit - that needs --force.
#
# --uninstall is the way back out: it deletes the queue and its PPD. It
# also removes the canon-ivec-driver package, but only when no other queue
# still uses the IVEC backend, because that package is machine wide. The
# shared Gutenprint packages always stay, because other printers on this
# machine may use them.

set -euo pipefail
export LC_ALL=C LANG=C

DEB_URL="https://github.com/noble6/canon-universal-driver/releases/download/v1.9.3/canon-ivec-driver_1.9.3_amd64.deb"
DEB_SHA256="11c848daf8b2dbf5d0ad607cb60ed76e55ff0847aebc85884b6c8217c7947b7d"

QUEUE="${QUEUE:-}"
SERIAL="${SERIAL:-}"
FORCE=0
UNINSTALL=0
PPD_MODEL="gutenprint.5.3://bjc-PIXMA-G3010/expert"
TESTPAGE="/usr/share/cups/data/testprint"

say() { printf '\n=== %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<'EOF'
usage: install-canon-g2010.sh [--name <queue>] [--serial <serial>] [--force]
                               [--uninstall]

  --name    CUPS queue name to create or update. Must not contain a comma.
            Default: Canon_G2010_<serial> of the selected unit.
  --serial  Serial of the unit to bind the queue to. Required when more
            than one G2010 is on the USB bus, because two identical units
            are told apart only by serial.
  --force   Allow re-pointing an existing queue at a different unit.
  --uninstall
            Remove the printer instead of setting it up: deletes the CUPS
            queue and its PPD. The canon-ivec-driver package goes too, but
            only when no other queue still uses the IVEC backend. The
            shared Gutenprint packages are left alone. Jobs in flight are
            cancelled first, and the teardown stops if any survive. Needs
            --name or --serial to pick the queue.

QUEUE and SERIAL may also be given as environment variables.
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --name)   QUEUE="${2:-}"; shift 2 ;;
        --serial) SERIAL="${2:-}"; shift 2 ;;
        --force)  FORCE=1; shift ;;
        --uninstall) UNINSTALL=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; die "unknown argument: $1" ;;
    esac
done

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

# Teardown: remove the CUPS queue, its PPD and the Canon IVEC driver
# package. The shared Gutenprint packages stay, because other printers on
# this machine may use them. This works on the queue, not on the device,
# so the printer does not have to be plugged in.
# Count the jobs queued on a queue. A query that fails is an error, not an
# empty queue: if CUPS cannot be reached, the teardown must not assume
# there is nothing to cancel.
count_jobs() {
    local out
    out=$(lpstat -o "$1" 2>/dev/null) || die "could not read the jobs on $1; stopping here"
    if [ -z "$out" ]; then
        printf '0\n'
        return 0
    fi
    printf '%s\n' "$out" | grep -c . || true
}

# Remove the IVEC package and record what happened in ivec_state.
remove_ivec_package() {
    if apt-get remove -y canon-ivec-driver; then
        echo "ok: canon-ivec-driver removed"
        ivec_state="removed"
    else
        echo "error: apt-get remove canon-ivec-driver failed; remove it by hand"
        ivec_state="failed"
    fi
}

uninstall_printer() {
    say "Step 1: Finding the queue to remove"

    if [ -z "$QUEUE" ] && [ -z "$SERIAL" ]; then
        usage >&2
        die "uninstall needs --name <queue> or --serial <serial> so the right queue is removed"
    fi

    # CUPS reads a comma in a destination as a list of destinations.
    case "$QUEUE" in
        *,*) die "queue name must not contain a comma: $QUEUE" ;;
    esac

    # lpstat -v prints one line per queue: "device for <queue>: <uri>".
    lpstat -v 2>/dev/null | sed -e 's/^device for //' -e 's/: \(.*\)$/\t\1/' > "$tmp/queues"

    # lpstat -p prints the queue names CUPS knows about.
    lpstat -p 2>/dev/null | awk '$1 == "printer" { print $2 }' > "$tmp/printer_names"

    target=""
    if [ -n "$SERIAL" ]; then
        # The serial is the physical unit, so it picks the queue even when
        # the name is not what the user remembers. Two queues can point at
        # one unit, so collect every match and refuse to guess.
        : > "$tmp/serial_matches"
        while IFS=$'\t' read -r qname quri; do
            [ -n "$qname" ] || continue
            # Only a Canon device has a Canon serial. A queue on another
            # printer that happens to carry the same value is not this
            # printer.
            case "$quri" in
                *"/Canon/"*) ;;
                *) continue ;;
            esac
            qserial=$(printf '%s\n' "$quri" | sed -n 's/.*[?&]serial=\([^&]*\).*/\1/p')
            [ "$qserial" = "$SERIAL" ] || continue
            printf '%s\n' "$qname" >> "$tmp/serial_matches"
        done < "$tmp/queues"

        match_count=$(grep -c . "$tmp/serial_matches" || true)
        case "${match_count:-0}" in ''|*[!0-9]*) match_count=0 ;; esac
        if [ "$match_count" -eq 0 ]; then
            die "no queue is bound to serial $SERIAL; run 'lpstat -v' to see the queues"
        fi
        if [ -n "$QUEUE" ]; then
            # CUPS compares queue names without case. The name goes through
            # the environment, not an awk -v assignment, because awk reads
            # backslash escapes in those and would match another name.
            target=$(WANT="$QUEUE" awk 'tolower($0) == tolower(ENVIRON["WANT"]) { print; exit }' "$tmp/serial_matches")
            [ -n "$target" ] || die "--name $QUEUE is not bound to serial $SERIAL; the queues for that serial are: $(tr '\n' ' ' < "$tmp/serial_matches")"
        elif [ "$match_count" -gt 1 ]; then
            die "several queues are bound to serial $SERIAL ($(tr '\n' ' ' < "$tmp/serial_matches")); pick one with --name"
        else
            target=$(head -n 1 "$tmp/serial_matches")
        fi
    else
        # CUPS compares queue names without case, so take the spelling
        # CUPS uses. A PPD path built from the typed spelling would miss
        # the real file.
        target=$(WANT="$QUEUE" awk 'tolower($0) == tolower(ENVIRON["WANT"]) { print; exit }' "$tmp/printer_names")
        if [ -z "$target" ]; then
            target=$(WANT="$QUEUE" awk -F'\t' 'tolower($1) == tolower(ENVIRON["WANT"]) { print $1; exit }' "$tmp/queues")
        fi
        [ -n "$target" ] || die "queue $QUEUE does not exist; run 'lpstat -v' to see the queues"
    fi

    # The name ends up in a path, so keep it to the characters CUPS allows
    # in a destination name. No slash means no way out of the PPD directory.
    case "$target" in
        *[!A-Za-z0-9_.-]*) die "queue name has characters that are not allowed in a CUPS destination name: $target" ;;
    esac

    echo "ok: removing queue $target"

    say "Step 2: Removing the queue and its PPD"
    # Jobs in flight are aborted by the delete, so cancel them first and say
    # so instead of letting them die quietly. If a job survives the cancel,
    # stop: deleting the queue under a running job aborts it, and the user
    # is not there to see that happen.
    active_jobs=$(count_jobs "$target")
    case "${active_jobs:-0}" in ''|*[!0-9]*) active_jobs=0 ;; esac
    if [ "$active_jobs" -gt 0 ]; then
        echo "cancelling $active_jobs job(s) in flight on $target; the teardown aborts them"
        cancel -a "$target" || die "cancel -a $target failed; stopping here so no job is aborted by the queue delete"
        # CUPS cancels in the background, so give it a moment and look again.
        remaining="$active_jobs"
        tries=1
        while [ "$tries" -le 5 ] && [ "$remaining" -gt 0 ]; do
            sleep 1
            remaining=$(count_jobs "$target")
            case "${remaining:-0}" in ''|*[!0-9]*) remaining=0 ;; esac
            tries=$((tries + 1))
        done
        [ "$remaining" -eq 0 ] || die "$remaining job(s) are still queued on $target; stopping here so no job is aborted by the queue delete"
    fi

    lpadmin -x "$target" || die "lpadmin -x $target failed"
    echo "ok: queue $target removed"

    # CUPS 2.x removes the PPD with the queue. Check, because a PPD left
    # behind is what makes a removed queue look like it is still there.
    ppd="/etc/cups/ppd/$target.ppd"
    if [ -f "$ppd" ]; then
        rm -f "$ppd" || die "could not remove $ppd"
        echo "ok: removed $ppd"
    fi

    say "Step 3: Removing the Canon IVEC driver package"
    # The package is machine wide. Only a queue that uses the IVEC backend
    # needs it; a Gutenprint queue (usb://) does not.
    ivec_state="absent"
    # Read the queue list again: a queue created or repointed since step 1
    # would change the decision below.
    lpstat -v 2>/dev/null | sed -e 's/^device for //' -e 's/: \(.*\)$/\t\1/' > "$tmp/queues"
    # Read the package state. "not installed" and "could not ask" are
    # different answers, and so is "installed but not cleanly". dpkg-query
    # says "no packages found matching" on stderr when the package was
    # never in the database, and says nothing at all when the query itself
    # failed.
    ivec_status=$(dpkg-query -W -f='${Status}' canon-ivec-driver 2>"$tmp/ivec_err") || true
    ivec_err=$(cat "$tmp/ivec_err" 2>/dev/null || true)
    case "$ivec_status" in
        "install ok installed")
            dependents=$(SKIP="$target" awk -F'\t' '$1 != ENVIRON["SKIP"] && $2 ~ /^canonivec:\/\// { print $1 }' "$tmp/queues")
            if [ -n "$dependents" ]; then
                echo "kept: canon-ivec-driver is still needed by these queues:"
                printf '         %s\n' $dependents
                echo "         remove it by hand with: sudo apt-get remove canon-ivec-driver"
                ivec_state="kept"
            else
                remove_ivec_package
            fi
            ;;
        "")
            case "$ivec_err" in
                *"no packages found matching"*)
                    echo "note: canon-ivec-driver is not installed, nothing to remove there"
                    ;;
                *)
                    die "could not read the state of canon-ivec-driver; the queue and its PPD are gone, but the package was left alone. Check it by hand with: dpkg-query -W -f='\${Status}' canon-ivec-driver"
                    ;;
            esac
            ;;
        *"not-installed"* | "deinstall ok"*)
            echo "note: canon-ivec-driver is not installed, nothing to remove there"
            ;;
        *)
            # Installed but not in a clean state, for example half
            # configured. It is still there, so let apt take it.
            echo "note: canon-ivec-driver is in an odd state ($ivec_status); trying to remove it"
            remove_ivec_package
            ;;
    esac

    say "Done"
    cat <<EOF
Removed:
  queue     $target
  PPD       /etc/cups/ppd/$target.ppd (if it was there)
EOF
    if [ "$ivec_state" = "removed" ]; then
        echo "  package   canon-ivec-driver"
    fi
    cat <<EOF

Left alone on purpose:
  printer-driver-gutenprint, libgutenprint-common, libgutenprint9
  (shared packages, other printers may use them)
EOF
    if [ "$ivec_state" = "kept" ]; then
        echo "  package   canon-ivec-driver (another queue still uses the IVEC backend)"
    fi
    cat <<EOF

The XFCE tray indicator is a separate piece:
  rm $HOME/.config/autostart/printer-queue-indicator.desktop
  rm $HOME/.local/bin/printer-queue-indicator
EOF
    if [ "$ivec_state" = "failed" ]; then
        echo
        echo "warning: the queue is gone, but canon-ivec-driver is still installed"
        return 1
    fi
    return 0
}

[ "$(id -u)" -eq 0 ] || die "run this with sudo: sudo $0"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

if [ "$UNINSTALL" -eq 1 ]; then
    for tool in lpadmin lpstat cancel dpkg-query apt-get; do
        command -v "$tool" >/dev/null 2>&1 || die "missing required command: $tool"
    done
    uninstall_printer
    exit $?
fi

for tool in curl sha256sum lpadmin lpinfo lpstat; do
    command -v "$tool" >/dev/null 2>&1 || die "missing required command: $tool"
done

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
uris=""
attempt=1
while [ "$attempt" -le 8 ]; do
    uris=$(lpinfo -v 2>/dev/null | grep -io 'usb://Canon/[^ ]*G2010[^ ]*' | sort -u || true)
    if [ -n "$uris" ]; then
        echo "ok: found $(printf '%s\n' "$uris" | wc -l | tr -d ' ') USB URI(s) (scan $attempt)"
        break
    fi
    echo "attempt $attempt: usb:// URI not listed yet, retrying in 2s"
    attempt=$((attempt + 1))
    sleep 2
done

if [ -z "$uris" ]; then
    # Fallback: run the usb backend directly. As root it can see the device
    # even when cupsd's own backend instance lost the claim race.
    echo "retrying with the usb backend directly"
    uris=$(timeout 15 /usr/lib/cups/backend/usb < /dev/null 2>/dev/null \
        | grep -io 'usb://Canon/[^ ]*G2010[^ ]*' | sort -u || true)
fi

if [ -z "$uris" ]; then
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
    echo "    sudo $0 --name <queue> --serial <serial>"
    echo
    echo "The IVEC driver (step 5) still gets installed without the printer, so"
    echo "the rest of this script runs either way."
    say "IVEC driver install (this part does not need the printer)"
    install_ivec
    die "the printer was not found on USB, so the queue was not created"
fi

say "Step 3: Choosing the unit and creating the CUPS queue"

# One line per unit: "<serial> <uri>". Two identical units are told apart
# only by serial, so an arbitrary pick would cross them.
units_file="$tmp/units"
: > "$units_file"
for u in $uris; do
    s=$(printf '%s\n' "$u" | sed -n 's/.*[?&]serial=\([^&]*\).*/\1/p')
    [ -n "$s" ] || continue
    grep -q "^$s " "$units_file" || printf '%s %s\n' "$s" "$u" >> "$units_file"
done
unit_count=$(wc -l < "$units_file" | tr -d ' ')

echo "G2010 units on the bus:"
while read -r s u; do echo "  serial $s"; done < "$units_file"

if [ -n "$SERIAL" ]; then
    uri=$(awk -v want="$SERIAL" '$1 == want { print $2; exit }' "$units_file")
    [ -n "$uri" ] || die "no G2010 with serial $SERIAL is on the USB bus right now"
    echo "ok: using the unit with serial $SERIAL"
elif [ "$unit_count" -eq 1 ]; then
    uri=$(awk 'NR == 1 { print $2 }' "$units_file")
    echo "ok: exactly one G2010 on the bus"
else
    echo "error: $unit_count G2010 units are on the bus and --serial was not given."
    echo "       They are the same model, so the serial is the only thing that"
    echo "       tells them apart. Pick one and re-run:"
    while read -r s u; do echo "         --serial $s"; done < "$units_file"
    die "refusing to guess which unit to set up"
fi

new_serial=$(printf '%s\n' "$uri" | sed -n 's/.*[?&]serial=\([^&]*\).*/\1/p')
if [ -z "$QUEUE" ]; then
    QUEUE="Canon_G2010_$new_serial"
    echo "no --name given, using the derived queue name: $QUEUE"
fi

# CUPS reads a comma in a destination as a list of destinations, so
# lpstat -v "a,b" looks up two queues and finds neither. Refuse the name
# instead of letting a failed lookup pass for "this queue does not exist".
case "$QUEUE" in
    *,*) die "queue name must not contain a comma: $QUEUE" ;;
esac

# Guard against crossing the two units: an existing queue must not be
# re-pointed at the other unit, and two queues must not end up on one unit.
existing_uri=$(lpstat -v "$QUEUE" 2>/dev/null | sed -n 's/^device for [^:]*: //p' | head -n 1 || true)
if [ -n "$existing_uri" ]; then
    existing_serial=$(printf '%s\n' "$existing_uri" | sed -n 's/.*[?&]serial=\([^&]*\).*/\1/p')
    if [ "$existing_serial" != "$new_serial" ]; then
        [ "$FORCE" -eq 1 ] \
            || die "queue $QUEUE already points at serial $existing_serial, not $new_serial; use --force to re-point it"
        echo "warning: re-pointing queue $QUEUE from serial $existing_serial to $new_serial (--force)"
    else
        echo "ok: queue $QUEUE already points at serial $new_serial, updating it in place"
    fi
fi

# Compare each queue's serial exactly and its name without case, instead
# of grepping the URI text: one serial can be the prefix of another, and
# CUPS treats queue names case-insensitively.
queue_lower=$(printf '%s' "$QUEUE" | tr 'A-Z' 'a-z')
other_queue=""
lpstat -v 2>/dev/null | sed -e 's/^device for //' -e 's/: \(.*\)$/\t\1/' > "$tmp/queues"
while IFS=$'\t' read -r qname quri; do
    [ -n "$qname" ] || continue
    qserial=$(printf '%s\n' "$quri" | sed -n 's/.*[?&]serial=\([^&]*\).*/\1/p')
    [ "$qserial" = "$new_serial" ] || continue
    if [ "$(printf '%s' "$qname" | tr 'A-Z' 'a-z')" = "$queue_lower" ]; then
        continue
    fi
    other_queue="$qname"
    break
done < "$tmp/queues"
if [ -n "$other_queue" ]; then
    [ "$FORCE" -eq 1 ] \
        || die "queue $other_queue already points at serial $new_serial; use --force to point $QUEUE at the same unit"
    echo "warning: queue $other_queue also points at serial $new_serial (--force)"
fi

# Do not touch a queue that is printing. Re-installing the PPD of a queue
# that still has jobs in flight can cancel or abort them, so let them
# finish first.
active_jobs=$(lpstat -o "$QUEUE" 2>/dev/null | grep -c . || true)
case "${active_jobs:-0}" in ''|*[!0-9]*) active_jobs=0 ;; esac
if [ "$active_jobs" -gt 0 ]; then
    die "queue $QUEUE still has $active_jobs job(s) in flight; re-installing its PPD can abort them. Let them finish (lpstat -o $QUEUE) or cancel them (cancel -a $QUEUE), then re-run"
fi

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
Queue: $QUEUE
Bound to serial: $new_serial
Device URI: $uri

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
  remove everything      sudo scripts/install-canon-g2010.sh --uninstall --name $QUEUE

Printing is not verified until a page actually comes out of the G2010.
EOF
