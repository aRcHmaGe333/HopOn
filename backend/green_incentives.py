"""Configurable environmental incentives, in SEK per actual vehicle-km.
Illustrative pilot policy, not measured lifecycle emissions or a funded subsidy.
Unknown/unverified vehicles receive no subsidy or ranking advantage.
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

def incentive(vehicle, km, budget=0):
    """Reward lower tailpipe emissions; no passenger surcharge.
    Bonus is capped by externally supplied budget, zero by default.
    Ranking adjustment is bounded so waiting-time priority can still prevail.
    """
    if not isfinite(km) or km < 0 or not isfinite(budget) or budget < 0:
        raise ValueError('Invalid distance or subsidy budget')
    kind = vehicle.get('vehicle_type', 'unknown')
    co2 = vehicle.get('co2_g_km', 170)
    rate = 0 if kind == 'unknown' else min(1.0, max(0, (170-co2)/170))
    penalty = min(90, max(-30, (co2-170)*.35)) if kind != 'unknown' else 0
    return {'subsidy_sek': round(min(budget, km*rate), 2),
            'ranking_adjustment': round(penalty, 2),
            'tailpipe_co2_g': round(km*co2),
            'illustrative_rate_sek_km': round(rate, 3)}
