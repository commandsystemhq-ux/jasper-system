"""JASPER - Nuclear reactor energy calculator (E = m * c^2)."""

# Speed of light in vacuum (m/s)
C = 299_792_458


def reactor_energy(mass_kg: float) -> float:
    """Calculate the energy released by a reactor from a given mass (kg).

    Uses Einstein's mass-energy equivalence: E = m * c^2
    Returns energy in Joules.
    """
    if mass_kg < 0:
        raise ValueError("Mass must be non-negative")
    return mass_kg * C ** 2


if __name__ == "__main__":
    m = 1.0  # kg
    e = reactor_energy(m)
    print(f"Mass: {m} kg -> Energy: {e:.4e} Joules")
