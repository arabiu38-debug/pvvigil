# Limitations

Written before the report, so the report cannot outrun it. Author-verified for
the v1.0.0 release. Every item below is a live limitation of the release, not
an outstanding task.

1. **No hardware exists.** v1.0 is a design described in prose, a BOM and a
   single-channel SPICE deck (no schematic file ships), plus a firmware
   implementation, and a simulated demonstration. No pvvigil board has been
   fabricated, assembled, or measured. Hardware realisation is contingent on
   the Sigma Xi Grants-in-Aid decision expected January 2027.

2. **No PCB layout.** No schematic capture, netlist or layout; SPICE
   validation of one channel only. Layout
   decisions that materially affect performance — guarding around the Kelvin
   sense traces, star grounding, thermal design for the output transistors —
   have not been made. A working schematic is perhaps half the design of a
   precision instrument.

3. **Every performance number in this repository is simulated.** The circuit
   figures come from ngspice; the degradation figures come from a single-diode
   device model with empirical kinetics. Neither is a measurement. The model
   reproduces qualitative behaviour that a stability rig must cope with —
   burn-in, scan-direction hysteresis, thermally accelerated decay — because
   that is what the analysis code needs to handle. It predicts nothing about
   any real device.

4. **The Pi drivers are unverified.** `hal/pi.py` is written against the
   datasheets. Its four hardware-specific methods raise `NotImplementedError`
   rather than returning plausible-looking numbers.

5. **The compliance clamp is a simulated value, and currently a failing one.**
   The v1.0 figure of 266–271 mA was read from the wrong currents in a deck
   with an unbounded amplifier model. Corrected, the clamp is 123 mA, inside
   the 200 mA envelope, and depends on the modelled base drive
   (`hardware/DESIGN.md` §9). The built clamp will differ again and must be
   measured per channel.

6. **BOM prices are indicative and already stale.** They establish the order of
   magnitude of the build (about 96 USD per channel), not a quotation.
   Availability, package and 18 V absolute-maximum ratings are unconfirmed.

7. **The protocol encoding is one reading of the consensus statement.** The
   tolerances and required-measurand sets in `protocols/isos.py` represent the
   author's interpretation of Khenkin et al. (2020), not a normative standard,
   and are not endorsed by the ISOS community or by any standards body. Where
   the consensus statement leaves a parameter to the experimenter, pvvigil
   picks a defensible default and records it rather than silently assuming it.
   These are pvvigil defaults, not values from the statement: the ±2 °C and
   ±10 % RH bands, the 1 % / 5 % excursion thresholds, the maximum J–V
   intervals, the 800 W/m² light-soaking minimum and the other irradiance
   thresholds, and the burn-in acceptance rules. Two readings are
   provisional: ISOS-LC-3 humidity (Table 1 says < 50 %, the text says held at
   50 %) and the ISOS-T-3 humidity requirement (< 55 %, controlled only above
   40 °C), which pvvigil does not yet judge.

8. **Conformance checking is necessary, not sufficient.** The instrument can
   confirm that recorded conditions matched a declaration. It cannot confirm
   that the sensor was in the right place, that the light source had the right
   spectrum, or that the device is what the operator says it is. Roughly half
   the reporting checklist can only be filled in by a person.

9. **The J–V cadence bounds the resolution of every lifetime metric.** T80 from
   daily sweeps carries roughly a day of uncertainty. Burn-in in perovskite
   devices is an hours-scale process and a fixed daily cadence cannot resolve
   it at all — which is why the tapered schedule exists and is the default.

10. **Single-junction, series-interconnected devices only.** Tandem devices
    with intermediate contacts, and modules above 14.5 V or 200 mA, are outside
    the envelope.

11. **MPPT dwell has not been matched to a real device.** The 2 s default was
    chosen to exceed typical p-i-n ionic settling times and is documented as
    such, but it is not fitted to a measured settling time for any specific
    stack. The value used is written into every run's metadata, so a reader
    can always see what was applied. Measuring it is v1.2 work.

12. **No independent user.** Nobody outside the author has built, run, or
    reviewed this. Until someone has, the claim that a stranger can build it
    from the documentation is untested — which is the reason JOSS submission
    is deferred rather than attempted now.

13. **Two independent device models, not one.** The SPICE deck and the Python
    simulator each contain their own model of a nominal 11 cm² minimodule, and
    they do not agree exactly — roughly 7.1 V versus 8.0 V open-circuit, partly
    because they are evaluated at different temperatures and partly because
    their diode formulations differ. Neither is fitted to a measured device.
    They were brought closer during the build, but forcing them into exact
    agreement would create a false impression of a single validated model where
    there are two convenient ones. Figure 1 comes from the circuit model;
    Figure 2 comes from the device model; the difference is real and is not
    hidden.

14. **Open hardware design issues.** The voltage-sense chain as specified
    saturates at 7.2 V, below a minimodule's Voc; eight channels sinking
    photocurrent exceed the −5 V charge pump's 100 mA rating; and the range
    switch's current rating and placement are unchecked. See
    `hardware/DESIGN.md` §9. These were found after release and are not fixed.

15. **Extrapolated lifetimes are ranges.** When T80 is not reached, a linear
    and a stretched-exponential fit to the post-burn-in decay are both
    reported, and the conservative end is quoted. On the simulated devices the
    true value fell inside the range, but extrapolating several times beyond
    the measured span remains guesswork; the consensus statement recommends
    reporting the retained fraction after 1000 h instead.
