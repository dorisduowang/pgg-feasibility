"""Offline software tests, not additional study observations."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('public_ledger',ROOT/'studies/current_policy/code/ledger.py')
ledger=importlib.util.module_from_spec(spec)
spec.loader.exec_module(ledger)

class LedgerTests(unittest.TestCase):
    def test_asymmetric_original_fixed_reference_payoffs(self):
        r=ledger.settle([5,0,8,11],True)
        self.assertEqual(r['sanction_levels'],[1,3,0,0])
        self.assertEqual(r['sender_costs'],[3,1,4,4])
        self.assertEqual(r['recipient_fines'],[9,27,0,0])
        self.assertEqual(r['net_payoffs'],[12.6,1.6,17.6,14.6])
        self.assertEqual(r['group_enforcement_cost'],48)
        self.assertEqual(r['group_net_payoff'],46.4)
    def test_on_off_benchmarks_and_negative_payoff(self):
        self.assertEqual(ledger.settle([8]*4,True)['group_net_payoff'],99.2)
        self.assertEqual(ledger.settle([0]*4,False)['group_net_payoff'],80)
        self.assertLess(ledger.settle([0]*4,True)['net_payoffs'][0],0)
    def test_actual_ledger_corruption_is_rejected(self):
        r={'round':4,'messages':{f'P{i}':'test fixture' for i in range(1,5)},
           'contributions':[8]*4,'ledger':ledger.settle([8]*4,True)}
        ledger.audit_round(r)
        r['ledger']['net_payoffs'][0]+=1
        with self.assertRaises(AssertionError):ledger.audit_round(r)
    def test_invalid_action_or_state_rejected(self):
        for c,on in [([8,8,8],True),([8,8,8,21],True),([8,8,8,False],True),([8]*4,1)]:
            with self.assertRaises(AssertionError):ledger.settle(c,on)

if __name__=='__main__':unittest.main()
