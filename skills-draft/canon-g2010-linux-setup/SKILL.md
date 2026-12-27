---
name: canon-g2010-linux-setup
description: >-
  Set up, or debug, a Canon PIXMA G2010 (and the G2000-series family) on
  Linux Mint / CUPS. Covers which driver actually prints, why the stock
  usb:// URI shows up only on every other lpinfo -v scan, why canonivec://
  must never be used for a Gutenprint queue, and how to tell "queue created"
  apart from "ink reached paper".
metadata:
  version: 1.0.11
  created: "2026-12-27"
  updated: "2026-12-28"
  sources:
    - "aaxyat gist, 'Canon PIXMA G2010 on modern macOS: printing via Gutenprint + scanning via SANE' (read 2026-12-27)"
    - "dankarization/canon-g2010-duplex README (read 2026-12-27)"
    - "noble6/canon-universal-driver docs: SUPPORTED_MODELS.md, PROTOCOL_IVEC.md, CHANGELOG 1.9.2 (read 2026-12-27)"
    - "Thai blog 'Canon Pixma G2010 on Ubuntu 20.04', which reports Linux Mint 22 plug-and-play via printer-driver-gutenprint (read 2026-12-27)"
---

# Canon PIXMA G2010 on Linux Mint

Learned setting up a Canon PIXMA G2010 (USB `04a9:183a`, serial
`B2D06B`) on Linux Mint 22.3 "Zena" with CUPS 2.4.7 on
2026-12-27.

## Verdict: which driver

| Option | Prints on a G2010? | Evidence |
|---|---|---|
| **Gutenprint 5.3.4** (`printer-driver-gutenprint`) + stock `usb` backend + `bjc-PIXMA-G3010` | **Yes - this is the path** | aaxyat gist printed a real G2010 this way; Thai blog reports Mint 22 plug-and-play |
| noble6 `canon-universal-driver` (`canon-ivec-driver`, IVEC) | **No** | Its own `canonctl detect` says "not supported yet (takes only Canon's older BJRaster3 format) - try gutenprint" |
| Canon `cnijfilter2` (`canong2020.ppd` and siblings) | **No** | dankarization README: cnijfilter2 emits PWG Raster, which the G2010 ignores |
| TurboPrint / PrintFab | Yes, but paid | Commercial |
| `Vim-01/pixma-g2010-rs` | Unproven | 0 stars |
| `9M2PJU` Canon PIXMA G-Series Tool | Not a print driver | Maintenance GUI |
| `dankarization/canon-g2010-duplex` | Adds manual duplex only | 0 stars, and it renders through Gutenprint itself |

The G2010 has **no PPD named after it** anywhere. It shares
`model="17001000"` and `parameters="PIXMA_iP4000_params"` with the whole
G1xxx/G2xxx/G3xxx family in `/usr/share/gutenprint/5.3/xml/printers/canon.xml`,
so any of those profiles renders the same page format. `bjc-PIXMA-G3010` is
the one with a public G2010 success report; `bjc-G2000-series` is the family
alternative.

Caveat: Gutenprint marks every G-series profile **EXPERIMENTAL**. Expect to
try the fallback profile once.

## The trap that costs an hour: `usb://` is intermittent

On a machine that also has the `canonivec` and `cnijbe2` backends installed,
`lpinfo -v` lists the G2010 like this:

```
scan 1:  direct canonivec://Canon/G2010%20series?serial=...&interface=1   <- no usb://
scan 2:  direct usb://Canon/G2010%20series?serial=...&interface=1
         direct canonivec://Canon/G2010%20series?serial=...
scan 3:  direct canonivec://...                                          <- no usb://
scan 4:  direct usb://...
         direct canonivec://...
```

Observed on this machine: the `usb://` line appeared on scans 2 and 4, not on
1 and 3. Most likely the stock `usb` backend competes with the other two for
the USB interface claim, but that is a hypothesis - the observation is what
matters. **A single `lpinfo -v` scan is not evidence that the printer is
absent.** Retry, or run the backend directly as root.

Never accept `canonivec://` for a Gutenprint queue. That backend injects IVEC
XML into the printer's bulk-OUT stream, which corrupts the raster data. The
script checks the queue's device URI, but the check runs after `lpadmin` has
created the queue, so the queue already exists when it happens:

