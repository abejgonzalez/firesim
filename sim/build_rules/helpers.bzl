def firesim_genrule(name, cmd, **kwargs):
  appended_cmd = """
name_quintuplet=$(PLATFORM)-$(TARGET_PROJECT)-$(DESIGN)-$(TARGET_CONFIG)-$(PLATFORM_CONFIG)
long_name=$(DESIGN_PACKAGE).$(DESIGN).$(TARGET_CONFIG)
BUILD_DIR=generated-src
GENERATED_DIR=$${{BUILD_DIR}}/$(PLATFORM)/$${{name_quintuplet}}
OUTPUT_DIR=output/$(PLATFORM)/$${{name_quintuplet}}
FIRRTL_FILE=$${{GENERATED_DIR}}/$${{long_name}}.fir
ANNO_FILE=$${{GENERATED_DIR}}/$${{long_name}}.anno.json
simulator_verilog=$${{GENERATED_DIR}}/$(BASE_FILE_NAME).sv
simulator_xdc=$${{GENERATED_DIR}}/$(BASE_FILE_NAME).synthesis.xdc
{cmd}
""".format(cmd=cmd)
  native.genrule(
    name=name,
    cmd=appended_cmd,
    **kwargs)

def plugin_chisel_generator(name, generator):
    firesim_genrule(
        name = name,
        outs = [
            "chisel-generator.tar.gz",
        ],
        tools = [generator],
        cmd = """
    mkdir -p $$GENERATED_DIR
    $(location {generator}) \
            --target-dir $${{GENERATED_DIR}} \
            --name $(NAME) \
            --top-module $(TOP_MODULE) \
            --configs $(CONFIGS)
    tar czf $@ $${{GENERATED_DIR}}
        """.format(generator=generator),
        message = "Invoke the Chisel generator built-in with FireSim",
    )

def plugin_golden_gate(name, generator):
    firesim_genrule(
        name = name,
        srcs = [generator],
        outs = [
            "golden-gate.tar.gz",
        ],
        tools = ["//midas/src/main/scala:golden-gate"],
        cmd = """
    tar xzf $(location {generator})
    $(location //midas/src/main/scala:golden-gate) \
        -i $${{FIRRTL_FILE}} \
        -faf $${{ANNO_FILE}} \
        -td $${{GENERATED_DIR}} \
        -ggcp $(PLATFORM_CONFIG_PACKAGE) \
        -ggcs $(PLATFORM_CONFIG) \
        --output-filename-base $(BASE_FILE_NAME) \
        --allow-unrecognized-annotations \
        --no-dedup
    grep -sh ^ $${{GENERATED_DIR}}/firrtl_black_box_resource_files.f | xargs cat >> $${{simulator_verilog}}
    tar czf $@ $${{GENERATED_DIR}}
        """.format(generator=generator),
        message = "Invoke the GoldenGate compiler with the Chisel generator built-in with FireSim",
    )
