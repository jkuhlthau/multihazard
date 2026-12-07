"""Readiness safeguards: susceptibility is never silently treated as crop loss."""
import unittest
from run import hazard_readiness


class RiskReadinessTests(unittest.TestCase):
    def test_susceptibility_percent_not_used_as_loss_fraction(self):
        result=hazard_readiness('drought',{'status':'computed_with_limitations','pct_low_storage':75},{})
        self.assertIsNone(result['potential_loss_usd'])
        self.assertEqual(result['status'],'not_ready_for_loss_estimation')
        self.assertIn('loss_response_input',result['missing_inputs'])

    def test_na_never_becomes_zero_dollars(self):
        result=hazard_readiness('hail',{'status':'not_applicable_no_local_reports'},{})
        self.assertEqual(result['status'],'not_applicable')
        self.assertIsNone(result['potential_loss_usd'])

    def test_flood_caveat_blocks_loss_even_with_paths(self):
        config={key:'unreviewed.json' for key in ['yield_input','price_input','loss_response_input']}
        result=hazard_readiness('flood',{'status':'provisional_depth_encoding'},config)
        self.assertIn('flood_depth_encoding_and_vintage_verification',result['missing_inputs'])
        self.assertIsNone(result['potential_loss_usd'])


if __name__=='__main__':unittest.main()
