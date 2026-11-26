import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORYBOARD_PATH = ROOT / "storyboard.json"
SCHEMA_PATH = ROOT / "schema" / "storyboard.schema.json"
OUTPUTS_DIR = ROOT / "outputs"
CACHE_DIR = OUTPUTS_DIR / ".cache"
RUNS_LOG_PATH = ROOT / "runs.jsonl"


def load_env(env_path: Path | None = None) -> None:
    """Load key=value pairs from .env into os.environ without overriding existing vars."""
    path = env_path or (ROOT / ".env")
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_storyboard() -> dict:
    """Load and parse storyboard.json using UTF-8."""
    with STORYBOARD_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def find_binary(name: str) -> str:
    """Locate a CLI executable on PATH or standard Windows WinGet locations."""
    found = shutil.which(name)
    if found:
        return found

    if os.name == "nt" and name in {"ffmpeg", "ffprobe"}:
        winget_root = (
            Path.home()
            / "AppData"
            / "Local"
            / "Microsoft"
            / "WinGet"
            / "Packages"
        )
        if winget_root.exists():
            matches = sorted(winget_root.glob(f"*FFmpeg*/**/bin/{name}.exe"))
            if matches:
                return str(matches[-1])

    raise FileNotFoundError(
        f"Required binary '{name}' not found on PATH. Install it and retry."
    )


def find_font(prefer_ethiopic: bool = False) -> str | None:
    """Locate an installed TTF/OTF font suitable for titles or Ge'ez script."""
    candidates = []
    if os.name == "nt":
        fonts_dir = Path("C:/Windows/Fonts")
        if prefer_ethiopic:
            candidates.extend([
                fonts_dir / "nyala.ttf",
                fonts_dir / "ebrima.ttf",
                fonts_dir / "segoeui.ttf",
                fonts_dir / "arial.ttf",
            ])
        else:
            candidates.extend([
                fonts_dir / "segoeui.ttf",
                fonts_dir / "arial.ttf",
                fonts_dir / "calibri.ttf",
            ])
    else:
        candidates.extend([
            Path("/usr/share/fonts/truetype/noto/NotoSansEthiopic-Regular.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        ])

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def ffmpeg_filter_path(path: Path | str) -> str:
    """Escape a filesystem path for use inside an FFmpeg filter argument."""
    posix = Path(path).resolve().as_posix()
    return posix.replace(":", "\\:").replace("'", "\\'")


def run_subprocess(cmd: list[str], capture: bool = True) -> subprocess.CompletedProcess:
    """Run an external command and raise a descriptive RuntimeError on failure."""
    result = subprocess.run(
        cmd,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        raise RuntimeError(
            f"Command failed ({result.returncode}): {' '.join(cmd)}\n{stderr}"
        )
    return result


def compute_hash(payload: object) -> str:
    """Return a deterministic SHA-256 hex digest for JSON-serializable inputs."""
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of an existing file."""
    hasher = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


class CacheManager:
    """Per-stage input-hash cache stored under outputs/.cache/<stage>.json."""

    def __init__(self, stage: str):
        self.stage = stage
        self.path = CACHE_DIR / f"{stage}.json"
        self.entries: dict[str, dict] = {}
        if self.path.exists():
            try:
                self.entries = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.entries = {}

    def is_valid(self, item_id: str, input_hash: str, output_path: Path) -> bool:
        """Return True when cached hash matches and output file exists on disk."""
        entry = self.entries.get(item_id)
        if not entry:
            return False
        return entry.get("hash") == input_hash and output_path.exists()

    def update(self, item_id: str, input_hash: str, output_path: Path) -> None:
        """Record a successful build for item_id and persist the manifest."""
        self.entries[item_id] = {
            "hash": input_hash,
            "output": str(output_path.relative_to(ROOT))
            if output_path.is_relative_to(ROOT)
            else str(output_path),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.entries, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


def log_run(
    *,
    stage: str,
    shot_id: str | None,
    model: str,
    provider: str,
    parameters: dict,
    seed: int | None,
    latency_ms: float,
    status: str,
    output_path: Path | str | None = None,
    cache_hit: bool = False,
    cost_usd: float = 0.0,
    gpu_minutes: float = 0.0,
    error: str | None = None,
) -> None:
    """Append one structured model/stage execution record to runs.jsonl."""
    rel_output = None
    if output_path is not None:
        path_obj = Path(output_path)
        rel_output = (
            path_obj.relative_to(ROOT).as_posix()
            if path_obj.is_relative_to(ROOT)
            else str(path_obj)
        )

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "shot_id": shot_id,
        "provider": provider,
        "model": model,
        "parameters": parameters,
        "seed": seed,
        "latency_ms": round(latency_ms, 2),
        "gpu_minutes": round(gpu_minutes, 4),
        "cost_usd": round(cost_usd, 6),
        "cache_hit": cache_hit,
        "status": status,
        "output_path": rel_output,
        "error": error,
    }
    with RUNS_LOG_PATH.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def retry_call(fn, retries: int = 3, base_delay: float = 1.5):
    """Execute fn() with exponential backoff on transient failures."""
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            return fn()
        except (urllib.error.URLError, TimeoutError, RuntimeError) as error:
            last_error = error
            if attempt == retries:
                break
            delay = base_delay * (2 ** (attempt - 1))
            print(
                f"  Retry {attempt}/{retries - 1} after error: {error} "
                f"(waiting {delay:.1f}s)"
            )
            time.sleep(delay)
    raise last_error


def http_post_json(
    url: str,
    payload: dict,
    headers: dict[str, str],
    timeout: int = 120,
) -> tuple[bytes, dict]:
    """Send an HTTP POST JSON request and return (raw_bytes, response_headers)."""
    body = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json", **headers}
    request = urllib.request.Request(
        url, data=body, headers=req_headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(), dict(response.headers.items())
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"HTTP {error.code} from {url}: {detail[:500]}"
        ) from error


def probe_duration_seconds(media_path: Path) -> float:
    """Measure media duration in seconds using ffprobe."""
    ffprobe = find_binary("ffprobe")
    result = run_subprocess([
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ])
    return float(result.stdout.strip())
