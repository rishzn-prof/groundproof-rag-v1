from dataclasses import dataclass


@dataclass
class Config:
    # Set these to your CURRENT values first so you change one thing at a time.
    max_chars: int = 1500          # target maximum chunk body size
    min_chars: int = 250           # sections smaller than this are merged with neighbours
    overlap_chars: int = 150       # overlap, applied only between split pieces of prose
    # Validation thresholds
    warn_short_chars: int = 60     # shorter than this (and not anchored) -> warn
    reject_min_alnum: int = 8      # fewer alphanumerics than this -> reject
    long_factor: float = 1.5       # longer than max_chars * factor -> warn
    max_reject_rate: float = 0.02  # embedding is blocked above this reject rate
