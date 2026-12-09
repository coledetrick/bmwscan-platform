"""
ediabas.py  -  Backend layer: talks to BMW modules through EDIABAS.

Two implementations with the same interface:

  Ediabas()      real api32.dll (32-bit Windows Python, INPA install present)
  MockEdiabas()  canned data for testing the pipeline without a car

Both expose:
  .job(sgbd, job, para="")  -> list of result sets (dict name->text) or None
                               set 0 = system info, sets 1..n = data
  .error()                  -> last EDIABAS error text
  .close()

The scanner never touches EDIABAS directly, so a future backend (for example
a cross-platform EDIABAS reimplementation) only needs to implement this
interface.
"""

import os
import sys
import json
import random

EDIABAS_BIN = r"C:\EDIABAS\bin"
EDIABAS_ECU = r"C:\EDIABAS\ECU"

APIBUSY, APIREADY, APIBREAK, APIERROR = 0, 1, 2, 3


# ---------------------------------------------------------------------------
class Ediabas:
    """Real backend over api32.dll / api64.dll (EDIABAS 7.x API).

    Every EDIABAS 7 API call takes a session handle as its first argument
    (obtained from apiInit). Signatures follow the EDIABAS api.h and were
    cross-checked against the pydiabas project, which drives the same DLL.
    """

    API_MAX_TEXT = 1024
    API_MAX_RESULT = 256

    def __init__(self):
        import ctypes
        import struct
        self._ct = ctypes

        bits = struct.calcsize("P") * 8
        dll_name = "api64.dll" if bits == 64 else "api32.dll"
        dll_path = os.path.join(EDIABAS_BIN, dll_name)
        other = os.path.join(EDIABAS_BIN, "api32.dll" if bits == 64 else "api64.dll")
        if not os.path.exists(dll_path):
            if not os.path.exists(other):
                sys.exit(f"{dll_name} not found at {dll_path}\n"
                         "Is INPA/EDIABAS installed at C:\\EDIABAS ?")
            sys.exit(
                f"This is {bits}-bit Python, which needs {dll_name}, but only "
                f"{os.path.basename(other)} exists in {EDIABAS_BIN}.\n"
                "A Windows process can only load DLLs of its own bitness.\n"
                "Install 32-bit Python alongside and run:  py -3-32 bmwscan.py check")

        os.environ["PATH"] = EDIABAS_BIN + os.pathsep + os.environ.get("PATH", "")
        os.chdir(EDIABAS_BIN)
        if hasattr(os, "add_dll_directory"):
            self._dll_dir = os.add_dll_directory(EDIABAS_BIN)
        try:
            self.api = ctypes.WinDLL(dll_path, winmode=0) if sys.version_info >= (3, 8) \
                else ctypes.WinDLL(dll_path)
        except OSError as e:
            msg = [f"Could not load {dll_name}: {e}"]
            if "dependencies" in str(e) and dll_name == "api64.dll":
                msg += ["", "api64.dll is missing a dependency on this install (common).",
                        "Install 32-bit Python and run:  py -3-32 bmwscan.py check"]
            sys.exit("\n".join(msg))
        self.dll_name = dll_name

        # EDIABAS exports its API as __apiXxx (older builds: _apiXxx@N)
        def resolve(name, restype):
            for c in (f"__{name}", name, f"_{name}"):
                try:
                    f = getattr(self.api, c)
                    f.restype = restype
                    return f
                except AttributeError:
                    continue
            sys.exit(f"{dll_name} does not export {name}. Paste this message in the chat.")

        BOOL, INT, CHARP = ctypes.c_int, ctypes.c_int, ctypes.c_char_p
        self.f_init = resolve("apiInit", BOOL)
        self.f_end = resolve("apiEnd", None)
        self.f_job = resolve("apiJob", None)
        self.f_state = resolve("apiState", INT)
        self.f_errcode = resolve("apiErrorCode", INT)
        self.f_errtext = resolve("apiErrorText", CHARP)
        self.f_sets = resolve("apiResultSets", BOOL)
        self.f_number = resolve("apiResultNumber", BOOL)
        self.f_name = resolve("apiResultName", BOOL)
        self.f_text = resolve("apiResultText", BOOL)
        self.api_names = {"apiInit": self.f_init.__name__, "apiJob": self.f_job.__name__}

        self.h = ctypes.c_uint(0)
        if not self.f_init(ctypes.byref(self.h)):
            sys.exit("apiInit failed: " + self.error() +
                     "\nEDIABAS could not start. Confirm INPA still connects to the car.")

    def error(self):
        ct = self._ct
        buf = ct.create_string_buffer(self.API_MAX_TEXT)
        self.f_errtext(self.h, buf, ct.c_int(self.API_MAX_TEXT))
        code = self.f_errcode(self.h)
        return f"{code} {buf.value.decode('latin-1', errors='replace')}".strip()

    def close(self):
        try:
            self.f_end(self.h)
        except Exception:
            pass

    def job(self, sgbd, job, para=""):
        ct = self._ct
        self.f_job(self.h, sgbd.encode("latin-1"), job.encode("latin-1"),
                   para.encode("latin-1"), b"")
        while self.f_state(self.h) == APIBUSY:
            pass
        if self.f_state(self.h) == APIERROR:
            return None

        nsets = ct.c_ushort(0)
        if not self.f_sets(self.h, ct.byref(nsets)):
            return None

        out = []
        buf = ct.create_string_buffer(self.API_MAX_TEXT)
        name = ct.create_string_buffer(self.API_MAX_RESULT)
        for s in range(0, nsets.value + 1):
            nres = ct.c_ushort(0)
            if not self.f_number(self.h, ct.byref(nres), ct.c_int(s)):
                continue
            row = {}
            for i in range(1, nres.value + 1):
                if not self.f_name(self.h, ct.byref(name), ct.c_int(i), ct.c_int(s)):
                    continue
                if self.f_text(self.h, ct.byref(buf), name.value, ct.c_int(s), b""):
                    row[name.value.decode("latin-1", errors="replace")] = \
                        buf.value.decode("latin-1", errors="replace").strip()
            out.append(row)
        return out

    @staticmethod
    def list_sgbd():
        import glob
        return sorted(os.path.basename(p)[:-4]
                      for p in glob.glob(os.path.join(EDIABAS_ECU, "*.prg")))


