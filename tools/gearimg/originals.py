"""Which real product each POD HD model is based on, and how to look for a photo of it.

Sources: Line 6 "All HD amp models in order" (kb.line6.com) for amps, the Line 6
M5/M9/M13 Model Gallery for effects. Cab and mic originals are the ones named in
the POD HD Model Gallery. Models that Line 6 lists as its own ("Line 6 original")
or that are only loosely "inspired by" something have no entry and keep the drawn art.

ORIGINALS: key -> (product name, [Wikimedia Commons search queries])
MODELS:    model name (as in ui/catalog.json) -> key
"""

ORIGINALS = {
    # ---- amps ----
    'twin_reverb':   ("Fender Twin Reverb ('65 blackface)", ['Fender Twin Reverb', 'Fender Twin Reverb blackface']),
    'hiwatt_dr103':  ('Hiwatt DR-103 Custom 100', ['Hiwatt DR103', 'Hiwatt Custom 100', 'Hiwatt amplifier']),
    'supro':         ('Supro S6616', ['Supro S6616', 'Supro amplifier', 'Supro amp']),
    'gibson_eh185':  ('Gibson EH-185', ['Gibson EH-185', 'Gibson EH-150 amplifier']),
    'bassman_tweed': ("Fender Bassman ('58 tweed)", ['Fender Bassman tweed', 'Fender Bassman 5F6-A', 'Fender Bassman']),
    'deluxe_reverb': ("Fender Deluxe Reverb ('64 blackface)", ['Fender Deluxe Reverb']),
    'divided13':     ('Divided by 13 JRT 9/15', ['Divided by 13 amplifier', 'Divided by 13 JRT']),
    'drz_route66':   ('Dr. Z Route 66', ['Dr. Z Route 66', 'Dr. Z amplifier', 'Dr Z amp']),
    'vox_ac15':      ("Vox AC-15 ('61 fawn)", ['Vox AC15', 'Vox AC-15']),
    'vox_ac30':      ('Vox AC-30 Top Boost', ['Vox AC30', 'Vox AC30 Top Boost']),
    'vox_ac30_fawn': ('Vox AC-30 (fawn)', ['Vox AC30 fawn', 'Vox AC30 1960']),
    'marshall_jtm45': ("Marshall JTM-45 MkII ('65)", ['Marshall JTM45', 'Marshall JTM 45']),
    'marshall_plexi': ("Marshall Super Lead 100 ('59 \"Plexi\")", ['Marshall Super Lead 1959', 'Marshall Plexi', 'Marshall 1959SLP']),
    'park75':        ("Park 75 ('71)", ['Park 75 amplifier', 'Park amplifier Marshall', 'Park amplification']),
    'marshall_jcm800': ("Marshall JCM-800 ('82)", ['Marshall JCM800', 'Marshall JCM 800 2203']),
    'bogner_uberschall': ('Bogner Uberschall (2002)', ['Bogner Uberschall', 'Bogner amplifier']),
    'bogner_shiva':  ('Bogner Shiva', ['Bogner Shiva']),
    'mesa_rectifier': ('Mesa/Boogie Dual Rectifier (2001)', ['Mesa Boogie Dual Rectifier', 'Mesa Boogie Rectifier']),
    'engl_fireball': ("ENGL Fireball 100 ('09)", ['ENGL Fireball', 'ENGL amplifier']),
    'soldano_slo100': ('Soldano SLO-100', ['Soldano SLO-100', 'Soldano SLO', 'Soldano amplifier']),
    'ampeg_b15':     ('Ampeg B-15NF Portaflex', ['Ampeg B-15', 'Ampeg Portaflex']),
    'fender_champ':  ('Fender Champ (tweed)', ['Fender Champ tweed', 'Fender Champ 5F1', 'Fender Champ']),
    'roland_jc120':  ('Roland JC-120 Jazz Chorus', ['Roland JC-120', 'Roland Jazz Chorus']),
    'peavey_5150':   ('Peavey 5150 (block logo)', ['Peavey 5150', 'Peavey 6505']),
    'ampeg_svt':     ('Ampeg SVT', ['Ampeg SVT', 'Ampeg SVT head']),
    'gk_800rb':      ('Gallien-Krueger 800RB', ['Gallien-Krueger 800RB', 'Gallien-Krueger']),
    'orange_or80':   ('Orange OR80', ['Orange OR80', 'Orange OR120', 'Orange amplifier vintage']),
    # ---- cabs that are not simply the combo above ----
    'drz_cab':       ('Dr. Z Z Best 2x12', ['Dr. Z cabinet', 'Dr. Z Z Best']),
    'bogner_412':    ('Bogner Uberkab 4x12', ['Bogner 4x12', 'Bogner cabinet']),
    'engl_412':      ('ENGL XXL 4x12 (V30)', ['ENGL 4x12', 'ENGL cabinet']),
    'hiwatt_412':    ('Hiwatt 4x12 (Fane)', ['Hiwatt 4x12', 'Hiwatt cabinet', 'Hiwatt stack']),
    'marshall_412_basket': ('Marshall 4x12 (Greenback 25)', ['Marshall 4x12 basketweave', 'Marshall 1960 cabinet vintage', 'Marshall 4x12 1960']),
    'marshall_412':  ('Marshall 1960 4x12 (G12T-75)', ['Marshall 1960A', 'Marshall 4x12 cabinet', 'Marshall 1960 cabinet']),
    'mesa_412':      ('Mesa/Boogie Rectifier 4x12', ['Mesa Boogie 4x12', 'Mesa Boogie Rectifier cabinet']),
    'ampeg_810':     ('Ampeg SVT-810E', ['Ampeg SVT-810', 'Ampeg 8x10']),
    # ---- dynamics ----
    'la2a':          ('Teletronix LA-2A', ['Teletronix LA-2A', 'LA-2A compressor']),
    'dyna_comp':     ('MXR Dyna Comp', ['MXR Dyna Comp']),
    'boss_cs1':      ('Boss CS-1', ['Boss CS-1', 'Boss CS-1 Compression Sustainer']),
    'micro_amp':     ('MXR Micro Amp', ['MXR Micro Amp']),
    # ---- distortion ----
    'tube_driver':   ('Chandler Tube Driver', ['Chandler Tube Driver', 'Tube Driver pedal', 'BK Butler Tube Driver']),
    'ts808':         ('Ibanez Tube Screamer', ['Ibanez TS808', 'Ibanez Tube Screamer']),
    'dod250':        ('DOD Overdrive/Preamp 250', ['DOD 250 Overdrive', 'DOD Overdrive Preamp 250']),
    'rat':           ('ProCo Rat', ['ProCo Rat', 'Pro Co RAT pedal']),
    'mt2':           ('Boss MT-2 Metal Zone', ['Boss MT-2', 'Boss Metal Zone']),
    'overdriver':    ('Colorsound Overdriver', ['Colorsound Overdriver', 'Colorsound Power Boost', 'Colorsound pedal']),
    'fz1':           ('Maestro Fuzz-Tone', ['Maestro Fuzz-Tone', 'Maestro FZ-1']),
    'fuzz_face':     ('Arbiter Fuzz Face', ['Arbiter Fuzz Face', 'Fuzz Face']),
    'tone_bender':   ('Vox Tone Bender', ['Vox Tone Bender', 'Tone Bender fuzz', 'Sola Sound Tone Bender']),
    'big_muff':      ('Electro-Harmonix Big Muff Pi', ['Big Muff Pi', 'Electro-Harmonix Big Muff']),
    'jet_phaser':    ('Roland AP-7 Jet Phaser', ['Roland AP-7 Jet Phaser', 'Roland Jet Phaser']),
    'octavia':       ('Tycobrahe Octavia', ['Tycobrahe Octavia', 'Octavia fuzz', 'Roger Mayer Octavia']),
    # ---- modulation ----
    'phase90':       ('MXR Phase 90', ['MXR Phase 90', 'MXR Phase 90 script']),
    'flying_pan':    ('Ibanez Flying Pan', ['Ibanez Flying Pan']),
    'biphase':       ('Mu-Tron Bi-Phase', ['Mu-Tron Bi-Phase', 'Musitronics Bi-Phase']),
    'univibe':       ('Uni-Vibe', ['Uni-Vibe', 'Univox Uni-Vibe', 'Shin-ei Uni-Vibe']),
    'vb2':           ('Boss VB-2', ['Boss VB-2', 'Boss VB-2 Vibrato']),
    'dimension_d':   ('Roland Dimension D', ['Roland Dimension D', 'Roland SDD-320', 'Boss DC-2 Dimension']),
    'ce1':           ('Boss CE-1 Chorus Ensemble', ['Boss CE-1', 'Boss Chorus Ensemble']),
    'mxr_flanger':   ('MXR Flanger', ['MXR Flanger', 'MXR M-117']),
    'ada_flanger':   ('A/DA Flanger', ['A/DA Flanger', 'ADA Flanger pedal']),
    'vibratone':     ('Fender Vibratone', ['Fender Vibratone']),
    'leslie':        ('Leslie 145', ['Leslie 145', 'Leslie 147', 'Leslie speaker']),
    # ---- filter / synth / pitch ----
    'mutron3':       ('Mu-Tron III', ['Mu-Tron III', 'Musitronics Mu-Tron']),
    'seek_wah':      ('Z.Vex Seek Wah', ['Z.Vex Seek Wah', 'ZVex Seek Wah', 'Zvex pedal']),
    'filter_factory': ('Electrix Filter Factory', ['Electrix Filter Factory']),
    'korg_x911':     ('Korg X-911', ['Korg X-911', 'Korg X911']),
    'gr700':         ('Roland GR-700', ['Roland GR-700']),
    'octabass':      ('EBS OctaBass', ['EBS OctaBass', 'EBS pedal']),
    'whammy':        ('DigiTech Whammy', ['DigiTech Whammy']),
    'h3000':         ('Eventide H3000', ['Eventide H3000', 'Eventide Harmonizer']),
    # ---- eq ----
    'mxr_10band':    ('MXR 10-band graphic EQ', ['MXR 10 band EQ', 'MXR graphic equalizer', 'MXR Ten Band']),
    'api550':        ('API 550B', ['API 550B', 'API 550 equalizer']),
    # ---- delay / reverb ----
    'ep1':           ('Maestro Echoplex EP-1', ['Echoplex EP-1', 'Echoplex EP-2', 'Maestro Echoplex']),
    'ep3':           ('Maestro Echoplex EP-3', ['Echoplex EP-3', 'Maestro Echoplex EP-3']),
    'echorec':       ('Binson Echorec', ['Binson Echorec']),
    'memory_man':    ('Electro-Harmonix Deluxe Memory Man', ['Deluxe Memory Man', 'Electro-Harmonix Memory Man']),
    'dm2':           ('Boss DM-2', ['Boss DM-2', 'Boss DM-2 Delay']),
    're101':         ('Roland RE-101 Space Echo', ['Roland RE-101', 'Roland Space Echo', 'Roland RE-201']),
    'fender_6g15':   ("Fender Reverb Unit ('63, 6G15)", ['Fender Reverb Unit 6G15', 'Fender Reverb Unit', 'Fender reverb tank']),
    # ---- wah ----
    'crybaby':       ('Dunlop Cry Baby Super', ['Dunlop Cry Baby', 'Dunlop Crybaby wah']),
    'boomerang':     ('Maestro Boomerang', ['Maestro Boomerang', 'Maestro Boomerang wah']),
    'real_mccoy':    ('RMC Real McCoy 1', ['Real McCoy Custom wah', 'RMC wah']),
    'colorsound_wah': ('Colorsound Wah-Fuzz', ['Colorsound Wah', 'Colorsound Wah-Fuzz']),
    'vox_v847':      ('Vox V847', ['Vox V847', 'Vox wah']),
    'arbiter_crybaby': ('Arbiter Cry Baby', ['Arbiter Cry Baby', 'Thomas Organ Cry Baby', 'Jen Cry Baby']),
    # ---- "inspired by" in the Model Gallery (no Commons search terms; photos come from picks_private.json) ----
    'goatkeeper':    ('Lightfoot Labs Goatkeeper', []),
    'oberheim_vcf':  ('Oberheim Voltage Controlled Filter', []),
    'requisite_y7':  ('Requisite Audio Y7 mic preamp', []),
    'tri_stereo_chorus': ('Song Bird / DyTronics Tri-Stereo Chorus', []),
    'roctave':       ('PAiA Roctave Divider', []),
    # ---- mics ----
    'sm57':          ('Shure SM57', ['Shure SM57']),
    'md409':         ('Sennheiser MD 409', ['Sennheiser MD 409', 'Sennheiser MD409']),
    'md421':         ('Sennheiser MD 421', ['Sennheiser MD 421']),
    'coles4038':     ('Coles 4038', ['Coles 4038']),
    'royer121':      ('Royer R-121', ['Royer R-121', 'Royer 121']),
    'u67':           ('Neumann U 67', ['Neumann U 67', 'Neumann U67']),
    'u87':           ('Neumann U 87', ['Neumann U 87', 'Neumann U87']),
}

