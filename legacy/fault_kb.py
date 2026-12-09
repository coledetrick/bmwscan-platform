"""
fault_kb.py  -  The human-readable layer.

The scanner ALWAYS prints the raw fault number and BMW's own text for every
fault.  Entries here ADD an explanation, likely causes, a first check, and a
severity.  Faults with no entry are shown raw only, never guessed at.

Structure
---------
KB = {
    "COMMON":   { (module, number): entry, ... },   # shared E39/E46-era modules
    "E39_MS43": { (module, number): entry, ... },   # profile-specific
    "E46_MS45": { ... },
}
Lookup order: profile section first, then COMMON.

Entry fields
------------
    "severity":  "info" | "watch" | "fix" | "safety"
    "meaning":   one sentence on what the module is reporting
    "causes":    list, most likely first
    "check":     what to look at first, before buying parts
    "verified":  how this entry was confirmed, e.g.
                 "ISTA text + repair confirmed 2026-11 on 2003 530i"
                 Unverified entries MUST say "UNVERIFIED" here; the report
                 prints that word next to the explanation.
    "ista":      (optional) BMW's own possible-cause text copied from ISTA

Fault numbers are ints (decimal F_ORT_NR). Hex strings are normalised by
the scanner.

The example entries below are the common MS43/E39 suspects with PLACEHOLDER
fault numbers (0) so they never match a real fault by accident. When the
first real scan comes back, the real numbers replace the zeros and
"verified" gets filled in. Do not distribute with guessed numbers.
"""

SEVERITY_ORDER = {"info": 0, "watch": 1, "fix": 2, "safety": 3}
SEVERITY_LABEL = {
    "info":   "INFO     - logged event, no action needed unless recurring",
    "watch":  "WATCH    - not urgent, re-scan after a few drives",
    "fix":    "FIX SOON - will affect running, economy or wear",
    "safety": "SAFETY   - affects braking, stability or restraints",
}

_SEEN = "fault number and BMW text observed on a 2003 530i (MS43) 2026-11-04; cause guidance from BMW fault-type text and owner reports; repair NOT yet confirmed"
_UNV = "UNVERIFIED - entry written from documentation only"

_IGN_COMMON = {
    "severity": "fix",
    "meaning": "The DME monitors the feedback line from each ignition coil's primary circuit. "
               "This fault means that feedback looked wrong (read as shorted to battery voltage) "
               "for this cylinder's coil.",
    "causes": ["If ALL or most cylinders show this together: something the coils share - the 12 V "
               "supply through the DME main relay, or the coil ground strap on the valve cover",
               "If one or two cylinders: that coil (original 2002-era coils are known to fail), "
               "its connector, or the harness on the valve cover",
               "DME coil driver (rare; last resort)"],
    "check": "Count how many cylinders carry this fault and compare the counts. All six with similar "
             "counts = check main relay and coil ground first. One or two = swap that coil with a "
             "neighbour, clear, drive, re-scan; if the fault follows the coil, replace it. "
             "Testing a repair: every stored occurrence on the reference car was logged at "
             "1950-4300 rpm under load, none at idle, and 40 min of idling added none, so idle "
             "proves nothing. Clear, drive with several pulls to 4000+ rpm, then 'scan --quick'. "
             "The last occurrence was 6.7 engine-hours before the first scan, so one clean drive "
             "is weak evidence; a week with the counters still at zero is strong.",
    "verified": _SEEN,
}

