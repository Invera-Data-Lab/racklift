"""Body (main) board REV O (ASTIK): 2-layer, top-side SMD motherboard for Seeed Fusion PCBA (99 x 96 mm).

What it is: the board data for pcb/make_pcb.py (pixi run pcb-body --regenerate). Parts, nets and pre-routes are here;
Freerouting routes it, pcb/power_finish.py then re-routes the power nets wide and adds the F.Cu GND pour + vias
(POWER_FINISH / POWER_POURS / POWER_GND_PADS below), pcb/power_check.py verifies the copper that feeds each power pin
(POWER_PATHS / POWER_LOOPS), and pcb/export_assembly.py writes the Seeed BOM + pick-and-place (MPN / DNP).

REV O over REV N (checked against the datasheets, DRC 0 / 0 at 0.16 mm = 6/6 mil, power_check all OK):
  * L1 / L2 turned 270 deg: their SW pads face the TPS54302 SW pin (3.4 mm) and the XL4015 / D2 (4.9 mm)
  * C_5IN1 / C_5IN2 on the TPS54302's VIN side (VBAT pad 2.0 mm from pin 3), boot cap on its BST side
  * C_5OUT1 right under L1's +5V pad; C_TVM's VBAT pad toward the TMC2209 VS pin (4.0 mm)
  * VBAT re-routed wide: >= 1.2 mm to both DRV8871 and C_MOT, >= 0.9 mm to the TMC2209 / C1 / TPS54302, pour to the XL4015
  * H1/H2 motor 1.0 mm, +6V 1.4 mm, every power GND pad on solid F.Cu + B.Cu GND pours with power-pad + stitching vias
Kept from REV M/N: J4 coil order (OA1 OA2 OB1 OB2), R_PD15 on GPIO15, 0.5 W 1206 sense resistors, AP2112K-3.3,
14-pin umbilicals with separate sensor / servo GND, ILIM 24 k (2.67 A), USBLC6-2SC6, 100 nF on the 49E ADC inputs.
"""

NAME = "body_board"
TITLE = "RackLift5 ASTIK"
REV = "O6"   # O5 (C_6FF) + datasheet parts: HX711 input filter, INB grounded, C_TVM2; tests: pcb/body_board_O6/, ../body_board_O4/
LAYERS = 2
BOARD_W, BOARD_H = 99.0, 96.0
MOUNT_HOLES = [(4.0, 4.0), (95.0, 4.0), (4.0, 92.0), (95.0, 92.0)]

SIGNAL_W = 0.16
NET_W = {
    "VBAT_RAW": 1.6, "VBAT": 1.2, "GND": 0.6,
    "+6V": 1.4, "SW_6V": 1.2,
    "+5V": 0.9, "SW_5V": 0.9, "USB_VBUS": 0.5, "V5_LOGIC": 0.5, "+3V3": 0.5,
    "M_OA1": 0.65, "M_OA2": 0.65, "M_OB1": 0.65, "M_OB2": 0.65,
    "TMC_BRA": 0.65, "TMC_BRB": 0.65,
    "H1_MOT_A": 1.0, "H1_MOT_B": 1.0, "H2_MOT_A": 1.0, "H2_MOT_B": 1.0,
}
CLEARANCE = 0.16
EDGE_CLEARANCE = 0.5
PAD_D = 1.75
PAD_LONG = 2.3

LIB = {
    # SMD ICs & Power (exact datasheet thermal pads + 0.30 mm free-tier thermal vias)
    "esp32": "RF_Module:ESP32-WROOM-32",
    "qfn28": "Package_DFN_QFN:QFN-28-1EP_5x5mm_P0.5mm_EP3.35x3.35mm_ThermalVias",
    "hsop8": "Package_SO:HSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.1mm_ThermalVias",
    "sot23_5": "Package_TO_SOT_SMD:SOT-23-5",
    "sot23_6": "Package_TO_SOT_SMD:SOT-23-6",
    "soic8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    "to263": "Package_TO_SOT_SMD:TO-263-5_TabPin3",
    "tssop28": "Package_SO:TSSOP-28_4.4x9.7mm_P0.65mm",
    "ssop28": "Package_SO:SSOP-28_5.3x10.2mm_P0.65mm",
    "soic16": "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm",
    "sot23": "Package_TO_SOT_SMD:SOT-23",
    "usbc": "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    "btn": "Button_Switch_SMD:SW_SPST_B3U-1000P",
    "led0805": "LED_SMD:LED_0805_2012Metric",
    "dsod123": "Diode_SMD:D_SOD-123",
    "dsmb": "Diode_SMD:D_SMB",
    "ind22": "Inductor_SMD:L_12x12mm_H8mm",
    "buz": "Buzzer_Beeper:Buzzer_CUI_CPT-9019S-SMT",
    "r0805": "Resistor_SMD:R_0805_2012Metric",
    "r1206": "Resistor_SMD:R_1206_3216Metric",
    "c0805": "Capacitor_SMD:C_0805_2012Metric",
    "c1206": "Capacitor_SMD:C_1206_3216Metric",
    "cp220": "Capacitor_SMD:CP_Elec_8x10",
    # THT Connectors (DNP — only 6 mechanical connectors left!)
    "xh4": "Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
    "xh14": "Connector_JST:JST_XH_B14B-XH-A_1x14_P2.50mm_Vertical",
    "tb2": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-2-3.5-H_1x02_P3.50mm_Horizontal",
    "hole": "MountingHole:MountingHole_3.2mm_M3",
}