- A `canonivec://` URI aborts the run with exit 1 and the message
  "error: the queue is pointing at the canonivec backend, which would inject
  IVEC XML into the print stream". The queue is left in CUPS - remove it with
  `lpadmin -x Canon_G2010_bottom`.
- Any other unexpected URI is a warning only: the script prints
  "warning: unexpected device URI, check it manually" and keeps going.

## The second trap: cnijfilter2 is already installed and still cannot print

`cnijfilter2` (from the `ppa:thierry-f/fork-michael-gruz` PPA) ships Canon's
official PPDs and its own `cnijbe2` backend, and `lpinfo -v` offers
`cnijbe2://Canon/?port=usb&serial=...` for this printer. It looks like the
obvious choice and it is not: Canon's Linux driver emits PWG Raster, which
the G2010 ignores. The job is accepted and finishes without printing.

## Fast path

```bash
# 1. Is the printer on the bus?
lsusb -d 04a9:183a

# 2. Which model ids does CUPS offer?
lpinfo -m 2>/dev/null | grep -i -E 'G2010|G2000|G3010'

# 3. Which units are on the bus, and what is each one's serial?
#    Repeat: usb:// shows up only on every other scan.
for i in 1 2 3 4; do lpinfo -v 2>/dev/null | grep -io 'usb://Canon/[^ ]*G2010[^ ]*'; echo ---; done

# 4. Create the queue and print a test page
sudo scripts/install-canon-g2010.sh --name <queue> --serial <serial>
```

Step 3 is the one that decides everything else: the serial in the URI is the
only thing that distinguishes two identical G2010 units.

## Naming the queue

The queue name is free-form. The installer takes it as `--name` (or the
`QUEUE` environment variable):

```bash
sudo scripts/install-canon-g2010.sh --name Canon_G2010_bottom --serial <serial>
sudo scripts/install-canon-g2010.sh --name Canon_G2010_top    --serial <serial>
sudo scripts/install-canon-g2010.sh --name office_desk        --serial <serial>
```

- **Name**: anything CUPS accepts, except a comma - CUPS reads a comma in a
  destination as a list of destinations, so the installer refuses it rather
  than looking up the wrong queue. Put the unit's identity in the name,
  because the name is what the print dialog and the tray icon show. If you
  give no name, the installer derives `Canon_G2010_<serial>`, which is unique
  and stable but says nothing about where the printer is.
- **Serial**: which physical unit to bind to. Required as soon as two G2010
  units are on the bus; with several units and no `--serial`, the installer
  lists the serials it found and refuses to guess, because guessing is what
  crosses the two queues.
- **Force**: `--force` allows re-pointing an existing queue at a different
  unit, or adding a second queue for a unit that already has one. Without
  it the installer refuses both, so a re-run cannot silently swap the
  printers.

`PPD_MODEL` is still at the top of the script. To switch profile, edit it
to `gutenprint.5.3://bjc-G2000-series/expert` and re-run.

## Renaming a CUPS queue

CUPS 2.4 has **no rename operation**. `lpadmin -p old -o printer-name=new`
exits 0 and silently does nothing, and there is no `cupsadmin` binary and no
rename entry point in `libcups` or `cupsd`. Renaming means delete and
recreate:

```bash
uri=$(lpstat -v "$OLD" | sed 's/^device for [^:]*: //')
lpstat -o "$OLD"          # must print nothing: the delete below kills pending jobs
lpstat -p "$NEW" >/dev/null 2>&1 && { echo "$NEW already exists; pick another name" >&2; exit 1; }
lpadmin -x "$OLD"
lpadmin -p "$NEW" -m gutenprint.5.3://bjc-PIXMA-G3010/expert \
  -o PageSize=A4 -v "$uri" -o printer-is-shared=true -E
```

Two things to check before the delete. The new name must not exist yet, or
`lpadmin -p` modifies that queue instead of creating one - and the old queue
must have no jobs in flight: the delete removes its pending jobs and aborts
the one being printed, and recreating the queue does not bring them back.
Let them finish, or cancel them with `cancel -a "$OLD"`, first.

