import numpy as np
from vortex2.navgrid import build_grid, FREE, BLOCKED

def test_box_blocks_and_floor_is_free():
    rng = np.random.default_rng(0)
    floor = np.c_[rng.uniform(0, 4, 20000), np.zeros(20000), rng.uniform(0, 4, 20000)]
    box = np.c_[rng.uniform(1, 2, 2000), rng.uniform(0.3, 1.0, 2000), rng.uniform(1, 2, 2000)]
    grid, origin, cell = build_grid(np.vstack([floor, box]))
    i = int((1.5 - origin[0]) / cell); j = int((1.5 - origin[1]) / cell)
    assert grid[j, i] == BLOCKED
    i = int((3.5 - origin[0]) / cell); j = int((3.5 - origin[1]) / cell)
    assert grid[j, i] == FREE
