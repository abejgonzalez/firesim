# See LICENSE for license details.

##########################
# Target-RTL generation:
#
# generate the 'FIRRTL_FILE' and 'ANNO_FILE' used by the midas compiler.
# in this case, uses the 'midas.chiselstage.Generator' generator to build the
# configuration specified by the project's 'config.mk' (this
# 'midas.chiselstage.Generator' is specific to FireSim and properly places
# files in the proper directories).
##########################

$(FIRRTL_FILE) $(ANNO_FILE) &: $(firesim_main_srcs) $(firesim_test_srcs)
	@mkdir -p $(@D)
	bazel run //:chisel-generator -- \
		--target-dir $(GENERATED_DIR) \
		--name $(long_name) \
		--top-module $(DESIGN_PACKAGE).$(DESIGN) \
		--configs $(TARGET_CONFIG_QUALIFIED)
