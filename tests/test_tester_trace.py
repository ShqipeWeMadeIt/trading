"""Synthetic v0.1 scenario coverage and trace rejection checks."""
import unittest

from mql5.compare_trace import compare, expected_events


class TesterTraceTests(unittest.TestCase):
    def test_scenarios(self):
        events = list(expected_events())
        trades = [e for e in events if e[0] == "TRADE"]
        self.assertEqual([e[7] for e in trades], ["stop", "target", "session_end", "delayed_session_end"])
        self.assertEqual([e[4] for e in trades], [1, -1, 1, 1])
        self.assertTrue(all(e[2] - e[1] == 7 for e in trades))
        self.assertLess(trades[0][6], trades[0][5] - 2)
        self.assertEqual(events[-1], ["END", 33])
        # The deliberately incomplete Wednesday never opened a position.
        from datetime import UTC, datetime
        wednesday = [e for e in events if e[0] == "MARK" and
                     datetime.fromtimestamp(e[1], UTC).weekday() == 2]
        self.assertTrue(wednesday)
        self.assertTrue(all(e[-1] == 0 for e in wednesday))

    def test_comparison_rejects_changed_or_missing_mark(self):
        lines = ["V01" + ",".join(map(str, event)) for event in expected_events()]
        self.assertEqual(compare(lines), 38)
        with self.assertRaises(ValueError):
            compare(lines[:-1])
        lines[0] = lines[0].replace("10000.0", "9999.0")
        with self.assertRaises(ValueError):
            compare(lines)
