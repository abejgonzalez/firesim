# See LICENSE for license details.

$(FIRRTL_FILE) $(ANNO_FILE) &: $(firesim_main_srcs) $(firesim_test_srcs)
	@mkdir -p $(@D)
	bazel run //:chisel-generator -- \
		--target-dir $(GENERATED_DIR) \
		--name $(long_name) \
		--top-module $(DESIGN_PACKAGE).$(DESIGN) \
		--configs $(TARGET_CONFIG_QUALIFIED)
