"""Positive synthetic handoffs plus deliberate calculation/lineage corruption."""
from contextlib import redirect_stdout
import io
import csv
import json
from pathlib import Path
import shutil
import unittest
from uuid import uuid4
from individual_project.Multihazard.risk.simulated_loss import execute as run_loss
from individual_project.Multihazard.vulnerability.synthetic_demo import run as demo
from individual_project.Multihazard.validation.simulation import execute


class SimulationAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(__file__).resolve().parent/('.test_simulation_'+uuid4().hex)
        with redirect_stdout(io.StringIO()):demo(cls.root)
        cls.verification=json.loads((cls.root/'verification.json').read_text())
        cls.risk=Path(cls.verification['risk'])/'handoff.json'

    @classmethod
    def tearDownClass(cls):
        target=cls.root.resolve()
        assert target.parent==Path(__file__).resolve().parent and target.name.startswith('.test_simulation_')
        shutil.rmtree(target)

    def audit(self):
        with redirect_stdout(io.StringIO()):out=execute(self.root/'validation.json',output_root=self.root)
        return json.loads((out/'handoff.json').read_text())

    def mutate(self,path,transform):
        old=path.read_bytes()
        try:
            data=json.loads(old);transform(data);path.write_text(json.dumps(data))
            self.assertEqual(self.audit()['status'],'FAIL')
        finally:path.write_bytes(old)

    def test_positive_arithmetic_remains_scientifically_incomplete(self):
        audit=self.audit()
        self.assertEqual(audit['status'],'INCOMPLETE')
        self.assertFalse(any(c['status']=='FAIL' for c in audit['checks']))

    def test_wrong_loss_detected(self):
        self.mutate(self.risk,lambda data:data['loss_rows'][0].update(simulated_economic_loss_usd=12345))

    def test_flood_band_uses_agent3_cutoffs(self):
        row = next(r for r in json.loads(self.risk.read_text())['loss_report_rows'] if r['hazard']=='flood')
        self.assertEqual(row['reported_threshold'],'(3, 6] ft')
        self.assertAlmostEqual(row['simulated_economic_loss_usd'],row['exposed_acres']*500*.25)

    def test_missing_intensity_cannot_become_zero_loss(self):
        def corrupt(data):
            next(r for r in data['loss_rows'] if r['period']=='missing')['simulated_economic_loss_usd']=0
        self.mutate(self.risk,corrupt)

    def test_zero_exposure_is_hidden_and_unknown_is_kept(self):
        handoff=json.loads(self.risk.read_text())
        self.assertTrue(any(r['exposed_acres']==0 for r in handoff['loss_rows']))
        with (self.risk.parent/'simulated_loss.csv').open(newline='') as stream:
            rows=list(csv.DictReader(stream))
        self.assertFalse(any(r['exposure acre'] and float(r['exposure acre'])==0 for r in rows))
        self.assertTrue(any(not r['exposure acre'] for r in rows))
        config=json.loads((self.root/'risk.json').read_text())
        opt_in=self.root/'risk_show_zeros.json'
        opt_in.write_text(json.dumps(dict(config,include_zero_exposure=True)))
        with redirect_stdout(io.StringIO()):output=run_loss(opt_in,output_root=self.root)
        with (output/'simulated_loss.csv').open(newline='') as stream:
            self.assertTrue(any(r['exposure acre'] and float(r['exposure acre'])==0 for r in csv.DictReader(stream)))

    def test_source_hash_change_detected(self):
        vp=Path(self.verification['vulnerability'])/'handoff.json'
        self.mutate(vp,lambda data:data.update(input_handoff_sha256='wrong'))

    def test_wrong_run_id_rejected(self):
        config=json.loads((self.root/'validation.json').read_text());config['risk_run_id']='wrong'
        path=self.root/'wrong_run.json';path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError,'run ID'):execute(path,output_root=self.root)

    def test_csv_tampering_detected(self):
        path=self.risk.parent/'simulated_loss.csv';old=path.read_bytes()
        try:
            path.write_bytes(old.replace(b'crop ID',b'ALTERED',1))
            self.assertEqual(self.audit()['status'],'FAIL')
        finally:path.write_bytes(old)


if __name__=='__main__':unittest.main()
