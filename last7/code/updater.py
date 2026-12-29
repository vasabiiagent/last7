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
        if (sys.prefix == sys.base_prefix or not (prefix / "pyvenv.cfg").is_file()
                or not python.parent.resolve().is_relative_to(prefix)
                or not purelib.is_relative_to(prefix) or not module.is_relative_to(purelib)
                or not os.access(purelib, os.W_OK)):
            raise UpdateError("Source checkouts, system installs and read-only installs use their original update method.")
        try:
            package = distribution("last7")
            origin = json.loads(package.read_text("direct_url.json") or "{}")
            if (not isinstance(origin, dict) or origin.get("dir_info", {}).get("editable")
                    or package.version != __version__):
                raise UpdateError("Editable or mismatched installations cannot be updated here.")
        except (PackageNotFoundError, ValueError, AttributeError) as exc:
            raise UpdateError("Unable to identify the installed LAST7 package.") from exc
        if (prefix / "pipx_metadata.json").is_file():
            kind = "pipx"
        elif (prefix / ".last7-venv").is_file():
            kind = "LAST7 installer"
        else:
            kind = "pip virtual environment"
        backend = "pip" if find_spec("pip") else "uv"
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
                       "--disable-pip-version-check", str(wheel)]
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
                required = {"last7/code/__init__.py", "last7/code/updater.py",
                            f"last7-{artifact.version}.dist-info/WHEEL"}
                if not required.issubset(wheel.namelist()):
                    raise UpdateError("Release wheel does not contain the expected LAST7 Code package.")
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
            return Artifact(**data["previous"]), Artifact(**data["target"])
        except (TypeError, KeyError) as exc:
            raise UpdateError("No verified rollback is recorded for this installation.") from exc

    def rollback_version(self):
        previous, target = self._targets(self._read_journal())
        if self.installation.version != target.version:
            raise UpdateError("Rollback record does not match this running installation.")
        return previous.version

    def _write_journal(self, data):
        store.atomic_write(self.journal, json.dumps(data) + "\n")

    def _apply(self, target, previous, prior):
        target_path = self._wheel(target)
        previous_path = self._wheel(previous)
        self._write_journal({"previous": asdict(previous), "target": asdict(target)})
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
        return target.version

    def update(self, release, checkpoint_workspace):
        with self._locked():
            self.installation.validate(self.installation.version, self.cache)
            if version_key(release.version) <= version_key(self.installation.version):
                raise UpdateError("The official release is not newer than this installation.")
            previous = self.source.release(self.installation.version).wheel
            if release.wheel is None or previous is None:
                raise UpdateError("A verified wheel is required for both update and rollback.")
            self._stage(release.wheel)
            self._stage(previous)
            checkpoint_workspace()
            return self._apply(release.wheel, previous, self._read_journal())

    def rollback(self, checkpoint_workspace, *, expected_version=None):
        with self._locked():
            prior = self._read_journal()
            previous, target = self._targets(prior)
            if self.installation.version != target.version:
                raise UpdateError("Rollback record does not match this running installation.")
            if expected_version is not None and previous.version != expected_version:
                raise UpdateError("The rollback target changed. Run /rollback to confirm again.")
            checkpoint_workspace()
            return self._apply(previous, target, prior)
