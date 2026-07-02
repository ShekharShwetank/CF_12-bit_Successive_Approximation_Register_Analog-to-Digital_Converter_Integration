* res_div DC Simulation Testbench - SINGLE-DESIGN CHARACTERIZATION
* Uses sky130A PDK with TT corner, VDDA=3.0V
* This testbench establishes the vref voltage for the ADC's common-mode input.

* ============ PDK Library Path ============
.lib /home/ank/.ciel/sky130A/libs.tech/ngspice/sky130.lib.spice tt

* ============ Parasitic sub-circuit models ============
.include /home/ank/.ciel/sky130A/libs.tech/ngspice/parasitics/sky130_fd_pr__model__parasitic__res_po.model.spice
.include /home/ank/.ciel/sky130A/libs.tech/combined/rescap/sky130_fd_pr__model__res.model.spice

* ============ res_high_po model ============
.include /home/ank/.ciel/sky130A/libs.ref/sky130_fd_pr/spice/sky130_fd_pr__res_high_po.model.spice

* ============ res_div Subcircuit ============
.include res_div.spice

* ============ Supply Sources ============
VDDA vdda 0 DC 3.0
VGND vssa 0 DC 0.0
VSUB vsub 0 DC 0.0

* ============ DUT: res_div Instance ============
* Ports: vsub vdda vssa vref
* res_div ports: vsub vdda vssa vref
Xdut vsub vdda vssa vref res_div

* ============ Load: high-impedance probe ============
Rload vref 0 1G

* ============ Simulation ============
.control
  set ngbehavior=hsa
  set ng_nomodcheck
  op
  echo ""
  echo "=== res_div DC RESULT (tt corner, VDDA=3.0V, T=27C) ==="
  echo ""
  echo -n "VDDA  = "
  print v(vdda)
  echo -n "VSSA  = "
  print v(vssa)
  echo -n "VREF  = "
  print v(vref)
  let ratio = v(vref)/v(vdda)
  echo -n "VREF/VDDA ratio = "
  print ratio
  let offset_from_half = (v(vref) - v(vdda)/2)
  echo -n "Offset from VDDA/2 = "
  print offset_from_half
  echo ""
  echo "Ideal for 6-of-12 divider: VREF = 1.5000 V"
  quit
.endc

.end
