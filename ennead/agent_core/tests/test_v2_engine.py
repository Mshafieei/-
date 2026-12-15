import unittest, math
from ..execution_engine import *

class EngineTests(unittest.TestCase):

    def test_ast(self):
        c = SafeASTCompiler(['x'])
        code = c.compile('sqrt(x)+max(1,2)')
        self.assertEqual(c.evaluate(code, {'x': 9}), 5)
        for s in ["__import__('os')", '().__class__.__bases__']:
            with self.assertRaises(SecurityViolationError):
                c.compile(s)

    def test_dag(self):
        d = StrategyDAG([StrategyNode('a', 'Feature'), StrategyNode('b', 'Risk', dependencies=['a'])])
        self.assertTrue(d.execute({})['passed'])
        with self.assertRaises(CycleDetectedError):
            StrategyDAG([StrategyNode('a', 'x', dependencies=['b']), StrategyNode('b', 'x', dependencies=['a'])])

    def test_features(self):
        f = RingBufferFeatureStore()
        for i in range(1, 20):
            x = f.update('X', i, bid=i - 0.5, ask=i + 0.5, bid_size=3, ask_size=1, volume=2, high=i + 1, low=i - 1)
        self.assertAlmostEqual(x['er'], 1)
        self.assertAlmostEqual(x['vwap'], 10)
        self.assertAlmostEqual(x['obi'], 0.5)
        self.assertGreater(x['atr14'], 0)

    def test_fsm_friction_risk(self):
        m = SymbolStateMachine(setup_ttl=300, cooldown=60)
        m.transition(FSMState.ARMED, 0)
        self.assertEqual(m.transition(FSMState.IDLE, 301), FSMState.COOLDOWN)
        self.assertEqual(m.transition(FSMState.IDLE, 361), FSMState.IDLE)
        m = SymbolStateMachine(setup_ttl=300, cooldown=60)
        m.transition(FSMState.ARMED, 0)
        m.transition(FSMState.VALIDATING, 1)
        self.assertEqual(m.transition(FSMState.MANAGING, 301), FSMState.COOLDOWN)
        self.assertEqual(m.transition(FSMState.IDLE, 361), FSMState.IDLE)
        self.assertEqual(m.regime_gate(0.1, 1, 'breakout'), 'NO_TRADE')
        self.assertTrue(NetEVCalculator.veto(100, 99, 0.003, 0.2)[0])
        self.assertLessEqual(RiskFirewall().size_linear(10000, 100, 99, 0.01) * 1.01, 50.00001)

    def test_inverse_quanto_drawdown(self):
        f = RiskFirewall()
        self.assertGreater(f.size_inverse(1, 100, 99, 0.001, 1), 0)
        self.assertGreater(f.size_quanto(10000, 100, 99, 0.01, 2), 0)
        self.assertEqual(f.record_day(10000, 200), 'HALT')

    def test_intent_dedupe(self):
        i = ExecutionIntent('X', '1m', 1, 's', 'long', 1, 10, 9, 12)
        r = IdempotencyRegistry()
        self.assertTrue(r.add(i))
        self.assertFalse(r.add(i))
        self.assertTrue(i.stop_order['reduce_only'])
if __name__ == '__main__':
    unittest.main()