PARTS = [
    # --- 1. BARE ESP32-WROOM-32E (antenna top edge, clear of H1 & J4) ---
    ("U_ESP", "esp32", "ESP32-WROOM-32E", 34.0, 14.5, 0, {
        1: "GND", 2: "+3V3", 3: "ESP_EN",
        4: "VSENSE", 5: "H1_49EA_ADC", 6: "H1_49EB_ADC", 7: "H2_49EA_ADC", 8: "H2_49EB_ADC",
        9: "HX_DT", 10: "HX_SCK", 11: "H1_EA_CL", 12: "H1_EB_CL", 13: "H2_EA_CL",
        15: "GND", 16: "H2_EB_CL",
        23: "H2_IN2", 24: "H2_IN1", 25: "ESP_IO0", 26: "H1_IN2",
        27: "PDN", 28: "TMC_TX", 29: "BZ_PWM",
        30: "H1_IN1", 31: "TMC_STEP",
        33: "SDA", 34: "ESP_RXD", 35: "ESP_TXD", 36: "SCL", 37: "TMC_DIR",
        38: "GND", 39: "GND",
    }),
    ("C_ESP1", "c0805", "10uF", 22.5, 11.5, 0, {1: "+3V3", 2: "GND"}),
    ("C_ESP2", "c0805", "100nF", 22.5, 14.5, 0, {1: "+3V3", 2: "GND"}),

    # --- 2. USB-C + USBLC6-2SC6 ESD + Schottky OR-ing + CH340C + AP2112K-3.3 + Auto-Flash ---
    ("J_USB", "usbc", "USB-C", 32.0, 93.0, 0, {
        "A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND", "SH": "GND",
        "A4": "USB_VBUS", "B4": "USB_VBUS", "A9": "USB_VBUS", "B9": "USB_VBUS",
        "A5": "USB_CC1", "B5": "USB_CC2",
        "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM",
    }),
    # USBLC6-2SC6 (SOT-23-6): 1,6=DP, 2=GND, 3,4=DM, 5=USB_VBUS — right behind J_USB!
    ("U_ESD", "sot23_6", "USBLC6-2SC6", 32.0, 84.5, 0, {
        1: "USB_DP", 2: "GND", 3: "USB_DM", 4: "USB_DM", 5: "USB_VBUS", 6: "USB_DP",
    }),
    ("R_CC1", "r0805", "5.1k", 24.5, 86.5, 0, {1: "USB_CC1", 2: "GND"}),
    ("R_CC2", "r0805", "5.1k", 39.5, 86.5, 0, {1: "USB_CC2", 2: "GND"}),
    ("D_USB", "dsmb", "SS54", 39.0, 81.0, 0, {1: "V5_LOGIC", 2: "USB_VBUS"}),
    ("D_5V", "dsmb", "SS54", 46.5, 81.0, 0, {1: "V5_LOGIC", 2: "+5V"}),

    ("U_USB", "soic16", "CH340C", 31.0, 73.5, 90, {
        1: "GND", 2: "ESP_RXD", 3: "ESP_TXD", 4: "+3V3", 5: "USB_DP", 6: "USB_DM",
        13: "CH_DTR", 14: "CH_RTS", 16: "+3V3",
    }),
    ("C_USB", "c0805", "100nF", 31.0, 66.0, 0, {1: "+3V3", 2: "GND"}),
    ("Q1", "sot23", "MMBT3904", 21.0, 74.0, 0, {1: "Q1_B", 2: "CH_RTS", 3: "ESP_EN"}),
    ("Q2", "sot23", "MMBT3904", 21.0, 81.5, 0, {1: "Q2_B", 2: "CH_DTR", 3: "ESP_IO0"}),
    ("R_Q1", "r0805", "10k", 21.0, 70.0, 0, {1: "CH_DTR", 2: "Q1_B"}),
    ("R_Q2", "r0805", "10k", 21.0, 78.0, 0, {1: "CH_RTS", 2: "Q2_B"}),
    ("R_EN", "r0805", "10k", 22.5, 17.5, 0, {1: "ESP_EN", 2: "+3V3"}),
    ("C_EN", "c0805", "1uF", 22.5, 20.5, 0, {1: "ESP_EN", 2: "GND"}),
    ("R_IO0", "r0805", "10k", 21.0, 85.5, 0, {1: "ESP_IO0", 2: "+3V3"}),
    ("SW_EN", "btn", "EN", 14.5, 86.0, 0, {1: "ESP_EN", 2: "GND"}),
    ("SW_IO0", "btn", "BOOT", 14.5, 91.5, 0, {1: "ESP_IO0", 2: "GND"}),

    # AP2112K-3.3TRG1 (SOT-23-5, 600 mA, 0.25 V dropout, ceramic-stable with 22 uF 1206 out!)
    # Pinout: 1=VIN, 2=GND, 3=EN, 4=NC, 5=VOUT
    ("U_LDO", "sot23_5", "AP2112K-3.3", 42.0, 71.0, 0, {
        1: "V5_LOGIC", 2: "GND", 3: "V5_LOGIC", 5: "+3V3",
    }),
    ("C_LDO1", "c0805", "10uF", 42.0, 66.5, 0, {1: "V5_LOGIC", 2: "GND"}),
    ("C_LDO2", "c1206", "22uF 25V", 45.25, 71.5, 270, {1: "+3V3", 2: "GND"}),
    ("C_LDO3", "c0805", "100nF", 36.5, 62.5, 0, {1: "+3V3", 2: "GND"}),

    ("R_LED", "r0805", "220R", 49.0, 50.5, 0, {1: "+3V3", 2: "LED_A"}),
    ("D_PWR", "led0805", "GREEN PWR", 49.0, 54.0, 0, {1: "GND", 2: "LED_A"}),
    ("R_STAT", "r0805", "220R", 54.5, 50.5, 0, {1: "MCP_STAT", 2: "STAT_A"}),
    ("D_STAT", "led0805", "BLUE STAT", 54.5, 54.0, 0, {1: "GND", 2: "STAT_A"}),
    ("R_BZ", "r0805", "220R", 81.0, 48.0, 0, {1: "BZ_PWM", 2: "BZ_DRV"}),
    ("R_IO5", "r0805", "10k", 81.0, 51.0, 0, {1: "BZ_PWM", 2: "+3V3"}),
    ("BZ1", "buz", "MLT-9018", 89.5, 47.0, 0, {1: "BZ_DRV", 2: "GND"}),

    # --- 3. REVERSE-POLARITY P-MOSFET + TVS + BULK + TIGHT 6V & 5V BUCK LAYOUTS ---
    ("Q_REV", "soic8", "AO4407A", 54.0, 76.5, 0, {
        1: "VBAT", 2: "VBAT", 3: "VBAT", 4: "REV_G",
        5: "VBAT_RAW", 6: "VBAT_RAW", 7: "VBAT_RAW", 8: "VBAT_RAW",
    }),
    ("D_ZREV", "dsod123", "BZT52C10", 54.0, 82.5, 0, {1: "VBAT", 2: "REV_G"}),
    ("R_GREV", "r0805", "100k", 60.0, 82.5, 0, {1: "REV_G", 2: "GND"}),
    ("D_TVS", "dsmb", "SMBJ18A", 61.5, 76.5, 0, {1: "VBAT", 2: "GND"}),
    ("C_VBAT", "cp220", "220uF 35V", 52.0, 65.5, 0, {1: "VBAT", 2: "GND"}),

    # 6V servo buck: XL4015E1 (5 A) — ULTRA-TIGHT loop! C_6IN1/2/3 right at VIN/GND, D2 & L2 (rot=90) right at SW_6V!
    ("U_6V", "to263", "XL4015E1", 73.5, 59.5, 0, {
        1: "GND", 2: "FB_6V", 3: "SW_6V", 4: "VC_6V", 5: "VBAT",
    }),
    ("C_6IN1", "c1206", "22uF 25V", 60.2, 62.5, 180, {1: "VBAT", 2: "GND"}),
    ("C_6IN2", "c1206", "22uF 25V", 60.2, 65.8, 180, {1: "VBAT", 2: "GND"}),
    ("C_6IN3", "c0805", "100nF", 60.2, 59.5, 180, {1: "VBAT", 2: "GND"}),
    ("C_6IN4", "c1206", "22uF 25V", 65.6, 66.5, 0, {1: "VBAT", 2: "GND"}),     # at XL4015 VIN: short hot loop via GND vias to D2
    ("C_6VC", "c0805", "1uF", 60.2, 56.5, 0, {1: "VC_6V", 2: "VBAT"}),
    ("R_6VH", "r0805", "39k", 60.5, 50.5, 0, {1: "+6V", 2: "FB_6V"}),
    # REV O5: XL4015 feed-forward capacitor (CFF in the datasheet) across R_6VH
    ("C_6FF", "c0805", "22nF", 57.6, 50.5, 270, {1: "+6V", 2: "FB_6V"}),
    ("R_6VL", "r0805", "10k", 60.5, 53.5, 0, {1: "FB_6V", 2: "GND"}),
    ("D2", "dsmb", "SS54", 74.0, 67.8, 0, {1: "SW_6V", 2: "GND"}),
    ("L2", "ind22", "22uH 5A", 73.0, 77.5, 270, {1: "SW_6V", 2: "+6V"}),    # rot 270: SW pad faces the XL4015 / D2
    ("C_6OUT1", "cp220", "220uF 35V", 70.0, 90.0, 0, {1: "+6V", 2: "GND"}),
    ("C_6OUT2", "c1206", "22uF 25V", 61.0, 88.5, 0, {1: "+6V", 2: "GND"}),
    ("C_6OUT3", "c0805", "100nF", 61.0, 92.0, 0, {1: "+6V", 2: "GND"}),

    # 5V sync buck: TI TPS54302DDCR — ULTRA-TIGHT loop! U_5V rot=90 faces L1 (rot=90) 3.4 mm away; C_5IN 2.5 mm from VIN!
    ("U_5V", "sot23_6", "TPS54302", 89.5, 69.5, 90, {
        1: "GND", 2: "SW_5V", 3: "VBAT", 4: "FB_5V", 6: "BST_5V",
    }),
    # input caps on the VIN (pin 3) side, VBAT pad 2 mm from the pin; boot cap on the BST (pin 6) side
    ("C_5IN1", "c0805", "10uF", 92.4, 69.5, 90, {1: "VBAT", 2: "GND"}),
    ("C_5IN2", "c0805", "100nF", 94.4, 69.5, 90, {1: "VBAT", 2: "GND"}),
    ("C_B5V", "c0805", "100nF", 86.7, 69.5, 270, {1: "BST_5V", 2: "SW_5V"}),
    ("R_5VH", "r0805", "100k", 94.0, 66.0, 0, {1: "+5V", 2: "FB_5V"}),
    ("C_5FF", "c0805", "75pF", 94.0, 63.0, 0, {1: "+5V", 2: "FB_5V"}),
    ("R_5VL1", "r0805", "20k", 89.5, 64.0, 0, {1: "FB_5V", 2: "GND"}),
    ("R_5VL2", "r0805", "39k", 89.5, 61.0, 0, {1: "FB_5V", 2: "GND"}),
    ("L1", "ind22", "22uH 5A", 89.5, 79.0, 270, {1: "SW_5V", 2: "+5V"}),    # rot 270: SW pad 3.4 mm from pin 2
    ("C_5OUT1", "c1206", "22uF 25V", 89.5, 88.4, 270, {1: "+5V", 2: "GND"}),   # right under L1's +5V pad
    ("C_5OUT2", "c1206", "22uF 25V", 85.0, 92.0, 0, {1: "+5V", 2: "GND"}),
    ("C_5OUT3", "c0805", "100nF", 92.6, 87.6, 0, {1: "+5V", 2: "GND"}),

    # --- 4. ONBOARD H1 & H2 WORM-MOTOR DRIVERS (rot=180 so OUT1/OUT2 face J8/J9; C_M1/C_M2 < 3 mm from VBAT pin!) ---
    ("U_M1", "hsop8", "DRV8871 H1", 17.5, 39.5, 180, {
        1: "GND", 2: "H1_IN2", 3: "H1_IN1", 4: "M1_ILIM", 5: "VBAT",
        6: "H1_MOT_A", 7: "GND", 8: "H1_MOT_B", 9: "GND",
    }),
    ("R_IL1", "r0805", "24k", 17.5, 45.5, 0, {1: "M1_ILIM", 2: "GND"}),
    ("C_M1", "c0805", "100nF", 15.0, 34.5, 0, {1: "VBAT", 2: "GND"}),

    ("C_MOT", "cp220", "220uF 35V", 18.0, 53.5, 0, {1: "VBAT", 2: "GND"}),

    ("U_M2", "hsop8", "DRV8871 H2", 17.5, 65.0, 180, {
        1: "GND", 2: "H2_IN2", 3: "H2_IN1", 4: "M2_ILIM", 5: "VBAT",
        6: "H2_MOT_A", 7: "GND", 8: "H2_MOT_B", 9: "GND",
    }),
    ("R_IL2", "r0805", "24k", 24.0, 65.0, 0, {1: "M2_ILIM", 2: "GND"}),
    ("R_PD15", "r0805", "2.2k", 24.0, 61.5, 0, {1: "H2_IN2", 2: "GND"}),
    ("C_M2", "c0805", "100nF", 16.0, 61.2, 0, {1: "VBAT", 2: "GND"}),

    # --- 5. BARE TMC2209-LA (EP3.35x3.35mm ThermalVias + 0.5W 1206 0.11R + FIXED J4 COIL ORDER!) ---
    ("U_TMC", "qfn28", "TMC2209-LA", 63.0, 19.5, 0, {
        1: "M_OB2", 2: "TMC_EN", 3: "GND", 4: "TMC_CPO", 5: "TMC_CPI", 6: "TMC_VCP",
        8: "TMC_5VOUT", 9: "GND", 10: "GND", 11: "TMC_DIAG", 13: "GND", 14: "PDN",
        15: "+3V3", 16: "TMC_STEP", 17: "TMC_VREF", 18: "GND", 19: "TMC_DIR", 20: "GND",  # STDBY low = run
        21: "M_OA2", 22: "VBAT", 23: "TMC_BRA", 24: "M_OA1", 26: "M_OB1", 27: "TMC_BRB",
        28: "VBAT", 29: "GND",
    }),
    ("C_CP", "c0805", "22nF", 57.9, 19.4, 270, {1: "TMC_CPO", 2: "TMC_CPI"}),
    ("C_VCP", "c0805", "100nF", 58.0, 22.1, 180, {1: "TMC_VCP", 2: "VBAT"}),
    ("C_5VO", "c0805", "4.7uF", 61.5, 24.5, 270, {1: "TMC_5VOUT", 2: "GND"}),
    ("C_TIO", "c0805", "100nF", 66.04, 23.6, 0, {1: "+3V3", 2: "GND"}),
    ("R_VR1", "r0805", "10k", 66.0, 27.5, 0, {1: "+3V3", 2: "TMC_VREF"}),
    ("R_VR2", "r0805", "10k", 66.0, 30.5, 0, {1: "TMC_VREF", 2: "GND"}),
    ("R_SA", "r1206", "0.11R 0.5W", 71.5, 17.0, 0, {1: "TMC_BRA", 2: "GND"}),
    ("R_SB", "r1206", "0.11R 0.5W", 59.1, 14.3, 180, {1: "TMC_BRB", 2: "GND"}),  # next to pin 27: short sense track
    ("C_TVM", "c0805", "100nF", 68.5, 14.5, 0, {1: "VBAT", 2: "GND"}),     # VBAT pad toward VS (pin 22)
    # REV O6: second 100 nF at the TMC2209's other VS pin (datasheet)
    ("C_TVM2", "c0805", "100nF", 57.0, 16.45, 180, {1: "VBAT", 2: "GND"}),
    ("R1", "r0805", "1k", 54.5, 27.5, 0, {1: "TMC_TX", 2: "PDN"}),
    ("R2", "r0805", "10k", 54.5, 30.5, 0, {1: "TMC_EN", 2: "+3V3"}),
    ("C1", "cp220", "220uF 35V", 80.5, 16.5, 0, {1: "VBAT", 2: "GND"}),

    # --- 6. PCA9685PW + MCP23017-E/SS + HX711 ---
    ("U_PCA", "tssop28", "PCA9685PW", 56.5, 41.0, 0, {
        1: "GND", 2: "GND", 3: "GND", 4: "GND", 5: "GND",
        6: "H1_PWM_RAW", 7: "H2_PWM_RAW",
        14: "GND", 23: "GND", 24: "GND", 25: "GND",
        26: "SCL", 27: "SDA", 28: "+3V3",
    }),
    ("R_P1", "r0805", "220R", 49.0, 39.0, 0, {1: "H1_PWM_RAW", 2: "H1_PWM"}),
    ("R_P2", "r0805", "220R", 49.0, 42.0, 0, {1: "H2_PWM_RAW", 2: "H2_PWM"}),
    ("C4", "c0805", "100nF", 56.5, 33.5, 0, {1: "+3V3", 2: "GND"}),

    ("U_MCP", "ssop28", "MCP23017-E/SS", 71.5, 41.0, 0, {
        1: "MCP_STAT", 3: "TMC_DIAG", 4: "TMC_EN",
        9: "+3V3", 10: "GND", 12: "SCL", 13: "SDA",
        15: "GND", 16: "GND", 17: "GND", 18: "+3V3",
        21: "H1_S0", 22: "H1_S90", 23: "H2_S0", 24: "H2_S90",
        25: "FORK_HOME", 26: "FORK_REACH", 27: "BTN_EN",
    }),
    ("C5", "c0805", "100nF", 65.0, 39.75, 180, {1: "+3V3", 2: "GND"}),
    ("R_S1", "r0805", "10k", 80.5, 35.0, 0, {1: "H1_S0", 2: "+3V3"}),
    ("R_S2", "r0805", "10k", 80.5, 38.0, 0, {1: "H1_S90", 2: "+3V3"}),
    ("R_S3", "r0805", "10k", 80.5, 41.0, 0, {1: "H2_S0", 2: "+3V3"}),
    ("R_S4", "r0805", "10k", 80.5, 44.0, 0, {1: "H2_S90", 2: "+3V3"}),

    ("U_HX", "soic16", "HX711", 36.5, 40.5, 90, {
        1: "+3V3_LC", 3: "+3V3_LC", 4: "GND", 5: "GND", 6: "HX_VBG",
        7: "LC_AN_F", 8: "LC_AP_F", 9: "GND", 10: "GND", 11: "HX_SCK", 12: "HX_DT",
        14: "GND", 15: "GND", 16: "+3V3",
    }),
    ("C6", "c0805", "100nF", 36.5, 47.0, 0, {1: "HX_VBG", 2: "GND"}),
    ("C7", "c0805", "100nF", 33.75, 46.1, 270, {1: "+3V3_LC", 2: "GND"}),
    # REV O3: filtered 3.3 V for the load cell (RF1 + CF1 -> +3V3_LC feeds only J5.1 and HX711 pins 1/3), C8 = HX711 DVDD
    ("RF1", "r0805", "10R", 31.8, 50.85, 0, {1: "+3V3", 2: "+3V3_LC"}),
    ("CF1", "c0805", "10uF", 31.9, 48.85, 180, {1: "+3V3_LC", 2: "GND"}),
    ("C8", "c0805", "100nF", 30.2, 43.0, 270, {1: "+3V3", 2: "GND"}),
    # REV O6: HX711 input filter (datasheet): 100R in each load-cell line + 100 nF across the filtered pair
    ("R_LN", "r0805", "100R", 40.35, 48.2, 0, {1: "LC_AN_F", 2: "LC_AN"}),
    ("R_LP", "r0805", "100R", 43.75, 48.2, 0, {1: "LC_AP_F", 2: "LC_AP"}),
    ("C_LC", "c0805", "100nF", 40.9, 46.2, 0, {1: "LC_AN_F", 2: "LC_AP_F"}),

    # --- 7. DIVIDERS (VBAT + 49E WITH 100 nF RC FILTERS!), UNIVERSAL ENCODER CLAMPS, I2C PULL-UPS ---
    ("R3", "r0805", "100k", 27.5, 26.5, 0, {1: "VBAT", 2: "VSENSE"}),
    ("R4", "r0805", "20k", 27.5, 29.5, 0, {1: "VSENSE", 2: "GND"}),
    ("C2", "c0805", "100nF", 27.5, 32.5, 0, {1: "VSENSE", 2: "GND"}),

    # 49E dividers (10k / 20k) + 100 nF RC low-pass filter caps (blocks 20 kHz motor PWM noise!)
    ("R5", "r0805", "10k", 14.5, 11.5, 0, {1: "H1_49EA_RAW", 2: "H1_49EA_ADC"}),
    ("R6", "r0805", "20k", 14.5, 14.5, 0, {1: "H1_49EA_ADC", 2: "GND"}),
    ("C_49A1", "c0805", "100nF", 18.5, 14.5, 0, {1: "H1_49EA_ADC", 2: "GND"}),

    ("R7", "r0805", "10k", 14.5, 17.5, 0, {1: "H1_49EB_RAW", 2: "H1_49EB_ADC"}),
    ("R8", "r0805", "20k", 14.5, 20.5, 0, {1: "H1_49EB_ADC", 2: "GND"}),
    ("C_49B1", "c0805", "100nF", 18.5, 20.5, 0, {1: "H1_49EB_ADC", 2: "GND"}),

    ("R9", "r0805", "10k", 33.5, 29.5, 0, {1: "H2_49EA_RAW", 2: "H2_49EA_ADC"}),
    ("R10", "r0805", "20k", 33.5, 32.5, 0, {1: "H2_49EA_ADC", 2: "GND"}),
    ("C_49A2", "c0805", "100nF", 38.0, 32.5, 0, {1: "H2_49EA_ADC", 2: "GND"}),

    ("R11", "r0805", "10k", 43.0, 29.5, 0, {1: "H2_49EB_RAW", 2: "H2_49EB_ADC"}),
    ("R12", "r0805", "20k", 43.0, 32.5, 0, {1: "H2_49EB_ADC", 2: "GND"}),
    ("C_49B2", "c0805", "100nF", 43.0, 35.5, 0, {1: "H2_49EB_ADC", 2: "GND"}),

    # Universal 3.3V/5V Hall Encoder Protection: 2.2k series + 20k pull-up to +3V3 + BAT54S clamp!
    ("R_E1", "r0805", "2.2k", 14.5, 24.5, 0, {1: "H1_ENC_A", 2: "H1_EA_CL"}),
    ("R_EP1", "r0805", "20k", 21.0, 24.5, 0, {1: "H1_EA_CL", 2: "+3V3"}),
    ("D_E1", "sot23", "BAT54S", 14.5, 29.0, 0, {1: "GND", 2: "+3V3", 3: "H1_EA_CL"}),

    ("R_E2", "r0805", "2.2k", 21.0, 28.5, 0, {1: "H1_ENC_B", 2: "H1_EB_CL"}),
    ("R_EP2", "r0805", "20k", 21.0, 31.5, 0, {1: "H1_EB_CL", 2: "+3V3"}),
    ("D_E2", "sot23", "BAT54S", 27.5, 37.5, 0, {1: "GND", 2: "+3V3", 3: "H1_EB_CL"}),

    ("R_E3", "r0805", "2.2k", 27.5, 42.5, 0, {1: "H2_ENC_A", 2: "H2_EA_CL"}),
    ("R_EP3", "r0805", "20k", 27.5, 45.5, 0, {1: "H2_EA_CL", 2: "+3V3"}),
    ("D_E3", "sot23", "BAT54S", 27.5, 49.5, 0, {1: "GND", 2: "+3V3", 3: "H2_EA_CL"}),

    ("R_E4", "r0805", "2.2k", 27.5, 53.0, 0, {1: "H2_ENC_B", 2: "H2_EB_CL"}),
    ("R_EP4", "r0805", "20k", 27.5, 56.0, 0, {1: "H2_EB_CL", 2: "+3V3"}),
    ("D_E4", "sot23", "BAT54S", 30.0, 62.5, 0, {1: "GND", 2: "+3V3", 3: "H2_EB_CL"}),

    # I2C pull-ups (2.2k — crisp 400 kHz edges!)
    ("R13", "r0805", "2.2k", 48.5, 30.5, 0, {1: "SDA", 2: "+3V3"}),
    ("R14", "r0805", "2.2k", 48.5, 33.5, 0, {1: "SCL", 2: "+3V3"}),

    # --- 8. ONLY 6 THT MECHANICAL CONNECTORS LEFT (DNP — 14-pin J8/J9 separate Servo & Sensor GND!) ---
    ("J8", "xh14", "H1 UMBILICAL 14P (B14B-XH)", 5.5, 10.5, 270, {
        1: "+5V", 2: "GND", 3: "H1_49EA_RAW", 4: "H1_49EB_RAW", 5: "H1_ENC_A", 6: "H1_ENC_B",
        7: "H1_S0", 8: "H1_S90", 9: "+6V", 10: "GND", 11: "H1_PWM", 12: "GND",
        13: "H1_MOT_A", 14: "H1_MOT_B",
    }),
    ("J9", "xh14", "H2 UMBILICAL 14P (B14B-XH)", 5.5, 50.5, 270, {
        1: "+5V", 2: "GND", 3: "H2_49EA_RAW", 4: "H2_49EB_RAW", 5: "H2_ENC_A", 6: "H2_ENC_B",
        7: "H2_S0", 8: "H2_S90", 9: "+6V", 10: "GND", 11: "H2_PWM", 12: "GND",
        13: "H2_MOT_A", 14: "H2_MOT_B",
    }),
    # FIXED J4 stepper pinout: Coil A on pins 1-2 (OA1, OA2), Coil B on pins 3-4 (OB1, OB2)!
    ("J4", "xh4", "STEPPER OA1 OA2 OB1 OB2", 63.0, 7.0, 0, {1: "M_OA1", 2: "M_OA2", 3: "M_OB1", 4: "M_OB2"}),
    ("J5", "xh4", "LOAD CELL E+ E- A+ A-", 36.5, 53.5, 0, {1: "+3V3_LC", 2: "GND", 3: "LC_AP", 4: "LC_AN"}),
    ("J12", "xh4", "FSW+BTN: GND HOME REACH EN", 90.0, 24.0, 90,
     {1: "GND", 2: "FORK_HOME", 3: "FORK_REACH", 4: "BTN_EN"}),
    ("J1", "tb2", "VBAT IN: GND VBAT", 51.0, 89.5, "bottom", {1: "GND", 2: "VBAT_RAW"}),
]

