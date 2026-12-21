import unittest
from trading_lab.inspect_repeat import inspect_rows


def row(ts, price='100', volume='0'):
    return [ts,price,'103',volume]


class RepeatInspectionTests(unittest.TestCase):
    def setUp(self):
        self.a=row('20201025 190000045');self.b=row('20201025 195959289','101');self.c=row('20201025 200000100')

    def test_exact_repeat_candidate(self):
        r=inspect_rows([self.a,self.b,self.a,self.b,self.c])
        self.assertEqual(r['status'],'exact_repeat_candidate')
        self.assertEqual((r['first_row'],r['length'],r['second_block_first_row'],r['physical_rows']),(1,2,3,5))

    def test_differing_volume_or_truncation_unresolved(self):
        for rows in ([self.a,self.b,self.a,row(self.b[0],'101','1'),self.c],[self.a,self.b,self.a]):
            self.assertEqual(inspect_rows(rows)['status'],'unresolved')

    def test_other_reversal_and_no_reversal(self):
        self.assertEqual(inspect_rows([self.a,self.b,self.a,self.b,self.c,self.a])['status'],'unresolved')
        self.assertEqual(inspect_rows([self.a,self.b,self.c])['status'],'no_reversal')

    def test_ambiguous_start_unresolved(self):
        self.assertEqual(inspect_rows([self.a,self.a,self.b,self.a,self.b,self.c])['status'],'unresolved')


if __name__=='__main__':unittest.main()
