import unittest
from app.models.schemas import TelemetryPayload, RawClientLogInput
from app.services.carbon_calculator import calculate_carbon_footprint
from app.api.v1.simulator import parse_raw_log

class TestCarbonFootprintApp(unittest.IsolatedAsyncioTestCase):
    
    def test_carbon_calculator_gas(self):
        # 1. Test carbon calculator for gas driving
        telemetry = TelemetryPayload(
            distance_miles=10.0,
            transport_mode="drive_gas"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 3.60) # 10.0 * 0.36
        self.assertTrue(any("via gasoline vehicle" in line for line in audit))

    def test_carbon_calculator_ev(self):
        # 2. Test carbon calculator for EV driving
        telemetry = TelemetryPayload(
            distance_miles=100.0,
            transport_mode="drive_ev"
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 8.00) # 100 * 0.08
        self.assertTrue(any("via electric vehicle" in line for line in audit))

    def test_carbon_calculator_digital(self):
        # 3. Test digital gigabytes calculations
        telemetry = TelemetryPayload(
            digital_gb=50.0
        )
        total, audit = calculate_carbon_footprint(telemetry)
        self.assertEqual(total, 1.00) # 50 * 0.02
        self.assertTrue(any("Digital carbon:" in line for line in audit))

    async def test_privacy_parsing_sms(self):
        # 4. Test on-device privacy parsing regex on SMS logs
        raw_log = RawClientLogInput(
            log_type="sms",
            content="BOFA Alert: Spent $42.50 at Chevron Gas Station on card ending in 4210."
        )
        result = await parse_raw_log(raw_log)
        
        # Verify card number is scrubbed
        self.assertNotIn("4210", result.scrubbed_content)
        self.assertIn("[SCRUBBED]", result.scrubbed_content)
        
        # Verify metric is extracted
        self.assertEqual(result.extracted_metric, 42.50)
        self.assertEqual(result.metric_unit, "USD")
        self.assertEqual(result.detected_category, "fuel")

    async def test_privacy_parsing_gps(self):
        # 5. Test GPS activity parsing
        raw_log = RawClientLogInput(
            log_type="location",
            content="GPS Speed: 12 mph, Distance: 8.5 miles on public bus #23."
        )
        result = await parse_raw_log(raw_log)
        self.assertEqual(result.extracted_metric, 8.5)
        self.assertEqual(result.metric_unit, "miles")
        self.assertEqual(result.detected_category, "bus")

    async def test_privacy_parsing_network(self):
        # 6. Test network log parsing
        raw_log = RawClientLogInput(
            log_type="network",
            content="Cellular monitor update: downloaded 1.5 GB data."
        )
        result = await parse_raw_log(raw_log)
        self.assertEqual(result.extracted_metric, 1.5)
        self.assertEqual(result.metric_unit, "GB")
        self.assertEqual(result.detected_category, "digital_gb")

if __name__ == '__main__':
    suite = unittest.TestLoader().loadTestsFromTestCase(TestCarbonFootprintApp)
    unittest.TextTestRunner(verbosity=2).run(suite)
