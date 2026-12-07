#!/usr/bin/env python

from dot.lib.common.dir import Dir
from dot.lib.common.pip import Pip
from dot.lib.provision.provisioner import IComponentProvisioner, ProvisionerArgs

# Only the dot package itself is installed with pip, into the Python
# environment running the CLI. Its dependencies and its "dev" extras (the
# Python formatters, linters, and test tools) are declared in pyproject.toml.
#
# Python packages needed outside that environment (pynvim, python-mpd2,
# py3status) come from apt, so they are installed into the system Python and
# work no matter which environment runs `dot`.


class PipProvisioner(IComponentProvisioner):
    def __init__(self, args: ProvisionerArgs) -> None:
        super().__init__(args)

    def provision(self) -> None:
        # Re-install the dot package editable so the "dev" extras are installed
        # and kept up to date.
        Pip.install(
            ["-e", f"{Dir.dot()}[dev]"], upgrade=True, dry_run=self._args.dry_run
        )
