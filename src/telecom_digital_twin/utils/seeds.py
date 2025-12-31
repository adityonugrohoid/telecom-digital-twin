"""Global seed management for reproducibility."""

import os
import random

import numpy as np


def set_global_seed(seed: int = 42) -> None:
    """Set the random seed for all random number generators.
    
    Args:
        seed: The seed value to use for reproducibility.
    """
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
