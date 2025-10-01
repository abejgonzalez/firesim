# See LICENSE for license details.

####################################
# Golden Gate Invocation           #
####################################

# Simulation memory map emitted by the MIDAS compiler
header := $(GENERATED_DIR)/$(BASE_FILE_NAME).const.h

# The midas-generated simulator RTL which will be baked into the FPGA shell project
simulator_verilog := $(GENERATED_DIR)/$(BASE_FILE_NAME).sv
simulator_xdc := $(GENERATED_DIR)/$(BASE_FILE_NAME).synthesis.xdc

# Pre-simulation-mapping annotations which includes all Bridge Annotations
# extracted used to generate new runtime configurations.
fame_annos := $(GENERATED_DIR)/post-bridge-extraction.json

.PHONY: verilog compile
verilog: $(simulator_verilog)
compile: $(simulator_verilog)

# Disable FIRRTL 1.4 deduplication because it creates multiple failures
# Run the 1.3 version instead (checked-in). If dedup must be completely disabled,
# pass --no-legacy-dedup as well
$(simulator_verilog) $(simulator_xdc) $(header) $(fame_annos) &: $(firesim_main_srcs) $(firesim_test_srcs)
	bazel build //:invoke-golden-gate \
		--define PLATFORM=$(PLATFORM) \
		--define PLATFORM_CONFIG_PACKAGE=$(PLATFORM_CONFIG_PACKAGE) \
		--define PLATFORM_CONFIG=$(PLATFORM_CONFIG) \
		--define TARGET_PROJECT=$(TARGET_PROJECT) \
		--define TARGET_CONFIG_PACKAGE=$(TARGET_CONFIG_PACKAGE) \
		--define TARGET_CONFIG=$(TARGET_CONFIG) \
		--define DESIGN_PACKAGE=$(DESIGN_PACKAGE) \
		--define DESIGN=$(DESIGN) \
		--define BASE_FILE_NAME=$(BASE_FILE_NAME) \
		--define NAME=$(long_name) \
		--define TOP_MODULE=$(DESIGN_PACKAGE).$(DESIGN) \
		--define CONFIGS=$(TARGET_CONFIG_QUALIFIED)
	tar xvf $(shell bazel info bazel-genfiles)/golden-gate.tar.gz

####################################
# Runtime-Configuration Generation #
####################################

# This reads in the annotations from a generated target, elaborates a
# FASEDTimingModel if a BridgeAnnoation for one exists, and asks for user input
# to generate a runtime configuration that is compatible with the generated
# hardware (BridgeModule). Useful for modelling a memory system that differs from the default.
.PHONY: conf
conf: $(fame_annos) $(firesim_main_srcs) $(firesim_test_srcs)
	mkdir -p $(GENERATED_DIR)
	bazel run //midas/src/main/scala:runtime-config-generator -- \
		-td $(GENERATED_DIR) \
		-faf $(fame_annos) \
		-ggcp $(PLATFORM_CONFIG_PACKAGE) \
		-ggcs $(PLATFORM_CONFIG)
