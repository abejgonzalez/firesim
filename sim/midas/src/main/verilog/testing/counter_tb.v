module testbench;

  // Inputs
  reg clk;
  reg reset;
  reg enable;

  // Outputs
  wire [7:0] out;

  // Instantiate the counter module
  counter uut (
    .clk(clk),
    .reset(reset),
    .enable(enable),
    .out(out)
  );

  // Clock generation
  initial begin
    clk = 0;
    forever #5 clk = ~clk;
  end

  // Stimulus
  initial begin
    // Initial values
    reset = 1;
    enable = 0;

    // Apply reset
    #10;
    reset = 0;

    // Enable the counter
    #10;
    enable = 1;

    // Run for a while
    #100;

    // Stop simulation
    $finish;
  end

  // Monitor output
  initial begin
    $monitor("Time = %0t, clk = %b, reset = %b, enable = %b, out = %d", $time, clk, reset, enable, out);
  end

endmodule
