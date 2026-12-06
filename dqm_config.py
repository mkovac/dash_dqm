"""DQM configuration: supermodule geometry, run types, quantities and their allowed ranges.

The geometry and crystal numbering follow the CERN database (tables crystal, tower, supermodule).
The run types, limits and the number of bad channels a run may have are PROTOTYPE values from the
preliminary run-type list and still have to be confirmed.
"""

# ------------------------------------------------------------------ geometry
# One supermodule: 85 crystals in eta x 20 in phi = 1700 crystals, in 68 trigger towers of 5x5.
# Numbering as in the CERN database:
#   crystal in SM (1..1700)  = (iphi-1)*85 + ieta          -> along eta first, then phi
#   crystal.id_crystal       = (sm-1)*1700 + crystal in SM  -> 1..61200
#   tower in SM (1..68)      = (ieta-1)//5 * 4 + (iphi-1)//5 + 1
#   tower.id_tower           = sm*100 + tower in SM
# Here a crystal is identified by its index xtal = crystal in SM - 1 (0..1699), which is also its
# position in the per-crystal value lists.
# The database also has towers 69 and 70 (eta_sm 86): they have FE boards and VFEs but no crystals.
N_ETA, N_PHI, TOWER_SIZE = 85, 20, 5
N_XTAL = N_ETA * N_PHI
TOWERS_PHI = N_PHI // TOWER_SIZE      # 4
N_TOWERS = N_XTAL // TOWER_SIZE ** 2  # 68 crystal towers
N_TOWERS_DB = 70                      # towers per SM in the database (69, 70 without crystals)


def xtal_position(xtal):
    """Crystal index 0..1699 -> (ieta, iphi), both counted from 1."""
    return xtal % N_ETA + 1, xtal // N_ETA + 1


def xtal_index(ieta, iphi):
    """(ieta, iphi) -> crystal index 0..1699."""
    return (iphi - 1) * N_ETA + (ieta - 1)


def tower_of(xtal):
    """Crystal index -> trigger tower 1..68."""
    ieta, iphi = xtal_position(xtal)
    return (ieta - 1) // TOWER_SIZE * TOWERS_PHI + (iphi - 1) // TOWER_SIZE + 1


def crystal_id(sm, xtal):
    """Supermodule number and crystal index -> crystal.id_crystal in the CERN database."""
    return (int(sm) - 1) * N_XTAL + xtal + 1


def tower_id(sm, tower):
    """Supermodule number and tower in SM -> tower.id_tower in the CERN database."""
    return int(sm) * 100 + tower


def split_electronic_channel(channel):
    """crystal.electronic_channel (e.g. 36680505) -> (sm, tower, vfe, channel) = (36, 68, 5, 5).

    A VFE reads one eta row of a tower and its 5 channels run along phi, but the order of the VFEs and
    channels changes from tower to tower, so the crystal of a channel must be looked up in the crystal
    table; it cannot be computed.
    """
    channel = int(channel)
    return channel // 10**6, channel // 10**4 % 100, channel // 100 % 100, channel % 100


# ------------------------------------------------------------------ run types
# run type (= run_keys.tag of the run) -> per-crystal quantities -> gain -> allowed (min, max) in ADC counts.
# A crystal is bad if any quantity in any gain is outside its range.
RUN_TYPES = {
    'pedestal': {
        'title': 'Pedestal',
        'quantities': {
            'mean': {'title': 'Pedestal mean', 'unit': 'ADC counts',
                     'limits': {'G1': (10, 30), 'G10': (10, 30)}},     # 20 +/- 10
            'rms':  {'title': 'Pedestal RMS', 'unit': 'ADC counts',
                     'limits': {'G1': (0, 2), 'G10': (0, 3)}},
        },
    },
}
GAINS = ['G1', 'G10']

# A run is BAD if it has more than this many bad channels that are not known problematic ones.
MAX_NEW_BAD_CHANNELS = 0

# Quality codes used in the quality map
GOOD, BAD, KNOWN = 0, 1, 2

# Where the analysis writes one summary file per run (relative to the working directory)
DQM_DIR = 'dqm_data'
