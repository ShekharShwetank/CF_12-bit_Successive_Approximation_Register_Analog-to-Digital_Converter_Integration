# Magic TCL script: extract res_div post-layout SPICE from OUR ADC_TOP.gds
# Runs in batch mode: magic -dnull -noconsole -rcfile <magicrc> extract_our_res_div.tcl

set PDK_MAGICRC "/home/ank/Desktop/WORK/T_5_new/ci-Nov-25-tc-3/dependencies/pdks/ciel/sky130/versions/3e0e31dcce8519a7dbb82590346db16d91b7244f/sky130A/libs.tech/magic/sky130A.magicrc"
set GDS_FILE   "/home/ank/Desktop/WORK/T_5_new/caravel_user_project/ip/ADC_TOP/gds/ADC_TOP.gds"
set OUT_DIR    "/home/ank/Desktop/WORK/T_5_new/caravel_user_project/tests/adc_characterization/dut/adc/extract"

# Change to output directory so .ext and .spice files land there
cd $OUT_DIR

# Load the GDS
puts "Loading GDS: $GDS_FILE"
gds read $GDS_FILE

# Load the res_div cell (the cell we want to extract)
puts "Loading cell: res_div"
load res_div

# Select the full cell
select top cell

# Run extraction with full RC parasitics
puts "Extracting parasitics..."
extract do local       ;# keep .ext files local to output dir
extract all

# Convert .ext to SPICE with all parasitics
puts "Converting to SPICE..."
ext2spice lvs           ;# LVS-style: include device parameters
ext2spice short resistor ;# treat shorts as resistors
ext2spice -o res_div_our_extracted.spice res_div

puts "Done. Output: $OUT_DIR/res_div_our_extracted.spice"
quit
