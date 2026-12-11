def calc_kinetic_energy(mass_kg: float, velocity_mps: float) -> str:
    '''Calculate kinetic energy in Joules.'''
    ke = 0.5 * mass_kg * (velocity_mps ** 2)
    return f'{ke:.2f} J'