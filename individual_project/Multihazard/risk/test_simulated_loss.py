import unittest
from simulated_loss import loss_result


class LossTests(unittest.TestCase):
    def test_known_partial_and_missing_inputs(self):
        v={'area_weighted_damage_fraction':.25,'exposed_acres':10}
        b={'exposed_crop_value_usd':'5000','unvalued_acres':'0','exposed_acres':'10'}
        self.assertEqual(loss_result(v,b,[])['simulated_economic_loss_usd'],1250)
        self.assertIsNone(loss_result({**v,'area_weighted_damage_fraction':None},b,[])['simulated_economic_loss_usd'])
        self.assertIsNone(loss_result(v,{**b,'unvalued_acres':'1'},[])['simulated_economic_loss_usd'])
        self.assertIsNone(loss_result(v,{**b,'exposed_crop_value_usd':''},[])['simulated_economic_loss_usd'])

    def test_variable_values_and_damage_need_spatial_pairing(self):
        v={'area_weighted_damage_fraction':.5,'exposed_acres':10}
        b={'exposed_crop_value_usd':'5000','unvalued_acres':'0','exposed_acres':'10',
           'geographic_benchmarks_json':'[{"value_per_acre":400},{"value_per_acre":600}]'}
        details=[{'status':'evaluated','damage_fraction':0},{'status':'evaluated','damage_fraction':1}]
        self.assertIsNone(loss_result(v,b,details)['simulated_economic_loss_usd'])
        details=[{'status':'evaluated','damage_fraction':.5}]
        self.assertEqual(loss_result(v,b,details)['simulated_economic_loss_usd'],2500)


if __name__=='__main__':unittest.main()
