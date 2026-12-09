"""
profiles.py  -  Chassis / engine profiles.

A profile says which modules a car has, which description files (SGBDs)
reach them, which jobs read their info memory and live values, and which
live-data field names the findings engine should look at.

The scanner auto-detects the profile from the engine computer's VARIANTE
string, or you can force one with --chassis <key>.

Status of each profile is stated honestly in its "verified" field. Job and
field names marked UNVERIFIED are best guesses from EDIABAS conventions and
must be confirmed from --jobs output and a real _raw.json before trusting.

How to add a chassis
--------------------
Copy a profile block, change the key/name/dme_variants, adjust the modules.
Only the DME section really differs between the E39 and E46 of the same
era; body modules are largely shared.
"""

PROFILES = {}


def _module(key, name, sgbd, info_job="IS_LESEN", status=(), optional=False,
            log_jobs=()):
    return {"key": key, "name": name, "sgbd": list(sgbd), "info_job": info_job,
            "status": list(status), "optional": optional, "log_jobs": list(log_jobs)}


# ---------------------------------------------------------------------------
# E39 with Siemens MS43 (M54: 525i / 530i, 2001-2003)
# ---------------------------------------------------------------------------
PROFILES["E39_MS43"] = {
    "key": "E39_MS43",
    "name": "BMW E39 5-Series, Siemens MS43 (M54 525i/530i, 2001-2003)",
    "dme_variants": ["MS430", "MS43"],          # matched against IDENT VARIANTE prefix
    "verified": "Module files confirmed on a 2003 530i 2026-11-04 (MS430DS0, DSC57, MRS4, IKE, LCM_IV, IHKA39_5, EWS3D; GM = ZKE3 via probe --deep); live-value job and field names still UNVERIFIED",
    "modules": [
        _module("DME", "Engine (DME, Siemens MS43)",
                ["MS430DS0", "D_MOTOR"],
                info_job="FS_SHADOW_LESEN",
                # (job, argument, logical name used by findings.py) - names from a real
                # `jobs MS430DS0` listing, 2003 530i, 2026-11-04
                status=[("STATUS_MOTORDREHZAHL", "", "rpm"),
                        ("STATUS_MOTORTEMPERATUR", "", "coolant"),
                        ("STATUS_OEL_TEMPERATUR", "", "oil_temp"),
                        ("STATUS_AN_LUFTTEMPERATUR", "", "intake_temp"),
                        ("STATUS_UBATT", "", "battery"),
                        ("STATUS_LAST", "", "load"),
                        ("STATUS_LMM_MASSE", "", "maf"),
                        ("STATUS_DK1_WINKEL", "", "throttle"),
                        ("STATUS_LL_STELLER_TV", "", "icv_duty"),
                        ("STATUS_LL_INTEGRATOR", "", "idle_integrator"),
                        ("STATUS_LL_ADAPTION", "", "idle_adaptation"),
                        ("STATUS_LAMBDA_ADD_1", "", "lambda_add_b1"),
                        ("STATUS_LAMBDA_ADD_2", "", "lambda_add_b2"),
                        ("STATUS_LAMBDA_MUL_1", "", "lambda_mult_b1"),
                        ("STATUS_LAMBDA_MUL_2", "", "lambda_mult_b2"),
                        ("STATUS_LAMBDA_INTEGRATOR_1", "", "lambda_int_b1"),
                        ("STATUS_LAMBDA_INTEGRATOR_2", "", "lambda_int_b2"),
                        ("STATUS_ZUENDWINKEL", "", "ignition_timing"),
                        ("STATUS_EINSPRITZZEIT", "", "injection_ms"),
                        ("STATUS_GESCHWINDIGKEIT", "", "speed"),
                        ("STATUS_KM_MIL", "", "km_since_mil"),
                        ("STATUS_SYSTEMCHECK_LAUFUNRUHE", "", "misfire_block"),
                        ("STATUS_SYSTEMCHECK_KENNFELDTHERMOSTAT", "", "thermostat_block"),
                        ("STATUS_VANOS_NW_LAGE_EINLASS", "", "vanos_in"),
                        ("STATUS_VANOS_NW_LAGE_AUSLASS", "", "vanos_ex"),
                        ("STATUS_MESSWERTEBLOCK", "", "block"),
                        ("STATUS_DIGITAL", "", "digital"),
                        # ---- deeper read-only set (added 2026-11-05 from the jobs list; fields unverified)
                        ("STATUS_LS_VKAT_SIGNAL_1", "", "o2_pre_b1"),       # pre-cat lambda sensor voltage, bank 1
                        ("STATUS_LS_VKAT_SIGNAL_2", "", "o2_pre_b2"),
                        ("STATUS_LS_NKAT_SIGNAL_1", "", "o2_post_b1"),      # post-cat (cat monitor)
                        ("STATUS_LS_NKAT_SIGNAL_2", "", "o2_post_b2"),
                        ("STATUS_LS_VKAT_HEIZUNG_TV_1", "", "o2_heat_pre_b1"),
                        ("STATUS_LS_VKAT_HEIZUNG_TV_2", "", "o2_heat_pre_b2"),
                        ("STATUS_LS_NKAT_HEIZUNG_TV_1", "", "o2_heat_post_b1"),
                        ("STATUS_LS_NKAT_HEIZUNG_TV_2", "", "o2_heat_post_b2"),
                        ("STATUS_DIAGNOSEWERTE_KAT_LS_SEK", "", "selfdiag_cat_o2_sec"),  # DME's own cat / O2 / sec-air diagnosis values
                        ("STATUS_DIGITAL_OBDII", "", "readiness"),           # OBD-II readiness / MIL bits
                        ("STATUS_SYSTEMCHECK_TEV", "", "check_purge"),
                        ("STATUS_SYSTEMCHECK_SEK_LUFT", "", "check_secair"),
                        ("STATUS_SYSTEMCHECK_SEK_LUFT_PUMPE", "", "check_secair_pump"),
                        ("STATUS_SYSTEMCHECK_SEK_LUFT_VENTIL", "", "check_secair_valve"),
                        ("STATUS_SYSTEMCHECK_DMTL", "", "check_tank_leak"),
                        ("STATUS_SYSTEMCHECK_SONDENHEIZUNG", "", "check_o2_heaters"),
                        ("STATUS_SYSTEMCHECK_VERTAUSCHT_LAMBDASONDEN", "", "check_o2_swapped"),
                        ("STATUS_SYSTEMCHECK_DK_WINKEL", "", "check_throttle"),
                        ("STATUS_SYSTEMCHECK_NWG_IST_EINLASS", "", "check_cam_in"),
                        ("STATUS_SYSTEMCHECK_NWG_IST_AUSLASS", "", "check_cam_ex"),
                        ("STATUS_VERSTELLZEIT_MESS_VANOS_E", "", "vanos_in_adjust_time"),   # last VANOS test results
                        ("STATUS_VERSTELLZEIT_MESS_VANOS_A", "", "vanos_ex_adjust_time"),
                        ("STATUS_DICHTHEIT_MESS_VANOS_E", "", "vanos_in_leak_test"),
                        ("STATUS_DICHTHEIT_MESS_VANOS_A", "", "vanos_ex_leak_test"),
                        ("STATUS_VANOS_NW_FLANKENADAPTION", "", "vanos_edge_adaptation"),
                        ("STATUS_VANOS_NW_ROHWERT", "", "vanos_raw"),
                        ("STATUS_GEBERRAD_ADAPTION", "", "crank_wheel_adaptation"),  # misfire detection reference
                        ("STATUS_KLOPF_ADC1", "", "knock_b1"),
                        ("STATUS_KLOPF_ADC2", "", "knock_b2"),
                        ("STATUS_KR", "", "knock_control"),
                        ("STATUS_LL_FS_ADAPTION", "", "idle_adapt_fs"),
                        ("STATUS_LL_KK_ADAPTION", "", "idle_adapt_kk"),
                        ("STATUS_LL_LUFTBEDARF", "", "idle_air_demand"),
                        ("STATUS_ADAP_AKTIV", "", "adaptation_active"),
                        ("STATUS_DK_ADAP_UMA_MECH", "", "throttle_adapt_mech"),
                        ("STATUS_DK_ADAP_UMA_EL", "", "throttle_adapt_el"),
                        ("STATUS_DK_ADAP_LIH", "", "throttle_adapt_lih"),
                        ("STATUS_DK_ADAP_BEDARF", "", "throttle_adapt_needed"),
                        ("STATUS_DK2_WINKEL", "", "throttle2"),
                        ("STATUS_PWG_WINKEL", "", "pedal"),
                        ("STATUS_LUFTDRUCK", "", "ambient_pressure"),
                        ("STATUS_LMM_SPANNUNG", "", "maf_voltage"),
                        ("STATUS_KUEHLW_AUSL_TEMPERATUR", "", "coolant_out"),
                        ("STATUS_FREIGABEZAEHLER_DMTL", "", "tank_leak_release_counter"),
                        ("STATUS_GROBLECKMESSUNG_DMTL", "", "tank_leak_gross"),
                        ("STATUS_FEINLECKMESSUNG_DMTL", "", "tank_leak_fine"),
                        ("STATUS_FGR_ABSCHALTUNG", "", "cruise_cutoff_reason"),
                        ("STATUS_PROG_STAT_EWS", "", "ews_programming_state"),
                        ("STATUS_CODIER_CHECKSUMME", "", "coding_checksum"),
                        ("STATUS_DATENSATZ", "", "dataset")],
                log_jobs=[("STATUS_MESSWERTEBLOCK", "", "block"),          # rpm, coolant, ICV, battery, load, MAF in one call
                          ("STATUS_LAMBDA_ADD_1", "", "lambda_add_b1"),
                          ("STATUS_LAMBDA_ADD_2", "", "lambda_add_b2"),
                          ("STATUS_SYSTEMCHECK_LAUFUNRUHE", "", "misfire_block")]),
        _module("EGS", "Transmission (EGS) - automatics only",
                ["GS20", "D_EGS"], status=[("STATUS_LESEN", "")], optional=True),
        _module("DSC", "ABS / DSC (Bosch DSC III 5.7)",
                ["DSC57", "DSC5", "DSC3", "ASC57", "ABS5", "D_ABSKWP"],
                info_job="",                                   # no IS_LESEN on DSC57 (jobs list 2026-11-04)
                status=[("STATUS_IO_LESEN_GESCHW", "", "wheel_speeds"),
                        ("STATUS_IO_LESEN_CAN", "", "dsc_can"),
                        ("STATUS_DREHRATE_EMPFINDLICHKEIT", "", "yaw_sensitivity"),
                        ("STATUS_IO_LESEN_ANALOG", "", "dsc_analog"),
                        ("STATUS_IO_LESEN_DIGITAL", "", "dsc_digital"),
                        ("STATUS_4_DRUCKWERTE", "", "brake_pressures")],
                log_jobs=[("STATUS_IO_LESEN_GESCHW", "", "wheel_speeds")]),
        _module("MRS", "Airbag (MRS)", ["MRS4", "MRS3", "MRS2", "D_SIM"], info_job=""),
        _module("IKE", "Instrument cluster (IKE)",
                ["IKE", "KOMBI39", "D_KOMBI"],
                info_job="",                                   # no IS_LESEN on IKE
                status=[("STATUS_ANALOG_LESEN", "", "ike_analog"),
                        ("STATUS_TANKINHALT_LESEN", "", "fuel_level"),
                        ("AIF_GWSZ_LESEN", "", "odometer"),
                        ("AIF_SIA_DATEN_LESEN", "", "service_interval"),
                        ("AIF_DATUM_FZ_LESEN", "", "vehicle_date"),
                        ("AIF_ZENTRALCODE_LESEN", "", "central_code")],
                log_jobs=[]),
        _module("LCM", "Light control module (LCM)",
                ["LCM_IV", "LCM_III", "LCM_II", "LCM", "D_LCM"],
                status=[("STATUS_LESEN", "", "lcm_status")],      # confirmed working 2026-11-04
                log_jobs=[]),                                     # 120 fields per call: too slow for the drive log
        _module("GM", "Body / General module (GM IV / ZKE III)",
                ["ZKE3", "ZKE3_GM5", "ZKE3_GM1", "ZKE3_GM4", "ZKE5", "D_GM"],   # probe --deep 2026-11-04: ZKE3/GM1/GM5 name all 17 faults, GM4 only 5
                status=[("STATUS_FUNKSCHLUESSEL", "", "remote_key"),       # does the receiver hear the remote?
                        ("STATUS_KEY_MEMORY", "", "key_memory"),
                        ("STATUS_EKS", "", "gm_eks"),
                        ("STATUS_DIGITAL_GM3_EA", "", "gm_inputs"),
                        ("STATUS_DIGITAL_GM3_KP", "", "gm_switches"),
                        ("STATUS_DIGITAL_GM3_INT", "", "gm_internal"),
                        ("STATUS_ANALOG_GM3", "", "gm_analog"),
                        ("STATUS_FH_HINTEN", "", "gm_rear_windows")]),
        _module("IHKA", "Climate control (IHKA)",
                ["IHKA39_5", "IHKA39_4", "IHKA39_3", "IHKA39_2", "IHKA39", "IHKR39", "D_IHKA"],
                info_job="",
                status=[("STATUS_ANALOGEINGAENGE", "", "ihka_analog"),
                        ("STATUS_REGLERGROESSEN", "", "ihka_control"),
                        ("STATUS_MOTOR_KLAPPENPOSITION", "", "ihka_flaps"),
                        ("STATUS_IO", "", "ihka_io"),
                        ("STATUS_BEDIENTEIL", "", "ihka_panel"),
                        ("UNTERSPANNUNG_ABSCHALTZAEHLER_LESEN", "", "undervoltage_shutdowns")]),
        _module("EWS", "Immobiliser (EWS)", ["EWS3D", "EWS3", "D_EWS"], info_job="",
                status=[("STATUS_LESEN", "", "ews_status"), ("STATUS_SW_VERSION", "", "ews_sw")]),
        _module("PDC", "Park distance control (PDC)", ["PDCE38", "PDCACT", "D_PDC"],
                info_job="", optional=True),
        _module("MID", "Multi-info display (MID)", ["MID", "D_MID"], info_job="", optional=True),
        _module("RADIO", "Radio", ["RADIO", "RAD2", "RAD1", "BMBT46RN", "D_RADIO"], info_job="", optional=True),
        _module("NAVI", "Navigation", ["NAVMK4", "NAVMK3", "NAVMK2", "D_NAVI"], info_job="", optional=True),
        _module("TEL", "Telephone (TCU)", ["TEL_US", "TELEFON", "TEL_USA", "D_TEL"], info_job="", optional=True),
        _module("SZM", "Centre-console switch module (SZM)", ["SZM38", "D_SZM"],
                info_job="", optional=True),
    ],
    # Field-name map for the findings engine. Left = logical name used by
    # findings.py; right = candidate field names as the DME returns them
    # (first match wins). UNVERIFIED until the first --live run.
    # Logical names are filled from the status jobs above (third tuple element).
    # These candidate field names are only a fallback for block-type jobs.
    "fields": {
        "rpm":            ["STAT_MOTORDREHZAHL_WERT", "STAT_MOTORDREHZAHL_MWB_WERT", "STAT_DREHZAHL_WERT"],
        "coolant":        ["STAT_MOTORTEMPERATUR_WERT", "STAT_MOTORTEMP_MWB_WERT", "STAT_KUEHLMITTELTEMPERATUR_WERT"],
        "load":           ["STAT_LAST_WERT", "STAT_MOTORLAST_WERT"],
        "throttle":       ["STAT_DROSSELKLAPPE_WERT", "STAT_DK_WINKEL_WERT"],
        "icv_duty":       ["STAT_LL_STELLER_TV_WERT", "STAT_LL_STELLER_TV_MWB_WERT"],
        "lambda_add_b1":  ["STAT_LAMBDA_ADD_1_WERT"],
        "lambda_add_b2":  ["STAT_LAMBDA_ADD_2_WERT"],
        "lambda_mult_b1": ["STAT_LAMBDA_MUL_1_WERT"],
        "lambda_mult_b2": ["STAT_LAMBDA_MUL_2_WERT"],
        "lambda_int_b1":  ["STAT_LAMBDA_INTEGRATOR_1_WERT", "STAT_LAMBDA_INTEGRATOR_1_MWB_WERT"],
        "lambda_int_b2":  ["STAT_LAMBDA_INTEGRATOR_2_WERT", "STAT_LAMBDA_INTEGRATOR_2_MWB_WERT"],
        "load":           ["STAT_LAST_WERT", "STAT_LAST_MWB_WERT"],
        "maf":            ["STAT_LMM_MASSE_WERT", "STAT_LMM_MASSE_MWB_WERT"],
        "speed":          ["STAT_GESCHWINDIGKEIT_WERT", "STAT_GESCHWINDIGKEIT_MWB_WERT"],
        "battery":        ["STAT_UBATT_WERT", "STAT_UBATT_MWB_WERT", "STAT_U_BATT_WERT", "STAT_BATTERIESPANNUNG_WERT"],
        "misfire_cyl":    ["STAT_SYSTEMCHECK_ANZ_VERBRENNUNGSAUSSETZER_ZYL{n}_WERT"],   # confirmed 2026-11-04
        "roughness_cyl":  ["STAT_SYSTEMCHECK_LAUFUNRUHE_ZYL{n}_WERT"],                  # confirmed 2026-11-04
        "cat_heating":    ["STAT_KATHEIZEN_EIN"],
        "ac_on":          ["STAT_AC_EIN"],
        "wheel_fl":       ["STAT_RAD_GESCHW_VL_WERT", "STAT_RAD_GESCHW_VL"],   # confirmed 2026-11-04
        "wheel_fr":       ["STAT_RAD_GESCHW_VR_WERT", "STAT_RAD_GESCHW_VR"],
        "wheel_rl":       ["STAT_RAD_GESCHW_HL_WERT", "STAT_RAD_GESCHW_HL"],
        "wheel_rr":       ["STAT_RAD_GESCHW_HR_WERT", "STAT_RAD_GESCHW_HR"],
    },
    "cylinders": 6,
}