# Pre-routed short 0.25 mm QFN-28 escape stubs + thick 1.2–1.5 mm F.Cu VBAT power trunk (zero 0.25 mm VBAT necks!)
PRE_TRACKS = [
    # U_TMC top QFN-28 0.5 mm-pitch clean fanouts (zero pad clearance issues!)
    ("VBAT",    0.25, 61.50, 17.05, 60.50, 15.20),
    ("TMC_BRB", 0.22, 62.00, 17.05, 62.00, 16.45),
    ("TMC_BRB", 0.22, 62.00, 16.45, 61.75, 15.50),
    ("M_OB1",   0.25, 62.50, 17.05, 62.50, 15.50),
    ("M_OA1",   0.25, 63.50, 17.05, 63.60, 15.20),
    ("TMC_BRA", 0.22, 64.00, 17.05, 64.00, 16.50),
    ("TMC_BRA", 0.22, 64.00, 16.50, 64.40, 16.10),
    ("TMC_BRA", 0.28, 64.40, 16.10, 64.90, 15.20),
    ("VBAT",    0.25, 64.50, 17.05, 66.00, 15.20),

    # 1.5 mm VBAT main power trunk: Q_REV -> C_VBAT -> C_6IN1/2 (rot=180, Pad1=61.68) -> U_6V VIN (65.85,62.9)
    ("VBAT",    1.50, 51.52, 75.86, 48.75, 73.10),
    ("VBAT",    1.50, 48.75, 73.10, 48.75, 65.50),
    ("VBAT",    1.40, 61.68, 65.80, 61.68, 62.50),
    ("VBAT",    1.40, 61.68, 62.50, 65.85, 62.90),

    # 1.2 mm VBAT trunk to motor drivers: C_VBAT -> Y=58.6 -> C_MOT -> U_M2 & U_M1 (clear of J8/J9 signal exit lane!)
    ("VBAT",    1.20, 48.75, 65.50, 48.75, 58.60),
    ("VBAT",    1.20, 48.75, 58.60, 14.75, 58.60),
    ("VBAT",    1.20, 14.75, 58.60, 14.75, 53.50),
    ("VBAT",    1.20, 14.75, 58.60, 14.75, 61.20),
    ("VBAT",    1.20, 14.75, 61.20, 14.85, 63.09),
    ("VBAT",    1.20, 14.75, 53.50, 14.75, 45.50),
    ("VBAT",    1.00, 14.85, 37.59, 14.05, 34.50),

    # 1.2 mm VBAT trunk north along the open X=83.3 corridor -> C1 (77.25,16.5); power_finish.py joins its ends to the
    # TPS54302 input caps (now on the chip's VIN side) and to C_TVM / the TMC2209 VS pins at >= 0.9 mm
    ("VBAT",    1.20, 83.30, 67.25, 83.30, 25.00),
    ("VBAT",    1.20, 83.30, 25.00, 77.25, 18.95),
    ("VBAT",    1.20, 77.25, 18.95, 77.25, 16.50),
    ("VBAT",    1.00, 77.25, 16.50, 75.25, 14.50),
]

