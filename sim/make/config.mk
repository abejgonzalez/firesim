# See LICENSE for license details.

################################################################################
# Target-Specific  Configuration
################################################################################

# Target-project that imports a specific makefrag for it's own chisel generator
TARGET_PROJECT ?=

# Root name for generated binaries
DESIGN ?=

# The host config package and class string
PLATFORM_CONFIG_PACKAGE ?= firesim.midasexamples
PLATFORM_CONFIG ?= DefaultF1Config

# The host platform type, currently only f1 is supported
PLATFORM ?=

# Driver source files
DRIVER_CC ?=
DRIVER_H ?=

# Target-specific CXX and LD flags for compiling the driver and meta-simulators
# These should be platform independent should be governed by the target-specific makefrag
TARGET_CXX_FLAGS ?=
TARGET_LD_FLAGS ?=

################################################################################
# File and directory setup
################################################################################

# The prefix used for all Golden Gate-generated files
BASE_FILE_NAME := FireSim-generated

name_quintuplet := $(PLATFORM)-$(TARGET_PROJECT)-$(DESIGN)-$(TARGET_CONFIG)-$(PLATFORM_CONFIG)
long_name := $(DESIGN_PACKAGE).$(DESIGN).$(TARGET_CONFIG)

# The directory into which generated verilog and headers will be dumped
# RTL simulations will also be built here
BUILD_DIR := $(firesim_base_dir)/generated-src
GENERATED_DIR ?= $(BUILD_DIR)/$(PLATFORM)/$(name_quintuplet)
# Results from RTL simulations live here
OUTPUT_DIR ?= $(firesim_base_dir)/output/$(PLATFORM)/$(name_quintuplet)

# The target's FIRRTL and associated anotations; inputs to Golden Gate
FIRRTL_FILE := $(GENERATED_DIR)/$(long_name).fir
ANNO_FILE := $(GENERATED_DIR)/$(long_name).anno.json

################################################################################
# Set up a fully-qualified classpath for the target.
################################################################################

# Rocket Chip stage requires a fully qualified classname for each fragment, whereas Chipyard's does not.
# This retains a consistent TARGET_CONFIG naming convention across the different target projects.
subst_prefix :=,$(TARGET_CONFIG_PACKAGE).

TARGET_CONFIG_QUALIFIED := $(TARGET_CONFIG_PACKAGE).$(subst _,$(subst_prefix),$(TARGET_CONFIG))

################################################################################
# Sources used for building bazel
################################################################################

# Returns a list of files in directories $1 with single file extension $2 that have $3 in the name.
# Only works if $(1) is a valid string to prevent a large/long-running find command.
fs_lookup_srcs = $(if $(strip $(1)), $(shell find -L $(1) -name target -prune -o \( -iname "*.$(strip $(2))" ! -iname ".*" \) -print 2> /dev/null | grep -E $(3)))

# Returns a list of files in directories $1 with *any* of the file extensions in $3 that have $2 in the name
fs_lookup_srcs_by_multiple_type = $(foreach type,$(3),$(call fs_lookup_srcs,$(1),$(type),$(2)))

SCALA_EXT = scala
VLOG_EXT = sv v

firesim_source_dirs = \
	$(addprefix $(firesim_base_dir)/,\
			src \
			midas \
			midas/targetutils \
			firesim-lib \
	)

firesim_main_srcs = \
	$(call fs_lookup_srcs_by_multiple_type, $(firesim_source_dirs), 'main/scala', $(SCALA_EXT)) \
	$(call fs_lookup_srcs_by_multiple_type, $(firesim_source_dirs), 'main/resources', $(VLOG_EXT))
firesim_test_srcs = \
	$(call fs_lookup_srcs_by_multiple_type, $(firesim_source_dirs), 'test/scala', $(SCALA_EXT)) \
	$(call fs_lookup_srcs_by_multiple_type, $(firesim_source_dirs), 'test/resources', $(VLOG_EXT))

################################################################################
# Scala invocation options
################################################################################

JAVA_HEAP_SIZE ?= 16G
export JAVA_TOOL_OPTIONS ?= -Xmx$(JAVA_HEAP_SIZE) -Xss8M -Djava.io.tmpdir=$(firesim_base_dir)/.java_tmp
