"""Platform status: which feature flags are ON. Public and secret-free (no values, only names and states)."""

from __future__ import annotations

from app.api.deps import SettingsDep
from app.core.features import describe
from app.domain.schemas import FeatureFlagOut, FeatureReport
from fastapi import APIRouter

router = APIRouter(prefix="/v1", tags=["platform"])


@router.get(
    "/platform/features",
    response_model=FeatureReport,
    summary="Feature flag states (no authentication; no secret values)",
    description="Lists every FEATURE_* flag with its default, whether it is ON, what it requires and what remains unverified when it is ON.",
)
async def feature_report(settings: SettingsDep) -> FeatureReport:
    flags = [FeatureFlagOut(**item) for item in describe(settings.features)]
    return FeatureReport(app_env=settings.app_env, flags=flags, enabled=[f.name for f in flags if f.enabled])
