from __future__ import with_statement, annotations

import yaml
from absl import logging
import os
from utils.rsync import rsync
from utils.autolocal import AutoLocalConnection

from buildtools.bitbuilder import BitBuilder
from buildtools.utils import get_deploy_dir
from utils.streamlogger import InfoStreamLogger
from utils.export import create_export_string
from awstools.afitools import firesim_tags_to_description, copy_afi_to_all_regions
from awstools.awstools import (
    send_firesim_notification,
    get_aws_userid,
    get_aws_region,
    auto_create_bucket,
    valid_aws_configure_creds,
    aws_resource_names,
    get_snsname_arn,
)

# imports needed for python type checking
from typing import Optional, Dict, Any, TYPE_CHECKING

if TYPE_CHECKING:
    from buildtools.build_config import BuildConfig


class XilinxAlveoBitBuilder(BitBuilder):
    """Bit builder class that builds a Xilinx Alveo bitstream from the build config."""

    BOARD_NAME: Optional[str]

    def __init__(self, build_config: BuildConfig, args: Dict[str, Any]) -> None:
        super().__init__(build_config, args)
        self.BOARD_NAME = None

    def setup(self, conn: AutoLocalConnection) -> None:
        return

    def cl_dir_setup(
        self, conn: AutoLocalConnection, chisel_quintuplet: str, dest_build_dir: str
    ) -> str:
        """Setup CL_DIR on build host.

        Args:
            chisel_quintuplet: Build config chisel quintuplet used to uniquely identify build dir.
            dest_build_dir: Destination base directory to use.

        Returns:
            Path to CL_DIR directory (that is setup) or `None` if invalid.
        """
        fpga_build_postfix = f"cl_{chisel_quintuplet}"

        # local paths
        local_alveo_dir = (
            f"{get_deploy_dir()}/../platforms/{self.build_config.PLATFORM}"
        )

        dest_alveo_dir = f"{dest_build_dir}/platforms/{self.build_config.PLATFORM}"

        # copy alveo files to the build instance.
        # do the rsync, but ignore any checkpoints that might exist on this machine
        # (in case builds were run locally)
        # extra_opts -L resolves symlinks

        conn.run(f"mkdir -p {dest_alveo_dir}")
        conn.run("rm -rf {}/{}".format(dest_alveo_dir, fpga_build_postfix))
        rsync(
            conn,
            source=local_alveo_dir,
            target=dest_alveo_dir,
            ssh_opts="-o StrictHostKeyChecking=no",
            exclude="cl_*",
            rsync_opts="-L",
        )
        rsync(
            conn,
            source=f"{local_alveo_dir}/{fpga_build_postfix}/",
            target=f"{dest_alveo_dir}/{fpga_build_postfix}",
            ssh_opts="-o StrictHostKeyChecking=no",
            rsync_opts="-L",
        )

        return f"{dest_alveo_dir}/{fpga_build_postfix}"

    def build_bitstream(self, conn: AutoLocalConnection, bypass: bool = False) -> bool:
        """Run Vivado to generate an bit file. Then terminate the instance at the end.

        Args:
            bypass: If true, immediately return and terminate build host. Used for testing purposes.

        Returns:
            Boolean indicating if the build passed or failed.
        """
        build_farm = self.build_config.build_config_file.build_farm

        if bypass:
            build_farm.release_build_host(self.build_config)
            return True

        # The default error-handling procedure. Send an email and teardown instance
        def on_build_failure():
            """Terminate build host and notify user that build failed"""

            message_title = (
                f"FireSim Xilinx Alveo {self.build_config.PLATFORM} FPGA Build Failed"
            )

            message_body = (
                "Your FPGA build failed for quintuplet: "
                + self.build_config.get_chisel_quintuplet()
            )

            logging.info(message_title)
            logging.info(message_body)

            build_farm.release_build_host(self.build_config)

        logging.info(
            f"Building Xilinx Alveo {self.build_config.PLATFORM} Bitstream from Verilog"
        )

        local_deploy_dir = get_deploy_dir()
        fpga_build_postfix = f"cl_{self.build_config.get_chisel_quintuplet()}"
        local_results_dir = (
            f"{local_deploy_dir}/results-build/{self.build_config.get_build_dir_name()}"
        )

        # 'cl_dir' holds the eventual directory in which vivado will run.
        cl_dir = self.cl_dir_setup(
            conn,
            self.build_config.get_chisel_quintuplet(),
            build_farm.get_build_host(self.build_config).dest_build_dir,
        )

        alveo_rc = 0
        # copy script to the cl_dir and execute
        rsync(
            conn,
            source=f"{local_deploy_dir}/../platforms/{self.build_config.PLATFORM}/build-bitstream.sh",
            target=f"{cl_dir}/",
            ssh_opts="-o StrictHostKeyChecking=no",
            rsync_opts="-L",
        )

        fpga_frequency = self.build_config.get_frequency()
        build_strategy = self.build_config.get_strategy().name

        with InfoStreamLogger("stdout"):
            alveo_result = conn.run(
                f"{cl_dir}/build-bitstream.sh --cl_dir {cl_dir} --frequency {fpga_frequency} --strategy {build_strategy} --board {self.BOARD_NAME}",
                warn=True,
            )
            alveo_rc = alveo_result.return_code

            if alveo_rc != 0:
                logging.info("Printing error output:")
                for line in alveo_result.stdout.splitlines()[-100:]:
                    logging.info(line)

        # put build results in the result-build area

        rsync(
            conn,
            source=f"{local_results_dir}/",
            target=cl_dir,
            ssh_opts="-o StrictHostKeyChecking=no",
            upload=False,
            rsync_opts="-l",
        )

        if alveo_rc != 0:
            on_build_failure()
            return False

        # make hwdb entry from locally stored results
        hwdb_entry_name = self.build_config.name
        local_cl_dir = f"{local_results_dir}/{fpga_build_postfix}"
        bit_path = f"{local_cl_dir}/vivado_proj/firesim.bit"
        mcs_path = f"{local_cl_dir}/vivado_proj/firesim.mcs"
        mcs_secondary_path = f"{local_cl_dir}/vivado_proj/firesim_secondary.mcs"
        tar_staging_path = f"{local_cl_dir}/{self.build_config.PLATFORM}"
        tar_name = "firesim.tar.gz"

        # store files into staging dir
        AutoLocalConnection.local_standalone(f"rm -rf {tar_staging_path}")
        AutoLocalConnection.local_standalone(f"mkdir -p {tar_staging_path}")

        # store bitfile (and mcs if it exists)
        AutoLocalConnection.local_standalone(f"cp {bit_path} {tar_staging_path}")
        AutoLocalConnection.local_standalone(f"cp {mcs_path} {tar_staging_path}")
        if self.build_config.PLATFORM == "xilinx_vcu118":
            AutoLocalConnection.local_standalone(
                f"cp {mcs_secondary_path} {tar_staging_path}"
            )

        # store metadata string
        AutoLocalConnection.local_standalone(
            f"""echo '{self.get_metadata_string()}' >> {tar_staging_path}/metadata"""
        )

        # form tar.gz
        AutoLocalConnection.local_standalone(
            f"cd {local_cl_dir} && tar zcvf {tar_name} {self.build_config.PLATFORM}/"
        )

        hwdb_entry = hwdb_entry_name + ":\n"
        hwdb_entry += f"    bitstream_tar: file://{local_cl_dir}/{tar_name}\n"
        hwdb_entry += f"    deploy_quintuplet_override: null\n"
        hwdb_entry += "    custom_runtime_config: null\n"

        message_title = "FireSim FPGA Build Completed"
        message_body = f"Your bitstream has been created!\nAdd\n\n{hwdb_entry}\nto your config_hwdb.yaml to use this hardware configuration."

        logging.info(message_title)
        logging.info(message_body)

        # for convenience when generating a bunch of images. you can just
        # cat all the files in this directory after your builds finish to get
        # all the entries to copy into config_hwdb.yaml
        hwdb_entry_file_location = f"{local_deploy_dir}/built-hwdb-entries/"
        AutoLocalConnection.local_standalone("mkdir -p " + hwdb_entry_file_location)
        with open(hwdb_entry_file_location + "/" + hwdb_entry_name, "w") as outputfile:
            outputfile.write(hwdb_entry)

        if self.build_config.post_build_hook:
            localcap = AutoLocalConnection.local_standalone(
                f"{self.build_config.post_build_hook} {local_results_dir}"
            )
            logging.debug("[localhost] " + str(localcap.stdout))
            logging.debug("[localhost] " + str(localcap.stderr))

        logging.info(
            f"Build complete! Xilinx Alveo {self.build_config.PLATFORM} bitstream ready. See {os.path.join(hwdb_entry_file_location,hwdb_entry_name)}."
        )

        build_farm.release_build_host(self.build_config)

        return True


