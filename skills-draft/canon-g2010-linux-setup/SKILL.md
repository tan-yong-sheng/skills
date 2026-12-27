---
name: canon-g2010-linux-setup
description: >-
  Set up, or debug, a Canon PIXMA G2010 (and the G2000-series family) on
  Linux Mint / CUPS. Covers which driver actually prints, why the stock
  usb:// URI shows up only on every other lpinfo -v scan, why canonivec://
  must never be used for a Gutenprint queue, and how to tell "queue created"
  apart from "ink reached paper".
metadata:
  version: 1.0.2
  created: "2026-12-27"
  updated: "2026-12-27"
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
  `lpadmin -x Canon_G2010`.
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

# 3. What URIs are visible right now? (repeat; usb:// is intermittent)
for i in 1 2 3 4; do lpinfo -v 2>/dev/null | grep G2010; echo ---; done

# 4. Create the queue and print a test page
sudo scripts/install-canon-g2010.sh
```

The script's two knobs are at the top:

```bash
QUEUE="Canon_G2010"
PPD_MODEL="gutenprint.5.3://bjc-PIXMA-G3010/expert"
```

`Canon_G2010` is just the queue name this machine ended up with; rename it
freely. To switch profile, edit `PPD_MODEL` to
`gutenprint.5.3://bjc-G2000-series/expert` and re-run.

## Verifying the result

```bash
lpstat -v Canon_G2010          # must start with usb://, never canonivec://
lpstat -p Canon_G2010 -l
lpq -P Canon_G2010
lpstat -W completed -o Canon_G2010   # jobs that finished, no log needed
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
  plug-in time; a queue created by `lpadmin` is untouched.

## State on this machine (2026-12-27)

- Queue `Canon_G2010` exists, device URI
  `usb://Canon/G2010%20series?serial=...&interface=1`, created by `root`.
- Jobs 69 (CUPS test page) and 70 (a 25 MB PDF) both completed through
  `universal` -> `rastertogutenprint.5.3` -> `usb` with no errors in
  `/var/log/cups/error_log`.
- **Paper output not yet confirmed by the user.** Treat printing as
  unverified.

## Troubleshooting

| Symptom | Check | Fix |
|---|---|---|
| Script says "No Canon G2010 found" | `lsusb -d 04a9:183a` | If absent, the printer is off or unplugged. If present, the scan missed it - re-run |
| `usb://` never appears in 8 scans | `timeout 15 /usr/lib/cups/backend/usb < /dev/null` as root | The script already falls back to this |
| Queue points at `canonivec://` | `lpstat -v <queue>` | Recreate with `usb://`; never use canonivec for Gutenprint |
| Job accepted, nothing prints | `lpq -P <queue>`, error_log | Try `gutenprint.5.3://bjc-G2000-series/expert` |
| Blank or garbled page | same | Same fallback; also check `PageSize=A4` (Gutenprint defaults to Letter) |

## Files

- `scripts/install-canon-g2010.sh` - the working installer. Idempotent:
  re-running updates the queue instead of duplicating it. Installs the
  noble6 IVEC driver as a final optional step; that step is **not** needed
  for printing and its own docs say it cannot print on a G2010.
