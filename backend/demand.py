"""Demand-directed driver planning for the local HopOn pilot.

All probabilities are explicit scenario assumptions, not calibrated predictions.
Candidate routes are geometric demo routes, never navigation instructions.
"""
from collections import defaultdict
from math import isfinite, exp
from backend.service import coordinate, distance_m, match_driver

def number(value, low, high, name):
    v = float(value)
    if not isfinite(v) or not low <= v <= high:
        raise ValueError(f'{name} must be between {low} and {high}')
    return v

def earnings_distribution(offers, seats, cost, target, probability):
    """Exact independent-show-up scenario, bounded to first successful seats.
    All candidates are mutually exclusive ride requests; later requests replace
    no-shows in the model. Ignore subsequent seat turnover conservatively.
    """
    goal = max(0, round((cost + target)*100))
    states = {(0, 0): 1.0}
    expected = 0.0
    for offer in offers:
        cents = max(0, round(offer['fare']['driver_amount']*100))
        nxt = defaultdict(float)
        for (used, earned), mass in states.items():
            if used == seats:
                nxt[used, earned] += mass
                continue
            nxt[used, earned] += mass*(1-probability)
            nxt[used+1, min(goal, earned+cents)] += mass*probability
            expected += mass*probability*cents/100
        states = nxt
    return sum(m for (_, e), m in states.items() if e >= goal), expected-cost

def plans(engine, driver, payload):
    now = engine.clock()
    confidence = number(payload.get('confidence', .9), 0, 1, 'confidence')
    show = number(payload.get('show_probability', .8), 0, 1, 'show probability')
    target = number(payload.get('target_net', 0), 0, 100000, 'target net SEK')
    per_km = number(payload.get('cost_per_km', 3), 0, 1000, 'cost per km')
    per_hour = number(payload.get('cost_per_hour', 0), 0, 10000, 'cost per hour')
    max_km = number(payload.get('max_km', 15), .2, 100, 'maximum km')
    motivation = payload.get('motivation', 'earnings')
    if motivation not in ('earnings', 'social', 'mixed'):
        raise ValueError('Unknown motivation')
    requests = sorted((r for r in engine.rides.values()
                       if r['status']=='searching' and driver['id'] not in r['excluded']),
                      key=lambda r:(r['created_at'], r['id']))[:60]
    # Group destinations within 250 m, counting current demand and recent requests.
    endpoints = []
    for r in requests:
        if not any(distance_m(r['destination'], p)<250 for p in endpoints):
            endpoints.append(r['destination'])
    candidates = []
    for end in endpoints:
        # Include pickup corridors as waypoints, plus direct candidate.
        for via in [None]+[r['origin'] for r in requests[:20]]:
            route = [driver['position']] + ([via] if via is not None and distance_m(driver['position'],via)>20 else []) + [end]
            km = sum(distance_m(a,b) for a,b in zip(route,route[1:]))/1000
            if km < .15 or km > max_km: continue
            hypothetical = dict(driver, route=route, online=True, last_seen=now)
            matches = []
            for r in requests:
                offer = match_driver(hypothetical,r['origin'],r['destination'],r['excluded'],now)
                if offer: matches.append((r,offer))
            if not matches: continue
            matches.sort(key=lambda x:(x[1]['estimated_arrival_s'],x[0]['created_at'],x[0]['id']))
            cost = km*per_km + (km/30 + min(driver['seats'],len(matches))*30/3600)*per_hour
            chance, net = earnings_distribution([o for _,o in matches],driver['seats'],cost,target,show)
            age = sum(1+min(4,max(0,now-r['created_at'])/300) for r,_ in matches)
            frequency = sum(exp(-max(0,now-r['created_at'])/900) for r in engine.rides.values()
                            if now-r['created_at'] <= 3600 and distance_m(r['destination'],end)<250)
            eligible = chance+1e-12 >= confidence
            candidates.append(dict(route=route,destination=end,km=round(km,2),
                matching_requests=len(matches),replacement_candidates=max(0,len(matches)-driver['seats']),
                probability=round(chance,4),expected_net=round(net,2),estimated_cost=round(cost,2),
                eligible=eligible,demand_score=round(age+frequency,3),motivation=motivation,
                scenario_only=True,
                calculation=dict(minimum_probability=confidence,
                    assumed_show_probability=show, target_net_sek=target,
                    cost_per_km=per_km, cost_per_hour=per_hour,
                    estimated_first_pickup_s=min(o['estimated_arrival_s'] for _,o in matches),
                    estimated_last_candidate_pickup_s=max(o['estimated_arrival_s'] for _,o in matches),
                    longest_current_passenger_wait_s=round(max(now-r['created_at'] for r,_ in matches)),
                    recent_demand_weight=round(frequency,3),
                    probability_basis='Independent show-up assumption; not calibrated or guaranteed',
                    allocation_competition_modelled=False)))
    candidates.sort(key=lambda p:(p['eligible'],p['demand_score'] if motivation!='earnings' else p['expected_net'],
                                  p['demand_score'],p['probability'],-p['km']),reverse=True)
    unique=[]
    for p in candidates:
        if not any(p['route']==q['route'] for q in unique): unique.append(p)
        if len(unique)==5: break
    return unique