class XilinxAlveoU200BitBuilder(XilinxAlveoBitBuilder):
    def __init__(self, build_config: BuildConfig, args: Dict[str, Any]) -> None:
        super().__init__(build_config, args)
        self.BOARD_NAME = "au200"


class XilinxAlveoU280BitBuilder(XilinxAlveoBitBuilder):
    def __init__(self, build_config: BuildConfig, args: Dict[str, Any]) -> None:
        super().__init__(build_config, args)
        self.BOARD_NAME = "au280"


class XilinxAlveoU250BitBuilder(XilinxAlveoBitBuilder):
    def __init__(self, build_config: BuildConfig, args: Dict[str, Any]) -> None:
        super().__init__(build_config, args)
        self.BOARD_NAME = "au250"


class XilinxVCU118BitBuilder(XilinxAlveoBitBuilder):
    """Bit builder class that builds a Xilinx VCU118 bitstream from the build config."""

    BOARD_NAME: Optional[str]

    def __init__(self, build_config: BuildConfig, args: Dict[str, Any]) -> None:
        super().__init__(build_config, args)
        self.BOARD_NAME = "xilinx_vcu118"

    def cl_dir_setup(
        self, conn: AutoLocalConnection, chisel_quintuplet: str, dest_build_dir: str
    ) -> str:
        """Setup CL_DIR on build host.

        Args:
            chisel_quintuplet: Build config chisel quintuplet used to uniquely identify build dir.
            dest_build_dir: Destination base directory to use.

        Returns:
            Path to CL_DIR directory (that is setup) or `None` if invalid.
        """
        fpga_build_postfix = f"cl_{chisel_quintuplet}"

        # local paths
        local_alveo_dir = f"{get_deploy_dir()}/../platforms/{self.build_config.PLATFORM}/garnet-firesim"

        dest_alveo_dir = (
            f"{dest_build_dir}/platforms/{self.build_config.PLATFORM}/garnet-firesim"
        )

        # copy alveo files to the build instance.
        # do the rsync, but ignore any checkpoints that might exist on this machine
        # (in case builds were run locally)
        # extra_opts -L resolves symlinks

        conn.run(f"mkdir -p {dest_alveo_dir}")
        conn.run("rm -rf {}/{}".format(dest_alveo_dir, fpga_build_postfix))
        rsync(
            conn,
            source=local_alveo_dir + "/",
            target=dest_alveo_dir,
            ssh_opts="-o StrictHostKeyChecking=no",
            exclude="cl_*",
            rsync_opts="-L",
        )
        rsync(
            conn,
            source=f"{local_alveo_dir}/{fpga_build_postfix}/",
            target=f"{dest_alveo_dir}/{fpga_build_postfix}",
            ssh_opts="-o StrictHostKeyChecking=no",
            rsync_opts="-L",
        )

        return f"{dest_alveo_dir}/{fpga_build_postfix}"


