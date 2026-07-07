import os
import tempfile
import unittest

import numpy as np
import pandas as pd

from trajectory_studio_port.overlay_compare import load_latlon


class OverlayCompareMMLoadTests(unittest.TestCase):
    def _csv(self, rows):
        handle, path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        pd.DataFrame(rows).to_csv(path, index=False)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        return path

    def test_mm_column_preserves_labels_and_drops_invalid_rows(self):
        path = self._csv(
            [
                {"Latitude_deg": 10.0, "Longitude_deg": 20.0, "Altitude": 100.0, "MM": ""},
                {"Latitude_deg": 11.0, "Longitude_deg": 21.0, "Altitude": 101.0, "MM": "MM-01"},
                {"Latitude_deg": "bad", "Longitude_deg": 22.0, "Altitude": 102.0, "MM": "MM-DROP"},
                {"Latitude_deg": 12.0, "Longitude_deg": 23.0, "Altitude": 103.0, "MM": "  MM-02  "},
            ]
        )

        data = load_latlon(path)

        self.assertEqual(data["mmcol"], "MM")
        self.assertEqual(data["latcol"], "Latitude_deg")
        self.assertEqual(data["loncol"], "Longitude_deg")
        self.assertEqual(data["altcol"], "Altitude")
        self.assertEqual(data["lat"].tolist(), [10.0, 11.0, 12.0])
        self.assertEqual(data["mm_mask"].tolist(), [False, True, True])
        self.assertEqual(data["mm_label"].tolist(), ["", "MM-01", "MM-02"])

    def test_csv_without_mm_gets_empty_marker_arrays(self):
        path = self._csv(
            [
                {"Latitude": 10.0, "Longitude": 20.0},
                {"Latitude": 11.0, "Longitude": 21.0},
            ]
        )

        data = load_latlon(path)

        self.assertIsNone(data["mmcol"])
        self.assertFalse(np.asarray(data["mm_mask"]).any())
        self.assertEqual(data["mm_label"].tolist(), ["", ""])


if __name__ == "__main__":
    unittest.main()