# Assembly (pcb/export_assembly.py -> sim/build/pcb/<board>/<board>_REV_<rev>_bom.csv / _cpl.csv for Seeed Fusion PCBA):
# manufacturer part numbers by (LIB key, value); DNP parts are listed but not placed (solder them yourself)
MPN = {
    ('btn', 'BOOT'): 'B3U-1000P',
    ('btn', 'EN'): 'B3U-1000P',
    ('buz', 'MLT-9018'): 'MLT-9018',
    ('c0805', '100nF'): 'CL21B104KBCNNNC',
    ('c0805', '10uF'): 'CL21A106KAYNNNE',
    ('c0805', '1uF'): 'CL21B105KAFNNNE',
    ('c0805', '22nF'): 'CL21B223KBANNNC',
    ('c0805', '4.7uF'): 'CL21A475KAQNNNE',
    ('c0805', '75pF'): 'CC0805GRNPO9BN750',
    ('c1206', '22uF 25V'): 'CL31A226KAHNNNE',
    ('cp220', '220uF 35V'): 'RVT1V221M0810',
    ('dsmb', 'SMBJ18A'): 'SMBJ18A',
    ('dsmb', 'SS54'): 'SS54B',
    ('dsod123', 'BZT52C10'): 'BZT52C10-7-F',
    ('esp32', 'ESP32-WROOM-32E'): 'ESP32-WROOM-32E-N4',
    ('hsop8', 'DRV8871 H1'): 'DRV8871DDAR',
    ('hsop8', 'DRV8871 H2'): 'DRV8871DDAR',
    ('ind22', '22uH 5A'): 'CDRH127/LDNP-220MC',
    ('led0805', 'BLUE STAT'): 'KPTD-2012LVQBC-D',
    ('led0805', 'GREEN PWR'): '17-21SYGC/S530-E2/4T',
    ('qfn28', 'TMC2209-LA'): 'TMC2209-LA-T',
    ('r0805', '100k'): 'RC0805FR-07100KL',
    ('r0805', '100R'): 'RC0805FR-07100RL',
    ('r0805', '10R'): 'RC0805FR-0710RL',
    ('r0805', '10k'): 'RC0805FR-0710KL',
    ('r0805', '1k'): 'RC0805FR-071KL',
    ('r0805', '2.2k'): 'RC0805FR-072K2L',
    ('r0805', '20k'): 'RC0805FR-0720KL',
    ('r0805', '220R'): 'RC0805FR-07220RL',
    ('r0805', '24k'): 'RC0805FR-0724KL',
    ('r0805', '39k'): 'RC0805FR-0739KL',
    ('r0805', '5.1k'): 'RC0805FR-075K1L',
    ('r1206', '0.11R 0.5W'): 'RL1206FR-7W0R11L',
    ('soic16', 'CH340C'): 'CH340C',
    ('soic16', 'HX711'): 'HX711',
    ('soic8', 'AO4407A'): 'AO4407A',
    ('sot23', 'BAT54S'): 'BAT54S,215',
    ('sot23', 'MMBT3904'): 'MMBT3904LT1G',
    ('sot23_5', 'AP2112K-3.3'): 'AP2112K-3.3TRG1',
    ('sot23_6', 'TPS54302'): 'TPS54302DDCR',
    ('sot23_6', 'USBLC6-2SC6'): 'USBLC6-2SC6',
    ('ssop28', 'MCP23017-E/SS'): 'MCP23017T-E/SS',
    ('tb2', 'VBAT IN: GND VBAT'): 'KF350-3.5-2P (or PT 1,5/2-3,5-H)',
    ('to263', 'XL4015E1'): 'XL4015E1',
    ('tssop28', 'PCA9685PW'): 'PCA9685PW,118',
    ('usbc', 'USB-C'): 'TYPE-C-31-M-12',
    ('xh14', 'H1 UMBILICAL 14P (B14B-XH)'): 'B14B-XH-A(LF)(SN)',
    ('xh14', 'H2 UMBILICAL 14P (B14B-XH)'): 'B14B-XH-A(LF)(SN)',
    ('xh4', 'FSW+BTN: GND HOME REACH EN'): 'B4B-XH-A(LF)(SN)',
    ('xh4', 'LOAD CELL E+ E- A+ A-'): 'B4B-XH-A(LF)(SN)',
    ('xh4', 'STEPPER OA1 OA2 OB1 OB2'): 'B4B-XH-A(LF)(SN)',
}
DNP = {"J1", "J4", "J5", "J8", "J9", "J12"}
BRAND_ART = "brand_art.kicad_sexpr"   # B.SilkS logo + credits, added on every --regenerate (pcb/make_pcb.py)