# ---------------------------------------------------------------------------
class MockEdiabas:
    """Canned backend. Simulates an E39 530i (MS43) with a few realistic
    faults so every code path of the scanner can be exercised offline.

    If a JSON fixture path is given, responses come from it instead:
      { "<SGBD>": { "<JOB>|<PARA>": [ {set0}, {set1}, ... ] } }
    A real _raw.json from a scan can be converted into such a fixture, which
    lets the report formatting be re-run on real data without the car.
    """

    def __init__(self, fixture=None):
        self._err = ""
        self.fixture = None
        if fixture:
            with open(fixture, encoding="utf-8") as f:
                self.fixture = json.load(f)
        self._tick = 0

    def error(self):
        return self._err

    def close(self):
        pass

    @staticmethod
    def list_sgbd():
        return ["D_ABSKWP", "D_EWS", "D_GM", "D_IHKA", "D_KOMBI", "D_LCM",
                "D_MOTOR", "D_PDC", "D_SIM", "MS430DS0", "GM5", "LCM_E39"]

    # ---- canned data --------------------------------------------------
    _IDENT = {
        "D_MOTOR":  {"VARIANTE": "MS430", "ID_SG_NR": "7523441", "ID_SW_NR": "03.01",
                     "ID_DATUM": "15.08.02", "ID_LIEFERANT": "SIEMENS", "ID_CODIER_INDEX": "22"},
        "D_ABSKWP": {"VARIANTE": "DSC_E39", "ID_SG_NR": "6758130", "ID_SW_NR": "02.05"},
        "D_SIM":    {"VARIANTE": "MRS4", "ID_SG_NR": "6912125", "ID_SW_NR": "01.10"},
        "D_KOMBI":  {"VARIANTE": "IKE_E39", "ID_SG_NR": "6921905", "ID_SW_NR": "04.00"},
        "D_LCM":    {"VARIANTE": "LCM_E39", "ID_SG_NR": "6961140", "ID_SW_NR": "03.20"},
        "D_GM":     {"VARIANTE": "GM5", "ID_SG_NR": "6948540", "ID_SW_NR": "05.11"},
        "D_IHKA":   {"VARIANTE": "IHKA_E39", "ID_SG_NR": "6938980", "ID_SW_NR": "02.00"},
        "D_EWS":    {"VARIANTE": "EWS3", "ID_SG_NR": "6905670", "ID_SW_NR": "01.00"},
    }
    _FAULTS = {
        "D_MOTOR": [
            {"F_ORT_NR": "47", "F_ORT_TEXT": "Leerlaufsteller, Endstufe",
             "F_VORHANDEN_TEXT": "Fehler momentan vorhanden", "F_HFK": "3",
             "F_UW_KM": "187420", "F_READY_TEXT": "nein"},
            {"F_ORT_NR": "230", "F_ORT_TEXT": "Lambdaadaption additiv Bank 1, Grenzwert",
             "F_VORHANDEN_TEXT": "Fehler momentan nicht vorhanden", "F_HFK": "1",
             "F_UW_KM": "186900", "F_READY_TEXT": "ja"},
        ],
        "D_ABSKWP": [
            {"F_ORT_NR": "93", "F_ORT_TEXT": "Vorladepumpe, Endstufe",
             "F_VORHANDEN_TEXT": "Fehler momentan vorhanden", "F_HFK": "7",
             "F_UW_KM": "185000"},
        ],
        "D_SIM": [
            {"F_ORT_NR": "6", "F_ORT_TEXT": "Sitzbelegungserkennung Beifahrer",
             "F_VORHANDEN_TEXT": "Fehler momentan nicht vorhanden", "F_HFK": "2",
             "F_UW_KM": "180100"},
        ],
    }
    _DETAIL = {
        ("D_MOTOR", "47"): {"F_UW_DREHZAHL": "712", "F_UW_KUEHLMITTEL": "89",
                            "F_UW_SPANNUNG": "13.9", "F_UW_LAST": "18.2"},
        ("D_MOTOR", "230"): {"F_UW_DREHZAHL": "705", "F_UW_KUEHLMITTEL": "91",
                             "F_UW_LAMBDA_ADD": "0.118"},
        ("D_ABSKWP", "93"): {"F_UW_SPANNUNG": "12.1"},
    }
    _INFO = {
        "D_KOMBI": [{"IS_ORT_TEXT": "Unterspannung erkannt", "IS_HFK": "4", "IS_UW_KM": "187100"}],
        "D_GM":    [{"IS_ORT_TEXT": "K-Bus Fehler", "IS_HFK": "1", "IS_UW_KM": "182000"}],
    }

    _LIVE_SINGLE = {   # MS43 single-value jobs -> (value, unit); values mimic a warm idle with a vacuum leak
        "STATUS_MOTORDREHZAHL": (712, "1/min"), "STATUS_MOTORTEMPERATUR": (89, "Grad C"),
        "STATUS_OEL_TEMPERATUR": (95, "Grad C"), "STATUS_AN_LUFTTEMPERATUR": (31, "Grad C"),
        "STATUS_UBATT": (13.9, "V"), "STATUS_LAST": (18.4, "%"), "STATUS_LMM_MASSE": (12.3, "kg/h"),
        "STATUS_DK1_WINKEL": (2.3, "Grad"), "STATUS_LL_STELLER_TV": (41, "%"),
        "STATUS_LL_INTEGRATOR": (1.4, "%"), "STATUS_LL_ADAPTION": (3.2, "%"),
        "STATUS_LAMBDA_ADD_1": (0.115, ""), "STATUS_LAMBDA_ADD_2": (0.107, ""),
        "STATUS_LAMBDA_MUL_1": (1.012, ""), "STATUS_LAMBDA_MUL_2": (1.006, ""),
        "STATUS_LAMBDA_INTEGRATOR_1": (0.98, ""), "STATUS_LAMBDA_INTEGRATOR_2": (1.01, ""),
        "STATUS_ZUENDWINKEL": (6.0, "Grad KW"), "STATUS_EINSPRITZZEIT": (2.9, "ms"),
        "STATUS_GESCHWINDIGKEIT": (0, "km/h"), "STATUS_KM_MIL": (0, "km"),
        "STATUS_VANOS_NW_LAGE_EINLASS": (122, "Grad KW"), "STATUS_VANOS_NW_LAGE_AUSLASS": (118, "Grad KW"),
    }

    def _live(self, job):
        self._tick += 1
        r = random
        if job in self._LIVE_SINGLE:
            v, u = self._LIVE_SINGLE[job]
            if isinstance(v, (int, float)) and v:
                v = v * (1 + r.uniform(-0.02, 0.02))
            name = job.replace("STATUS_", "STAT_")
            return [{f"{name}_WERT": f"{v:.3f}", f"{name}_EINH": u}]
        if job == "STATUS_SYSTEMCHECK_LAUFUNRUHE":
            return [{"STAT_LAUFUNRUHE_ZYL1_WERT": "0", "STAT_LAUFUNRUHE_ZYL2_WERT": "0",
                     "STAT_LAUFUNRUHE_ZYL3_WERT": "14", "STAT_LAUFUNRUHE_ZYL4_WERT": "0",
                     "STAT_LAUFUNRUHE_ZYL5_WERT": "1", "STAT_LAUFUNRUHE_ZYL6_WERT": "0"}]
        if job == "STATUS_SYSTEMCHECK_KENNFELDTHERMOSTAT":
            return [{"STAT_KENNFELDTHERMOSTAT_STATUS_TEXT": "nicht abgeschlossen"}]
        if job == "STATUS_MESSWERTEBLOCK":
            return [{"STAT_MOTORDREHZAHL_WERT": f"{700 + r.randint(-40, 60)}",
                     "STAT_MOTORTEMPERATUR_WERT": f"{88 + r.randint(0, 4)}",
                     "STAT_UBATT_WERT": f"{13.7 + r.random() * 0.3:.2f}"}]
        if job == "STATUS_LESEN":            # LCM-style block
            return [{"STAT_U_BATT_WERT": f"{12.6 + r.random() * 0.2:.2f}", "STAT_U_BATT_EINH": "Volt",
                     "STAT_NSL_LINKS_DEFEKT": "1", "STAT_NSL_RECHTS_DEFEKT": "1",
                     "STAT_BL_LINKS_DEFEKT": "0", "STAT_KLEMME_15_EIN": "1"}]
        if job == "STATUS_RADDREHZAHL":
            return [{"STAT_RAD_VL": "0.0", "STAT_RAD_VR": "0.0",
                     "STAT_RAD_HL": "0.0", "STAT_RAD_HR": "0.0"}]
        if job == "STATUS_BATTERIESPANNUNG":
            return [{"STAT_UBATT_WERT": f"{13.8 + r.random() * 0.2:.2f}"}]
        return None

    # the mock answers to both the group-file names and the direct file names
    _ALIAS = {"MS430DS0": "D_MOTOR", "DSC57": "D_ABSKWP", "MRS4": "D_SIM", "IKE": "D_KOMBI",
              "LCM_IV": "D_LCM", "ZKE5": "D_GM", "IHKA39_5": "D_IHKA", "EWS3D": "D_EWS"}

    def job(self, sgbd, job, para=""):
        if self.fixture is not None:
            sgbd = sgbd.upper()
            key = f"{job}|{para}"
            d = self.fixture.get(sgbd, {})
            if key in d:
                return d[key]
            if f"{job}|" in d:
                return d[f"{job}|"]
            self._err = "mock: not in fixture"
            return None

        sgbd = self._ALIAS.get(sgbd, sgbd)
        sys0 = {"JOBNAME": job, "VARIANTE": self._IDENT.get(sgbd, {}).get("VARIANTE", "")}
        if sgbd not in self._IDENT:
            self._err = "mock: no such module"
            return None
        if job == "IDENT":
            return [sys0, dict(self._IDENT[sgbd], JOB_STATUS="OKAY")]
        if job == "FS_LESEN":
            return [sys0] + [dict(f, JOB_STATUS="OKAY") for f in self._FAULTS.get(sgbd, [])]
        if job == "FS_LESEN_DETAIL":
            d = self._DETAIL.get((sgbd, str(para)))
            return [sys0] + ([dict(d, JOB_STATUS="OKAY")] if d else [])
        if job in ("IS_LESEN", "FS_SHADOW_LESEN"):
            if sgbd in ("D_SIM", "D_EWS"):
                self._err = "mock: IS_LESEN not supported"
                return None
            return [sys0] + [dict(i, JOB_STATUS="OKAY") for i in self._INFO.get(sgbd, [])]
        if job == "AIF_LESEN" and sgbd == "D_MOTOR":
            return [sys0, {"AIF_FG_NR": "WBADT53400CE00000", "AIF_DATUM": "25.11.02",
                           "AIF_KM_STAND": "600", "JOB_STATUS": "OKAY"}]
        if job == "C_FG_LESEN" and sgbd in ("D_SIM", "D_LCM"):
            return [sys0, {"FG_NR": "CE00000", "JOB_STATUS": "OKAY"}]
        if job == "C_FG_LESEN" and sgbd == "D_GM":
            return [sys0, {"FG_NR": "0000", "JOB_STATUS": "OKAY"}]
        if job.startswith("STEUERN"):
            return [sys0, {"JOB_STATUS": "OKAY"}]
        if job == "FS_LOESCHEN":
            self._FAULTS = dict(self._FAULTS); self._FAULTS[sgbd] = []
            return [sys0, {"JOB_STATUS": "OKAY"}]
        if job in ("_JOBCOMMENTS", "_ARGUMENTS", "_RESULTS"):
            return [sys0, {"JOBCOMMENT0": f"mock description of {para}", "JOB_STATUS": "OKAY"}]
        if job == "_JOBS":
            return [sys0] + [{"JOBNAME": j} for j in
                             ("IDENT", "FS_LESEN", "FS_LESEN_DETAIL", "IS_LESEN",
                              "STATUS_MESSWERTBLOCK_LESEN", "STATUS_SYSTEMCHECK_PM_INFO_1")]
        if job.startswith("STATUS"):
            rows = self._live(job)
            if rows is None:
                self._err = "mock: job not supported"
                return None
            return [sys0] + [dict(r, JOB_STATUS="OKAY") for r in rows]
        self._err = "mock: unknown job"
        return None


def open_backend(mock=False, fixture=None):
    if mock or fixture:
        return MockEdiabas(fixture)
    return Ediabas()
