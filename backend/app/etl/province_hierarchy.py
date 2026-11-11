"""Complete-area combination of disjoint administrative components."""
import numpy as np
PARENTS={'20333':'48','22736':'56'}

def merge_complete_regions(values, coverage, grid_coverage, areas):
    """Combine disjoint region means using valid area, refusing lost samples."""
    if (not np.isfinite(values).all() or not np.isfinite(coverage).all() or
            not np.isfinite(areas).all() or np.any(areas <= 0) or
            np.any(coverage <= 0) or
            not np.allclose(coverage, grid_coverage, rtol=0, atol=1e-8)):
        raise ValueError('Incomplete regional inputs: rebuild province values from GRIB')
    valid_areas = coverage * areas
    return (values * valid_areas).sum(axis=-1) / valid_areas.sum(axis=-1)