KB = {
    "COMMON": {},

    "E39_MS43": {
        # Ignition feedback, cylinders 1-6 (same fault type on each)
        ("DME", 29):  dict(_IGN_COMMON, meaning="Cylinder 1: " + _IGN_COMMON["meaning"]),
        ("DME", 1):   dict(_IGN_COMMON, meaning="Cylinder 2: " + _IGN_COMMON["meaning"]),
        ("DME", 30):  dict(_IGN_COMMON, meaning="Cylinder 3: " + _IGN_COMMON["meaning"]),
        ("DME", 2):   dict(_IGN_COMMON, meaning="Cylinder 4: " + _IGN_COMMON["meaning"]),
        ("DME", 31):  dict(_IGN_COMMON, meaning="Cylinder 5: " + _IGN_COMMON["meaning"]),
        ("DME", 3):   dict(_IGN_COMMON, meaning="Cylinder 6: " + _IGN_COMMON["meaning"]),

        ("DME", 210): {
            "severity": "fix",
            "meaning": "ZSR = ignition-signal feedback. The DME saw bad coil feedback on more than "
                       "two cylinders at the same moment.",
            "causes": ["Shared coil supply (DME main relay, its fuse, wiring) dropping out under load",
                       "Coil ground strap on the valve cover loose or corroded",
                       "Several coils genuinely failing (less likely to happen simultaneously)"],
            "check": "This fault almost always appears alongside the per-cylinder ignition faults and "
                     "points at the shared circuit. Check main relay, coil supply fuse and the coil "
                     "ground strap before buying coils.",
            "verified": _SEEN,
        },
        ("DME", 37): {
            "severity": "watch",
            "meaning": "The DME main relay (which powers the DME, coils and injectors) switched late "
                       "or not at all when commanded.",
            "causes": ["Aging main relay (contacts), a cheap and common part",
                       "Weak battery / low voltage during cranking",
                       "Relay socket or wiring in the E-box"],
            "check": "If this is logged alongside ignition-feedback faults on many cylinders, treat the "
                     "relay as the prime suspect. On its own, once, with a weak-battery environment "
                     "value, it may just be a hard cold start.",
            "verified": _SEEN,
        },
        ("DME", 123): {
            "severity": "watch",
            "meaning": "The map-controlled thermostat has a heater element the DME uses to open it early "
                       "under load. The heater circuit read as shorted to ground or open.",
            "causes": ["Thermostat heater element failed (thermostat is a wear item on the M54)",
                       "Connector on the thermostat housing corroded or unplugged",
                       "Wiring to the thermostat chafed"],
            "check": "Emissions-relevant, so it can light the check-engine lamp if it recurs. One "
                     "occurrence: check the connector. Recurring, or paired with slow warm-up: replace "
                     "the thermostat with its housing.",
            "verified": _SEEN,
        },
        ("DME", 45): {
            "severity": "info",
            "meaning": "The multifunction steering wheel (MFL) sends a toggling heartbeat bit to the DME "
                       "for the cruise-control buttons; its timing was wrong once.",
            "causes": ["Momentary glitch at key-on", "Steering-wheel slip ring / MFL switch aging"],
            "check": "Ignore unless cruise control misbehaves or the count climbs.",
            "verified": _SEEN,
        },

        # ---- DSC (Bosch DSC III 5.7, file DSC57)
        ("DSC", 104): {
            "severity": "watch",
            "meaning": "The DSC logged a fault from the steering-angle sensor (LWS). It stores this "
                       "when the sensor loses its zero reference, typically after a battery disconnect.",
            "causes": ["Battery disconnected or dead; sensor needs re-referencing",
                       "Steering-angle sensor (in the steering column) genuinely faulty",
                       "Connector at the column"],
            "check": "Drive a few metres and turn the wheel lock to lock; the sensor re-references. "
                     "Clear, drive, re-scan. Recurring with the DSC lamp on = sensor.",
            "verified": _SEEN,
        },

        # ---- Airbag (MRS4)
        ("MRS", 1): {
            "severity": "safety",
            "meaning": "Driver airbag, stage-1 igniter circuit: resistance too high (open-ish circuit).",
            "causes": ["Clock spring (slip ring) behind the steering wheel worn or its connector loose",
                       "Airbag connector under the steering wheel / at the clock spring",
                       "The airbag's own igniter (rare)"],
            "check": "If stage 1 AND stage 2 flag together in the same time window, the common link "
                     "(clock spring / its connector) is almost certainly the cause. Airbag lamp will "
                     "be on while the fault is present. Disconnect the battery before touching any of it.",
            "verified": _SEEN,
        },
        ("MRS", 13): {
            "severity": "safety",
            "meaning": "Driver airbag, stage-2 igniter circuit: resistance too high.",
            "causes": ["Same as stage 1: clock spring or its connector",
                       "Airbag connector"],
            "check": "See the stage-1 entry; treat the pair as one fault with one cause.",
            "verified": _SEEN,
        },
        ("MRS", 80): {
            "severity": "watch",
            "meaning": "Airbag module saw its supply voltage drop below its working threshold.",
            "causes": ["Weak battery, especially during cranking",
                       "Corroded battery terminal or main ground",
                       "Jump start / battery disconnect"],
            "check": "Compare with voltage events in other modules. Several modules logging "
                     "undervoltage = battery or grounds, not the modules.",
            "verified": _SEEN,
        },

        # ---- Climate (IHKA39)
        ("IHKA", 10): {
            "severity": "info",
            "meaning": "The AUC sensor (air-quality sensor that triggers automatic recirculation) reads "
                       "as shorted to battery voltage: it has failed.",
            "causes": ["AUC sensor failed (common wear item)", "Connector at the sensor, behind the bumper/under the hood"],
            "check": "Only effect is that automatic recirculation never engages; manual recirc still "
                     "works. Replace the sensor if you want the feature, otherwise ignore.",
            "verified": _SEEN,
        },

        # ---- Immobiliser (EWS3D)
        ("EWS", 15): {
            "severity": "watch",
            "meaning": "The EWS module lost power and restarted. A high count means the car's supply "
                       "has been interrupted many times.",
            "causes": ["Battery disconnected repeatedly, or repeatedly dead",
                       "Loose battery terminal or main ground strap",
                       "EWS supply wiring / fuse contact"],
            "check": "Cross-check with undervoltage events in other modules. If several agree, "
                     "test the battery and clean the terminals and grounds.",
            "verified": _SEEN,
        },
        ("EWS", 3):  {"severity": "info", "meaning": "Rolling-code tolerance window widened for key no. 0.",
                      "causes": ["Key used while the EWS was out of sync (power loss, long storage)"],
                      "check": "Harmless unless the key stops being accepted.", "verified": _SEEN},
        ("EWS", 51): {"severity": "watch",
                      "meaning": "Rolling-code tolerance window widened for key no. 3, repeatedly. The EWS "
                                 "and this key keep drifting out of sync and resyncing.",
                      "causes": ["EWS power loss (see Power-On-Reset) resets the sync",
                                 "Key transponder weak / key often pressed out of range"],
                      "check": "Fix the power-loss cause first. If key 3 is ever rejected (cranks, no "
                               "start), try another key; if that works, key 3 needs re-syncing.",
                      "verified": _SEEN},
        ("EWS", 48): {"severity": "watch",
                      "meaning": "Key no. 3 was rejected once because its identification failed.",
                      "causes": ["Momentary sync loss", "Weak transponder in key 3", "Ring antenna around the ignition lock"],
                      "check": "Once is noise. Recurring = key 3 or the ring antenna.",
                      "verified": _SEEN},

        # ---- Body module (GM IV, file ZKE3_GM4)
        ("GM", 166): {"severity": "info",
                      "meaning": "Passenger-side mirror: vertical position potentiometer or its wiring implausible.",
                      "causes": ["Mirror glass actuator / position pot worn", "Mirror replaced with one lacking memory pots",
                                 "Door-to-mirror wiring"],
                      "check": "Only affects mirror memory and reverse-tilt. Ignore unless you use those.",
                      "verified": _SEEN},
        ("GM", 89):  {"severity": "watch",
                      "meaning": "Driver's door central-locking actuator read as open circuit.",
                      "causes": ["Door lock actuator wearing out (classic E39 part)", "Door harness at the hinge",
                                 "Connector at the lock"],
                      "check": "Once is a hint. If the driver's door stops locking/unlocking with the others, the actuator.",
                      "verified": _SEEN},
        ("GM", 168): {"severity": "info", "meaning": "Driver's mirror vertical motor read as open circuit.",
                      "causes": ["Mirror unplugged / connector off at the time", "Motor or wiring"],
                      "check": "Paired with the horizontal fault at the same count it is almost certainly a disconnect event.",
                      "verified": _SEEN},
        ("GM", 170): {"severity": "info", "meaning": "Driver's mirror horizontal motor read as open circuit.",
                      "causes": ["Mirror unplugged / connector off at the time", "Motor or wiring"],
                      "check": "See the vertical entry.", "verified": _SEEN},
        ("GM", 4):   {"severity": "info", "meaning": "Terminal R (accessory position) line to the body module glitched.",
                      "causes": ["Ignition switch contacts", "A key-cycle during a voltage dip"],
                      "check": "Once: ignore. Recurring together with cluster 'Klemme 15' entries: ignition switch.",
                      "verified": _SEEN},

        ("GM", 94):  {"severity": "watch",
                      "meaning": "Passenger front door central-locking actuator, or its control line (STZVBT), faulty.",
                      "causes": ["Door lock actuator wearing out (same part as the driver's side)",
                                 "Door harness at the hinge boot", "Connector at the lock"],
                      "check": "Eight occurrences is more than a glitch. Watch whether the passenger door "
                               "lags or misses when locking/unlocking; if so, the actuator.",
                      "verified": _SEEN},
        ("GM", 93):  {"severity": "info",
                      "meaning": "Driver front door central-locking actuator, or its control line (STZVFT), faulty once.",
                      "causes": ["Same as fault 89", "Voltage dip during a lock cycle"],
                      "check": "Once: note it. Pair with fault 89.", "verified": _SEEN},
        ("GM", 199): {"severity": "info",
                      "meaning": "Driver's seat height motor reports blocked at its lower end stop (saturated counter).",
                      "causes": ["Motor driven to the stop repeatedly (normal use logs this)",
                                 "Height motor or its gearbox stuck", "Seat harness connector under the seat"],
                      "check": "Does seat height adjust? If yes, ignore. If not, the motor/transmission.",
                      "verified": _SEEN},
        ("GM", 210): {"severity": "info", "meaning": "Driver's headrest motor blocked at the upper stop.",
                      "causes": ["Run to the end stop"], "check": "Ignore unless the headrest will not move.", "verified": _SEEN},
        ("GM", 211): {"severity": "info", "meaning": "Driver's headrest motor blocked at the lower stop.",
                      "causes": ["Run to the end stop"], "check": "Ignore unless the headrest will not move.", "verified": _SEEN},
        ("GM", 194): {"severity": "info", "meaning": "Driver's seat fore-aft motor blocked at the front stop.",
                      "causes": ["Run to the end stop"], "check": "Ignore unless the seat will not move.", "verified": _SEEN},
        ("GM", 193): {"severity": "info", "meaning": "Driver's seat fore-aft motor: short circuit logged once.",
                      "causes": ["Voltage dip during adjustment", "Seat harness connector"],
                      "check": "Several one-off 'shorts' on different seat motors together usually mean a supply dip, not four faults.",
                      "verified": _SEEN},
        ("GM", 205): {"severity": "info", "meaning": "Driver's seat backrest motor: short circuit logged once.",
                      "causes": ["Voltage dip during adjustment", "Seat harness connector"],
                      "check": "See fault 193.", "verified": _SEEN},
        ("GM", 213): {"severity": "info", "meaning": "Driver's seat cushion-depth motor: short circuit logged once.",
                      "causes": ["Voltage dip during adjustment", "Seat harness connector"],
                      "check": "See fault 193.", "verified": _SEEN},
        ("GM", 220): {"severity": "info", "meaning": "Steering-column tilt motor: position transmission error.",
                      "causes": ["Column position sensor / harness in the column", "Voltage dip"],
                      "check": "Only matters if the column adjust or its memory misbehaves.", "verified": _SEEN},
        ("GM", 221): {"severity": "info", "meaning": "Steering-column tilt motor: short circuit logged.",
                      "causes": ["Voltage dip during adjustment", "Column harness"],
                      "check": "See fault 220.", "verified": _SEEN},
        ("GM", 222): {"severity": "info", "meaning": "Steering-column tilt motor blocked at the upper stop.",
                      "causes": ["Run to the end stop"], "check": "Ignore.", "verified": _SEEN},

        # ---- Light module (LCM IV)
        ("LCM", 23): {"severity": "info",
                      "meaning": "Instrument-dimmer potentiometer read as open circuit once.",
                      "causes": ["Dimmer thumbwheel worn", "Connector at the light switch"],
                      "check": "Ignore unless dash lighting flickers or won't dim.", "verified": _SEEN},

        # ---- Instrument cluster (IKE)
        ("IKE", 191): {"severity": "info",
                       "meaning": "Cluster EEPROM reports coding incomplete. Common after a cluster swap.",
                       "causes": ["Stale entry left from the cluster swap (the install logs it before "
                                  "coding finishes)",
                                  "Cluster replaced and never coded (only if 'coding' shows no VIN in the IKE)"],
                       "check": "Count 0 = stale. Run 'coding': if the cluster carries this car's VIN "
                                "fragment and its service-interval data, it IS coded and this entry is "
                                "just the scar from the swap. Clear it. Only if it returns with a count, "
                                "or the IKE shows no VIN, does coding need finishing.",
                       "verified": _SEEN + "; on the reference car the IKE (built 30.11.2005, fitted "
                                   "later) carried the VIN fragment and SIA data, count stayed 0 "
                                   "across six scans: stale"},
        ("IKE", 144): {"severity": "info",
                       "meaning": "Terminal 15 (ignition-on feed) read as open circuit.",
                       "causes": ["Stale entry from a battery / key event"],
                       "check": "Count 0 = stale. Clear and watch.", "verified": _SEEN},
        ("IKE", 63):  {"severity": "info",
                       "meaning": "Gauge driver value outside valid range.",
                       "causes": ["Stale entry"], "check": "Count 0 = stale. Clear and watch.", "verified": _SEEN},
        ("IKE", 199): {"severity": "info",
                       "meaning": "Fuel level sender 1 read as shorted to battery voltage.",
                       "causes": ["Stale entry", "Sender / connector in the tank (if it returns)"],
                       "check": "Count 0 = stale. If it returns with an erratic fuel gauge, the sender.",
                       "verified": _SEEN},
    },

    "E46_MS45": {},
}

