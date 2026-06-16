import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # API settings
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    DEBUG: bool = True

    # LLM Settings
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    LLM_PROVIDER: str = "gemini"  # "gemini" or "openai"
    LLM_MODEL: str = "gemini-3.5-flash"

    # Default Emission Factors (in kg CO2e per unit)
    # Transport (per mile)
    CO2E_DRIVE_GAS: float = 0.36  # Average internal combustion vehicle
    CO2E_DRIVE_EV: float = 0.08   # EV charging from average grid
    CO2E_BUS: float = 0.15        # Public diesel bus per passenger mile
    CO2E_RAIL: float = 0.08       # Train/Metro per passenger mile
    CO2E_WALK_BIKE: float = 0.00  # Zero emissions

    # Energy
    CO2E_ELECTRICITY_KWH: float = 0.39  # US national average grid intensity (~390g CO2e/kWh)
    CO2E_GAS_LITER: float = 2.31        # Combustion of 1L gasoline

    # Digital Footprint (per GB of data)
    CO2E_DIGITAL_GB: float = 0.02       # Data transmission + server processing energy (~20g/GB)

    # Consumption Spend Category (kg CO2e per USD)
    CO2E_SPEND_FOOD: float = 0.22       # Groceries, dining out
    CO2E_SPEND_CLOTHING: float = 0.15   # Apparel & fast fashion
    CO2E_SPEND_FUEL: float = 1.20       # Direct fossil fuels (e.g. at gas pumps)
    CO2E_SPEND_GENERAL: float = 0.10    # Miscellaneous goods

    # Configure Pydantic to read from environment variables or a .env file
    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
