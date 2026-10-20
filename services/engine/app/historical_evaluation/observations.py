"""A10B5 sealed observation shards: the deterministic source of truth.

The accepted A10 artifact contract (design §14.1) makes the per-observation
stream authoritative and derives every aggregate *from* it. This module
persists that stream, and nothing else: it classifies nothing, scores
nothing and reads no provider.

Three properties are load-bearing.

**Streaming and bounded.** Rows are written as they are produced and folded
into a running sha256. No observation list is retained, so memory is
independent of how many a shard yields.

**Sealed or absent.** Rows go to a temporary file; only once the stream has
finished is the data renamed into place and the header written. The header
is the completion marker, so a partial or interrupted shard has no header
and can never read as ``COMPLETE``.

**Identity is bound, paths are not.** The header carries the dataset,
series, A10B4 shard and selection identities, every applicable version, the
observation count and the content hash. No absolute path enters any of
them -- the root is operational context.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from .aggregation import AGGREGATION_CONTRACT_VERSION, Observation
from .cross_asset_dataset import write_json_atomic
from .errors import HistoricalEvaluationError

__all__ = [
    "OBSERVATION_SHARD_VERSION",
    "ObservationShardError",
    "ObservationShardWriter",
    "SealedObservationShard",
    "iter_sealed_observations",
    "observation_data_path",
    "observation_header_path",
    "read_sealed_shard",
]

OBSERVATION_SHARD_VERSION = "a10b5-observation-shard-v0.1"

#: Canonical NDJSON: one sorted, separator-free JSON object per line. The
#: smallest existing convention in the repository that streams -- the same
#: canonical `json.dumps` settings the dataset and checkpoint writers use.
_JSON = {"separators": (",", ":"), "sort_keys": True}

_HEADER_FIELDS = frozenset(
    {
        "observation_shard_version",
        "aggregation_contract_version",
        "identity",
        "observation_count",
        "content_hash",
    }
)


class ObservationShardError(HistoricalEvaluationError):
    """An observation shard refused to read as complete."""

    code = "HISTORICAL_OBSERVATION_SHARD_ERROR"


def observation_data_path(directory: Path, year: int) -> Path:
    return directory / f"{year}.observations.ndjson"


def observation_header_path(directory: Path, year: int) -> Path:
    return directory / f"{year}.observations.json"


@dataclass(frozen=True)
class SealedObservationShard:
    """A completed shard's header, verified against its own bytes."""

    identity: Mapping[str, object]
    observation_count: int
    content_hash: str
    data_path: Path

    def digest(self) -> str:
        """The shard's own identity digest. Excludes the path by construction."""
        return _sha256_json(
            {
                "observation_shard_version": OBSERVATION_SHARD_VERSION,
                "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
                "identity": dict(self.identity),
                "observation_count": self.observation_count,
                "content_hash": self.content_hash,
            }
        )


def _sha256_json(payload: object) -> str:
    return hashlib.sha256(json.dumps(payload, **_JSON).encode()).hexdigest()  # type: ignore[arg-type]


class ObservationShardWriter:
    """Write one shard's observation stream, then seal it atomically.

    Used as a context manager. Leaving the block without ``seal()`` -- an
    exception, an interruption -- removes the temporary data and writes no
    header, so nothing partial survives in a readable state.
    """

    def __init__(self, directory: Path, year: int, *, identity: Mapping[str, object]):
        self._directory = directory
        self._year = year
        self._identity = dict(identity)
        self._temporary = observation_data_path(directory, year).with_name(
            f"{year}.observations.ndjson.tmp"
        )
        self._digest = hashlib.sha256(f"{OBSERVATION_SHARD_VERSION}\n".encode())
        self._count = 0
        self._handle = None

    def __enter__(self) -> ObservationShardWriter:
        self._directory.mkdir(parents=True, exist_ok=True)
        self._handle = self._temporary.open("w", encoding="utf-8")
        return self

    def __exit__(self, *_: object) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None
        self._temporary.unlink(missing_ok=True)

    def write(self, observation: Observation) -> None:
        assert self._handle is not None, "writer is not open"
        line = json.dumps(observation.payload(), **_JSON)  # type: ignore[arg-type]
        self._handle.write(line + "\n")
        self._digest.update(line.encode())
        self._digest.update(b"\n")
        self._count += 1

    @property
    def observation_count(self) -> int:
        return self._count

    def seal(self) -> SealedObservationShard:
        """Publish the data, then the header. In that order, deliberately."""
        assert self._handle is not None, "writer is not open"
        self._handle.flush()
        os.fsync(self._handle.fileno())
        self._handle.close()
        self._handle = None

        data = observation_data_path(self._directory, self._year)
        os.replace(self._temporary, data)
        _fsync_directory(self._directory)

        shard = SealedObservationShard(
            identity=self._identity,
            observation_count=self._count,
            content_hash=self._digest.hexdigest(),
            data_path=data,
        )
        # The header lands last and is therefore the completion marker: if
        # it exists, the rows it describes are already fully on disk.
        write_json_atomic(
            observation_header_path(self._directory, self._year),
            {
                "observation_shard_version": OBSERVATION_SHARD_VERSION,
                "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
                "identity": self._identity,
                "observation_count": self._count,
                "content_hash": shard.content_hash,
            },
        )
        return shard


def _fsync_directory(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def read_sealed_shard(
    directory: Path, year: int, *, expected_identity: Mapping[str, object] | None = None
) -> SealedObservationShard | None:
    """A shard's header when it is complete and self-consistent, else ``None``.

    Verification re-reads the rows and recomputes the hash and count, so a
    truncated, appended-to or edited data file is rejected even though its
    header is intact -- and vice versa. Absent, unparseable, wrong-field-set
    and identity-mismatched shards are all simply absent.
    """
    header_path = observation_header_path(directory, year)
    try:
        stored = json.loads(header_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(stored, dict) or set(stored) != _HEADER_FIELDS:
        return None
    if stored["observation_shard_version"] != OBSERVATION_SHARD_VERSION:
        return None
    if stored["aggregation_contract_version"] != AGGREGATION_CONTRACT_VERSION:
        return None
    identity = stored["identity"]
    count = stored["observation_count"]
    content_hash = stored["content_hash"]
    if not isinstance(identity, dict) or not isinstance(content_hash, str):
        return None
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        return None
    if expected_identity is not None and identity != dict(expected_identity):
        return None

    data = observation_data_path(directory, year)
    digest = hashlib.sha256(f"{OBSERVATION_SHARD_VERSION}\n".encode())
    observed = 0
    try:
        with data.open(encoding="utf-8") as handle:
            for line in handle:
                digest.update(line.rstrip("\n").encode())
                digest.update(b"\n")
                observed += 1
    except OSError:
        return None
    if observed != count or digest.hexdigest() != content_hash:
        return None
    return SealedObservationShard(
        identity=identity,
        observation_count=count,
        content_hash=content_hash,
        data_path=data,
    )


def iter_sealed_observations(shard: SealedObservationShard) -> Iterator[Observation]:
    """Stream a verified shard's observations back, one row at a time.

    This is what makes the stream authoritative rather than a by-product: an
    arbitrary UTC sub-window can be re-aggregated from it by filtering, with
    no signal, strategy or risk logic re-run.
    """
    with shard.data_path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            try:
                payload = json.loads(line)
            except ValueError as exc:
                raise ObservationShardError(
                    f"observation row {number} is not canonical JSON"
                ) from exc
            yield Observation.from_payload(payload)