# ---------------------------------------------------------------------------
# E46 with Siemens MS45 (M54: 325i / 330i, roughly 2003.5-2006)
# ---------------------------------------------------------------------------
PROFILES["E46_MS45"] = {
    "key": "E46_MS45",
    "name": "BMW E46 3-Series, Siemens MS45 (M54 325i/330i, ~2003.5-2006)",
    "dme_variants": ["MS450", "MS45"],
    "verified": "UNVERIFIED - placeholder profile; needs --jobs D_MOTOR from an E46 before use",
    "modules": [
        _module("DME", "Engine (DME, Siemens MS45)",
                ["MS450DS0", "MS430DS0", "D_MOTOR"],
                status=[("STATUS_MESSWERTBLOCK_LESEN", "JA"),
                        ("STATUS_LESEN", ""),
                        ("STATUS_SYSTEMCHECK_PM_INFO_1", "")],
                log_jobs=[("STATUS_MESSWERTBLOCK_LESEN", "JA")]),
        _module("EGS", "Transmission (EGS) - automatics only",
                ["D_EGS", "GS20"], status=[("STATUS_LESEN", "")], optional=True),
        _module("DSC", "ABS / DSC", ["DSC_E46", "DSC_MK60", "DSC57", "D_ABSKWP"],
                status=[("STATUS_LESEN", ""), ("STATUS_RADDREHZAHL", "")],
                log_jobs=[("STATUS_RADDREHZAHL", "")]),
        _module("MRS", "Airbag (MRS)", ["MRS4", "MRS3", "D_SIM"], info_job=""),
        _module("IKE", "Instrument cluster", ["KOMBI46", "KOMBI46R", "D_KOMBI"],
                status=[("STATUS_LESEN", "")]),
        _module("LCM", "Light switch / LSZ", ["LSZ", "LSZ_2", "D_LSZ"], status=[("STATUS_LESEN", "")]),
        _module("GM", "Body / General module (GM5)", ["ZKE5", "D_GM"], status=[("STATUS_LESEN", "")]),
        _module("IHKA", "Climate control (IHKA)", ["IHKA46_3", "IHKA46_2", "IHKA46", "IHKR46", "D_IHKA"], status=[("STATUS_LESEN", "")]),
        _module("EWS", "Immobiliser (EWS)", ["EWS3D", "EWS3", "D_EWS"], info_job=""),
        _module("PDC", "Park distance control (PDC)", ["PDCACT", "D_PDC"], info_job="", optional=True),
        _module("RADIO", "Radio", ["RADIO", "BMBT46RN", "D_RADIO"], info_job="", optional=True),
        _module("NAVI", "Navigation", ["NAVMK4", "NAVMK3", "D_NAVI"], info_job="", optional=True),
        _module("SZM", "Centre-console switch module (SZM)", ["SZM46", "D_SZM"], info_job="", optional=True),
    ],
    "fields": dict(PROFILES["E39_MS43"]["fields"]),   # same guesses until verified
    "cylinders": 6,
}