class RHSResearchNitefuryIIBitBuilder(XilinxAlveoBitBuilder):
    """Bit builder class that builds an RHS Research Nitefury II bitstream from the build config."""

    BOARD_NAME: Optional[str]

    def __init__(self, build_config: BuildConfig, args: Dict[str, Any]) -> None:
        super().__init__(build_config, args)
        self.BOARD_NAME = "rhsresearch_nitefury_ii"

    def cl_dir_setup(
        self, conn: AutoLocalConnection, chisel_quintuplet: str, dest_build_dir: str
    ) -> str:
        """Setup CL_DIR on build host.

        Args:
            chisel_quintuplet: Build config chisel quintuplet used to uniquely identify build dir.
            dest_build_dir: Destination base directory to use.

        Returns:
            Path to CL_DIR directory (that is setup) or `None` if invalid.
        """
        fpga_build_postfix = f"Sample-Projects/Project-0/cl_{chisel_quintuplet}"

        # local paths
        local_alveo_dir = f"{get_deploy_dir()}/../platforms/{self.build_config.PLATFORM}/NiteFury-and-LiteFury-firesim"

        dest_alveo_dir = f"{dest_build_dir}/platforms/{self.build_config.PLATFORM}/NiteFury-and-LiteFury-firesim"

        # copy alveo files to the build instance.
        # do the rsync, but ignore any checkpoints that might exist on this machine
        # (in case builds were run locally)
        # extra_opts -L resolves symlinks

        conn.run(f"mkdir -p {dest_alveo_dir}")
        conn.run("rm -rf {}/{}".format(dest_alveo_dir, fpga_build_postfix))
        rsync(
            conn,
            source=local_alveo_dir + "/",
            target=dest_alveo_dir,
            ssh_opts="-o StrictHostKeyChecking=no",
            exclude="cl_*",
            rsync_opts="-L",
        )
        rsync(
            conn,
            source=f"{local_alveo_dir}/{fpga_build_postfix}/",
            target=f"{dest_alveo_dir}/{fpga_build_postfix}",
            ssh_opts="-o StrictHostKeyChecking=no",
            rsync_opts="-L",
        )

        return f"{dest_alveo_dir}/{fpga_build_postfix}"