_AMPS = {
    'Blackface Dbl Nrm': 'twin_reverb', 'Blackface Dbl Vib': 'twin_reverb', 'Hiway 100': 'hiwatt_dr103',
    'Super O': 'supro', 'Gibtone 185': 'gibson_eh185', 'Tweed B-Man Nrm': 'bassman_tweed',
    'Tweed B-Man Brt': 'bassman_tweed', "Blackface 'Lux Nrm": 'deluxe_reverb', "Blackface 'Lux Vib": 'deluxe_reverb',
    'Divide 9/15': 'divided13', 'PhD Motorway': 'drz_route66', 'Class A-15': 'vox_ac15', 'Class A-30 TB': 'vox_ac30',
    'Brit J-45 Nrm': 'marshall_jtm45', 'Brit J-45 Brt': 'marshall_jtm45', 'Plexi Lead 100 Nrm': 'marshall_plexi',
    'Plexi Lead 100 Brt': 'marshall_plexi', 'Brit P-75 Nrm': 'park75', 'Brit P-75 Brt': 'park75',
    'Brit J-800': 'marshall_jcm800', 'Bomber Uber': 'bogner_uberschall', 'Treadplate': 'mesa_rectifier',
    'Angel F-Ball': 'engl_fireball', 'Solo-100 Clean': 'soldano_slo100', 'Solo-100 Crunch': 'soldano_slo100',
    'Solo-100 Overdrive': 'soldano_slo100', 'Flip Top': 'ampeg_b15', 'Small Tweed': 'fender_champ',
    'Jazz Rivet': 'roland_jc120', 'PV Panama': 'peavey_5150', 'SVT Brt': 'ampeg_svt', 'SVT Nrm': 'ampeg_svt',
    'Mahadeva': 'bogner_shiva', 'G Cougar 800': 'gk_800rb', 'Brit 2204': 'marshall_jcm800',
    'Mandarin 80': 'orange_or80', 'A30 Fawn Brt': 'vox_ac30_fawn', 'A30 Fawn Nrm': 'vox_ac30_fawn',
}

