"""Pruebas con los ejercicios de clase.   python3 -m unittest discover tests"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cpm", ROOT / "api" / "cpm.py")
cpm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cpm)


def tabla(filas):
    return {"activities": [{"id": a, "desc": "", "preds": p, "dur": d} for a, p, d in filas]}


EJ_CLASE = tabla([("A", "", 1), ("B", "A", 3), ("C", "A", 7), ("D", "B", 5),
                  ("E", "B", 8), ("F", "C,D", 4), ("G", "E,F", 1)])
EJ_SHOPPING = tabla([("A", "-", 5), ("B", "-", 6), ("C", "A", 4), ("D", "A", 3), ("E", "A", 1),
                     ("F", "E", 4), ("G", "D, F", 14), ("H", "B, C", 12), ("I", "G, H", 2)])


class TestCPM(unittest.TestCase):
    def test_ejemplo_clase(self):
        r = cpm.solve(EJ_CLASE)
        self.assertEqual(r["duration"], 14)
        self.assertEqual([c["label"] for c in r["critical_paths"]], ["A-B-D-F-G"])
        self.assertEqual([n["tip"] for n in r["nodes"]], [0, 1, 4, 9, 13, 14])
        self.assertEqual([n["ttt"] for n in r["nodes"]], [0, 1, 4, 9, 13, 14])
        hol = {a["id"]: a["ht"] for a in r["activities"]}
        self.assertEqual(hol["C"], 1)
        self.assertEqual(hol["E"], 1)
        self.assertEqual(r["dummies"], [])

    def test_shopping_center(self):
        r = cpm.solve(EJ_SHOPPING)
        self.assertEqual(r["duration"], 26)
        self.assertEqual([c["label"] for c in r["critical_paths"]], ["A-E-F-G-I"])
        a = {x["id"]: x for x in r["activities"]}
        self.assertEqual((a["B"]["ip"], a["B"]["tp"], a["B"]["it"], a["B"]["tt"]), (0, 6, 6, 12))
        self.assertEqual((a["H"]["ip"], a["H"]["tp"], a["H"]["it"], a["H"]["tt"]), (9, 21, 12, 24))
        self.assertEqual(len(r["paths"]), 4)
        self.assertEqual(len(r["nodes"]), 7)

    def test_ficticia(self):
        r = cpm.solve(tabla([("A", "", 2), ("B", "", 3), ("C", "A", 2), ("D", "A,B", 4), ("E", "C,D", 1), ("F", "A,B", 4)]))
        self.assertEqual(r["duration"], 8)
        self.assertEqual(len(r["dummies"]), 1)

    def test_paralelas(self):
        # A y B salen y llegan a los mismos nodos → se necesita una ficticia
        r = cpm.solve(tabla([("A", "", 2), ("B", "", 5), ("C", "A,B", 1)]))
        self.assertEqual(r["duration"], 6)
        self.assertEqual(len(r["dummies"]), 1)
        pares = {(x["i"], x["j"]) for x in r["activities"]}
        self.assertEqual(len(pares), 3)

    def test_ciclo(self):
        with self.assertRaises(cpm.CPMError):
            cpm.solve(tabla([("A", "C", 1), ("B", "A", 1), ("C", "B", 1)]))

    def test_predecesora_inexistente(self):
        with self.assertRaises(cpm.CPMError):
            cpm.solve(tabla([("A", "", 1), ("B", "Z", 1)]))

    def test_redundante(self):
        r = cpm.solve(tabla([("A", "", 1), ("B", "A", 2), ("C", "A,B", 3)]))
        self.assertEqual(r["duration"], 6)
        self.assertTrue(any("implícita" in w for w in r["warnings"]))

    def test_red_aleatoria_coincide_con_cpm_directo(self):
        import random
        rnd = random.Random(7)
        for _ in range(150):
            n = rnd.randint(2, 14)
            ids = [chr(65 + i) for i in range(n)]
            filas, dur = [], {}
            for i, a in enumerate(ids):
                preds = [p for p in ids[:i] if rnd.random() < 0.3]
                d = rnd.randint(0, 9)
                dur[a] = d
                filas.append((a, ",".join(preds), d))
            r = cpm.solve(tabla(filas))
            # CPM directo sobre actividades
            ef = {}
            for a, p, d in filas:
                ps = [x for x in p.split(",") if x]
                ef[a] = max((ef[x] for x in ps), default=0) + d
            self.assertAlmostEqual(r["duration"], max(ef.values()))
            for act in r["activities"]:
                ps = [x for x in act["preds"]]
                self.assertAlmostEqual(act["ip"], max((ef[x] for x in ps), default=0))
            self.assertTrue(r["critical_paths"])
            self.assertTrue(r["svg"].startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
