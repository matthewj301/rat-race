# Rat Race add-on maintenance

These patches are source artifacts. Kalico does not include them as macros.
Keep both checkouts out of Moonraker bulk updates until equivalent behavior
passes the tests below. A stock update can silently remove these checks.

## Reproduce in clean checkouts

For Happy Hare v3 start at upstream `d5cce9f9`. Apply the fleet master
(Doomcube `29f2d10`, `scripts/fleet/spoolman`) patches `happy-hare-v3.patch`
and `happy-hare-v3-gates.patch` in that order. This is the local `70d73c60`
baseline. Then apply `happy-hare-v3-validation.patch` here to reproduce
`84c0f666`. Use `git apply --check` before each `git apply`.

In push mode, the gate handler checks positive IDs against current Spoolman
inventory through the paired Moonraker component before saving an edit.
A missing or stale reply, invalid ownership, archived spool or unavailable
inventory blocks assignment. Clears and filament-only edits still work
offline. Pending IDs are checked again on consumption. The bridge also
checks the later write independently. The two checks do not lock inventory
across machines. If a write conflicts, inspect both maps before retrying.

For KlipperScreen Happy Hare Edition apply `power.patch` to `1ad01a13` to
reproduce `ffe49d1a`. Power device discovery runs on each transition. A
transition with no matching devices sends no power request.

Run these checks with paths to the target source trees. They operate on
fixtures and do not require a printer or live inventory.

```sh
python3 -B verify_gate_edits.py "$HH/extras/mmu/mmu.py" "$KALICO/klippy/gcode.py"
python3 -B verify_spool_guards.py "$HH" "$KALICO/klippy/gcode.py"
python3 -B verify_power.py "$SCREEN"
```

## Activation and rollback

Back up the repositories, variables, Moonraker database, current MMU state
and spool ownership. Confirm a cold, idle printer with no queued jobs before
changing branches and again before each service restart. Use clean local
branches. Load the two Happy Hare files together, restarting Moonraker first,
then the Kalico service. Restart KlipperScreen after a screen source change.
Verify service logs, active commands, assignments, temperatures, saved state
and MMU mode against the backup. Leave the persisted variables in place.

To roll back, switch the add-on checkouts to their recorded earlier refs
(`70d73c60` and `1ad01a13` for this deployment) and repeat the reload and
verification sequence. Restore the screen updater through a reviewed config
commit only after returning to a supported upstream screen branch.