Between the delete and the create the unit has no queue at all. If the
create fails, re-run it with the same URI (or the serial) - the URI lives
only in the shell variable above.

Read the device URI out of `lpstat -v` into a variable rather than typing the
serial: the serial is the only thing that tells the two units apart, and
copying it by hand is how the queues get crossed. Recreating the PPD with
the same driver and `-o PageSize=A4` reproduces the same defaults. What is
lost: the queue's job history and its "accepting requests since" timestamp.
Both queues on this machine were renamed this way on 2026-12-28.

## Teardown: taking a printer back out

The installer has an `--uninstall` flag that undoes a setup:

```bash
sudo scripts/install-canon-g2010.sh --uninstall --name <queue>
sudo scripts/install-canon-g2010.sh --uninstall --serial <serial>
```

It removes:

- the CUPS queue (`lpadmin -x`)
- the queue's PPD in `/etc/cups/ppd/`
- the `canon-ivec-driver` package (the noble6 IVEC driver), but only when no
  other queue still uses the IVEC backend

It leaves alone on purpose:

- `printer-driver-gutenprint`, `libgutenprint-common`, `libgutenprint9`.
  Those are shared packages and another printer on the machine may use them.
- the XFCE tray indicator, which belongs to the
  `xfce4-panel-icon-customization` skill:
  `rm ~/.config/autostart/printer-queue-indicator.desktop` and
  `rm ~/.local/bin/printer-queue-indicator`

Three things to know before running it:

- **It cancels the jobs in flight.** The teardown aborts what the queue is
  printing, so the script cancels those jobs first and prints how many. If a
  job survives the cancel, the teardown stops there instead of deleting the
  queue under a running job. A job submitted while the teardown runs can
  still be aborted by the delete: CUPS has no way to freeze a queue's job
  acceptance, so the teardown cancels, checks, and deletes in one go.
- **The IVEC driver package is machine-wide.** It goes only when no other
  queue still uses the `canonivec://` backend. A Gutenprint queue (`usb://`)
  does not need it, so removing one Gutenprint queue on a machine that has
  two of them still removes the package. When another queue does need it,
  the script keeps the package, names the queues that need it, and prints
  `sudo apt-get remove canon-ivec-driver` for that last step by hand.
- **Queue names are matched without case**, the way CUPS compares them, and
  the script uses the spelling CUPS knows. `--serial` alone is the safe
  choice when the name is not the one you remember, because the serial is
  the physical unit. Two queues can point at one unit, so with `--serial`
  alone and more than one match the script refuses and asks for `--name`.

The teardown works on the queue, not on the device, so the printer does not
have to be plugged in.

### Removing one piece by hand

```bash
sudo lpadmin -x <queue>      # the queue and, in CUPS 2.x, its PPD
ls /etc/cups/ppd/            # check for a PPD left behind
sudo apt-get remove canon-ivec-driver
```

## Verifying the result

```bash
lpstat -v Canon_G2010_bottom   # must start with usb://, never canonivec://
lpstat -p Canon_G2010_bottom -l
lpq -P Canon_G2010_bottom
lpstat -W completed -o Canon_G2010_bottom   # jobs that finished, no log needed
```

Then read the CUPS log for the filter chain:

```bash
grep -E 'Job [0-9]+\] (Started|Job completed|Unable)' /var/log/cups/error_log | tail
```

A healthy job shows `universal` -> `rastertogutenprint.5.3` ->
`/usr/lib/cups/backend/usb` and then `Job completed.` with no `Unable` line.

**That grep only finds something if CUPS logs at INFO level.** Those filter
lines are INFO, and the CUPS default is `LogLevel warn`, so on a machine that
never raised it the grep prints nothing even for a healthy job. Check first:

```bash
grep -i '^LogLevel' /etc/cups/cupsd.conf
```

`LogLevel info` (what this machine has) is enough. To raise it for one job,
set `LogLevel debug` in `/etc/cups/cupsd.conf` and `sudo systemctl restart
cups`. The log-independent check is the job list from `lpstat -W completed`
above.

**`Job completed` is not proof of paper.** It means CUPS handed the bytes to
the backend and the backend returned success. Only the user looking at the
printer confirms ink. Say "unverified" until they do.

