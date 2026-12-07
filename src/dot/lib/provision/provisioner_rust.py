#!/usr/bin/env python

import os
import shutil
import subprocess

from dot.lib.common.log import Log
from dot.lib.provision.provisioner import IComponentProvisioner, ProvisionerArgs

RUSTUP_INSTALL_URL = "https://sh.rustup.rs"

# Where rustup installs itself. ~/.cargo/bin is put on PATH by the shell config,
# which may not be loaded in the shell running `dot provision`, so check here too.
RUSTUP_PATH = os.path.join(os.path.expanduser("~"), ".cargo", "bin", "rustup")


class RustProvisioner(IComponentProvisioner):
    def __init__(self, args: ProvisionerArgs) -> None:
        super().__init__(args)

    def provision(self) -> None:
        rustup_installed = shutil.which("rustup") is not None or os.access(
            RUSTUP_PATH, os.X_OK
        )
        if rustup_installed and not self._args.force:
            Log.info("rustup is already installed, nothing to do")
            return

        Log.info("installing rustup")
        if self._args.dry_run:
            Log.info("skipping rustup install due to --dry-run")
            return

        cmd = (
            f"curl --proto '=https' --tlsv1.2 -sSf {RUSTUP_INSTALL_URL} "
            "| sh -s -- -y --no-modify-path"
        )
        if subprocess.call(cmd, shell=True) != 0:
            raise Exception("Failed to install rustup")
