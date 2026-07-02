puts "=== P2: Extracting ADC_TOP wire parasitics from OUR GDS ==="
set OUT_DIR "/home/ank/Desktop/WORK/T_5_new/caravel_user_project/tests/adc_characterization/dut/adc/extract_adc_top"
set GDS_FILE "/home/ank/Desktop/WORK/T_5_new/caravel_user_project/ip/ADC_TOP/gds/ADC_TOP.gds"
cd $OUT_DIR
gds read $GDS_FILE
load ADC_TOP
select top cell
extract do local
extract all
ext2spice scale off
ext2spice lvs
ext2spice cthresh 0.01
ext2spice rthresh 0.01
ext2spice hierarchy on
ext2spice -o ADC_TOP_our_parasitics.spice ADC_TOP
puts "=== Done: ADC_TOP_our_parasitics.spice ==="
quit