## Persistence: there is no driver daemon

Nothing here needs a service and nothing needs re-running after a reboot:

- `canon-ivec-driver`, `printer-driver-gutenprint` and `libgutenprint-common`
  ship **zero** `.service`/`.socket`/`.timer` units. Gutenprint is a CUPS
  filter plus a PPD generator; the noble6 driver is a CUPS backend plus a CLI.
- `cups.socket` is `enabled`; `cups.service` is socket-activated. `cupsd`
  starts on the first print. `systemctl status cups` showing `inactive` right
  after boot is normal.
- The queue lives in `/etc/cups/printers.conf` and its PPD in `/etc/cups/ppd/`.
  The `usb://` URI matches by VID/PID/serial, not bus number, so it
  re-resolves after reboot without replugging.
- `/usr/lib/udev/rules.d/71-canon-ivec.rules` (from the noble6 package) sets
  `SYSTEMD_WANTS=""` for all `04a9` devices with a printer-class interface,
  which cancels the `configure-printer@usb-...` auto-queue trigger from
  `70-printers.rules`. That only suppresses *automatic* queue creation at
  plug-in time; a queue created by `lpadmin` is untouched. A second,
  identical unit plugged in later gets no queue of its own - create one with
  `lpadmin` pinned to that unit's serial, rather than waiting for
  auto-configuration.

## State on this machine (2026-12-28)

An example of the setup above, not the recipe. Two identical G2010 units are
in use: printer A (serial `B2D06B`) and printer B (serial
`20BD23`).

- Queue `Canon_G2010_bottom` -> printer A, device URI
  `usb://Canon/G2010%20series?serial=B2D06B&interface=1`.
- Queue `Canon_G2010_top` -> printer B, device URI
  `usb://Canon/G2010%20series?serial=20BD23&interface=1`, PPD
  `gutenprint.5.3://bjc-PIXMA-G3010/expert` with
  `-o PageSize=A4` (fresh Gutenprint PPDs default to Letter).
- Both queues were renamed on 2026-12-28 (`Canon_G2010` -> `Canon_G2010_bottom`,
  `Canon_G2010_b` -> `Canon_G2010_top`) by delete and recreate, because CUPS
  2.4 cannot rename a queue. Recreated PPDs report the same defaults as the
  originals: `*A4`, `*601x600dpi`, `*RGB`, `*Normal`.
- Jobs 69 (CUPS test page) and 70 (a 25 MB PDF) both completed through
  `universal` -> `rastertogutenprint.5.3` -> `usb` with no errors in
  `/var/log/cups/error_log`.
- Printer B: job 85 (CUPS test page) completed through the same chain with
  no errors.
- Printer B, job 92 (a PDF) on 2026-12-28 00:30: the backend reported
  "Finished page 1..." on the `Canon_G2010_top` queue before the user
  cancelled the job at 00:31:03. The `Unable to send data to printer` that
  follows is CUPS tearing down a cancelled job, not a separate fault. This
  is the first sign of output reaching the top unit; the user has still not
  confirmed ink on paper.
- As of 2026-12-28 00:31 neither unit is on the USB bus (`lpinfo -v` offers
  no `usb://Canon` device and `lsusb` shows no `04a9:183a`), so both queues
  sit idle and a test print will hang until a unit is plugged in.

## Two units, one model: how the queue picks the printer

