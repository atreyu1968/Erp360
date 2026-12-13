"""Run the complete-chain benchmark explicitly, using only a disposable test database."""
import argparse,json
from test_crm_sales_finance import FinancialTrace
import test_v03 as base

def run(size,repeats):
    original=base.erp.DB
    case=FinancialTrace(methodName='test_complete_chain_benchmark')
    try:
        case.setUp()
        return case.complete_chain_benchmark(size,repeats)
    finally:
        try:case.doCleanups()
        finally:base.erp.DB=original

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--size',type=int,default=225,choices=range(1,2001),metavar='1..2000')
    p.add_argument('--repeats',type=int,default=3,choices=range(1,11))
    a=p.parse_args()
    print(json.dumps(run(a.size,a.repeats),indent=2,ensure_ascii=False))