# ---------------------------------------------------------------------------
# Keyword hints. Used only when no exact entry exists. They are hints, not
# diagnoses, and the report labels them as such.
# ---------------------------------------------------------------------------
TEXT_HINTS = [
    ("leerlauf",      "Idle-speed related. Check vacuum leaks, CCV and ICV before replacing parts."),
    ("idle",          "Idle-speed related. Check vacuum leaks, CCV and ICV before replacing parts."),
    ("disa",          "DISA intake flap. Common failure; inspect flap, pin and O-ring."),
    ("lambda",        "Oxygen sensor or mixture. Look at lambda adaptations in the live section first."),
    ("nockenwelle",   "Camshaft sensor / VANOS timing. Check sensor connectors and oil level before parts."),
    ("camshaft",      "Camshaft sensor / VANOS timing. Check sensor connectors and oil level before parts."),
    ("vanos",         "VANOS. Seals and solenoids are the usual causes on M54."),
    ("thermostat",    "Thermostat / coolant temperature. Thermostats commonly fail open (slow warm-up)."),
    ("kuehlmittel",   "Coolant temperature plausibility. Thermostat or sensor."),
    ("misfire",       "Misfire. Compare per-cylinder counters; coil packs and plugs are the usual causes."),
    ("aussetzer",     "Misfire. Compare per-cylinder counters; coil packs and plugs are the usual causes."),
    ("raddrehzahl",   "Wheel-speed sensor. Clean sensor and tone ring before replacing."),
    ("wheel speed",   "Wheel-speed sensor. Clean sensor and tone ring before replacing."),
    ("vorladepumpe",  "DSC pre-charge pump. Known wear item on E39."),
    ("pre-charge",    "DSC pre-charge pump. Known wear item on E39."),
    ("sitzbelegung",  "Seat occupancy mat. Very common airbag fault; check connector under seat first."),
    ("seat occupancy","Seat occupancy mat. Very common airbag fault; check connector under seat first."),
    ("batterie",      "Battery / charging. Check battery age, alternator output, ground straps."),
    ("battery",       "Battery / charging. Check battery age, alternator output, ground straps."),
    ("spannung",      "Supply voltage event. Often a weak battery or bad ground, not the module."),
    ("voltage",       "Supply voltage event. Often a weak battery or bad ground, not the module."),
    ("lampe",         "Lamp monitoring. Check bulb and socket before suspecting the LCM."),
    ("bulb",          "Lamp monitoring. Check bulb and socket before suspecting the LCM."),
    ("k-bus",         "Bus communication. Usually a module dropping off briefly; recurring = wiring."),
    ("can",           "Bus communication. Usually a module dropping off briefly; recurring = wiring."),
]

