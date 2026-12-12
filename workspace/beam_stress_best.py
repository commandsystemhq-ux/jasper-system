"""Beam stress calculation for Al 6061-T6."""

AL_6061_T6_YIELD_MPA = 276.0


def calculate_beam_stress(
    moment_nm: float,
    width_m: float,
    height_m: float,
) -> dict:
    """Calculate bending stress and safety factor for a rectangular beam.

    Args:
        moment_nm: Bending moment in N·m.
        width_m: Beam width in meters.
        height_m: Beam height in meters.

    Returns:
        Dict with 'stress_MPa' and 'safety_factor'.

    Raises:
        ValueError: If any input is not positive.
    """
    if moment_nm <= 0:
        raise ValueError("moment_nm must be positive")
    if width_m <= 0:
        raise ValueError("width_m must be positive")
    if height_m <= 0:
        raise ValueError("height_m must be positive")

    section_modulus_m3 = (width_m * height_m ** 2) / 6.0
    stress_pa = moment_nm / section_modulus_m3
    stress_mpa = stress_pa / 1e6
    safety_factor = AL_6061_T6_YIELD_MPA / stress_mpa

    return {
        "stress_MPa": stress_mpa,
        "safety_factor": safety_factor,
    }