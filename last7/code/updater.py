"""Install only attested LAST7 wheels, with an installation-local recovery journal."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import sysconfig
import tempfile
import zipfile
from contextlib import contextmanager
from email.parser import BytesParser
from dataclasses import asdict, dataclass
from importlib.metadata import PackageNotFoundError, distribution
from importlib.util import find_spec
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .. import __version__, store
from .providers import find_executable, process_environment

REPO = "vasabiiagent/last7"
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_WHEEL = 8 * 1024 * 1024


class UpdateError(Exception):
    pass


def version_key(version):
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise UpdateError("The updater requires stable major.minor.patch releases.")
    return tuple(map(int, version.split(".")))


def release_channel(version):
    if VERSION.fullmatch(version):
        return "stable"
    if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+rc[0-9]+", version):
        return "experimental prerelease"
    return "development or unknown"


def _wheel_headers(wheel, member):
    if sum(info.filename == member for info in wheel.infolist()) != 1:
        raise UpdateError("Wheel has missing or ambiguous package metadata.")
    with wheel.open(member) as file:
        data = file.read(65537)
    if len(data) > 65536:
        raise UpdateError("Wheel package metadata exceeds the verification limit.")
    return BytesParser().parsebytes(data, headersonly=True)


@dataclass(frozen=True)
class Artifact:
    version: str
    digest: str

    def __post_init__(self):
        version_key(self.version)
        if not isinstance(self.digest, str) or not SHA256.fullmatch(self.digest):
            raise UpdateError("Release wheel has no valid SHA-256 digest.")

    @property
    def filename(self):
        return f"last7-{self.version}-py3-none-any.whl"

    @property
    def url(self):
        return f"https://github.com/{REPO}/releases/download/v{self.version}/{self.filename}"


@dataclass(frozen=True)
class Release:
    version: str
    wheel: Artifact | None


class GitHubRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if (url.scheme != "https" or url.netloc not in
                {"github.com", "api.github.com", "release-assets.githubusercontent.com",
                 "objects.githubusercontent.com"}):
            raise UpdateError("GitHub redirected the release request outside its release hosts.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class GitHubReleases:
    def _read(self, url, limit, accept):
        request = Request(url, headers={"Accept": accept, "User-Agent": "LAST7-Code-Updater"})
        try:
            with build_opener(GitHubRedirects()).open(request, timeout=10) as response:
                data = response.read(limit + 1)
        except (OSError, URLError) as exc:
            raise UpdateError("Unable to read the official LAST7 GitHub release.") from exc
        if len(data) > limit:
            raise UpdateError("Release download exceeded the size limit.")
        return data

    def release(self, version=None):
        endpoint = "latest"
        if version is not None:
            version_key(version)
            endpoint = f"tags/v{version}"
        data = self._read(f"https://api.github.com/repos/{REPO}/releases/{endpoint}",
                          256 * 1024, "application/vnd.github+json")
        try:
            report = json.loads(data)
            tag = report["tag_name"]
            candidate = tag.removeprefix("v")
            version_key(candidate)
            if tag != f"v{candidate}" or (version is not None and candidate != version):
                raise UpdateError("Unexpected LAST7 release tag.")
            if report["draft"] is not False or report["prerelease"] is not False:
                raise UpdateError("The official release is a draft or prerelease.")
            for asset in report["assets"]:
                if asset["name"] != f"last7-{candidate}-py3-none-any.whl":
                    continue
                digest = asset.get("digest")
                if isinstance(digest, str) and digest.startswith("sha256:"):
                    return Release(candidate, Artifact(candidate, digest[7:]))
            return Release(candidate, None)
        except (KeyError, AttributeError, TypeError, ValueError, RecursionError) as exc:
            raise UpdateError("Invalid metadata from the official LAST7 release.") from exc

    def download(self, artifact):
        return self._read(artifact.url, MAX_WHEEL, "application/octet-stream")

    def verify_provenance(self, artifact, path):
        gh = find_executable("gh")
        if not gh:
            raise UpdateError("GitHub CLI is required to verify release provenance.")
        command = [os.path.abspath(gh), "attestation", "verify", str(path), "--hostname", "github.com",
                   "--repo", REPO, "--signer-repo", REPO, "--source-ref",
                   f"refs/tags/v{artifact.version}", "--deny-self-hosted-runners"]
        # Use the normal gh installation and transport. No credentials enter LAST7.
        _checked(command, path.parent, "Release provenance could not be verified.", timeout=30)


def _checked(command, cwd, message, *, timeout=60, installer=None):
    environment = process_environment()
    if installer:
        environment = {key: value for key, value in environment.items()
                       if not key.startswith(("PIP_", "UV_"))}
        if installer == "pip":
            environment["PIP_CONFIG_FILE"] = os.devnull
    try:
        result = subprocess.run(command, cwd=cwd, env=environment, timeout=timeout,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, errors="replace")
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise UpdateError(message) from exc
    if result.returncode:
        raise UpdateError(message)
    return result.stdout


@dataclass(frozen=True)
class Installation:
    kind: str
    prefix: Path
    python: Path
    version: str = __version__
    backend: str = "pip"

    @classmethod
    def detect(cls):
        prefix = Path(sys.prefix).resolve()
        python = Path(sys.executable)
        purelib = Path(sysconfig.get_path("purelib")).resolve()
        module = Path(__file__).resolve()
        try:
            package = distribution("last7")
        except PackageNotFoundError:
            package = None
        try:
            origin = json.loads(package.read_text("direct_url.json") or "{}") if package else {}
            if not isinstance(origin, dict) or not isinstance(origin.get("dir_info", {}), dict):
                raise ValueError
        except (ValueError, AttributeError) as exc:
            raise UpdateError("Unknown or malformed installation metadata. Use the original installer.") from exc
        if origin.get("dir_info", {}).get("editable") is True:
            raise UpdateError("Editable development installation. Update the development environment explicitly.")
        if not module.is_relative_to(purelib):
            raise UpdateError("Source checkouts use their original update method.")
        if (sys.prefix == sys.base_prefix or not (prefix / "pyvenv.cfg").is_file()
                or not python.parent.resolve().is_relative_to(prefix)
                or not purelib.is_relative_to(prefix) or not os.access(purelib, os.W_OK)):
            raise UpdateError("System, shared, or read-only installation. Use the original installer.")
        if package is None or package.version != __version__:
            raise UpdateError("Unknown or mismatched installation metadata. Use the original installer.")
        pipx_metadata = prefix / "pipx_metadata.json"
        if pipx_metadata.exists() or pipx_metadata.is_symlink():
            data = store.read_json(pipx_metadata) or {}
            main = data.get("main_package")
            if not isinstance(main, dict) or main.get("package") != "last7":
                raise UpdateError("Unverified pipx ownership. Inspect the installation with pipx.")
            kind = "pipx"
        elif (prefix / ".last7-venv").is_file():
            kind = "LAST7 installer"
        else:
            kind = "pip virtual environment"
        installer = (package.read_text("INSTALLER") or "").strip()
        if installer == "uv" and find_executable("uv"):
            backend = "uv"
        elif installer == "pip" and find_spec("pip"):
            backend = "pip"
        else:
            raise UpdateError(f"{kind}: installation backend unavailable or unverified. Use its original installer.")
        return cls(kind, prefix, python, backend=backend)

    def install(self, wheel):
        if self.backend == "uv":
            uv = find_executable("uv")
            if not uv:
                raise UpdateError("This private environment requires uv on PATH for updates.")
            command = [os.path.abspath(uv), "--offline", "--no-config", "--no-cache",
                       "pip", "install", "--python", str(self.python), "--no-index",
                       "--no-deps", "--reinstall", str(wheel)]
        else:
            command = [str(self.python), "-I", "-m", "pip", "--isolated", "install",
                       "--no-index", "--no-deps", "--force-reinstall", "--no-input",
                       "--disable-pip-version-check", "--no-cache-dir", str(wheel)]
        _checked(command, wheel.parent, "The installer could not install the verified wheel.",
                 installer=self.backend)

    def validate(self, expected, cwd):
        base = [str(self.python), "-I", "-m", "last7"]
        version = _checked(base + ["--version"], cwd, "LAST7 version check failed.")
        help_text = _checked(base + ["code", "--help"], cwd, "LAST7 Code startup check failed.")
        if version.strip() != f"LAST7 v{expected}" or "usage: last7 code" not in help_text:
            raise UpdateError("Installed LAST7 version or entry point did not match the wheel.")


class Updater:
    def __init__(self, installation, source=None):
        self.installation = installation
        self.source = GitHubReleases() if source is None else source
        self.cache = installation.prefix / ".last7-code-updates"
        self.journal = self.cache / "rollback.json"

    @contextmanager
    def _locked(self):
        # LAST7 supports POSIX installations. Keep verification and mutation serialized.
        import fcntl

        self.cache.mkdir(mode=0o700, exist_ok=True)
        info = self.cache.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise UpdateError("The updater requires an owner-only installation cache.")
        fd = os.open(self.cache / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise UpdateError("Another LAST7 update or rollback is already running.") from exc
            yield
        finally:
            os.close(fd)

    def _validate_wheel(self, artifact, path):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_WHEEL:
            raise UpdateError("Verified release wheel is missing or unsafe.")
        if hashlib.sha256(path.read_bytes()).hexdigest() != artifact.digest:
            raise UpdateError("Release wheel failed its SHA-256 integrity check.")
        try:
            with zipfile.ZipFile(path) as wheel:
                dist = f"last7-{artifact.version}.dist-info"
                required = {"last7/code/__init__.py", "last7/code/updater.py"}
                if not required.issubset(wheel.namelist()):
                    raise UpdateError("Release wheel does not contain the expected LAST7 Code package.")
                metadata = _wheel_headers(wheel, f"{dist}/METADATA")
                wheel_meta = _wheel_headers(wheel, f"{dist}/WHEEL")
                if metadata.get_all("Name") != ["last7"] or metadata.get_all("Version") != [artifact.version]:
                    raise UpdateError("Wheel package identity or version does not match the release.")
                if wheel_meta.get_all("Tag") != ["py3-none-any"]:
                    raise UpdateError("Wheel platform tag is unsupported.")
                requirements = metadata.get_all("Requires-Python", [])
                minimum = re.fullmatch(r">=\s*([0-9]+)\.([0-9]+)(?:\.([0-9]+))?", requirements[0]) if len(requirements) == 1 else None
                if minimum is None or tuple(sys.version_info[:3]) < tuple(int(n or 0) for n in minimum.groups()):
                    raise UpdateError("Wheel Python compatibility could not be verified for this environment.")
        except zipfile.BadZipFile as exc:
            raise UpdateError("Release artifact is not a valid wheel.") from exc

    def _wheel(self, artifact):
        path = self.cache / artifact.digest / artifact.filename
        if path.parent.is_symlink():
            raise UpdateError("Release cache contains a symlink.")
        self._validate_wheel(artifact, path)
        return path

    def _stage(self, artifact):
        with tempfile.TemporaryDirectory(dir=self.cache) as directory:
            path = Path(directory) / artifact.filename
            path.write_bytes(self.source.download(artifact))
            self._validate_wheel(artifact, path)
            self.source.verify_provenance(artifact, path)
            target = self.cache / artifact.digest
            target.mkdir(mode=0o700, exist_ok=True)
            if target.is_symlink():
                raise UpdateError("Release cache contains a symlink.")
            os.replace(path, target / artifact.filename)
        return self._wheel(artifact)

    def _read_journal(self):
        return store.read_json(self.journal)

    def _targets(self, data):
        try:
            if "phase" in (data or {}) and data["phase"] not in ("in_progress", "validated"):
                raise UpdateError("Rollback record has an unknown transaction phase.")
            return Artifact(**data["previous"]), Artifact(**data["target"])
        except (TypeError, KeyError) as exc:
            raise UpdateError("No verified rollback is recorded for this installation.") from exc

    def _recovery_pending(self, state):
        return state.get("phase") == "in_progress"

    def rollback_version(self):
        state = self._read_journal()
        previous, target = self._targets(state)
        allowed = {previous.version, target.version} if self._recovery_pending(state) else {target.version}
        if self.installation.version not in allowed:
            raise UpdateError("Rollback record does not match this running installation.")
        return previous.version

    def _write_journal(self, data):
        store.atomic_write(self.journal, json.dumps(data) + "\n")

    def _apply(self, target, previous, prior):
        target_path = self._wheel(target)
        previous_path = self._wheel(previous)
        transaction = {"previous": asdict(previous), "target": asdict(target), "phase": "in_progress"}
        self._write_journal(transaction)
        try:
            self.installation.install(target_path)
            self.installation.validate(target.version, self.cache)
        except (OSError, UpdateError, KeyboardInterrupt) as exc:
            try:
                self.installation.install(previous_path)
                self.installation.validate(previous.version, self.cache)
            except (OSError, UpdateError, KeyboardInterrupt) as recovery_error:
                raise UpdateError(f"Recovery failed. The verified {previous.version} wheel is at "
                                  f"{previous_path}.") from recovery_error
            if prior is None:
                self.journal.unlink()
            else:
                self._write_journal(prior)
            raise UpdateError(f"Installation failed. Restored LAST7 {previous.version}.") from exc
        self._write_journal({**transaction, "phase": "validated"})
        return target.version

    def update(self, release, checkpoint_workspace):
        with self._locked():
            prior = self._read_journal()
            if prior and self._recovery_pending(prior):
                raise UpdateError("An interrupted update needs recovery. Use /rollback before updating.")
            self.installation.validate(self.installation.version, self.cache)
            if version_key(release.version) <= version_key(self.installation.version):
                raise UpdateError("The official release is not newer than this installation.")
            previous = self.source.release(self.installation.version).wheel
            if (release.wheel is None or previous is None or release.wheel.version != release.version
                    or previous.version != self.installation.version):
                raise UpdateError("A verified wheel is required for both update and rollback.")
            self._stage(release.wheel)
            self._stage(previous)
            checkpoint_workspace()
            return self._apply(release.wheel, previous, prior)

    def rollback(self, checkpoint_workspace, *, expected_version=None):
        with self._locked():
            prior = self._read_journal()
            previous, target = self._targets(prior)
            pending = self._recovery_pending(prior)
            allowed = {previous.version, target.version} if pending else {target.version}
            if self.installation.version not in allowed:
                raise UpdateError("Rollback record does not match this running installation.")
            if expected_version is not None and previous.version != expected_version:
                raise UpdateError("The rollback target changed. Run /rollback to confirm again.")
            checkpoint_workspace()
            if pending:
                # The interrupted target was never confirmed healthy. Do not retry it on failure.
                wheel = self._wheel(previous)
                try:
                    self.installation.install(wheel)
                    self.installation.validate(previous.version, self.cache)
                except (OSError, UpdateError, KeyboardInterrupt) as exc:
                    raise UpdateError(f"Recovery failed. The verified {previous.version} wheel is at {wheel}.") from exc
                self.journal.unlink()
                return previous.version
            return self._apply(previous, target, prior)