# ---------------------------------------------------------------------------
# Baseline ranges for live values. Used by findings.py to say "outside the
# normal band". Logical field names match profiles.py "fields".
#   (low, high, unit, note)
# UNVERIFIED until a known-good car has been logged.
# ---------------------------------------------------------------------------
BASELINES = {
    "E39_MS43": {
        # units confirmed from a real MS43 on 2026-11-04; the normal bands themselves are
        # still working assumptions until a known-good car has been logged
        "rpm_idle_warm":    (650, 780, "1/min", "warm idle, no load, A/C off, not in cat-heating mode"),
        "coolant_warm":     (85, 108, "GradC",  "fully warm; the map thermostat holds 95-105 at idle"),
        "icv_duty":         (20, 50, "%",       "warm idle; climbing toward the top = leak or sticky valve"),
        "idle_adaptation":  (-6, 6, "%",        "idle actuator adaptation; strongly negative = unmetered air"),
        "lambda_add":       (-0.15, 0.15, "ms", "additive trim in ms of injection time; > +0.25 ms at idle = leak"),
        "lambda_mult":      (-6, 6, "%",        "multiplicative trim; > +8 % = lean under load"),
        "lambda_int":       (0.94, 1.06, "-",   "lambda integrator; 1.0 = no correction"),
        "battery_running":  (13.5, 14.6, "V",   "engine running; < 13.3 = charging problem"),
        "battery_key_on":   (12.2, 12.9, "V",   "engine off, key on; < 12.0 = weak battery"),
        "misfire_count":    (0, 0, "count",     "misfire counter per cylinder; anything above 0 is a misfire"),
        "roughness":        (0, 0.6, "-",       "rough-running value per cylinder; one cylinder far above the rest = weak cylinder"),
        "wheel_spread_pct": (0, 3, "%",         "max deviation between wheels at steady speed"),
    },
}
BASELINES["E46_MS45"] = dict(BASELINES["E39_MS43"])


def lookup(profile_key, module_key, number):
    """Profile section first, then COMMON."""
    if number is None:
        return None
    e = KB.get(profile_key, {}).get((module_key, number))
    if e:
        return e
    return KB.get("COMMON", {}).get((module_key, number))