# Copper pours (build_pcb.py adds them after routing; power_finish.py adds the F.Cu GND pour + vias at the end)
POWER_POURS = [("VBAT", "F.Cu", [(46.5, 57.5), (67.5, 57.5), (67.5, 80.5), (46.5, 80.5)], 1)]   # FET + XL4015 input stage
# pcb/power_finish.py (2-layer): power nets re-routed wide with every other track fixed (net: width mm, min neck mm),
# then widened where room allows, then the F.Cu GND pour, power-pad vias and stitching vias
POWER_FINISH = {"VBAT": (1.2, 0.9), "H1_MOT_A": (1.0, 0.8), "H1_MOT_B": (1.0, 0.8), "H2_MOT_A": (1.0, 0.8),
                "H2_MOT_B": (1.0, 0.8), "SW_5V": (0.9, 0.6), "SW_6V": (1.2, 0.9), "+5V": (0.9, 0.5),
                "+6V": (1.4, 1.0)}
POWER_GND_PADS = ["U_6V.1", "D2.2", "U_5V.1", "R_SA.2", "R_SB.2", "U_M1.7", "U_M1.1", "U_M2.7", "U_M2.1", "C_6IN1.2",
                  "C_6IN2.2", "C_6IN3.2", "C_6OUT1.2", "C_6OUT2.2", "C_5IN1.2", "C_5IN2.2", "C_5OUT1.2", "C_5OUT2.2",
                  "C_MOT.2", "C1.2", "C_VBAT.2", "C_TVM.2", "C_M1.2", "C_M2.2", "D_TVS.2", "U_LDO.2", "C_LDO1.2", "C_LDO2.2"]
