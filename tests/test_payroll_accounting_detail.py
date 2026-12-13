import unittest
from fastapi import HTTPException
from payroll_accounting import concept_items,build_detailed

class DetailedAccountingTests(unittest.TestCase):
    def setUp(self):
        self.lines=[
            dict(id=1,code='BASE',label='Base',kind='salary',amount_cents=100000),
            dict(id=2,code='PLUS',label='Plus',kind='salary',amount_cents=50000),
            dict(id=3,code='DIETA',label='Dieta',kind='non_salary',amount_cents=10000),
            dict(id=4,code='ANT',label='Anticipo',kind='deduction',amount_cents=5000)]
        self.t=dict(salary_cents=150000,non_salary_cents=10000,manual_deductions_cents=5000,
            worker_contributions_cents=10000,employer_contributions_cents=30000,
            withholding_cents=15000,net_cents=130000)
    def test_multiple_accounts(self):
        items=concept_items(self.t,self.lines)
        codes=['640001','640002','629','460','642','476','4751','465']
        accounts={v['role']:dict(id=n+1,code=c,name=c,revision=0) for n,(v,c) in enumerate(zip(items,codes))}
        p=build_detailed(items,accounts)
        self.assertEqual(p['debit_cents'],190000)
        self.assertEqual(p['credit_cents'],190000)
        self.assertEqual(p['lines'][1]['account_code'],'640002')
        self.assertEqual(p['lines'][3]['credit_cents'],5000)
        self.assertEqual(p['lines'][3]['concept_code'],'ANT')
        with self.assertRaises(HTTPException):build_detailed(items,{})
        with self.assertRaises(HTTPException):concept_items({**self.t,'salary_cents':149999},self.lines)
        with self.assertRaises(HTTPException):concept_items(self.t,self.lines+[self.lines[0]])
        with self.assertRaises(HTTPException):concept_items({**self.t,'net_cents':-1},self.lines)
