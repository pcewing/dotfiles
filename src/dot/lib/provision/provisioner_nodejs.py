#!/usr/bin/env python

import json
import os
import subprocess
import urllib.request

from dot.lib.common.archive import Archive
from dot.lib.common.dir import Dir
from dot.lib.common.log import Log
from dot.lib.common.semver import Semver
from dot.lib.common.shell import Shell
from dot.lib.common.util import download_file
from dot.lib.common.version_cache import VersionCache
from dot.lib.provision.provisioner import IComponentProvisioner, ProvisionerArgs

NODEJS_RELEASE_INDEX_URL = "https://nodejs.org/dist/index.json"
NODEJS_VERSION_SOURCE = "nodejs.org:lts"


class NodeJSProvisioner(IComponentProvisioner):
    def __init__(self, args: ProvisionerArgs) -> None:
        super().__init__(args)

    def provision(self) -> None:
        current_version = NodeJSProvisioner._get_current_version()
        Log.info(
            "identified current nodejs version",
            {"version": str(current_version)},
        )

        target_release, target_version = NodeJSProvisioner._get_target_version()

        if current_version is None:
            Log.info("nodejs is not installed")
        elif current_version < target_version:
            Log.info(
                f"nodejs {current_version} is installed but {target_version} is available"
            )
        else:
            Log.info(f"nodejs {target_version} is already installed, nothing to do")
            return

        self._install(target_release)

    def _install(self, version: str) -> None:
        staging_dir = Dir.staging("nodejs", version)
        install_dir = Dir.install("nodejs", version)

        nodejs_archive_name = f"node-{version}-linux-x64.tar.xz"
        nodejs_archive_url = f"https://nodejs.org/dist/{version}/{nodejs_archive_name}"
        nodejs_archive_path = os.path.join(staging_dir, nodejs_archive_name)

        download_file(
            nodejs_archive_url, nodejs_archive_path, False, False, self._args.dry_run
        )

        Log.info(
            "extracting nodejs release archive",
            {"archive": nodejs_archive_path, "dst": staging_dir},
        )
        Archive.extract(nodejs_archive_path, staging_dir, self._args.dry_run)

        Shell.mkdir(os.path.dirname(install_dir), True, True, self._args.dry_run)
        Shell.mv(
            os.path.join(staging_dir, f"node-{version}-linux-x64"),
            install_dir,
            True,
            self._args.dry_run,
        )

        nodejs_executables = ["corepack", "node", "npm", "npx"]

        Log.info(
            "creating nodejs executable symlinks", {"executables": nodejs_executables}
        )

        for exe in nodejs_executables:
            symlink_src_path = os.path.join(install_dir, "bin", exe)
            symlink_dst_path = os.path.join("/usr/local/bin", exe)
            Shell.rm(symlink_dst_path, False, True, True, self._args.dry_run)
            Shell.ln(symlink_src_path, symlink_dst_path, True, self._args.dry_run)

    @staticmethod
    def _get_current_version() -> Semver | None:
        try:
            p = subprocess.Popen(
                ["node", "--version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            stdout, _ = p.communicate()
            if p.returncode != 0:
                raise Exception("node returned non-zero exit code")

            return Semver.parse(stdout.strip())
        except FileNotFoundError:
            return None

    @staticmethod
    def _get_latest_lts_release() -> str:
        """Returns the newest LTS release tag (e.g. "v26.14.0") from nodejs.org."""
        with urllib.request.urlopen(NODEJS_RELEASE_INDEX_URL, timeout=30) as response:
            releases = json.loads(response.read())

        # index.json is ordered newest first; "lts" is a codename string or false.
        for release in releases:
            if release.get("lts"):
                version: str = release["version"]
                return version

        raise Exception(f"No LTS release found in {NODEJS_RELEASE_INDEX_URL}")

    @staticmethod
    def _get_target_version() -> tuple[str, Semver]:
        cached_version = VersionCache.get_version("nodejs")
        # Ignore entries cached from another source, e.g. GitHub's latest release.
        if (
            cached_version is not None
            and cached_version.get("source") == NODEJS_VERSION_SOURCE
        ):
            Log.info(
                "using cached nodejs version",
                {
                    "version": cached_version["version"],
                    "last_attempt": cached_version.get("last_attempt"),
                },
            )
            version = Semver.parse(cached_version["version"])
            if version is None:
                raise Exception(
                    f"Failed to parse cached nodejs version {cached_version['version']}"
                )
            return cached_version["version"], version

        try:
            latest_release = NodeJSProvisioner._get_latest_lts_release()
            latest_version = Semver.parse(latest_release)
            if latest_version is None:
                raise Exception(f"Failed to parse nodejs version {latest_release}")
        except Exception as e:
            VersionCache.add_failed_attempt(
                "nodejs", str(e), source=NODEJS_VERSION_SOURCE
            )
            raise

        VersionCache.update_version("nodejs", latest_release, NODEJS_VERSION_SOURCE)

        return latest_release, latest_version
