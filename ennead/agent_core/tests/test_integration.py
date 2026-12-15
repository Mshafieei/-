import unittest
from pathlib import Path
from ..trading_interface import TradingController, TortureMarketSimulator
from ..execution_engine import ExecutionIntent, FSMState, RiskFirewall, RingBufferFeatureStore, SkillExecutor, StrategyDAG, StrategyNode, SymbolStateMachine
ROOT = Path(__file__).resolve().parents[1]

class Integration(unittest.TestCase):
    def test_plan_only_analysis(self):
        c = TradingController(ROOT / 'skills')
        r = c.analyze('BTC', market_data={'timeframe': '1m', 'entry_price': 100, 'stop_price': 99, 'target_price': 102, 'round_trip_cost_per_unit': 0.05, 'spread': 0.02}, equity=10000, risk_pct=0.005)
        self.assertEqual(r['status'], 'plan_only')
        self.assertAlmostEqual(r['quantity'], 50 / 1.05)

    def test_execute_order_spread_fees_brackets_and_idempotency(self):
        c = TradingController(ROOT / 'skills')
        intent = ExecutionIntent('BTC', '1m', 10, 'scalper', 'long', 2, 100, 98, 104)
        result = c.execute_order(intent, 100, bid=99.9, ask=100.1, maker=False)
        self.assertEqual(result['fill_price'], 100.11)  # ask + one adverse tick
        self.assertEqual(result['latency_ms'], 150)
        self.assertEqual(result['latency_drift_ms'], 150)
        self.assertEqual(result['fee_rate'], 0.0004)
        self.assertAlmostEqual(result['fee'], 2 * 100.11 * 0.0004)
        self.assertEqual(result['bracket_orders'], [
            {'type': 'STOP_MARKET', 'reduce_only': True, 'price': 98},
            {'type': 'TAKE_PROFIT_MARKET', 'reduce_only': True, 'price': 104},
        ])
        self.assertEqual(c.execute_order(intent, 500, bid=499, ask=501), result)
        self.assertEqual(result['client_order_id'], intent.client_order_id)
        maker_intent = ExecutionIntent('BTC', '1m', 11, 'scalper', 'long', 2, 100, 98, 104)
        maker = c.execute_order(maker_intent, 100, bid=99.9, ask=100.1, maker=True)
        self.assertEqual(maker['fee_rate'], 0.0004)
        self.assertEqual(maker['liquidity'], 'maker')
        sim = TortureMarketSimulator(torture_mode=False, maker_fee_rate=0.0001, taker_fee_rate=0.0007)
        maker_fill = sim.fill(maker_intent, 100, bid=99.9, ask=100.1, maker=True)
        taker_intent = ExecutionIntent('BTC', '1m', 12, 'scalper', 'short', 2, 100, 102, 96)
        taker_fill = sim.fill(taker_intent, 100, bid=99.9, ask=100.1, maker=False)
        self.assertEqual(maker_fill['fee_rate'], 0.0001)
        self.assertEqual(taker_fill['fee_rate'], 0.0007)
        self.assertEqual(taker_fill['fill_price'], 99.9)
        self.assertEqual(taker_fill['latency_ms'], 0)

if __name__ == '__main__':
    unittest.main()