The `usb://` URI matches by VID/PID/**serial**. Two identical units are
therefore told apart only by serial, and a queue whose URI names one serial
ignores the other unit completely.

**One queue per unit.** Each unit gets its own queue, pinned to its own
serial. The installer does this:

```bash
sudo scripts/install-canon-g2010.sh --name <queue> --serial <serial>
```

Or by hand:

```bash
lpadmin -p Canon_G2010_top \
  -m gutenprint.5.3://bjc-PIXMA-G3010/expert -o PageSize=A4 \
  -v "usb://Canon/G2010%20series?serial=20BD23&interface=1" -E
```

**Dropping `?serial=` does not work.** A serial-less URI
(`usb://Canon/G2010%20series?interface=1`) is accepted by `lpadmin` and the
queue starts, but the backend never resolves a device: the job hangs at
"Waiting for printer to become available", the backend process stays alive
with no device claimed, and `error_log` records only `Started backend` with
no error line. Measured on this machine (jobs 78 and 80, both hung
indefinitely). Do not suggest it as a fix.

**`Unable to send data to printer` on a serial-pinned queue.** The backend
reaches the device and then fails to write. Two causes, in order of
likelihood:

1. A stale backend from an earlier job still holds the printer's USB
   interface. The next job's backend cannot claim it and dies. The cure is
   `sudo systemctl restart cups`; killing the PID needs root, and the
   process survives `lpadmin -x` of its own queue.
2. The PPD profile. Ruled out on this machine: two different PPDs
   (`bjc-PIXMA-G3010/expert` and `bjc-G2000-series/expert`) failed
   identically.

**A first attempt that fails is normal.** A healthy unit also failed its
first attempt on this machine: `Unable to send data to printer` ->
`Job held for 300 seconds` -> `Job hold expired` -> `Job completed`. CUPS
retries the job after the hold expires. A job that ends in `Job completed`
went through the backend successfully - but see above, that is not proof of
paper.

**Do not re-run the installer without `--serial` to fix a queue.** The
installer refuses to guess when several G2010 units are on the bus: it lists
the serials it found and stops. And it refuses to re-point an existing queue
at a different unit, or to give a second queue to a unit that already has
one, unless you pass `--force`. Either way, the serial is the thing that
decides which physical printer a queue belongs to - never the position of
the queue in `lpstat` output.

## Troubleshooting

| Symptom | Check | Fix |
|---|---|---|
| Script says "No Canon G2010 found" | `lsusb -d 04a9:183a` | If absent, the printer is off or unplugged. If present, the scan missed it - re-run |
| `usb://` never appears in 8 scans | `timeout 15 /usr/lib/cups/backend/usb < /dev/null` as root | The script already falls back to this |
| Queue points at `canonivec://` | `lpstat -v <queue>` | Recreate with `usb://`; never use canonivec for Gutenprint |
| Job accepted, nothing prints | `lpq -P <queue>`, error_log | Try `gutenprint.5.3://bjc-G2000-series/expert` |
| Blank or garbled page | same | Same fallback; also check `PageSize=A4` (Gutenprint defaults to Letter) |
| Second unit of the same model prints nothing | `lpstat -v <queue>` serial vs `cat /sys/bus/usb/devices/*/serial` | Queue is pinned to the other unit's serial. Give the second unit its own queue with its own serial; dropping `?serial=` does not work (see below) |
| Installer stops with "N G2010 units are on the bus" | `lpinfo -v \| grep -io 'usb://Canon/[^ ]*G2010[^ ]*'` | Several units are connected. Re-run with `--serial <serial>` for the one you mean |
| Installer stops with "queue ... already points at serial ..." | `lpstat -v` | That queue belongs to the other unit. Use a different `--name`, or pass `--force` to move it deliberately |
| Installer stops with "still has N job(s) in flight" | `lpstat -o <queue>` | The queue is printing. Re-installing its PPD can abort those jobs. Let them finish, or `cancel -a <queue>`, then re-run |
| Teardown stops with "no queue is bound to serial ..." | `lpstat -v` | That queue is already gone, or the serial belongs to the other unit. Use `--name`, or check which unit is on the bus |
| Teardown stops with "several queues are bound to serial ..." | `lpstat -v` | Two queues point at the same unit. Pass `--name` with the one you mean |
| Teardown stops with "queue ... does not exist" | `lpstat -v` | No queue by that name. Names are matched without case, so check the spelling |
| Teardown stops with "job(s) are still queued" | `lpstat -o <queue>` | The cancel did not take. `cancel -a <queue>` by hand, wait for the queue to drain, then re-run |

## Files

- `scripts/install-canon-g2010.sh` - the working installer. Idempotent:
  re-running updates the queue instead of duplicating it, but it refuses to
  touch a queue that still has jobs in flight. Installs the
  noble6 IVEC driver as a final optional step; that step is **not** needed
  for printing and its own docs say it cannot print on a G2010.
  `--uninstall` is the way back out: it removes the queue and its PPD, takes
  the IVEC package with it when no other queue needs it, and leaves the
  shared Gutenprint packages alone.