# Jobs that read the vehicle identity / coding each module holds. Used by `coding`
# to check that a replaced module has been coded to THIS car (VINs must agree).
CODING_JOBS = {
    "E39_MS43": {
        # job names confirmed from each module's own job list, 2003 530i, 2026-11-04
        "DME": [("AIF_LESEN", "")],
        "GM":  [("COD_LESEN_ALLGEMEIN", ""), ("COD_LESEN_SERVOTRONIK", ""), ("HERSTELLDATEN_LESEN", ""),
                ("C_FG_LESEN", ""), ("C_CI_LESEN", "")],          # the C_* ones exist only on ZKE5
        "IKE": [("AIF_FG_NR_LESEN", ""), ("AIF_GWSZ_LESEN", ""), ("AIF_SIA_DATEN_LESEN", ""),
                ("AIF_DATUM_FZ_LESEN", ""), ("PROD_DATUM_LESEN", "")],
        "EWS": [("FGNR_LESEN", ""), ("ZCS_LESEN", ""), ("COD_LESEN", ""),
                ("SCHLUESSEL_DATEN_0_BIS_3_LESEN", ""), ("STATUS_SW_VERSION", "")],
        "LCM": [("C_FG_LESEN", ""), ("C_CI_LESEN", "")],
        "DSC": [("COD_LESEN", "")],
        "MRS": [("C_FG_LESEN", "")],
        "IHKA":[("CODIERUNG_LESEN", ""), ("UNTERSPANNUNG_ABSCHALTZAEHLER_LESEN", "")],
    },
}
CODING_JOBS["E46_MS45"] = CODING_JOBS["E39_MS43"]