SOLID_GND_REFS = ["U_M1", "U_M2", "U_TMC", "U_ESP", "J8", "J9", "J1"]   # thermal pads / connector GND: solid to the pours
# pcb/power_check.py: narrowest copper on the best path to each power pin, and loops that must stay short
POWER_PATHS = [
    ("VBAT", ["Q_REV.1", "Q_REV.2", "Q_REV.3"], ["U_M1.5", "U_M2.5", "U_TMC.22", "U_TMC.28", "U_6V.5", "U_5V.3", "C_MOT.1", "C1.1"]),
    ("GND", ["J1.1"], ["U_M1.9", "U_M2.9", "U_TMC.29", "R_SA.2", "R_SB.2", "U_6V.1", "D2.2", "U_5V.1", "U_ESP.39"]),
    ("H1_MOT_A", ["J8.13"], ["U_M1.6"]), ("H1_MOT_B", ["J8.14"], ["U_M1.8"]),
    ("H2_MOT_A", ["J9.13"], ["U_M2.6"]), ("H2_MOT_B", ["J9.14"], ["U_M2.8"]),
    ("+6V", ["L2.2"], ["J8.9", "J9.9"]), ("SW_5V", ["U_5V.2"], ["L1.1"]), ("SW_6V", ["D2.1"], ["L2.1"]),
]
POWER_LOOPS = [
    ("TPS54302 VIN -> input cap", "U_5V.3", "C_5IN1.1", 3.0), ("TPS54302 SW -> L1", "U_5V.2", "L1.1", 5.0),
    ("L1 -> output cap", "L1.2", "C_5OUT1.1", 7.0), ("XL4015 VIN -> input cap", "U_6V.5", "C_6IN1.1", 5.5),
    ("XL4015 catch diode -> L2", "D2.1", "L2.1", 8.0), ("DRV8871 H1 VM -> 100 nF", "U_M1.5", "C_M1.1", 3.5),
    ("DRV8871 H2 VM -> 100 nF", "U_M2.5", "C_M2.1", 3.5), ("TMC2209 VS -> 100 nF", "U_TMC.22", "C_TVM.1", 4.5),
]
KEEPOUTS = [(24.5, 0.0, 45.5, 5.2)]
TITLE_POS = (85.4, 7.4)   # right of J4, clear of its outline
TITLE_SIZE = 1.4
COPPER_LABELS = False
LABELS = [
    ("ESP32", "U_ESP"), ("USB-C", "J_USB"), ("TMC2209", "U_TMC"), ("PCA9685", "U_PCA"),
    ("MCP23017", "U_MCP"), ("HX711", "U_HX"), ("DRV M1", "U_M1"), ("DRV M2", "U_M2"),
    ("5V BUCK", "U_5V"), ("6V BUCK", "U_6V"), ("P-FET", "Q_REV"), ("BZ1", "BZ1"),
    ("J8 H1 14P", "J8"), ("J9 H2 14P", "J9"), ("J4 STEP", "J4"), ("J5 LOAD", "J5"),
    ("J12 FSW", "J12"), ("J1 VBAT", "J1"), ("PWR", "D_PWR"), ("STAT", "D_STAT"),
]
LABEL_SIZE = 0.85
SILK_SIZE = 0.85

