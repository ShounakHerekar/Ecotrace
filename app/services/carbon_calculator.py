from typing import List, Tuple
from app.core.config import settings
from app.models.schemas import TelemetryPayload

def calculate_carbon_footprint(telemetry: TelemetryPayload) -> Tuple[float, List[str]]:
    """
    Computes static carbon footprint based on emission factor constants.
    Returns:
        tuple: (total_co2_kg, audit_trail_list)
    """
    audit = []
    total = 0.0
    
    # 1. Transport emissions
    dist = telemetry.distance_miles
    if dist > 0:
        mode = telemetry.transport_mode.lower()
        factor = 0.0
        mode_label = "unknown transit"
        
        if mode == "drive_gas":
            factor = settings.CO2E_DRIVE_GAS
            mode_label = "gasoline vehicle"
        elif mode == "drive_ev":
            factor = settings.CO2E_DRIVE_EV
            mode_label = "electric vehicle"
        elif mode == "bus":
            factor = settings.CO2E_BUS
            mode_label = "public bus"
        elif mode == "rail":
            factor = settings.CO2E_RAIL
            mode_label = "train/metro"
        elif mode == "walk_bike":
            factor = settings.CO2E_WALK_BIKE
            mode_label = "walking/cycling"
        
        co2 = dist * factor
        total += co2
        audit.append(f"Transport: {dist:.1f} miles via {mode_label} ({factor:.2f} kg CO2e/mi) = {co2:.2f} kg CO2e")
        
    # 2. Electricity emissions
    kwh = telemetry.electricity_kwh
    if kwh > 0:
        co2 = kwh * settings.CO2E_ELECTRICITY_KWH
        total += co2
        audit.append(f"Electricity: {kwh:.1f} kWh consumed ({settings.CO2E_ELECTRICITY_KWH:.2f} kg CO2e/kWh) = {co2:.2f} kg CO2e")

    # 3. Gas liters emissions
    liters = telemetry.gas_liters
    if liters > 0:
        co2 = liters * settings.CO2E_GAS_LITER
        total += co2
        audit.append(f"Gasoline combustion: {liters:.1f} liters ({settings.CO2E_GAS_LITER:.2f} kg CO2e/L) = {co2:.2f} kg CO2e")

    # 4. Digital emissions
    gb = telemetry.digital_gb
    if gb > 0:
        co2 = gb * settings.CO2E_DIGITAL_GB
        total += co2
        audit.append(f"Digital carbon: {gb:.1f} GB data transferred ({settings.CO2E_DIGITAL_GB:.3f} kg CO2e/GB) = {co2:.2f} kg CO2e")

    # 5. Consumption spend emissions
    spend = telemetry.spend_dollars
    if spend > 0:
        cat = telemetry.spend_category.lower()
        factor = settings.CO2E_SPEND_GENERAL
        cat_label = "general shopping"
        
        if cat == "food":
            factor = settings.CO2E_SPEND_FOOD
            cat_label = "food & dining"
        elif cat == "clothing":
            factor = settings.CO2E_SPEND_CLOTHING
            cat_label = "apparel & fast fashion"
        elif cat == "fuel":
            factor = settings.CO2E_SPEND_FUEL
            cat_label = "direct fuel purchase"
        
        co2 = spend * factor
        total += co2
        audit.append(f"Spend: ${spend:.2f} on {cat_label} ({factor:.2f} kg CO2e/$) = {co2:.2f} kg CO2e")

    if not audit:
        audit.append("No active telemetry detected for this period. Base footprint is 0.00 kg CO2e.")

    return round(total, 2), audit
