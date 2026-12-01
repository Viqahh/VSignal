"""The History schema mirror admits every application artifact type (no DB needed)."""

from app.history.models import HistoryArtifactType
from app.history.schema import _ARTIFACT_TYPE_SQL


def test_schema_mirror_admits_every_artifact_type():
    for member in HistoryArtifactType:
        assert f"'{member.value}'" in _ARTIFACT_TYPE_SQL, member
