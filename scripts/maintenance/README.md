# Rat Race add-on maintenance

The [Doomcube fleet registry](https://github.com/matthewj301/doomcube/tree/25cfcc366cff58ec771cd36b4c102cf1ea79852b/scripts/fleet/patches)
owns the source patches and tests. Follow the current registry on main for
future maintenance. This deployment uses the manifest at `25cfcc3`, targets
`vcore3-hh` and `vcore3-screen`. The original local source snapshot is
preserved at Rat Race `55b721e`. Do not fork a second active patch stack.
Keep both add-ons excluded from bulk updates until the checks pass on a
reviewed upstream commit and the behavior is validated.

Happy Hare runs at `8a8ec981`, including the fleet lane cleanup after the
gate validation patch. KlipperScreen runs at `ffe49d1a`. From the master
checkout, run the following against the private patch cache.

```sh
python3 -B scripts/fleet/patches/check.py --cache "$CACHE" --test --target vcore3-hh --target vcore3-screen
```

In push mode, the gate handler checks positive IDs against current Spoolman
inventory through the paired Moonraker component before saving an edit.
A missing or stale reply, invalid ownership, archived spool or unavailable
inventory blocks assignment. Clears and filament-only edits still work
offline. Pending IDs are checked again on consumption. The bridge also
checks the later write independently. The two checks do not lock inventory
across machines. If a write conflicts, inspect both maps before retrying.

KlipperScreen resolves the configured devices each time and skips empty
power requests. The monitor verifies its active link, revision, file digest
and updater exclusion.

## Activation and rollback

Back up the repositories, variables, Moonraker database, current MMU state
and spool ownership. Confirm a cold, idle printer with no queued jobs before
changing branches and again before each service restart. Use clean local
branches. Load the two Happy Hare files together, restarting Moonraker first,
then the Kalico service. Restart KlipperScreen after a screen source change.
Verify service logs, active commands, assignments, temperatures, saved state
and MMU mode against the backup. Leave the persisted variables in place.

To roll back, switch the add-on checkouts to their recorded earlier refs
(`70d73c60` and `1ad01a13` for the pre-validation baseline) and repeat the reload and
verification sequence. Restore the screen updater through a reviewed config
commit only after returning to a supported upstream screen branch.
