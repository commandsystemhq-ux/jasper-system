def calculate_beam_stress(moment_nm: float, width_m: float, height_m: float) -> dict:
    """
    Calculate bending stress and safety factor for a rectangular beam.
    
    Args:
        moment_nm: Bending moment in N·m
        width_m: Beam width in meters
        height_m: Beam height in meters
        
    Returns:
        dict with 'stress_mpa' and 'safety_factor'
        
    Raises:
        ValueError: If any input is not positive
    """
    if not isinstance(moment_nm, (int, float)) or not isinstance(width_m, (int, float)) or not isinstance(height_m, (int, float)):
        raise ValueError("All inputs must be numeric")
    
    if moment_nm <= 0:
        raise ValueError("moment_nm must be positive")
    if width_m <= 0:
        raise ValueError("width_m must be positive")
    if height_m <= 0:
        raise ValueError("height_m must be positive")
    
    # Section modulus for rectangular cross-section: S = (b * h^2) / 6
    section_modulus_m3 = (width_m * height_m ** 2) / 6.0
    
    # Bending stress: sigma = M / S (in Pa)
    stress_pa = moment_nm / section_modulus_m3
    
    # Convert to MPa
    stress_mpa = stress_pa / 1e6
    
    # Yield strength of Al 6061-T6
    yield_strength_mpa = 276.0
    
    # Safety factor
    safety_factor = yield_strength_mpa / stress_mpa
    
    return {
        "stress_mpa": stress_mpa,
        "safety_factor": safety_factor
    }