"""Environmental preference through ride allocation, not monetary payments.
Illustrative tailpipe emissions policy; vehicle data is self-reported in pilot.
"""
from math import isfinite

DEFAULT_CO2 = {'electric': 0, 'hybrid': 110, 'combustion': 170, 'unknown': 170}

def vehicle_policy(payload):
    kind = payload.get('vehicle_type', 'unknown')
    if kind not in DEFAULT_CO2:
        raise ValueError('Unknown vehicle type')
    co2 = float(payload.get('co2_g_km', DEFAULT_CO2[kind]))
    if not isfinite(co2) or not 0 <= co2 <= 1000:
        raise ValueError('CO2 must be between 0 and 1000 g/km')
    # Self-reported values remain simulation-only until independently verified.
    if kind == 'electric': co2 = 0
    elif kind == 'unknown': co2 = 170
    elif co2 == 0: raise ValueError('Combustion and hybrid vehicles require positive CO2')
    return {'vehicle_type': kind, 'co2_g_km': co2}

def incentive(vehicle, km):
    """Bounded matching preference; lower score wins.
    No extra payment, fare adjustment or subsidy budget.
    """
    if not isfinite(km) or km < 0:
        raise ValueError('Invalid distance')
    kind = vehicle.get('vehicle_type', 'unknown')
    co2 = vehicle.get('co2_g_km', 170)
    penalty = min(90, max(-30, (co2-170)*.35)) if kind != 'unknown' else 0
    return {'ranking_adjustment': round(penalty, 2),
            'tailpipe_co2_g': round(km*co2)}
