# Material zones of the FPV drone. Every face of every 'FPV drone' mesh carries a float face attribute 'zone' with one of
# these ids (set by fpv_model.py); fpv_bake_maps.py bakes it into an id map and fpv_textures.py paints each zone.
# Plain dict, no bpy: exec'd inside Blender and imported by the numpy texture script.
ZONES = {
    'carbon': 1,        # carbon-fibre plates and arms
    'alu': 2,           # dark anodised aluminium: motor bells, standoffs
    'alu_base': 3,      # black anodised motor bases
    'steel': 4,         # bare steel: shaft, prop nut, SMA, warhead thread
    'black_steel': 5,   # black-oxide screws
    'copper': 6,        # motor windings
    'prop': 7,          # black plastic props
    'shrink': 8,        # battery shrink wrap
    'strap': 9,         # nylon webbing strap
    'buckle': 10,       # strap buckle
    'nylon': 11,        # black nylon: zip ties, spacers, nuts
    'tape_black': 12,   # black electrical tape
    'tape_blue': 13,    # blue electrical tape
    'wire_red': 14,     # red silicone wire
    'wire_black': 15,   # black silicone wire
    'pcb': 16,          # solder mask
    'chip': 17,         # black IC / MOSFET packages
    'gold': 18,         # gold pads
    'shield': 19,       # tin shield cans, USB port
    'tpu': 20,          # printed TPU (camera cage, antenna mount)
    'cam': 21,          # camera body / lens holder
    'lens': 22,         # lens glass
    'antenna': 23,      # black antenna cap / collar
    'paint': 24,        # olive-drab painted warhead steel
    'fuze': 25,         # dull steel fuze head
    'xt60': 26,         # yellow nylon power connector
    'white': 27,        # white plastic connectors
    'rubber': 28,       # black rubber battery pad
    'pla': 29,          # printed warhead cradles (dark grey PLA)
    'heatshrink': 30,   # black heat-shrink (receiver, capacitor sleeve, antenna tubes)
}
NAMES = {v: k for k, v in ZONES.items()}
