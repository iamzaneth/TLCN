"""Independent numerical helpers for real Gold validation; no production AQI imports."""
import math
from datetime import datetime,timezone
from decimal import Decimal,ROUND_HALF_UP

NUMERIC_ERRORS={'comparisons':0,'max_absolute_error':0.,'max_scaled_error':0.}
CATEGORIES=[(50,'good','#00E400'),(100,'moderate','#FFFF00'),(150,'poor','#FF7E00'),(200,'unhealthy','#FF0000'),(300,'very_unhealthy','#8F3F97'),(500,'hazardous','#7E0023')]

def dt(value):
    v=datetime.fromisoformat(str(value).replace('Z','+00:00'))
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)


def same(a,b):
    if a is not None and b is not None:
        NUMERIC_ERRORS['comparisons']+=1
        NUMERIC_ERRORS['max_absolute_error']=max(NUMERIC_ERRORS['max_absolute_error'],abs(a-b))
        NUMERIC_ERRORS['max_scaled_error']=max(NUMERIC_ERRORS['max_scaled_error'],abs(a-b)/max(abs(a),abs(b),1.))
    assert a is not None and b is not None and math.isclose(a,b,rel_tol=2e-10,abs_tol=1e-9),(a,b)


def round_index(v):return int(Decimal(str(v)).quantize(Decimal(1),rounding=ROUND_HALF_UP))


def nowcast(values):
    # Newest first; full 12-slot oracle for this complete real input.
    assert len(values)==12
    weight=max(.5,min(values)/max(values)) if max(values) else 1.
    if weight==.5:return math.fsum(v*.5**(i+1) for i,v in enumerate(values))
    return math.fsum(v*weight**i for i,v in enumerate(values))/math.fsum(weight**i for i in range(12))

