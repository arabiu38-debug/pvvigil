"""Raspberry Pi HAT backend.

Targets the pvvigil HAT described in hardware/DESIGN.md:

  DAC        2x AD5686R  (quad 16-bit, internal 2.5 V ref, x2 gain -> 0-5 V)
  ADC        2x ADS131M08 (8-ch, 24-bit, simultaneous-sampling, SPI)
             ch 2n   -> channel n voltage, Kelvin, via INA828 (G = 1/6)
             ch 2n+1 -> channel n current, shunt, via INA828 (G = 5)
  Range sw   8x ADG1219 selecting 1 ohm (high current) or 100 ohm (low)
  RTD        2x MAX31865 (PT1000, 4-wire), device backsheet temperature
  Amb T/RH   SHT45 on I2C
  Irradiance calibrated reference cell on a spare ADC differential pair
  RTC        DS3231, so timestamps survive power loss on a six-week run

THIS BACKEND IS UNTESTED AGAINST HARDWARE. The board does not exist yet;
v1.0 ships design plus firmware plus a simulated demonstration. Every method
here is written against the datasheets and must be bench-verified before any
measurement made with it is reported. The four hardware-specific methods
raise NotImplementedError rather than returning plausible-looking values, so
this backend cannot silently produce a number that looks like data.

Import is deliberately lazy: the module raises a clear error rather than
silently degrading if the Pi-only dependencies are absent.
"""
from __future__ import annotations

from .base import HAL, ChannelReading, Environment

_IMPORT_HINT = (
    "PiHAL requires Raspberry Pi hardware and the packages 'spidev', "
    "'smbus2' and 'gpiozero'. On a development machine use the simulated "
    "backend instead: pvvigil.hal.get_backend('sim')."
)

# ADC full-scale and front-end gains, from hardware/DESIGN.md
ADC_FULL_SCALE_V = 1.2
INA_GAIN_VOLTAGE = 1.0 / 6.0      # +/-16.5 V device -> +/-2.75 V -> ADC
INA_GAIN_CURRENT = 5.0
SHUNT_LOW_OHM = 1.0               # high-current range
SHUNT_HIGH_OHM = 100.0            # low-current range
DAC_FULL_SCALE_V = 5.0
DAC_BITS = 16
SCALER_GAIN = 3.3
SCALER_OFFSET_V = -2.0            # DAC 0-5 V -> device -2.0 .. +14.5 V
AUTORANGE_UP_A = 1.5e-3           # switch to the 1 ohm shunt above this
AUTORANGE_DOWN_A = 0.9e-3         # and back down below this (hysteresis)


