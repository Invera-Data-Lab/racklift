# Body board REV O5: the version to order

REV O4 + C_6FF 22 nF across R_6VH (`add_cff.py`): the feed-forward capacitor (CFF) that every circuit in the XL4015 datasheet has.
Without it the simulated 6 V switch-on peak is 6.3-8.8 V with the leg hubs connected; with it 6.2-6.8 V (`../body_board_O4/cff_sim.py`,
`plot_switch_on.py`). One TD-8125MG manual gives 7.2 V as the maximum: still measure the rail before plugging in the servos.
The test scripts are in `../body_board_O4/`; all were run again on O5. JLCPCB files: `sim/build/pcb/jlc_order_REV_O5/`.
