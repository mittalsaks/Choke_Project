"""
config.py
=========
Central place for all constraints and controller parameters.

IMPORTANT: The SAFE_LIMITS below (WHP/FLP/BHP min & max) are PLACEHOLDER
values, chosen to be consistent with the range of behavior seen in the
Stage 1 sample dataset. Replace these with the ACTUAL safe operating
envelope given for your specific well / simulator once you have it.
Everything downstream (Stage 3 predictor, Stage 4 controller) simply reads
from this dict, so updating these numbers is all that's needed.
"""

# ---------------------------------------------------------------------------
# Choke constraints (from problem statement)
# ---------------------------------------------------------------------------
CHOKE_MIN = 0.0          # %
CHOKE_MAX = 100.0        # %
MAX_RAMP_PER_STEP = 5.0  # % per control interval (ramp-rate limit)
CANDIDATE_STEP = 1.0     # % resolution used to generate candidate moves

# ---------------------------------------------------------------------------
# Control interval
# ---------------------------------------------------------------------------
CONTROL_INTERVAL_HR = 1.0   # Ts, fixed control execution interval

# ---------------------------------------------------------------------------
# Safe operating envelope (PLACEHOLDER - replace with real limits)
# ---------------------------------------------------------------------------
# These are the TRUE, hard physical/regulatory limits -- used for reporting
# and for judging whether the well was ever ACTUALLY unsafe.
SAFE_LIMITS = {
    "WHP_psi": {"min": 150.0, "max": 400.0},
    "FLP_psi": {"min": 100.0, "max": 250.0},
    "BHP_psi": {"min": 2700.0, "max": 3500.0},
}

# ---------------------------------------------------------------------------
# Safety margin (model-uncertainty buffer)
# ---------------------------------------------------------------------------
# Stage 2 model validation showed prediction RMSE of roughly this size per
# variable (see stage2_model_identification.py output / stage2_model_
# validation.png). Because the controller's predictions are never perfectly
# accurate, we do NOT let it plan moves all the way to the true hard limit --
# instead it treats a slightly TIGHTER envelope as its operating boundary,
# so real-world model error has room to happen without ever crossing the
# true limit. Widen these numbers if you observe larger prediction error
# once the real simulator is plugged in (Stage 5/6).
SAFETY_MARGIN = {
    "WHP_psi": 5.0,     # psi
    "FLP_psi": 3.0,     # psi
    "BHP_psi": 20.0, # psi (BHP had the largest identification RMSE, ~11 psi)
}


def get_effective_limits():
    """
    The envelope the CONTROLLER actually plans against: the true SAFE_LIMITS
    shrunk inward by SAFETY_MARGIN on both ends. Reporting/analysis (Stage 6)
    should keep checking against the true SAFE_LIMITS -- only the
    controller's own candidate-safety check should use this tighter version.
    """
    return {
        var: {
            "min": lim["min"] + SAFETY_MARGIN[var],
            "max": lim["max"] - SAFETY_MARGIN[var],
        }
        for var, lim in SAFE_LIMITS.items()
    }


EFFECTIVE_LIMITS = get_effective_limits()

# ---------------------------------------------------------------------------
# Prediction / MPC parameters
# ---------------------------------------------------------------------------
# How far ahead (hours) the controller looks when evaluating a candidate
# choke move. Should be long enough to capture most of the process settling
# time (tau's identified in Stage 2 were ~5-9 hr), so we look ~2x that.
PREDICTION_HORIZON_HR = 15.0