DEFAULT_PROFILE = "E39_MS43"

# Wider candidate lists for `probe`: every description file that could plausibly
# reach each module on this chassis family. Names come from a real INPA data set.
PROBE = {
    "E39_MS43": {
        "DSC":  ["DSC57", "DSC5", "DSC3", "ASC5", "ASC5D", "ASC57R75", "ABS5", "ABSMK4", "ASCMK4",
                 "ASCMK4G", "ABSMK20", "ASCMK20", "DSC_56", "C_DSC57", "C_ASCDSC"],
        "MRS":  ["MRS4", "MRS3", "MRS2", "MRS3KW", "MRS5", "SIM", "C_MRS3"],
        "IKE":  ["IKE", "KOMBI39", "KOMBI36", "KOMBI46", "KOMBI32", "C_KMB36", "C_KMB38"],
        "LCM":  ["LCM_IV", "LCM_III", "LCM_II", "LCM", "LCM_A", "C_LCM3", "C_LCM", "LSZ"],
        "GM":   ["ZKE3_GM4", "ZKE3_GM1", "ZKE3_GM5", "ZKE3_GM6", "ZKE5", "ZKE4", "ZKE3", "GM5",
                 "C_GM4", "C_GM3", "C_GM2", "ZKE6"],
        "IHKA": ["IHKA39_5", "IHKA39_4", "IHKA39_3", "IHKA39_2", "IHKA39", "IHKR39", "IHR39",
                 "IHKA38_3", "IHKA38_2", "IHKA38", "C_IHK38", "IHKA"],
        "EWS":  ["EWS3D", "EWS3", "EWS", "C_EWS3", "C_EWS", "EWS4_DME"],
        "EGS":  ["GS20", "GS8600", "GS19", "GS19D", "GS832", "AGS732"],
        "PDC":  ["PDCE38", "PDCACT", "PDC_65_2", "C_PDC"],
        "MID":  ["MID", "BC1", "BC_IV", "BC_V", "UHR_BC"],
        "RADIO":["RADIO", "RAD2", "RAD1", "BMBT46RN", "BMBT46TN", "BM46WIDE", "C_RADIO"],
        "NAVI": ["NAVMK4", "NAVMK3", "NAVMK2", "NAVIGAT", "NAV_JAP"],
        "TEL":  ["TEL_US", "TEL_USA", "TELEFON", "TEL_ECE", "TELIBUS", "TELIBUS2", "ULF"],
        "SZM":  ["SZM38", "SZM46", "C_ZAEBAE"],
        "DSP":  ["DSP", "DSP2", "DSP_BT", "TOPDSP", "C_DSP"],
        "LWS":  ["LWS5", "LWS5_1B", "LWS5_2", "C_LWS5"],
        "RDC":  ["RDC", "RDC_53", "RDC_KBUS", "C_RDC"],
        "SHD":  ["SHD46", "C_SHD", "C_SHD_S"],
        "AHK":  ["AHK"],
        "EHC":  ["EHC", "EHC_2", "C_EHC"],
    },
}
PROBE["E46_MS45"] = dict(PROBE["E39_MS43"])
PROBE["E46_MS45"].update({
    "DSC": ["DSC_E46", "DSC_MK60", "DSC57", "DSC5", "C_DSC57"],
    "IKE": ["KOMBI46", "KOMBI46R", "C_KMB46"],
    "LCM": ["LSZ", "LSZ_2", "C_LSZ", "C_LSZA"],
    "GM":  ["ZKE5", "GM5", "C_GM5"],
    "IHKA":["IHKA46_3", "IHKA46_2", "IHKA46", "IHKR46", "IHKA"],
    "SZM": ["SZM46"],
})


def detect_profile(edi):
    """Ask the engine computer who it is and pick the matching profile.
    Tries each profile's DME description files in turn (installs without the
    D_MOTOR group file need this). Returns (profile_dict, variant_or_None)."""
    tried = set()
    for p in PROFILES.values():
        dme = module_by_key(p, "DME")
        for sgbd in dme["sgbd"]:
            if sgbd in tried:
                continue
            tried.add(sgbd)
            res = edi.job(sgbd, "IDENT")
            if res and len(res) > 1:
                variant = res[1].get("VARIANTE", "") or res[0].get("VARIANTE", "") or sgbd
                v = variant.upper()
                for q in PROFILES.values():
                    if any(v.startswith(x) for x in q["dme_variants"]):
                        return q, variant
                return p, variant
    return None, None


def module_by_key(profile, key):
    for m in profile["modules"]:
        if m["key"] == key:
            return m
    return None
