"""VRC-SCALP — Vacuum Response Control for crypto futures scalping.

The merge of Vacuum Edge (working microstructure engine) and MRC-SCALP
(action-conditioned utility specification): a dependency-light (numpy +
pandas) research engine that turns a quote/trade/L2 stream into a
response-conditioned edge score and an action-conditioned *robust utility*
decision with NO_TRADE always available.

No exchange keys, no order routing, no live execution — wire a live adapter
to `pipeline.build_decision_frame` + `strategy.VRScalper` (see INTEGRATION.md).
"""

from .config import EdgeConfig, RiskConfig
from .features import FeatureEngine, FeatureFrame
from .microprice import MicropriceModel
from .liquidity import LiquidityMap
from .response import ResponseModel
from .pressure import PressureModel
from .regime import RegimeClassifier
from .state import MarketStateMachine, MarketState, StateMachineConfig
from .validity import validity_frame
from .edge import EdgeEngine, EdgeSnapshot
from .calibration import CalibrationModel
from .utility import UtilityEngine
from .barrier import hitting_prob, stop_hit_prob, race_win_prob
from .strategy import VRScalper, Position, PendingOrder
from .risk import RiskManager, RiskState
from .backtest import Backtester, BacktestResult
from .baselines import run_baseline
from .live import LiveSignalEngine, Decision
from .pipeline import (build_decision_frame, momentum_score, random_score,
                       reversion_score)
from .data import (load_trades, load_quotes, load_l2, load_bars, synthetic_feed)

__all__ = [
    "EdgeConfig", "RiskConfig",
    "FeatureEngine", "FeatureFrame",
    "MicropriceModel", "LiquidityMap", "ResponseModel", "PressureModel",
    "RegimeClassifier", "MarketStateMachine", "MarketState", "StateMachineConfig",
    "validity_frame",
    "EdgeEngine", "EdgeSnapshot",
    "CalibrationModel", "UtilityEngine",
    "hitting_prob", "stop_hit_prob", "race_win_prob",
    "VRScalper", "Position", "PendingOrder",
    "RiskManager", "RiskState",
    "Backtester", "BacktestResult",
    "run_baseline",
    "LiveSignalEngine", "Decision",
    "build_decision_frame", "momentum_score", "random_score", "reversion_score",
    "load_trades", "load_quotes", "load_l2", "load_bars", "synthetic_feed",
]

__version__ = "1.6.0"