MODELS = dict(_AMPS)
MODELS.update({k + ' Pre': v for k, v in _AMPS.items()})
MODELS.update({
    # cabs
    '2x12 PhD Ported': 'drz_cab', '1x(6x9)Super O': 'supro', '1x12 Celest 12-H': 'divided13',
    "1x12 Blackface 'Lux": 'deluxe_reverb', '1x12 Gibtone F-Coil': 'gibson_eh185', '1x12 Blue Bell': 'vox_ac15',
    '2x12 Blackface Dbl': 'twin_reverb', '2x12 Silver Bell': 'vox_ac30', '4x10 Tweed B-Man': 'bassman_tweed',
    '4x12 Uber': 'bogner_412', '4x12 XXL V-30': 'engl_412', '4x12 Hiway': 'hiwatt_412',
    '4x12 Greenback 25': 'marshall_412_basket', '4x12 Blackback 30': 'marshall_412_basket',
    '4x12 Tread V-30': 'mesa_412', '4x12 Brit T-75': 'marshall_412', '115 Flip Top': 'ampeg_b15',
    '1x8 Champ': 'fender_champ', '212 Jazz Rivet': 'roland_jc120', '810 SV Beast': 'ampeg_810',
    # dynamics
    'Tube Comp': 'la2a', 'Red Comp': 'dyna_comp', 'Blue Comp': 'boss_cs1', 'Blue Comp Treb': 'boss_cs1',
    'Boost Comp': 'micro_amp',
    # distortion
    'Tube Drive': 'tube_driver', 'Screamer': 'ts808', 'Overdrive': 'dod250', 'Classic Distortion': 'rat',
    'Heavy Distortion': 'mt2', 'Color Drive': 'overdriver', 'Buzz Saw': 'fz1', 'Facial Fuzz': 'fuzz_face',
    'Jumbo Fuzz': 'tone_bender', 'Fuzz Pi': 'big_muff', 'Jet Fuzz': 'jet_phaser', 'Octave Fuzz': 'octavia',
    # modulation
    'Script Phase': 'phase90', 'Phaser': 'phase90', 'Panned Phaser': 'flying_pan', 'Dual Phaser': 'biphase',
    'U-Vibe': 'univibe', 'Pitch Vibrato': 'vb2', 'Dimension': 'dimension_d', 'Analog Chorus': 'ce1',
    'Analog Flanger': 'mxr_flanger', 'AC Flanger': 'mxr_flanger', 'Jet FLanger': 'ada_flanger',
    '80A Flanger': 'ada_flanger', 'Rotary Drum': 'vibratone', 'Rotary Drum & Horn': 'leslie',
    # filter / pitch
    'Tron Up': 'mutron3', 'Tron Down': 'mutron3', 'V-Tron': 'mutron3', 'Seeker': 'seek_wah',
    'Throbber': 'filter_factory', 'Attack Synth': 'korg_x911', 'Synth String': 'gr700',
    'Bass Octaver': 'octabass', 'Pitch Glide': 'whammy', 'Smart Harmony': 'h3000',
    # eq
    'Graphic EQ': 'mxr_10band', 'Studio EQ': 'api550',
    # "inspired by"
    'Pattern Tremolo': 'goatkeeper', 'Obi Wah': 'oberheim_vcf', 'Vintage Pre': 'requisite_y7', 'Tri Chorus': 'tri_stereo_chorus',
    'Sub Octave Fuzz': 'roctave',
    # delay / reverb
    'Tube Echo': 'ep1', 'Tube Echo Dry': 'ep1', 'Tape Echo': 'ep3', 'Tape Echo Dry': 'ep3',
    'Echo Platter': 'echorec', 'Echo Platter Dry': 'echorec', 'Analog Dly w/Mod': 'memory_man',
    'Analog Echo': 'dm2', 'Multi-Head Delay': 're101', "'63 Spring": 'fender_6g15',
    # wah
    'Fassel': 'crybaby', 'Conductor': 'boomerang', 'Throaty': 'real_mccoy', 'Colorful': 'colorsound_wah',
    'Chrome': 'vox_v847', 'Chrome Custom': 'vox_v847', 'Weeper': 'arbiter_crybaby',
    # mics (labels in catalog.json)
    '57 On Axis': 'sm57', '57 Off Axis': 'sm57', '409 Dynamic': 'md409', '421 Dynamic': 'md421',
    '4038 Ribbon': 'coles4038', '121 Ribbon': 'royer121', '67 Condenser': 'u67', '87 Condenser': 'u87',
})
