# XY motor analysis, 2026-12-03 (Kraken V2 vs Excit3D MAX)

Decision (Matthew): **keep the four Kraken V2 (LDO-42STH60-3004AH).** The full analysis,
model scripts and interactive page are in
`3d-printing-research/hardware/stepper-shootout-2026-12/`.

These are model estimates. The only measurement is AUTO_SPEED: 78k at 1,730 mm/s.
- **Above 1,000 mm/s works.** Modelled worst-direction acceleration, 279 g Hammerhead, gantry estimated at 900 g, 60% of model torque:

  | Speed (mm/s) | 1,000 | 1,200 | 1,730 | 2,000 |
  |---|---|---|---|---|
  | Accel (k mm/s²) | 66 | 55 | 38 | 33 |

- **Above about 800 mm/s the Krakens are voltage-limited, not current-limited.**
  - Raising run_current past 2.8 A, or changing drivers, adds nothing.
  - A higher bus voltage (56 V) adds about 17%. Check the board and capacitor ratings first.
- **The Excit3D MAX only wins above about 950 mm/s, on long travel moves.**
  - It works on the current 0.075 Ω sense resistors (3.06 A max): 61k vs 38k at 1,730 mm/s.
  - That's not worth a four-motor swap.
- **The shaper's recommended max accel (Y MZV about 20k) is a print-quality threshold, not a motion limit.**
  - Travel can use higher acceleration, which is where the motor headroom is usable.
  - Set travel acceleration in the slicer separately from print acceleration, around 40–50k.
- **The XY motors are water-cooled, so heat is not a factor.** Motor thermistors peaked at 27–49 °C on 2026-11-30.
