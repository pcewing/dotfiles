#!/usr/bin/env python

import os
import subprocess

from dot.lib.common.apt import Apt
from dot.lib.common.log import Log
from dot.lib.provision.provisioner import IComponentProvisioner, ProvisionerArgs

GO_PACKAGES = [
    "golang-go",
]

# The go binary from the golang-go package. Use it explicitly rather than the
# first go on PATH, which may be an older manual install (e.g. /usr/local/go)
# that cannot build current tools.
APT_GO = "/usr/bin/go"

GO_TOOLS = [
    "golang.org/x/tools/gopls@latest",
    "github.com/go-delve/delve/cmd/dlv@latest",
]


class GoProvisioner(IComponentProvisioner):
    def __init__(self, args: ProvisionerArgs) -> None:
        super().__init__(args)

    def provision(self) -> None:
        Apt.install(GO_PACKAGES, self._args.dry_run)

        if self._args.dry_run:
            Log.info("would install go tools", {"tools": GO_TOOLS})
            return

        if not os.access(APT_GO, os.X_OK):
            raise Exception(f"go is not installed at {APT_GO}")

        gobin = os.path.join(os.path.expanduser("~"), "go", "bin")
        os.makedirs(gobin, exist_ok=True)

        env = {**os.environ, "GOBIN": gobin}

        for tool in GO_TOOLS:
            Log.info("installing go tool", {"tool": tool})
            if subprocess.call([APT_GO, "install", tool], env=env) != 0:
                raise Exception(f"Failed to install go tool {tool}")
