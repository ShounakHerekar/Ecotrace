"""
Application configuration and environment management.

Loads settings from environment variables and ``.env`` files using
Pydantic Settings, with validation for LLM provider names, API key
secrecy, and emission factor constants.
"""

import os
from typing import Any

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import (
    APP_DESCRIPTION,
    APP_TITLE,
    APP_VERSION,
    VALID_LLM_PROVIDERS,
)

__all__ = ["Settings", "settings"]


class Settings(BaseSettings):
    """Centralized application settings loaded from environment / .env file.

    Attributes:
        HOST: Bind address for the ASGI server.
        PORT: Bind port for the ASGI server.
        DEBUG: Enable debug mode and verbose logging.
        GEMINI_API_KEY: Google AI Studio API key (stored as SecretStr).
        OPENAI_API_KEY: OpenAI API key (stored as SecretStr).
        LLM_PROVIDER: Active LLM backend — ``gemini`` or ``openai``.
        LLM_MODEL: Model identifier for the chosen provider.

    The remaining attributes are **emission factor constants** expressed
    in kilograms of CO2-equivalent per unit.  They can be overridden via
    environment variables for region-specific deployments.
    """

    # --- Server ---
    HOST: str = Field(default="127.0.0.1", description="ASGI server bind address")
    PORT: int = Field(default=8000, ge=1, le=65535, description="ASGI server port")
    DEBUG: bool = Field(default=True, description="Enable debug mode")

    # --- LLM Provider ---
    GEMINI_API_KEY: SecretStr = Field(
        default=SecretStr(""),
        description="Google AI Studio API key",
    )
    OPENAI_API_KEY: SecretStr = Field(
        default=SecretStr(""),
        description="OpenAI API key",
    )
    LLM_PROVIDER: str = Field(
        default="gemini",
        description="Active LLM provider: 'gemini' or 'openai'",
    )
    LLM_MODEL: str = Field(
        default="gemini-3.5-flash",
        description="Model identifier for the chosen provider",
    )

    # --- Transport Emission Factors (kg CO2e per mile) ---
    CO2E_DRIVE_GAS: float = Field(
        default=0.36,
        gt=0,
        description="Average internal combustion vehicle (kg CO2e/mile)",
    )
    CO2E_DRIVE_EV: float = Field(
        default=0.08,
        gt=0,
        description="EV on average US grid (kg CO2e/mile)",
    )
    CO2E_BUS: float = Field(
        default=0.15,
        gt=0,
        description="Public diesel bus per passenger (kg CO2e/mile)",
    )
    CO2E_RAIL: float = Field(
        default=0.08,
        gt=0,
        description="Train/Metro per passenger (kg CO2e/mile)",
    )
    CO2E_WALK_BIKE: float = Field(
        default=0.00,
        ge=0,
        description="Walking/cycling zero-emission (kg CO2e/mile)",
    )

    # --- Energy Emission Factors ---
    CO2E_ELECTRICITY_KWH: float = Field(
        default=0.39,
        gt=0,
        description="US average grid intensity (kg CO2e/kWh)",
    )
    CO2E_GAS_LITER: float = Field(
        default=2.31,
        gt=0,
        description="Combustion of 1L gasoline (kg CO2e/L)",
    )

    # --- Digital Footprint ---
    CO2E_DIGITAL_GB: float = Field(
        default=0.02,
        gt=0,
        description="Data transmission + server processing (kg CO2e/GB)",
    )

    # --- Consumption Spend Factors (kg CO2e per USD) ---
    CO2E_SPEND_FOOD: float = Field(
        default=0.22,
        gt=0,
        description="Groceries and dining (kg CO2e/USD)",
    )
    CO2E_SPEND_CLOTHING: float = Field(
        default=0.15,
        gt=0,
        description="Apparel and fast fashion (kg CO2e/USD)",
    )
    CO2E_SPEND_FUEL: float = Field(
        default=1.20,
        gt=0,
        description="Direct fossil fuel purchases (kg CO2e/USD)",
    )
    CO2E_SPEND_GENERAL: float = Field(
        default=0.10,
        gt=0,
        description="Miscellaneous goods (kg CO2e/USD)",
    )

    # --- Validators ---

    @field_validator("LLM_PROVIDER")
    @classmethod
    def validate_llm_provider(cls, value: str) -> str:
        """Ensure ``LLM_PROVIDER`` is one of the supported providers.

        Raises:
            ValueError: If the provider is not in ``VALID_LLM_PROVIDERS``.
        """
        normalized = value.lower().strip()
        if normalized not in VALID_LLM_PROVIDERS:
            raise ValueError(
                f"LLM_PROVIDER must be one of {sorted(VALID_LLM_PROVIDERS)}, "
                f"got '{value}'."
            )
        return normalized

    # --- Pydantic Settings Config ---
    model_config = SettingsConfigDict(
        env_file=os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            ".env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Convenience Properties ---

    @property
    def app_title(self) -> str:
        """Return the application title constant."""
        return APP_TITLE

    @property
    def app_version(self) -> str:
        """Return the application version constant."""
        return APP_VERSION

    @property
    def app_description(self) -> str:
        """Return the application description constant."""
        return APP_DESCRIPTION

    def has_gemini_key(self) -> bool:
        """Check whether a non-empty Gemini API key is configured."""
        return bool(self.GEMINI_API_KEY.get_secret_value())

    def has_openai_key(self) -> bool:
        """Check whether a non-empty OpenAI API key is configured."""
        return bool(self.OPENAI_API_KEY.get_secret_value())


settings = Settings()
