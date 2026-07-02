<div align="center">

<img src="https://umsousercontent.com/lib_lnlnuhLgkYnZdkSC/hj0vk05j0kemus1i.png" alt="ChipFoundry Logo" height="140" />

[![Typing SVG](https://readme-typing-svg.demolab.com?font=Inter&size=44&duration=3000&pause=600&color=4C6EF5&center=true&vCenter=true&width=1100&lines=12-bit+SAR+ADC+User+Project;OpenLane+%2B+ChipFoundry+Flow;Verification+and+Characterization)](https://git.io/typing-svg)

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![ChipFoundry Marketplace](https://img.shields.io/badge/ChipFoundry-Marketplace-6E40C9.svg)](https://platform.chipfoundry.io/marketplace)

</div>

## Table of Contents
- [Overview](#overview)
- [Documentation & Resources](#documentation--resources)
- [Prerequisites](#prerequisites)
- [Project Structure](#project-structure)
- [Starting Your Project](#starting-your-project)
- [Development Flow](#development-flow)
- [GPIO Configuration](#gpio-configuration)
- [Verification & Characterization](#verification--characterization)
- [Local Precheck](#local-precheck)
- [Checklist for Shuttle Submission](#checklist-for-shuttle-submission)

---

## Overview
This repository contains a **12-bit Successive Approximation Register (SAR) Analog-to-Digital Converter (ADC)** user project integrated into the **Caravel chip user space**. It combines ChipFoundry's `sky130_ef_ip__adc3v_12bit` analog macro with a custom digital SAR controller (`sar_ctrl.v`) and is instantiated inside `user_project_wrapper.v` via direct LA/GPIO control (`ADC_TOP`).

The ADC uses:
* **Analog Pin Connection:** The analog input is routed to `analog_io[16]`.
* **Direct LA/GPIO Control:** Control and configurations are wired directly to Logic Analyzer (LA) signals for manual or firmware-driven control.

### Trim Divisor Note
The analog macro uses a trim divisor of `4069` rather than the traditional `4096`. As a result, codes `4069–4095` are unreachable by design. This scaling is compensated for in the characterization and conversion calculations:
$$V_{in} = V_{refL} + \text{code} \times \frac{V_{refH} - V_{refL}}{4069.0}$$

---

## Documentation & Resources
For detailed hardware specifications and register maps, refer to the following official documents:

* **[Caravel Datasheet](https://github.com/chipfoundry/caravel/blob/main/docs/caravel_datasheet_2.pdf)**: Detailed electrical and physical specifications of the Caravel harness.
* **[Caravel Technical Reference Manual (TRM)](https://github.com/chipfoundry/caravel/blob/main/docs/caravel_datasheet_2_register_TRM_r2.pdf)**: Complete register maps and programming guides for the management SoC.
* **[ChipFoundry Marketplace](https://platform.chipfoundry.io/marketplace)**: Access additional IP blocks, EDA tools, and shuttle services.

---

## Prerequisites
Ensure your environment meets the following requirements:

1. **Docker** [Linux](https://docs.docker.com/desktop/setup/install/linux/ubuntu/) | [Windows](https://docs.docker.com/desktop/setup/install/windows-install/) | [Mac](https://docs.docker.com/desktop/setup/install/mac-install/)
2. **Python 3.8+** with `pip` and environment dependencies.
3. **Git**: For repository management.

---

## Project Structure
A successful Caravel project requires a specific directory layout for the automated tools to function:

| Directory | Description |
| :--- | :--- |
| `openlane/` | Configuration files for hardening macros and the wrapper. |
| `verilog/rtl/` | Source Verilog code for the project wrapper. |
| `verilog/gl/` | Gate-level netlists (generated after hardening). |
| `verilog/dv/` | Design Verification (cocotb and Verilog testbenches). |
| `ip/ADC_TOP/` | GDS, LEF, PNL, and RTL source code of the 12-bit SAR ADC IP macro block. |
| `tests/adc_characterization/` | Python/ngspice/iverilog verification and characterization suite. |
| `gds/` | Final GDSII binary files for fabrication. |
| `lef/` | Library Exchange Format files for the macros. |

---

## Starting Your Project

### 1. Repository Setup
Create a new repository based on the template and clone it to your local machine:

```bash
git clone <your-github-repo-URL>
pip install chipfoundry-cli
cd <project_name>
```

### 2. Platform Login

Log in to the ChipFoundry platform (required before `cf init`, `cf push`, `cf pull`, etc.):

```bash
cf login
```

### 3. Project Initialization

> [!IMPORTANT]
> Run this first! Initialize your project configuration:

```bash
cf init
```

This creates `.cf/project.json` with project metadata. **This must be run before any other commands** (`cf setup`, `cf gpio-config`, `cf harden`, `cf precheck`, `cf verify`).

### 4. Environment Setup
Install the ChipFoundry CLI tool and set up the local environment (PDKs, OpenLane, and Caravel lite):

```bash
cf setup
```

The `cf setup` command installs:

- Caravel Lite: The Caravel SoC template.
- Management Core: RISC-V management area required for simulation.
- OpenLane: The RTL-to-GDS hardening flow.
- PDK: Skywater 130nm process design kit.
- Timing Scripts: For Static Timing Analysis (STA).

---

## Development Flow

### Hardening the Design
Hardening is the process of synthesizing your RTL and performing Place & Route (P&R) to create a GDSII layout.

#### Macro Hardening
Create a subdirectory for each custom macro under `openlane/` containing your `config.tcl`.

```bash
cf harden --list         # List detected configurations
cf harden <macro_name>   # Harden a specific macro
```

#### Integration
The macro is instantiated in `verilog/rtl/user_project_wrapper.v` as:

```verilog
ADC_TOP i_adc_top (
`ifdef USE_POWER_PINS
    .DVPWR(vccd1),
    .DVGND(vssd1),
    .AVPWR(vdda1),
    .AVGND(vssa1),
`endif
    .ena_follower_amp(la_data_in[0]),
    .ena_adc(la_data_in[1]),
    .adc_reset(la_data_in[2]),
    .adc_hold(la_data_in[3]),
    .adc_dac_val(la_data_in[15:4]),
    .adc_cmp(la_data_out[0]),
    .adc_in(analog_io[16])
);
```

Ensure your `openlane/user_project_wrapper/config.json` environment variables (`VERILOG_FILES_BLACKBOX`, `EXTRA_LEFS`, `EXTRA_GDS_FILES`) point to the `ADC_TOP` macros.

#### Wrapper Hardening
Finalize the top-level user project wrapper:

```bash
cf harden user_project_wrapper
```

### Static Timing Analysis (STA)
Verify that your design meets timing constraints using OpenSTA:

```bash
make extract-parasitics
make create-spef-mapping
make caravel-sta
```

> [!NOTE]
> Run `make setup-timing-scripts` if you need to update the STA environment.

---

## GPIO Configuration
Configure the power-on default configuration for each GPIO using the interactive CLI tool.

**Use the GPIO configuration command:**
```bash
cf gpio-config
```

This command will:
- Present an interactive form for configuring GPIO pins 5-37 (GPIO 0-4 are fixed system pins)
- Show available GPIO modes with descriptions
- Allow selection by number, partial key, or full mode name
- Save configuration to `.cf/project.json` (as hex values)
- Automatically update `verilog/rtl/user_defines.v` with the new configuration
- Automatically run `gen_gpio_defaults.py` to generate GPIO defaults for simulation (if Caravel is installed)

**GPIO Pin Information:**
- GPIO[0] to GPIO[4]: Preset system pins (do not change).
- GPIO[5] to GPIO[37]: User-configurable pins.

**Available GPIO Modes:**
- Management modes: `mgmt_input_nopull`, `mgmt_input_pulldown`, `mgmt_input_pullup`, `mgmt_output`, `mgmt_bidirectional`, `mgmt_analog`
- User modes: `user_input_nopull`, `user_input_pulldown`, `user_input_pullup`, `user_output`, `user_bidirectional`, `user_output_monitored`, `user_analog`

> [!NOTE]
> GPIO configuration is required before running `cf precheck` or `cf verify`. Invalid modes cannot be saved - all GPIOs must have valid configurations.

---

## Verification & Characterization

### 1. Simulation
We use cocotb for functional verification of the wrapper. Ensure your file lists are updated in `verilog/includes/`.

**Configure GPIO settings first (required before verification):**
```bash
cf gpio-config
```

This interactive command will:
- Configure all GPIO pins interactively
- Automatically update `verilog/rtl/user_defines.v`
- Automatically run `gen_gpio_defaults.py` to generate GPIO defaults for simulation

Run RTL Simulation:
```bash
cf verify <test_name>
```

Run Gate-Level (GL) Simulation:
```bash
cf verify <test_name> --sim gl
```

Run all verification tests:
```bash
cf verify --all
```

### 2. ADC Characterization Suite
A comprehensive verification and characterization suite is located in `tests/adc_characterization`. This suite validates the design against absolute performance thresholds across schematic, post-layout extracted SPICE, and RTL levels.

To run the characterization suite:
```bash
python tests/adc_characterization/run_all_tests.py
```

#### Verification Engines
The characterization suite evaluates the ADC design using three distinct engines:
* **`[BEHAVIORAL]`**: A Python SAR model re-implementing Efabless `sky130_ef_ip__adc3v_12bit` behavior. Used for static DC metrics (DNL/INL) and dynamic AC FFT analysis (SNR/SFDR/THD/ENOB/IMD) against absolute performance thresholds.
* **`[PHYSICAL]`**: Magic GDS→SPICE extraction combined with ngspice transistor/resistor simulations. Covers the open-source resistor divider chain (`res_div`) and `ADC_TOP` wire parasitics.
* **`[HYBRID]`**: Actual RTL simulation in iverilog/vvp combined with behavioral analog models.

#### Physical Design Highlights
* **Resistor Divider Parasitics**: Layout extraction verifies a total parasitic capacitance of **23.797 fF** for the resistor divider (`res_div`).
* **Top Level Parasitics**: The wire parasitic extraction of `ADC_TOP` measures a total parasitic capacitance of **30.261 pF**.
* **Contact Shift**: Layout updates include a contact shift of `Y=+0.8µm` (layout-extracted verified) to optimize routing path impedance and improve settling time.

---

## Local Precheck
Before submitting your design for fabrication, run the local precheck to ensure it complies with all shuttle requirements:

> [!IMPORTANT]
> GPIO configuration is required before running precheck. Make sure you've run `cf gpio-config` first.

```bash
cf precheck
```

You can also run specific checks or disable LVS:

```bash
cf precheck --disable-lvs                    # Skip LVS check
cf precheck --checks gpio_defines --checks xor  # Run specific checks only
```

---

## Checklist for Shuttle Submission
- [ ] Top-level macro is named `user_project_wrapper`.
- [ ] Full Chip Simulation passes for both RTL and GL.
- [ ] Hardened Macros (including `ADC_TOP`) are LVS and DRC clean.
- [ ] `user_project_wrapper` matches the required pin order/template.
- [ ] Design passes the local `cf precheck`.
- [ ] Documentation (this README) is updated with project-specific details.