MODULES = []
MODULE_GAP = 1.5

GOES_TO = {
    "U_ESP": ("Onboard ESP32-WROOM-32E (SMD) — Wi-Fi/BT/ESP-NOW main controller", "circuit:ESP"),
    "J_USB": ("USB-C port -> USBLC6 ESD + Schottky OR-ing + CH340C auto-program", "circuit:LAPTOP"),
    "U_TMC": ("Onboard TMC2209-LA (EP3.35x3.35 ThermalVias, 0.5W 0.11R) — Serial2 UART", "circuit:TMC"),
    "U_M1": ("Onboard DRV8871 H1 worm-gear driver (EP2.41x3.1 ThermalVias, 20 kHz, 2.67 A)", "circuit:DRV_H1"),
    "U_M2": ("Onboard DRV8871 H2 worm-gear driver (EP2.41x3.1 ThermalVias, 20 kHz, R_PD15 fix)", "circuit:DRV_H2"),
    "U_5V": ("Onboard TI TPS54302DDCR 3 A sync 5 V buck (44 uF out + 75 pF C_ff)", "circuit:BBUCK"),
    "U_6V": ("Onboard XL4015E1 5 A 6 V servo buck (2x22 uF in + 22 uH 4.7 A + 220 uF out)", "circuit:SBUCK"),
    "U_PCA": ("Onboard PCA9685PW (TSSOP-28, I2C 0x40) — 50 Hz servo PWM + 220R prot", "circuit:PCA"),
    "U_MCP": ("Onboard MCP23017-E/SS (SSOP-28, I2C 0x20) — switches, A3144, TMC EN/DIAG", "circuit:MCP"),
    "U_HX": ("Onboard HX711 (SOIC-16) — 24-bit load cell amp", "circuit:HX"),
    "J8": ("H1 14-pin JST-XH (B14B-XH) umbilical to H1 leg_hub (separate Sensor/Servo GND)", "circuit:HARNESS"),
    "J9": ("H2 14-pin JST-XH (B14B-XH) umbilical to H2 leg_hub (separate Sensor/Servo GND)", "circuit:HARNESS"),
    "J4": ("Fork stepper 17HS4401 (OA1, OA2, OB1, OB2 — standard NEMA 17 order!)", "circuit:STEP"),
    "J5": ("E05 5 kg load cell (E+, E-, A+, A-)", "circuit:LC"),
    "J12": ("Fork home/reach switches (KW4-3Z-3) + ENABLE push button", "circuit:FSW"),
    "J1": ("VBAT in from 4S battery + F1 10 A fuse + main switch (AO4407A P-FET + TVS)", "circuit:MAIN"),
}