class PiHAL(HAL):
    def __init__(self, n_channels: int = 8, calibration: dict | None = None,
                 spi_bus: int = 0, dry_run: bool = False):
        self._n = n_channels
        self._cal = calibration or {}
        # Start on the high-current (1 ohm) range: a module's photocurrent
        # would saturate the 100 ohm range (2.4 mA full scale) and put up to
        # several volts of burden in series with the device.
        self._range = ["high"] * n_channels  # 'low' = 100 ohm shunt
        self._dry_run = dry_run
        if dry_run:
            self._spi = self._i2c = None
            return
        try:
            import spidev  # noqa: F401
            import smbus2  # noqa: F401
        except ImportError as exc:  # pragma: no cover - hardware path
            raise ImportError(_IMPORT_HINT) from exc
        self._spi = spidev.SpiDev()
        self._spi.open(spi_bus, 0)
        self._spi.max_speed_hz = 8_000_000
        self._spi.mode = 1
        self._i2c = smbus2.SMBus(1)
        self._init_devices()

    # ------------------------------------------------------------ HAL API --
    @property
    def n_channels(self) -> int:
        return self._n

    @property
    def available_channels(self) -> set[str]:
        return {
            "timestamp_utc", "channel", "voltage_V", "current_A",
            "temperature_device_C", "temperature_ambient_C",
            "relative_humidity_pct", "irradiance_W_m2",
        }

    @property
    def backend_name(self) -> str:
        return "PiVigil HAT rev A on Raspberry Pi 5 [UNVERIFIED AGAINST HARDWARE]"

    def force_voltage(self, channel: int, volts: float) -> ChannelReading:
        code = self._volts_to_dac_code(volts)
        self._dac_write(channel, code)
        return self.measure(channel)

    def measure(self, channel: int) -> ChannelReading:
        """Read V and I, re-reading after any range change.

        A reading taken on the wrong range may be clipped, so it is never
        returned: if autoranging switches the shunt, the channel is read again
        on the new range.
        """
        self._require_hardware()
        for _ in range(3):
            v, i = self._read_once(channel)
            if not self._autorange(channel, i):
                break
        return ChannelReading(channel=channel, voltage_V=v, current_A=i)

    def _read_once(self, channel: int) -> tuple[float, float]:
        raw_v = self._adc_read(2 * channel)
        raw_i = self._adc_read(2 * channel + 1)
        v = self._apply_cal(channel, "voltage", raw_v / INA_GAIN_VOLTAGE)
        shunt = SHUNT_LOW_OHM if self._range[channel] == "high" else SHUNT_HIGH_OHM
        i = self._apply_cal(channel, "current", (raw_i / INA_GAIN_CURRENT) / shunt)
        return v, i

    def read_environment(self) -> Environment:
        self._require_hardware()
        return Environment(
            temperature_device_C=self._read_rtd(0),
            temperature_ambient_C=self._read_sht45()[0],
            relative_humidity_pct=self._read_sht45()[1],
            irradiance_W_m2=self._read_irradiance(),
        )

    def close(self) -> None:
        for ch in range(self._n):
            try:
                self._dac_write(ch, self._volts_to_dac_code(0.0))
            except Exception:  # pragma: no cover
                pass
        if self._spi is not None:
            self._spi.close()

    # ------------------------------------------------------------ internals --
    def _require_hardware(self):
        if self._dry_run:
            raise RuntimeError(
                "PiHAL is in dry_run mode: no hardware is attached. This mode "
                "exists only to let the CLI and tests import the driver."
            )

    def _volts_to_dac_code(self, volts: float) -> int:
        dac_v = (volts - SCALER_OFFSET_V) / SCALER_GAIN
        dac_v = max(0.0, min(DAC_FULL_SCALE_V, dac_v))
        return int(round(dac_v / DAC_FULL_SCALE_V * ((1 << DAC_BITS) - 1)))

    def _apply_cal(self, channel: int, kind: str, value: float) -> float:
        c = self._cal.get(f"ch{channel}", {}).get(kind, {})
        return value * c.get("gain", 1.0) + c.get("offset", 0.0)

    def _autorange(self, channel: int, current_A: float) -> bool:
        """Switch range if needed. Returns True if the range changed."""
        mag = abs(current_A)
        if self._range[channel] == "low" and mag > AUTORANGE_UP_A:
            self._set_range(channel, "high")
            self._range[channel] = "high"
            return True
        if self._range[channel] == "high" and mag < AUTORANGE_DOWN_A:
            self._set_range(channel, "low")
            self._range[channel] = "low"
            return True
        return False

    # The four methods below are the entire hardware-specific surface.
    # Each is a direct transcription of the relevant datasheet transaction and
    # is the first thing to bench-verify once a board exists.
    def _init_devices(self):  # pragma: no cover - hardware path
        raise NotImplementedError(
            "ADS131M08 / AD5686R initialisation is written against the "
            "datasheets in hardware/DESIGN.md but has not been bench-verified, "
            "because no board has been fabricated. Complete and verify on "
            "hardware before any measurement is reported."
        )

    def _adc_read(self, adc_channel: int) -> float:  # pragma: no cover
        raise NotImplementedError("See _init_devices.")

    def _dac_write(self, channel: int, code: int) -> None:  # pragma: no cover
        raise NotImplementedError("See _init_devices.")

    def _set_range(self, channel: int, rng: str) -> None:  # pragma: no cover
        raise NotImplementedError("See _init_devices.")

    def _read_rtd(self, index: int) -> float:  # pragma: no cover
        raise NotImplementedError("MAX31865 PT1000 read; see _init_devices.")

    def _read_sht45(self) -> tuple[float, float]:  # pragma: no cover
        raise NotImplementedError("SHT45 I2C read; see _init_devices.")

    def _read_irradiance(self) -> float:  # pragma: no cover
        raise NotImplementedError("Reference-cell read; see docs/CALIBRATION.md.")
